#  SPDX-License-Identifier: GPL-2.0-or-later
"""A user waypoint defined from VORs instead of by latitude and longitude
(BRF21, AER-7926; brief ``makerplane/briefs/flight_plan_plan.md`` 3.4).

Two forms, the two a clearance or a chart gives:

- **Radial and distance**: "VTU 090 radial, 25 miles" -- the point on the
  station's radial at that distance (:func:`radial_distance`).
- **Radial crossing radial**: "VTU 090, RZS 180" -- where the two radials
  cross (:func:`radial_crossing`).

What it decides, so a reviewer can see each choice:

- **A radial is magnetic and belongs to a VOR.** It is turned into a true
  bearing with the station declination the navaids pack carries
  (``Waypoint.declination``, NASR ``MAG_VARN``), never with the aircraft's
  ``MAGVAR``: a VOR is aligned to the variation of its epoch, and LAX is 15E
  (1965) where today's variation is 11.3E, which at 30 NM is 1.9 NM. A
  reference that is not a VOR (VOR, VOR/DME, VORTAC, TACAN), or a VOR in a
  pack built before the column, is refused, not guessed.
- **An ident that names two VORs is refused** (ambiguity is shown, never
  guessed). Two records within ``model.SAME_FIX_NM`` are one place.
- **Distance** is greater than 0 and at most ``MAX_DISTANCE_NM``, the three
  digits of the FAA radial-distance form (``VTU090025``).
- **Two radials cross ahead of both stations or not at all.** The point
  must lie outbound on each radial, within ``MAX_DISTANCE_NM`` of each
  station. Radials that diverge, radials so near parallel that they meet
  only beyond that, and two radials on one line (infinitely many crossings)
  are each refused with a message. Two radials of the same station meet
  only at the station, so that is refused too.

Spherical earth, the model ``geo`` uses everywhere else in the plan.

Qt-free: nothing here may import PyQt6.
"""

from __future__ import annotations

import math

from . import geo
from .model import SAME_FIX_NM
from .waypoints import WaypointError

MAX_DISTANCE_NM = 999.0

# Within this of a station, a crossing is the station itself, and the bearing
# from it says nothing about which side of the radial it is on.
_AT_STATION_NM = 0.01


class RadialFixError(WaypointError):
    """A radial-defined waypoint that cannot be made; the message is what the
    pilot is shown."""


def reference(index, ident):
    """The one VOR *ident* names in *index* (a ``WaypointIndex``), carrying a
    station declination. Raises :class:`RadialFixError` naming why not."""
    ident = (ident or "").strip().upper()
    found = index.lookup(ident)
    if not found:
        raise RadialFixError(f"NOT FOUND: {ident}")
    vors = [w for w in found if w.type == "vor"]
    if not vors:
        raise RadialFixError(f"{ident} IS NOT A VOR")
    places = []
    for w in vors:
        same = next((p for p in places
                     if geo.distance_nm(p[0].lat, p[0].lon, w.lat, w.lon) <= SAME_FIX_NM), None)
        if same is None:
            places.append([w])
        else:
            same.append(w)
    if len(places) > 1:
        raise RadialFixError(f"{ident} NAMES {len(places)} VORS")
    with_dec = [w for w in places[0] if w.declination is not None]
    if not with_dec:
        raise RadialFixError(f"NO STATION DECLINATION FOR {ident}: UPDATE NAVAIDS PACK")
    return with_dec[0]


def parse_radial(text) -> float:
    """A magnetic radial typed by the pilot, 0 to 360 (360 is north)."""
    try:
        radial = float((text or "").strip())
    except ValueError:
        raise RadialFixError("RADIAL 0-360") from None
    if not 0.0 <= radial <= 360.0:
        raise RadialFixError("RADIAL 0-360")
    return radial


