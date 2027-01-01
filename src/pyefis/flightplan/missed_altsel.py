#  SPDX-License-Identifier: GPL-2.0-or-later
"""Fly the missed sets ALT SEL to the missed approach altitude (GOMISS5,
billmallard/pyEfis#1158; docs/going_missed_spike.md section 5, option 2).

At the missed approach point the FPL page offers Fly the missed. Pressed, it
also sets ALT SEL to the highest altitude coded in the missed approach, and
says so with the value and where it came from (GM-5). It sets it only when
both hold at the press:

- the vertical mode is not a descent (:func:`descending`). On a VS-flown
  approach ALT SEL is the MDA, below the airplane; a fill during the descent
  would leave the VS law with nothing to capture ahead, and the descent would
  go on through the MDA with nothing said (GM-11, catastrophic, designed out);
- ALT SEL is not above the airplane (:data:`ABOVE_FT`). Above the airplane,
  the pilot has set the climb (ATC's altitude), and it is left alone (GM-4).

Otherwise ALT SEL is left as it is, and the page says why. Never before the
MAP: the page offers the press only while the engine reports the MAP's
suspend (``FPLSUSPMAP``).

The vertical mode is the guidance engine's ``APVERT``, and the rate it flies
in VS is ``VSSEL``: both are read, never worked out. Where the mode's
direction is not a setting (IAS, PIT, no mode), the airplane's ``VS`` says it.

Pure Python, no Qt.
"""

from __future__ import annotations

from dataclasses import dataclass

from pyefis.flightplan import vocab

#: ALT SEL more than this above the airplane is the pilot's, and the fill
#: leaves it alone (GM-4). Within it ALT SEL is the altitude the airplane is
#: at: the guidance engine's capture counts as done there (fix-gateway
#: guidance ``CAPTURE_DONE_FT``).
ABOVE_FT = 50.0
#: A vertical speed beyond this is a climb or a descent; within it, level
#: (fix-gateway guidance ``LEVEL_VS_FPM``).
LEVEL_FPM = 100.0
#: Modes that hold or stop at an altitude: never a descent.
LEVEL_MODES = frozenset({"ALT", "LVL"})
#: Modes that follow a descending path: always a descent.
PATH_MODES = frozenset({"GS", "GP", "VNAV"})
#: Modes that capture ALT SEL with no rate of their own (fix-gateway guidance
#: ``_capture`` from IAS): ALT SEL is the floor of their descent, so they
#: count as a climb only when the airplane is climbing.
CAPTURE_MODES = frozenset({"IAS", "PIT"})

FILL = "fill"
DESCENDING = "descending"
NOT_CLIMBING = "not_climbing"
ABOVE = "above"
NO_ALTITUDE = "no_altitude"
NO_VS = "no_vs"


@dataclass(frozen=True)
class MissedAltitude:
    """The missed approach altitude: ``alt_ft``, and the fix of the leg it is
    coded on (``""`` for a leg that ends at no fix)."""

    alt_ft: int
    fix: str = ""


def coded_altitudes(packed) -> list[int]:
    """Every altitude in a packed ``FPLfALT`` (``+4600`` is ``[4600]``,
    ``B2900,4000`` is ``[2900, 4000]``); ``[]`` for none or a form that does
    not read."""
    packed = (packed or "").strip().upper()
    if not packed or packed[0] not in vocab.ALT_PREFIXES:
        return []
    try:
        return [int(round(float(v))) for v in packed[1:].split(",")]
    except ValueError:
        return []


def missed_approach_altitude(legs) -> MissedAltitude | None:
    """The highest altitude coded on the missed approach's *legs*, and the
    fix it is coded at (the first, on a tie). None when none is coded.

    The highest, not the first: the first climb altitude (2,000 at KTRI RNAV
    09) ends its own leg, and loading it would level the airplane there and
    need another press for 4,600 (the spike's m1 flight)."""
    best = None
    for wp in legs:
        for alt in coded_altitudes(getattr(wp, "alt", "")):
            if best is None or alt > best.alt_ft:
                fix = "" if wp.pt in vocab.NO_FIX_PTS else (wp.id or "").strip().upper()
                best = MissedAltitude(alt, fix)
    return best


def descending(vert, vssel, vs) -> bool:
    """Whether the vertical mode is a descent, for the fill (GM-11).

    *vert* is ``APVERT``; *vssel* and *vs* are ``VSSEL`` and ``VS`` in fpm,
    None when not readable. ALT and LVL never are; a path mode always is; VS
    is a descent when its selected rate is (an unreadable rate counts as
    one). Any other mode, or none, is judged by the airplane: below
    ``-LEVEL_FPM``. With no reading it is not known (:func:`decide` then
    leaves ALT SEL alone)."""
    vert = (vert or "").strip().upper()
    if vert in LEVEL_MODES:
        return False
    if vert in PATH_MODES:
        return True
    if vert == "VS":
        return vssel is None or vssel < 0
    return vs is not None and vs < -LEVEL_FPM


def decide(target, altsel, alt, vert, vssel, vs) -> str:
    """What Fly the missed does to ALT SEL: :data:`FILL`, or why not.

    *target* is the :class:`MissedAltitude`; *altsel* and *alt* are
    ``ALTSEL`` and ``ALT`` in ft; *vert* is ``APVERT`` (``""`` with no
    autopilot on the bus); any of them None when not readable. An unreadable
    mode counts as one that captures ALT SEL: it fills only in a climb.
    Nothing coded, or no ALT SEL to read, is :data:`NO_ALTITUDE`, as is no
    reading of the airplane's altitude."""
    if target is None or altsel is None or alt is None:
        return NO_ALTITUDE
    mode = None if vert is None else vert.strip().upper()
    by_the_airplane = mode not in LEVEL_MODES | PATH_MODES | {"VS"}
    if by_the_airplane and vs is None:
        return NO_VS
    if descending(mode, vssel, vs):
        return DESCENDING
    if (mode is None or mode in CAPTURE_MODES) and vs < LEVEL_FPM:
        return NOT_CLIMBING
    if altsel > alt + ABOVE_FT:
        return ABOVE
    return FILL


def strip_words(turn, target) -> str:
    """The MAP strip's second line when the press will fill ALT SEL:
    ``Fly the missed: right turn, ALT SEL 4600`` (the spike's option 2).
    *turn* is ``R``, ``L``, ``""`` for a straight missed, or None when the
    missed names no fix."""
    parts = []
    if turn is not None:
        parts.append({"R": "right turn", "L": "left turn"}.get(turn, "straight ahead"))
    parts.append("ALT SEL %d" % target.alt_ft)
    return "Fly the missed: " + ", ".join(parts)


def message(decision, target, altsel) -> str:
    """The line the page shows after the press: the value and its source on
    a fill (GM-5), what was left and why otherwise. ``""`` when there is
    nothing to say."""
    if decision == FILL:
        where = f" at {target.fix}" if target.fix else ""
        return f"ALT SEL {target.alt_ft}: the missed approach altitude{where}"
    if target is None or altsel is None:
        return ""
    kept = "%d" % round(altsel)
    if decision == DESCENDING:
        return f"Descending: ALT SEL left at {kept}"
    if decision == NOT_CLIMBING:
        return f"Not climbing: ALT SEL left at {kept}"
    if decision == ABOVE:
        return f"ALT SEL left at {kept}: above the airplane"
    if decision == NO_ALTITUDE:
        return f"No altitude reading: ALT SEL left at {kept}"
    if decision == NO_VS:
        return f"No vertical speed: ALT SEL left at {kept}"
    return ""
