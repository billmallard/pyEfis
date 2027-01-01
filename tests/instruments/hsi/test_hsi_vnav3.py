#  SPDX-License-Identifier: GPL-2.0-or-later
"""VNAV3 (billmallard/pyEfis#619): the internal plan's vertical flag on the HSI.

Hold and flag (Bill, 2026-12-15; fix-gateway ``doc/vertical_guidance_keys.md``
section 3): once an approach is active the engine holds its level, and lost
vertical integrity sets ``FPLVFLGC`` and clears ``FPLGSV``. The gateway's
``GPSSRC``/``NAVSRC`` selects route ``FPLGSV`` to ``GSV``, so ``GSV`` reads 0,
which on its own removes the GS scale as if the approach had no glidepath.
With the flag, the scale stays and the red GS flag shows instead: no failure
is shown only by taking a symbol away (Bill, 2026-11-08).

Every key is driven through its FIX item, so the subscriptions are under test.
"""
import pytest
from PyQt6.QtGui import QPaintEvent

import pyavtools.fix as fixmod
from pyefis.instruments import hsi


def _define(key, dtype, value):
    lo, hi = (None, None) if dtype == "str" else (0, 6)
    fixmod.db.define_item(key, key, dtype, lo, hi, "", 0, "")
    fixmod.db.set_value(key, value)
    item = fixmod.db.get_item(key)
    item.old = item.bad = item.fail = False
    return item


def _mk(qtbot, navsrc=2.0, gpssrc=0, vmode="GP", vflgc=0):
    _define("NAVSRC", "float", navsrc)
    _define("GPSSRC", "int", gpssrc)
    _define("FPLVMODE", "str", vmode)
    _define("FPLVFLGC", "int", vflgc)
    _define("GSV", "float", 1.0)
    w = hsi.HSI(cdi_enabled=True, gsi_enabled=True)
    qtbot.addWidget(w)
    w.resize(300, 300)
    w.show()
    qtbot.waitExposed(w)
    w._GsiOld = w._GsiBad = w._GsiFail = False
    return w


def _paint(w):
    w.paintEvent(QPaintEvent(w.rect()))
    return w._showGSI, w._showGsFlag


@pytest.mark.parametrize("cause", range(1, 7))
def test_a_held_level_with_a_vertical_flag_raises_the_gs_flag(fix, qtbot, cause):
    w = _mk(qtbot)
    assert _paint(w) == (True, False)               # control: a valid glidepath
    fixmod.db.set_value("FPLVFLGC", cause)          # the engine flags it ...
    fixmod.db.set_value("GSV", 0.0)                 # ... and clears FPLGSV
    assert _paint(w) == (False, True)
    fixmod.db.set_value("FPLVFLGC", 0)              # integrity comes back
    fixmod.db.set_value("GSV", 1.0)
    assert _paint(w) == (True, False)


def test_no_vertical_guidance_is_still_no_scale(fix, qtbot):
    # An LNAV approach, or a source with no vertical data: FPLVMODE "" and
    # FPLVFLGC 0 (frozen decision (c)). No scale, no flag, as before VNAV3.
    w = _mk(qtbot, vmode="", vflgc=0)
    fixmod.db.set_value("GSV", 0.0)
    assert _paint(w) == (False, False)
    assert not w._gs_expected()


@pytest.mark.parametrize("navsrc,gpssrc,vmode", [
    (0.0, 0, "GP"),          # NAV1: an ILS glideslope, not the plan's
    (1.0, 0, "GP"),          # NAV2
    (2.0, 1, "GP"),          # GPS, but the external navigator
    (2.0, 0, "VPATH"),       # an en-route path never reaches GSI
])
def test_the_flag_follows_the_selected_source(fix, qtbot, navsrc, gpssrc, vmode):
    w = _mk(qtbot, navsrc=navsrc, gpssrc=gpssrc, vmode=vmode, vflgc=4)
    fixmod.db.set_value("GSV", 0.0)
    assert _paint(w) == (False, False)
    # Selecting the internal plan's glidepath brings the flag up.
    fixmod.db.set_value("NAVSRC", 2.0)
    fixmod.db.set_value("GPSSRC", 0)
    fixmod.db.set_value("FPLVMODE", "GP")
    assert _paint(w) == (False, True)


def test_an_older_gateway_without_the_keys_is_unchanged(fix, qtbot):
    _define("NAVSRC", "float", 2.0)
    _define("GSV", "float", 0.0)
    w = hsi.HSI(cdi_enabled=True, gsi_enabled=True)
    qtbot.addWidget(w)
    w.resize(300, 300)
    w.show()
    qtbot.waitExposed(w)
    w._GsiOld = w._GsiBad = w._GsiFail = False
    assert w._fplvflgc is None and w._fplvmode is None
    assert _paint(w) == (False, False)


