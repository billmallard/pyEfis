"""Unit tests for the AI frame-clock pose interpolator (pose.py, P4)."""

import math

import numpy as np
import pytest

from pyefis.instruments.ai.pose import PoseSource


class FakeClock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


@pytest.fixture
def clk():
    return FakeClock()


@pytest.fixture
def pose(clk):
    return PoseSource(time_fn=clk)


class TestPoseSource:
    def test_no_data_returns_none(self, pose):
        assert pose.sample() is None

    def test_raw_position_without_dynamics(self, pose, clk):
        pose.set_position(32.9, -97.04)
        pose.set_altitude(2500.0)
        clk.t += 0.5
        lat, lon, alt = pose.sample()
        assert lat == 32.9 and lon == -97.04 and alt == 2500.0

    def test_dead_reckons_east_at_120kt(self, pose, clk):
        pose.set_position(32.9, -97.0)
        pose.set_dynamics(gs_kt=120.0, track_deg=90.0)
        clk.t += 0.5   # 120 kt for 0.5 s = 1/60 NM east
        lat, lon, _ = pose.sample()
        assert lat == pytest.approx(32.9, abs=1e-9)
        import math
        expect = (120.0 * 0.5 / 3600.0) / 60.0 / math.cos(math.radians(32.9))
        assert lon - (-97.0) == pytest.approx(expect, rel=1e-6)

    def test_dead_reckons_north(self, pose, clk):
        pose.set_position(32.9, -97.0)
        pose.set_dynamics(gs_kt=120.0, track_deg=0.0)
        clk.t += 1.0
        lat, lon, _ = pose.sample()
        assert lon == pytest.approx(-97.0, abs=1e-9)
        assert lat - 32.9 == pytest.approx((120.0 / 3600.0) / 60.0, rel=1e-6)

    def test_extrapolation_caps_then_holds(self, pose, clk):
        pose.set_position(32.9, -97.0)
        pose.set_dynamics(gs_kt=120.0, track_deg=0.0)
        clk.t += 2.0
        lat_at_cap, _, _ = pose.sample()
        clk.t += 1.0   # stale (within stale_s=5 though) — capped at 2 s
        lat_later, _, _ = pose.sample()
        assert lat_later == pytest.approx(lat_at_cap, abs=1e-12)

    def test_fresh_fix_resets_baseline(self, pose, clk):
        pose.set_position(32.9, -97.0)
        pose.set_dynamics(gs_kt=120.0, track_deg=0.0)
        clk.t += 1.0
        pose.set_position(32.91, -97.0)   # new GPS fix
        lat, _, _ = pose.sample()
        assert lat == pytest.approx(32.91, abs=1e-9)

    def test_failed_gs_disables_position_extrapolation(self, pose, clk):
        pose.set_position(32.9, -97.0)
        pose.set_dynamics(gs_kt=120.0, track_deg=0.0)
        pose.set_fail("GS", True)
        clk.t += 1.0
        lat, lon, _ = pose.sample()
        assert lat == 32.9 and lon == -97.0

    def test_old_dynamics_still_extrapolate(self, pose, clk):
        # Change-driven sources publish GS/TRACK only when they change;
        # steady-flight values minutes old are normal and must keep
        # the dead reckoning alive (the 2 s cap bounds the risk).
        pose.set_position(32.9, -97.0)
        pose.set_dynamics(gs_kt=120.0, track_deg=0.0)
        clk.t += 60.0
        pose.set_position(32.9, -97.0)   # fresh fix, old dynamics
        clk.t += 1.0
        lat, _, _ = pose.sample()
        assert lat - 32.9 == pytest.approx((120.0 / 3600.0) / 60.0,
                                           rel=1e-6)

    def test_altitude_extrapolates_from_vs(self, pose, clk):
        pose.set_position(32.9, -97.0)
        pose.set_altitude(2500.0)
        pose.set_dynamics(vs_fpm=600.0)
        clk.t += 1.0
        _, _, alt = pose.sample()
        assert alt == pytest.approx(2510.0)   # 600 fpm for 1 s


