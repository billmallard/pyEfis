#  SPDX-License-Identifier: GPL-2.0-or-later
#  Moving map flight_plan layer (spec 3.6, FP6, billmallard/pyEfis#184).
#
#  No worker, no database (like RangeRingsLayer): the route block,
#  active-leg state and direct-to point already live on the FIX bus (FP4
#  fixbridge.FixBridge). What collect() does is turn the route into leg
#  geometry, once per route commit (see PA8 below), so paint() never
#  tessellates.
#
#  FixBridge's listener callbacks are plain Python callables invoked
#  directly by whatever thread emits the underlying FIX ``valueWrite``
#  signal -- the fix-gateway network client thread, not the GUI thread
#  (fixbridge.py's own docstring). _BridgeRelay is a tiny QObject that
#  re-emits onto its own thread affinity: connecting a bound QObject slot
#  to another QObject's signal via ``.connect()`` lets Qt's AutoConnection
#  detect the thread mismatch and queue the call, which a raw callable in
#  FixBridge's listener list cannot do.
#
#  A notification is not a repaint. The engine rewrites every output each
#  guidance cycle (25 keys at 5 Hz by default), and most of them -- the
#  distance and time readouts -- are nothing this layer draws. The layer
#  compares what it does draw from (_draw_signature) and only on a change
#  asks its owner for a frame, through the owner's frame clock
#  (MovingMap.request_frame) rather than update(): update() per write
#  repainted the whole map, every enabled layer included, once per engine
#  cycle. The clock is the map's own and this layer exists only inside a
#  map, so nothing here depends on any other instrument being on the
#  screen; an owner without a frame clock gets update().
#
#  Great-circle legs up to _GC_SPLIT_NM are drawn as straight screen
#  segments. Verified numerically against MapTransform.to_screen: for a
#  leg near the edge of the widest shipped range (160 NM), the chord-vs-
#  geodesic pixel deviation is ~0.1 px at a 40 NM leg, ~0.4 px at 80 NM, and
#  only crosses 1 px past ~110 NM -- comfortably above a typical enroute leg.
#  A longer leg is drawn as a polyline of great-circle points no more than
#  _GC_STEP_NM apart (MAPGC1, AER-5800): the engine measures cross-track
#  against the great circle, and a 1,835 NM chord ran 3.85 NM right of it
#  20 NM before the fix, so the pilot crossed the magenta line with the
#  CDI pegged. Short legs keep their single segment.
#
#  RS4 (route segments brief section 7, pyEfis #307): the segment table on
#  the bus (FPLS*) labels each airway with its ident along its first leg,
#  and FPLACTSEG widens the rest of the active segment. Both read the
#  engine's own keys; the layer never works out a segment for itself. The
#  fixes and legs drawn are the same as before RS4.
#
#  PA8 (procedures brief section 3.6, pyEfis #239): procedure legs draw as
#  the path the engine flies -- arcs, a DF's coded turn, holds, procedure
#  turns, course legs -- from flightplan.leg_paths. The missed approach
#  segment (segment kind "missed") is dashed and vector legs are a dotted
#  "to be vectored" stub. Altitude constraints of procedure legs label the
#  fix in chart notation (a bar under the number for at-or-above, over it
#  for at-or-below). The geometry is built in collect() as lon/lat
#  polylines and painted through one affine transform taken from
#  MapTransform, so a frame costs no per-vertex Python.
#
#  TURN3 (AER-5418, brief section 3.3.1 row 2): each fly-by turn is drawn
#  as its arc, sized from the engine's FPLfTA, so through a turn the
#  magenta path is the one the needle is measured from. The arc splits at
#  its apex, where the engine moves FPLACTLEG on, so the magenta part
#  moves there too. The layer never decides where a turn is: a fix with
#  FPLfTA 0 (fly-over, over 120 deg, the MAP, an older gateway) stays a
#  square corner.
#
#  HOLDENT2 (AER-6016): the hold the engine names on FPLHOLDSLOT carries
#  the entry it reports on FPLHOLDENT -- the parallel or teardrop path
#  (leg_paths.hold_entry_pattern) with the racetrack, and a label at the
#  fix. Dashed while FPLHOLDCOMMIT says it is a prediction, solid once the
#  engine is flying it. The layer never picks an entry: no key, an empty
#  key or slot 0 draws the racetrack alone, as before. Built in collect()
#  when the three keys or the route change, never per frame. The line
#  style and the label are proposed defaults; the look is Bill's.
#
#  Guardrail 1 on the map: a route the engine rejected draws nothing.
#  After a rejected commit the slots on the bus still hold the refused
#  route (the engine keeps flying the one it had), and only the engine
#  knows which route it loaded: FPLLDSEQ is the FPLSEQ of that route. When
#  the two differ, no leg, fix or label of the slots is drawn -- only the
#  active leg, from the engine's own FROM/TO outputs. A gateway without
#  FPLLDSEQ keeps the behaviour from before the key.

import functools
import math
import time
from dataclasses import replace

from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPen, QPolygonF, QTransform

from pyavtools import fix as pyavtools_fix

from pyefis.flightplan import fixbridge as fp_fixbridge
from pyefis.flightplan import geo as fp_geo
from pyefis.flightplan import leg_paths as fp_legs
from pyefis.flightplan import vocab as fp_vocab
from pyefis.flightplan.waypoints import WAYPOINT_TYPES, Waypoint
from pyefis.instruments.map.layers import (STANDARD_PALETTE, MapLayer,
                                           find_drawn, hit_distance, qcolor,
                                           range_gate, register_layer)

PAST = QColor("#808080")
ACTIVE = QColor("#ff00ff")
FUTURE = QColor("#ffffff")

_LEG_WIDTH = 2.0
_ACTIVE_WIDTH = 3.0
#: the legs still ahead in the active segment (FPLACTSEG). Width only, in
#: the leg's own colour: magenta stays reserved for the leg being flown.
_SEGMENT_WIDTH = 3.0

#: declutter (spec 3.6): labels off above this range, symbols stay.
#: Default for the screen option ``flight_plan_ident_max_nm`` (DCLTR5).
_IDENT_RANGE = 80.0
#: nothing draws above this range except the legs. Default for the screen
#: option ``flight_plan_max_nm`` (DCLTR5).
_SYMBOL_RANGE = 160.0

# Appendix A codes (matches instruments/flight_plan/__init__.py's
# _STATE_BADGES / _APR_TEXT mapping).
_STATE_DIRECT = 2
_STATE_SUSP = 3
_STATE_OBS = 4
_APR_LNAV = 2

_ROLE_SUFFIX = {"iaf": "IAF", "faf": "FAF", "map": "MAP", "mahp": "MAHP"}

#: length of the dashed extended-final-course line drawn past the MAP while
#: suspended. Not spec'd to an exact distance -- the look is Bill's call
#: after the first bench screenshot (CLAUDE.md convention); this is a
#: reasonable default that stays visible without dominating the plan.
_EXTENSION_NM = 5.0

#: GPS OBS (OBS3): the course line through the TO waypoint runs this far
#: either side of it, or 1.5 map ranges when that is longer, so it crosses
#: the whole map at any range. The look is Bill's call on the glass.
_OBS_LINE_NM = 30.0

#: segment kinds whose legs come from a coded procedure: their altitude
#: constraints label the fix. An airway leg's FPLfALT is its MEA, which is
#: not a constraint at the fix, so airways are left out.
_PROCEDURE_KINDS = frozenset({"departure", "arrival", "approach", "missed"})