def test_a_nan_flag_cause_reads_as_no_cause(fix, qtbot):
    w = _mk(qtbot, vflgc=0)
    w.setFplvflgc(float("nan"))
    fixmod.db.set_value("GSV", 0.0)
    assert _paint(w) == (False, False)


# -- the approach service level under the source annunciation ----------------
from pyefis.instruments.helpers import approach_level  # noqa: E402

WHITE, GREEN = "#ffffff", "#00ff00"
AMBER, GREY, RED = "#ffaa00", "#aaaaaa", "#ff0000"


def _mk_level(qtbot, level="LPV", apr=2, vflgc=0, navsrc=2.0, gpssrc=0,
              layout="top_panel"):
    _define("FPLAPRLVL", "str", level)
    _define("FPLAPR", "int", apr)
    w = _mk(qtbot, navsrc=navsrc, gpssrc=gpssrc, vflgc=vflgc)
    w.readout_layout = layout
    return w


def _drawn(w):
    w._approach_level_drawn = None
    w.paintEvent(QPaintEvent(w.rect()))
    return w._approach_level_drawn


@pytest.mark.parametrize("layout", ["top_panel", "corners", "inside"])
@pytest.mark.parametrize("level", ["LPV", "LP+V", "LP", "LNAV/VNAV", "LNAV+V", "LNAV"])
def test_the_level_is_drawn_under_the_gps_source(fix, qtbot, level, layout):
    w = _mk_level(qtbot, level=level, layout=layout)
    assert _drawn(w) == (level, GREEN)
    fixmod.db.set_value("FPLAPR", 1)
    assert _drawn(w) == (level, WHITE)


def test_a_vertical_flag_holds_the_level_in_amber(fix, qtbot):
    w = _mk_level(qtbot, level="LNAV/VNAV")
    fixmod.db.set_value("FPLVFLGC", 4)
    assert _drawn(w) == ("LNAV/VNAV", AMBER)


def test_level_quality_on_the_hsi(fix, qtbot):
    w = _mk_level(qtbot)
    fixmod.db.get_item("FPLAPRLVL").old = True
    assert _drawn(w) == ("LPV", GREY)
    fixmod.db.get_item("FPLAPRLVL").old = False
    fixmod.db.get_item("FPLAPRLVL").fail = True
    assert _drawn(w) == ("XXX", RED)


@pytest.mark.parametrize("navsrc,gpssrc", [(0.0, 0), (1.0, 0), (2.0, 1)])
def test_no_level_on_a_radio_or_the_external_navigator(fix, qtbot, navsrc, gpssrc):
    w = _mk_level(qtbot, navsrc=navsrc, gpssrc=gpssrc)
    assert _drawn(w) is None


def test_no_level_without_an_approach_or_with_the_source_label_off(fix, qtbot):
    w = _mk_level(qtbot, level="")
    assert _drawn(w) is None
    fixmod.db.set_value("FPLAPRLVL", "LPV")
    assert _drawn(w) == ("LPV", GREEN)
    w.source_label_enabled = False
    assert _drawn(w) is None


def test_the_hsi_level_is_the_engine_key_not_the_procedure(fix, qtbot):
    # FPLAPRTYPE (the loaded procedure's type) changes nothing.
    _define("FPLAPRTYPE", "str", "RNAV")
    w = _mk_level(qtbot, level="LNAV+V")
    for aprtype in ("RNAV", "GPS", "LPV", ""):
        fixmod.db.set_value("FPLAPRTYPE", aprtype)
        assert _drawn(w) == ("LNAV+V", GREEN)


def test_level_state_rule():
    r = lambda v, old=False, bad=False, fail=False: (v, old, bad, fail)  # noqa: E731
    s = approach_level.level_state
    assert s(None, r(2), r(0)) is None                 # no key
    assert s(r(""), r(2), r(0)) is None                # no approach
    assert s(r("LPV"), r(2), r(0)) == ("LPV", approach_level.ACTIVE, 2)
    assert s(r("LPV"), r(1), r(0)) == ("LPV", approach_level.ARMED, 1)
    assert s(r("LPV"), r(2), r(3)) == ("LPV", approach_level.FLAGGED, 2)
    assert s(r("LPV"), r(0), r(0))[1] == approach_level.STALE
    assert s(r("LPV"), None, r(0))[1] == approach_level.STALE
    assert s(r("LPV"), r(2, bad=True), r(0))[1] == approach_level.STALE
    assert s(r("LPV"), r(2), None) == ("LPV", approach_level.ACTIVE, 2)
    assert s(r("LPV", fail=True), r(2), r(0))[1] == approach_level.FAIL
