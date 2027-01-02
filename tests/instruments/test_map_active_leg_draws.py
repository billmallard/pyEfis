#  SPDX-License-Identifier: GPL-2.0-or-later
"""The active leg's magenta line on the map (LEGDRAW1, billmallard/pyEfis
#1229): what :func:`build_leg_draws` strokes for the leg being flown.

The procedure is the one seen on the bench: KHKY ILS RWY 24 via BZM, the
procedure turn at TAWBA (``PI`` 106.4, left, 10 NM) and the final ``CF``
241 back to TAWBA. The engine values are fix-gateway's: during the turn
``FPLFRLAT``/``LON`` is the anchor of the part being flown
(``Engine._pt_geometry``: the 180's end on the way in, the points in
``procedure_turn_points.json``) with ``FPLPHASE`` PTURN; on the ``CF`` it
is the synthetic anchor ``CF_VIRTUAL_FROM_NM`` back along the course
(``Engine._leg_from_anchor``).
"""

import json
import pathlib

from pyefis.flightplan import fixbridge, geo
from pyefis.flightplan import leg_paths as fp_legs
from pyefis.instruments.map.layers import flight_plan as fp_layer
from tests.instruments.test_map_flight_plan_layer import _engine

MAGVAR = 7.8
BZM = (35.86885278, -81.24052778)
TAWBA = (35.786575, -81.305625)
PT = json.loads((pathlib.Path(__file__).parents[1] / "flightplan" / "fixtures"
                 / "procedure_turn_points.json").read_text())["KHKY"]
LEG, DIRECT = 1, 2


def _slot(id, lat, lon, pt="TF", **kw):
    return fixbridge.RouteSlot(id=id, lat=lat, lon=lon, type="fix", role="none", pt=pt, **kw)


def _khky():
    slots = [_slot("BZM", *BZM, pt="IF"),
             _slot("TAWBA", *TAWBA, pt="PI", crs=106.4, dst=10.0, turn="L"),
             _slot("TAWBA", *TAWBA, pt="CF", crs=241.0)]
    route = fixbridge.RouteBlock(name="KHKY", seq=1, waypoints=slots)
    return route, fp_legs.build_leg_paths(slots, MAGVAR)


def _cf_anchor(fix, crs_mag, magvar=MAGVAR):
    back = (crs_mag - magvar + 180.0) % 360.0
    return geo.destination_point(fix[0], fix[1], back, fp_legs.CF_ANCHOR_NM)


def _active(draws):
    return [ref for color, _w, _s, ref in draws if color == fp_layer.ACTIVE]


def _engine_at(act, fr, to, **kw):
    return _engine(FPLSTATE=kw.pop("FPLSTATE", LEG), FPLACTLEG=act, FPLFRLAT=fr[0],
                   FPLFRLON=fr[1], WPLAT=to[0], WPLON=to[1], **kw)


# ---------------------------------------------------------------------------
# The final after the procedure turn: from the intercept, not 50 NM out.
# ---------------------------------------------------------------------------
def test_active_cf_after_the_turn_is_drawn_from_the_intercept():
    route, paths = _khky()
    draws = fp_layer.build_leg_draws(route, _engine_at(3, _cf_anchor(TAWBA, 241.0), TAWBA,
                                                       FPLPHASE="TERM"), paths)
    assert _active(draws) == [("path", 1)]
    start, end = paths[1].points[0], paths[1].points[-1]
    # The CF's path starts where the turn joins it, a few NM out.
    assert geo.distance_nm(*start, *paths[0].pattern[-1]) < 0.06
    assert end == TAWBA
    assert geo.distance_nm(*start, *TAWBA) < 10.0


def test_active_cf_with_a_turn_at_its_fix_is_still_drawn_from_the_intercept():
    # On the bench the engine anticipates a small turn at TAWBA onto RW24
    # (FPLfTA 0.019 NM). The layer rounds it on a copy of the paths
    # (apply_flyby_turns, as FlightPlanLayer._apply_turns), which redraws
    # the active leg from the FROM point only after a direct-to.
    route, paths = _khky()
    route.waypoints.append(_slot("RW24", 35.74498333, -81.37956111, pt="CF", crs=241.0))
    paths = fp_legs.build_leg_paths(route.waypoints, MAGVAR)
    anchor = _cf_anchor(TAWBA, 241.0)
    lead = fp_legs.apply_flyby_turns(paths, route.waypoints, [0.0, 0.0, 0.019, 0.0], MAGVAR, 3, anchor)
    draws = fp_layer.build_leg_draws(route, _engine_at(3, anchor, TAWBA, FPLPHASE="TERM"), paths, lead=lead)
    assert _active(draws) == [("path", 1)]
    assert geo.distance_nm(*paths[1].points[0], *paths[0].pattern[-1]) < 0.06


def test_active_cf_entered_direct_is_drawn_on_its_course():
    # A direct-to a CF's fix is still flown on the CF's course from the
    # engine's anchor, so the map draws the course, not 50 NM of it.
    route, paths = _khky()
    draws = fp_layer.build_leg_draws(route, _engine_at(3, _cf_anchor(TAWBA, 241.0), TAWBA,
                                                       FPLSTATE=DIRECT), paths)
    assert _active(draws) == [("path", 1)]


