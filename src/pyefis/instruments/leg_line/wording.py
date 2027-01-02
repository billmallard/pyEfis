#  SPDX-License-Identifier: GPL-2.0-or-later
"""The leg line's words (GOMISS4, billmallard/pyEfis#1157): one row per path
terminator, in one grammar, from a slot's own coding.

    <course, or direct FIX> TO <what ends it>

A course is magnetic, three digits and a degree sign (``096°``); every
altitude carries ``FT``; ``RIGHT`` and ``LEFT`` are spelled out in the long
form and shortened to ``R`` and ``L`` in the short one, which the widget
uses only when the long one does not fit. The table is ``docs/leg_line_
widget_spec.md`` section 3; a row changed here changes there.

Pure: no Qt and no FIX database. The widget hands in the route the bus
carries (``fixbridge.RouteSlot``/``RouteSegment``) and the engine's own keys,
and nothing here works out what the engine is doing: the active slot is
``FPLACTLEG``, the turn being flown is ``FPLTURN``, the course past the MAP
is ``FPLCRS``, a heading leg being flown is ``FPLPHASE`` ``HEADING`` and one
that will not meet its course is ``FPLMSG``'s verdict. The slots are plan
data, worded.

A heading to join the next course (MISSHDG2, billmallard/pyEfis#1219): in a
missed approach a ``VI`` followed by a ``CF`` is one heading flown until the
course is met, so it is worded as one, ``RIGHT TURN HEADING 340°, THEN JOIN
094° TO BZM``, and the ``CF`` is not worded again after it. The fix-gateway
engine flies exactly that pair (``doc/flight_guidance.md`` 4.5.1).
"""

import re

from pyefis.common.heading import heading_text
from pyefis.flightplan import vocab

# FPLSTATE (Appendix A).
STATE_NONE, STATE_LEG, STATE_DIRECT, STATE_SUSP, STATE_OBS = 0, 1, 2, 3, 4

LONG, SHORT = "long", "short"
_TURN = {LONG: {"L": "LEFT", "R": "RIGHT"}, SHORT: {"L": "L", "R": "R"}}

THEN = "then"
MISSED = "MISSED:"
# FPLPHASE values read here.
PHASE_HEADING, PHASE_VECTORS = "HEADING", "VECTORS"
STRAIGHT_AHEAD = "STRAIGHT AHEAD"
LEG_SEP = " > "


def course(deg) -> str:
    """``096°``; north is ``360°``. None or a non-number reads ``---°``."""
    try:
        return heading_text(float(deg))
    except (TypeError, ValueError):
        return "---°"


def end_altitude(packed: str):
    """The altitude a leg ending on altitude ends at, in feet, from the
    packed ``FPLfALT``: ``+2000``, ``-2000`` and ``@2000`` are 2000, and
    ``B2900,4000`` is 2900, the lower bound, as the engine reads it
    (fix-gateway engine ``_parse_alt_constraint``). None for no altitude or
    a form the engine cannot read either."""
    packed = (packed or "").strip().upper()
    if not packed:
        return None
    sign, rest = packed[0], packed[1:]
    try:
        if sign in (vocab.ALT_AT_OR_ABOVE, vocab.ALT_AT_OR_BELOW, vocab.ALT_AT):
            return int(round(float(rest)))
        if sign == vocab.ALT_BETWEEN:
            return int(round(float(rest.split(",")[0])))
    except ValueError:
        return None
    return None


def feet(alt_ft) -> str:
    return "%d FT" % alt_ft


def _alt_words(slot) -> str:
    alt = end_altitude(slot.alt)
    return feet(alt) if alt is not None else "--- FT"


def _fix(slot) -> str:
    return (slot.id or "").strip().upper() or "____"


def _side(turn, form):
    return _TURN[form].get((turn or "").strip().upper())


# One row per path terminator the engine flies (fix-gateway PT_SUPPORTED;
# tests/flightplan/test_engine_enums.py holds the two together). Each takes
# the slot, the form, and the turn the DF is opened with (None: no turn).
def _to_fix(slot, form, turn):
    return "TO %s" % _fix(slot)


def _cf(slot, form, turn):
    return "%s TO %s" % (course(slot.crs), _fix(slot))


def _df(slot, form, turn):
    side = _side(turn, form)
    if side is None:
        return "DIRECT %s" % _fix(slot)
    return "%s TURN DIRECT %s" % (side, _fix(slot))


def _ca(slot, form, turn):
    return "%s TO %s" % (course(slot.crs), _alt_words(slot))


def _fa(slot, form, turn):
    return "%s FROM %s TO %s" % (course(slot.crs), _fix(slot), _alt_words(slot))


def _va(slot, form, turn):
    return "HDG %s TO %s" % (course(slot.crs), _alt_words(slot))