M = 60.0 * 1852.0           # metres per degree of arc, as pose.py has it


def _north_m(pose, lat0):
    return (pose.sample()[0] - lat0) * M


class TestAFixDoesNotMoveThePose:
    """pyEfis #1049: a fix sets how far the pose has to go, and the pose
    closes that distance over smooth_s. It used to jump to each fix."""

    def test_a_fix_a_metre_off_moves_nothing_in_the_frame_it_arrives(
            self, pose, clk):
        pose.set_position(32.9, -97.0)
        clk.t += 0.1
        pose.set_position(32.9 + 1.0 / M, -97.0)        # 1 m north
        assert _north_m(pose, 32.9) == pytest.approx(0.0, abs=1e-6)

    def test_the_pose_closes_on_the_fix_with_the_time_constant(self, clk):
        pose = PoseSource(time_fn=clk, smooth_s=1.0)
        pose.set_position(32.9, -97.0)
        clk.t += 0.1
        pose.set_position(32.9 + 1.0 / M, -97.0)
        clk.t += 1.0
        assert _north_m(pose, 32.9) == pytest.approx(1 - math.exp(-1), abs=1e-4)
        clk.t += 1.9        # the cap: no more fixes, the pose holds
        left = 1.0 - _north_m(pose, 32.9)
        assert left == pytest.approx(math.exp(-2.9), abs=1e-4)

    def test_smooth_zero_goes_to_each_fix_at_once(self, clk):
        pose = PoseSource(time_fn=clk, smooth_s=0.0)
        pose.set_position(32.9, -97.0)
        clk.t += 0.1
        pose.set_position(32.9 + 1.0 / M, -97.0)
        clk.t += 1e-6
        assert _north_m(pose, 32.9) == pytest.approx(1.0, abs=1e-3)

    def test_a_fix_far_away_is_a_move_and_not_an_error(self, pose, clk):
        pose.set_position(32.9, -97.0)
        clk.t += 0.1
        pose.set_position(32.9 + 150.0 / M, -97.0)      # past SNAP_M
        assert _north_m(pose, 32.9) == pytest.approx(150.0, abs=1e-3)

    def test_a_fix_after_a_hold_is_taken_as_it_is(self, pose, clk):
        pose.set_position(32.9, -97.0)
        pose.set_dynamics(gs_kt=100.0, track_deg=0.0)
        clk.t += 30.0           # held since the 2 s cap
        pose.set_position(32.9 + 20.0 / M, -97.0)       # within SNAP_M
        assert _north_m(pose, 32.9) == pytest.approx(20.0, abs=1e-3)

    def test_a_fix_is_carried_forward_from_when_it_arrived(self, pose, clk):
        """The frame clock delivers a fix up to a frame after it arrived.
        Dated at delivery, the aircraft is put up to a frame behind, by a
        different amount each fix."""
        pose.set_dynamics(gs_kt=120.0, track_deg=0.0)
        pose.set_position(32.9, -97.0, at=clk.t - 0.030)
        v = 120.0 * 1852.0 / 3600.0
        assert _north_m(pose, 32.9) == pytest.approx(v * 0.030, abs=1e-3)
        # A later fix, exactly where dead reckoning has the aircraft,
        # delivered 20 ms late: nothing to close.
        clk.t += 0.100
        lat_fix = 32.9 + v * 0.110 / M          # where it was 20 ms ago
        pose.set_position(lat_fix, -97.0, at=clk.t - 0.020)
        before = _north_m(pose, 32.9)
        assert before == pytest.approx(v * 0.130, abs=1e-3)
        clk.t += 0.5
        assert _north_m(pose, 32.9) == pytest.approx(v * 0.630, abs=2e-3)

    def test_a_time_in_the_future_is_now(self, pose, clk):
        pose.set_dynamics(gs_kt=120.0, track_deg=0.0)
        pose.set_position(32.9, -97.0, at=clk.t + 5.0)
        assert _north_m(pose, 32.9) == pytest.approx(0.0, abs=1e-6)

    def test_a_new_track_turns_the_pose_from_where_it_is(self, pose, clk):
        """Re-extrapolating the last fix on the latest track swung the
        whole leg flown since: 0.6 m sideways for one degree, a second
        after a 1 Hz fix at 65 kt."""
        pose.set_position(32.9, -97.0)
        pose.set_dynamics(gs_kt=65.0, track_deg=0.0)
        clk.t += 1.0
        lat1, lon1, _ = pose.sample()
        pose.set_dynamics(track_deg=90.0)
        lat2, lon2, _ = pose.sample()
        assert (lat2, lon2) == (lat1, lon1)

    def test_altitude_closes_the_same_way(self, clk):
        pose = PoseSource(time_fn=clk, smooth_s=1.0)
        pose.set_position(32.9, -97.0)
        pose.set_altitude(2500.0)
        clk.t += 0.1
        pose.set_altitude(2525.0)           # a GDL 90 altitude step
        assert pose.sample()[2] == pytest.approx(2500.0)
        clk.t += 1.0
        assert pose.sample()[2] == pytest.approx(
            2500.0 + 25.0 * (1 - math.exp(-1)), abs=1e-3)

    def test_an_altitude_far_away_is_taken_as_it_is(self, pose, clk):
        pose.set_position(32.9, -97.0)
        pose.set_altitude(2500.0)
        clk.t += 0.1
        pose.set_altitude(3000.0)
        assert pose.sample()[2] == pytest.approx(3000.0)


