#  SPDX-License-Identifier: GPL-2.0-or-later
"""The map's heading to join the next course in a missed approach (MISSHDG2,
billmallard/pyEfis#1219): a ``VI`` then a ``CF`` is drawn from where the
climb ends along the heading to where it meets the course, marked
approximate, and the ``CF`` from there.

The slots are fix-gateway's encoder's, from FAA CIFP cycle 2613
(``fixtures/heading_legs.json``, provenance in its ``_source``): KHKY ILS
RWY 24 (CA 241, right heading 340, join 094 to BZM, hold) and KHSA ILS RWY
18-Z, the left-turn missed (CA 182, left heading 010, join 256.7 to STENN,
hold).
"""

import json
import pathlib

import pytest

from pyefis.flightplan import fixbridge, geo
from pyefis.flightplan import leg_paths as L
from pyefis.flightplan import vocab
from pyefis.flightplan.fixbridge import RouteBlock, RouteSegment
from pyefis.instruments.map.layers import flight_plan as fp_layer

_DATA = json.loads((pathlib.Path(__file__).parent / "fixtures" / "heading_legs.json").read_text())


def _route(name):
    d = _DATA[name]
    wps = [fixbridge.RouteSlot(id=i, lat=lat, lon=lon, type="fix", role="none", pt=pt,
                               crs=crs, alt=alt, turn=turn, dst=dst)
           for i, pt, crs, alt, turn, lat, lon, dst in d["slots"]]
    segs = [RouteSegment(vocab.SEGMENT_KINDS[kind], pid, "", "", first, last)
            for kind, pid, first, last in d["segments"]]
    for k, seg in enumerate(segs, 1):
        for n in range(seg.first, seg.last + 1):
            wps[n - 1].sgi = k
    return RouteBlock(name=name, seq=1, waypoints=wps, segments=segs), d["magvar"]


def _paths(name):
    route, magvar = _route(name)
    kinds = fp_layer.segment_kinds(route)
    return route, magvar, kinds, L.build_leg_paths(route.waypoints, magvar, kinds)


def _engine(**values):
    base = {"FPLSTATE": 1, "FPLACTLEG": 0, "FPLAPR": 0, "FPLFRLAT": 0.0, "FPLFRLON": 0.0,
            "WPLAT": 0.0, "WPLON": 0.0, "FPLCRS": 0.0}
    base.update(values)
    return {k: fixbridge.ItemValue(value=v, old=False, bad=False, fail=False)
            for k, v in base.items()}


def _vi(route):
    return next(n for n, w in enumerate(route.waypoints, 1) if w.pt == "VI")


@pytest.mark.parametrize("name, heading_mag, fix", [("KHKY", 340.0, "BZM"), ("KHSA", 10.0, "STENN")])
def test_the_heading_is_drawn_to_where_it_meets_the_course(name, heading_mag, fix):
    route, magvar, _kinds, paths = _paths(name)
    vi = _vi(route)
    leg = next(p for p in paths if p.to_slot == vi)
    climb = next(p for p in paths if p.to_slot == vi - 1)
    cf = route.waypoints[vi]
    assert cf.pt == "CF" and cf.id == fix
    assert leg.heading and not leg.vector
    start, meet = leg.points
    # From where the climb is drawn to end, along the coded heading made true.
    assert start == climb.points[-1]
    assert geo.initial_bearing(*start, *meet) == pytest.approx((heading_mag - magvar) % 360.0, abs=0.2)
    # On the course into the fix, and before the fix along it.
    course = (cf.crs - magvar) % 360.0
    back = geo.destination_point(cf.lat, cf.lon, (course + 180.0) % 360.0, 20.0)
    assert abs(geo.cross_track_nm(*meet, *back, cf.lat, cf.lon)) < 0.02
    assert geo.initial_bearing(*meet, cf.lat, cf.lon) == pytest.approx(course, abs=0.5)
    # The course leg is drawn from that point to its fix.
    join = next(p for p in paths if p.to_slot == vi + 1)
    assert geo.distance_nm(*join.points[0], *meet) < 0.01
    assert join.points[-1] == (cf.lat, cf.lon)


def test_khsa_meets_its_course_about_2_nm_before_stenn():
    # fix-gateway MISSHDG1's note: the heading starts 4 nm past STENN's abeam
    # and meets its course 2 nm before it (in still air).
    route, _magvar, _kinds, paths = _paths("KHSA")
    vi = _vi(route)
    meet = next(p for p in paths if p.to_slot == vi).points[-1]
    stenn = route.waypoints[vi]
    assert 1.0 < geo.distance_nm(*meet, stenn.lat, stenn.lon) < 3.0


def test_the_heading_gets_no_fly_by_arc_at_either_end():
    route, magvar, _kinds, paths = _paths("KHKY")
    vi = _vi(route)
    ta = [1.0] * len(route.waypoints)
    L.apply_flyby_turns(paths, route.waypoints, ta, magvar)
    assert len(next(p for p in paths if p.to_slot == vi).points) == 2


