#  SPDX-License-Identifier: GPL-2.0-or-later
"""Hold... on any fix (HOLDFIX1, AER-6210): the row and segment-fix menus
open a hold editor in clearance form, Insert puts an ``HM`` slot after the
fix on the bus, and the FPL menu's suspend item reads "Exit hold" and sends
RESUME while an ``HM`` hold is flown.

The inserted route is also loaded on the fix-gateway engine itself, from
the checkout CI fetches (``FIXGW_FLIGHTPLAN_ENGINE``; locally
``FIX_GATEWAY_SRC``), and flown into the hold.

Route: AAA (34N 120W), BBB (a VOR 50 nm east), CCC. The hold is at BBB.
"""

import time
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QPoint, Qt

from pyefis.flightplan import fixbridge, geo, hold, vocab
from pyefis.flightplan import model as fp_model
from pyefis.instruments import flight_plan
from tests.instruments.test_map_hold_entry import engine_mod  # noqa: F401 (fixture)

BEELINK = SimpleNamespace(screenWidth=1920, screenHeight=1080, screenDiagonalInches=21.5)
MAGVAR = 12.0

_BOUNDS = {"float": (-1e9, 1e9), "int": (-1_000_000, 1_000_000),
           "bool": (None, None), "str": (None, None)}
_ENGINE = {
    "FPLSTATE": "int", "FPLACTLEG": "int", "FPLPHASE": "str", "FPLAPR": "int",
    "FPLINTEG": "bool", "CDISCALE": "float", "FPLCRS": "float", "FPLXTK": "float",
    "FPLCDI": "float", "FPLTF": "int", "FPLFRLAT": "float", "FPLFRLON": "float",
    "WPNAME": "str", "WPLAT": "float", "WPLON": "float", "WPFROM": "str",
    "WPNEXT": "str", "WPDIS": "float", "WPETE": "int", "FPLREMDIS": "float",
    "FPLREMETE": "int", "FPLALERT": "bool", "GPSSRC": "int",
    "FPLACTSEG": "int", "FPLSEGREM": "float", "MAGVAR": "float",
}
_BLANK = {"int": 0, "float": 0.0, "bool": False, "str": ""}

A = fp_model.Waypoint(id="AAA", type="fix", lat=34.0, lon=-120.0)
B = fp_model.Waypoint(id="BBB", type="vor", lat=34.0, lon=-119.0)
C = fp_model.Waypoint(id="CCC", type="fix", lat=34.5, lon=-118.5)
D = fp_model.Waypoint(id="DDD", type="fix", lat=35.0, lon=-118.0)


def _define(fix, key, dtype, value):
    mn, mx = _BOUNDS[dtype]
    fix.db.define_item(key, key, dtype, mn, mx, "", 0, "")
    fix.db.set_value(key, value)
    item = fix.db.get_item(key)
    item.bad = item.fail = False


def _set(fix, key, value):
    fix.db.set_value(key, value)
    item = fix.db.get_item(key)
    item.fail = item.old = item.bad = False


@pytest.fixture()
def page(fix, qtbot, monkeypatch):
    for key, dtype, blank in fixbridge.route_key_specs():
        _define(fix, key, dtype, blank)
    for key, dtype in _ENGINE.items():
        _define(fix, key, dtype, _BLANK[dtype])
    for key in ("LAT", "LONG", "ALT"):
        _define(fix, key, "float", 0.0)
    _set(fix, "MAGVAR", MAGVAR)
    _set(fix, "LAT", 34.0)
    _set(fix, "LONG", -120.3)
    _set(fix, "ALT", 6000.0)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.parent = SimpleNamespace(parent=BEELINK)
    w.resize(649, 993)
    w._plan = fp_model.FlightPlan(name="TEST", segments=[
        fp_model.waypoint_segment(A), fp_model.waypoint_segment(B),
        fp_model.waypoint_segment(C)])
    w._commit()
    sent = []
    monkeypatch.setattr(w._bridge, "command",
                        lambda verb, arg=None, on_ack=None: sent.append((verb, arg)))
    w.sent = sent
    w.fixdb = fix
    return w


def _menu_labels(w):
    """The labels a menu paints, read off its tap targets' callbacks."""
    w._tap_targets, w._tap_kinds = [], []
    captured = []
    real = w._paint_menu_list

    def spy(p, ww, hh, items, *a, **k):
        captured.extend(label for label, _ in items)
        return real(p, ww, hh, items, *a, **k)
    w._paint_menu_list = spy
    try:
        w.grab()
    finally:
        del w._paint_menu_list
    return captured


def _slot(fix, n, name):
    return fix.db.get_item(fixbridge._slot_key(n, name)).value


# -- the menus --------------------------------------------------------------

def test_row_menu_offers_hold_on_a_fix_but_not_on_a_hold(page):
    page._open_row_menu(1)
    assert "Hold..." in _menu_labels(page)
    page._row_menu_hold()
    page._hold_insert()
    page._open_row_menu(1)
    assert "Hold..." not in _menu_labels(page)   # BBB already holds
    page._open_row_menu(2)
    assert "Hold..." not in _menu_labels(page)   # the hold row itself
    page._close_row_menu()


def test_segment_fix_menu_offers_hold_and_remove_hold(page):
    page._plan = fp_model.FlightPlan(name="T", segments=[
        fp_model.Segment(kind="airway", ident="V27", legs=[A, B, C, D])])
    page._commit()
    page._open_seg_fix_menu(1)
    labels = _menu_labels(page)
    assert "Hold..." in labels and "Remove Hold" not in labels
    page._seg_fix_hold()
    assert page._hold_edit["fix"] == "BBB"
    page._hold_insert()
    assert [w.id for w in page._plan.segments[0].legs] == ["AAA", "BBB", "BBB", "CCC", "DDD"]
    page._open_seg_fix_menu(2)
    labels = _menu_labels(page)
    assert "Remove Hold" in labels and "Hold..." not in labels
    page._seg_fix_remove_hold()
    assert [w.id for w in page._plan.segments[0].legs] == ["AAA", "BBB", "CCC", "DDD"]
    assert page.fixdb.db.get_item("FPLCOUNT").value == 4


# -- the editor's defaults --------------------------------------------------

def test_editor_defaults_to_holding_as_you_arrive(page):
    page._open_row_menu(1)
    page._row_menu_hold()
    e = page._hold_edit
    back = geo.initial_bearing(B.lat, B.lon, A.lat, A.lon)
    arrive_mag = (back + 180.0 + MAGVAR) % 360.0
    assert e["ref"] == "inbound" and e["course"] == pytest.approx(arrive_mag)
    # Arriving eastbound (about 102 mag), the pattern lies to the west.
    assert e["direction"] == hold.nearest_direction(arrive_mag + 180.0) == "W"
    assert (e["turn"], e["leg"], e["unit"]) == ("R", 1.0, "MIN")
    page.grab()


