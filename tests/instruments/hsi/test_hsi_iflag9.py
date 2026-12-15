"""IFLAG9 (pyEfis#708, AER-7229): three HSI defects in its safety cues.

- `setGsiFail` stored the flag without asking for a repaint, so the GS flag
  waited for an unrelated repaint to appear.
- `setCourseOld` likewise stored the flag without a repaint.
- With no `HEADBUG` key in the database the heading bug still drew, cyan at
  000, and the HDG readout showed `000°` as if a heading had been selected.

Bill's ruling (packet AER-7212, 2026-12-03): fix these with no look change.
Whether COURSE old raises the NAV flag is left to IFLAG7's look ruling
(pyEfis#706), so it is not under test here.
"""
from unittest import mock

import pytest
from PyQt6.QtGui import QPaintEvent

import pyavtools.fix as fixmod
from pyefis.instruments import hsi


def _valid(*keys):
    for key in keys:
        item = fixmod.db.get_item(key)
        item.old = item.bad = item.fail = False


def _shown_hsi(qtbot, **kw):
    w = hsi.HSI(**kw)
    qtbot.addWidget(w)
    w.resize(300, 300)
    w.show()
    qtbot.waitExposed(w)
    return w


def test_gsi_fail_repaints(fix, qtbot):
    """The GS flag shows on GSI fail, so the change has to repaint."""
    _valid("HEAD", "COURSE", "CDI", "GSI")
    w = _shown_hsi(qtbot, cdi_enabled=True, gsi_enabled=True)
    w.update = mock.Mock()
    w.setGsiFail(True)
    assert w._GsiFail is True
    w.update.assert_called()
    w.update.reset_mock()
    w.setGsiFail(False)
    w.update.assert_called()


def test_gsi_fail_noop_does_not_repaint(fix, qtbot):
    _valid("HEAD", "COURSE", "CDI", "GSI")
    w = _shown_hsi(qtbot, cdi_enabled=True, gsi_enabled=True)
    w.setGsiFail(False)
    w.update = mock.Mock()
    w.setGsiFail(False)
    w.update.assert_not_called()


def test_course_old_repaints(fix, qtbot):
    _valid("HEAD", "COURSE", "CDI", "GSI")
    w = _shown_hsi(qtbot, cdi_enabled=True)
    w.update = mock.Mock()
    w.setCourseOld(True)
    assert w._CourseOld is True
    w.update.assert_called()
    w.update.reset_mock()
    w.setCourseOld(False)
    w.update.assert_called()


def _no_headbug():
    with pytest.raises(Exception):
        fixmod.db.get_item("HEADBUG")


def _paint_bug_and_hdg(w, monkeypatch):
    """One paintEvent: how many heading bugs drew, and the HDG readout text."""
    seen = {"bugs": 0, "hdg": None}
    real_bug = w._hdg_bug_polygon
    real_panel = w._draw_readout_panel

    def spy_bug():
        seen["bugs"] += 1
        return real_bug()

    def spy_panel(c, x, y, pw, ph, orientation, segments):
        for seg in segments:
            if seg[0] == "HDG":
                seen["hdg"] = seg[1]
        return real_panel(c, x, y, pw, ph, orientation, segments)

    monkeypatch.setattr(w, "_hdg_bug_polygon", spy_bug)
    monkeypatch.setattr(w, "_draw_readout_panel", spy_panel)
    w.paintEvent(QPaintEvent(w.rect()))
    monkeypatch.undo()
    return seen


def _mk_bug_hsi(qtbot):
    fixmod.db.set_value("HEAD", 120.0)
    _valid("HEAD")
    w = hsi.HSI(cdi_enabled=False, gsi_enabled=False)
    qtbot.addWidget(w)
    w.heading_bug_enabled = True
    w.readout_layout = "top_panel"
    w.resize(300, 300)
    w.show()
    qtbot.waitExposed(w)
    w._HeadOld = w._HeadBad = w._HeadFail = False
    w.setHeading(120.0)
    return w


def test_absent_headbug_draws_no_bug_and_dashes_readout(fix, qtbot,
                                                         monkeypatch):
    """No HEADBUG key: nothing has been selected, so there is no bug and the
    HDG readout dashes, as for a failed HEADBUG -- not a live cyan bug at 000
    and a 000° readout."""
    _no_headbug()
    w = _mk_bug_hsi(qtbot)
    assert w.hdgbugdb is None
    assert w.hdg_bug_item is not None     # heading_bug_enabled built the item
    seen = _paint_bug_and_hdg(w, monkeypatch)
    assert seen["bugs"] == 0
    assert seen["hdg"] == "---°"


def test_present_headbug_still_draws_control(fix, qtbot, monkeypatch):
    """Control: with the key defined and valid, the same widget draws the bug
    and reads it, so the absence above is the missing key's doing."""
    fixmod.db.define_item("HEADBUG", "HEADBUG", "float", 0.0, 360.0, "deg",
                          0, "")
    fixmod.db.set_value("HEADBUG", 130.0)
    _valid("HEADBUG")
    w = _mk_bug_hsi(qtbot)
    seen = _paint_bug_and_hdg(w, monkeypatch)
    assert seen["bugs"] == 1
    assert seen["hdg"] == "130°"