#: the active leg follows its drawn path only while the engine's FROM point
#: is where that path starts; otherwise (a direct-to into the leg's fix)
#: the engine flies FROM -> TO, and that is what is drawn.
_FROM_TOL_NM = 0.1

#: LEGDRAW1: on a leg flown as a course into its fix (CF, CA, an FA past
#: its fix) the engine's FROM point is a synthetic anchor
#: fp_legs.CF_ANCHOR_NM back along the course, there for its cross-track
#: arithmetic. It is not where the leg starts, so the leg is drawn on its
#: path. A FROM point this close to that distance from the TO waypoint is
#: taken as the anchor.
_COURSE_PTS = frozenset({"CF", "CA", "FA"})
_ANCHOR_TOL_NM = 0.5

#: FPLPHASE while the engine flies a hold's racetrack or a procedure turn
#: (fix-gateway ``doc/flightplan_keys.md``). Its FROM point is then a point
#: of the pattern, and the pattern is the path.
_PATTERN_PHASES = frozenset({"HOLD", "PTURN"})

# MAPGC1: a straight leg longer than _GC_SPLIT_NM is drawn through points
# along its great circle at most _GC_STEP_NM apart. A 20 NM chord of the
# lon/lat plane misses the great circle by about 0.01 NM at 36 deg latitude.
_GC_SPLIT_NM = 110.0
_GC_STEP_NM = 20.0

_STYLE_PEN = {"solid": Qt.PenStyle.SolidLine, "missed": Qt.PenStyle.DashLine,
              "vector": Qt.PenStyle.DotLine, "predicted": Qt.PenStyle.DashLine}

#: the hold entry's label at the fix (HOLDENT2), and the short form used
#: when the word is wider than _ENTRY_LABEL_MAX_FRAC of the map.
_ENTRY_LABELS = {fp_legs.HOLD_ENTRY_DIRECT: ("DIRECT", "DIR"),
                 fp_legs.HOLD_ENTRY_TEARDROP: ("TEARDROP", "TDP"),
                 fp_legs.HOLD_ENTRY_PARALLEL: ("PARALLEL", "PAR")}
_ENTRY_LABEL_MAX_FRAC = 0.18


# The engine outputs this layer draws from. A change of any of them (value,
# or the fail/bad flag the builders test) is a new picture; a write of any
# other engine output is not. A key the layer starts reading joins this
# list (tests/instruments/test_map_flight_plan_repaint.py scans for it).
_DRAW_KEYS = ("FPLSTATE", "FPLACTLEG", "FPLACTSEG", "FPLAPR", "FPLPHASE",
              "FPLFRLAT", "FPLFRLON", "WPLAT", "WPLON", "FPLCRS", "FPLLDSEQ",
              "FPLHOLDSLOT", "FPLHOLDENT", "FPLHOLDCOMMIT")

# The engine outputs this layer draws nothing from: the readouts. A write
# of one is skipped without a lookup (FlightPlanLayer._wants_collect).
_READOUT_KEYS = frozenset(fp_fixbridge.ENGINE_OUTPUT_KEYS
                          + fp_fixbridge.OPTIONAL_ENGINE_OUTPUT_KEYS) - frozenset(_DRAW_KEYS)

# A write that changed nothing drawn is skipped, but at most this long goes
# by without a full collect, so what is drawn from keys the bridge does not
# watch (MAGVAR, the route counts) still converges on the bus.
_RECHECK_S = 1.0

# A drawn key the layer only ever uses rounded, with its digits: the desired
# track moves in the fourth decimal every cycle in flight, and the extension
# past the MAP draws it to 0.1 deg (_draw_signature).
_SEEN_DIGITS = {"FPLCRS": 1}


def _engine_val(engine, key, default=None):
    item = engine.get(key)
    return default if item is None else item.value


def _extension_drawn(state, apr):
    """The gates build_extension and build_obs_course apply: the only
    times FPLCRS is drawn."""
    try:
        return ((int(state or 0) == _STATE_SUSP and int(apr or 0) == _APR_LNAV)
                or int(state or 0) == _STATE_OBS)
    except (TypeError, ValueError):
        return False


def _obs(engine):
    try:
        return int(_engine_val(engine, "FPLSTATE", 0) or 0) == _STATE_OBS
    except (TypeError, ValueError):
        return False


def _off_route_direct(engine):
    state = int(_engine_val(engine, "FPLSTATE", 0) or 0)
    act_leg = int(_engine_val(engine, "FPLACTLEG", 0) or 0)
    return state == _STATE_DIRECT and act_leg == 0


def build_legs(route, engine):
    """Pure geometry/color computation for the plan's slot-to-slot legs --
    testable without Qt. Returns ``[(color, (lat1, lon1), (lat2, lon2)), ...]``
    in slot order (plus a leading synthetic entry when ``FPLACTLEG`` = 1 --
    see below). The direct-to line is a separate item (see
    :func:`build_direct_to`).

    ``FPLACTLEG`` (Appendix A) is the 1-based slot number of the active
    leg's TO waypoint, i.e. leg index ``i`` (0-based, slots[i] -> slots[i+1])
    has TO-waypoint slot number ``i + 2``. ``FPLACTLEG`` = 1 is a real engine
    state (a freshly activated plan, or ``ACT 1``) with no prior route slot
    at all -- the FROM point is the aircraft's live position, not
    ``slots[-1]`` -- so it can't be represented by any ``slots[i]``/
    ``slots[i+1]`` pair; every real route leg is still ahead in that case."""
    slots = route.waypoints
    off_route = _off_route_direct(engine)
    act_leg = int(_engine_val(engine, "FPLACTLEG", 0) or 0)
    fr_lat = _engine_val(engine, "FPLFRLAT", 0.0) or 0.0
    fr_lon = _engine_val(engine, "FPLFRLON", 0.0) or 0.0
    to_lat = _engine_val(engine, "WPLAT", 0.0) or 0.0
    to_lon = _engine_val(engine, "WPLON", 0.0) or 0.0
    legs = []
    if act_leg == 1 and not off_route:
        legs.append((ACTIVE, (fr_lat, fr_lon), (to_lat, to_lon)))
    for i in range(len(slots) - 1):
        a, b = slots[i], slots[i + 1]
        to_idx = i + 2   # 1-based slot number of this leg's TO waypoint (b)
        if off_route:
            legs.append((PAST, (a.lat, a.lon), (b.lat, b.lon)))
        elif act_leg and to_idx == act_leg:
            # The FROM point is FPLFRLAT/LON, not slot[i] -- a direct-to
            # activation point differs from the previous route slot.
            legs.append((ACTIVE, (fr_lat, fr_lon), (to_lat, to_lon)))
        elif act_leg and to_idx < act_leg:
            legs.append((PAST, (a.lat, a.lon), (b.lat, b.lon)))
        else:
            legs.append((FUTURE, (a.lat, a.lon), (b.lat, b.lon)))
    return legs


def build_direct_to(route, engine, dto):
    """The magenta direct-to line for the off-route case (``FPLSTATE`` =
    DIRECT, ``FPLACTLEG`` = 0): activation point -> ``DTO*``. ``None`` when
    not applicable (on-route, or no DTO point)."""
    if dto is None or not _off_route_direct(engine):
        return None
    fr_lat = _engine_val(engine, "FPLFRLAT", 0.0) or 0.0
    fr_lon = _engine_val(engine, "FPLFRLON", 0.0) or 0.0
    return (ACTIVE, (fr_lat, fr_lon), (dto.lat, dto.lon))


