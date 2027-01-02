#  SPDX-License-Identifier: GPL-2.0-or-later
"""MISSHDG2 (billmallard/pyEfis#1219): HEADING beside the HSI's NAV flag on a
heading leg in the missed.

fix-gateway MISSHDG1 flags the needle on ``FPLPHASE`` ``HEADING`` (there is
no path) and the course pointer shows the heading (Bill, 2027-01-01, on the
MISSHDG1 card). Safety and Compliance's condition: the display puts HEADING
beside the flag, so the flag is never the only cue. Every key is driven
through its FIX item, so the subscription is under test.
"""
import pytest
from PyQt6.QtGui import QPaintEvent

import pyavtools.fix as fixmod
from pyefis.instruments import hsi


def _define(key, dtype, value):
    lo, hi = (None, None) if dtype == "str" else (-10, 10)
    fixmod.db.define_item(key, key, dtype, lo, hi, "", 0, "")
    fixmod.db.set_value(key, value)
    item = fixmod.db.get_item(key)
    item.old = item.bad = item.fail = False
    return item


def _mk(qtbot, navsrc=2.0, gpssrc=0, phase="HEADING", define_phase=True):
    _define("NAVSRC", "float", navsrc)
    _define("GPSSRC", "int", gpssrc)
    if define_phase:
        _define("FPLPHASE", "str", phase)
    w = hsi.HSI(cdi_enabled=True)
    qtbot.addWidget(w)
    w.resize(300, 300)
    w.show()
    qtbot.waitExposed(w)
    return w


def _paint(w, cdi_failed=True):
    # The engine flags FPLXTK/FPLCDI on a heading leg; the gateway routes it
    # to CDI, so the HSI's CDI reads failed.
    w._CdiFail = cdi_failed
    w.paintEvent(QPaintEvent(w.rect()))
    return w._showNavFlag, w._heading_leg_drawn


def test_heading_beside_the_nav_flag_on_a_heading_leg(fix, qtbot):
    w = _mk(qtbot)
    assert _paint(w) == (True, True)
    # The leg joins its course: the word goes with the phase.
    fixmod.db.set_value("FPLPHASE", "TERM")
    assert _paint(w) == (True, False)


def test_a_failed_needle_on_any_other_phase_is_the_flag_alone(fix, qtbot):
    for phase in ("TERM", "VECTORS", ""):
        w = _mk(qtbot, phase=phase)
        assert _paint(w) == (True, False)


@pytest.mark.parametrize("navsrc,gpssrc", [(0.0, 0), (1.0, 0), (2.0, 1)])
def test_only_on_the_internal_plan(fix, qtbot, navsrc, gpssrc):
    w = _mk(qtbot, navsrc=navsrc, gpssrc=gpssrc)
    assert _paint(w) == (True, False)


def test_an_older_gateway_without_fplphase_is_the_flag_alone(fix, qtbot):
    w = _mk(qtbot, define_phase=False)
    assert _paint(w) == (True, False)
