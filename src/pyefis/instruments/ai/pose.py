"""
Pose interpolation for the AI / SVS frame clock (plan P4).

GPS position arrives at 1-10 Hz, a simulator's at up to 50; the display
renders at 30 Hz. PoseSource carries the position between fixes on
groundspeed and track (and the altitude on vertical speed), so the frame
clock can sample a smooth pose every tick.

A fix does not move the pose. It sets how far the pose is from where the
fix says the aircraft is, and that distance is closed over ``smooth_s``.
Close to the ground the picture magnifies a position error a great deal:
from 50 ft the nearest runway on the glass is about 30 m away, so 0.3 m
of sideways error is more than half a degree. And no fix is that good.
X-Plane sends latitude and longitude as float32 (0.42 m by 0.7 m in the
contiguous US), a GDL 90 ownship report carries them in 24 bits (2.4 m),
and a real receiver wanders by a few decimetres from fix to fix. Until
pyEfis #1049 each fix replaced the pose outright, so each fix's error
arrived in one frame: a runway that shook from side to side below about
200 ft, worse the lower the aircraft.

Pure Python, no Qt — unit-testable with a fake clock. Attitude is NOT
handled here: AHRS pitch/roll/heading arrive at or above display rate
and pass straight through the AI widget's attributes.
"""

import math
import time

NM_PER_DEG = 60.0
M_PER_NM = 1852.0

# A fix this far from the pose is the aircraft having been moved (a
# simulator reposition, a receiver recovering), not an error to smooth
# through: the pose goes to it at once.
SNAP_M = 100.0
SNAP_FT = 150.0


