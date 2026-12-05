#  SPDX-License-Identifier: GPL-2.0-or-later
"""MAPTRK1 (billmallard/pyEfis#700, AER-7161): a track-up map does not spin
at a standstill.

On the Beelink, a Baron parked at KSBA in X-Plane read GS 0.001-0.006 kt and
TRACK 97, 85, 276, 239 deg in four seconds, and the map turned by that noise.
The rule, from the Garmin GTN 725/750 Pilot's Guide (190-01007-03 Rev. Q,
p. 9-2): below 5 kt ground speed track up latches to the last valid track
from above 5 kt, and reorients when the ground speed exceeds 5 kt again. The
TRK box (TRACKM) and the ownship symbol hold with it.

Values are driven through the FIX items, so the subscriptions are under test.
"""
import pytest

from pyefis.instruments import map as moving_map

NOISE = (97.0, 85.0, 276.0, 239.0)


def _define(fix, key, value):
    try:
        fix.db.get_item(key)
    except KeyError:
        fix.db.define_item(key, key, "float", -1e6, 1e6, "", 0, "")
    fix.db.set_value(key, value)
    item = fix.db.get_item(key)
    item.old = item.bad = item.fail = False
    return item


def _map(fix, qtbot, gs=120.0, track=78.0, trackm=90.0):
    for key, value in (("LAT", 34.4), ("LONG", -119.8), ("TALT", 3000.0),
                       ("TRACK", track), ("TRACKM", trackm), ("GS", gs)):
        _define(fix, key, value)
    m = moving_map.MovingMap(None)
    qtbot.addWidget(m)
    m.resize(800, 480)
    m.orientation = "track_up"
    return m


def _pose(m):
    """What a track-up frame shows: the true track the map and the ownship
    turn by, and the magnetic track in the TRK box."""
    return m.view_track(), m._track


def test_noisy_track_at_a_standstill_leaves_the_map_still(fix, qtbot):
    m = _map(fix, qtbot)
    fix.db.set_value("TRACK", 81.0)          # last good track, moving
    fix.db.set_value("TRACKM", 93.0)
    fix.db.set_value("GS", 0.005)            # parked
    held = _pose(m)
    assert held == (81.0, 93.0)
    for t in NOISE:
        fix.db.set_value("TRACK", t)
        fix.db.set_value("TRACKM", t + 12.0)
        assert _pose(m) == held


def test_track_reorients_above_the_threshold(fix, qtbot):
    m = _map(fix, qtbot, gs=0.005)
    fix.db.set_value("TRACK", 239.0)
    assert m.view_track() == 78.0
    fix.db.set_value("GS", 6.0)              # taxiing
    fix.db.set_value("TRACK", 245.0)
    fix.db.set_value("TRACKM", 257.0)
    assert _pose(m) == (245.0, 257.0)


@pytest.mark.parametrize("gs, follows", [(4.9, False), (5.0, True)])
def test_threshold_is_five_knots(fix, qtbot, gs, follows):
    m = _map(fix, qtbot, gs=gs)
    fix.db.set_value("TRACK", 200.0)
    assert (m.view_track() == 200.0) is follows


@pytest.mark.parametrize("flag", ["old", "bad", "fail"])
def test_a_stale_gs_latches_nothing(fix, qtbot, flag):
    """A GS that cannot be trusted does not freeze the map: the track follows
    its key, as it did before the map read GS."""
    m = _map(fix, qtbot, gs=0.005)
    setattr(fix.db.get_item("GS"), flag, True)
    fix.db.set_value("TRACK", 276.0)
    assert m.view_track() == 276.0


def test_gateway_without_gs_follows_the_track(fix, qtbot, monkeypatch):
    for key, value in (("LAT", 34.4), ("LONG", -119.8), ("TALT", 3000.0),
                       ("TRACK", 78.0), ("TRACKM", 90.0)):
        _define(fix, key, value)
    real = fix.db.get_item

    def no_gs(key):
        if key == "GS":
            raise KeyError(key)
        return real(key)
    monkeypatch.setattr(fix.db, "get_item", no_gs)
    m = moving_map.MovingMap(None)
    qtbot.addWidget(m)
    monkeypatch.undo()
    fix.db.set_value("TRACK", 276.0)
    assert m.view_track() == 276.0 and not m._stale("TRACKM")


def test_parked_frames_do_not_repaint_for_track_noise(fix, qtbot):
    """The frame clock's pose key holds still too, so a parked map is not
    redrawn for each noisy TRACK update."""
    m = _map(fix, qtbot, gs=0.005)
    before = m._clock_pose()
    for t in NOISE:
        fix.db.set_value("TRACK", t)
        assert m._clock_pose() == before
