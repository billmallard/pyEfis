#  SPDX-License-Identifier: GPL-2.0-or-later
"""X-Plane's flight plan taken into ours (FPLX6, AER-8025).

With fix-gateway's crossfill set both ways (``XFILL`` 2), an edit made on
X-Plane's navigator reaches the bus as the ``XFPL`` block: X-Plane's en-route
entries, each with its airway and X-Plane's position, and the procedures by
coded ident (fix-gateway ``doc/flightplan_keys.md``, "X-Plane's plan, for the
importer"; AeroCommons brief FPLX1, ``makerplane/briefs/xplane_fpl_sync.md``
sections 3.2, 5.5 and 7). This module rebuilds that plan from the panel's own
navdata, the way the pilot would on the FPL page: the waypoints and airways
first, then the departure, arrival and approach through the PROC page's
loader (``proc_load.assemble`` and ``proc_load.insert``). The FPL page
commits the result as any edit, so the engine checks it and every display
shows it.

What this module decides, so a reviewer can see each choice:

- **The whole plan, or none of it** (brief 5.5, guardrail 1). The first part
  that does not rebuild refuses the import with :class:`ImportRefused`, whose
  message names it, at most 32 characters, for ``XFAMSG``:
  ``XP FIX ABCDE NOT IN 2611``. Nothing is guessed and nothing is left out.
- **X-Plane's position settles an ident** with more than one place, within the
  push's limits: 0.5 nm for a fix or navaid, 1 nm for an airport (fix-gateway
  ``crossfill.FIX_TOL_NM``/``AIRPORT_TOL_NM``). The nearest place in reach
  wins, one of X-Plane's type first. An ident with no place in reach is
  refused, ``NOT IN`` when we have no such ident and ``.. NM OFF`` when ours is
  elsewhere.
- **A lat/lon entry** (``XFfTYPE`` 5) becomes a user waypoint at X-Plane's
  position, its ident cut to the slot's 6 characters and kept whole as the
  name, as a staged plan's is (``fixbridge.staged_to_plan``).
- **An airway** is loaded from the entry before its run of entries to the
  last of them, and must pass through exactly those fixes, in that order,
  each within 0.5 nm of X-Plane's (``XP AIRWAY V27 DIFFERS``). An airway we
  do not have is ``XP AIRWAY V27 NOT IN 2611``.
- **A procedure** is found by its coded ident at the first entry (a SID) or
  the last (a STAR, an approach), which must be an airport. Its transition is
  X-Plane's, its runway too where it needs one. An approach without a
  transition is flown from vectors, as X-Plane flies one. Our legs are our
  pack's, not X-Plane's: the two navigators each build a procedure from their
  own data, and fix-gateway compares them by name (brief 3.3).

Qt-free: nothing here may import PyQt6.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from pyefis.common import pack_reader

from . import geo
from . import model
from . import proc_load
from . import vocab

#: The push's tolerances (fix-gateway crossfill.py), the same for the way back.
FIX_TOL_NM = 0.5
AIRPORT_TOL_NM = 1.0

#: ``XFfTYPE`` (FPLfTYPE) to the waypoint type a place of ours should have.
TYPE_OF_WIRE = {1: "airport", 2: "vor", 3: "ndb", 4: "fix", 5: "user"}
USER = 5

#: XFAMSG is at most 32 characters, as XFMSG is.
MSG_MAX_LEN = 32
#: FPLfID holds 6 characters (fixbridge.ROUTE_ID_MAX_LEN).
ROUTE_ID_MAX_LEN = 6
#: The refusal for an X-Plane edit a commit on the glass has overtaken: the
#: glass wins (brief 3.2), and fix-gateway sends X-Plane the glass plan.
EDIT_LOST = "XP EDIT LOST"

_norm = vocab.norm


class ImportRefused(ValueError):
    """X-Plane's plan cannot be rebuilt whole from our navdata. ``str(exc)``
    is the reason, for ``XFAMSG``."""

    def __init__(self, message):
        super().__init__(str(message)[:MSG_MAX_LEN])


@dataclass(frozen=True)
class XfplEntry:
    """One en-route entry of the ``XFPL`` block: ``type`` is FPLfTYPE,
    ``via`` the airway it is reached by or ``""``."""
    id: str
    type: int
    via: str
    lat: float
    lon: float


@dataclass(frozen=True)
class XfplBlock:
    """The ``XFPL`` block as the importer reads it. ``header`` holds the
    .fms header's procedure names (``SID``, ``SIDTRANS``, ``DEPRWY``,
    ``STAR``, ``STARTRANS``, ``DESRWY``, ``APP``, ``APPTRANS``) as
    ``(name, value)`` pairs, the empty ones left out; ``base`` is the
    ``FPLSEQ`` X-Plane's edit was made against."""
    seq: int
    base: int
    cycle: str
    entries: tuple
    header: tuple

    def name(self, key):
        return dict(self.header).get(key, "")


