#  SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for pyefis.flightplan.xp_import -- FPLX6 (AER-8025).

X-Plane's plan, as fix-gateway's crossfill puts it on the XFPL block, rebuilt
from the panel's own navdata. The packs are the route-string tests' real
cycle-2611 rows (``fixtures/route_string_packs.json``), and the approach is
KSBA's ILS RWY 7 from ``ksba_procedures`` (cycle 2609). X-Plane's positions
for the entries are the ForeFlight export's, which the route-string tests
already hold to within 0.05 nm of the packs.
"""

import sqlite3

import pytest

from pyefis.flightplan import geo
from pyefis.flightplan import route_string
from pyefis.flightplan import xp_import as xi
from pyefis.flightplan.procedures import ProcedureIndex
from tests.flightplan import ksba_procedures
from tests.flightplan import test_route_string as rs_tests

WIRE = {"AIRPORT": 1, "VOR": 2, "INT": 4}
POS = {ident: (lat, lon) for ident, _t, lat, lon in rs_tests.KSBA_KPHX_FPL}
TYPE = {ident: WIRE[t] for ident, t, _la, _lo in rs_tests.KSBA_KPHX_FPL}
POS["KPMD"] = (34.629391, -118.084537)
TYPE["KPMD"] = 1
# GVO and RZS (FAA NASR, as fix-gateway's crossfill tests hold them), and KSMX.
POS.update({"GVO": (34.531319, -120.091087), "RZS": (34.509533, -119.770988),
            "KSMX": (34.899933, -120.458076)})
TYPE.update({"GVO": 2, "RZS": 2, "KSMX": 1})

# Bill's KSBA-KPMD bench plan as X-Plane's G1000 would hold it: every fix an
# entry, the airway in the via column of the fixes after its entry fix.
KPMD_ROUTE = [("KSBA", ""), ("FLOUT", ""), ("VTU", ""), ("HENER", "V485"), ("OHIGH", "V485"),
              ("TTE", ""), ("WRING", "V459"), ("AMONT", "V459"), ("LOPES", "V459"),
              ("PAIDD", ""), ("JEFFY", ""), ("LHS", "V459"), ("KPMD", "")]


def entry(ident, via="", typ=None, at=None):
    lat, lon = at or POS[ident]
    return xi.XfplEntry(id=ident, type=TYPE.get(ident, 4) if typ is None else typ, via=via,
                        lat=lat, lon=lon)


def xfpl(entries, header=(), seq=1, base=0):
    return xi.XfplBlock(seq=seq, base=base, cycle="2611", entries=tuple(entries),
                       header=tuple(header))


@pytest.fixture
def sources(tmp_path, shared_packs):
    index, graph, procs = rs_tests._sources(tmp_path, shared_packs)
    yield index, graph, procs
    graph.close()


@pytest.fixture(scope="module")
def shared_packs(tmp_path_factory):
    return rs_tests._build_all(tmp_path_factory.mktemp("xp_import_packs"))


def build(sources, plan, **kw):
    return xi.build(plan, *sources, cycle="2611", **kw)


def refusal(sources, plan):
    with pytest.raises(xi.ImportRefused) as e:
        build(sources, plan)
    assert len(str(e.value)) <= xi.MSG_MAX_LEN
    return str(e.value)


def ids(plan):
    return [w.id for w in plan.waypoints]


# ---------------------------------------------------------------------------
# What is taken
# ---------------------------------------------------------------------------
def test_the_bench_route_rebuilds_as_its_route_string_does(sources):
    """X-Plane's entries for KSBA-KPMD give the plan the route string gives:
    the same fixes from the same records, and the same airway segments."""
    plan = build(sources, xfpl([entry(i, v) for i, v in KPMD_ROUTE]))
    want = route_string.expand(rs_tests.KSBA_KPMD, *sources)
    assert ids(plan) == ids(want)
    assert [(w.type, w.lat, w.lon) for w in plan.waypoints] == \
        [(w.type, w.lat, w.lon) for w in want.waypoints]
    assert [(s.kind, s.ident, s.entry, s.exit) for s in plan.segments] == \
        [(s.kind, s.ident, s.entry, s.exit) for s in want.segments]
    assert plan.name == "KSBA-KPMD"
    assert plan.source == "xplane"


def test_x_planes_position_settles_an_ident_with_two_places(sources, shared_packs):
    """AA is two NDBs (Kenie, Minnesota; Cedar, Georgia): X-Plane's position
    picks one, where a typed route refuses both."""
    con = sqlite3.connect(str(shared_packs["navaids"]))
    rows = con.execute("SELECT name, lat, lon FROM navaids WHERE id = 'AA'").fetchall()
    con.close()
    cedar = next((lat, lon) for name, lat, lon in rows if name.lower().startswith("cedar"))
    plan = build(sources, xfpl([entry("KSBA"), entry("AA", typ=3, at=cedar), entry("KPMD")]))
    aa = plan.waypoints[1]
    assert aa.name.lower().startswith("cedar")
    assert geo.distance_nm(aa.lat, aa.lon, *cedar) < 0.01


def test_a_lat_lon_entry_is_a_user_waypoint_at_x_planes_position(sources):
    plan = build(sources, xfpl([entry("KSBA"), entry("BENCH12", typ=5, at=(34.7, -120.3)),
                                entry("KSMX")]))
    wp = plan.waypoints[1]
    assert (wp.id, wp.type, wp.lat, wp.lon, wp.name) == ("BENCH1", "user", 34.7, -120.3,
                                                         "BENCH12")


def test_a_sid_is_loaded_by_its_coded_ident(sources):
    plan = build(sources, xfpl([entry("KSBA"), entry("RZS"), entry("GVO"), entry("KSMX")],
                               [("DEPRWY", "RW25"), ("SID", "FLOUT5"), ("SIDTRANS", "RZS")]))
    sid = next(s for s in plan.segments if s.kind == "departure")
    assert (sid.pid, sid.trn, sid.rwy) == ("FLOUT5", "RZS", "RW25")
    assert sid.legs[-1].id == "RZS"
    assert ids(plan)[0] == "KSBA" and ids(plan)[-2:] == ["GVO", "KSMX"]


def test_a_star_is_loaded_by_its_coded_ident(sources):
    plan = build(sources, xfpl([entry("KSMX"), entry("GVO"), entry("KSBA")],
                               [("DESRWY", "RW25"), ("STAR", "PITBL2"), ("STARTRANS", "HEC")]))
    star = next(s for s in plan.segments if s.kind == "arrival")
    assert (star.pid, star.trn, star.rwy) == ("PITBL2", "HEC", "RW25")
    assert ids(plan)[-1] == "KSBA"


@pytest.fixture
def approach_sources(tmp_path, sources):
    index, graph, _procs = sources
    return index, graph, ProcedureIndex(ksba_procedures.build(tmp_path / "ksba.sqlite"))


def test_an_approach_is_loaded_with_its_transition(approach_sources):
    plan = xi.build(xfpl([entry("GVO"), entry("KSBA")], [("APP", "I07"), ("APPTRANS", "GVO")]),
                    *approach_sources)
    app = next(s for s in plan.segments if s.kind == "approach")
    assert (app.pid, app.trn, app.rwy) == ("I07", "GVO", "RW07")
    assert any(s.kind == "missed" for s in plan.segments)


def test_an_approach_without_a_transition_is_flown_from_vectors(approach_sources):
    plan = xi.build(xfpl([entry("GVO"), entry("KSBA")], [("APP", "I07")]), *approach_sources)
    app = next(s for s in plan.segments if s.kind == "approach")
    assert (app.pid, app.trn) == ("I07", "")
    assert app.ident.endswith("VECTORS")


# ---------------------------------------------------------------------------
# Refused whole, by name
# ---------------------------------------------------------------------------
def test_a_fix_our_navdata_lacks_is_named(sources):
    assert refusal(sources, xfpl([entry("KSBA"), entry("ZZZZZ", at=(34.5, -120.0)),
                                  entry("KSMX")])) == "XP FIX ZZZZZ NOT IN 2611"


def test_an_ident_out_of_reach_is_refused_with_the_distance(sources):
    lat, lon = POS["GVO"]
    msg = refusal(sources, xfpl([entry("KSBA"), entry("GVO", at=(lat + 2.0 / 60.0, lon)),
                                 entry("KSMX")]))
    assert msg == "XP FIX GVO 2.0NM OFF"


def test_an_airport_has_one_nm(sources):
    lat, lon = POS["KSMX"]
    plan = build(sources, xfpl([entry("KSBA"), entry("KSMX", at=(lat + 0.9 / 60.0, lon))]))
    assert ids(plan) == ["KSBA", "KSMX"]
    assert refusal(sources, xfpl([entry("KSBA"), entry("KSMX", at=(lat + 1.2 / 60.0, lon))])) \
        == "XP FIX KSMX 1.2NM OFF"


def test_an_airway_we_do_not_have_is_named(sources):
    assert refusal(sources, xfpl([entry("KSBA"), entry("VTU"), entry("OHIGH", "V999"),
                                  entry("KPMD")])) == "XP AIRWAY V999 NOT IN 2611"


def test_an_airway_through_other_fixes_differs(sources):
    # V485 from VTU to OHIGH passes HENER; X-Plane's run leaves it out.
    assert refusal(sources, xfpl([entry("KSBA"), entry("VTU"), entry("OHIGH", "V485"),
                                  entry("KPMD")])) == "XP AIRWAY V485 DIFFERS"


def test_a_procedure_we_do_not_have_is_named(sources):
    route = [entry("KSBA"), entry("RZS"), entry("KSMX")]
    assert refusal(sources, xfpl(route, [("SID", "FLOUT9")])) == "XP SID FLOUT9 NOT IN 2611"
    assert refusal(sources, xfpl(route, [("DEPRWY", "RW25"), ("SID", "FLOUT5"),
                                         ("SIDTRANS", "XYZ")])) == "XP SID FLOUT5.XYZ NOT IN 2611"
    assert refusal(sources, xfpl(route, [("SID", "FLOUT5"), ("SIDTRANS", "RZS")])) \
        == "XP SID FLOUT5 NO RUNWAY"
    assert refusal(sources, xfpl([entry("RZS"), entry("KSMX")], [("SID", "FLOUT5")])) \
        == "XP SID FLOUT5 NO AIRPORT"


def test_an_empty_plan_is_refused(sources):
    assert refusal(sources, xfpl([])) == "XP PLAN EMPTY"


def test_a_refusal_is_cut_to_xfamsg(sources):
    assert len(str(xi.ImportRefused("X" * 40))) == xi.MSG_MAX_LEN