def _segment_span(route, k):
    """``(first, last)`` 1-based slots of segment *k* (1-based, as on the
    bus), or ``None`` when that row does not describe the slots: out of
    range, or a slot in its span whose ``FPLfSGI`` is not *k*. The engine
    rejects such a commit (RS1), so this only guards a torn read."""
    if not 1 <= k <= len(route.segments):
        return None
    row = route.segments[k - 1]
    slots = route.waypoints
    if not 1 <= row.first <= row.last <= len(slots):
        return None
    if any(slots[i - 1].sgi != k for i in range(row.first, row.last + 1)):
        return None
    return row.first, row.last


def build_airway_labels(route, engine):
    """``[(color, ident, (lat1, lon1), (lat2, lon2)), ...]``: one label per
    airway segment, placed on its first leg along the airway (entry fix to
    the next fix). The leg flown INTO the entry fix belongs to the airway
    segment on the bus (``FPLACTSEG``), but it is a direct leg, not the
    airway, so it does not carry the ident. ``color`` is that leg's
    past/active/future colour, so the label greys out with it."""
    slots = route.waypoints
    off_route = _off_route_direct(engine)
    act_leg = int(_engine_val(engine, "FPLACTLEG", 0) or 0)
    out = []
    for k, row in enumerate(route.segments, start=1):
        if row.kind != "airway" or not row.ident:
            continue
        span = _segment_span(route, k)
        if span is None or span[1] <= span[0]:
            continue
        a, b = slots[span[0] - 1], slots[span[0]]
        to_idx = span[0] + 1
        if off_route or (act_leg and to_idx < act_leg):
            color = PAST
        elif act_leg and to_idx == act_leg:
            color = ACTIVE
        else:
            color = FUTURE
        out.append((color, row.ident, (a.lat, a.lon), (b.lat, b.lon)))
    return out


def build_segment_emphasis(route, engine):
    """``[((lat1, lon1), (lat2, lon2)), ...]``: the legs still ahead in the
    active segment, drawn wider. The segment is ``FPLACTSEG`` (0, or the
    key absent, means none) and a leg belongs to the segment of its TO slot,
    the engine's own rule. The active leg is already magenta and wide, and
    past legs stay as they are, so only future legs are listed."""
    slots = route.waypoints
    # leg i (slots[i] -> slots[i+1]) has TO-slot number i + 2.
    return [((slots[to_idx - 2].lat, slots[to_idx - 2].lon),
             (slots[to_idx - 1].lat, slots[to_idx - 1].lon))
            for to_idx in _emphasis_slots(route, engine)]


def _emphasis_slots(route, engine):
    """TO-slot numbers of the legs :func:`build_segment_emphasis` lists."""
    k = int(_engine_val(engine, "FPLACTSEG", 0) or 0)
    if k <= 0 or _off_route_direct(engine):
        return []
    span = _segment_span(route, k)
    if span is None:
        return []
    act_leg = int(_engine_val(engine, "FPLACTLEG", 0) or 0)
    return list(range(max(span[0], act_leg + 1, 2), span[1] + 1))


def build_symbols(route, engine):
    """Pure per-slot symbol data: ``[(color, lat, lon, type, label,
    ringed), ...]``. ``ringed`` marks the current TO waypoint."""
    slots = route.waypoints
    off_route = _off_route_direct(engine)
    act_leg = int(_engine_val(engine, "FPLACTLEG", 0) or 0)
    out = []
    for i, wp in enumerate(slots):
        slot_idx = i + 1
        if wp.pt in fp_legs.NO_FIX_PTS:
            continue    # a CA's point is on its course line, not a fix
        if off_route:
            color, ringed = PAST, False
        elif act_leg and slot_idx == act_leg:
            color, ringed = ACTIVE, True
        elif act_leg and slot_idx < act_leg:
            color, ringed = PAST, False
        else:
            color, ringed = FUTURE, False
        label = wp.id
        suffix = _ROLE_SUFFIX.get(wp.role, "")
        if suffix:
            label = f"{label} {suffix}"
        out.append((color, wp.lat, wp.lon, wp.type, label, ringed))
    return out


def _split_role(label):
    """``"JAIOH FAF"`` -> ``("JAIOH", "FAF")``; a label without a role
    suffix (:data:`_ROLE_SUFFIX`) -> ``(label, "")``."""
    ident, _, tail = (label or "").rpartition(" ")
    if ident and tail in _ROLE_SUFFIX.values():
        return ident, tail
    return label or "", ""


def build_dto_symbol(route, engine, dto):
    """The DTO point's own symbol (off-route case only), ringed magenta
    like an in-plan TO waypoint. ``None`` when not applicable."""
    if dto is None or not _off_route_direct(engine):
        return None
    return (ACTIVE, dto.lat, dto.lon, dto.type, dto.id or "", True)


def _true_course(engine, magvar):
    """``FPLCRS`` converted back to a true course, or None when the engine
    is not publishing one. ``FPLCRS`` is magnetic (the engine writes the
    true DTK + ``MAGVAR``, positive west), so this subtracts ``magvar``;
    None (the gateway publishes no ``MAGVAR``) is 0, the variation the
    engine itself then applied. 0.0 is a real course (due north), so a
    0.0 is rejected only where the engine writes it as a placeholder:
    the failed outputs (``fail``/``bad`` set) and a vector leg
    (``FPLPHASE`` = VECTORS, where the engine publishes no course)."""
    item = engine.get("FPLCRS")
    if item is None or item.value is None or item.fail or item.bad:
        return None
    if _engine_val(engine, "FPLPHASE", "") == "VECTORS":
        return None
    return (float(item.value) - (magvar or 0.0)) % 360.0


def build_extension(route, engine, magvar=None):
    """The dashed extended-final-approach-course segment past the MAP,
    drawn only while suspended there (``FPLSTATE`` = SUSP, ``FPLAPR`` =
    LNAV). Returns ``((lat1, lon1), (lat2, lon2))`` or ``None``. The
    extension course is ``FPLCRS`` (the engine's current desired track,
    magnetic -- converted to true with ``magvar``) if published, else the
    true bearing of the leg into the MAP."""
    state = int(_engine_val(engine, "FPLSTATE", 0) or 0)
    apr = int(_engine_val(engine, "FPLAPR", 0) or 0)
    if state != _STATE_SUSP or apr != _APR_LNAV:
        return None
    slots = route.waypoints
    idx = next((k for k, s in enumerate(slots) if s.role == "map"), None)
    if idx is None:
        return None
    map_wp = slots[idx]
    crs = _true_course(engine, magvar)
    if crs is None and idx > 0:
        crs = fp_geo.initial_bearing(slots[idx - 1].lat, slots[idx - 1].lon,
                                      map_wp.lat, map_wp.lon)
    if crs is None:
        return None
    end = fp_geo.destination_point(map_wp.lat, map_wp.lon, crs, _EXTENSION_NM)
    return ((map_wp.lat, map_wp.lon), end)


def build_obs_course(engine, magvar=None, length_nm=_OBS_LINE_NM):
    """The GPS OBS course line (OBS3): ``FPLCRS`` (magnetic, converted to
    true with *magvar*) through the TO waypoint (``WPLAT``/``WPLON``),
    *length_nm* each side of it, drawn only while ``FPLSTATE`` = OBS.
    Returns ``((lat1, lon1), (lat2, lon2))`` -- inbound end first -- or
    ``None``: not in OBS, no valid course, or no TO waypoint (its
    ``fail`` flag, NULLWP1). Everything comes from the engine's keys."""
    if not _obs(engine):
        return None
    crs = _true_course(engine, magvar)
    wp = engine.get("WPLAT")
    if crs is None or wp is None or wp.fail:
        return None
    lat, lon = wp.value or 0.0, _engine_val(engine, "WPLON", 0.0) or 0.0
    start = fp_geo.destination_point(lat, lon, (crs + 180.0) % 360.0, length_nm)
    end = fp_geo.destination_point(lat, lon, crs, length_nm)
    return (start, end)