def test_leg_time_default_follows_the_altitude(page):
    _set(page.fixdb, "ALT", 14000.0)
    page._open_hold_editor(1)
    assert page._hold_edit["leg"] == 1.0
    _set(page.fixdb, "ALT", 16500.0)
    page._open_hold_editor(1)
    assert page._hold_edit["leg"] == 1.5
    page.fixdb.db.get_item("ALT").fail = True
    page._open_hold_editor(1)
    assert page._hold_edit["leg"] == 1.0


def test_no_leg_into_the_first_fix_and_no_position_holds_north(page):
    page.fixdb.db.get_item("LAT").fail = True
    page._open_hold_editor(0)
    e = page._hold_edit
    assert (e["direction"], e["ref"], e["course"]) == ("N", "radial", 0.0)


# -- entering the clearance ---------------------------------------------------

def test_the_briefs_clearance_inserts_its_hm_slot(page):
    # "Hold southeast of BBB on the 130 radial, left turns, 10-mile legs."
    page._open_hold_editor(1)
    page._hold_set_direction("SE")
    page._hold_toggle_ref()                       # inbound -> radial
    assert page._hold_edit["ref"] == "radial"
    page._hold_edit_course()
    assert page._modal["title"] == "RADIAL"
    page._modal["value"] = "130"
    page._modal_enter()
    page._hold_set_turn("L")
    page._hold_toggle_unit()                      # MIN -> NM
    page._hold_edit_leg()
    page._modal["value"] = "10"
    page._modal_enter()
    text, _ = page._hold_summary()
    assert text == "INBOUND 310°  L TURNS  10 NM"
    page.grab()
    page._hold_insert()
    fix = page.fixdb
    assert page._hold_edit is None
    assert fix.db.get_item("FPLCOUNT").value == 4
    assert [_slot(fix, n, "ID") for n in range(1, 5)] == ["AAA", "BBB", "BBB", "CCC"]
    assert (_slot(fix, 3, "PT"), _slot(fix, 3, "CRS"), _slot(fix, 3, "TURN"),
            _slot(fix, 3, "DST")) == ("HM", 310.0, "L", 10.0)
    assert (_slot(fix, 3, "LAT"), _slot(fix, 3, "LON")) == (B.lat, B.lon)
    assert _slot(fix, 3, "FLAGS") == 0
    assert _slot(fix, 3, "SGI") == 3     # its own waypoint row


def test_minutes_go_on_the_bus_as_distance_at_the_hold_speed(page):
    page.hold_speed_kt = 120.0
    _set(page.fixdb, "ALT", 16000.0)
    page._open_hold_editor(1)
    page._hold_insert()
    assert _slot(page.fixdb, 3, "DST") == hold.minutes_to_nm(1.5, 120.0) == 3.0


def test_the_inbound_course_on_the_bus_is_magnetic(page):
    page._open_hold_editor(1)
    arrive_mag = page._hold_edit["course"]
    page._hold_insert()
    assert _slot(page.fixdb, 3, "CRS") == pytest.approx(round(arrive_mag, 1))


def test_unit_and_reference_toggles_keep_the_hold(page):
    page._open_hold_editor(1)
    page._hold_toggle_unit()
    assert (page._hold_edit["unit"], page._hold_edit["leg"]) == ("NM", 1.5)
    page._hold_toggle_unit()
    assert (page._hold_edit["unit"], page._hold_edit["leg"]) == ("MIN", 1.0)
    before = page._hold_resolve()[0].crs
    page._hold_toggle_ref()
    assert page._hold_resolve()[0].crs == pytest.approx(before)


def test_a_new_direction_moves_an_untyped_course_but_not_a_typed_one(page):
    page._open_hold_editor(1)
    page._hold_set_direction("N")
    assert page._hold_resolve()[0].crs == pytest.approx(180.0)
    page._hold_edit_course()
    page._modal["value"] = "170"
    page._modal_enter()                            # inbound 170: north side
    page._hold_set_direction("E")
    wp, error = page._hold_resolve()
    assert wp is None and error == "INBOUND 170° IS NOT E OF THE FIX"


def test_a_wrong_side_or_bad_entry_inserts_nothing(page):
    page._open_hold_editor(1)
    page._hold_set_direction("N")
    page._hold_edit_course()
    page._modal["value"] = "090"
    page._modal_enter()
    page._hold_insert()
    assert page._hold_edit["message"] == "INBOUND 090° IS NOT N OF THE FIX"
    assert page.fixdb.db.get_item("FPLCOUNT").value == 3
    page._hold_edit_course()
    page._modal["value"] = "400"
    page._modal_enter()
    assert page._hold_edit["message"] == "BAD COURSE"
    page._hold_edit_leg()
    page._modal["value"] = "0"
    page._modal_enter()
    assert page._hold_edit["message"] == "BAD LEG"
    page.grab()
    page._close_hold_editor()
    assert page._hold_edit is None
    assert page.fixdb.db.get_item("FPLCOUNT").value == 3


def test_editor_paints_and_its_taps_reach_the_fields(page):
    page._open_hold_editor(1)
    page.grab()
    calls = {t[4] for t in page._tap_targets[page._enc_layer_start:]}
    names = {getattr(c, "__name__", "") for c in calls}
    assert {"_hold_insert", "_close_hold_editor", "_hold_edit_course",
            "_hold_toggle_ref", "_hold_edit_leg", "_hold_toggle_unit"} <= names
    # Eight compass points, two turn buttons.
    lambdas = [c for c in calls if getattr(c, "__name__", "") == "<lambda>"]
    assert len(lambdas) == 10
    page._enc_back()
    assert page._hold_edit is None


# -- Exit hold ------------------------------------------------------------------

def _flying(page, phase, act):
    _set(page.fixdb, "FPLPHASE", phase)
    _set(page.fixdb, "FPLACTLEG", act)
    page._sync_engine_from_bridge()


def test_exit_hold_reads_and_sends_resume_in_an_hm_hold(page):
    page._open_hold_editor(1)
    page._hold_insert()
    _flying(page, "HOLD", 3)
    assert page._suspend_label() == "Exit hold"
    page._menu_open = True
    page.grab()
    page._menu_suspend_resume()
    assert page.sent == [("RESUME", None)]


def test_outside_the_hold_the_item_is_suspend_again(page):
    page._open_hold_editor(1)
    page._hold_insert()
    _flying(page, "ENR", 3)            # flying to the hold, not in it yet
    assert page._suspend_label() == "Suspend"
    _flying(page, "HOLD", 2)           # an engine HOLD on a non-HM slot
    assert page._suspend_label() == "Suspend"
    page._menu_suspend_resume()
    assert page.sent == [("SUSP", None)]


def test_hf_hold_offers_no_exit(page):
    page._plan.insert_hold(1, hold.hold_waypoint(B, 270.0, "R", 1.5).copy(pt="HF"))
    page._commit()
    _flying(page, "HOLD", 3)
    assert page._suspend_label() == "Suspend"