# ---------------------------------------------------------------------------
# The procedure turn being flown: the turn, and no line to its fix.
# ---------------------------------------------------------------------------
def test_active_procedure_turn_draws_only_the_turn():
    route, paths = _khky()
    for fr in (TAWBA, PT["turn_start"], PT["reverse_start"], PT["reverse_end"]):
        draws = fp_layer.build_leg_draws(route, _engine_at(2, tuple(fr), TAWBA, FPLPHASE="PTURN"), paths)
        assert _active(draws) == [("pattern", 0)], fr


def test_procedure_turn_fix_still_ahead_draws_the_leg_in_and_the_turn():
    route, paths = _khky()
    draws = fp_layer.build_leg_draws(route, _engine_at(2, BZM, TAWBA, FPLPHASE="TERM"), paths)
    assert _active(draws) == [("line", (BZM, TAWBA)), ("pattern", 0)]


def test_a_gateway_without_fplphase_draws_the_turn_as_before():
    route, paths = _khky()
    fr = tuple(PT["reverse_end"])
    draws = fp_layer.build_leg_draws(route, _engine_at(2, fr, TAWBA), paths)
    assert _active(draws) == [("line", (fr, TAWBA)), ("pattern", 0)]


def test_active_hold_draws_only_its_racetrack():
    fix = (35.0, -81.0)
    slots = [_slot("A", 35.2, -81.2, pt="IF"), _slot("H", *fix, pt="HM", crs=45.0, dst=4.0, turn="R")]
    route = fixbridge.RouteBlock(name="H", seq=1, waypoints=slots)
    paths = fp_legs.build_leg_paths(slots, 0.0)
    for fr in (geo.destination_point(*fix, 225.0, fp_legs.CF_ANCHOR_NM), (35.03, -80.95)):
        draws = fp_layer.build_leg_draws(route, _engine_at(2, fr, fix, FPLPHASE="HOLD"), paths)
        assert _active(draws) == [("pattern", 0)]


# ---------------------------------------------------------------------------
# The other legs with a synthetic anchor, or no fix.
# ---------------------------------------------------------------------------
def _ca_vi():
    a = (35.0, -81.0)
    ca_pt = geo.destination_point(*a, 300.0, 2.0)
    slots = [_slot("A", *a, pt="IF"), _slot("", *ca_pt, pt="CA", crs=300.0),
             _slot("", 0.0, 0.0, pt="VI", crs=250.0)]
    route = fixbridge.RouteBlock(name="M", seq=1, waypoints=slots)
    return route, fp_legs.build_leg_paths(slots, 0.0), ca_pt


def test_active_ca_is_drawn_along_its_course_not_from_the_anchor():
    route, paths, ca_pt = _ca_vi()
    draws = fp_layer.build_leg_draws(route, _engine_at(2, _cf_anchor(ca_pt, 300.0, 0.0), ca_pt), paths)
    assert _active(draws) == [("path", 0)]


def test_active_heading_leg_after_a_ca_is_its_stub_not_a_line():
    # After a CA the engine's FROM is where the climb ended, not the CA's
    # drawn end; on HEADING it writes the TO position as 0/0.
    route, paths, _ca_pt = _ca_vi()
    draws = fp_layer.build_leg_draws(route, _engine_at(3, (35.02, -81.05), (0.0, 0.0),
                                                       FPLPHASE="HEADING"), paths)
    assert _active(draws) == [("path", 1)]


# ---------------------------------------------------------------------------
# What the FROM -> TO line is right for, drawn as it was.
# ---------------------------------------------------------------------------
def _tf_route():
    slots = [_slot(f"W{i}", 35.0 + 0.1 * i, -81.0 - 0.1 * i) for i in range(3)]
    return (fixbridge.RouteBlock(name="T", seq=1, waypoints=slots),
            fp_legs.build_leg_paths(slots), [(s.lat, s.lon) for s in slots])


def test_ordinary_tf_leg_is_the_line_from_its_previous_fix():
    route, paths, pts = _tf_route()
    draws = fp_layer.build_leg_draws(route, _engine_at(3, pts[1], pts[2]), paths)
    assert _active(draws) == [("line", (pts[1], pts[2]))]


def test_direct_to_a_plan_fix_is_the_line_from_where_it_was_entered():
    route, paths, pts = _tf_route()
    fr = (34.5, -80.5)
    draws = fp_layer.build_leg_draws(route, _engine_at(3, fr, pts[2], FPLSTATE=DIRECT), paths)
    assert _active(draws) == [("line", (fr, pts[2]))]


def test_direct_to_a_tf_fix_from_about_50_nm_is_still_the_line():
    route, paths, pts = _tf_route()
    fr = geo.destination_point(*pts[2], 90.0, fp_legs.CF_ANCHOR_NM)
    draws = fp_layer.build_leg_draws(route, _engine_at(3, fr, pts[2], FPLSTATE=DIRECT), paths)
    assert _active(draws) == [("line", (fr, pts[2]))]


def test_tf_leg_joined_off_its_path_is_the_line_from_the_join():
    # ACT from present position with the aircraft off the leg: the engine
    # flies from there, and that is drawn.
    route, paths, pts = _tf_route()
    fr = (35.12, -81.05)
    draws = fp_layer.build_leg_draws(route, _engine_at(3, fr, pts[2]), paths)
    assert _active(draws) == [("line", (fr, pts[2]))]