def route_loaded(route, engine):
    """False when the slots on the bus are not the route the engine has
    loaded: ``FPLLDSEQ`` (the ``FPLSEQ`` of the loaded route) differs from
    the route's ``FPLSEQ``, which after a rejected commit it does. True when
    the gateway does not publish ``FPLLDSEQ`` (the pre-key behaviour)."""
    item = engine.get("FPLLDSEQ")
    if item is None:
        return True
    try:
        return int(item.value) == int(route.seq)
    except (TypeError, ValueError):
        return False


def segment_kinds(route):
    """The segment kind of each slot (``FPLfSGI`` into the table), in slot
    order; ``"waypoint"`` where the table does not describe the slot."""
    out = []
    for k_slot, wp in enumerate(route.waypoints, start=1):
        kind = "waypoint"
        if 1 <= wp.sgi <= len(route.segments):
            row = route.segments[wp.sgi - 1]
            if row.first <= k_slot <= row.last:
                kind = row.kind
        out.append(kind)
    return out


def _leg_color(to_idx, act_leg, off_route):
    if off_route or (act_leg and to_idx < act_leg):
        return PAST
    if act_leg and to_idx == act_leg:
        return ACTIVE
    return FUTURE


def _active_on_path(route, leg, fr, to):
    """True when the active *leg* is drawn on its path rather than as the
    engine's FROM -> TO line: a heading leg's stub (the box flies no line
    on it);
    a course leg whose FROM point is the engine's synthetic course anchor
    (LEGDRAW1); or any leg whose path starts at the FROM point. A FROM
    point anywhere else is a direct-to, or a leg joined off its path, and
    the straight line is what the engine flies."""
    pt = (route.waypoints[leg.to_slot - 1].pt or "").upper() if leg.to_slot <= len(route.waypoints) else ""
    origin = leg.origin or leg.points[0]
    if leg.vector:
        # A heading leg's slot is only a point on the heading, no fix to
        # draw a line to (on HEADING the engine writes 0/0, failed).
        return pt in fp_legs.NO_FIX_PTS or fp_geo.distance_nm(fr[0], fr[1], *origin) <= _FROM_TOL_NM
    if pt in _COURSE_PTS and abs(fp_geo.distance_nm(fr[0], fr[1], to[0], to[1])
                                 - fp_legs.CF_ANCHOR_NM) <= _ANCHOR_TOL_NM:
        return True
    return len(leg.points) > 2 and fp_geo.distance_nm(fr[0], fr[1], *origin) <= _FROM_TOL_NM


def build_leg_draws(route, engine, paths, kinds=None, lead=None):
    """What :meth:`FlightPlanLayer.paint` strokes for the route's legs, in
    order: ``[(color, width, style, ref), ...]``. ``style`` is ``solid``,
    ``missed`` (a leg into a slot of the missed approach segment) or
    ``vector``. ``ref`` is ``("path", k)`` or ``("pattern", k)`` -- leg *k*'s
    path or its hold/procedure-turn pattern from *paths*
    (:func:`flightplan.leg_paths.build_leg_paths`) -- or ``("line", (a, b))``
    for a straight line between two ``(lat, lon)`` points.

    Colours follow :func:`build_legs`. The active leg is drawn on its path
    while the engine's FROM point (``FPLFRLAT``/``LON``) is where the path
    starts; after a direct-to into its fix it is the straight FROM -> TO
    line the engine flies (:func:`_active_on_path`). A course leg whose
    FROM is the engine's synthetic anchor is drawn on its path, and a hold
    or procedure turn being flown (``FPLPHASE`` HOLD/PTURN) as its pattern
    alone (LEGDRAW1). Legs still ahead in the active segment are wider
    (:func:`build_segment_emphasis`). *lead* is the FROM -> slot 1 path
    when ``FPLACTLEG`` = 1 and slot 1 is a fly-by turn
    (:func:`flightplan.leg_paths.apply_flyby_turns`), drawn as ``("lead",
    None)`` in place of the straight line."""
    off_route = _off_route_direct(engine)
    act_leg = int(_engine_val(engine, "FPLACTLEG", 0) or 0)
    fr = (_engine_val(engine, "FPLFRLAT", 0.0) or 0.0, _engine_val(engine, "FPLFRLON", 0.0) or 0.0)
    to = (_engine_val(engine, "WPLAT", 0.0) or 0.0, _engine_val(engine, "WPLON", 0.0) or 0.0)
    kinds = kinds if kinds is not None else segment_kinds(route)
    wide = set(_emphasis_slots(route, engine))
    phase = _engine_val(engine, "FPLPHASE", "")
    out = []
    if act_leg == 1 and not off_route:
        out.append((ACTIVE, _ACTIVE_WIDTH, "solid", ("lead", None) if lead is not None else ("line", (fr, to))))
    for k, leg in enumerate(paths):
        to_idx = leg.to_slot
        color = _leg_color(to_idx, act_leg, off_route)
        missed = 0 < to_idx <= len(kinds) and kinds[to_idx - 1] == "missed"
        style = "vector" if leg.vector else "missed" if missed else "solid"
        if color == ACTIVE:
            width = _ACTIVE_WIDTH
        elif to_idx in wide:
            width = _SEGMENT_WIDTH
        else:
            width = _LEG_WIDTH
        if color == ACTIVE and leg.pattern and phase in _PATTERN_PHASES:
            # The pattern is being flown: it is the whole of the path, and
            # the leg into its fix is behind.
            out.append((color, width, style, ("pattern", k)))
            continue
        if color == ACTIVE and not _active_on_path(route, leg, fr, to):
            out.append((color, width, style, ("line", (fr, to))))
        else:
            out.append((color, width, style, ("path", k)))
        if leg.pattern:
            out.append((color, width, style, ("pattern", k)))
    if _obs(engine):
        # In GPS OBS the needle measures from the OBS course line
        # (build_obs_course), not the plan's leg into the TO waypoint: that
        # leg is still ahead, so it draws as one, and magenta stays the
        # path being steered.
        out = [(FUTURE, _LEG_WIDTH, style, ref) if color == ACTIVE
               else (color, width, style, ref)
               for color, width, style, ref in out]
    return out


def hold_entry_key(route, engine):
    """``(slot, entry, committed)`` from ``FPLHOLDSLOT``/``FPLHOLDENT``/
    ``FPLHOLDCOMMIT``, or None when there is no entry to draw: a key
    absent (an older gateway), slot 0, an empty or unknown entry, or a
    slot that is not a hold in *route*."""
    try:
        slot = int(_engine_val(engine, "FPLHOLDSLOT", 0) or 0)
        entry = str(_engine_val(engine, "FPLHOLDENT", "") or "")
        commit = engine.get("FPLHOLDCOMMIT")
    except (TypeError, ValueError):
        return None
    if commit is None or slot <= 0 or entry not in fp_legs.HOLD_ENTRIES:
        return None
    slots = route.waypoints
    if slot > len(slots) or (slots[slot - 1].pt or "").upper() not in fp_legs.HOLD_PTS:
        return None
    return slot, entry, bool(commit.value)