# -- the engine flies it --------------------------------------------------------

def _engine_route(mod, fix):
    n = fix.db.get_item("FPLCOUNT").value
    wps = []
    for i in range(1, n + 1):
        v = {name: _slot(fix, i, name) for name, _, _ in fixbridge.SLOT_FIELDS}
        wps.append(mod.Waypoint(v["ID"], v["LAT"], v["LON"], v["TYPE"], v["PT"], v["CRS"],
                                v["DST"], v["ALT"], v["SPD"], v["SGI"], v["FLAGS"],
                                v["CTRLAT"], v["CTRLON"], v["TURN"]))
    segs = []
    for k in range(1, fix.db.get_item("FPLSEGCNT").value + 1):
        g = {name: fix.db.get_item(fixbridge._seg_key(k, name)).value
             for name, _, _ in fixbridge.SEGMENT_FIELDS}
        segs.append(mod.Segment(g["KIND"], g["ID"], g["ENT"], g["EXT"], g["FIRST"], g["LAST"]))
    return wps, segs


def test_the_inserted_slot_loads_on_the_engine_and_is_flown(page, engine_mod):
    page._open_hold_editor(1)            # hold as you arrive at BBB
    page._hold_insert()
    wps, segs = _engine_route(engine_mod, page.fixdb)
    e = engine_mod.Engine()
    e.load_route(wps, "TEST", 1, segs)
    start = geo.destination_point(A.lat, A.lon, 90.0, 1.0)
    e.handle_command("1 ACT 2", (start[0], start[1], True))
    crs = geo.initial_bearing(A.lat, A.lon, B.lat, B.lon)
    total = geo.distance_nm(A.lat, A.lon, B.lat, B.lon)
    out, t = {}, 1000.0
    for step in range(1, 200):
        d = min(total + 0.3, step * 0.5)
        lat, lon = geo.destination_point(A.lat, A.lon, crs, d)
        out = e.update(lat, lon, 120.0, MAGVAR, True, None, None, t)
        t += 15.0
        if out.get("phase") == "HOLD":
            break
    assert out.get("phase") == "HOLD"
    assert out["act_leg"] == 3
    # Arriving on the inbound course: a direct entry.
    assert e._hold_entry == engine_mod.HOLD_ENTRY_DIRECT
    ack, msg = e.handle_command("3 RESUME", (lat, lon, True))
    assert (ack, msg) == (3, "HOLD EXIT ARMED")


def test_show_fixes_sheet_and_fix_menu_name_the_hold(page):
    # Bench, AER-6210: a hold inside an airway listed as a second plain
    # "VTU" in Show Fixes and in its menu title.
    page._plan = fp_model.FlightPlan(name="T", segments=[
        fp_model.Segment(kind="airway", ident="V27", legs=[A, B, C, D])])
    page._commit()
    page._open_hold_editor(1)
    page._hold_insert()
    hold_wp = page._plan.waypoints[2]
    assert page._fix_label(hold_wp) == "BBB HOLD"
    assert page._fix_label(page._plan.waypoints[1]) == "BBB"
    seen = []
    real = page._fix_label
    page._fix_label = lambda wp: seen.append(wp) or real(wp)
    try:
        page._seg_fixes = 0
        page.grab()
        assert hold_wp in seen
        seen.clear()
        page._seg_fix_menu = 2
        page.grab()
        assert hold_wp in seen
    finally:
        del page._fix_label


def _ktys_r23l():
    """The KTYS RNAV (GPS) RWY 23L via GOODL as it loads: an approach whose
    first slot is the course reversal at GOODL (the transition's IF merged
    into its HF), and the missed approach to the hold at GROSS. Nothing is
    ahead of the approach in the plan."""
    proc = hold.FLAG_FROM_PROCEDURE
    goodl = fp_model.Waypoint(id="GOODL", type="fix", lat=35.98209444, lon=-83.781375,
                              pt="HF", crs=233.0, turn="L", dst=4.0, role="iaf", flags=proc)
    rkytp = fp_model.Waypoint(id="RKYTP", type="fix", lat=35.883225, lon=-83.90248333,
                              role="faf", flags=proc)
    rw23l = fp_model.Waypoint(id="RW23L", type="fix", lat=35.81683056, lon=-83.98356389,
                              role="map", flags=proc)
    gross = fp_model.Waypoint(id="GROSS", type="fix", lat=35.5779, lon=-84.33622778,
                              pt="DF", flags=proc)
    gross_hold = gross.copy(pt="HM", crs=50.9, turn="R", dst=6.0, role="mahp")
    plan = fp_model.FlightPlan(name="T", segments=[
        fp_model.Segment(kind="approach", ident="R23L", legs=[goodl, rkytp, rw23l]),
        fp_model.Segment(kind="missed", ident="R23L", legs=[gross, gross_hold])])
    return plan, goodl, rkytp, gross, gross_hold


def test_a_coded_hold_in_a_procedure_reads_as_a_hold(page):
    # Bill, KTYS RNAV (GPS) RWY 23L via GOODL, X-Plane, 2026-12-27: the
    # course reversal at GOODL listed as a plain "GOODL". Reaching it started
    # the hold, which read as the plan refusing to sequence to RKYTP, twice.
    page._plan, goodl, rkytp, gross, gross_hold = _ktys_r23l()
    page._commit()
    assert not hold.is_pilot_hold(goodl)
    assert page._fix_label(goodl) == "GOODL IAF HOLD"
    assert page._fix_label(rkytp) == "RKYTP FAF"
    # The missed approach hold no longer reads as GROSS listed twice.
    assert page._fix_label(gross) == "GROSS"
    assert page._fix_label(gross_hold) == "GROSS MAHP HOLD"
    seen = []
    real = page._fix_label
    page._fix_label = lambda wp: seen.append(wp) or real(wp)
    try:
        _flying(page, "", 1)             # the approach's working rows
        page.grab()
        assert goodl in seen
        seen.clear()
        page._seg_fixes = 0              # Show Fixes
        page.grab()
        assert goodl in seen
        page._seg_fixes = None
        seen.clear()
        page._open_dto_page()            # Direct-To, FPL tab: what the pilot picks
        page._select_dto_tab("FPL")
        page.grab()
        assert goodl in seen and gross_hold in seen
    finally:
        del page._fix_label
    # A coded hold still goes with its procedure: no Remove Hold on it.
    assert not page._menu_item_offered("_seg_fix_remove_hold", 0)


