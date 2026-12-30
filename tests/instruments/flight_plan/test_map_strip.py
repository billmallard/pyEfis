#  SPDX-License-Identifier: GPL-2.0-or-later
"""The strip at the missed approach point (GOMISS2, billmallard/pyEfis#1156).

``SUSP AT MAP`` became two lines (docs/going_missed_spike.md section 5): what
the airplane does now, ``MAP: STRAIGHT AHEAD 096°``, over what Fly the missed
does first, ``Fly the missed: right turn to BOYVA``. The header badge reads
``MAP`` there; the pilot's own SUSP keeps ``SUSP``.

The plans are KTRI RNAV 09 (a climb to 2,000 ft, then a right turn direct
BOYVA) and RNAV 05 (a climb, then straight to BUYBA), with synthetic
positions: only the coding matters here.
"""

import pytest

from pyefis.flightplan import fixbridge
from pyefis.flightplan import model as fp_model
from pyefis.instruments import flight_plan

_BOUNDS = {"float": (-1e9, 1e9), "int": (-1_000_000, 1_000_000),
           "bool": (None, None), "str": (None, None)}
_ENGINE = {
    "FPLSTATE": "int", "FPLACTLEG": "int", "FPLPHASE": "str", "FPLAPR": "int",
    "FPLINTEG": "bool", "CDISCALE": "float", "FPLCRS": "float", "FPLXTK": "float",
    "FPLCDI": "float", "FPLTF": "int", "FPLFRLAT": "float", "FPLFRLON": "float",
    "WPNAME": "str", "WPLAT": "float", "WPLON": "float", "WPFROM": "str",
    "WPNEXT": "str", "WPDIS": "float", "WPETE": "int", "FPLREMDIS": "float",
    "FPLREMETE": "int", "FPLALERT": "bool", "GPSSRC": "int",
    "FPLACTSEG": "int", "FPLSEGREM": "float", "FPLSUSPMAP": "int",
}
_BLANK = {"int": 0, "float": 0.0, "bool": False, "str": ""}


def _define(fix, key, dtype, value):
    mn, mx = _BOUNDS[dtype]
    fix.db.define_item(key, key, dtype, mn, mx, "", 0, "")
    fix.db.set_value(key, value)
    item = fix.db.get_item(key)
    item.old = item.bad = item.fail = False


def _wp(ident, lat, role="none", **leg):
    return fp_model.Waypoint(id=ident, type="fix", lat=lat, lon=-82.4, role=role, **leg)


def _plan(rwy, final, missed, segments=True):
    approach = [_wp("FAF", 36.40), _wp(f"RW{rwy}", 36.45, role="map", crs=final)]
    if not segments:
        return fp_model.FlightPlan(name="KTRI", waypoints=approach + missed)
    return fp_model.FlightPlan(name="KTRI", segments=[
        fp_model.Segment(kind="approach", ident=f"R{rwy}", legs=approach),
        fp_model.Segment(kind="missed", ident=f"R{rwy}", legs=missed)])


def _climb(crs):
    return _wp("", 36.47, pt="CA", crs=crs, alt="+2000")


RNAV09 = dict(rwy="09", final=96.0,
              missed=[_climb(96.0), _wp("BOYVA", 36.55, role="mahp", pt="DF", turn="R")])
RNAV05 = dict(rwy="05", final=50.0,
              missed=[_climb(50.0), _wp("BUYBA", 36.55, role="mahp", pt="DF")])
LEFT = dict(rwy="09", final=96.0,
            missed=[_climb(96.0), _wp("ZEBBA", 36.55, role="mahp", pt="DF", turn="L")])


def _widget(fix, qtbot, plan, susp_map=1, crs=96.0, width=649):
    for key, dtype, blank in fixbridge.route_key_specs():
        _define(fix, key, dtype, blank)
    for key, dtype in _ENGINE.items():
        _define(fix, key, dtype, _BLANK[dtype])
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.resize(width, 480)
    w._plan = plan
    w._commit()
    w._sync_plan_from_bridge()
    fix.db.set_value("FPLSTATE", 3)
    fix.db.set_value("FPLSUSPMAP", susp_map)
    fix.db.set_value("FPLACTLEG", len(plan.waypoints) - 1)
    if crs is not None:
        fix.db.set_value("FPLCRS", crs)
    w._sync_engine_from_bridge()
    return w


@pytest.mark.parametrize("proc,crs,lines", [
    (RNAV09, 96.0, ("MAP: STRAIGHT AHEAD 096°", "Fly the missed: right turn to BOYVA")),
    (LEFT, 96.0, ("MAP: STRAIGHT AHEAD 096°", "Fly the missed: left turn to ZEBBA")),
    (RNAV05, 50.0, ("MAP: STRAIGHT AHEAD 050°", "Fly the missed: straight to BUYBA")),
])
@pytest.mark.parametrize("segments", [True, False])
def test_strip_says_what_the_airplane_does_and_what_the_button_does(
        fix, qtbot, proc, crs, lines, segments):
    w = _widget(fix, qtbot, _plan(segments=segments, **proc), crs=crs)
    assert w._suspended_at_map() is True
    assert w._map_strip_lines() == lines


