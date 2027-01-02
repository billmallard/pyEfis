#  SPDX-License-Identifier: GPL-2.0-or-later
"""Ground paths of procedure legs, for drawing (PA8, billmallard/pyEfis#239).

Turns the route block on the bus (``fixbridge.RouteSlot``: ``FPLfPT``,
``FPLfCRS``, ``FPLfDST``, ``FPLfTURN``, ``FPLfCTRLAT``/``CTRLON``) into a
lat/lon polyline per leg, following the geometry the fix-gateway engine
flies (``fixgw.plugins.flightplan.engine``; the leg types are listed in
fix-gateway ``doc/flightplan_keys.md``):

- ``IF``/``TF`` and a ``DF`` with no coded turn: the great circle from the
  previous point, as the map has always drawn every leg.
- ``DF`` with a coded turn (``FPLfTURN`` ``L``/``R``): a turn in the coded
  direction from the course the previous leg ends on, then straight to the
  fix. Never the short way when the data says otherwise (KSSF RNAV 28's
  missed approach turns right, the long way round, to GANLE).
- ``CF``/``CA``: along the coded course (``FPLfCRS``, magnetic). A ``CA``
  has no fix; its slot carries a point on the course line, and the leg is
  drawn to that point.
- ``RF``/``AF``: a real arc around ``FPLfCTRLAT``/``CTRLON`` in the coded
  turn direction, tessellated, not a chord.
- ``HM``/``HF``/``HA``: the leg into the fix, plus the racetrack the engine
  flies (``_hold_geometry``): turn out, outbound ``FPLfDST`` along-track,
  turn in, inbound to the fix.
  :func:`hold_entry_pattern` adds the parallel or teardrop entry the
  engine flies before it (HOLDENT2): the entry it reports on
  ``FPLHOLDENT``, never one chosen here.
- ``PI``: the leg into the fix, plus the 45/180 procedure turn the engine
  flies (``_pt_points``): outbound, the 45 deg leg on the coded course, the
  180 in the coded direction, and the intercept of the inbound course, all
  inside ``FPLfDST`` (PTURN2). ``FPLfCRS`` is the outbound course of the
  45 deg leg, not the inbound course. Where the engine joins the next leg
  at the intercept, that leg is drawn from there.
- ``VA``/``VM``/``VI``/``FM``: a short stub along the coded heading or
  course, drawn as "to be vectored" (guardrail 4: the box flies no heading,
  so the map draws none past the stub either).
- A ``VI`` in the missed approach segment followed by a ``CF`` (MISSHDG2,
  billmallard/pyEfis#1219): the heading the engine flies to join that
  course (fix-gateway MISSHDG1), from where the leg before it ends to where
  the heading, in still air, meets the course before its fix
  (:func:`heading_intercept`). Marked ``heading``: it is approximate, since
  the engine turns where the wind-drifted track meets the course, and the
  ``CF`` is drawn from that point. Where still air meets the course past
  the fix, or never, it stays the stub.

Fly-by turns (TURN3, AER-5418): :func:`apply_flyby_turns` rounds each
fix the engine will turn at by anticipation into the arc it flies, sized
from the engine's own ``FPLfTA`` (fix-gateway ``doc/flightplan_keys.md``).
The engine decides which fixes get an arc and how big; this module only
draws it, with the construction of the engine's ``_fly_by_arc``. The arc is
split at its apex, the bisector, where the engine sequences the waypoint,
so the leg into the fix ends at the apex and the leg out of it starts
there.

Every point is computed once per route commit (the map layer's
``collect``), never per frame. Turn and racetrack radii use a nominal
standard-rate turn at :data:`NOMINAL_GS_KT`: the engine sizes its own from
live groundspeed, which a chart-like depiction should not follow.

Qt-free: nothing here may import PyQt6.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import geo
from . import model
from . import vocab

#: the groundspeed the drawn turn and racetrack radii are sized for. A
#: standard-rate (3 deg/s) turn at 120 kt has a 0.64 NM radius.
NOMINAL_GS_KT = 120.0
TURN_RADIUS_NM = NOMINAL_GS_KT / (60.0 * math.pi)

#: arc tessellation step. At a 0.64 NM turn radius a 5 deg step leaves a
#: chord sag of 0.0006 NM, well under a pixel at the closest map range.
ARC_STEP_DEG = 5.0

#: the engine's procedure turn (fix-gateway engine ``PT_*`` and its 15 deg,
#: 5 deg/s turn defaults), at :data:`NOMINAL_GS_KT`: 2 min outbound, 1 min on
#: the 45 deg leg, and 0.5 NM kept inside the coded distance.
PT_OUTBOUND_NM = NOMINAL_GS_KT / 30.0
PT_45_LEG_NM = NOMINAL_GS_KT / 60.0
PT_MARGIN_NM = 0.5
PT_OFFSET_DEG = 45.0
PT_INBOUND_TOLERANCE_DEG = 15.0
PT_CORNER_BANK_DEG = 15.0
PT_CORNER_RADIUS_NM = (NOMINAL_GS_KT * 0.514444) ** 2 / (
    9.80665 * math.tan(math.radians(PT_CORNER_BANK_DEG))) / 1852.0
PT_ROLL_IN_NM = NOMINAL_GS_KT / 3600.0 * PT_CORNER_BANK_DEG / 5.0 / 2.0

#: the synthetic FROM anchor the engine puts on a CF leg's coded course
#: (fix-gateway engine ``CF_VIRTUAL_FROM_NM``). Only its bearing from the
#: fix matters here.
CF_ANCHOR_NM = 50.0

#: length of a vector leg's "to be vectored" stub, and of the course-held
#: tail of an FA leg past its fix.
VECTOR_STUB_NM = 3.0
COURSE_STUB_NM = 2.0

#: a hold's parallel or teardrop entry leg, as the engine flies it
#: (fix-gateway engine ``HOLD_ENTRY_LEG_S``, ``HOLD_TEARDROP_OFFSET_DEG``):
#: one minute from the fix, the teardrop 30 deg off the outbound course
#: toward the holding side. Drawn at NOMINAL_GS_KT, 2 NM.
HOLD_ENTRY_LEG_S = 60.0
HOLD_TEARDROP_OFFSET_DEG = 30.0
HOLD_ENTRY_NM = NOMINAL_GS_KT * HOLD_ENTRY_LEG_S / 3600.0

#: the values of ``FPLHOLDENT`` (fix-gateway engine ``hold_entry``).
HOLD_ENTRY_DIRECT = "DIRECT"
HOLD_ENTRY_TEARDROP = "TEARDROP"
HOLD_ENTRY_PARALLEL = "PARALLEL"
HOLD_ENTRIES = (HOLD_ENTRY_DIRECT, HOLD_ENTRY_TEARDROP, HOLD_ENTRY_PARALLEL)

#: legs with no fix of their own: no waypoint symbol, no label, no tap target.
NO_FIX_PTS = vocab.NO_FIX_PTS
VECTOR_PTS = vocab.VECTOR_PTS
ARC_PTS = vocab.ARC_PTS
HOLD_PTS = vocab.HOLD_PTS


@dataclass
class LegPath:
    """One leg's ground path. ``to_slot`` is the 1-based slot of the leg's
    TO waypoint, the numbering ``FPLACTLEG`` uses. ``points`` run from the
    leg's start to its end. ``vector`` marks a "to be vectored" stub.
    ``heading`` marks a heading drawn to where it joins the next course, an
    approximate path (the wind moves it). ``pattern`` holds the racetrack or procedure-turn polyline flown at the
    fix, drawn in the leg's colour. ``origin`` is the point the leg is
    flown from (the previous fix, or a direct-to's FROM): ``points`` start
    elsewhere when a fly-by turn rounds that fix (:func:`apply_flyby_turns`)
    or a CF leg starts on its course line."""

    to_slot: int
    points: list = field(default_factory=list)
    vector: bool = False
    pattern: list = field(default_factory=list)
    origin: tuple | None = None
    heading: bool = False


def _wrap180(deg):
    return (deg + 180.0) % 360.0 - 180.0


def _true(crs_mag, magvar):
    """Magnetic -> true with ``MAGVAR`` positive west (MAG = TRUE + VAR),
    the convention the engine converts ``FPLfCRS`` with."""
    return (crs_mag - magvar) % 360.0


class _Local:
    """Flat east/north plane in NM about an origin. Every pattern here is a
    few NM across, where the flat-plane error is far below a pixel."""

    def __init__(self, lat, lon):
        self.lat0, self.lon0 = lat, lon
        self._k = math.cos(math.radians(lat))

    def xy(self, lat, lon):
        return ((lon - self.lon0) * 60.0 * self._k, (lat - self.lat0) * 60.0)

    def ll(self, x, y):
        return (self.lat0 + y / 60.0, self.lon0 + x / (60.0 * self._k))


def _unit(brg):
    r = math.radians(brg)
    return math.sin(r), math.cos(r)


def _bearing_xy(ax, ay, bx, by):
    return math.degrees(math.atan2(bx - ax, by - ay)) % 360.0


def turn_to_fix(start, course, turn, fix, radius_nm=TURN_RADIUS_NM):
    """A turn from *start* on true *course*, in direction *turn* (``"R"``
    clockwise seen from above, ``"L"`` anticlockwise), until the aircraft
    points at *fix*, then straight to it. Returns the ``[(lat, lon), ...]``
    path from *start* to *fix*. When the fix lies inside the turn circle
    (no tangent exists) the path is the plain straight line, the same
    geometry a ``DF`` had before the turn was drawn."""
    loc = _Local(*start)
    fx, fy = loc.xy(*fix)
    s = 1.0 if turn == "R" else -1.0
    ux, uy = _unit(course + s * 90.0)
    cx, cy = radius_nm * ux, radius_nm * uy
    if math.hypot(fx - cx, fy - cy) <= radius_nm * 1.0001:
        return [start, fix]

    def at(sweep):
        heading = course + s * sweep
        bx, by = _unit(heading + s * 90.0 + 180.0)
        return heading, cx + radius_nm * bx, cy + radius_nm * by

    def rel(sweep):
        heading, x, y = at(sweep)
        return s * _wrap180(_bearing_xy(x, y, fx, fy) - heading)

    pts = [start]
    prev = rel(0.0)
    if abs(prev) < 1e-6:
        return [start, fix]
    sweep = 0.0
    end_sweep = None
    while sweep < 360.0:
        nxt = min(sweep + ARC_STEP_DEG, 360.0)
        cur = rel(nxt)
        if prev > 0.0 >= cur:
            # Linear refinement inside this step.
            end_sweep = sweep + (nxt - sweep) * prev / (prev - cur)
            break
        sweep = nxt
        prev = cur
        _, x, y = at(sweep)
        pts.append(loc.ll(x, y))
    if end_sweep is None:
        return [start, fix]
    _, x, y = at(end_sweep)
    pts.append(loc.ll(x, y))
    pts.append(fix)
    return pts


def arc_points(center, radius_nm, start, end, turn):
    """The arc around *center* at *radius_nm* from *start*'s radial to
    *end*'s radial, clockwise for ``turn == "R"``, ending exactly at *end*."""
    r0 = geo.initial_bearing(center[0], center[1], start[0], start[1])
    r1 = geo.initial_bearing(center[0], center[1], end[0], end[1])
    if turn == "R":
        sweep = (r1 - r0) % 360.0
        step = ARC_STEP_DEG
    else:
        sweep = (r0 - r1) % 360.0
        step = -ARC_STEP_DEG
    n = max(1, int(math.ceil(sweep / ARC_STEP_DEG)))
    pts = [start]
    for i in range(1, n):
        pts.append(geo.destination_point(center[0], center[1], r0 + step * i, radius_nm))
    pts.append(end)
    return pts


def _semicircle(loc, cx, cy, from_brg, clockwise, radius_nm):
    """Points on a half circle about (cx, cy): starting at the radial
    *from_brg*, sweeping 180 deg."""
    out = []
    step = ARC_STEP_DEG if clockwise else -ARC_STEP_DEG
    for i in range(1, int(180.0 / ARC_STEP_DEG) + 1):
        bx, by = _unit(from_brg + step * i)
        out.append(loc.ll(cx + radius_nm * bx, cy + radius_nm * by))
    return out


def hold_pattern(fix, inbound_true, turn, leg_nm, radius_nm=TURN_RADIUS_NM):
    """The racetrack the engine flies at *fix* (``_hold_geometry``): turn
    out from the fix, the outbound leg two radii abeam the inbound course
    ending *leg_nm* along-track from the fix, the turn in, and the inbound
    leg back to the fix. Returns a closed ``[(lat, lon), ...]``."""
    loc = _Local(*fix)
    s = 1.0 if turn == "R" else -1.0
    clockwise = turn == "R"
    side = inbound_true + s * 90.0
    out_brg = inbound_true + 180.0
    sx, sy = _unit(side)
    ox, oy = _unit(out_brg)
    pts = [fix]
    # Turn out: centred one radius toward the holding side, from the fix.
    pts += _semicircle(loc, radius_nm * sx, radius_nm * sy, side + 180.0, clockwise, radius_nm)
    # Outbound to leg_nm along-track, then turn in onto the inbound course.
    ex, ey = leg_nm * ox, leg_nm * oy
    pts.append(loc.ll(ex + 2.0 * radius_nm * sx, ey + 2.0 * radius_nm * sy))
    pts += _semicircle(loc, ex + radius_nm * sx, ey + radius_nm * sy, side, clockwise, radius_nm)
    pts.append(fix)
    return pts


def hold_entry_pattern(fix, inbound_true, turn, entry, leg_nm=HOLD_ENTRY_NM,
                       radius_nm=TURN_RADIUS_NM):
    """The entry the engine flies into the hold at *fix* before its first
    turn out (``_hold_geometry``, phase ENTRY): from the fix *leg_nm* along
    the outbound course (*entry* ``"PARALLEL"``) or 30 deg off it toward
    the holding side (``"TEARDROP"``). Then the turn back: a parallel turns
    toward the holding side, a teardrop in the hold's own direction, until
    pointing at the fix, then straight to it (:func:`turn_to_fix`).

    The engine steers the inbound course from the end of the entry leg and
    leaves the turn to the pilot or autopilot; the turn drawn is the
    standard-rate one at :data:`NOMINAL_GS_KT`, rejoining at the fix as
    AIM 5-3-8 allows for a parallel entry. Returns ``[(lat, lon), ...]``
    from the fix back to the fix, or ``[]`` for a direct entry, an empty
    or unknown *entry*, or no turn direction: nothing is drawn but the
    racetrack."""
    if entry not in (HOLD_ENTRY_TEARDROP, HOLD_ENTRY_PARALLEL) or turn not in ("L", "R"):
        return []
    outbound = (inbound_true + 180.0) % 360.0
    if entry == HOLD_ENTRY_TEARDROP:
        # The holding side, seen along the outbound course, is left of it
        # for a right-turn hold.
        course = (outbound + (-HOLD_TEARDROP_OFFSET_DEG if turn == "R"
                              else HOLD_TEARDROP_OFFSET_DEG)) % 360.0
        back = turn
    else:
        course = outbound
        back = "L" if turn == "R" else "R"
    end = geo.destination_point(fix[0], fix[1], course, leg_nm)
    return [fix] + turn_to_fix(end, course, back, fix, radius_nm)


def procedure_turn_inbound(slots, i):
    """The magnetic course the ``PI`` at ``slots[i]`` comes back in on, as
    the engine picks it (``_pt_inbound_mag``): the ``CF`` to the same fix
    after it, else the first ``CF`` up to the MAP, else what the coded 45 deg
    offset gives."""
    w = slots[i]
    coded = (w.crs + 180.0 + (PT_OFFSET_DEG if w.turn == "R" else -PT_OFFSET_DEG)) % 360.0
    first = None
    for n in slots[i + 1:]:
        if (n.pt or "").upper() == "CF" and abs(_wrap180(n.crs - coded)) <= PT_INBOUND_TOLERANCE_DEG:
            if model.same_fix(n, w):
                return n.crs
            if first is None:
                first = n.crs
        if n.role == "map":
            break
    return coded if first is None else first


def procedure_turn_next_out(slots, i, outbound_true):
    """How far out along the outbound course the next slot's fix is, when
    the engine joins that leg at the intercept (``_pt_next_fix_out_nm``);
    None when the turn flies back to its own fix first."""
    w = slots[i]
    n = slots[i + 1] if i + 1 < len(slots) else None
    if n is None or (n.pt or "").upper() != "CF":
        return None
    if model.same_fix(n, w):
        return 0.0
    off = geo.initial_bearing(w.lat, w.lon, n.lat, n.lon) - outbound_true
    out = geo.distance_nm(w.lat, w.lon, n.lat, n.lon) * math.cos(math.radians(off))
    return out if out > 0.0 else None


def procedure_turn_pattern(fix, coded_true, inbound_true, turn, limit_nm, next_out_nm=None):
    """The 45/180 procedure turn at *fix* as the engine flies it
    (``_pt_points``): ``[fix, turn start, 180 start, ..., 180 end,
    intercept]`` as ``(lat, lon)``, then back to *fix* when *next_out_nm* is
    None. *coded_true* is the course of the 45 deg leg, flown outbound, and
    *turn* the direction of the 180. *limit_nm* is the charted "remain
    within" distance; *next_out_nm* how far out the next leg's fix is.

    In a plane at the fix, x along the outbound course, y to its right."""
    outbound = (inbound_true + 180.0) % 360.0
    off = _wrap180(coded_true - outbound)
    a = math.radians(off)
    side = 1.0 if turn == "R" else -1.0
    r = TURN_RADIUS_NM
    d_ta = PT_CORNER_RADIUS_NM * math.tan(abs(a) / 2.0)
    lead = d_ta + min(d_ta, PT_ROLL_IN_NM)
    leg = max(PT_45_LEG_NM, 2.0 * r / math.tan(abs(a)) + 1.5 * lead)
    ax, ay = math.cos(a), math.sin(a)
    cx, cy = leg * ax - side * r * ay, leg * ay + side * r * ax
    arc = []
    for deg in range(0, 181, int(ARC_STEP_DEG)):
        t = side * math.radians(deg)
        dx, dy = leg * ax - cx, leg * ay - cy
        arc.append((cx + dx * math.cos(t) - dy * math.sin(t), cy + dx * math.sin(t) + dy * math.cos(t)))
    ex, ey = arc[-1]
    join = ex - ey * ax / ay
    limit = limit_nm - PT_MARGIN_NM
    room = min(math.sqrt(limit * limit - y * y) - x if limit > abs(y) else -math.inf for x, y in arc)
    past_next = (next_out_nm or 0.0) + PT_MARGIN_NM + lead
    start = max(lead, min(max(PT_OUTBOUND_NM, past_next - join), room))

    def at(x, y):
        return geo.destination_point(fix[0], fix[1], (outbound + math.degrees(math.atan2(y, x))) % 360.0,
                                     math.hypot(x, y))

    pts = [fix, at(start, 0.0)] + [at(start + x, y) for x, y in arc] + [at(start + join, 0.0)]
    return pts + [fix] if next_out_nm is None else pts


#: the farthest a heading is drawn to meet its course; past it, the stub.
HEADING_MAX_NM = 30.0


def heading_intercept(start, heading_true, fix, course_true, max_nm=HEADING_MAX_NM):
    """Where a heading flown from *start* meets the course *course_true*
    into *fix*, in still air: ``(lat, lon)`` when it meets it ahead, within
    *max_nm*, and before the fix; None when it meets it past the fix, behind,
    or never (parallel). The engine's own verdict is from the real track
    (fix-gateway engine, "Heading legs"); this is the chart-like picture."""
    loc = _Local(*fix)
    ax, ay = loc.xy(*start)
    hx, hy = _unit(heading_true)
    cx, cy = _unit(course_true)
    den = hx * cy - hy * cx
    if abs(den) < 1e-9:
        return None
    # start + t * h = s * c, the fix at s = 0 and the course running into it.
    t = (ay * cx - ax * cy) / den
    s = (ax * hy - ay * hx) / (cx * hy - cy * hx)
    if not (0.0 < t <= max_nm) or s >= 0.0:
        return None
    return loc.ll(ax + t * hx, ay + t * hy)


def joins_next(slots, i, kinds):
    """True when ``slots[i]`` (0-based) is a heading the engine flies to join
    the next course: a ``VI`` in the missed segment followed by a ``CF``.
    *kinds* is each slot's segment kind, in slot order."""
    return (kinds is not None and i + 1 < len(slots) and i < len(kinds)
            and kinds[i] == "missed"
            and (slots[i].pt or "").upper() == "VI"
            and (slots[i + 1].pt or "").upper() == "CF")


def _has_point(slot):
    return not (slot.lat == 0.0 and slot.lon == 0.0)


def build_leg_paths(slots, magvar=0.0, kinds=None):
    """``[LegPath, ...]`` for every leg of *slots* (``fixbridge.RouteSlot``
    in slot order), one per slot after the first. *magvar* is ``MAGVAR``
    (positive west), used to turn the coded magnetic courses true. *kinds*
    is each slot's segment kind (the map layer's ``segment_kinds``); without
    it no heading is drawn to its join."""
    out = []
    if not slots:
        return out
    first = slots[0]
    pos = (first.lat, first.lon)
    course = None   # true course the previous leg ends on, None if unknown
    for i in range(1, len(slots)):
        w = slots[i]
        fix = (w.lat, w.lon)
        leg = LegPath(to_slot=i + 1, origin=pos)
        pt = (w.pt or "TF").upper()
        meet = None
        if joins_next(slots, i, kinds):
            nxt = slots[i + 1]
            meet = heading_intercept(pos, _true(w.crs, magvar), (nxt.lat, nxt.lon),
                                     _true(nxt.crs, magvar))
        if meet is not None:
            leg.points = [pos, meet]
            leg.heading = True
            pos, course = meet, _true(w.crs, magvar)
        elif pt in NO_FIX_PTS:
            crs = _true(w.crs, magvar)
            if pt == "CA":
                d = geo.distance_nm(pos[0], pos[1], *fix) if _has_point(w) else 0.0
                length = min(max(d, 0.5), 10.0) if d else COURSE_STUB_NM
            else:
                length = VECTOR_STUB_NM
                leg.vector = True
            end = geo.destination_point(pos[0], pos[1], crs, length)
            leg.points = [pos, end]
            pos, course = end, crs
        elif pt == "FM":
            crs = _true(w.crs, magvar)
            end = geo.destination_point(fix[0], fix[1], crs, VECTOR_STUB_NM)
            leg.points = [pos, fix]
            leg.pattern = [fix, end]
            leg.vector = True
            pos, course = end, crs
        elif pt == "CF":
            crs = _true(w.crs, magvar)
            d = max(geo.distance_nm(pos[0], pos[1], *fix), 0.1)
            start = geo.destination_point(fix[0], fix[1], (crs + 180.0) % 360.0, d)
            leg.points = [start, fix] if geo.distance_nm(*start, *pos) > 0.05 else [pos, fix]
            pos, course = fix, crs
        elif pt == "DF" and w.turn in ("L", "R") and course is not None:
            leg.points = turn_to_fix(pos, course, w.turn, fix)
            a, b = leg.points[-2], leg.points[-1]
            pos, course = fix, geo.initial_bearing(a[0], a[1], b[0], b[1])
        elif pt in ARC_PTS and w.turn in ("L", "R") and (w.ctr_lat or w.ctr_lon):
            center = (w.ctr_lat, w.ctr_lon)
            radius = w.dst or geo.distance_nm(center[0], center[1], *fix)
            leg.points = arc_points(center, radius, pos, fix, w.turn)
            radial = geo.initial_bearing(center[0], center[1], *fix)
            pos, course = fix, (radial + (90.0 if w.turn == "R" else -90.0)) % 360.0
        else:
            # IF/TF/DF without a turn, FA up to its fix, and the leg into a
            # hold or procedure turn: the great circle from the previous
            # point, as every leg has always been drawn.
            leg.points = [pos, fix]
            course = geo.initial_bearing(pos[0], pos[1], *fix) if pos != fix else course
            pos = fix
            if pt == "FA":
                crs = _true(w.crs, magvar)
                end = geo.destination_point(fix[0], fix[1], crs, COURSE_STUB_NM)
                leg.pattern = [fix, end]
                pos, course = end, crs
            elif pt in HOLD_PTS and w.turn in ("L", "R") and w.dst > 0:
                inbound = _true(w.crs, magvar)
                leg.pattern = hold_pattern(fix, inbound, w.turn, w.dst)
                course = inbound
            elif pt == "PI" and w.turn in ("L", "R") and w.dst > 0:
                inbound = _true(procedure_turn_inbound(slots, i), magvar)
                out_nm = procedure_turn_next_out(slots, i, (inbound + 180.0) % 360.0)
                leg.pattern = procedure_turn_pattern(fix, _true(w.crs, magvar), inbound, w.turn, w.dst, out_nm)
                pos, course = leg.pattern[-1], inbound
        out.append(leg)
    return out


def flyby_arc(anchor, fix, nxt, d_ta):
    """The fly-by turn at *fix*, as the fix-gateway engine builds it
    (``_fly_by_arc``): the leg in is the great circle from *anchor*, the
    leg out the one toward *nxt*. The arc leaves the leg in *d_ta* before
    the fix and joins the leg out *d_ta* past it, tangent to both, so its
    radius is ``d_ta / tan(delta / 2)``. Returns ``(into_apex, from_apex)``,
    the two halves of the arc as ``[(lat, lon), ...]`` split at its apex
    (the turn bisector), or ``None`` with no course change to turn through.
    """
    in_c = (geo.initial_bearing(fix[0], fix[1], anchor[0], anchor[1]) + 180.0) % 360.0
    out_c = geo.initial_bearing(fix[0], fix[1], nxt[0], nxt[1])
    delta = _wrap180(out_c - in_c)
    if abs(delta) < 1e-6 or d_ta <= 0.0:
        return None
    half = math.radians(abs(delta)) / 2.0
    back = (in_c + 180.0) % 360.0
    inside = (back + _wrap180(out_c - back) / 2.0) % 360.0
    center = geo.destination_point(fix[0], fix[1], inside, d_ta / math.sin(half))
    radius = d_ta / math.tan(half)
    start = geo.destination_point(fix[0], fix[1], back, d_ta)
    end = geo.destination_point(fix[0], fix[1], out_c, d_ta)
    # The apex is on the radial through the fix.
    apex = geo.destination_point(center[0], center[1],
                                 geo.initial_bearing(center[0], center[1], fix[0], fix[1]), radius)
    turn = "R" if delta > 0.0 else "L"
    return (arc_points(center, radius, start, apex, turn),
            arc_points(center, radius, apex, end, turn))


def _turn_anchor(k, slots, magvar, act_leg, fr):
    """The point the engine measures the leg into slot *k* (1-based) from,
    as ``turn_anticipations`` does: the active leg's FROM (``FPLFRLAT``/
    ``LON``, which for a CF is already its course anchor), a CF's coded
    course, or the slot before."""
    w = slots[k - 1]
    if k == act_leg and fr is not None:
        return fr
    if (w.pt or "TF").upper() == "CF":
        back = (_true(w.crs, magvar) + 180.0) % 360.0
        return geo.destination_point(w.lat, w.lon, back, CF_ANCHOR_NM)
    p = slots[k - 2]
    return (p.lat, p.lon)


def _is_plain(leg):
    return leg is not None and not leg.vector and not leg.pattern and not leg.heading


def apply_flyby_turns(paths, slots, ta, magvar=0.0, act_leg=0, fr=None):
    """Round each fix with an ``FPLfTA`` into its fly-by arc, in place.

    *paths* is :func:`build_leg_paths`' output for *slots*, *ta* the
    ``FPLfTA`` value per slot (0 = no arc). *act_leg* and *fr* are
    ``FPLACTLEG`` and the engine's FROM point: the active fix turns from
    the leg the engine is flying, which after a direct-to is the straight
    FROM -> TO line, so that leg is redrawn from *fr* first.

    The leg into a turning fix ends at the arc's apex, and the leg out
    starts there: the apex is the bisector, where the engine moves the
    active leg on (brief section 3.3.1, row 2). A turn is left square when
    either leg is shorter than its ``d_ta`` (after the turn before it took
    its share) or is not a plain leg (a vector stub, a hold).

    Returns the leading path when ``FPLACTLEG`` is 1 (FROM -> slot 1, which
    is no slot's leg) and slot 1 turns, else ``None``."""
    n = len(slots)
    by_slot = {leg.to_slot: leg for leg in paths}
    lead = None
    if act_leg == 1 and fr is not None and n:
        lead = LegPath(to_slot=1, points=[fr, (slots[0].lat, slots[0].lon)], origin=fr)
        by_slot[1] = lead
    active = by_slot.get(act_leg)
    if active is not None and active is not lead and fr is not None and _is_plain(active) \
            and 0 < act_leg <= len(ta) and ta[act_leg - 1] > 0.0 \
            and geo.distance_nm(fr[0], fr[1], *active.origin) > 0.1:
        active.points = [fr, (slots[act_leg - 1].lat, slots[act_leg - 1].lon)]
        active.origin = fr
    for k in range(1, min(n, len(ta)) + 1):
        d_ta = ta[k - 1]
        leg_in, leg_out = by_slot.get(k), by_slot.get(k + 1)
        if d_ta <= 0.0 or k >= n or not (_is_plain(leg_in) and _is_plain(leg_out)):
            continue
        fix = (slots[k - 1].lat, slots[k - 1].lon)
        a, b = leg_in.points[-2], leg_out.points[1]
        if geo.distance_nm(a[0], a[1], *fix) < d_ta or geo.distance_nm(fix[0], fix[1], *b) < d_ta:
            continue
        nxt = slots[k]
        halves = flyby_arc(_turn_anchor(k, slots, magvar, act_leg, fr), fix, (nxt.lat, nxt.lon), d_ta)
        if halves is None:
            continue
        leg_in.points = leg_in.points[:-1] + halves[0]
        leg_out.points = halves[1] + leg_out.points[1:]
    return lead