def test_the_plans_first_slot_has_no_from_row(page):
    # Same flight: with the approach first in the plan and GOODL active, the
    # FROM row was slot -1, the plan's last fix: "GROSS MAHP  (from)" above
    # GOODL. The first slot is flown from the aircraft.
    page._plan, goodl, *_ = _ktys_r23l()
    page._commit()
    assert page._display_rows(0) == [("seg", 0), ("fix", 0, "to"), ("fix", 1, "next"),
                                     ("fold", 0, 1), ("seg", 1)]
    # A slot later the hold is the FROM fix, as before.
    assert page._display_rows(1) == [("seg", 0), ("fix", 0, "from"), ("fix", 1, "to"),
                                     ("fix", 2, "next"), ("seg", 1)]
    _flying(page, "HOLD", 1)
    page.grab()                          # paints, and follows the active row


# -- Fly the Course Reversal, or Cleared Straight In (NOPT1, pyEfis #1055) ------

def _at(page, state, act, phase=""):
    """The engine flying slot *act* (1-based) in FPLSTATE *state*."""
    _set(page.fixdb, "FPLSTATE", state)
    _flying(page, phase, act)


def _ktys_loaded(page):
    # A clock _later moves on, for the strip's hold-off (NOPT2).
    page._t_offset = 0.0
    page._clock = lambda: time.monotonic() + page._t_offset
    page._plan, goodl, rkytp, gross, gross_hold = _ktys_r23l()
    page._commit()
    return goodl, rkytp, gross, gross_hold


def _asked(page):
    return "COURSE REVERSAL AT GOODL" in _texts(page)


def _banner_targets(page):
    return {getattr(t[4], "__name__", ""): t for t, k in zip(page._tap_targets, page._tap_kinds)
            if k == "soft" and getattr(t[4], "__name__", "") in (
                "_fly_course_reversal", "_cleared_straight_in_active")}


def test_the_pilot_is_asked_with_goodl_active_and_not_before_or_after(page):
    _ktys_loaded(page)
    assert not _asked(page)                      # nothing active yet
    _at(page, 2, 1)                              # Direct-To GOODL
    assert _asked(page)
    _at(page, 1, 1)                              # or the leg to it
    assert _asked(page)
    _at(page, 1, 1, "HOLD")                      # the circuit has begun
    assert not _asked(page)
    _at(page, 1, 2)                              # on to RKYTP
    assert not _asked(page)
    _at(page, 3, 1)                              # a pilot suspend
    assert not _asked(page)


def test_both_answers_sit_above_the_soft_keys_and_take_a_tap(page):
    _ktys_loaded(page)
    _at(page, 2, 1)
    page.grab()
    targets = _banner_targets(page)
    assert set(targets) == {"_fly_course_reversal", "_cleared_straight_in_active"}
    footer_top = page.height() - int(page._chrome_h(page.height(), 1.3, 0.18))
    for x, y, bw, bh, _cb in targets.values():
        assert y + bh <= footer_top
    assert page._list_view["bottom"] <= min(t[1] for t in targets.values())
    texts = _texts(page)
    assert "Fly the Course Reversal" in texts and "Cleared Straight In" in texts
    page._menu_open = True                       # under an overlay: not tappable
    page.grab()
    assert _banner_targets(page) == {}


def test_the_encoder_reaches_both_answers(page):
    _ktys_loaded(page)
    _at(page, 2, 1)
    page.enc_highlight(True)
    assert page.enc_select() is True
    ring = page._enc_prepare()
    names = [getattr(cb, "__name__", "") for _k, _r, cb in ring]
    assert "_fly_course_reversal" in names and "_cleared_straight_in_active" in names
    while page._enc_focus is None or names[page._enc_focus] != "_cleared_straight_in_active":
        page.enc_changed(1)
    page.enc_clicked()
    assert page._plan.waypoints[0].pt == "TF"


def test_cleared_straight_in_leaves_goodl_a_plain_iaf_with_rkytp_next(page):
    goodl, rkytp, *_ = _ktys_loaded(page)
    _at(page, 2, 1)
    seq = page.fixdb.db.get_item("FPLSEQ").value
    page._cleared_straight_in_active()
    fix = page.fixdb
    assert fix.db.get_item("FPLSEQ").value != seq          # committed
    assert fix.db.get_item("FPLCOUNT").value == 5          # nothing removed
    assert [_slot(fix, n, "ID") for n in (1, 2)] == ["GOODL", "RKYTP"]
    assert (_slot(fix, 1, "PT"), _slot(fix, 1, "TURN"), _slot(fix, 1, "DST")) == ("TF", "", 0.0)
    assert _slot(fix, 1, "FLAGS") == vocab.FLAG_IAF | vocab.FLAG_FROM_PROCEDURE
    plain = page._plan.waypoints[0]
    assert (plain.role, plain.flags, plain.crs) == ("iaf", hold.FLAG_FROM_PROCEDURE, None)
    assert page._fix_label(plain) == "GOODL IAF"
    assert page.sent == []                                 # no command: the engine keeps the leg
    assert not _asked(page)


def test_fly_the_course_reversal_leaves_the_hf_and_clears_the_question(page):
    _ktys_loaded(page)
    _at(page, 2, 1)
    seq = page.fixdb.db.get_item("FPLSEQ").value
    page._fly_course_reversal()
    assert not _asked(page)
    assert page.fixdb.db.get_item("FPLSEQ").value == seq   # the bus is untouched
    assert _slot(page.fixdb, 1, "PT") == "HF" and page.sent == []
    # Cleared straight in after all: the fix's menu still says so.
    assert page._menu_item_offered("_seg_fix_straight_in", 0)
    page._open_seg_fix_menu(0)
    assert "Cleared Straight In" in _menu_labels(page)
    page._seg_fix_straight_in()
    assert _slot(page.fixdb, 1, "PT") == "TF"


def test_the_menu_offers_straight_in_until_the_circuit_begins(page):
    goodl, rkytp, gross, gross_hold = _ktys_loaded(page)
    offered = page._menu_item_offered
    assert offered("_seg_fix_straight_in", 0)              # ahead, nothing active
    assert not offered("_seg_fix_straight_in", 1)          # RKYTP: a plain fix
    assert not offered("_seg_fix_straight_in", 4)          # the missed approach HM
    _at(page, 1, 1, "HOLD")
    assert not offered("_seg_fix_straight_in", 0)
    _at(page, 1, 2)
    assert not offered("_seg_fix_straight_in", 0)          # behind the aircraft


def test_a_procedure_turn_is_asked_the_same_way(page):
    goodl, *_ = _ktys_loaded(page)
    page._plan.segments[0].legs[0] = goodl.copy(pt="PI", crs=53.0, dst=10.0)
    page._commit()
    _at(page, 2, 1)
    assert _asked(page)
    _at(page, 2, 1, "PTURN")
    assert not _asked(page)
    _at(page, 2, 1)
    page._cleared_straight_in_active()
    assert (_slot(page.fixdb, 1, "PT"), _slot(page.fixdb, 1, "DST")) == ("TF", 0.0)


def test_the_missed_approach_hold_is_not_asked_about(page):
    _ktys_loaded(page)
    _at(page, 1, 5)                                        # flying to the GROSS hold
    assert not any(t.startswith("COURSE REVERSAL") for t in _texts(page))
    assert page._course_reversal_prompt() is None


