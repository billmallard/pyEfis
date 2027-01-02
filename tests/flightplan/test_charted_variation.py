#  SPDX-License-Identifier: GPL-2.0-or-later
"""CRSVAR3 (billmallard/pyEfis#1218, AER-9721): the loader and the map use the
variation a course was charted in.

A coded course is magnetic, in the variation the procedure was charted with,
and the live ``MAGVAR`` differs from it. On 2026-12-31 Bill flew the KHKY
ILS RWY 24 0.23 nm off the line through TAWBA and the runway: coded 241.0,
charted at 6.0 W, live 7.8 W. fix-gateway CRSVAR2 makes a coded course true
with the slot's ``FPLfCRSVAR``. This editor stages it from the pack
(makerplane-data CRSVAR1), keeps it through a saved plan and an edit, and the
map draws every coded course with the same value, so the magenta line is
the course flown.

The procedures are FAA CIFP 2610 decoder output (``crsvar_procedures.py``).
"""

import pytest

from pyefis.flightplan import fixbridge, geo, hold, model
from pyefis.flightplan import leg_paths as LP
from pyefis.flightplan import proc_load as L
from pyefis.flightplan.procedures import ProcedureIndex
from tests.flightplan import crsvar_procedures
from tests.flightplan.test_fixbridge import _ENGINE_DEFAULTS, _ENGINE_DTYPES, _define, _define_all_fp1_keys

KHKY_LIVE = 7.8    # the live variation on Bill's flight
KAST_LIVE = -13.0  # 2 deg from the charted 15.0 E


@pytest.fixture()
def idx(tmp_path):
    return ProcedureIndex(crsvar_procedures.build(tmp_path / "procedures.sqlite"))


@pytest.fixture()
def old_idx(tmp_path):
    return ProcedureIndex(crsvar_procedures.build(tmp_path / "procedures_v5.sqlite", old=True))


def _approach(index, airport, ident, transition, magvar):
    return L.assemble(index, index.find(airport, "approach", ident), transition, magvar=magvar)


def _plan(segments):
    plan = model.FlightPlan()
    L.insert(plan, "approach", segments, "")
    return plan


def _coding(plan):
    return [(w.id, w.pt, w.crsvar) for w in plan.waypoints]


def _bridge(fix, magvar, crsvar_keys=True):
    if crsvar_keys:
        _define_all_fp1_keys(fix)
    else:
        for key, dtype, blank in fixbridge.route_key_specs():
            _define(fix, key, dtype, blank)
        for key, dtype, blank in fixbridge.segment_code_key_specs():
            _define(fix, key, dtype, blank)
        for key, dtype in _ENGINE_DTYPES.items():
            _define(fix, key, dtype, _ENGINE_DEFAULTS[dtype])
    _define(fix, "MAGVAR", "float", magvar)
    return fixbridge.FixBridge(fix)


# ---------------------------------------------------------------------------
# The pack
# ---------------------------------------------------------------------------
def test_the_pack_gives_each_airports_charted_variation(idx):
    assert idx.airport_variation("KHKY") == 6.0
    assert idx.airport_variation("khky ") == 6.0
    assert idx.airport_variation("KAST") == -15.0
    assert idx.airport_variation("KTLH") == 5.0
    assert idx.airport_variation("KSBA") is None


def test_an_older_pack_has_no_variation_and_still_answers(old_idx):
    assert old_idx.ready
    assert old_idx.airport_variation("KHKY") is None
    proc = old_idx.find("KHKY", "approach", "I24")
    legs = old_idx.legs_for(old_idx.transitions_for(proc.id, role="common")[0].id)
    assert [leg.recd_navaid_variation for leg in legs] == [None] * len(legs)


def test_no_pack_has_no_variation():
    assert ProcedureIndex(None).airport_variation("KHKY") is None