def build_hold_entry(route, paths, entry_key, magvar=0.0):
    """The entry path for *entry_key* (:func:`hold_entry_key`) at its hold,
    ``[(lat, lon), ...]`` (:func:`flightplan.leg_paths.hold_entry_pattern`;
    ``[]`` for a direct entry), or None when the hold has no racetrack
    drawn to enter (no turn direction or leg length on the slot)."""
    if entry_key is None:
        return None
    slot, entry, _commit = entry_key
    leg = next((leg for leg in paths if leg.to_slot == slot), None)
    if leg is None or not leg.pattern:
        return None
    w = route.waypoints[slot - 1]
    return fp_legs.hold_entry_pattern((w.lat, w.lon), fp_legs._true(w.crs, magvar), w.turn, entry)


def hold_entry_label(entry, fits):
    """The label for *entry* at the hold fix: the word, or its short form
    when *fits* (a callable taking the text) says the word does not fit."""
    full, short = _ENTRY_LABELS[entry]
    return full if fits(full) else short


def parse_alt_constraint(alt):
    """``FPLfALT`` (guide notation: ``"+3500"``, ``"-3500"``, ``"@3500"``,
    ``"B2900,4000"``) as chart lines, top to bottom: ``[(text, bar_over,
    bar_under), ...]``. At-or-above has a bar under the number, at-or-below
    a bar over it, "at" both; a window stacks its ceiling over its floor.
    ``[]`` for an empty or unreadable field."""
    alt = (alt or "").strip()
    try:
        if alt[:1] == fp_vocab.ALT_BETWEEN:
            lo, hi = sorted(int(float(v)) for v in alt[1:].split(","))
            return [(str(hi), True, False), (str(lo), False, True)]
        if alt[:1] and alt[:1] in fp_vocab.ALT_PREFIXES:
            n = str(int(float(alt[1:])))
            over = alt[0] in (fp_vocab.ALT_AT_OR_BELOW, fp_vocab.ALT_AT)
            under = alt[0] in (fp_vocab.ALT_AT_OR_ABOVE, fp_vocab.ALT_AT)
            return [(n, over, under)]
        if alt:
            return [(str(int(float(alt))), False, False)]
    except ValueError:
        pass
    return []


def build_constraint_labels(route, engine, kinds=None):
    """``[(color, lat, lon, lines), ...]``: the altitude constraint of each
    procedure leg's fix (:data:`_PROCEDURE_KINDS`), *lines* from
    :func:`parse_alt_constraint`, coloured like the fix's symbol."""
    kinds = kinds if kinds is not None else segment_kinds(route)
    colors = {(lat, lon): color for color, lat, lon, _t, _l, _r in build_symbols(route, engine)}
    out = []
    for i, wp in enumerate(route.waypoints):
        if wp.pt in fp_legs.NO_FIX_PTS or kinds[i] not in _PROCEDURE_KINDS:
            continue
        lines = parse_alt_constraint(wp.alt)
        if lines:
            out.append((colors.get((wp.lat, wp.lon), FUTURE), wp.lat, wp.lon, lines))
    return out


def lonlat_transform(x):
    """The painter transform taking ``(lon, lat)`` in degrees to screen
    pixels, exact for *x*: MapTransform's projection is affine in lon/lat
    (an equirectangular plane about ownship, then rotation and scale), so
    three projected points fix it. MapTransform stays the one owner of the
    projection; this only lets a polyline built once be painted through it
    with no per-vertex work."""
    o = x.to_screen(x.lat0, x.lon0)
    e = x.to_screen(x.lat0, x.lon0 + 1.0)
    n = x.to_screen(x.lat0 + 1.0, x.lon0)
    ex, ey = e.x() - o.x(), e.y() - o.y()
    nx, ny = n.x() - o.x(), n.y() - o.y()
    return QTransform(ex, ey, nx, ny,
                      o.x() - x.lon0 * ex - x.lat0 * nx,
                      o.y() - x.lon0 * ey - x.lat0 * ny)


def _tinter(x):
    """build_legs/build_symbols speak in the PAST/ACTIVE/FUTURE status
    constants; the map_style palette only re-tints PAST (G12)."""
    past = qcolor(getattr(x, "palette", STANDARD_PALETTE)["route_past"])

    def tint(color):
        return past if color == PAST else color
    return tint


def great_circle_points(points):
    """*points* (``(lat, lon)`` pairs) with every pair more than
    _GC_SPLIT_NM apart filled in along its great circle, so the drawn
    polyline is the course the engine flies (MAPGC1). Shorter pairs are
    left as they are."""
    out = list(points[:1])
    for a, b in zip(points, points[1:]):
        d = fp_geo.distance_nm(a[0], a[1], b[0], b[1])
        if d > _GC_SPLIT_NM:
            n = math.ceil(d / _GC_STEP_NM)
            brg = fp_geo.initial_bearing(a[0], a[1], b[0], b[1])
            out.extend(fp_geo.destination_point(a[0], a[1], brg, d * i / n)
                       for i in range(1, n))
        out.append(b)
    return out


def _polyline(points):
    return QPolygonF([QPointF(lon, lat) for lat, lon in great_circle_points(points)])


@functools.lru_cache(maxsize=16)
def _line_polyline(a, b):
    """The great-circle polyline for a straight ``a -> b`` line, or None
    when it is short enough to draw as one segment. Cached: the endpoints
    come from engine keys that change once per leg."""
    if fp_geo.distance_nm(a[0], a[1], b[0], b[1]) <= _GC_SPLIT_NM:
        return None
    return _polyline([a, b])


def _draw_line(p, x, lonlat, a, b):
    """Stroke the straight ``a -> b`` line with the current pen, along
    its great circle when it is long (MAPGC1)."""
    poly = _line_polyline(a, b)
    if poly is None:
        p.drawLine(x.to_screen(a[0], a[1]), x.to_screen(b[0], b[1]))
        return
    p.save()
    p.setWorldTransform(lonlat, True)
    p.drawPolyline(poly)
    p.restore()


class _Snapshot:
    """What collect() leaves for paint(): the route as read at the commit,
    whether the engine loaded it, and its leg geometry as lon/lat
    polylines. Replaced whole, never mutated."""

    def __init__(self, key, route, loaded, paths, kinds):
        self.key = key
        self.route = route
        self.loaded = loaded
        self.paths = paths
        self.kinds = kinds
        self.polys = [_polyline(leg.points) for leg in paths]
        self.patterns = [_polyline(leg.pattern) if leg.pattern else None for leg in paths]
        self.set_turns(None, paths, None)
        self.set_entry(None, None)

    def set_entry(self, entry_key, points):
        """The hold entry (HOLDENT2) for *entry_key*: *points* from
        :func:`build_hold_entry`, None when no entry is drawn."""
        self.entry_key = entry_key
        self.entry = entry_key if points is not None else None
        self.entry_poly = _polyline(points) if points else None

    def set_turns(self, turn_key, paths, lead):
        """The paths as drawn, with the fly-by turns (TURN3) applied for
        *turn_key*. The route's own geometry above is never touched."""
        self.turn_key = turn_key
        self.draw_paths = paths
        self.draw_polys = self.polys if paths is self.paths else [_polyline(leg.points) for leg in paths]
        self.lead = lead
        self.lead_poly = _polyline(lead.points) if lead is not None else None


