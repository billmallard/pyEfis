#  SPDX-License-Identifier: GPL-2.0-or-later
"""A user waypoint by radial and distance, or by two radials crossing
(BRF21, AER-7926). The expected positions are worked by hand on the
equator, where the spherical trig closes in one line each:

- 60 NM due east (or north) of (0, 0) is 60 / R radians of longitude (or
  latitude), R = ``geo.EARTH_RADIUS_NM``: 0.999326 deg.
- The 045 radial of (0, 0) and the 315 radial of (0, 2) meet over (0, 1).
  The right spherical triangle there has a 1 deg leg on the equator and a
  45 deg angle at the station, so by Napier's rule tan(lat) = sin(1 deg) *
  tan(45 deg): lat = atan(sin(1 deg)) = 0.999848 deg.
"""

import math

import pytest

from pyefis.flightplan import radial_fix as rf
from pyefis.flightplan.geo import EARTH_RADIUS_NM
from pyefis.flightplan.waypoints import Waypoint, WaypointError

DEG_60NM = math.degrees(60.0 / EARTH_RADIUS_NM)          # 0.999326
CROSS_LAT = math.degrees(math.atan(math.sin(math.radians(1.0))))  # 0.999848


def _vor(ident, lat, lon, dec=0.0, wtype="vor"):
    return Waypoint(id=ident, type=wtype, lat=lat, lon=lon, declination=dec)


def test_hand_values():
    assert DEG_60NM == pytest.approx(0.999326, abs=1e-6)
    assert CROSS_LAT == pytest.approx(0.999848, abs=1e-6)


# -- radial and distance ------------------------------------------------------
@pytest.mark.parametrize("dec, radial", [(0.0, 90.0), (15.0, 75.0), (-10.0, 100.0)])
def test_radial_distance_east_with_declination(dec, radial):
    """TRUE = MAG + E: the 075 radial of a 15E station runs true east, as
    does the 100 radial of a 10W one."""
    lat, lon = rf.radial_distance(_vor("AAA", 0.0, 0.0, dec), radial, 60.0)
    assert lat == pytest.approx(0.0, abs=1e-9)
    assert lon == pytest.approx(DEG_60NM, abs=1e-9)


def test_radial_360_is_north():
    lat, lon = rf.radial_distance(_vor("AAA", 0.0, 0.0), 360.0, 60.0)
    assert (lat, lon) == pytest.approx((DEG_60NM, 0.0), abs=1e-9)


def test_station_declination_not_todays_variation_moves_the_point():
    """LAX is aligned to 15E. Turning its 090 radial with today's 11.3E puts
    the 30 NM point 1.9 NM off, which is why the station value is required."""
    lax = _vor("LAX", 33.93314911, -118.43201277, 15.0)
    today = _vor("LAX", 33.93314911, -118.43201277, 11.3)
    a = rf.radial_distance(lax, 90.0, 30.0)
    b = rf.radial_distance(today, 90.0, 30.0)
    from pyefis.flightplan import geo
    assert geo.distance_nm(*a, *b) == pytest.approx(30.0 * 2 * math.sin(math.radians(3.7 / 2)),
                                                     abs=0.01)


# -- radial crossing radial ---------------------------------------------------
def test_crossing_hand_computed():
    lat, lon = rf.radial_crossing(_vor("AAA", 0.0, 0.0), 45.0, _vor("BBB", 0.0, 2.0), 315.0)
    assert lat == pytest.approx(CROSS_LAT, abs=1e-9)
    assert lon == pytest.approx(1.0, abs=1e-9)


def test_crossing_applies_each_station_declination():
    """10E and 5W stations: the 035 and 320 radials are true 045 and 315."""
    lat, lon = rf.radial_crossing(_vor("AAA", 0.0, 0.0, 10.0), 35.0,
                                  _vor("BBB", 0.0, 2.0, -5.0), 320.0)
    assert (lat, lon) == pytest.approx((CROSS_LAT, 1.0), abs=1e-9)


def test_crossing_order_does_not_matter():
    a, b = _vor("AAA", 0.0, 0.0), _vor("BBB", 0.0, 2.0)
    assert rf.radial_crossing(b, 315.0, a, 45.0) == pytest.approx(
        rf.radial_crossing(a, 45.0, b, 315.0), abs=1e-9)


def test_crossing_at_the_second_station():
    """BBB lies on AAA's 090 radial, so BBB's 360 radial crosses it at BBB."""
    lat, lon = rf.radial_crossing(_vor("AAA", 0.0, 0.0), 90.0, _vor("BBB", 0.0, 2.0), 360.0)
    assert (lat, lon) == pytest.approx((0.0, 2.0), abs=1e-9)


