#  SPDX-License-Identifier: GPL-2.0-or-later
"""CRSVAR3 (billmallard/pyEfis#1218): the magenta final is the course the
engine flies.

The route this editor puts on the bus is loaded into the fix-gateway engine
itself (``FIXGW_FLIGHTPLAN_ENGINE``; locally ``FIX_GATEWAY_SRC``), the
final is made active, and the engine is asked for its cross-track at points
along the final the map draws. On the line the engine steers, every point
reads zero. KHKY ILS RWY 24 (6.0 W, live 7.8 W) and KAST ILS RWY 26
(15.0 E, live 13.0 E), from FAA CIFP 2610 (``crsvar_procedures.py``).

The control: with the charted value left off the map's slots, the same
final is drawn 2 deg off and the engine reads 0.1 nm and more along it.
"""

import pytest

from pyefis.flightplan import fixbridge, geo, model
from pyefis.flightplan import leg_paths as LP
from pyefis.flightplan import proc_load as L
from pyefis.flightplan.procedures import ProcedureIndex
from tests.flightplan import crsvar_procedures
from tests.flightplan.test_fixbridge import _define, _define_all_fp1_keys
from tests.instruments.test_map_hold_entry import engine_mod  # noqa: F401  (the fixture)

# (airport, approach, transition, live MAGVAR, the final's TO slot)
KHKY = ("KHKY", "I24", "BZM", 7.8, 5)
KAST = ("KAST", "I26", "AST", -13.0, 5)

_SLOT_NAMES = [name for name, _dtype, _blank in fixbridge.SLOT_FIELDS] + [fixbridge.CRSVAR_NAME]


def _published(fix, tmp_path, case):
    """Load the approach as the PROC page does, publish it, and return the
    bridge and the plan."""
    airport, ident, transition, live, _slot = case
    _define_all_fp1_keys(fix)
    _define(fix, "MAGVAR", "float", live)
    bridge = fixbridge.FixBridge(fix)
    index = ProcedureIndex(crsvar_procedures.build(tmp_path / "procedures.sqlite"))
    plan = model.FlightPlan()
    L.insert(plan, "approach",
             L.assemble(index, index.find(airport, "approach", ident), transition, magvar=live), airport)
    bridge.publish(plan)
    return bridge, plan


def _engine_on_the_bus(mod, fix):
    """The engine, loaded with the route block as the gateway reads it off
    the bus (fix-gateway plugin ``_read``: every slot field as written)."""
    db = fix.db
    count = db.get_item("FPLCOUNT").value
    route = []
    for i in range(1, count + 1):
        v = {name: db.get_item(f"FPL{i}{name}").value for name in _SLOT_NAMES}
        route.append(mod.Waypoint(
            v["ID"], v["LAT"], v["LON"], v["TYPE"], v["PT"], v["CRS"], v["DST"], v["ALT"], v["SPD"],
            v["SGI"], v["FLAGS"], v["CTRLAT"], v["CTRLON"], v["TURN"], v["CRSVAR"]))
    e = mod.Engine()
    e.load_route(route, "T", 1, mod.waypoint_segments(route))
    return e


def _engine_xtk_along(mod, fix, case, points):
    """The engine's cross-track (nm) at each of *points*, the final active."""
    _airport, _ident, _transition, live, slot = case
    e = _engine_on_the_bus(mod, fix)
    lat, lon = points[0]
    e.handle_command(f"1 ACT {slot}", (lat, lon, True))
    out = []
    for n, (lat, lon) in enumerate(points):
        res = e.update(lat, lon, 120.0, live, True, None, None, 1000.0 + n)
        assert e.act_leg == slot
        out.append(res["xtk"])
    return out


def _along(leg, n=9):
    """Points along the drawn leg, short of its fix (the engine sequences
    there)."""
    (a_lat, a_lon), (b_lat, b_lon) = leg.points[0], leg.points[-1]
    crs = geo.initial_bearing(a_lat, a_lon, b_lat, b_lon)
    d = geo.distance_nm(a_lat, a_lon, b_lat, b_lon)
    return [geo.destination_point(a_lat, a_lon, crs, d * k / (n + 1)) for k in range(n)]


def _drawn_final(route, case, charted=True):
    _airport, _ident, _transition, live, slot = case
    slots = route.waypoints
    if not charted:
        slots = [fixbridge.RouteSlot(**{**vars(s), "crsvar": ""}) for s in slots]
    return next(p for p in LP.build_leg_paths(slots, live) if p.to_slot == slot)


# How far off the engine's line the drawn final may be. KHKY: 235.0 true
# into RW24 passes 0.019 nm from TAWBA (the course is coded to a whole
# degree, 0.25 deg off the line from TAWBA over 4.4 nm), and the map draws a
# CF from the fix before it when its course line passes within 0.05 nm, so
# the drawn final is the chart's TAWBA-RW24 line, 0.019 nm off at TAWBA and
# 0 at the runway. KAST: JUNSA is 0.07 nm off, and the final is drawn on the
# course line itself.
@pytest.mark.parametrize("case,worst_nm", [(KHKY, 0.02), (KAST, 0.001)], ids=["KHKY-6.0W", "KAST-15.0E"])
def test_the_drawn_final_is_the_line_the_engine_flies(engine_mod, fix, tmp_path, case, worst_nm):  # noqa: F811
    bridge, _plan = _published(fix, tmp_path, case)
    route = bridge.read_route()
    assert route.waypoints[case[4] - 1].crsvar != ""
    xtk = _engine_xtk_along(engine_mod, fix, case, _along(_drawn_final(route, case)))
    assert max(abs(x) for x in xtk) < worst_nm
    # Converging on the runway, where the two meet.
    assert abs(xtk[-1]) < 0.005


@pytest.mark.parametrize("case", [KHKY, KAST], ids=["KHKY-6.0W", "KAST-15.0E"])
def test_drawn_with_the_live_value_the_final_is_off_the_engines(engine_mod, fix, tmp_path, case):  # noqa: F811
    # The positive control: the map as it drew before CRSVAR3, against the
    # engine flying the charted value.
    bridge, _plan = _published(fix, tmp_path, case)
    route = bridge.read_route()
    xtk = _engine_xtk_along(engine_mod, fix, case, _along(_drawn_final(route, case, charted=False)))
    assert max(abs(x) for x in xtk) > 0.1