class _BridgeRelay(QObject):
    """Marshals a FixBridge listener callback onto the GUI thread (see the
    module docstring): ``owner`` is the MovingMap widget, so this relay
    lives on its thread; Qt auto-queues ``changed -> _deliver`` when
    ``changed`` is emitted from a foreign thread.

    *on_change* re-collects and returns False when nothing the layer draws
    changed; anything else asks ``owner`` for a frame -- through its frame
    clock (``request_frame``) when it has one, else ``update()``."""

    changed = pyqtSignal(str)

    def __init__(self, owner, on_change=None, skip=None):
        super().__init__(owner)
        self._owner = owner
        self._on_change = on_change
        self._skip = skip
        self.changed.connect(self._deliver)

    def on_bridge_change(self, key=""):
        # *skip* drops a write before the signal: emitting it costs more
        # than the layer's own check, and most writes change nothing drawn.
        if self._skip is not None and self._skip(key):
            return
        self.changed.emit(key or "")

    @pyqtSlot(str)
    def _deliver(self, key):
        # On the GUI thread (this relay's affinity): the layer re-collects
        # here, between frames, never inside paint().
        if self._on_change is not None and self._on_change(key) is False:
            return
        request = getattr(self._owner, "request_frame", None)
        if request is not None:
            request()
        else:
            self._owner.update()


