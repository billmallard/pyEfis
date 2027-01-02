#  SPDX-License-Identifier: GPL-2.0-or-later
"""The FPL header says where a direct goes, and shows DTK beside TRK.

Bill, flying direct to GSO on the Beelink sim bench (2026-12-10): the header
read a bare amber ``DIRECT`` and the remaining distance -- only the map said
to where. And neither the desired track nor the present track was on the
page; the track was only the HSI's diamond.

Pinned here: the badge reads ``DIRECT <WPNAME>`` (``DTOID`` before the engine
has written WPNAME), other states keep their bare word; a strip under the
header carries ``DTK`` (``FPLCRS``, while a leg is flown) and ``TRK``
(``TRACKM``, the HSI's key); and nothing in the header overlaps, at the
Beelink tab and at two short panes.
"""

from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QImage, QPainter

from pyefis.flightplan import model as fp_model
from pyefis.instruments import flight_plan
from tests.instruments.flight_plan import test_flight_plan as base

BEELINK = SimpleNamespace(screenWidth=1920, screenHeight=1080,
                          screenDiagonalInches=21.5)
SIZES = [(649, 993), (800, 480), (649, 400)]


class _InkRecorder(QPainter):
    """Each drawText as ``(text, rect the glyphs cover)``."""
    log = []

    def drawText(self, *args):
        if len(args) == 3 and isinstance(args[0], QRectF):
            rect, flags, text = args
            ink = self.boundingRect(rect, int(getattr(flags, "value", flags)), text)
            _InkRecorder.log.append((text, ink))
        return super().drawText(*args)


def _direct_to_gso(fix, qtbot, size=(649, 993), name=None, track=71.4):
    """Flying direct to GSO off-route: FPLSTATE DIRECT, FPLACTLEG 0."""
    base._define_all_fp1_keys(fix)
    for key in ("TRACK", "TRACKM"):
        base._define(fix, key, "float", 0.0)
    w = flight_plan.FlightPlan(None, font_percent=0.8)
    qtbot.addWidget(w)
    w.parent = SimpleNamespace(parent=BEELINK)
    w.resize(*size)
    w.toast_ms = 10 ** 8
    w._plan = fp_model.FlightPlan(name=name, waypoints=[
        fp_model.Waypoint(id="KSBA", type="airport", lat=34.42621, lon=-119.84037),
        fp_model.Waypoint(id="KSMX", type="airport", lat=34.89892, lon=-120.45758),
    ])
    w._commit()
    for key, value in (("FPLSTATE", 2), ("FPLACTLEG", 0), ("WPNAME", "GSO"),
                       ("FPLCRS", 73.3), ("FPLREMDIS", 112.0), ("FPLREMETE", 2580)):
        fix.db.set_value(key, value)
    if track is not None:
        fix.db.set_value("TRACKM", track)
    w._sync_engine_from_bridge()
    return w


def _render(w, monkeypatch):
    _InkRecorder.log = []
    monkeypatch.setattr(flight_plan, "QPainter", _InkRecorder)
    img = QImage(w.width(), w.height(), QImage.Format.Format_RGB32)
    w._paint(img)
    return _InkRecorder.log


def test_direct_badge_names_the_fix(fix, qtbot):
    w = _direct_to_gso(fix, qtbot)
    assert w._badge_text() == "DIRECT GSO"
    # The state word itself is unchanged: other readers key off it.
    assert w._state_badge() == "DIRECT"


def test_direct_badge_falls_back_to_the_staged_dto(fix, qtbot):
    w = _direct_to_gso(fix, qtbot)
    fix.db.set_value("WPNAME", "")
    fix.db.set_value("DTOID", "KGSO")
    w._sync_engine_from_bridge()
    assert w._badge_text() == "DIRECT KGSO"


def test_direct_badge_with_no_ident_is_the_bare_word(fix, qtbot):
    w = _direct_to_gso(fix, qtbot)
    fix.db.set_value("WPNAME", "")
    w._sync_engine_from_bridge()
    assert w._badge_text() == "DIRECT"


@pytest.mark.parametrize("state,badge", [(0, ""), (1, "LEG"), (3, "SUSP"), (4, "OBS")])
def test_other_states_keep_their_word(fix, qtbot, state, badge):
    w = _direct_to_gso(fix, qtbot)
    fix.db.set_value("FPLSTATE", state)
    w._sync_engine_from_bridge()
    assert w._badge_text() == badge


def test_nav_readout_is_fplcrs_and_trackm(fix, qtbot):
    w = _direct_to_gso(fix, qtbot)
    assert w._nav_readout() == ("073°", "071°")


def test_north_reads_360(fix, qtbot):
    w = _direct_to_gso(fix, qtbot, track=0.2)
    fix.db.set_value("FPLCRS", 359.8)
    w._sync_engine_from_bridge()
    assert w._nav_readout() == ("360°", "360°")


def test_a_heading_leg_labels_the_course_hdg(fix, qtbot):
    # MISSHDG2: on FPLPHASE HEADING, FPLCRS is the heading flown.
    w = _direct_to_gso(fix, qtbot)
    assert w._dtk_label() == "DTK "
    fix.db.set_value("FPLPHASE", "HEADING")
    w._sync_engine_from_bridge()
    assert w._dtk_label() == "HDG " and w._nav_readout()[0] == "073°"
    fix.db.set_value("FPLPHASE", "TERM")
    w._sync_engine_from_bridge()
    assert w._dtk_label() == "DTK "


def test_no_dtk_without_an_active_leg(fix, qtbot):
    w = _direct_to_gso(fix, qtbot)
    fix.db.set_value("FPLSTATE", 0)
    w._sync_engine_from_bridge()
    assert w._nav_readout()[0] == "---"


def test_stale_track_reads_dashes(fix, qtbot):
    w = _direct_to_gso(fix, qtbot)
    fix.db.get_item("TRACKM").old = True
    fix.db.get_item("TRACK").old = True
    assert w._nav_readout()[1] == "---"


@pytest.mark.parametrize("size", SIZES)
def test_header_draws_badge_and_nav_strip_without_overlap(fix, qtbot, monkeypatch, size):
    w = _direct_to_gso(fix, qtbot, size=size, name="KSBA-KSMX VIA THE COAST ROUTE")
    log = _render(w, monkeypatch)
    texts = [t for t, _r in log]
    assert "DIRECT GSO" in texts
    assert "DTK " in texts and "073°" in texts
    assert "TRK " in texts and "071°" in texts

    header_h = int(w._chrome_h(w.height(), 2.0, 0.26))
    top_line = [(t, r) for t, r in log if r.top() < header_h * 0.5 and t.strip()]
    # The plan name, the badge and the remaining readout share the top line
    # and none covers another (the long name is elided to fit).
    for i, (ta, ra) in enumerate(top_line):
        for tb, rb in top_line[i + 1:]:
            assert not ra.intersects(rb), (ta, ra, tb, rb)
        assert ra.left() >= 0 and ra.right() <= w.width(), (ta, ra)

    # The nav strip sits under the header and above the list.
    strip = [r for t, r in log if t in ("DTK ", "073°", "TRK ", "071°")]
    assert all(r.top() >= header_h - 1 for r in strip)
    assert w._list_view is None or w._list_view["top"] >= max(r.bottom() for r in strip) - 1