@pytest.mark.parametrize("r1, r2, message", [
    # NE from AAA, SE from BBB: they met only behind BBB.
    (45.0, 135.0, "RADIALS DO NOT CROSS"),
    # Both due north: parallel, meeting only at the pole, 5,400 NM out.
    (360.0, 360.0, "RADIALS DO NOT CROSS WITHIN 999 NM"),
    # Both along the equator: one line, every point a crossing.
    (90.0, 90.0, "RADIALS LIE ON ONE LINE"),
    (270.0, 90.0, "RADIALS LIE ON ONE LINE"),
])
def test_crossing_refusals(r1, r2, message):
    with pytest.raises(rf.RadialFixError) as e:
        rf.radial_crossing(_vor("AAA", 0.0, 0.0), r1, _vor("BBB", 0.0, 2.0), r2)
    assert str(e.value) == message


def test_two_radials_of_one_station_refused():
    with pytest.raises(rf.RadialFixError, match="2ND VOR MUST DIFFER"):
        rf.radial_crossing(_vor("AAA", 0.0, 0.0), 45.0, _vor("AAA", 0.0, 0.0), 90.0)


def test_refusal_is_a_waypoint_error():
    """The creator catches ``WaypointError``; a radial refusal is one."""
    assert issubclass(rf.RadialFixError, WaypointError)


# -- typed values -------------------------------------------------------------
@pytest.mark.parametrize("text, want", [("90", 90.0), ("0", 0.0), ("360", 360.0), ("045.5", 45.5)])
def test_parse_radial(text, want):
    assert rf.parse_radial(text) == want


@pytest.mark.parametrize("text", ["", "361", "-1", "N"])
def test_parse_radial_refused(text):
    with pytest.raises(rf.RadialFixError, match="RADIAL 0-360"):
        rf.parse_radial(text)


@pytest.mark.parametrize("text", ["", "0", "-5", "1000", "E"])
def test_parse_distance_refused(text):
    with pytest.raises(rf.RadialFixError, match="DISTANCE 0-999 NM"):
        rf.parse_distance(text)


def test_parse_distance():
    assert rf.parse_distance("25.5") == 25.5
    assert rf.parse_distance("999") == 999.0


# -- the reference VOR --------------------------------------------------------
class _Index:
    def __init__(self, *wps):
        self._wps = wps

    def lookup(self, ident):
        return [w for w in self._wps if w.id == ident]


def test_reference_found():
    vtu = _vor("VTU", 34.115, -119.049, 15.0)
    assert rf.reference(_Index(vtu), " vtu ") is vtu


def test_reference_not_found():
    with pytest.raises(rf.RadialFixError, match="NOT FOUND: XYZ"):
        rf.reference(_Index(), "XYZ")


def test_reference_not_a_vor():
    with pytest.raises(rf.RadialFixError, match="BR IS NOT A VOR"):
        rf.reference(_Index(_vor("BR", 45.0, -95.0, 1.0, wtype="ndb")), "BR")


def test_reference_two_places_refused():
    idx = _Index(_vor("ABC", 34.0, -119.0, 14.0), _vor("ABC", 40.0, -100.0, 8.0))
    with pytest.raises(rf.RadialFixError, match="ABC NAMES 2 VORS"):
        rf.reference(idx, "ABC")


def test_reference_one_place_two_records_takes_the_one_with_declination():
    bare = _vor("ABC", 34.0, -119.0, None)
    full = _vor("ABC", 34.0001, -119.0, 14.0)
    assert rf.reference(_Index(bare, full), "ABC") is full


def test_reference_without_declination_refused():
    """A pack built before the column (or a DME) carries none: refused, not
    turned with the aircraft's MAGVAR."""
    with pytest.raises(rf.RadialFixError, match="NO DECLINATION FOR VTU: OLD PACK"):
        rf.reference(_Index(_vor("VTU", 34.115, -119.049, None)), "VTU")


def test_comment():
    vtu, rzs = _vor("VTU", 0, 0), _vor("RZS", 0, 1)
    assert rf.comment(vtu, 90.0, 25.0) == "VTU090/25"
    assert rf.comment(vtu, 5.0, 12.5) == "VTU005/12.5"
    assert rf.comment(vtu, 90.0, station2=rzs, radial2=180.0) == "VTU090/RZS180"