def test_a_pilot_hold_is_not_a_course_reversal(page):
    page._plan.insert_hold(1, hold.hold_waypoint(B, 270.0, "R", 1.5).copy(pt="HF"))
    page._commit()
    _at(page, 1, 3)
    assert page._course_reversal_prompt() is None
    assert not page._menu_item_offered("_seg_fix_straight_in", 2)


def test_the_answer_is_forgotten_once_the_plan_flies_on(page):
    _ktys_loaded(page)
    _at(page, 2, 1)
    page._fly_course_reversal()
    assert page._course_reversal_prompt() is None
    _at(page, 1, 2)                                        # past it
    assert page._course_reversal_prompt() is None
    _at(page, 2, 1)                                        # the approach again
    assert page._course_reversal_prompt() == 0


# The engine flies it: arriving at GOODL from the northeast on the transition.
_NE = (36.10, -83.62)


def _fly_to_goodl_and_on(engine_mod, e, page, goodl, rkytp, straight_in=None):
    crs = geo.initial_bearing(*_NE, goodl.lat, goodl.lon)
    total = geo.distance_nm(*_NE, goodl.lat, goodl.lon)
    on = geo.initial_bearing(goodl.lat, goodl.lon, rkytp.lat, rkytp.lon)
    out, t = {}, 1000.0
    for step in range(1, 80):
        d = step * 0.5
        if d <= total:
            lat, lon = geo.destination_point(*_NE, crs, d)
        else:
            lat, lon = geo.destination_point(goodl.lat, goodl.lon, on, d - total)
        out = e.update(lat, lon, 120.0, -6.0, True, None, None, t)
        t += 15.0
        if straight_in is not None and step == 4:
            straight_in(lat, lon)
        if out.get("phase") == "HOLD" or out.get("act_leg", 0) >= 2:
            break
    return out


def test_the_straight_in_plan_sequences_goodl_to_rkytp_on_the_engine(page, engine_mod):
    goodl, rkytp, *_ = _ktys_loaded(page)
    wps, segs = _engine_route(engine_mod, page.fixdb)
    e = engine_mod.Engine()
    e.load_route(wps, "T", 1, segs)
    assert e.handle_command("1 DTO 1", (*_NE, True))[0] == 1

    def straight_in(lat, lon):
        _at(page, 2, 1)
        page._cleared_straight_in_active()
        wps, segs = _engine_route(engine_mod, page.fixdb)
        assert e.load_route(wps, "T", 2, segs) is None      # the direct-to is kept
        assert (e.mode, e.act_leg) == ("DIRECT", 1)

    out = _fly_to_goodl_and_on(engine_mod, e, page, goodl, rkytp, straight_in)
    assert out.get("phase") != "HOLD"
    assert (out["act_leg"], out["wp_name"]) == (2, "RKYTP")


def test_the_untouched_plan_enters_the_hold_on_the_engine(page, engine_mod):
    goodl, rkytp, *_ = _ktys_loaded(page)
    wps, segs = _engine_route(engine_mod, page.fixdb)
    e = engine_mod.Engine()
    e.load_route(wps, "T", 1, segs)
    assert e.handle_command("1 DTO 1", (*_NE, True))[0] == 1
    out = _fly_to_goodl_and_on(engine_mod, e, page, goodl, rkytp)
    assert (out.get("phase"), out["act_leg"]) == ("HOLD", 1)


# -- change the answer until the fix is reached (NOPT2, pyEfis #1092) ----------

def _later(page):
    """Past the strip's hold-off after the answer changed."""
    page._t_offset += flight_plan._REVERSAL_HOLDOFF_S + 0.1


def _coded(fix, n=1):
    return tuple(_slot(fix, n, name) for name in ("ID", "PT", "CRS", "DST", "TURN", "FLAGS"))


def _strip(page):
    """The strip's words and the answers it offers by touch."""
    texts = _texts(page)
    said = [t for t in texts if t.endswith(" AT GOODL")]
    return said, set(_banner_targets(page))


def test_after_straight_in_the_strip_stays_up_with_fly_the_course_reversal(page):
    _ktys_loaded(page)
    _at(page, 2, 1)
    page._cleared_straight_in_active()
    _at(page, 2, 1)
    assert _strip(page) == (["STRAIGHT IN AT GOODL"], {"_fly_course_reversal"})
    assert "Cleared Straight In" not in _texts(page)


def test_after_fly_the_strip_stays_up_with_cleared_straight_in(page):
    _ktys_loaded(page)
    _at(page, 2, 1)
    page._fly_course_reversal()
    assert _strip(page) == (["HOLD AT GOODL"], {"_cleared_straight_in_active"})
    _later(page)
    page._cleared_straight_in_active()
    assert _slot(page.fixdb, 1, "PT") == "TF"
    _at(page, 2, 1)
    assert _strip(page) == (["STRAIGHT IN AT GOODL"], {"_fly_course_reversal"})


def test_fly_after_straight_in_puts_the_slot_back_as_loaded(page):
    goodl, *_ = _ktys_loaded(page)
    loaded = _coded(page.fixdb)
    assert loaded == ("GOODL", "HF", 233.0, 4.0, "L", vocab.FLAG_IAF | vocab.FLAG_FROM_PROCEDURE)
    _at(page, 2, 1)
    page._cleared_straight_in_active()
    assert _coded(page.fixdb)[1:5] == ("TF", 0.0, 0.0, "")
    _at(page, 2, 1)
    _later(page)
    seq = page.fixdb.db.get_item("FPLSEQ").value
    page._fly_course_reversal()
    assert page.fixdb.db.get_item("FPLSEQ").value != seq          # committed
    assert _coded(page.fixdb) == loaded
    assert page.fixdb.db.get_item("FPLCOUNT").value == 5
    wp = page._plan.waypoints[0]
    assert (wp.pt, wp.crs, wp.dst, wp.turn, wp.role, wp.flags) == (
        goodl.pt, goodl.crs, goodl.dst, goodl.turn, goodl.role, goodl.flags)
    assert page.sent == []                                         # no command
    _at(page, 2, 1)
    assert _strip(page) == (["HOLD AT GOODL"], {"_cleared_straight_in_active"})


def test_the_answer_changes_back_and_forth_and_ends_as_loaded(page):
    _ktys_loaded(page)
    loaded = _coded(page.fixdb)
    for _ in range(3):
        _at(page, 1, 1)
        page._cleared_straight_in_active()
        _at(page, 1, 1)
        _later(page)
        page._fly_course_reversal()
        _later(page)
    assert _coded(page.fixdb) == loaded
    assert page.sent == []