def test_without_segment_kinds_it_is_the_stub_as_before():
    route, magvar = _route("KHKY")
    leg = next(p for p in L.build_leg_paths(route.waypoints, magvar) if p.to_slot == _vi(route))
    assert leg.vector and not leg.heading
    assert geo.distance_nm(*leg.points[0], *leg.points[1]) == pytest.approx(L.VECTOR_STUB_NM, abs=0.01)


@pytest.mark.parametrize("pt", ["VM", "VA"])
def test_a_vm_or_va_in_the_missed_is_the_stub_as_before(pt):
    route, magvar = _route("KHKY")
    vi = _vi(route)
    route.waypoints[vi - 1].pt = pt
    paths = L.build_leg_paths(route.waypoints, magvar, fp_layer.segment_kinds(route))
    leg = next(p for p in paths if p.to_slot == vi)
    assert leg.vector and not leg.heading


def test_a_vi_outside_the_missed_is_the_stub():
    route, magvar = _route("KHKY")
    route.segments = [RouteSegment("approach", "I24", "", "", 1, len(route.waypoints))]
    for w in route.waypoints:
        w.sgi = 1
    paths = L.build_leg_paths(route.waypoints, magvar, fp_layer.segment_kinds(route))
    assert next(p for p in paths if p.to_slot == _vi(route)).vector


def test_a_heading_that_meets_the_course_past_the_fix_is_the_stub():
    # Heading 060 from KHKY's climb end meets BZM's 094 course east of BZM.
    route, magvar = _route("KHKY")
    vi = _vi(route)
    route.waypoints[vi - 1].crs = 60.0
    paths = L.build_leg_paths(route.waypoints, magvar, fp_layer.segment_kinds(route))
    assert next(p for p in paths if p.to_slot == vi).vector


def test_heading_intercept_geometry():
    fix = (35.0, -81.0)
    start = geo.destination_point(*fix, 225.0, 10.0)
    meet = L.heading_intercept(start, 0.0, fix, 90.0)
    assert meet is not None and abs(meet[0] - fix[0]) < 0.001 and meet[1] < fix[1]
    assert L.heading_intercept(start, 90.0, fix, 90.0) is None     # parallel
    assert L.heading_intercept(start, 180.0, fix, 90.0) is None    # behind
    assert L.heading_intercept(start, 0.0, fix, 270.0) is None     # the fix already passed


# -- the layer's styles --------------------------------------------------------
def _draws(name, **engine):
    route, _magvar, kinds, paths = _paths(name)
    return route, paths, fp_layer.build_leg_draws(route, _engine(**engine), paths, kinds)


def test_the_heading_is_styled_heading_and_the_join_missed():
    route, paths, draws = _draws("KHKY", FPLACTLEG=2)
    vi = _vi(route)
    styles = {paths[k].to_slot: s for _c, _w, s, (kind, k) in draws if kind == "path"}
    assert styles[vi] == "heading" and styles[vi + 1] == "missed"
    assert fp_layer._STYLE_PEN["heading"] not in (fp_layer._STYLE_PEN["missed"],
                                                  fp_layer._STYLE_PEN["vector"])


def test_the_active_heading_is_drawn_on_its_path_with_the_from_point_failed():
    # On a heading leg the engine flags FPLFRLAT/LON failed (MISSHDG1); the
    # heading is still drawn where it is flown, not from a 0/0 FROM.
    route, _magvar, kinds, paths = _paths("KHKY")
    vi = _vi(route)
    engine = _engine(FPLACTLEG=vi, FPLPHASE="HEADING")
    engine["FPLFRLAT"] = fixbridge.ItemValue(value=0.0, old=False, bad=False, fail=True)
    draws = fp_layer.build_leg_draws(route, engine, paths, kinds)
    active = [(s, ref) for c, _w, s, ref in draws if c == fp_layer.ACTIVE]
    assert active == [("heading", ("path", [p.to_slot for p in paths].index(vi)))]


def test_a_heading_the_engine_says_will_not_join_is_the_vector_stub():
    route, paths, draws = _draws("KHSA", FPLSTATE=3, FPLACTLEG=5, FPLPHASE="VECTORS")
    vi = _vi(route)
    assert vi == 5
    active = [(s, ref) for c, _w, s, ref in draws if c == fp_layer.ACTIVE]
    assert len(active) == 1 and active[0][0] == "vector" and active[0][1][0] == "line"
    a, b = active[0][1][1]
    leg = next(p for p in paths if p.to_slot == vi)
    assert a == leg.points[0]
    assert geo.distance_nm(*a, *b) == pytest.approx(L.VECTOR_STUB_NM, abs=0.01)
    # A leg ahead of it is drawn as planned.
    _route_, paths, ahead = _draws("KHSA", FPLSTATE=3, FPLACTLEG=4, FPLPHASE="VECTORS")
    assert "heading" in {s for _c, _w, s, _r in ahead}
