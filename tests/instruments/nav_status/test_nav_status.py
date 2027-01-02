#  SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for the `nav_status` from-to-next chip (FP7, billmallard/pyEfis#189).

Defines the engine-output keys on the shared ``fix`` fixture directly, the
pattern ``tests/instruments/flight_plan/test_flight_plan.py`` uses (FP1's
``database/flightplan.yaml`` lives in fix-gateway).
"""

from unittest.mock import MagicMock

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtTest import QTest

import pyefis.hmi as hmi
from pyefis.instruments import nav_status
from pyefis.screens import screenbuilder_factory as factory

_DTYPES = {"FPLSTATE": "int", "FPLPHASE": "str", "WPFROM": "str",
           "WPNAME": "str", "WPNEXT": "str", "WPDIS": "float", "WPETE": "int"}
_BOUNDS = {"float": (0.0, 1e6), "int": (0, 1_000_000), "str": (None, None)}
_INITIAL = {"int": 0, "float": 0.0, "str": ""}

MAGENTA = QColor("#ff00ff")
WHITE = QColor("#ffffff")


def _define_keys(fix, keys=None):
    for key, dtype in _DTYPES.items():
        if keys is not None and key not in keys:
            continue
        mn, mx = _BOUNDS[dtype]
        fix.db.define_item(key, key, dtype, mn, mx, "", 0, "")
        fix.db.set_value(key, _INITIAL[dtype])
        item = fix.db.get_item(key)
        item.old = item.bad = item.fail = False


def _set(fix, **values):
    for key, value in values.items():
        fix.db.set_value(key, value)


def _leg(fix, state=1, **extra):
    values = dict(FPLSTATE=state, FPLPHASE="TERM", WPFROM="KSBA",
                  WPNAME="GVO", WPNEXT="RZS", WPDIS=12.43, WPETE=372)
    values.update(extra)
    _set(fix, **values)


@pytest.fixture
def chip(qtbot, fix):
    _define_keys(fix)
    widget = nav_status.NavStatus()
    qtbot.addWidget(widget)
    widget.resize(400, 40)
    return widget


def _texts(runs):
    return [t for t, _ in runs]


def _paint(widget):
    image = QImage(widget.size(), QImage.Format.Format_ARGB32)
    image.fill(0)
    widget.render(image)
    return image


# -- underscores ------------------------------------------------------------
def test_no_plan_draws_underscores_and_no_badge(chip):
    badge, runs, data, stale = chip.fields()
    assert badge is None
    assert _texts(runs) == ["____", ">", "____", ">", "____"]
    assert data == []  # nothing to measure without an active leg
    assert not stale


def test_no_plan_ignores_leftover_idents(chip, fix):
    # The engine clears the idents on NONE, but a chip must not trust that:
    # FPLSTATE is the authority on "is there an active leg".
    _leg(fix, state=0)
    _, runs, _, _ = chip.fields()
    assert _texts(runs) == ["____", ">", "____", ">", "____"]


def test_underscores_are_never_magenta(chip, fix):
    assert {c.name() for _, c in chip.fields()[1]} == {WHITE.name()}
    _leg(fix, WPNAME="")
    assert chip.fields()[1][2] == ("____", WHITE)


def test_missing_next_is_underscores_on_the_last_leg(chip, fix):
    _leg(fix, WPNEXT="")
    _, runs, _, _ = chip.fields()
    assert _texts(runs) == ["KSBA", ">", "GVO", ">", "____"]


def test_construct_with_no_gateway_keys_never_raises(qtbot, fix):
    widget = nav_status.NavStatus()
    qtbot.addWidget(widget)
    widget.resize(300, 30)
    assert not widget.available
    badge, runs, data, _ = widget.fields()
    assert badge is None
    assert _texts(runs) == ["____", ">", "____", ">", "____"]
    _paint(widget)  # paints, does not raise


def test_partial_keys_draw_what_exists(qtbot, fix):
    _define_keys(fix, keys={"FPLSTATE", "WPNAME"})
    _set(fix, FPLSTATE=1, WPNAME="GVO")
    widget = nav_status.NavStatus()
    qtbot.addWidget(widget)
    assert not widget.available
    badge, runs, data, _ = widget.fields()
    assert badge == "LEG"
    assert _texts(runs) == ["____", ">", "GVO", ">", "____"]
    assert data == []


# -- idents, colours, badge ---------------------------------------------------
def test_synthetic_plan_idents_and_colours(chip, fix):
    _leg(fix)
    badge, runs, data, stale = chip.fields()
    assert badge == "LEG"
    assert _texts(runs) == ["KSBA", ">", "GVO", ">", "RZS"]
    colours = [c for _, c in runs]
    assert colours[2] == MAGENTA          # TO waypoint: active colour
    assert colours[0] == WHITE and colours[4] == WHITE
    assert data == [("12.4 NM", WHITE), ("0:06", WHITE),
                    ("TERM", nav_status._PHASE)]
    assert not stale


@pytest.mark.parametrize("state,label", [(1, "LEG"), (2, "DIRECT"), (3, "SUSP"),
                                         (4, "OBS")])
def test_badge_follows_fplstate(chip, fix, state, label):
    _leg(fix, state=state)
    assert chip.fields()[0] == label


def test_obs_keeps_the_from_to_next_idents(chip, fix):
    """GPS OBS (FPLSTATE = 4, OBS3) still has a TO waypoint: the chip shows
    it, as for SUSP, rather than the no-active-leg underscores."""
    _leg(fix, state=4)
    _, runs, _, _ = chip.fields()
    assert _texts(runs)[0::2] == ["KSBA", "GVO", "RZS"]


@pytest.mark.parametrize("state", sorted(nav_status.STATE_LABELS))
def test_every_badge_paints(chip, fix, state):
    """Every badge has a colour: OBS once raised KeyError in paintEvent, which
    ends the display (AER-6293). pytest-qt fails the test on that exception."""
    _leg(fix, state=state)
    assert chip.fields()[0] in nav_status._BADGE_COLORS
    _paint(chip)


def test_a_badge_with_no_colour_still_paints(chip, fix, monkeypatch):
    monkeypatch.setitem(nav_status.STATE_LABELS, 7, "WIDGET")
    _leg(fix, state=7)
    assert chip.fields()[0] == "WIDGET"
    _paint(chip)


@pytest.mark.parametrize("susp_map,badge", [(1, "MAP"), (0, "SUSP"), (None, "SUSP")])
def test_suspended_at_the_map_reads_map(qtbot, fix, susp_map, badge):
    """GOMISS2: while the engine says it is suspended at the MAP the badge
    reads MAP; the pilot's own SUSP, and a gateway without FPLSUSPMAP, keep
    SUSP."""
    _define_keys(fix)
    if susp_map is not None:
        fix.db.define_item("FPLSUSPMAP", "FPLSUSPMAP", "int", 0, 1, "", 0, "")
        fix.db.set_value("FPLSUSPMAP", susp_map)
        item = fix.db.get_item("FPLSUSPMAP")
        item.old = item.bad = item.fail = False
    widget = nav_status.NavStatus()
    qtbot.addWidget(widget)
    widget.resize(400, 40)
    _leg(fix, state=3)
    assert widget.fields()[0] == badge
    assert badge in nav_status._BADGE_COLORS
    _paint(widget)


def test_map_badge_is_only_for_a_suspend(qtbot, fix):
    # FPLSUSPMAP still 1 for a moment after RESUME: FPLSTATE already LEG.
    _define_keys(fix)
    fix.db.define_item("FPLSUSPMAP", "FPLSUSPMAP", "int", 0, 1, "", 0, "")
    fix.db.set_value("FPLSUSPMAP", 1)
    widget = nav_status.NavStatus()
    qtbot.addWidget(widget)
    _leg(fix, state=1)
    assert widget.fields()[0] == "LEG"


@pytest.mark.parametrize("state", [0, 5, 9])
def test_no_obs_badge_from_any_other_state(chip, fix, state):
    """OBS is shown from FPLSTATE = 4 only; nothing else reads as OBS."""
    _leg(fix, state=state)
    assert chip.fields()[0] != "OBS"


def test_colour_options_apply(chip, fix):
    _leg(fix)
    chip.active_color = "#00ffff"
    chip.text_color = "#ffff00"
    _, runs, _, _ = chip.fields()
    assert runs[2][1] == QColor("#00ffff")
    assert runs[0][1] == QColor("#ffff00")


def test_active_ident_is_painted_magenta(chip, fix):
    # Pixel-level check that fields() is what paintEvent draws: a magenta
    # pixel exists only once a TO ident is on the chip.
    def has_magenta(image):
        for x in range(image.width()):
            for y in range(image.height()):
                c = image.pixelColor(x, y)
                if c.red() > 200 and c.blue() > 200 and c.green() < 60:
                    return True
        return False

    # Wide enough that the glyphs stay a few pixels tall with the procedure
    # and turn fields in the template, on a host with no fonts.
    chip.resize(600, 40)
    assert not has_magenta(_paint(chip))
    _leg(fix)
    assert has_magenta(_paint(chip))


@pytest.mark.parametrize("size", [(600, 48), (120, 40)])
def test_long_content_shrinks_to_fit(chip, fix, size, monkeypatch):
    # Idents wider than the sizing template must shrink the text further
    # rather than overrun. A one-character template makes the live content
    # decisively wider than it whatever font the test host resolves.
    monkeypatch.setattr(nav_status, "TEMPLATE_IDENT", "W")
    _leg(fix, state=2, WPFROM="WWWWWW", WPNAME="WWWWWW", WPNEXT="WWWWWW",
         WPDIS=888.8, WPETE=36000, FPLPHASE="VECTORS")
    _set(fix, FPLPHASE="0.30 NM")
    chip.resize(*size)
    device = QImage(chip.size(), QImage.Format.Format_ARGB32)
    avail = chip.width() - 2 * chip.height() * 0.15
    badge, runs, data, _ = chip.fields()
    px = chip._fit_px(device, avail, chip.height(), badge, runs, data)
    from PyQt6.QtGui import QFontMetricsF
    _, right = chip._layout(QFontMetricsF(chip._font(px), device), badge, runs, data)
    assert right <= avail or px == 4.0
    _paint(chip)


def test_font_size_is_stable_across_content(chip, fix):
    # Sized to the worst-case template, not the live text: the idents, badge
    # and phase changing in flight must not make the chip's text jump size.
    from PyQt6.QtGui import QImage
    device = QImage(chip.size(), QImage.Format.Format_ARGB32)
    avail = chip.width() - 2 * chip.height() * 0.15

    def px():
        badge, runs, data, _ = chip.fields()
        return chip._fit_px(device, avail, chip.height(), badge, runs, data)

    sizes = {px()}
    _leg(fix)
    sizes.add(px())
    _leg(fix, state=2, WPFROM="", FPLPHASE="0.30 NM")
    sizes.add(px())
    assert len(sizes) == 1


# -- optional fields and quality ----------------------------------------------
def test_distance_and_ete_options_hide_fields(chip, fix):
    _leg(fix)
    chip.show_distance = False
    chip.show_ete = False
    chip.show_phase = False
    assert chip.fields()[2] == []


def test_ete_bad_draws_dashes(chip, fix):
    _leg(fix)
    fix.db.get_item("WPETE").bad = True
    data = chip.fields()[2]
    assert ("--:--", nav_status._GREY) in data


def test_distance_bad_is_greyed(chip, fix):
    _leg(fix)
    fix.db.get_item("WPDIS").bad = True
    assert chip.fields()[2][0] == ("12.4 NM", nav_status._GREY)


def test_fail_draws_red_xxx(chip, fix):
    _leg(fix)
    fix.db.get_item("WPDIS").fail = True
    fix.db.get_item("WPETE").fail = True
    data = chip.fields()[2]
    assert data[0] == ("XXX", nav_status._FAIL)
    assert data[1] == ("XXX", nav_status._FAIL)


def test_position_lost_blank_idents_with_failed_data(chip, fix):
    # What the engine actually publishes when it loses position: the state
    # stays, the idents are cleared WITHOUT a flag, distance/time fail.
    _leg(fix, WPFROM="", WPNAME="", WPNEXT="", WPDIS=0.0, WPETE=0, FPLPHASE="")
    fix.db.get_item("WPDIS").fail = True
    fix.db.get_item("WPETE").fail = True
    badge, runs, data, _ = chip.fields()
    assert badge == "LEG"
    assert _texts(runs) == ["____", ">", "____", ">", "____"]
    assert data == [("XXX", nav_status._FAIL), ("XXX", nav_status._FAIL)]


def test_old_state_greys_the_whole_chip(chip, fix):
    _leg(fix)
    fix.db.get_item("FPLSTATE").old = True
    badge, runs, data, stale = chip.fields()
    assert stale
    assert {c.name() for _, c in runs + data} == {nav_status._GREY.name()}


def test_loi_phase_is_yellow(chip, fix):
    _leg(fix, FPLPHASE="LOI")
    assert chip.fields()[2][-1] == ("LOI", nav_status._PHASE_LOI)


def test_vectors_leg_shows_no_distance_or_time(chip, fix):
    # The engine publishes WPDIS=0 / WPETE=0 with no flag on a vector leg
    # (it does not invent a distance); the chip must not show "0.0 NM".
    _leg(fix, FPLPHASE="VECTORS", WPDIS=0.0, WPETE=0, WPNEXT="")
    assert chip.fields()[2] == [("VECTORS", nav_status._PHASE)]


def test_heading_leg_shows_no_distance_or_time(chip, fix):
    # MISSHDG1: on a heading leg the engine flags WPDIS/WPETE failed (no
    # path); the chip says HEADING, not a red XXX for a lost position.
    _leg(fix, FPLPHASE="HEADING", WPNAME="", WPNEXT="BZM")
    fix.db.get_item("WPDIS").fail = True
    fix.db.get_item("WPETE").fail = True
    assert chip.fields()[2] == [("HEADING", nav_status._PHASE)]


@pytest.mark.parametrize("nm,text", [(0.04, "0.0 NM"), (99.94, "99.9 NM"),
                                     (100.0, "100 NM"), (1234.4, "1234 NM")])
def test_distance_format(nm, text):
    assert nav_status.format_distance(nm) == text


@pytest.mark.parametrize("s,text", [(0, "0:00"), (372, "0:06"), (3600, "1:00"),
                                    (36059, "10:00")])
def test_ete_format(s, text):
    assert nav_status.format_ete(s) == text


def test_value_change_repaints(chip, fix):
    chip.update = MagicMock()
    _set(fix, WPNAME="RZS")
    assert chip.update.called


# -- tap -> verb --------------------------------------------------------------
@pytest.fixture
def actions(monkeypatch):
    a = MagicMock()
    monkeypatch.setattr(hmi, "actions", a)
    return a


def test_tap_fires_flightplan_page_fpl(chip, actions):
    QTest.mouseClick(chip, Qt.MouseButton.LeftButton)
    actions.trigger.assert_called_once_with("flightplan page", "fpl")


def test_tap_targets_hmi_group(chip, actions):
    chip.hmi_group = "nav"
    QTest.mouseClick(chip, Qt.MouseButton.LeftButton)
    actions.trigger.assert_called_once_with("flightplan page", "fpl nav")


def test_tap_switches_screen_first(chip, actions):
    chip.tap_screen = "FLIGHTPLAN"
    QTest.mouseClick(chip, Qt.MouseButton.LeftButton)
    assert [c.args for c in actions.trigger.call_args_list] == [
        ("show screen", "FLIGHTPLAN"), ("flightplan page", "fpl")]


def test_tap_reaches_a_real_flight_plan_page_signal(chip, monkeypatch):
    # End to end through the real ActionClass: the verb the chip fires is a
    # registered action, so a flight_plan instrument's _act_page receives it.
    from pyefis.hmi.actionclass import ActionClass
    real = ActionClass()
    monkeypatch.setattr(hmi, "actions", real)
    got = []
    real.flightplanPage.connect(got.append)
    QTest.mouseClick(chip, Qt.MouseButton.LeftButton)
    assert got == ["fpl"]


def test_tap_without_hmi_is_a_no_op(chip, monkeypatch):
    monkeypatch.setattr(hmi, "actions", None)
    QTest.mouseClick(chip, Qt.MouseButton.LeftButton)  # does not raise


# -- the loaded procedure and the coded turn (PA9) ----------------------------
from datetime import date

from pyefis.flightplan import airac

AMBER = QColor(255, 176, 0)
# AIRAC 2611 is current from 2026-10-29 until 2026-11-26.
DURING_2611 = date(2026, 11, 14)
AFTER_2611 = date(2026, 11, 26)


def _define_pa9_keys(fix):
    for key in ("FPLAPRTYPE", "FPLDBCYC", "FPLTURN"):
        fix.db.define_item(key, key, "str", None, None, "", 0, "")
        fix.db.set_value(key, "")
        item = fix.db.get_item(key)
        item.old = item.bad = item.fail = False


@pytest.fixture
def pa9_chip(qtbot, fix):
    _define_keys(fix)
    _define_pa9_keys(fix)
    widget = nav_status.NavStatus()
    qtbot.addWidget(widget)
    widget.resize(800, 40)
    return widget


def test_approach_type_and_cycle_are_shown(pa9_chip, fix, monkeypatch):
    monkeypatch.setattr(airac, "utc_today", lambda: DURING_2611)
    _leg(fix)
    _set(fix, FPLAPRTYPE="RNAV", FPLDBCYC="2611")
    _, _, data, _ = pa9_chip.fields()
    assert ("RNAV 2611", WHITE) in data


def test_an_expired_cycle_is_named_in_amber(pa9_chip, fix, monkeypatch):
    # Guardrail 3: expired procedure data is annunciated on the approach,
    # naming the cycle -- the chip still shows the leg it is flying.
    monkeypatch.setattr(airac, "utc_today", lambda: AFTER_2611)
    _leg(fix)
    _set(fix, FPLAPRTYPE="RNAV", FPLDBCYC="2611")
    badge, runs, data, _ = pa9_chip.fields()
    assert ("RNAV 2611 EXPIRED", AMBER) in data
    assert badge == "LEG" and _texts(runs)[2] == "GVO"


def test_a_departure_alone_shows_its_cycle(pa9_chip, fix, monkeypatch):
    monkeypatch.setattr(airac, "utc_today", lambda: AFTER_2611)
    _leg(fix)
    _set(fix, FPLDBCYC="2611")
    _, _, data, _ = pa9_chip.fields()
    assert ("2611 EXPIRED", AMBER) in data


def test_no_procedure_no_plan_or_option_off_shows_nothing(pa9_chip, fix):
    _leg(fix)
    _, _, data, _ = pa9_chip.fields()
    assert not any("2611" in t for t, _ in data)
    _set(fix, FPLAPRTYPE="RNAV", FPLDBCYC="2611", FPLSTATE=0)
    _, _, data, _ = pa9_chip.fields()
    assert not any("2611" in t for t, _ in data)
    _set(fix, FPLSTATE=1)
    pa9_chip.show_procedure = False
    _, _, data, _ = pa9_chip.fields()
    assert not any("2611" in t for t, _ in data)


@pytest.mark.parametrize("value, text", [("L", "TURN L"), ("R", "TURN R"), ("", None)])
def test_fplturn_is_annunciated_from_the_key(pa9_chip, fix, value, text):
    _leg(fix)
    _set(fix, FPLTURN=value)
    _, _, data, _ = pa9_chip.fields()
    turns = [t for t, _ in data if t.startswith("TURN")]
    assert turns == ([text] if text else [])
    pa9_chip.show_turn = False
    _, _, data, _ = pa9_chip.fields()
    assert not any(t.startswith("TURN") for t, _ in data)


def test_a_gateway_without_the_pa9_keys_keeps_the_chip(chip, fix):
    # No FPLAPRTYPE/FPLDBCYC/FPLTURN defined: available, nothing extra drawn.
    assert chip.available
    _leg(fix)
    _, _, data, _ = chip.fields()
    assert [t for t, _ in data] == ["12.4 NM", "0:06", "TERM"]


def test_a_current_procedure_does_not_change_the_font_size(pa9_chip, fix, monkeypatch):
    monkeypatch.setattr(airac, "utc_today", lambda: AFTER_2611)
    device = QImage(pa9_chip.size(), QImage.Format.Format_ARGB32)
    avail = pa9_chip.width() - 2 * pa9_chip.height() * 0.15

    def px():
        badge, runs, data, _ = pa9_chip.fields()
        return pa9_chip._fit_px(device, avail, pa9_chip.height(), badge, runs, data)

    monkeypatch.setattr(airac, "utc_today", lambda: DURING_2611)
    _leg(fix)
    sizes = {px()}
    _set(fix, FPLAPRTYPE="RNAV", FPLDBCYC="2611", FPLTURN="L")
    sizes.add(px())
    assert len(sizes) == 1
    # An expired cycle may shrink the text, never overrun the chip.
    monkeypatch.setattr(airac, "utc_today", lambda: AFTER_2611)
    _set(fix, FPLAPRTYPE="LOCBC")
    badge, runs, data, _ = pa9_chip.fields()
    from PyQt6.QtGui import QFontMetricsF
    _, right = pa9_chip._layout(QFontMetricsF(pa9_chip._font(px()), device), badge, runs, data)
    assert right <= avail
    _paint(pa9_chip)


# -- registry ------------------------------------------------------------------
def test_registry_builds_nav_status(qtbot, fix):
    spec = factory.REGISTRY["nav_status"]
    widget = spec.builder(None, {"options": {}})
    qtbot.addWidget(widget)
    assert isinstance(widget, nav_status.NavStatus)
    for prop in spec.properties:
        assert getattr(widget, prop.name) == prop.default


# -- approach service level (VNAV3, billmallard/pyEfis#619) ---------------------
GREEN = QColor("#00ff00")
YELLOW = QColor("#ffff00")
GREY = QColor("#808080")
RED = QColor("#ff0000")
LEVELS = ("LPV", "LP+V", "LP", "LNAV/VNAV", "LNAV+V", "LNAV")


def _define_vnav3_keys(fix):
    for key, dtype in (("FPLAPRLVL", "str"), ("FPLAPR", "int"),
                       ("FPLVFLGC", "int")):
        mn, mx = _BOUNDS[dtype] if dtype != "int" else (0, 6)
        fix.db.define_item(key, key, dtype, mn, mx, "", 0, "")
        fix.db.set_value(key, _INITIAL[dtype])
        item = fix.db.get_item(key)
        item.old = item.bad = item.fail = False


@pytest.fixture
def vnav3_chip(qtbot, fix):
    _define_keys(fix)
    _define_pa9_keys(fix)
    _define_vnav3_keys(fix)
    widget = nav_status.NavStatus()
    qtbot.addWidget(widget)
    widget.resize(800, 40)
    return widget


@pytest.mark.parametrize("level", LEVELS)
def test_active_level_replaces_the_lnav_phase_in_green(vnav3_chip, fix, level):
    _leg(fix, FPLPHASE="LNAV")
    _set(fix, FPLAPR=2, FPLAPRLVL=level)
    _, _, data, _ = vnav3_chip.fields()
    assert data[2:] == [(level, GREEN)]


@pytest.mark.parametrize("level", LEVELS)
def test_armed_level_is_white_beside_the_phase(vnav3_chip, fix, level):
    _leg(fix, FPLPHASE="TERM")
    _set(fix, FPLAPR=1, FPLAPRLVL=level)
    _, _, data, _ = vnav3_chip.fields()
    assert data[2:] == [("TERM", GREEN), (level, WHITE)]


@pytest.mark.parametrize("cause", range(1, 7))
def test_a_vertical_flag_holds_the_level_and_draws_it_yellow(vnav3_chip, fix, cause):
    # Hold and flag (Bill, 2026-12-15): the level stays; the chip says it is
    # flagged. Cause 2 drops FPLAPR to 1 (lateral integrity, phase LOI).
    _leg(fix, FPLPHASE="LNAV")
    _set(fix, FPLAPR=2, FPLAPRLVL="LPV", FPLVFLGC=cause)
    _, _, data, _ = vnav3_chip.fields()
    assert data[2:] == [("LPV", YELLOW)]
    _set(fix, FPLAPR=1, FPLPHASE="LOI")
    _, _, data, _ = vnav3_chip.fields()
    assert data[2:] == [("LOI", YELLOW), ("LPV", YELLOW)]


def test_the_level_follows_the_engine_key_and_never_the_procedure(vnav3_chip, fix):
    # The annunciation is FPLAPRLVL's text: the loaded procedure's type, name
    # and minima (FPLAPRTYPE, the record) change nothing, and an empty
    # FPLAPRLVL on an RNAV approach annunciates no level, whatever it publishes.
    _leg(fix, FPLPHASE="LNAV")
    _set(fix, FPLAPR=2, FPLAPRTYPE="RNAV", FPLDBCYC="2611", FPLAPRLVL="LNAV+V")
    _, _, data, _ = vnav3_chip.fields()
    assert ("LNAV+V", GREEN) in data
    for aprtype in ("RNAV", "GPS", "LPV", "LNAV/VNAV", "ILS", ""):
        _set(fix, FPLAPRTYPE=aprtype)
        _, _, data, _ = vnav3_chip.fields()
        assert [t for t, _ in data if t in LEVELS + ("LNAV+V",)] == ["LNAV+V"]
    _set(fix, FPLAPRLVL="", FPLAPRTYPE="RNAV")
    _, _, data, _ = vnav3_chip.fields()
    assert ("LNAV", GREEN) in data          # the engine's phase, as before VNAV3
    assert not any(t in ("LPV", "LNAV/VNAV", "LNAV+V") for t, _ in data)


def test_the_chip_reads_no_procedure_record():
    # The level must come from the bus: nav_status imports none of the
    # procedure modules that hold the record or its minima.
    import inspect
    src = inspect.getsource(nav_status)
    for module in ("procedures", "proc_load", "procedures_pack", "cifp"):
        assert "import %s" % module not in src
        assert ".%s import" % module not in src


def test_level_quality(vnav3_chip, fix):
    _leg(fix, FPLPHASE="LNAV")
    _set(fix, FPLAPR=2, FPLAPRLVL="LPV")
    fix.db.get_item("FPLAPRLVL").old = True
    _, _, data, _ = vnav3_chip.fields()
    assert data[2:] == [("LPV", GREY)]
    fix.db.get_item("FPLAPRLVL").old = False
    fix.db.get_item("FPLAPR").bad = True
    _, _, data, _ = vnav3_chip.fields()
    assert data[2:] == [("LPV", GREY)]
    fix.db.get_item("FPLAPR").bad = False
    fix.db.get_item("FPLAPRLVL").fail = True
    _, _, data, _ = vnav3_chip.fields()
    assert data[2:] == [("LNAV", GREEN), ("XXX", RED)]


def test_no_level_without_a_plan_or_with_show_phase_off(vnav3_chip, fix):
    _leg(fix, FPLPHASE="LNAV", FPLSTATE=0)
    _set(fix, FPLAPR=2, FPLAPRLVL="LPV")
    _, _, data, _ = vnav3_chip.fields()
    assert not any(t == "LPV" for t, _ in data)
    _set(fix, FPLSTATE=1)
    vnav3_chip.show_phase = False
    _, _, data, _ = vnav3_chip.fields()
    assert not any(t in ("LPV", "LNAV") for t, _ in data)


def test_a_gateway_without_the_vnav3_keys_shows_the_phase_as_before(pa9_chip, fix):
    _leg(fix, FPLPHASE="LNAV")
    _, _, data, _ = pa9_chip.fields()
    assert data[2:] == [("LNAV", GREEN)]


def test_the_longest_level_fits_the_chip(vnav3_chip, fix, monkeypatch):
    monkeypatch.setattr(airac, "utc_today", lambda: DURING_2611)
    _leg(fix, FPLPHASE="TERM")
    _set(fix, FPLAPR=1, FPLAPRLVL="LNAV/VNAV", FPLAPRTYPE="RNAV",
         FPLDBCYC="2611", FPLTURN="L")
    device = QImage(vnav3_chip.size(), QImage.Format.Format_ARGB32)
    avail = vnav3_chip.width() - 2 * vnav3_chip.height() * 0.15
    badge, runs, data, _ = vnav3_chip.fields()
    px = vnav3_chip._fit_px(device, avail, vnav3_chip.height(), badge, runs, data)
    from PyQt6.QtGui import QFontMetricsF
    _, right = vnav3_chip._layout(QFontMetricsF(vnav3_chip._font(px), device),
                                  badge, runs, data)
    assert right <= avail
    _paint(vnav3_chip)


def test_only_the_engines_active_approach_phase_gives_way_to_the_level(vnav3_chip, fix):
    # The level replaces the phase only where the engine says LNAV (its label
    # for an active approach). Any other phase on an active approach -- LOI
    # under lost lateral integrity -- stays, with the level beside it.
    _leg(fix, FPLPHASE="LOI")
    _set(fix, FPLAPR=2, FPLAPRLVL="LNAV/VNAV")
    _, _, data, _ = vnav3_chip.fields()
    assert data[2:] == [("LOI", YELLOW), ("LNAV/VNAV", GREEN)]