def test_the_strip_goes_once_the_fix_is_behind_and_fly_is_not_offered_again(page):
    _ktys_loaded(page)
    _at(page, 2, 1)
    page._cleared_straight_in_active()
    _at(page, 1, 2)                                        # GOODL passed, on to RKYTP
    assert _strip(page) == ([], set())
    assert page._straight_in_coded is None
    assert not page._menu_item_offered("_seg_fix_fly_reversal", 0)
    _at(page, 2, 1)                                        # Direct-To GOODL again
    assert _strip(page) == ([], set())
    page._fly_course_reversal()
    assert _slot(page.fixdb, 1, "PT") == "TF"              # out of scope: stays plain


def test_the_strip_goes_once_the_circuit_begins(page):
    _ktys_loaded(page)
    _at(page, 2, 1)
    page._fly_course_reversal()
    _at(page, 2, 1, "HOLD")
    assert _strip(page) == ([], set())
    page._cleared_straight_in_active()
    assert _slot(page.fixdb, 1, "PT") == "HF"              # a hold begun is not left


def test_a_procedure_turn_changes_back_the_same_way(page):
    goodl, *_ = _ktys_loaded(page)
    page._plan.segments[0].legs[0] = goodl.copy(pt="PI", crs=53.0, dst=10.0)
    page._commit()
    loaded = _coded(page.fixdb)
    assert loaded[1:5] == ("PI", 53.0, 10.0, "L")
    _at(page, 2, 1)
    page._fly_course_reversal()
    assert _strip(page) == (["PROCEDURE TURN AT GOODL"], {"_cleared_straight_in_active"})
    _later(page)
    page._cleared_straight_in_active()
    _at(page, 2, 1)
    assert _strip(page) == (["STRAIGHT IN AT GOODL"], {"_fly_course_reversal"})
    _later(page)
    page._fly_course_reversal()
    assert _coded(page.fixdb) == loaded
    _at(page, 2, 1, "PTURN")
    assert _strip(page) == ([], set())


def test_the_fix_menu_offers_fly_after_straight_in_ahead_of_the_fix(page):
    _ktys_loaded(page)
    loaded = _coded(page.fixdb)
    page._open_seg_fix_menu(0)
    labels = _menu_labels(page)
    assert "Cleared Straight In" in labels and "Fly the Course Reversal" not in labels
    page._seg_fix_straight_in()
    page._open_seg_fix_menu(0)
    labels = _menu_labels(page)
    assert "Fly the Course Reversal" in labels and "Cleared Straight In" not in labels
    page._seg_fix_menu = page._seg_fixes = None            # the menu closed
    _at(page, 2, 1)                                        # then Direct-To GOODL
    assert _strip(page) == (["STRAIGHT IN AT GOODL"], {"_fly_course_reversal"})
    page._open_seg_fix_menu(0)
    page._seg_fix_fly_reversal()
    assert _coded(page.fixdb) == loaded


def test_the_encoder_reaches_the_other_answer(page):
    _ktys_loaded(page)
    _at(page, 2, 1)
    page._cleared_straight_in_active()
    _at(page, 2, 1)
    _later(page)
    page.enc_highlight(True)
    assert page.enc_select() is True
    ring = page._enc_prepare()
    names = [getattr(cb, "__name__", "") for _k, _r, cb in ring]
    assert "_fly_course_reversal" in names and "_cleared_straight_in_active" not in names
    while page._enc_focus is None or names[page._enc_focus] != "_fly_course_reversal":
        page.enc_changed(1)
    page.enc_clicked()
    assert _slot(page.fixdb, 1, "PT") == "HF"


def test_a_plain_fix_of_another_procedure_is_not_put_back(page):
    _ktys_loaded(page)
    _at(page, 2, 1)
    page._cleared_straight_in_active()
    page._plan.segments[0].trn = "OTHER"                  # another transition loaded
    assert page._straight_in_slot() is None
    assert page._straight_in_coded is None


@pytest.mark.parametrize("first, second", [
    ("_cleared_straight_in_active", "_fly_course_reversal"),
    ("_fly_course_reversal", "_cleared_straight_in_active")])
def test_a_double_press_keeps_the_first_answer(page, first, second):
    # Design, pyEfis#1138: each answer puts its undo under the finger.
    _ktys_loaded(page)
    _at(page, 2, 1)
    getattr(page, first)()
    _at(page, 2, 1)
    after_first = _coded(page.fixdb), _strip(page)
    getattr(page, second)()                                # 0 s later: a bounce
    _at(page, 2, 1)
    assert (_coded(page.fixdb), _strip(page)) == after_first
    page._t_offset += flight_plan._REVERSAL_HOLDOFF_S - 0.2  # still inside it
    getattr(page, second)()
    _at(page, 2, 1)
    assert (_coded(page.fixdb), _strip(page)) == after_first
    _later(page)                                           # a deliberate press
    getattr(page, second)()
    _at(page, 2, 1)
    assert (_coded(page.fixdb), _strip(page)) != after_first


def test_a_double_tap_on_the_glass_keeps_cleared_straight_in(page, qtbot):
    _ktys_loaded(page)
    _at(page, 2, 1)
    page.grab()
    x, y, bw, bh, _cb = _banner_targets(page)["_cleared_straight_in_active"]
    centre = QPoint(int(x + bw / 2), int(y + bh / 2))
    for _ in range(2):
        qtbot.mouseClick(page, Qt.MouseButton.LeftButton, pos=centre)
        _at(page, 2, 1)
        page.grab()
    assert _slot(page.fixdb, 1, "PT") == "TF"
    assert _strip(page) == (["STRAIGHT IN AT GOODL"], {"_fly_course_reversal"})


def test_the_encoder_push_is_held_off_too(page):
    _ktys_loaded(page)
    _at(page, 2, 1)
    page._cleared_straight_in_active()
    _at(page, 2, 1)
    page.enc_highlight(True)
    assert page.enc_select() is True
    ring = page._enc_prepare()
    names = [getattr(cb, "__name__", "") for _k, _r, cb in ring]
    while page._enc_focus is None or names[page._enc_focus] != "_fly_course_reversal":
        page.enc_changed(1)
    page.enc_clicked()
    assert _slot(page.fixdb, 1, "PT") == "TF"


def test_the_fix_menu_is_not_held_off(page):
    # The menu is a deliberate second step, not under the finger.
    _ktys_loaded(page)
    loaded = _coded(page.fixdb)
    _at(page, 2, 1)
    page._cleared_straight_in_active()
    _at(page, 2, 1)
    page._open_seg_fix_menu(0)
    page._seg_fix_fly_reversal()
    assert _coded(page.fixdb) == loaded


def _change_answer(e, page, engine_mod, *answers):
    """At step 4, give each answer in turn on the strip and reload the
    engine as the bus would; the direct-to into GOODL is kept each time."""
    def answer(lat, lon):
        for press in answers:
            _at(page, 2, 1)
            _later(page)
            press()
            wps, segs = _engine_route(engine_mod, page.fixdb)
            assert e.load_route(wps, "T", int(page.fixdb.db.get_item("FPLSEQ").value), segs) is None
            assert (e.mode, e.act_leg) == ("DIRECT", 1)
    return answer