# ---------------------------------------------------------------------------
# The loader
# ---------------------------------------------------------------------------
def test_khky_i24_carries_6_w_on_every_slot_whatever_the_live_value(idx):
    plan = _plan(_approach(idx, "KHKY", "I24", "BZM", KHKY_LIVE))
    assert _coding(plan) == [
        ("BZM", "IF", "6.0"), ("TAWBA", "TF", "6.0"), ("TAWBA", "PI", "6.0"),
        ("TAWBA", "CF", "6.0"), ("RW24", "CF", "6.0"), ("", "CA", "6.0"), ("", "VI", "6.0"),
        ("BZM", "CF", "6.0"), ("BZM", "HM", "6.0")]


def test_an_east_variation_airport_carries_its_east_value(idx):
    plan = _plan(_approach(idx, "KAST", "I26", "AST", KAST_LIVE))
    assert {w.crsvar for w in plan.waypoints} == {"-15.0"}
    junsa = next(w for w in plan.waypoints if w.id == "JUNSA")
    assert (junsa.pt, junsa.crs) == ("CF", 261.0)


def test_a_vor_final_carries_the_vors_declination_not_the_airports(idx):
    # KTLH VOR/DME RWY 18 is flown on SEMINOLE, declination 2.0 E; the
    # airport is 5.0 W. The FAF at SZW after the hold is a CF (FAFIF1) on the
    # hold's inbound course, in the hold's variation. The missed approach climb names no navaid, so it
    # takes the airport's.
    plan = _plan(_approach(idx, "KTLH", "S18", "SZW", 5.0))
    assert _coding(plan) == [
        ("SZW", "HF", "-2.0"), ("SZW", "CF", "-2.0"), ("WAPIM", "CF", "-2.0"), ("RW18", "CF", "-2.0"),
        ("", "CA", "5.0"), ("SZW", "DF", "5.0"), ("SZW", "HM", "5.0")]


def test_an_older_pack_loads_as_before_with_no_variation(idx, old_idx):
    old = _plan(_approach(old_idx, "KHKY", "I24", "BZM", KHKY_LIVE))
    new = _plan(_approach(idx, "KHKY", "I24", "BZM", KHKY_LIVE))
    assert {w.crsvar for w in old.waypoints} == {""}
    assert [(w.id, w.pt, w.crs, w.alt, w.flags, w.role) for w in old.waypoints] == \
        [(w.id, w.pt, w.crs, w.alt, w.flags, w.role) for w in new.waypoints]


def test_a_no_fix_leg_sits_on_its_course_made_true_with_the_charted_value(idx, old_idx):
    # The missed approach climb off RW24, CA 241.4: its point is 2 nm along
    # the course made true as the engine makes it.
    for index, var in ((idx, 6.0), (old_idx, KHKY_LIVE)):
        wps = _plan(_approach(index, "KHKY", "I24", "BZM", KHKY_LIVE)).waypoints
        rw24, ca = wps[4], wps[5]
        assert geo.initial_bearing(rw24.lat, rw24.lon, ca.lat, ca.lon) == pytest.approx(241.4 - var, abs=0.01)
        assert geo.distance_nm(rw24.lat, rw24.lon, ca.lat, ca.lon) == pytest.approx(L.NO_FIX_POINT_NM, abs=1e-3)


@pytest.mark.parametrize("var,text", [(6.0, "6.0"), (-15.0, "-15.0"), (0.0, "0.0"), (-0.0, "0.0"),
                                      (None, "")])
def test_the_bus_text_is_one_decimal_and_zero_is_a_value(var, text):
    assert model.crsvar_text(var) == text