def test_course_is_the_engines_final_course(fix, qtbot):
    # FPLCRS is what the engine flies past the MAP, not the coded final course.
    w = _widget(fix, qtbot, _plan(**RNAV09), crs=97.4)
    assert w._map_strip_lines()[0] == "MAP: STRAIGHT AHEAD 097°"


def test_without_a_current_fplcrs_no_course(fix, qtbot):
    # Never a course worked out on the page from the plan's geometry.
    w = _widget(fix, qtbot, _plan(**RNAV05), crs=50.0)
    fix.db.get_item("FPLCRS").fail = True
    w._sync_engine_from_bridge()
    assert w._map_strip_lines() == ("MAP: STRAIGHT AHEAD", "Fly the missed: straight to BUYBA")


def test_no_missed_fix_keeps_one_line(fix, qtbot):
    w = _widget(fix, qtbot, _plan("09", 96.0, [_climb(96.0)], segments=False))
    assert w._map_strip_lines() == ("MAP: STRAIGHT AHEAD 096°", None)
    w.grab()


@pytest.mark.parametrize("susp_map,badge", [(1, "MAP"), (0, "SUSP")])
def test_header_badge_reads_map_only_at_the_maps_suspend(fix, qtbot, susp_map, badge):
    w = _widget(fix, qtbot, _plan(**RNAV09), susp_map=susp_map)
    assert w._state_badge() == badge
    assert w._badge_text() == badge


@pytest.mark.parametrize("width", [649, 480, 400])
@pytest.mark.parametrize("proc", [RNAV09, LEFT, RNAV05])
def test_every_line_fits_the_strip(fix, qtbot, monkeypatch, proc, width):
    """Each line's ink fits its half of the strip, at the page's width and
    on narrower pages (the font shrinks; it never clips)."""
    from PyQt6.QtGui import QFont, QFontInfo, QFontMetricsF
    w = _widget(fix, qtbot, _plan(**proc), width=width)
    if QFontInfo(QFont(w.font_family)).family() != w.font_family:
        pytest.skip(f"{w.font_family} is not installed: a fallback's metrics prove nothing")
    drawn = []
    real = flight_plan.FlightPlan._fitted_font

    def spy(self, p, text, width_, px):
        f = real(self, p, text, width_, px)
        drawn.append((text, width_, QFontMetricsF(f, p.device()).horizontalAdvance(text)))
        return f
    monkeypatch.setattr(flight_plan.FlightPlan, "_fitted_font", spy)
    w.grab()
    assert [t for t, _, _ in drawn] == list(w._map_strip_lines())
    for text, avail, used in drawn:
        assert used <= avail, (text, used, avail)


# --- GOMISS5: Fly the missed also sets ALT SEL (billmallard/pyEfis#1158) -----
# KTRI RNAV 09 as coded: the climb to 2000, then right direct BOYVA at or
# above 4600. MDA 2120.
MDA = 2120.0
RNAV09_ALT = dict(rwy="09", final=96.0,
                  missed=[_climb(96.0), _wp("BOYVA", 36.55, role="mahp", pt="DF", turn="R",
                                            alt="+4600")])
RNAV05_ALT = dict(rwy="05", final=50.0,
                  missed=[_climb(50.0), _wp("BUYBA", 36.55, role="mahp", pt="DF", alt="+3000")])


def _vertical(fix, w, altsel=MDA, alt=MDA, vert="ALT", vssel=0, vs=0.0):
    _define(fix, "ALTSEL", "int", int(altsel))
    _define(fix, "ALT", "float", alt)
    _define(fix, "APVERT", "str", vert)
    _define(fix, "VSSEL", "int", vssel)
    _define(fix, "VS", "float", vs)
    w._sync_engine_from_bridge()


def _press_and_answer(fix, qtbot, w, ok=True):
    """Fly the missed, and the engine's answer to its RESUME."""
    w._menu_suspend_resume()
    seq, verb = fix.db.get_item("FPLCMD").value.split(" ", 1)
    assert verb == "RESUME"
    fix.db.set_value("FPLCMDACK", int(seq) if ok else -int(seq))
    qtbot.wait(20)


def test_the_strip_says_what_the_press_will_set(fix, qtbot):
    w = _widget(fix, qtbot, _plan(**RNAV09_ALT))
    _vertical(fix, w)
    assert w._map_strip_lines() == ("MAP: STRAIGHT AHEAD 096°",
                                    "Fly the missed: right turn, ALT SEL 4600")