def pack_cycle(path) -> str:
    """The AIRAC cycle a pack's ``pack_meta`` names, or ``""``."""
    if not path:
        return ""
    try:
        con = pack_reader.connect_ro(path)
        try:
            row = con.execute("SELECT value FROM pack_meta WHERE key = 'cycle'").fetchone()
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        return ""
    return str(row[0]) if row and row[0] else ""


def _tol(place):
    return AIRPORT_TOL_NM if place.type == "airport" else FIX_TOL_NM


def _place(index, entry, cycle):
    """Our place for *entry*: the nearest within reach, X-Plane's type first."""
    want = TYPE_OF_WIRE.get(entry.type)
    found = [(geo.distance_nm(entry.lat, entry.lon, w.lat, w.lon), w)
             for w in index.lookup(entry.id)]
    if not found:
        raise ImportRefused(f"XP FIX {entry.id} NOT IN {cycle}")
    near = [(d, w) for d, w in found if d <= _tol(w)]
    if not near:
        raise ImportRefused(f"XP FIX {entry.id} {min(d for d, _w in found):.1f}NM OFF")
    near.sort(key=lambda dw: (dw[1].type != want, dw[0]))
    w = near[0][1]
    return model.Waypoint(id=w.id, type=w.type, lat=w.lat, lon=w.lon, name=w.name or "")


def _user(entry):
    ident = entry.id[:ROUTE_ID_MAX_LEN]
    return model.Waypoint(id=ident, type="user", lat=entry.lat, lon=entry.lon,
                          name=entry.id if ident != entry.id else "")


def _airway(plan, airway, run, graph, cycle):
    """Load *airway* from the plan's last fix to the last entry of *run*,
    and check it passes through *run*'s fixes and no others."""
    if graph is None or not getattr(graph, "ready", False) or not graph.legs(airway):
        raise ImportRefused(f"XP AIRWAY {airway} NOT IN {cycle}")
    k, _j = plan.locate(plan.count - 1)
    entry_plain = plan.segments[k].kind == "waypoint"
    try:
        seg = plan.insert_airway(plan.count - 1, airway, run[-1].id, graph)
    except model.FlightPlanError as e:
        raise ImportRefused(f"XP AIRWAY {airway} DIFFERS") from e
    # A plain entry fix becomes the airway's first leg; one that ends
    # another segment stays there (model.FlightPlan.insert_airway).
    flown = seg.legs[1:] if entry_plain else seg.legs
    if [w.id for w in flown] != [e.id for e in run] or any(
            geo.distance_nm(w.lat, w.lon, e.lat, e.lon) > FIX_TOL_NM for w, e in zip(flown, run)):
        raise ImportRefused(f"XP AIRWAY {airway} DIFFERS")