# ---------------------------------------------------------------------------
# The bus
# ---------------------------------------------------------------------------
def test_the_variation_crosses_the_bus_and_comes_back(fix, idx):
    bridge = _bridge(fix, KHKY_LIVE)
    assert bridge.crsvar
    plan = model.FlightPlan(waypoints=[model.Waypoint("SANFI", "fix", 35.9, -81.1)])
    L.insert(plan, "approach", _approach(idx, "KHKY", "I24", "BZM", KHKY_LIVE), "KHKY")
    bridge.publish(plan)
    db = fix.db
    # The pilot's waypoint has no charted variation: "" is written, not left.
    assert [db.get_item(f"FPL{i}CRSVAR").value for i in range(1, 11)] == [""] + ["6.0"] * 9
    # FPLfCRS stays the charted number.
    assert db.get_item("FPL5CRS").value == 241.0
    back = bridge.read_plan()
    assert [w.crsvar for w in back.waypoints] == [w.crsvar for w in plan.waypoints]
    assert back.to_json()["segments"] == plan.to_json()["segments"]
    # A shorter plan blanks the slots it no longer uses.
    bridge.publish(model.FlightPlan(waypoints=[model.Waypoint("SANFI", "fix", 35.9, -81.1)]))
    assert [db.get_item(f"FPL{i}CRSVAR").value for i in range(1, 11)] == [""] * 10


def test_a_gateway_without_the_key_gets_the_route_as_before(fix, idx):
    bridge = _bridge(fix, KHKY_LIVE, crsvar_keys=False)
    assert bridge.available and not bridge.crsvar
    plan = _plan(_approach(idx, "KHKY", "I24", "BZM", KHKY_LIVE))
    bridge.publish(plan)
    with pytest.raises(KeyError):
        fix.db.get_item("FPL1CRSVAR")
    assert fix.db.get_item("FPL4CRS").value == 241.0
    back = bridge.read_plan()
    assert {w.crsvar for w in back.waypoints} == {""}
    assert [(w.id, w.pt, w.crs) for w in back.waypoints] == [(w.id, w.pt, w.crs) for w in plan.waypoints]


def test_a_gateway_with_only_some_slots_is_not_written(fix):
    # A partial definition (slot 1 only) is not the key: the probe reads
    # the first and the last slot.
    bridge = _bridge(fix, KHKY_LIVE, crsvar_keys=False)
    _define(fix, "FPL1CRSVAR", "str", "")
    assert not bridge.crsvar and not fixbridge.FixBridge(fix).crsvar


# ---------------------------------------------------------------------------
# A saved plan and an edit
# ---------------------------------------------------------------------------
def test_a_saved_plan_keeps_the_variation(idx):
    plan = _plan(_approach(idx, "KAST", "I26", "AST", KAST_LIVE))
    d = plan.to_json()
    assert {leg.get("crsvar") for seg in d["segments"] for leg in seg["legs"]} == {"-15.0"}
    again = model.FlightPlan.from_json(d)
    assert [w.crsvar for w in again.waypoints] == [w.crsvar for w in plan.waypoints]


def test_a_plan_file_from_before_the_field_reads_as_none():
    wp = model.Waypoint.from_json({"id": "TAWBA", "type": "fix", "lat": 35.79, "lon": -81.31,
                                   "pt": "CF", "crs": 241.0})
    assert wp.crsvar == ""
    assert "crsvar" not in wp.to_json()
    # A number written by hand reads as the bus spells it; text is kept for
    # the engine to judge (BADVAR), never guessed at.
    assert model.Waypoint.from_json({"id": "A", "type": "fix", "lat": 0, "lon": 0, "crsvar": 6}).crsvar == "6.0"
    assert model.Waypoint.from_json({"id": "A", "type": "fix", "lat": 0, "lon": 0, "crsvar": "x"}).crsvar == "x"