def _vm(slot, form, turn):
    return "HDG %s TO VECTORS" % course(slot.crs)


def _vi(slot, form, turn):
    return "HDG %s TO INTERCEPT" % course(slot.crs)


def _turn_lead(turn, form):
    side = _side(turn, form)
    return "%s TURN " % side if side else ""


def joins_next(route, slot_no):
    """True when slot *slot_no* (1-based) is a heading the engine flies to
    join the next course: a ``VI`` in the missed approach segment followed by
    a ``CF`` (fix-gateway MISSHDG1's "which legs"; a ``VA`` ends on its
    altitude, and is worded as its own row)."""
    if route is None or not 1 <= slot_no < len(route.waypoints):
        return False
    here, nxt = route.waypoints[slot_no - 1], route.waypoints[slot_no]
    return ((here.pt or "").strip().upper() == "VI"
            and (nxt.pt or "").strip().upper() == "CF"
            and segment_kind(route, slot_no) == "missed")


def join_words(slot, nxt, form=LONG, turn=None) -> str:
    """A heading to join the next course, in one: ``RIGHT TURN HEADING 340°,
    THEN JOIN 094° TO BZM`` (short: ``R TURN HDG 340°, JOIN 094° TO BZM``).
    *turn* is the turn to the heading: the engine's ``FPLTURN`` while it is
    flown, the slot's coded ``FPLfTURN`` for one still ahead."""
    if form == SHORT:
        return "%sHDG %s, JOIN %s TO %s" % (
            _turn_lead(turn, form), course(slot.crs), course(nxt.crs), _fix(nxt))
    return "%sHEADING %s, THEN JOIN %s TO %s" % (
        _turn_lead(turn, form), course(slot.crs), course(nxt.crs), _fix(nxt))


# The engine's verdict on a heading that will not meet its course (fix-gateway
# engine HDG_NO_INTERCEPT_MSG, "HDG 340 NO INTERCEPT BZM: PAST FIX"); the leg
# is then VECTORS. The reason in the pilot's words, long and short.
_NO_INTERCEPT = re.compile(r"^HDG (\d{1,3}) NO INTERCEPT (\S+): (.+)$")
_NO_INTERCEPT_WHY = {
    "PAST FIX": ("MEETS IT PAST %s", "PAST %s"),
    "DIVERGING": ("NOT CLOSING", "NOT CLOSING"),
    "TOO WIDE": ("INTERCEPT TOO WIDE", "TOO WIDE"),
    "WRONG TURN": ("WRONG WAY TO JOIN", "WRONG WAY"),
}


def no_intercept(msg, slot, nxt):
    """The engine's reason, when ``FPLMSG`` *msg* is its no-intercept verdict
    on this heading and this course's fix (a message left from another leg is
    not), else None."""
    m = _NO_INTERCEPT.match(str(msg or "").strip().upper())
    if m is None or m.group(2) != _fix(nxt):
        return None
    try:
        if abs(((float(m.group(1)) - float(slot.crs)) + 180.0) % 360.0 - 180.0) > 1.0:
            return None
    except (TypeError, ValueError):
        return None
    return m.group(3).strip()


def no_join_words(slot, nxt, why, form=LONG) -> str:
    """``HEADING 340° WILL NOT JOIN 094° TO BZM: MEETS IT PAST BZM``: the
    engine has said the heading will not meet the course, and the leg is
    vectors. A reason this display does not know is shown as it came."""
    long_why, short_why = _NO_INTERCEPT_WHY.get(why, (why, why))
    reason = (short_why if form == SHORT else long_why).replace("%s", _fix(nxt))
    if form == SHORT:
        return "HDG %s NO JOIN %s TO %s: %s" % (course(slot.crs), course(nxt.crs), _fix(nxt), reason)
    return "HEADING %s WILL NOT JOIN %s TO %s: %s" % (
        course(slot.crs), course(nxt.crs), _fix(nxt), reason)


def _fm(slot, form, turn):
    return "%s FROM %s TO VECTORS" % (course(slot.crs), _fix(slot))


def _arc(name):
    def words(slot, form, turn):
        side = _side(slot.turn, form)
        lead = "%s %s" % (side, name) if side else name
        return "%s TO %s" % (lead, _fix(slot))
    return words


def _turns(slot, form):
    side = _side(slot.turn, form)
    return ", %s TURNS" % side if side else ""


def _hm(slot, form, turn):
    return "HOLD AT %s%s" % (_fix(slot), _turns(slot, form))


def _hf(slot, form, turn):
    return "HOLD ONCE AT %s%s" % (_fix(slot), _turns(slot, form))


def _ha(slot, form, turn):
    return "HOLD AT %s TO %s%s" % (_fix(slot), _alt_words(slot), _turns(slot, form))


