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