def test_an_edit_around_the_procedure_keeps_the_variation(idx):
    plan = model.FlightPlan(waypoints=[model.Waypoint("SANFI", "fix", 35.9, -81.1)])
    L.insert(plan, "approach", _approach(idx, "KHKY", "I24", "BZM", KHKY_LIVE), "KHKY")
    before = [w.crsvar for w in plan.waypoints[1:]]
    plan.insert_before(0, model.Waypoint("KHKY", "airport", 35.74, -81.39))
    assert plan.waypoints[0].crsvar == ""
    assert [w.crsvar for w in plan.waypoints[2:]] == before
    # A pilot hold on the final is in the live variation.
    taw = next(i for i, w in enumerate(plan.waypoints) if w.id == "TAWBA" and w.pt == "CF")
    plan.insert_hold(taw, hold.hold_waypoint(plan.waypoints[taw], 61.0, "R", 4.0))
    assert plan.waypoints[taw + 1].pt == "HM" and plan.waypoints[taw + 1].crsvar == ""


def test_straight_in_drops_the_course_and_fly_the_reversal_brings_it_back(idx):
    plan = _plan(_approach(idx, "KHKY", "I24", "BZM", KHKY_LIVE))
    i = next(n for n, w in enumerate(plan.waypoints) if w.pt == "PI")
    coded = plan.waypoints[i].copy()
    hold.straight_in(plan, i)
    assert (plan.waypoints[i].pt, plan.waypoints[i].crs, plan.waypoints[i].crsvar) == ("TF", None, "")
    hold.fly_course_reversal(plan, i, coded)
    assert (plan.waypoints[i].pt, plan.waypoints[i].crs, plan.waypoints[i].crsvar) == ("PI", 106.4, "6.0")


# ---------------------------------------------------------------------------
# The map draws with the same value
# ---------------------------------------------------------------------------
def _slots(fix, plan, magvar):
    bridge = _bridge(fix, magvar)
    bridge.publish(plan)
    return bridge.read_route().waypoints


def _leg(paths, slot):
    return next(p for p in paths if p.to_slot == slot)


def _course_into(leg):
    """The true course a drawn leg arrives at its fix on."""
    (a_lat, a_lon), (b_lat, b_lon) = leg.points[-2], leg.points[-1]
    return (geo.initial_bearing(b_lat, b_lon, a_lat, a_lon) + 180.0) % 360.0


def test_the_drawn_final_is_the_coded_course_made_true_with_the_charted_value(fix, idx):
    # KHKY ILS 24: 241.0 at 6.0 W is 235.0 true whatever the live value.
    # That line passes 0.02 nm from TAWBA (the course is coded to a whole
    # degree; TAWBA to RW24 is 235.3 true), so the leg is drawn from TAWBA
    # itself: the line the pilot sees on the chart.
    plan = _plan(_approach(idx, "KHKY", "I24", "BZM", KHKY_LIVE))
    slots = _slots(fix, plan, KHKY_LIVE)
    taw, rw24 = slots[3], slots[4]
    final = _leg(LP.build_leg_paths(slots, KHKY_LIVE), 5)
    assert final.points == [(taw.lat, taw.lon), (rw24.lat, rw24.lon)]
    assert geo.initial_bearing(taw.lat, taw.lon, rw24.lat, rw24.lon) == pytest.approx(235.0, abs=0.3)


def test_with_no_charted_value_the_map_draws_as_before(fix, old_idx):
    plan = _plan(_approach(old_idx, "KHKY", "I24", "BZM", KHKY_LIVE))
    slots = _slots(fix, plan, KHKY_LIVE)
    assert {s.crsvar for s in slots} == {""}
    final = _leg(LP.build_leg_paths(slots, KHKY_LIVE), 5)
    (a_lat, a_lon), (b_lat, b_lon) = final.points[0], final.points[-1]
    # 233.2 true, 0.16 nm off TAWBA: the leg is drawn on the course line.
    assert final.points[-1] == (slots[4].lat, slots[4].lon)
    assert _course_into(final) == pytest.approx(241.0 - KHKY_LIVE, abs=0.02)