def _pi(slot, form, turn):
    # FPLfCRS is the course flown outbound on the 45 deg leg (the charted 106
    # of 106/286), and the turn is the 180 after it (PTURN2).
    side = _side(slot.turn, form)
    if form == SHORT:
        words = "PROC TURN %s, %s OUT" % (_fix(slot), course(slot.crs))
    else:
        words = "PROC TURN AT %s, %s OUTBOUND" % (_fix(slot), course(slot.crs))
    return "%s, THEN %s" % (words, side) if side else words


WORDING = {
    "IF": _to_fix, "TF": _to_fix, "CF": _cf, "DF": _df,
    "CA": _ca, "FA": _fa,
    "VA": _va, "VM": _vm, "VI": _vi, "FM": _fm,
    "RF": _arc("ARC"), "AF": _arc("DME ARC"),
    "HM": _hm, "HF": _hf, "HA": _ha, "PI": _pi,
}


def leg_words(slot, form=LONG, turn=None) -> str:
    """The words for one slot. *turn* is the turn a ``DF`` opens with: the
    engine's ``FPLTURN`` for the active leg, the slot's own coded
    ``FPLfTURN`` for a leg still ahead. A path terminator with no row (a
    newer engine's) is named as coded, never worded as another."""
    pt = (slot.pt or "TF").strip().upper()
    row = WORDING.get(pt)
    if row is None:
        fix = (slot.id or "").strip().upper()
        return "%s LEG TO %s" % (pt, fix) if fix else "%s LEG" % pt
    return row(slot, form, turn)


def missed_slots(route):
    """The slots of the route's missed approach segment, in order, as
    ``(slot number, slot)``; empty when there is none."""
    for seg in route.segments:
        if seg.kind == "missed":
            first, last = max(1, seg.first), min(seg.last, len(route.waypoints))
            return [(n, route.waypoints[n - 1]) for n in range(first, last + 1)]
    return []


def segment_kind(route, slot_no):
    for seg in route.segments:
        if seg.first <= slot_no <= seg.last:
            return seg.kind
    return None


def missed_altitude(route):
    """The missed approach altitude: the highest altitude coded in the
    missed segment (``docs/going_missed_spike.md`` option 2), or None."""
    alts = [end_altitude(s.alt) for _, s in missed_slots(route)]
    alts = [a for a in alts if a is not None]
    return max(alts) if alts else None


def missed_summary(route, form=LONG) -> str:
    """The missed approach in one line, read on final: ``MISSED: 096° TO
    2000 FT > RIGHT TURN DIRECT BOYVA > HOLD, 4600 FT``. A hold at the fix
    the leg before it ends at is ``HOLD`` alone: the fix was just named.
    The missed approach altitude closes it unless the last leg already
    ended on it. Empty with no missed segment."""
    legs = missed_slots(route)
    if not legs:
        return ""
    parts, said_alt, prev_fix, joined = [], None, None, False
    for n, slot in legs:
        pt = (slot.pt or "").strip().upper()
        fix = (slot.id or "").strip().upper()
        if joined:
            # The CF a heading joins: already worded with the heading.
            joined = False
        elif joins_next(route, n):
            parts.append(join_words(slot, route.waypoints[n], form, turn=slot.turn))
            joined = True
        elif pt == "HM" and fix and fix == prev_fix:
            parts.append("HOLD")
        else:
            parts.append(leg_words(slot, form, turn=slot.turn))
        ends_on_alt = pt in vocab.ALT_TERM_PTS or pt == "VA" or pt == "HA"
        said_alt = end_altitude(slot.alt) if ends_on_alt else None
        prev_fix = fix or None
    text = "%s %s" % (MISSED, LEG_SEP.join(parts))
    top = missed_altitude(route)
    if top is not None and top != said_alt:
        text += ", %s" % feet(top)
    return text


def _heading_line(route, engine, act, form, keys):
    """The line on a heading to join the next course (slot *act*, a ``VI``,
    then the ``CF`` it joins). What comes next is the leg after the ``CF``.

    - ``FPLPHASE`` ``HEADING``: the engine flies it; the turn word is its
      ``FPLTURN`` (``""`` once the turn to the heading is done).
    - ``FPLPHASE`` ``VECTORS`` and ``FPLMSG`` its no-intercept verdict on
      this heading: it will not meet the course, in words.
    - Otherwise (an older gateway, a pilot SUSP): the heading and the join,
      with no turn word, since the engine names none."""
    slot, nxt = route.waypoints[act - 1], route.waypoints[act]
    keys.append("FPLPHASE")
    phase = engine.get("FPLPHASE")
    now = None
    if phase == PHASE_HEADING:
        keys.append("FPLTURN")
        now = join_words(slot, nxt, form, turn=engine.get("FPLTURN"))
    elif phase == PHASE_VECTORS:
        why = no_intercept(engine.get("FPLMSG"), slot, nxt)
        if why is not None:
            keys.append("FPLMSG")
            now = no_join_words(slot, nxt, why, form)
    if now is None:
        now = join_words(slot, nxt, form)
    slots = [act, act + 1]
    count = len(route.waypoints)
    if act + 1 >= count:
        return Line(now, "", keys, slots)
    after = route.waypoints[act + 1]
    slots.append(act + 2)
    then = "%s %s" % (THEN, leg_words(after, form, turn=after.turn))
    top = missed_altitude(route)
    if top is not None:
        then += ", %s" % feet(top)
        slots += [n for n, _ in missed_slots(route) if n not in slots]
    return Line(now, then, keys, slots)