def parse_distance(text) -> float:
    """A distance in NM typed by the pilot, over 0 and at most
    ``MAX_DISTANCE_NM``."""
    try:
        dist = float((text or "").strip())
    except ValueError:
        raise RadialFixError(f"DISTANCE 0-{MAX_DISTANCE_NM:.0f} NM") from None
    if not 0.0 < dist <= MAX_DISTANCE_NM:
        raise RadialFixError(f"DISTANCE 0-{MAX_DISTANCE_NM:.0f} NM")
    return dist


def true_bearing(station, radial) -> float:
    """The true bearing of *station*'s magnetic *radial* (declination east
    positive: TRUE = MAG + E)."""
    return (radial + station.declination) % 360.0


def radial_distance(station, radial, dist_nm) -> tuple[float, float]:
    """The point *dist_nm* out on *station*'s magnetic *radial*."""
    return geo.destination_point(station.lat, station.lon,
                                 true_bearing(station, radial), dist_nm)


def _unit(lat, lon):
    p, l = math.radians(lat), math.radians(lon)
    return (math.cos(p) * math.cos(l), math.cos(p) * math.sin(l), math.sin(p))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _pole(lat, lon, brg_deg):
    """The pole of the great circle leaving (lat, lon) on true *brg_deg*."""
    p, l, t = math.radians(lat), math.radians(lon), math.radians(brg_deg)
    return (math.sin(l) * math.cos(t) - math.sin(p) * math.cos(l) * math.sin(t),
            -math.cos(l) * math.cos(t) - math.sin(p) * math.sin(l) * math.sin(t),
            math.cos(p) * math.sin(t))


def _outbound(station, brg, lat, lon):
    """Whether (lat, lon), which lies on the great circle of *station*'s
    radial, lies outbound on it rather than on its reciprocal."""
    if geo.distance_nm(station.lat, station.lon, lat, lon) < _AT_STATION_NM:
        return True
    off = geo.initial_bearing(station.lat, station.lon, lat, lon) - brg
    return math.cos(math.radians(off)) > 0.0


def radial_crossing(station1, radial1, station2, radial2) -> tuple[float, float]:
    """Where *station1*'s magnetic *radial1* crosses *station2*'s *radial2*."""
    if geo.distance_nm(station1.lat, station1.lon,
                       station2.lat, station2.lon) <= SAME_FIX_NM:
        raise RadialFixError("TWO RADIALS OF ONE STATION DO NOT CROSS")
    b1, b2 = true_bearing(station1, radial1), true_bearing(station2, radial2)
    x = _cross(_pole(station1.lat, station1.lon, b1), _pole(station2.lat, station2.lon, b2))
    norm = math.sqrt(sum(c * c for c in x))
    if norm < 1e-9:
        raise RadialFixError("RADIALS LIE ON ONE LINE")
    for sign in (1.0, -1.0):
        lat = math.degrees(math.asin(max(-1.0, min(1.0, sign * x[2] / norm))))
        lon = math.degrees(math.atan2(sign * x[1], sign * x[0]))
        if _outbound(station1, b1, lat, lon) and _outbound(station2, b2, lat, lon):
            break
    else:
        raise RadialFixError("RADIALS DO NOT CROSS")
    far = max(geo.distance_nm(station1.lat, station1.lon, lat, lon),
              geo.distance_nm(station2.lat, station2.lon, lat, lon))
    if far > MAX_DISTANCE_NM:
        raise RadialFixError(f"RADIALS DO NOT CROSS WITHIN {MAX_DISTANCE_NM:.0f} NM")
    return lat, lon


def comment(station, radial, dist_nm=None, station2=None, radial2=None) -> str:
    """How the waypoint was defined, for its comment when the pilot leaves it
    blank: ``VTU090/25`` or ``VTU090/RZS180``."""
    first = f"{station.id}{radial:03.0f}"
    if station2 is not None:
        return f"{first}/{station2.id}{radial2:03.0f}"
    return f"{first}/{dist_nm:g}"