def test_the_procedure_turn_and_the_hold_are_drawn_with_the_charted_value(fix, idx):
    plan = _plan(_approach(idx, "KHKY", "I24", "BZM", KHKY_LIVE))
    slots = _slots(fix, plan, KHKY_LIVE)
    paths = LP.build_leg_paths(slots, KHKY_LIVE)
    blank = [fixbridge.RouteSlot(**{**vars(s), "crsvar": ""}) for s in slots]
    # The same route with the live value: every pattern moves.
    live = LP.build_leg_paths(blank, KHKY_LIVE)
    # With a live value of 6.0 the blank route is the charted one.
    charted = LP.build_leg_paths(blank, 6.0)
    for slot in (3, 9):   # the PI at TAWBA, the HM at BZM
        assert _leg(paths, slot).pattern == _leg(charted, slot).pattern
        assert _leg(paths, slot).pattern != _leg(live, slot).pattern
    # The turn's inbound course comes from the CF after it, in its variation.
    pi = slots[2]
    assert LP.procedure_turn_inbound(slots, 2) == 241.0
    assert LP.coded_true(pi, KHKY_LIVE) == pytest.approx(106.4 - 6.0)


def test_each_slot_uses_its_own_value(fix, idx):
    # KTLH S18: the final at SEMINOLE's 2.0 E, the climb at the airport's 5.0 W.
    plan = _plan(_approach(idx, "KTLH", "S18", "SZW", 0.0))
    slots = _slots(fix, plan, 0.0)
    paths = LP.build_leg_paths(slots, 0.0)
    # 174.9 true, the line from WAPIM into RW18 to within 0.04 deg; the
    # airport's value would have drawn it 7 deg off, on 167.9.
    assert _course_into(_leg(paths, 4)) == pytest.approx(172.9 + 2.0, abs=0.1)
    climb = _leg(paths, 5)
    (a_lat, a_lon), (b_lat, b_lon) = climb.points
    assert geo.initial_bearing(a_lat, a_lon, b_lat, b_lon) == pytest.approx(172.9 - 5.0, abs=0.02)


@pytest.mark.parametrize("text", ["nan", "inf", "x", "200", " "])
def test_a_value_the_engine_refuses_is_drawn_with_the_live_one(text):
    slot = fixbridge.RouteSlot(id="TAWBA", lat=35.78, lon=-81.30, type="fix", role="none", pt="CF",
                               crs=241.0, crsvar=text)
    assert LP.slot_variation(slot, KHKY_LIVE) == KHKY_LIVE


# ---------------------------------------------------------------------------
# FAFIF1's CF at the FAF after a course reversal takes the variation of the
# leg its course is read from
# ---------------------------------------------------------------------------
def _with_var(legs, *vars_):
    from dataclasses import replace
    return [replace(leg, recd_navaid_variation=v) for leg, v in zip(legs, vars_)]


def test_the_faf_cf_after_a_procedure_turn_takes_the_final_cfs_variation():
    from tests.flightplan import test_proc_load as P
    # The PI at MSN coded 1.0, the FAF's IF 2.0, the CF to DOBER 3.0: the
    # FAF's course is DOBER's 253.9, so its variation is DOBER's.
    trans = _with_var(P._C29_S28_MSN, 1.0)
    final = _with_var(P._C29_S28_FINAL, 2.0, 3.0, 3.0)
    wps = P._approach(trans, final).waypoints
    faf = next(w for w in wps if w.role == "faf")
    assert (faf.pt, faf.crs, faf.crsvar) == ("CF", 253.9, "3.0")


def test_the_faf_cf_after_a_hold_takes_the_holds_variation():
    from tests.flightplan import test_proc_load as P
    trans = _with_var(P._KAVX_VORA_SXC, -14.0)
    final = _with_var(P._KAVX_VORA_FINAL, -12.0, -12.0)
    wps = P._approach(trans, final).waypoints
    faf = next(w for w in wps if w.role == "faf")
    assert (faf.pt, faf.crs, faf.crsvar) == ("CF", 15.0, "-14.0")