def test_a_straight_missed_says_straight_ahead(fix, qtbot):
    w = _widget(fix, qtbot, _plan(**RNAV05_ALT), crs=50.0)
    _vertical(fix, w)
    assert w._map_strip_lines()[1] == "Fly the missed: straight ahead, ALT SEL 3000"


def test_while_descending_the_strip_keeps_the_turn_and_names_no_altitude(fix, qtbot):
    w = _widget(fix, qtbot, _plan(**RNAV09_ALT))
    _vertical(fix, w, alt=MDA + 150, vert="VS", vssel=-700, vs=-700.0)
    assert w._map_strip_lines()[1] == "Fly the missed: right turn to BOYVA"


def test_the_fill_sets_altsel_and_says_its_source(fix, qtbot):
    w = _widget(fix, qtbot, _plan(**RNAV09_ALT))
    _vertical(fix, w)
    _press_and_answer(fix, qtbot, w)
    assert fix.db.get_item("ALTSEL").value == 4600
    assert w._message == "ALT SEL 4600: the missed approach altitude at BOYVA"


def test_gm11_pressed_in_a_vs_descent_to_the_mda_altsel_is_unchanged(fix, qtbot):
    """GM-11's test (docs/going_missed_spike.md section 6): VS -700 toward
    ALT SEL = MDA, Fly the missed pressed at the MAP. ALT SEL stays at the
    MDA, so the VS law levels there (fix-gateway tests/plugins/guidance/
    test_guidance.py flies that half, and the fill's hazard as its control)."""
    w = _widget(fix, qtbot, _plan(**RNAV09_ALT))
    _vertical(fix, w, alt=MDA + 150, vert="VS", vssel=-700, vs=-700.0)
    _press_and_answer(fix, qtbot, w)
    assert fix.db.get_item("ALTSEL").value == int(MDA)
    assert w._message == "Descending: ALT SEL left at 2120"


@pytest.mark.parametrize("altsel", [3000, 4000, 5000])
def test_gm4_a_pilot_set_altsel_above_the_airplane_is_never_changed(fix, qtbot, altsel):
    w = _widget(fix, qtbot, _plan(**RNAV09_ALT))
    _vertical(fix, w, altsel=altsel)
    assert w._map_strip_lines()[1] == "Fly the missed: right turn to BOYVA"
    _press_and_answer(fix, qtbot, w)
    assert fix.db.get_item("ALTSEL").value == altsel
    assert w._message == f"ALT SEL left at {altsel}: above the airplane"


def test_a_refused_resume_changes_nothing(fix, qtbot):
    w = _widget(fix, qtbot, _plan(**RNAV09_ALT))
    _vertical(fix, w)
    w._message = ""
    _press_and_answer(fix, qtbot, w, ok=False)
    assert fix.db.get_item("ALTSEL").value == int(MDA)


def test_never_before_the_map_the_pilots_own_resume_sets_nothing(fix, qtbot):
    # The pilot's SUSP (FPLSUSPMAP 0) is not the MAP: Resume, not Fly the missed.
    w = _widget(fix, qtbot, _plan(**RNAV09_ALT), susp_map=0)
    _vertical(fix, w)
    assert w._suspend_label() == "Resume"
    w._message = ""
    _press_and_answer(fix, qtbot, w)
    assert fix.db.get_item("ALTSEL").value == int(MDA)
    assert w._message == ""


def test_without_altsel_on_the_bus_the_strip_and_press_are_as_before(fix, qtbot):
    w = _widget(fix, qtbot, _plan(**RNAV09_ALT))
    assert w._map_strip_lines()[1] == "Fly the missed: right turn to BOYVA"
    w._message = ""
    _press_and_answer(fix, qtbot, w)
    assert w._message == ""


@pytest.mark.parametrize("width", [649, 480, 400])
@pytest.mark.parametrize("proc", [RNAV09_ALT, RNAV05_ALT])
def test_the_fill_line_fits_the_strip(fix, qtbot, monkeypatch, proc, width):
    from PyQt6.QtGui import QFont, QFontInfo, QFontMetricsF
    w = _widget(fix, qtbot, _plan(**proc), width=width)
    _vertical(fix, w)
    if QFontInfo(QFont(w.font_family)).family() != w.font_family:
        pytest.skip(f"{w.font_family} is not installed: a fallback's metrics prove nothing")
    drawn = []
    real = flight_plan.FlightPlan._fitted_font

    def spy(self, p, text, width_, px):
        f = real(self, p, text, width_, px)
        drawn.append((text, width_, QFontMetricsF(f, p.device()).horizontalAdvance(text)))
        return f
    monkeypatch.setattr(flight_plan.FlightPlan, "_fitted_font", spy)
    w.grab()
    assert [t for t, _, _ in drawn] == list(w._map_strip_lines())
    assert "ALT SEL" in drawn[1][0]
    for text, avail, used in drawn:
        assert used <= avail, (text, used, avail)