@register_layer
class FlightPlanLayer(MapLayer):
    id = "flight_plan"
    label = "Flight plan"
    z = 45
    default_on = True
    declutter_essential = True  # MAP-DCL-001: never decluttered

    def __init__(self):
        super().__init__()
        self._owner = None
        self._bridge = None
        self._relay = None
        self._snapshot = None
        self._drawn_sig = None
        # (value, fail, bad) of each watched key at its last write, and when
        # the last full collect ran (_wants_collect).
        self._seen = {}
        self._clock = time.monotonic
        self._collected_at = None
        self._ident_max_nm = _IDENT_RANGE
        self._max_nm = _SYMBOL_RANGE

    def configure(self, owner):
        self._owner = owner
        self._ident_max_nm = range_gate(owner, "flight_plan_ident_max_nm",
                                        _IDENT_RANGE)
        self._max_nm = range_gate(owner, "flight_plan_max_nm", _SYMBOL_RANGE)
        self._bridge = fp_fixbridge.FixBridge(pyavtools_fix)
        if self._bridge.available:
            self._relay = _BridgeRelay(owner, self._on_bridge_change, self._skips_write)
            self._bridge.add_listener(self._relay.on_bridge_change, keyed=True)
            self.collect(None)
            self._drawn_sig = self._draw_signature()

    def _on_bridge_change(self, key=""):
        """A bus write of *key* that _wants_collect let through, on the GUI
        thread: re-collect, and say whether a frame is wanted -- False when
        nothing this layer draws changed, or the layer is switched off."""
        self.collect(None)
        sig = self._draw_signature()
        if sig == self._drawn_sig:
            return False
        self._drawn_sig = sig
        return bool(self.enabled)

    def _skips_write(self, key):
        """The relay's check, before its signal. It runs on whichever thread
        delivers the bridge's callbacks -- one thread, whichever it is -- and
        only that thread touches _seen and _collected_at."""
        return not self._wants_collect(key)

    def _wants_collect(self, key):
        """False when the write of *key* cannot have changed anything this
        layer draws, so the collect and signature can be skipped. The
        engine rewrites all 25 of its outputs each guidance cycle, changed
        or not, and a collect plus signature costs some 70 FIX lookups: on
        every write that was most of the bridge's time on the GUI thread
        (pyEfis #480). Skipped: a readout, and a watched key written with
        the value and flags it already had. At most _RECHECK_S goes by
        between full collects whatever was written."""
        changed = True
        if key in _READOUT_KEYS:
            changed = False
        elif key:
            try:
                item = self._bridge._get(key)
            except KeyError:
                pass
            else:
                value = item.value
                if key in _SEEN_DIGITS:
                    try:
                        value = round(float(value), _SEEN_DIGITS[key])
                    except (TypeError, ValueError):
                        pass
                state = (value, bool(item.fail), bool(item.bad))
                changed = self._seen.get(key) != state
                self._seen[key] = state
        now = self._clock()
        if (changed or self._collected_at is None
                or now - self._collected_at >= _RECHECK_S):
            self._collected_at = now
            return True
        return False

    def _draw_signature(self):
        """Everything paint() draws from, as a comparable tuple: the route
        snapshot and its turns, the engine outputs in ``_DRAW_KEYS`` with
        the flags the builders test, and the staged direct-to point. Read
        straight from the bus items; this runs on every engine output
        write, so it builds no engine dict."""
        get = self._bridge._get
        vals = {}
        for key in _DRAW_KEYS:
            try:
                item = get(key)
            except KeyError:
                vals[key] = None
            else:
                vals[key] = (item.value, bool(item.fail), bool(item.bad))
        state, apr, crs = vals["FPLSTATE"], vals["FPLAPR"], vals["FPLCRS"]
        if crs is not None:
            # The desired track moves every cycle in flight and is drawn
            # only as the extension past the MAP (build_extension) and the
            # GPS OBS course line (build_obs_course).
            if _extension_drawn(state and state[0], apr and apr[0]):
                try:
                    crs = (round(float(crs[0]), 1),) + crs[1:]
                except (TypeError, ValueError):
                    pass
            else:
                crs = None
            vals["FPLCRS"] = crs
        dto = self._bridge.read_direct_to()
        snap = self._snapshot
        return (None if snap is None else (snap.key, snap.loaded, snap.turn_key),
                tuple(vals[key] for key in _DRAW_KEYS),
                None if dto is None else (dto.id, dto.lat, dto.lon, dto.type))

    def _route_key(self):
        magvar = self._bridge.magvar_or_none()
        return self._bridge.route_key() + (None if magvar is None else round(magvar, 1),)

    def _turn_key(self, count, engine):
        """What the fly-by turns (TURN3) are drawn from: FPLfTA, and the
        active leg and FROM point the active fix turns from. None when no
        fix turns, so a plan without arcs never re-applies them."""
        ta = tuple(self._bridge.read_turn_anticipations(count))
        if not any(ta) or _off_route_direct(engine):
            return None
        act_leg = int(_engine_val(engine, "FPLACTLEG", 0) or 0)
        fr_item = engine.get("FPLFRLAT")
        fr = None
        if act_leg and fr_item is not None and not fr_item.fail:
            fr = (round(fr_item.value or 0.0, 6), round(_engine_val(engine, "FPLFRLON", 0.0) or 0.0, 6))
        return ta, act_leg, fr

    def collect(self, xform):
        """Rebuild the leg geometry when the route, the loaded-route seq or
        the variation changed; otherwise keep the snapshot. Runs on every
        bus notification, so the no-change path is a handful of reads."""
        if self._bridge is None or not self._bridge.available:
            return
        key = self._route_key()
        snap = self._snapshot
        if snap is None or snap.key != key:
            route = self._bridge.read_route()
            engine = self._bridge.read_engine()
            if route is None or engine is None:
                return
            loaded = route_loaded(route, engine)
            paths = fp_legs.build_leg_paths(route.waypoints, key[4] or 0.0) if loaded else []
            snap = self._snapshot = _Snapshot(key, route, loaded, paths, segment_kinds(route))
        elif not snap.loaded:
            return
        else:
            engine = self._bridge.read_engine()
            if engine is None:
                return
        if snap.loaded:
            self._apply_turns(snap, engine, key[4] or 0.0)
            self._apply_entry(snap, engine, key[4] or 0.0)

    def _apply_turns(self, snap, engine, magvar):
        """Round the fly-by turns (TURN3) from the engine's FPLfTA, on a
        copy of the route's paths, when the turns or the leg they are
        flown from changed. Never rebuilds the route's geometry."""
        turn_key = self._turn_key(len(snap.route.waypoints), engine)
        if turn_key == snap.turn_key:
            return
        if turn_key is None:
            snap.set_turns(None, snap.paths, None)
            return
        ta, act_leg, fr = turn_key
        paths = [replace(leg, points=list(leg.points)) for leg in snap.paths]
        lead = fp_legs.apply_flyby_turns(paths, snap.route.waypoints, list(ta), magvar, act_leg, fr)
        snap.set_turns(turn_key, paths, lead)

    @staticmethod
    def _apply_entry(snap, engine, magvar):
        """Rebuild the hold entry (HOLDENT2) when the engine's entry keys
        changed; the route's own geometry is never touched. A route commit
        builds a new snapshot, so the entry follows a re-route too."""
        entry_key = hold_entry_key(snap.route, engine)
        if entry_key == snap.entry_key:
            return
        snap.set_entry(entry_key, build_hold_entry(snap.route, snap.paths, entry_key, magvar))

    def paint(self, p, x):
        t0 = time.perf_counter()
        try:
            self._paint(p, x)
        finally:
            perf = getattr(self._owner, "perf", None)
            if perf is not None:
                perf.layer(self.id).record_render_ms((time.perf_counter() - t0) * 1000.0)

    def _paint(self, p, x):
        if self._bridge is None or not self._bridge.available:
            return
        snap = self._snapshot
        engine = self._bridge.read_engine()
        if snap is None or engine is None:
            return
        route = snap.route
        dto = self._bridge.read_direct_to()

        tint = _tinter(x)
        pen = QPen()
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setCosmetic(True)
        if snap.loaded:
            draws = build_leg_draws(route, engine, snap.draw_paths, snap.kinds, snap.lead)
        else:
            draws = self._unloaded_draws(engine)
        lonlat = lonlat_transform(x)
        for color, width, style, (kind, ref) in draws:
            pen.setColor(tint(color))
            pen.setWidthF(width)
            pen.setStyle(_STYLE_PEN[style])
            p.setPen(pen)
            if kind == "line":
                _draw_line(p, x, lonlat, *ref)
                continue
            if kind == "lead":
                poly = snap.lead_poly
            else:
                poly = snap.draw_polys[ref] if kind == "path" else snap.patterns[ref]
            p.save()
            p.setWorldTransform(lonlat, True)
            p.drawPolyline(poly)
            p.restore()
        if snap.loaded and snap.entry_poly is not None:
            color, width = self._entry_pen(route, engine, snap.entry)
            pen.setColor(tint(color))
            pen.setWidthF(width)
            pen.setStyle(_STYLE_PEN["solid" if snap.entry[2] else "predicted"])
            p.setPen(pen)
            p.save()
            p.setWorldTransform(lonlat, True)
            p.drawPolyline(snap.entry_poly)
            p.restore()
        pen.setStyle(Qt.PenStyle.SolidLine)

        direct = build_direct_to(route, engine, dto)
        if direct is not None:
            color, a, b = direct
            pen.setColor(color)
            pen.setWidthF(_ACTIVE_WIDTH)
            p.setPen(pen)
            _draw_line(p, x, lonlat, a, b)

        obs = build_obs_course(engine, self._bridge.magvar_or_none(),
                               max(_OBS_LINE_NM, 1.5 * x.range_nm))
        if obs is not None:
            pen.setColor(ACTIVE)
            pen.setWidthF(_ACTIVE_WIDTH)
            p.setPen(pen)
            _draw_line(p, x, lonlat, *obs)

        if not snap.loaded:
            if dto is not None and _off_route_direct(engine) and x.range_nm <= self._max_nm:
                self._paint_symbols(p, x, [build_dto_symbol(route, engine, dto)],
                                    x.range_nm <= self._ident_max_nm)
            return

        ext = build_extension(route, engine, self._bridge.magvar_or_none())
        if ext is not None:
            (la1, lo1), (la2, lo2) = ext
            epen = QPen(ACTIVE)
            epen.setWidthF(_ACTIVE_WIDTH)
            epen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(epen)
            p.drawLine(x.to_screen(la1, lo1), x.to_screen(la2, lo2))

        if x.range_nm > self._max_nm:
            return
        show_labels = x.range_nm <= self._ident_max_nm
        symbols = build_symbols(route, engine)
        dsym = build_dto_symbol(route, engine, dto)
        if dsym is not None:
            symbols.append(dsym)

        below = self._paint_symbols(p, x, symbols, show_labels)
        if show_labels:
            self._paint_constraints(p, x, build_constraint_labels(route, engine, snap.kinds),
                                    below)
            self._paint_airway_labels(p, x, build_airway_labels(route, engine))
            if snap.entry is not None:
                self._paint_entry_label(p, x, route, engine, snap.entry)

    @staticmethod
    def _entry_pen(route, engine, entry):
        """Colour and width of the hold entry: those of the hold's leg."""
        slot = entry[0]
        act_leg = int(_engine_val(engine, "FPLACTLEG", 0) or 0)
        color = _leg_color(slot, act_leg, _off_route_direct(engine))
        if color == ACTIVE:
            return color, _ACTIVE_WIDTH
        return color, _SEGMENT_WIDTH if slot in set(_emphasis_slots(route, engine)) else _LEG_WIDTH

    def _paint_entry_label(self, p, x, route, engine, entry):
        """The entry's name above the hold fix's symbol (HOLDENT2), in the
        hold leg's colour; the ident and constraint stack below it."""
        slot, kind, _commit = entry
        w = route.waypoints[slot - 1]
        c = x.to_screen(w.lat, w.lon)
        r = max(5.0, min(12.0, x.w * 0.016))
        if not (-r < c.x() < x.w + r and -r < c.y() < x.h + r):
            return
        f = QFont(x.font_family)
        f.setPixelSize(max(8, int(x.w * 0.02)))
        f.setBold(True)
        p.setFont(f)
        fm = QFontMetricsF(f)
        text = hold_entry_label(kind, lambda t: fm.horizontalAdvance(t) <= x.w * _ENTRY_LABEL_MAX_FRAC)
        line_h = f.pixelSize() + 4
        color, _width = self._entry_pen(route, engine, entry)
        p.setPen(QPen(_tinter(x)(color)))
        p.drawText(QRectF(c.x() - 60, c.y() - r * 1.5 - 1 - line_h, 120, line_h),
                   Qt.AlignmentFlag.AlignHCenter, text)

    @staticmethod
    def _unloaded_draws(engine):
        """A route the engine rejected draws nothing of its own (module
        docstring): only the leg the engine is flying, FROM -> TO from its
        outputs, when one is active and on-route."""
        act_leg = int(_engine_val(engine, "FPLACTLEG", 0) or 0)
        fr = engine.get("FPLFRLAT")
        if act_leg <= 0 or _off_route_direct(engine) or _obs(engine) \
                or fr is None or fr.fail:
            return []
        a = (fr.value or 0.0, _engine_val(engine, "FPLFRLON", 0.0) or 0.0)
        b = (_engine_val(engine, "WPLAT", 0.0) or 0.0, _engine_val(engine, "WPLON", 0.0) or 0.0)
        return [(ACTIVE, _ACTIVE_WIDTH, "solid", ("line", (a, b)))]

    def _paint_symbols(self, p, x, symbols, show_labels):
        """Each route point's glyph, label and TO ring. G59 (pyEfis #375,
        Bill's option A): a place a database layer already drew this frame
        (airport, navaid, fix -- ``find_drawn``) keeps that layer's symbol
        and ident label; only the ring and a role suffix (IAF/FAF/MAP/MAHP)
        are added, the suffix stacked under the ident. User and lat/lon
        points, and any point no database layer is showing (layer off,
        outside its range gate, decluttered), draw in full here.

        Returns ``{(lat, lon): y}``, the first free screen y under each
        point's text, for the constraint lines."""
        tint = _tinter(x)
        f = QFont(x.font_family)
        f.setPixelSize(max(8, int(x.w * 0.02)))
        p.setFont(f)
        r = max(5.0, min(12.0, x.w * 0.016))
        line_h = f.pixelSize() + 4
        below = {}
        for color, lat, lon, wtype, label, ringed in symbols:
            color = tint(color)
            c = x.to_screen(lat, lon)
            if not (-r < c.x() < x.w + r and -r < c.y() < x.h + r):
                continue
            ident, suffix = _split_role(label)
            drawn = find_drawn(x, ident, c)
            if drawn is None:
                self._draw_symbol(p, c, r, wtype, color)
                y = c.y() + r + 1
            else:
                y = drawn[1]
                if drawn[2]:
                    label = suffix
            if ringed:
                ring_pen = QPen(ACTIVE)
                ring_pen.setWidthF(max(1.2, r * 0.18))
                p.setPen(ring_pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(c, r * 1.5, r * 1.5)
            if show_labels and label:
                p.setPen(QPen(color))
                p.drawText(QRectF(c.x() - 60, y, 120, line_h),
                           Qt.AlignmentFlag.AlignHCenter, label)
                y += line_h
            below[(lat, lon)] = y
        return below

    @staticmethod
    def _paint_constraints(p, x, labels, below=None):
        """Each procedure fix's altitude constraint under its ident label,
        in chart notation (:func:`parse_alt_constraint`). *below* is
        :meth:`_paint_symbols`' first free y per point; a point missing
        from it stacks under this layer's own label position."""
        if not labels:
            return
        f = QFont(x.font_family)
        f.setPixelSize(max(8, int(x.w * 0.02)))
        p.setFont(f)
        fm = QFontMetricsF(f)
        r = max(5.0, min(12.0, x.w * 0.016))
        line_h = f.pixelSize() + 4
        tint = _tinter(x)
        for color, lat, lon, lines in labels:
            color = tint(color)
            c = x.to_screen(lat, lon)
            if not (-r < c.x() < x.w + r and -r < c.y() < x.h + r):
                continue
            pen = QPen(color)
            pen.setWidthF(1.0)
            p.setPen(pen)
            y = (below or {}).get((lat, lon), c.y() + r + 1 + line_h)   # below the ident label
            for text, over, under in lines:
                p.drawText(QRectF(c.x() - 60, y, 120, line_h), Qt.AlignmentFlag.AlignHCenter, text)
                half = fm.horizontalAdvance(text) / 2.0
                top = y + (line_h - fm.height()) / 2.0
                if over:
                    p.drawLine(QPointF(c.x() - half, top), QPointF(c.x() + half, top))
                if under:
                    bot = top + fm.height()
                    p.drawLine(QPointF(c.x() - half, bot), QPointF(c.x() + half, bot))
                y += line_h

    @staticmethod
    def _paint_airway_labels(p, x, labels):
        """Each airway ident along its first leg: centred on the leg,
        rotated to it and kept upright, set just above the line. Skipped
        when the leg is too short on screen to hold the text, or its
        midpoint is off screen."""
        if not labels:
            return
        f = QFont(x.font_family)
        f.setPixelSize(max(8, int(x.w * 0.02)))
        f.setBold(True)
        p.setFont(f)
        fm = QFontMetricsF(f)
        for color, ident, (la1, lo1), (la2, lo2) in labels:
            a, b = x.to_screen(la1, lo1), x.to_screen(la2, lo2)
            dx, dy = b.x() - a.x(), b.y() - a.y()
            text_w = fm.horizontalAdvance(ident)
            if math.hypot(dx, dy) < text_w + 2 * fm.height():
                continue
            mx, my = (a.x() + b.x()) / 2, (a.y() + b.y()) / 2
            if not (0 <= mx <= x.w and 0 <= my <= x.h):
                continue
            ang = math.degrees(math.atan2(dy, dx))
            if ang > 90:
                ang -= 180
            elif ang <= -90:
                ang += 180
            p.save()
            p.translate(mx, my)
            p.rotate(ang)
            p.setPen(QPen(color))
            h = fm.height()
            p.drawText(QRectF(-text_w / 2 - 2, -h - _LEG_WIDTH, text_w + 4, h),
                       Qt.AlignmentFlag.AlignCenter, ident)
            p.restore()

    def hit(self, x, px, py, tol_px):
        """FP10: the plan's waypoint symbols within *tol_px* -- the only way
        to tap a user or map waypoint, which no database layer draws."""
        if self._bridge is None or not self._bridge.available \
                or x.range_nm > self._max_nm:
            return []
        snap = self._snapshot
        if snap is None or not snap.loaded:
            return []
        out = []
        for s in snap.route.waypoints:
            if s.pt in fp_legs.NO_FIX_PTS:
                continue
            d = hit_distance(x, s.lat, s.lon, px, py, tol_px)
            if d is not None and s.id:
                wtype = s.type if s.type in WAYPOINT_TYPES else "fix"
                out.append((d, Waypoint(id=s.id, type=wtype, lat=s.lat, lon=s.lon)))
        return out

    @staticmethod
    def _draw_symbol(p, c, r, wtype, color):
        """Glyph by waypoint type, reusing the airports.py/navaids.py
        shape vocabulary (circle/hexagon/stippled-disc/triangle) but
        colored by route status (past/active/future) rather than navdata
        source, since this is showing plan status, not a navaid database."""
        pen = QPen(color)
        pen.setWidthF(max(1.2, r * 0.18))
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if wtype == "vor":
            hexa = QPolygonF([
                QPointF(c.x() + r * math.cos(math.radians(a)),
                        c.y() + r * math.sin(math.radians(a)))
                for a in range(0, 360, 60)])
            p.drawPolygon(hexa)
            p.setBrush(QBrush(color))
            p.drawEllipse(c, r * 0.14, r * 0.14)
        elif wtype == "ndb":
            for ring, npts in ((r * 0.55, 8), (r, 12)):
                for i in range(npts):
                    ang = 2 * math.pi * i / npts
                    p.drawEllipse(QPointF(c.x() + ring * math.cos(ang),
                                          c.y() + ring * math.sin(ang)),
                                  r * 0.07, r * 0.07)
            p.setBrush(QBrush(color))
            p.drawEllipse(c, r * 0.14, r * 0.14)
        elif wtype == "fix":
            p.drawPolygon(QPolygonF([
                QPointF(c.x(), c.y() - r),
                QPointF(c.x() + r * 0.87, c.y() + r * 0.5),
                QPointF(c.x() - r * 0.87, c.y() + r * 0.5)]))
        elif wtype == "user":
            p.setBrush(QBrush(color))
            p.drawPolygon(QPolygonF([
                QPointF(c.x(), c.y() - r), QPointF(c.x() + r, c.y()),
                QPointF(c.x(), c.y() + r), QPointF(c.x() - r, c.y())]))
        elif wtype == "map":
            p.setBrush(QBrush(color))
            p.drawRect(QRectF(c.x() - r * 0.8, c.y() - r * 0.8, r * 1.6, r * 1.6))
        else:  # airport / unknown
            p.drawEllipse(c, r, r)