def test_straight_in_then_fly_enters_the_hold_on_the_engine(page, engine_mod):
    goodl, rkytp, *_ = _ktys_loaded(page)
    wps, segs = _engine_route(engine_mod, page.fixdb)
    e = engine_mod.Engine()
    e.load_route(wps, "T", 1, segs)
    assert e.handle_command("1 DTO 1", (*_NE, True))[0] == 1
    out = _fly_to_goodl_and_on(engine_mod, e, page, goodl, rkytp, _change_answer(
        e, page, engine_mod, page._cleared_straight_in_active, page._fly_course_reversal))
    assert (out.get("phase"), out["act_leg"]) == ("HOLD", 1)


def test_fly_then_straight_in_sequences_to_rkytp_on_the_engine(page, engine_mod):
    goodl, rkytp, *_ = _ktys_loaded(page)
    wps, segs = _engine_route(engine_mod, page.fixdb)
    e = engine_mod.Engine()
    e.load_route(wps, "T", 1, segs)
    assert e.handle_command("1 DTO 1", (*_NE, True))[0] == 1
    out = _fly_to_goodl_and_on(engine_mod, e, page, goodl, rkytp, _change_answer(
        e, page, engine_mod, page._fly_course_reversal, page._cleared_straight_in_active))
    assert out.get("phase") != "HOLD"
    assert (out["act_leg"], out["wp_name"]) == (2, "RKYTP")


def test_a_procedure_turn_straight_in_then_fly_is_flown_on_the_engine(page, engine_mod):
    goodl, rkytp, *_ = _ktys_loaded(page)
    page._plan.segments[0].legs[0] = goodl.copy(pt="PI", crs=53.0, dst=10.0)
    page._commit()
    wps, segs = _engine_route(engine_mod, page.fixdb)
    e = engine_mod.Engine()
    e.load_route(wps, "T", 1, segs)
    assert e.handle_command("1 DTO 1", (*_NE, True))[0] == 1
    answer = _change_answer(e, page, engine_mod,
                            page._cleared_straight_in_active, page._fly_course_reversal)
    crs = geo.initial_bearing(*_NE, goodl.lat, goodl.lon)
    total = geo.distance_nm(*_NE, goodl.lat, goodl.lon)
    out, t = {}, 1000.0
    for step in range(1, 80):
        lat, lon = geo.destination_point(*_NE, crs, min(step * 0.5, total + 1.0))
        out = e.update(lat, lon, 120.0, -6.0, True, None, None, t)
        t += 15.0
        if step == 4:
            answer(lat, lon)
        if out.get("phase") == "PTURN" or out.get("act_leg", 0) >= 2:
            break
    assert (out.get("phase"), out["act_leg"]) == ("PTURN", 1)


# -- as published (HOLDFIX3, AER-6328) -------------------------------------------

_HOLDS_SQL = """CREATE TABLE holds (hp_name TEXT, hp_no INTEGER, point_id TEXT,
    point_icao TEXT, point_type TEXT, lat REAL, lon REAL, nav_id TEXT, nav_type TEXT,
    hold_dir TEXT, hold_ref_deg INTEGER, azimuth TEXT, inbound_crs INTEGER, turn TEXT,
    leg_nm INTEGER, charts TEXT)"""


def _published(page, tmp_path, holds, *, table=True):
    """A navaids.sqlite with *holds* as (name, no, id, lat, lon, dir,
    inbound, turn, leg_nm, charts), the shape tools/build_navaid_db.py
    writes."""
    import sqlite3
    path = tmp_path / "navaids.sqlite"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE fixes (id TEXT, use_code TEXT, lat REAL, lon REAL)")
    if table:
        con.execute(_HOLDS_SQL)
        con.executemany(
            "INSERT INTO holds VALUES (?,?,?,NULL,'FIX',?,?,NULL,NULL,?,NULL,'RNAV',?,?,?,?)",
            holds)
    con.commit()
    con.close()
    page.navaid_db_path = str(path)
    return path


BBB_ENR = ("BBB VORTAC*CA", 1, "BBB", 34.0, -119.0, "SE", 310, "L", 10, "ENROUTE LOW|STAR")
BBB_TIMED = ("BBB INT*CA*K2", 2, "BBB", 34.0, -119.0, "W", 90, "R", None, "IAP")
BBB_FAR = ("BBB NDB*ND", 1, "BBB", 47.0, -97.0, "N", 180, "R", 4, "ENROUTE LOW")


def _painted(page):
    """``(text, pen colour)`` for every string the page paints, from a
    recording painter swapped in for the module's QPainter."""
    from PyQt6.QtGui import QPainter
    seen = []

    class Recording(QPainter):
        def drawText(self, *a):
            if isinstance(a[-1], str):
                seen.append((a[-1], self.pen().color().name()))
            return super().drawText(*a)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(flight_plan, "QPainter", Recording)
        page.grab()
    return seen


def _texts(page):
    return [t for t, _ in _painted(page)]


def test_no_published_holds_no_published_row(page, tmp_path):
    """No pack, an older pack without the holds table, or no hold at the
    fix: the editor is as it was, with no PUBLISHED row."""
    page._open_hold_editor(1)
    assert page._hold_edit["published"] == []
    _published(page, tmp_path, [], table=False)
    page._open_hold_editor(1)
    assert page._hold_edit["published"] == []
    (tmp_path / "navaids.sqlite").unlink()
    _published(page, tmp_path, [BBB_FAR])
    page._open_hold_editor(1)
    assert page._hold_edit["published"] == []
    assert not any(t.startswith("PUBLISHED") for t in _texts(page))


def test_one_published_hold_fills_the_clearance(page, tmp_path):
    """"Hold as published at BBB": one tap fills side, inbound course,
    turns and the leg in miles, and Insert sends that hold."""
    _published(page, tmp_path, [BBB_ENR])
    page._open_hold_editor(1)
    assert "PUBLISHED" in _texts(page)
    page._hold_published()
    e = page._hold_edit
    assert (e["direction"], e["ref"], e["course"], e["turn"], e["leg"], e["unit"]) == (
        "SE", "inbound", 310.0, "L", 10.0, "NM")
    assert e["std_time"] is False
    assert "PUBLISHED: SE INB 310° L 10 NM ENR LOW/STAR" in _texts(page)
    page._hold_insert()
    fix = page.fixdb
    assert (_slot(fix, 3, "PT"), _slot(fix, 3, "CRS"), _slot(fix, 3, "TURN"),
            _slot(fix, 3, "DST")) == ("HM", 310.0, "L", 10.0)