def _approach(pose, clk, quantise, rate_hz, smooth_check_s=20.0):
    """Fly a 65 kt final on track 045, fixes quantised by *quantise* at
    *rate_hz*, sampled at 30 Hz. Returns the largest sideways step of the
    pose between two frames, in metres."""
    v = 65.0 * 1852.0 / 3600.0
    lat0, lon0, c = 32.7, -97.05, math.cos(math.radians(32.7))
    pose.set_dynamics(gs_kt=65.0, track_deg=45.0)
    t0, worst, last, next_fix = clk.t, 0.0, None, 0.0
    for k in range(int(smooth_check_s * 30)):
        t = k / 30.0
        clk.t = t0 + t
        if t >= next_fix:
            d = v * t / M / math.sqrt(2.0)
            pose.set_position(quantise(lat0 + d), quantise(lon0 + d / c))
            next_fix += 1.0 / rate_hz
        lat, lon, _ = pose.sample()
        d = v * t / M / math.sqrt(2.0)
        # across track: the error's component at right angles to 045
        e_n, e_e = (lat - (lat0 + d)) * M, (lon - (lon0 + d / c)) * M * c
        cross = (e_e - e_n) / math.sqrt(2.0)
        if last is not None and t > 3.0:
            worst = max(worst, abs(cross - last))
        last = cross
    return worst


@pytest.mark.parametrize("name,quantise,rate_hz,limit_m", [
    # X-Plane's DATA and RREF values are float32.
    ("x-plane", lambda x: float(np.float32(x)), 20.0, 0.02),
    # A GDL 90 ownship report: 24-bit semicircles.
    ("gdl90", lambda x: round(x / (180 / 2**23)) * (180 / 2**23), 5.0, 0.10),
])
def test_a_coarse_feed_does_not_shake_the_pose(clk, name, quantise, rate_hz,
                                               limit_m):
    """From 50 ft the runway under the nose is 30 m away, and 2 cm there
    is one pixel on a 1080-line display."""
    smooth = _approach(PoseSource(time_fn=clk, smooth_s=1.0), clk,
                       quantise, rate_hz)
    assert smooth < limit_m
    # And it is the smoothing that does it: at once, the grid comes through.
    clk.t = 100.0
    raw = _approach(PoseSource(time_fn=clk, smooth_s=0.0), clk,
                    quantise, rate_hz)
    assert raw > 8 * smooth