class PoseSource:
    """Timestamped position state with dead-reckoned sampling.

    ``set_position`` / ``set_altitude`` record the latest GPS/baro
    values; ``set_dynamics`` records groundspeed (kt), track (deg true)
    and vertical speed (ft/min); ``sample()`` returns (lat, lon, alt_ft)
    for now.

    Between fixes the pose moves with the current groundspeed and track,
    integrated sample by sample: a change of track turns the pose from
    where it is, it does not swing the leg flown since the last fix.
    Dead reckoning stops ``extrap_cap_s`` after the last fix (then the
    pose holds), and is disabled when a dynamics input is flagged
    failed. Dynamics are deliberately NOT staleness-gated: change-driven
    sources publish GS and TRACK only when they move, so "old"
    steady-flight values are normal — the cap already bounds how far a
    wrong speed can carry the pose.

    A fix is given the time it arrived (``at``, on ``time_fn``'s clock;
    now when omitted) and is carried forward from then, so a fix that
    waited for the frame clock is not taken to be the position now. The
    pose closes on it with time constant ``smooth_s`` (0 = at once). It
    goes to it at once when there is nothing to keep continuous: the
    first fix, a fix more than ``SNAP_M`` away, or one that follows a
    hold.
    """

    def __init__(self, extrap_cap_s=2.0, time_fn=time.monotonic,
                 smooth_s=1.0):
        self._now = time_fn
        self.extrap_cap_s = float(extrap_cap_s)
        self.smooth_s = max(0.0, float(smooth_s))
        # Horizontal: the pose shown, the time it is for, and what is
        # left to close, in degrees of arc north and east.
        self._lat = None
        self._lon = None
        self._t = 0.0
        self._c_n = 0.0
        self._c_e = 0.0
        self._t_pos = 0.0        # arrival time of the last fix
        # Vertical, the same.
        self._alt = None
        self._t_a = 0.0
        self._c_alt = 0.0
        self._t_alt = 0.0
        self._gs = None
        self._track = None
        self._vs = None
        self._t_dyn = 0.0
        self._fail = {}

    # ------------------------------------------------------------------
    def set_position(self, lat, lon, at=None):
        now = self._now()
        at = now if at is None else min(float(at), now)
        lat, lon = float(lat), float(lon)
        held = (self._lat is not None
                and now - self._t_pos > self.extrap_cap_s)
        if self._lat is None or held:
            self._lat, self._lon, self._t = lat, lon, at
            self._c_n = self._c_e = 0.0
            self._t_pos = at
            return
        self._advance(now)
        # Where the fix puts the aircraft now: carried from its arrival.
        self._t_pos = at
        d_n, d_e = self._run(at, now)
        lat_cos = max(math.cos(math.radians(lat)), 1e-6)
        c_n = (lat + d_n) - self._lat
        c_e = ((lon + d_e / lat_cos) - self._lon) * lat_cos
        if math.hypot(c_n, c_e) * NM_PER_DEG * M_PER_NM > SNAP_M:
            self._lat += c_n
            self._lon += c_e / lat_cos
            c_n = c_e = 0.0
        self._c_n, self._c_e = c_n, c_e

    def set_altitude(self, alt_ft, at=None):
        now = self._now()
        at = now if at is None else min(float(at), now)
        alt_ft = float(alt_ft)
        held = (self._alt is not None
                and now - self._t_alt > self.extrap_cap_s)
        if self._alt is None or held:
            self._alt, self._t_a, self._c_alt = alt_ft, at, 0.0
            self._t_alt = at
            return
        self._advance_alt(now)
        self._t_alt = at
        c = alt_ft + self._climb(at, now) - self._alt
        if abs(c) > SNAP_FT:
            self._alt += c
            c = 0.0
        self._c_alt = c

    def set_dynamics(self, gs_kt=None, track_deg=None, vs_fpm=None):
        # The pose so far was flown on the old values.
        now = self._now()
        self._advance(now)
        self._advance_alt(now)
        if gs_kt is not None:
            self._gs = float(gs_kt)
        if track_deg is not None:
            self._track = float(track_deg)
        if vs_fpm is not None:
            self._vs = float(vs_fpm)
        self._t_dyn = now

    def set_fail(self, key, failed):
        """Mark a dynamics input (GS / TRACK / VS) failed — failed
        inputs disable the extrapolation that depends on them."""
        now = self._now()
        self._advance(now)
        self._advance_alt(now)
        self._fail[key] = bool(failed)

    # ------------------------------------------------------------------
    def _dyn_ok(self, *keys):
        return not any(self._fail.get(k, False) for k in keys)

    def _closed(self, dt):
        """The share of what is left to close that closes in *dt*."""
        if self.smooth_s <= 0.0:
            return 1.0
        return 1.0 - math.exp(-dt / self.smooth_s)

    def _run(self, t0, t1):
        """Degrees of arc flown north and east from *t0* to *t1* on the
        current groundspeed and track, none of it later than
        ``extrap_cap_s`` after the last fix."""
        if (self._gs is None or self._track is None
                or not self._dyn_ok("GS", "TRACK")):
            return 0.0, 0.0
        dt = max(min(t1, self._t_pos + self.extrap_cap_s) - t0, 0.0)
        d_deg = (self._gs * dt / 3600.0) / NM_PER_DEG
        tr = math.radians(self._track)
        return d_deg * math.cos(tr), d_deg * math.sin(tr)

    def _climb(self, t0, t1):
        """Feet climbed from *t0* to *t1* on the current vertical speed,
        none of it later than ``extrap_cap_s`` after the last altitude."""
        if self._vs is None or not self._dyn_ok("VS"):
            return 0.0
        dt = max(min(t1, self._t_alt + self.extrap_cap_s) - t0, 0.0)
        return self._vs * dt / 60.0

    def _advance(self, now):
        if self._lat is None or now <= self._t:
            return
        d_n, d_e = self._run(self._t, now)
        k = self._closed(now - self._t)
        d_n += self._c_n * k
        d_e += self._c_e * k
        self._c_n -= self._c_n * k
        self._c_e -= self._c_e * k
        if d_n or d_e:
            self._lat += d_n
            lat_cos = max(math.cos(math.radians(self._lat)), 1e-6)
            self._lon += d_e / lat_cos
        self._t = now

    def _advance_alt(self, now):
        if self._alt is None or now <= self._t_a:
            return
        k = self._closed(now - self._t_a)
        d = self._climb(self._t_a, now) + self._c_alt * k
        self._c_alt -= self._c_alt * k
        if d:
            self._alt += d
        self._t_a = now

    def sample(self, now=None):
        """Return (lat, lon, alt_ft) for *now*, or None when no
        position has ever been received. Fields with no data return
        the raw stored value (alt may be None)."""
        if self._lat is None or self._lon is None:
            return None
        if now is None:
            now = self._now()
        self._advance(now)
        self._advance_alt(now)
        return self._lat, self._lon, self._alt