class Line:
    """What the leg line says, and what it was read from: the engine keys
    and the slot numbers its words came from, so the widget can grey it on
    exactly their flags (GOMISS1 hazard GM-1)."""

    def __init__(self, now="", then="", keys=(), slots=()):
        self.now, self.then = now, then
        self.keys, self.slots = tuple(keys), tuple(slots)

    def __iter__(self):
        return iter((self.now, self.then))

    def __repr__(self):
        return "Line(%r, %r)" % (self.now, self.then)


def line(route, engine, form=LONG) -> Line:
    """The leg line, or an empty one when there is nothing to say. *engine*
    maps engine key to value: ``FPLSTATE``, ``FPLACTLEG``, ``FPLSUSPMAP``,
    ``FPLCRS``, ``WPNAME``, ``FPLTURN``, ``FPLPHASE`` and ``FPLMSG`` (absent
    keys read as absent: no MAP wording, no turn word, no heading verdict).

    - ``now``: the leg being flown and what ends it.
    - ``then``: what comes next. On the approach, before the MAP, it is the
      missed approach in one line; in the missed, the next leg and the
      missed approach altitude.
    """
    keys = ["FPLSTATE"]
    state = engine.get("FPLSTATE")
    if state not in (STATE_LEG, STATE_DIRECT, STATE_SUSP, STATE_OBS):
        return Line(keys=keys)
    keys.append("FPLACTLEG")
    act = int(engine.get("FPLACTLEG") or 0)
    count = len(route.waypoints) if route is not None else 0
    in_plan = route is not None and 1 <= act <= count
    missed = [n for n, _ in missed_slots(route)] if route is not None else []

    if state == STATE_SUSP:
        keys.append("FPLSUSPMAP")
        if engine.get("FPLSUSPMAP") == 1:
            keys.append("FPLCRS")
            now = "%s %s" % (STRAIGHT_AHEAD, course(engine.get("FPLCRS")))
            then = missed_summary(route, form) if route is not None else ""
            return Line(now, then, keys, missed if then else ())

    if state == STATE_OBS:
        keys += ["FPLCRS", "WPNAME"]
        wp = (engine.get("WPNAME") or "").strip().upper() or "____"
        return Line("OBS %s TO %s" % (course(engine.get("FPLCRS")), wp), "", keys)

    slots = []
    if state == STATE_DIRECT:
        keys.append("WPNAME")
        wp = (engine.get("WPNAME") or "").strip().upper() or "____"
        now = "DIRECT %s" % wp
    elif in_plan:
        slot = route.waypoints[act - 1]
        slots.append(act)
        if joins_next(route, act):
            return _heading_line(route, engine, act, form, keys)
        pt = (slot.pt or "").strip().upper()
        if pt == "DF":
            keys.append("FPLTURN")
        turn = engine.get("FPLTURN")
        now = leg_words(slot, form, turn=turn)
        if pt == "VA":
            # The engine flies a VA in the missed, with its coded turn owed
            # on FPLTURN while FPLPHASE is HEADING (MISSHDG1).
            keys.append("FPLPHASE")
            if engine.get("FPLPHASE") == PHASE_HEADING:
                keys.append("FPLTURN")
                now = _turn_lead(turn, form) + now
    else:
        return Line(keys=keys)

    if not in_plan:
        return Line(now, "", keys, slots)
    kind = segment_kind(route, act)
    summary = missed_summary(route, form) if kind == "approach" else ""
    if summary:
        return Line(now, summary, keys, slots + missed)
    if act >= count:
        return Line(now, "", keys, slots)
    nxt = route.waypoints[act]
    slots.append(act + 1)
    if joins_next(route, act + 1):
        slots.append(act + 2)
        then = "%s %s" % (THEN, join_words(nxt, route.waypoints[act + 1], form, turn=nxt.turn))
    else:
        then = "%s %s" % (THEN, leg_words(nxt, form, turn=nxt.turn))
    if kind == "missed":
        top = missed_altitude(route)
        if top is not None:
            then += ", %s" % feet(top)
            slots += [n for n in missed if n not in slots]
    return Line(now, then, keys, slots)