def test_a_timed_published_hold_gets_the_standard_time_marked(page, tmp_path):
    """NASR publishes no leg time: the leg is the AIM time for the altitude
    and the editor says STD TIME, in amber, until the pilot types a time."""
    _published(page, tmp_path, [BBB_TIMED])
    _set(page.fixdb, "ALT", 16000.0)
    page._open_hold_editor(1)
    page._hold_published()
    e = page._hold_edit
    assert (e["direction"], e["course"], e["turn"], e["leg"], e["unit"], e["std_time"]) == (
        "W", 90.0, "R", 1.5, "MIN", True)
    assert "STD TIME" in _texts(page)
    page._hold_edit_leg()
    page._modal["value"] = "2"
    page._modal_enter()
    assert page._hold_edit["std_time"] is False and page._hold_edit["applied"] is None
    assert "STD TIME" not in _texts(page)


def test_std_time_is_painted_in_amber(page, tmp_path):
    _published(page, tmp_path, [BBB_TIMED])
    page._open_hold_editor(1)
    page._hold_published()
    colours = [c for t, c in _painted(page) if t == "STD TIME"]
    assert colours == [page._HOLD_STD_TIME_COLOR] == ["#ffaa00"]


def test_several_published_holds_open_a_chooser(page, tmp_path):
    """173 enroute fixes have more than one hold: PUBLISHED lists them,
    enroute first, and the one tapped fills the fields. Back returns to
    the editor without changing it."""
    # The enroute hold has the higher NASR number, so only the enroute-first
    # order puts it on top.
    enr = BBB_ENR[:1] + (3,) + BBB_ENR[2:]
    _published(page, tmp_path, [BBB_TIMED, enr])
    page._open_hold_editor(1)
    assert "PUBLISHED (2)" in _texts(page)
    before = dict(page._hold_edit)
    page._hold_published()
    assert page._hold_edit["choosing"]
    texts = _texts(page)
    assert texts.index("SE INB 310° L 10 NM ENR LOW/STAR") < texts.index(
        "W INB 090° R STD TIME IAP")
    page._enc_back()                       # Back closes the list, not the editor
    assert page._hold_edit is not None and not page._hold_edit["choosing"]
    assert page._hold_edit["course"] == before["course"]
    page._hold_published()
    page._hold_apply_published(page._hold_edit["published"][1])
    assert (page._hold_edit["direction"], page._hold_edit["course"]) == ("W", 90.0)
    assert not page._hold_edit["choosing"]


def test_chooser_pages_when_the_list_is_long(page, tmp_path):
    """BGQ has ten published holds in 2611; eight fit a page."""
    holds = [("BBB INT*CA*K2", n, "BBB", 34.0, -119.0, "N", 180, "R", n, "IAP")
             for n in range(1, 11)]
    _published(page, tmp_path, holds)
    page._open_hold_editor(1)
    page._hold_published()
    assert page._hold_chooser_pages() == 2
    first = [t for t in _texts(page) if t.startswith("N INB")]
    page._hold_chooser_more()
    second = [t for t in _texts(page) if t.startswith("N INB")]
    assert len(first) == 8 and len(second) == 2 and not set(first) & set(second)
    page._hold_chooser_more()
    assert page._hold_edit["page"] == 0


def test_a_hold_with_the_same_ident_elsewhere_is_not_offered(page, tmp_path):
    """Idents repeat: a hold at another BBB (in ND) is not a hold here."""
    _published(page, tmp_path, [BBB_FAR])
    page._open_hold_editor(1)
    assert page._hold_edit["published"] == []


def test_a_published_hold_that_contradicts_itself_is_refused(page, tmp_path):
    """38 holds in 2611 name a side their inbound course puts the pattern
    opposite to (BAHMM: N, inbound 357). The editor refuses it, as it
    would a typed clearance, rather than pick one."""
    _published(page, tmp_path, [("BAHMM WP*KS*K3", 1, "BBB", 34.0, -119.0, "N", 357, "R",
                                 4, "IAP")])
    page._open_hold_editor(1)
    page._hold_published()
    page._hold_insert()
    assert page._hold_edit["message"] == "INBOUND 357° IS NOT N OF THE FIX"
    assert page.fixdb.db.get_item("FPLCOUNT").value == 3


def test_changing_a_field_drops_the_published_label(page, tmp_path):
    _published(page, tmp_path, [BBB_ENR])
    page._open_hold_editor(1)
    page._hold_published()
    page._hold_set_turn("L")               # unchanged: still the published hold
    assert page._hold_edit["applied"] is not None
    page._hold_set_turn("R")
    assert page._hold_edit["applied"] is None
    assert "PUBLISHED" in _texts(page)


def test_published_row_and_chooser_taps_reach_their_handlers(page, tmp_path):
    _published(page, tmp_path, [BBB_TIMED, BBB_ENR])
    page._open_hold_editor(1)
    page.grab()
    names = {getattr(t[4], "__name__", "") for t in page._tap_targets[page._enc_layer_start:]}
    assert "_hold_published" in names
    page._hold_published()
    page.grab()
    calls = [t[4] for t in page._tap_targets[page._enc_layer_start:]]
    assert "_hold_close_chooser" in {getattr(c, "__name__", "") for c in calls}
    picks = [c for c in calls if getattr(c, "__name__", "") == "<lambda>"]
    assert len(picks) == 2
    picks[0]()
    assert page._hold_edit["applied"] == page._hold_edit["published"][0]


def test_published_holds_never_raises_and_fills_a_missing_direction(tmp_path):
    """A file that is not sqlite gives no holds; a hold with no published
    side (8 in 2611) takes the side its inbound course puts it on."""
    bad = tmp_path / "bad.sqlite"
    bad.write_bytes(b"not a database")
    assert hold.published_holds(str(bad), B) == []
    assert hold.published_holds("", B) == []
    import sqlite3
    path = tmp_path / "navaids.sqlite"
    con = sqlite3.connect(path)
    con.execute(_HOLDS_SQL)
    con.execute("INSERT INTO holds VALUES ('BBB VORTAC*CA',1,'BBB',NULL,'VORTAC',34.0,-119.0,"
                "'BBB','VORTAC',NULL,NULL,'RAD',45,'R',NULL,NULL)")
    con.commit()
    con.close()
    (h,) = hold.published_holds(str(path), B)
    assert (h.direction, h.inbound, h.leg_nm, h.charts) == ("SW", 45.0, None, ())
    assert hold.published_text(h) == "SW INB 045° R STD TIME"


def test_the_ppos_editor_paints_with_no_published_row(page, tmp_path):
    """Hold at PPOS (HOLDFIX2) opens the same editor from its own state:
    it paints whole, with no PUBLISHED row, and Back closes it. A paint
    error is caught and logged, so assert on what was painted."""
    _published(page, tmp_path, [BBB_ENR])
    page._menu_open = True
    page._menu_hold_ppos()
    texts = _texts(page)
    assert "HOLD AT PPOS" in texts and "Insert" in texts
    assert not any(t.startswith("PUBLISHED") for t in texts)
    page._enc_back()
    assert page._hold_edit is None
