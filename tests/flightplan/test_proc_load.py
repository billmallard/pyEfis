#  SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for pyefis.flightplan.proc_load -- PA7 (billmallard/pyEfis#238,
AER-1606): assembling a coded procedure into segments and placing it in a
route. The procedures are KSBA's, decoded from the golden CIFP fixture
(``ksba_procedures.py``)."""

import pytest

from pyefis.flightplan import fixbridge, geo, hold, model
from pyefis.flightplan import proc_load as L
from pyefis.flightplan.procedures import Procedure, ProcedureIndex, ProcedureLeg
from tests.flightplan import ksba_procedures
from tests.flightplan.test_fixbridge import _define, _define_all_fp1_keys


@pytest.fixture()
def idx(tmp_path):
    return ProcedureIndex(ksba_procedures.build(tmp_path / "procedures.sqlite"))


def _ksba():
    return model.Waypoint("KSBA", "airport", *ksba_procedures.KSBA)


def _ids(seg):
    return [w.id for w in seg.legs]


def _leg(**kw):
    values = dict(seq=10, path_term="TF", fix_id="FIX", lat=34.0, lon=-119.0, fix_type=None,
                  recd_navaid=None, theta=None, rho=None, course=None, dist_nm=None,
                  time_min=None, alt_desc=None, alt1_ft=None, alt2_ft=None, speed_kt=None,
                  turn_dir=None, rnp=None, flags=0, centre_fix=None, centre_lat=None,
                  centre_lon=None, arc_radius_nm=None)
    values.update(kw)
    return ProcedureLeg(**values)


# ---------------------------------------------------------------------------
# What the PROC page offers
# ---------------------------------------------------------------------------
def test_names_read_the_way_a_pilot_says_them(idx):
    apr = idx.find("KSBA", "approach", "I07")
    assert L.procedure_name(apr) == "ILS07"
    assert L.segment_ident(apr, "GOLET") == "ILS07.GOLET"
    assert L.segment_ident(apr, L.VECTORS) == "ILS07.VECTORS"
    sid = idx.find("KSBA", "sid", "FLOUT5")
    assert L.segment_ident(sid, "VTU", "RW07") == "FLOUT5.RW07.VTU"
    assert L.segment_ident(sid, L.NO_TRANSITION, "RW07") == "FLOUT5.RW07"
    star = idx.find("KSBA", "star", "PITBL2")
    assert L.segment_ident(star, "HEC", "RW25") == "PITBL2.HEC.RW25"


def test_transition_and_runway_choices_come_from_the_pack(idx):
    apr = idx.find("KSBA", "approach", "I07")
    assert L.transition_choices(idx, apr) == ["GOLET", "GVO", L.VECTORS]
    assert L.runway_choices(idx, apr) == []
    sid = idx.find("KSBA", "sid", "FLOUT5")
    assert L.transition_choices(idx, sid) == ["GVO", "RZS", "VTU", L.NO_TRANSITION]
    assert L.runway_choices(idx, sid) == ["RW07", "RW15B", "RW25"]
    star = idx.find("KSBA", "star", "PITBL2")
    assert L.transition_choices(idx, star) == ["HEC", "PORPS", L.NO_TRANSITION]
    assert L.runway_choices(idx, star) == ["RW07", "RW25"]


# ---------------------------------------------------------------------------
# Approaches
# ---------------------------------------------------------------------------
def test_vectors_to_final_loads_the_final_and_the_missed_approach(idx):
    apr = idx.find("KSBA", "approach", "I07")
    approach, missed = L.assemble(idx, apr, L.VECTORS, magvar=-12.0)
    assert (approach.kind, approach.ident, approach.cycle) == ("approach", "ILS07.VECTORS", "2609")
    assert _ids(approach) == ["HABUT", "GOYED", "NAPPS", "RW07"]
    assert [w.pt for w in approach.legs] == ["IF", "CF", "CF", "CF"]
    assert [w.alt for w in approach.legs] == ["+3500", "+2600", "+1800", "@64"]
    assert [w.crs for w in approach.legs[1:]] == [75.0, 75.0, 75.0]
    assert (missed.kind, missed.ident) == ("missed", "ILS07")
    assert [w.pt for w in missed.legs] == ["CA", "CF", "HM"]
    # Every slot came from a coded procedure.
    assert all(w.flags & L.FLAG_FROM_PROCEDURE for s in (approach, missed) for w in s.legs)


def test_approach_roles_come_from_the_data(idx):
    # The pack sets its FAF bit on HABUT too (ARINC "final approach course
    # fix", WDC 'I'); the published FAF is NAPPS ('F'), the one nearest the
    # MAP. Two FAFs would also break the model's one-FAF rule.
    apr = idx.find("KSBA", "approach", "I07")
    approach, missed = L.assemble(idx, apr, "GOLET")
    roles = {w.id or w.pt: w.role for s in (approach, missed) for w in s.legs}
    assert roles["GOLET"] == "mahp"           # the missed approach's hold fix
    assert approach.legs[0].role == "iaf"     # GOLET, the transition's IAF
    assert roles["HABUT"] == "none"
    assert roles["NAPPS"] == "faf"
    assert roles["RW07"] == "map"
    plan = model.FlightPlan(segments=[approach, missed])
    faf_i, map_i = plan.approach()
    assert (plan.waypoints[faf_i].id, plan.waypoints[map_i].id) == ("NAPPS", "RW07")


def test_the_missed_approach_climb_has_no_fix_and_sits_on_its_course(idx):
    apr = idx.find("KSBA", "approach", "I07")
    approach, missed = L.assemble(idx, apr, L.VECTORS, magvar=-12.0)
    ca, rw07 = missed.legs[0], approach.legs[-1]
    assert (ca.id, ca.pt, ca.crs, ca.alt) == ("", "CA", 74.6, "+700")
    # 2 nm on the true course (magnetic 074.6 + 12 east) from the MAP.
    assert geo.distance_nm(rw07.lat, rw07.lon, ca.lat, ca.lon) == pytest.approx(2.0, abs=1e-3)
    assert geo.initial_bearing(rw07.lat, rw07.lon, ca.lat, ca.lon) == pytest.approx(86.6, abs=0.05)
    assert L.leg_label(ca) == "075° TO +700"


def test_a_one_minute_hold_reaches_the_bus_as_a_distance_at_the_hold_speed(idx):
    apr = idx.find("KSBA", "approach", "I07")
    hm = L.assemble(idx, apr, L.VECTORS)[1].legs[-1]
    assert (hm.pt, hm.id, hm.turn, hm.crs, hm.dst) == ("HM", "GOLET", "R", 307.0, 1.5)
    hm = L.assemble(idx, apr, L.VECTORS, hold_speed_kt=120.0)[1].legs[-1]
    assert hm.dst == 2.0


def test_the_transition_joins_the_final_at_one_slot(idx):
    # The GOLET transition ends CF HABUT and the final opens IF HABUT: one
    # fix, so one slot. Two would be a zero-length leg.
    apr = idx.find("KSBA", "approach", "I07")
    approach, _ = L.assemble(idx, apr, "GOLET")
    assert _ids(approach) == ["GOLET", "LOBER", "LOBER", "HABUT", "GOYED", "NAPPS", "RW07"]
    assert [w.pt for w in approach.legs][:4] == ["IF", "TF", "FC", "CF"]


def test_a_leg_the_engine_cannot_fly_is_passed_through_never_coerced(idx):
    # Guardrail 1: the FC leg stays FC. The engine refuses the route whole;
    # this module does not drop it or turn it into a TF.
    apr = idx.find("KSBA", "approach", "I07")
    approach, _ = L.assemble(idx, apr, "GVO")
    assert "FC" in [w.pt for w in approach.legs]


def test_an_approach_needs_a_transition(idx):
    apr = idx.find("KSBA", "approach", "I07")
    with pytest.raises(L.ProcedureLoadError, match="SELECT A TRANSITION"):
        L.assemble(idx, apr, None)
    with pytest.raises(L.ProcedureLoadError, match="NOT A TRANSITION"):
        L.assemble(idx, apr, "NOSUCH")


# ---------------------------------------------------------------------------
# Departures and arrivals
# ---------------------------------------------------------------------------
def test_a_departure_flies_runway_then_en_route(idx):
    sid = idx.find("KSBA", "sid", "FLOUT5")
    (seg,) = L.assemble(idx, sid, "VTU", "RW07", magvar=-12.0, origin=_ksba())
    assert (seg.kind, seg.ident) == ("departure", "FLOUT5.RW07.VTU")
    # VA off the runway, CI, CF FLOUT; the VTU transition's IF FLOUT is the
    # same slot as the CF FLOUT before it.
    assert [(w.id, w.pt) for w in seg.legs] == [("", "VA"), ("", "CI"), ("FLOUT", "CF"),
                                                 ("VTU", "TF")]
    va = seg.legs[0]
    assert geo.distance_nm(*ksba_procedures.KSBA, va.lat, va.lon) == pytest.approx(2.0, abs=1e-3)
    assert L.leg_label(va) == "HDG 075°"
    assert seg.legs[0].alt == "+413"


def test_a_departure_with_runway_transitions_needs_a_runway(idx):
    sid = idx.find("KSBA", "sid", "FLOUT5")
    with pytest.raises(L.ProcedureLoadError, match="SELECT A RUNWAY"):
        L.assemble(idx, sid, "VTU", None, origin=_ksba())


def test_a_leg_with_no_fix_and_nothing_before_it_refuses_the_load(idx):
    sid = idx.find("KSBA", "sid", "FLOUT5")
    with pytest.raises(L.ProcedureLoadError, match="NO FIX TO START FROM"):
        L.assemble(idx, sid, "VTU", "RW07")


def test_an_arrival_flies_en_route_then_common_then_runway(idx):
    star = idx.find("KSBA", "star", "PITBL2")
    (seg,) = L.assemble(idx, star, "HEC", "RW25")
    assert (seg.kind, seg.ident) == ("arrival", "PITBL2.HEC.RW25")
    assert _ids(seg) == ["HEC", "FRIRR", "HMBOY", "PITBL", "TELLA", "STBBZ", "HHOME", "LCLRK",
                         "LCLRK"]
    assert seg.legs[-1].pt == "FM"            # vectors at the end, as coded
    assert seg.legs[-2].flags & L.FLAG_FLYOVER


# ---------------------------------------------------------------------------
# Altitude constraints
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("desc,a1,a2,expected", [
    ("+", 3500, None, "+3500"), ("-", 5000, None, "-5000"), (None, 1800, None, "@1800"),
    ("@", 1800, None, "@1800"), ("B", 4000, 2900, "B2900,4000"), ("J", 3500, 1800, "+3500"),
    ("H", 1800, 1800, "+1800"), ("G", 2000, 1900, "@2000"), ("C", None, 6000, "+6000"),
    (None, None, None, ""),
])
def test_altitude_descriptors_pack_into_the_guide_notation(desc, a1, a2, expected):
    assert L._alt_text(_leg(alt_desc=desc, alt1_ft=a1, alt2_ft=a2)) == expected


def test_an_unknown_altitude_descriptor_refuses_the_load():
    with pytest.raises(L.ProcedureLoadError, match="ALTITUDE CODE"):
        L._alt_text(_leg(alt_desc="Z", alt1_ft=3000))


def test_an_rf_takes_its_centre_and_radius_from_the_pack():
    wp = L._waypoint(_leg(path_term="RF", centre_lat=34.1, centre_lon=-119.2, arc_radius_nm=2.5,
                          turn_dir="L"), None, magvar=0.0, hold_speed_kt=90.0,
                     resolve_navaid=None)
    assert (wp.ctr_lat, wp.ctr_lon, wp.dst, wp.turn) == (34.1, -119.2, 2.5, "L")


def test_an_af_centre_is_its_navaid_or_left_empty_for_the_engine_to_refuse():
    leg = _leg(path_term="AF", recd_navaid="GVO", rho=12.0, turn_dir="R")
    wp = L._waypoint(leg, None, magvar=0.0, hold_speed_kt=90.0,
                     resolve_navaid=lambda ident, lat, lon: (34.53, -120.09))
    assert (wp.ctr_lat, wp.ctr_lon, wp.dst) == (34.53, -120.09, 12.0)
    wp = L._waypoint(leg, None, magvar=0.0, hold_speed_kt=90.0,
                     resolve_navaid=lambda ident, lat, lon: None)
    assert (wp.ctr_lat, wp.ctr_lon) == (0.0, 0.0)


# ---------------------------------------------------------------------------
# Placing a procedure in a route
# ---------------------------------------------------------------------------
def _route(*idents):
    pos = {"KSBA": ksba_procedures.KSBA, "KSMX": (34.89894, -120.45759),
           "RZS": (34.50953, -119.77099), "HEC": (34.79702, -116.46292)}
    return model.FlightPlan(waypoints=[
        model.Waypoint(i, "airport" if i.startswith("K") else "vor", *pos[i]) for i in idents])


def _layout(plan):
    return [(s.kind, s.ident or s.entry) for s in plan.segments]


def test_procedures_go_where_the_guide_puts_them(idx):
    # Departure, En route, Arrival, Approach (guide p. 3-65), whatever order
    # they are loaded in; the destination airport stays last.
    plan = _route("KSBA", "RZS", "KSBA")
    L.insert(plan, "approach", L.assemble(idx, idx.find("KSBA", "approach", "I07"), L.VECTORS),
             "KSBA")
    L.insert(plan, "arrival", L.assemble(idx, idx.find("KSBA", "star", "PITBL2"), "PORPS", "RW07"),
             "KSBA")
    L.insert(plan, "departure",
             L.assemble(idx, idx.find("KSBA", "sid", "FLOUT5"), "VTU", "RW07", origin=_ksba()),
             "KSBA")
    assert _layout(plan) == [("waypoint", "KSBA"), ("departure", "FLOUT5.RW07.VTU"),
                             ("waypoint", "RZS"), ("arrival", "PITBL2.PORPS.RW07"),
                             ("approach", "ILS07.VECTORS"), ("missed", "ILS07"),
                             ("waypoint", "KSBA")]


def test_loading_a_procedure_replaces_the_one_of_that_kind(idx):
    apr = idx.find("KSBA", "approach", "I07")
    plan = _route("RZS", "KSBA")
    L.insert(plan, "approach", L.assemble(idx, apr, L.VECTORS), "KSBA")
    L.insert(plan, "approach", L.assemble(idx, apr, "GOLET"), "KSBA")
    assert _layout(plan) == [("waypoint", "RZS"), ("approach", "ILS07.GOLET"),
                             ("missed", "ILS07"), ("waypoint", "KSBA")]


def test_removing_an_approach_removes_its_missed_approach_too(idx):
    plan = _route("RZS", "KSBA")
    before = plan.to_json()
    L.insert(plan, "approach", L.assemble(idx, idx.find("KSBA", "approach", "I07"), "GOLET"),
             "KSBA")
    assert L.remove(plan, "approach") is True
    assert plan.to_json() == before
    assert L.remove(plan, "approach") is False


def test_a_waypoint_at_the_procedure_start_is_merged_into_it(idx):
    # HEC entered by hand, then a STAR that starts IF HEC: one slot at HEC.
    plan = _route("KSMX", "HEC", "KSBA")
    notices = L.insert(plan, "arrival",
                       L.assemble(idx, idx.find("KSBA", "star", "PITBL2"), "HEC", "RW25"), "KSBA")
    assert _layout(plan) == [("waypoint", "KSMX"), ("arrival", "PITBL2.HEC.RW25"),
                             ("waypoint", "KSBA")]
    assert notices == ["HEC MERGED INTO PITBL2.HEC.RW25"]
    assert [w.id for w in plan.waypoints].count("HEC") == 1


def _star_ending_at_golet():
    """A STAR whose last fix is the approach's IAF -- the common RNAV-era
    junction. Synthetic: PITBL2's runway transition re-coded to end at
    GOLET (with its real position)."""
    procs = list(ksba_procedures.PROCEDURES)
    legs = [leg for leg in ksba_procedures.LEGS if leg[0] != 11]
    legs.append((11, 10, "IF", "TELLA", 34.37067, -119.49486, "waypoint") + (None,) * 12
                + (0, None, None, None, None))
    legs.append((11, 20, "TF", "GOLET", 34.28135, -119.864375, "waypoint") + (None,) * 6
                + ("+", 5000) + (None,) * 4 + (0, None, None, None, None))
    return procs, legs


def test_a_procedure_that_starts_where_another_ends_shares_the_fix(tmp_path):
    procs, legs = _star_ending_at_golet()
    idx = ProcedureIndex(ksba_procedures.build(tmp_path / "p.sqlite", procs,
                                               ksba_procedures.TRANSITIONS, legs))
    plan = _route("HEC", "KSBA")
    L.insert(plan, "arrival", L.assemble(idx, idx.find("KSBA", "star", "PITBL2"), "HEC", "RW25"),
             "KSBA")
    L.insert(plan, "approach", L.assemble(idx, idx.find("KSBA", "approach", "I07"), "GOLET"),
             "KSBA")
    ids = [w.id for w in plan.waypoints]
    assert ids.count("GOLET") == 3          # end of STAR, and the missed CF + HM
    arrival, approach = plan.segments[0], plan.segments[1]
    assert arrival.legs[-1].id == "GOLET" and arrival.legs[-1].role == "iaf"
    assert approach.legs[0].id == "LOBER"
    # Removing the STAR gives the approach its IF back.
    L.remove(plan, "arrival")
    approach = plan.segments[L.loaded(plan, "approach")[0]]
    assert (approach.legs[0].id, approach.legs[0].pt) == ("GOLET", "IF")


def test_a_pilot_faf_blocks_an_approach_and_leaves_the_plan_alone(idx):
    plan = _route("RZS", "KSBA")
    plan.set_role(0, "faf")
    before = plan.to_json()
    with pytest.raises(model.FlightPlanError, match="CLEAR THE FAF/MAP ON RZS"):
        L.insert(plan, "approach", L.assemble(idx, idx.find("KSBA", "approach", "I07"),
                                              L.VECTORS), "KSBA")
    assert plan.to_json() == before


def test_a_procedure_that_does_not_fit_is_not_loaded(idx):
    plan = model.FlightPlan(waypoints=[
        model.Waypoint(f"W{i:02d}", "fix", 30.0 + i * 0.01, -100.0)
        for i in range(model.MAX_WAYPOINTS - 3)])
    before = plan.to_json()
    with pytest.raises(model.FlightPlanError, match="ROUTE FULL"):
        L.insert(plan, "approach", L.assemble(idx, idx.find("KSBA", "approach", "I07"),
                                              L.VECTORS), "KSBA")
    assert plan.to_json() == before


# ---------------------------------------------------------------------------
# On the bus
# ---------------------------------------------------------------------------
def test_a_loaded_approach_crosses_the_bus_as_two_segments(fix, idx):
    _define_all_fp1_keys(fix)
    _define(fix, "MAGVAR", "float", -12.0)
    bridge = fixbridge.FixBridge(fix)
    plan = _route("RZS", "KSBA")
    L.insert(plan, "approach", L.assemble(idx, idx.find("KSBA", "approach", "I07"), L.VECTORS),
             "KSBA")
    bridge.publish(plan)
    db = fix.db
    # RZS, 4 approach legs, 3 missed legs, KSBA.
    assert db.get_item("FPLCOUNT").value == 9
    assert [db.get_item(f"FPLS{k}KIND").value for k in range(1, 5)] == [0, 4, 5, 0]
    assert [db.get_item(f"FPLS{k}ID").value for k in (2, 3)] == ["ILS07.VECTORS", "ILS07"]
    assert (db.get_item("FPLS3ENT").value, db.get_item("FPLS3EXT").value) == ("", "GOLET")
    assert db.get_item("FPLDBCYC").value == "2609"
    assert db.get_item("FPL4FLAGS").value == 0x20 | 0x04          # NAPPS, FAF
    assert db.get_item("FPL5FLAGS").value == 0x20 | 0x08 | 0x01   # RW07, MAP, fly-over
    assert (db.get_item("FPL8PT").value, db.get_item("FPL8DST").value) == ("HM", 1.5)
    assert db.get_item("FPL8FLAGS").value == 0x20 | 0x10          # GOLET hold, MAHP
    # The bus is the truth: the plan read back has the same segments.
    assert bridge.read_plan().to_json()["segments"] == plan.to_json()["segments"]


# ---------------------------------------------------------------------------
# FPLX7: the coded idents beside the display name
# ---------------------------------------------------------------------------
def test_each_procedure_carries_its_coded_ident_transition_and_runway(idx):
    apr = idx.find("KSBA", "approach", "I07")
    approach, missed = L.assemble(idx, apr, "GVO", magvar=-12.0)
    assert (approach.pid, approach.trn, approach.rwy) == ("I07", "GVO", "RW07")
    # The missed approach repeats its approach's three.
    assert (missed.pid, missed.trn, missed.rwy) == ("I07", "GVO", "RW07")
    approach, _ = L.assemble(idx, apr, L.VECTORS, magvar=-12.0)
    assert (approach.pid, approach.trn) == ("I07", "")
    sid = idx.find("KSBA", "sid", "FLOUT5")
    (seg,) = L.assemble(idx, sid, "VTU", "RW07", magvar=-12.0, origin=_ksba())
    assert (seg.pid, seg.trn, seg.rwy) == ("FLOUT5", "VTU", "RW07")
    (seg,) = L.assemble(idx, sid, L.NO_TRANSITION, "RW07", magvar=-12.0, origin=_ksba())
    assert (seg.pid, seg.trn) == ("FLOUT5", "")
    star = idx.find("KSBA", "star", "PITBL2")
    (seg,) = L.assemble(idx, star, "HEC", "RW25")
    assert (seg.pid, seg.trn, seg.rwy) == ("PITBL2", "HEC", "RW25")


def test_d_and_s_approaches_share_a_name_but_not_a_code():
    """Brief FPLX1 5.3: both prefixes display as VORDME, so the name alone
    cannot tell X-Plane which approach to load."""
    s29 = Procedure(9, "KSMX", "approach", "S29", "29", "S", None, "2611")
    d29 = Procedure(10, "KSMX", "approach", "D29", "29", "D", None, "2611")
    assert L.procedure_name(s29) == L.procedure_name(d29) == "VORDME29"
    assert L.coded_idents(s29, "GVO")["pid"] == "S29"
    assert L.coded_idents(d29, "GVO")["pid"] == "D29"
    assert L.coded_idents(s29, "GVO")["rwy"] == "RW29"
    # A circling approach has no runway of its own.
    vor_a = Procedure(11, "KSMX", "approach", "VOR-A", None, "V", None, "2611")
    assert L.coded_idents(vor_a, L.VECTORS) == {"pid": "VOR-A", "trn": "", "rwy": ""}


def test_inserting_a_procedure_keeps_its_codes(idx):
    plan = _route("RZS", "KSBA")
    L.insert(plan, "approach", L.assemble(idx, idx.find("KSBA", "approach", "I07"), "GVO"),
             "KSBA")
    approach = plan.segments[L.loaded(plan, "approach")[0]]
    assert (approach.pid, approach.trn, approach.rwy) == ("I07", "GVO", "RW07")


def test_a_procedure_the_pilot_cuts_is_no_longer_the_coded_one(idx):
    plan = _route("RZS", "KSBA")
    L.insert(plan, "approach", L.assemble(idx, idx.find("KSBA", "approach", "I07"), L.VECTORS),
             "KSBA")
    k = L.loaded(plan, "approach")[0]
    i = sum(len(s.legs) for s in plan.segments[:k]) + 1     # GOYED, mid-approach
    plan.remove(i)
    assert all(s.pid == "" for s in plan.segments if s.kind == "approach")


def test_the_codes_survive_a_saved_plan_file(idx):
    plan = _route("RZS", "KSBA")
    L.insert(plan, "approach", L.assemble(idx, idx.find("KSBA", "approach", "I07"), "GVO"),
             "KSBA")
    again = model.FlightPlan.from_json(plan.to_json())
    assert [(s.pid, s.trn, s.rwy) for s in again.segments] == \
        [(s.pid, s.trn, s.rwy) for s in plan.segments]
    # A waypoint row writes none of them.
    assert "pid" not in plan.to_json()["segments"][0]


def test_the_codes_cross_the_bus_and_come_back(fix, idx):
    _define_all_fp1_keys(fix)
    _define(fix, "MAGVAR", "float", -12.0)
    bridge = fixbridge.FixBridge(fix)
    assert bridge.segment_codes
    plan = _route("RZS", "KSBA")
    L.insert(plan, "approach", L.assemble(idx, idx.find("KSBA", "approach", "I07"), "GVO"),
             "KSBA")
    bridge.publish(plan)
    db = fix.db
    assert [db.get_item(f"FPLS{k}PID").value for k in range(1, 5)] == ["", "I07", "I07", ""]
    assert (db.get_item("FPLS2TRN").value, db.get_item("FPLS2RWY").value) == ("GVO", "RW07")
    assert [(s.pid, s.trn, s.rwy) for s in bridge.read_plan().segments] == \
        [(s.pid, s.trn, s.rwy) for s in plan.segments]
    # A shorter plan blanks the rows it no longer uses.
    bridge.publish(_route("RZS", "KSBA"))
    assert db.get_item("FPLS2PID").value == ""


def test_a_gateway_from_before_fplx7_gets_no_codes(fix, idx):
    for key, dtype, blank in fixbridge.route_key_specs():
        _define(fix, key, dtype, blank)
    from tests.flightplan.test_fixbridge import _ENGINE_DEFAULTS, _ENGINE_DTYPES
    for key, dtype in _ENGINE_DTYPES.items():
        _define(fix, key, dtype, _ENGINE_DEFAULTS[dtype])
    bridge = fixbridge.FixBridge(fix)
    assert bridge.available and not bridge.segment_codes
    plan = _route("RZS", "KSBA")
    L.insert(plan, "approach", L.assemble(idx, idx.find("KSBA", "approach", "I07"), "GVO"),
             "KSBA")
    bridge.publish(plan)
    assert fix.db.get_item("FPLS2ID").value == "ILS07.GVO"
    assert all(s.pid == "" for s in bridge.read_plan().segments)


# ---------------------------------------------------------------------------
# PTURN2 (pyEfis #1214): after a procedure turn. KHKY ILS RWY 24, FAA CIFP
# cycle 2613, as the pack holds it.
# ---------------------------------------------------------------------------
_TAWBA = dict(fix_id="TAWBA", lat=35.786575, lon=-81.305625)
_MIRTY = dict(fix_id="MIRTY", lat=35.82449167, lon=-81.238075)
_BZM = dict(fix_id="BZM", lat=35.86885278, lon=-81.24052778, fix_type="vor")
_PI = _leg(path_term="PI", course=106.4, dist_nm=10.0, turn_dir="L", alt_desc="+", alt1_ft=3400,
           flags=L.PACK_IAF, **_TAWBA)
_KHKY_BZM = [_leg(path_term="IF", **_BZM), _leg(alt_desc="+", alt1_ft=4200, **_TAWBA), _PI]
_KHKY_FINAL = [_leg(path_term="IF", alt_desc="J", alt1_ft=3400, **_MIRTY),
               _leg(path_term="CF", course=241.0, alt_desc="H", alt1_ft=2700, flags=L.PACK_FAF, **_TAWBA),
               _leg(path_term="CF", fix_id="RW24", lat=35.74498333, lon=-81.37956111, course=241.0,
                    alt1_ft=1243, flags=L.PACK_MAP)]


def _assembled(transition, final):
    return [w for _p, _f, w in L._assemble_legs(
        [("transition", transition), ("final", final)], None, magvar=7.8,
        hold_speed_kt=L.HOLD_SPEED_KT, resolve_navaid=None)]


def _coding(legs):
    return [(w.id, w.pt) for w in legs]


def test_after_a_procedure_turn_the_plan_joins_the_final_course():
    legs = _assembled(_KHKY_BZM, _KHKY_FINAL)
    assert _coding(legs) == [("BZM", "IF"), ("TAWBA", "TF"), ("TAWBA", "PI"), ("TAWBA", "CF"), ("RW24", "CF")]
    assert legs[3].crs == 241.0


def test_a_stepdown_fix_on_the_final_is_kept_after_a_procedure_turn():
    step = _leg(path_term="CF", fix_id="STEPP", lat=35.81, lon=-81.26, course=241.0, alt_desc="+", alt1_ft=3000)
    legs = _assembled(_KHKY_BZM, [_KHKY_FINAL[0], step, *_KHKY_FINAL[1:]])
    assert _coding(legs)[2:5] == [("TAWBA", "PI"), ("STEPP", "CF"), ("TAWBA", "CF")]
    assert legs[3].alt == "+3000"


def test_without_a_procedure_turn_the_finals_first_fix_stays():
    sanfi = [_leg(path_term="IF", fix_id="SANFI", lat=35.9, lon=-81.1)]
    assert ("MIRTY", "IF") in _coding(_assembled(sanfi, _KHKY_FINAL))
    hold = [_leg(path_term="HF", course=241.0, dist_nm=4.0, turn_dir="L", **_TAWBA)]
    assert ("MIRTY", "IF") in _coding(_assembled(hold, _KHKY_FINAL))


def test_a_final_that_does_not_open_on_a_course_keeps_its_first_fix():
    final = [_KHKY_FINAL[0], _leg(path_term="TF", **_TAWBA)]
    assert ("MIRTY", "IF") in _coding(_assembled(_KHKY_BZM, final))


def test_cleared_straight_in_past_the_procedure_turn_goes_on_to_the_final():
    plan = model.FlightPlan()
    plan.segments.append(model.Segment(kind="approach", legs=_assembled(_KHKY_BZM, _KHKY_FINAL), ident="ILS24.BZM"))
    coded = plan.waypoints[2].copy()
    hold.straight_in(plan, 2)
    assert _coding(plan.waypoints)[1:] == [("TAWBA", "TF"), ("TAWBA", "TF"), ("TAWBA", "CF"), ("RW24", "CF")]
    hold.fly_course_reversal(plan, 2, coded)
    assert _coding(plan.waypoints)[2] == ("TAWBA", "PI")


# ---------------------------------------------------------------------------
# FAFIF1 (pyEfis #1217): the final's IF at the fix the transition ends on is
# the FAF. FAA CIFP cycle 2613, as the pack holds it, up to the MAP.
# ---------------------------------------------------------------------------
_KALB_H01Z_MUJIK = [
    _leg(path_term="IF", fix_id="MUJIK", lat=42.55505833, lon=-73.79638333, fix_type="waypoint"),
    _leg(fix_id="ZANEG", lat=42.68171389, lon=-73.80185556, fix_type="waypoint", course=11.2, dist_nm=7.6,
         alt_desc="+", alt1_ft=1400)]
_KALB_H01Z_FINAL = [
    _leg(path_term="IF", fix_id="ZANEG", lat=42.68171389, lon=-73.80185556, fix_type="waypoint",
         alt_desc="+", alt1_ft=1400, flags=L.PACK_FAF),
    _leg(fix_id="RW01", lat=42.73716667, lon=-73.80425833, fix_type="runway", course=11.2, dist_nm=3.3,
         alt1_ft=340, flags=L.PACK_MAP | L.PACK_FLYOVER)]
_KABQ_H03Z_TNTOE = [
    _leg(path_term="IF", fix_id="TNTOE", lat=34.95433056, lon=-106.55215278, fix_type="waypoint", alt1_ft=10000,
         speed_kt=210),
    _leg(fix_id="PLNET", lat=34.91398333, lon=-106.60001667, fix_type="waypoint", alt_desc="+", alt1_ft=9000),
    _leg(path_term="RF", fix_id="BILDE", lat=34.95680278, lon=-106.69681111, fix_type="waypoint", course=1.2,
         dist_nm=7.3, alt_desc="+", alt1_ft=6900, turn_dir="R", centre_lat=34.94686667, centre_lon=-106.64092222,
         arc_radius_nm=2.81431518841313),
    _leg(path_term="RF", fix_id="GERNL", lat=34.98002222, lon=-106.68151944, fix_type="waypoint", course=33.8,
         dist_nm=1.6, alt_desc="+", alt1_ft=6500, turn_dir="R", centre_lat=34.94686667, centre_lon=-106.64092222,
         arc_radius_nm=2.8201081672709676)]
_KABQ_H03Z_FINAL = [
    _leg(path_term="IF", fix_id="GERNL", lat=34.98002222, lon=-106.68151944, fix_type="waypoint",
         alt_desc="+", alt1_ft=6500, flags=L.PACK_FAF),
    _leg(fix_id="RW03", lat=35.02224722, lon=-106.63060278, fix_type="runway", alt1_ft=5365,
         flags=L.PACK_MAP | L.PACK_FLYOVER)]
_AK = dict(fix_id="AK", lat=41.06973333, lon=-81.38736667, fix_type="ndb")
_1G3_N02_ACO = [
    _leg(path_term="IF", fix_id="ACO", lat=41.10790278, lon=-81.20151944, fix_type="vor"),
    _leg(alt_desc="+", alt1_ft=3100, **_AK),
    _leg(path_term="PI", course=126.1, dist_nm=10.0, alt_desc="+", alt1_ft=3100, turn_dir="R", flags=L.PACK_IAF,
         **_AK),
    _leg(path_term="CF", course=351.1, dist_nm=6.0, alt_desc="+", alt1_ft=2800, **_AK)]
_1G3_N02_FINAL = [
    _leg(path_term="IF", alt_desc="+", alt1_ft=2800, flags=L.PACK_FAF, **_AK),
    _leg(path_term="CF", fix_id="RW02", lat=41.14609444, lon=-81.41617222, fix_type="runway", course=351.1,
         dist_nm=4.8, alt1_ft=1159, flags=L.PACK_MAP | L.PACK_FLYOVER)]
_GON = dict(fix_id="GON", lat=41.33040278, lon=-72.05198611, fix_type="vor")
_0B8_VORA_FLIBB = [
    _leg(path_term="IF", fix_id="FLIBB", lat=41.22703889, lon=-72.422275, fix_type="waypoint"),
    _leg(alt_desc="+", alt1_ft=5000, flags=L.PACK_FLYOVER, **_GON),
    _leg(path_term="HF", course=182.9, time_min=1.0, alt_desc="+", alt1_ft=2000, turn_dir="L",
         flags=L.PACK_IAF | 0x10, **_GON)]
_0B8_VORA_FINAL = [
    _leg(path_term="IF", alt_desc="+", alt1_ft=2000, flags=L.PACK_FAF, **_GON),
    _leg(path_term="CF", fix_id="MAFYA", lat=41.25326667, lon=-72.03189444, fix_type="waypoint", course=182.9,
         dist_nm=4.7, alt1_ft=7, flags=L.PACK_MAP | L.PACK_FLYOVER)]
_MSN = dict(fix_id="MSN", lat=43.14483611, lon=-89.33969722, fix_type="vor")
_C29_S28_MSN = [
    _leg(path_term="PI", course=28.9, dist_nm=10.0, alt_desc="+", alt1_ft=3500, turn_dir="R", flags=L.PACK_IAF,
         **_MSN)]
_C29_S28_FINAL = [
    _leg(path_term="IF", alt_desc="+", alt1_ft=3500, flags=L.PACK_FAF, **_MSN),
    _leg(path_term="CF", fix_id="DOBER", lat=43.13131389, lon=-89.41907778, fix_type="waypoint", course=253.9,
         dist_nm=3.6, alt_desc="+", alt1_ft=2500),
    _leg(path_term="CF", fix_id="RW28", lat=43.11302778, lon=-89.52588056, fix_type="runway", course=253.9,
         dist_nm=4.8, alt1_ft=963, flags=L.PACK_MAP | L.PACK_FLYOVER)]
_SXC = dict(fix_id="SXC", lat=33.37505556, lon=-118.41991111, fix_type="vor")
_KAVX_VORA_SXC = [
    _leg(path_term="HF", course=15.0, time_min=1.0, alt_desc="+", alt1_ft=3400, turn_dir="L",
         flags=L.PACK_IAF | 0x10, **_SXC)]
_KAVX_VORA_FINAL = [
    _leg(path_term="IF", alt_desc="+", alt1_ft=3100, flags=L.PACK_FAF, **_SXC),
    _leg(path_term="CF", fix_id="MAJUZ", lat=33.40157222, lon=-118.41603056, fix_type="waypoint", course=352.0,
         dist_nm=1.6, alt1_ft=1602, flags=L.PACK_MAP | L.PACK_FLYOVER)]


def _approach(transition, final):
    """The loaded approach as a plan: the slots with their roles."""
    slots = L._assemble_legs([("transition", transition), ("final", final)], None, magvar=0.0,
                             hold_speed_kt=L.HOLD_SPEED_KT, resolve_navaid=None)
    L._set_approach_roles(slots)
    return model.FlightPlan(segments=[model.Segment(kind="approach", legs=[w for _p, _f, w in slots])])


def _roles(plan):
    return [(w.id, w.pt, w.role) for w in plan.waypoints]


def _faf(plan):
    faf_i, map_i = plan.approach()
    assert faf_i is not None and map_i is not None
    return plan.waypoints[faf_i]


@pytest.mark.parametrize("transition, final, coded", [
    # After a TF or an RF, the slot the final's IF merged into is the FAF.
    (_KALB_H01Z_MUJIK, _KALB_H01Z_FINAL,
     [("MUJIK", "IF", "none"), ("ZANEG", "TF", "faf"), ("RW01", "TF", "map")]),
    (_KABQ_H03Z_TNTOE, _KABQ_H03Z_FINAL,
     [("TNTOE", "IF", "none"), ("PLNET", "TF", "none"), ("BILDE", "RF", "none"), ("GERNL", "RF", "faf"),
      ("RW03", "TF", "map")]),
    # A procedure turn the FAA codes with its CF back to the fix: that CF.
    (_1G3_N02_ACO, _1G3_N02_FINAL,
     [("ACO", "IF", "none"), ("AK", "TF", "none"), ("AK", "PI", "iaf"), ("AK", "CF", "faf"), ("RW02", "CF", "map")]),
], ids=["TF", "RF", "PI-then-CF"])
def test_the_slot_the_faf_merged_into_is_the_faf(transition, final, coded):
    plan = _approach(transition, final)
    assert _roles(plan) == coded
    assert _faf(plan).role == "faf"


@pytest.mark.parametrize("transition, final, coded, inbound, alt", [
    (_0B8_VORA_FLIBB, _0B8_VORA_FINAL,
     [("FLIBB", "IF", "none"), ("GON", "TF", "none"), ("GON", "HF", "iaf"), ("GON", "CF", "faf"),
      ("MAFYA", "CF", "map")], 182.9, "+2000"),
    # The hold's inbound course, not the final's: the final turns 23 deg at SXC.
    (_KAVX_VORA_SXC, _KAVX_VORA_FINAL,
     [("SXC", "HF", "iaf"), ("SXC", "CF", "faf"), ("MAJUZ", "CF", "map")], 15.0, "+3100"),
    # A procedure turn with no CF back to its fix: the final course it joins.
    (_C29_S28_MSN, _C29_S28_FINAL,
     [("MSN", "PI", "iaf"), ("MSN", "CF", "faf"), ("DOBER", "CF", "none"), ("RW28", "CF", "map")],
     253.9, "+3500"),
], ids=["HF", "HF-turning-FAF", "PI"])
def test_after_a_course_reversal_at_the_faf_the_faf_is_its_own_slot(transition, final, coded, inbound, alt):
    # On the reversal slot the FAF would go active outbound and in the hold
    # (the engine goes active within 2 nm of the FAF on the leg to it).
    plan = _approach(transition, final)
    assert _roles(plan) == coded
    faf = _faf(plan)
    assert (faf.crs, faf.alt, faf.dst) == (inbound, alt, 0.0)
    assert faf.flags & L.FLAG_FROM_PROCEDURE


def test_the_reversal_keeps_its_own_altitude_and_the_faf_the_finals():
    plan = _approach(_KAVX_VORA_SXC, _KAVX_VORA_FINAL)
    assert [w.alt for w in plan.waypoints[:2]] == ["+3400", "+3100"]


@pytest.mark.parametrize("transition, final", [
    (_0B8_VORA_FLIBB, _0B8_VORA_FINAL), (_C29_S28_MSN, _C29_S28_FINAL), (_1G3_N02_ACO, _1G3_N02_FINAL)],
    ids=["HF", "PI", "PI-then-CF"])
def test_cleared_straight_in_and_flying_the_reversal_after_all_keep_the_faf(transition, final):
    plan = _approach(transition, final)
    i = next(n for n, w in enumerate(plan.waypoints) if hold.is_course_reversal(w))
    coded, faf = plan.waypoints[i].copy(), _faf(plan)
    hold.straight_in(plan, i)
    assert plan.waypoints[i].pt == "TF"
    assert _faf(plan) is faf
    hold.fly_course_reversal(plan, i, coded)
    assert plan.waypoints[i].pt == coded.pt
    assert _faf(plan) is faf


def test_vectors_to_final_keeps_the_faf_on_the_finals_if():
    slots = L._assemble_legs([("final", _C29_S28_FINAL)], None, magvar=0.0, hold_speed_kt=L.HOLD_SPEED_KT,
                             resolve_navaid=None)
    L._set_approach_roles(slots)
    assert [(w.id, w.pt, w.role) for _p, _f, w in slots][0] == ("MSN", "IF", "faf")


def test_a_merged_if_gives_its_slot_what_the_slot_does_not_code():
    # KGGG ILS 13 via GODHO: the transition's AF ends at GORDE with no
    # altitude, the final's IF codes +2500. KCLW RNAV A via BAYPO: the IF
    # at KABZE is the IAF. Where both code an altitude, the transition's is
    # the one it arrives at the fix with (PAOT RNAV 27 via LIYRE, +2500 and
    # +2000).
    slot = _leg(fix_id="GORDE", alt_desc=None, alt1_ft=None)
    merged = [w for _p, _f, w in L._assemble_legs(
        [("transition", [slot]), ("final", [_leg(path_term="IF", fix_id="GORDE", alt_desc="+", alt1_ft=2500,
                                                 speed_kt=180, flags=L.PACK_IAF)])],
        None, magvar=0.0, hold_speed_kt=L.HOLD_SPEED_KT, resolve_navaid=None)]
    assert [(w.id, w.alt, w.spd) for w in merged] == [("GORDE", "+2500", 180)]
    slots = L._assemble_legs([("transition", [slot]), ("final", [_leg(path_term="IF", fix_id="GORDE",
                                                                      flags=L.PACK_IAF)])],
                             None, magvar=0.0, hold_speed_kt=L.HOLD_SPEED_KT, resolve_navaid=None)
    L._set_approach_roles(slots)
    assert slots[0][2].role == "iaf"
    both = [w for _p, _f, w in L._assemble_legs(
        [("transition", [_leg(fix_id="LIYRE", alt_desc="+", alt1_ft=2500, speed_kt=200)]),
         ("final", [_leg(path_term="IF", fix_id="LIYRE", alt_desc="+", alt1_ft=2000, speed_kt=180)])],
        None, magvar=0.0, hold_speed_kt=L.HOLD_SPEED_KT, resolve_navaid=None)]
    assert [(w.alt, w.spd) for w in both] == [("+2500", 200)]