def _procedure(plan, procedures, airport, page_kind, ident, transition, runway, cycle, kw):
    """Load the coded procedure *ident* of *page_kind* at *airport*."""
    label = {"departure": "SID", "arrival": "STAR", "approach": "APP"}[page_kind]
    if airport is None or airport.type != "airport":
        raise ImportRefused(f"XP {label} {ident} NO AIRPORT")
    proc = None
    if procedures is not None and getattr(procedures, "ready", False):
        proc = procedures.find(airport.id, proc_load.PACK_KIND[page_kind], ident)
    if proc is None:
        raise ImportRefused(f"XP {label} {ident} NOT IN {cycle}")
    choices = proc_load.transition_choices(procedures, proc)
    if transition:
        if transition not in choices:
            raise ImportRefused(f"XP {label} {ident}.{transition} NOT IN {cycle}")
    elif page_kind == "approach":
        transition = proc_load.VECTORS
    else:
        transition = proc_load.NO_TRANSITION
    rwy = None
    if proc_load.needs_runway(procedures, proc):
        rwy = proc_load.runway_label(runway) if runway else ""
        if rwy not in proc_load.runway_choices(procedures, proc):
            raise ImportRefused(f"XP {label} {ident} {rwy or 'NO RUNWAY'}")
    try:
        segments = proc_load.assemble(procedures, proc, transition, rwy, origin=airport, **kw)
        proc_load.insert(plan, page_kind, segments, airport.id)
    except (proc_load.ProcedureLoadError, model.FlightPlanError) as e:
        raise ImportRefused(f"XP {label} {ident} NOT BUILT") from e


def build(xfpl, index, graph=None, procedures=None, *, cycle="", magvar=0.0,
          hold_speed_kt=proc_load.HOLD_SPEED_KT, resolve_navaid=None) -> model.FlightPlan:
    """X-Plane's plan *xfpl* (an :class:`XfplBlock`) as a new
    ``model.FlightPlan``, rebuilt from *index* (``waypoints.WaypointIndex``),
    *graph* (``airways.AirwayGraph``) and *procedures*
    (``procedures.ProcedureIndex``). *cycle* is our navdata's AIRAC cycle,
    for the refusal's wording. *magvar*, *hold_speed_kt* and
    *resolve_navaid* are passed to ``proc_load.assemble``, as the PROC page
    passes them.

    Raises :class:`ImportRefused` naming the first part that does not
    rebuild; never returns part of a plan."""
    cycle = cycle or "OURS"
    entries = list(xfpl.entries)
    if not entries:
        raise ImportRefused("XP PLAN EMPTY")
    plan = model.FlightPlan(source="xplane")
    k = 0
    try:
        while k < len(entries):
            e = entries[k]
            if e.via and plan.count:
                run = [e]
                while k + 1 < len(entries) and entries[k + 1].via == e.via:
                    k += 1
                    run.append(entries[k])
                for r in run:
                    if r.type != USER:
                        _place(index, r, cycle)
                _airway(plan, e.via, run, graph, cycle)
            else:
                wp = _user(e) if e.type == USER else _place(index, e, cycle)
                plan.insert_after(plan.count - 1, wp)
            k += 1
        kw = {"magvar": magvar, "hold_speed_kt": hold_speed_kt, "resolve_navaid": resolve_navaid}
        first, last = plan.waypoints[0], plan.waypoints[-1]
        if xfpl.name("SID"):
            _procedure(plan, procedures, first, "departure", xfpl.name("SID"),
                       xfpl.name("SIDTRANS"), xfpl.name("DEPRWY"), cycle, kw)
        if xfpl.name("STAR"):
            _procedure(plan, procedures, last, "arrival", xfpl.name("STAR"),
                       xfpl.name("STARTRANS"), xfpl.name("DESRWY"), cycle, kw)
        if xfpl.name("APP"):
            _procedure(plan, procedures, last, "approach", xfpl.name("APP"),
                       xfpl.name("APPTRANS"), "", cycle, kw)
    except model.FlightPlanError as e:
        raise ImportRefused(str(e).upper()) from e
    plan.name = plan.default_name()
    return plan
