#  SPDX-License-Identifier: GPL-2.0-or-later
"""The approach service level annunciation (VNAV3, billmallard/pyEfis#619),
one rule for every instrument that shows it (``nav_status``, the HSI).

The level is the flight plan engine's ``FPLAPRLVL`` (fix-gateway
``doc/vertical_guidance_keys.md``): ``LPV``, ``LP+V``, ``LP``, ``LNAV/VNAV``,
``LNAV+V``, ``LNAV``, or empty with no approach. It is the key's text, never
worked out from the procedure's name, minima or record. ``FPLAPR`` says
whether the approach is armed (1, the level the engine offers) or active
(2, the level it latched and holds). ``FPLVFLGC`` non-zero is the engine's
vertical flag on a held level (hold and flag, Bill 2026-12-15): the level
stays, flagged.

Each argument is the ``(value, old, bad, fail)`` of a key, or None for a key
the gateway does not define. ``color`` maps a state to its colour token; an
instrument with its own palette for these meanings (the ``nav_status`` chip)
maps the states itself.
"""

from PyQt6.QtGui import QColor

from pyefis.screens import color_tokens

#: FPLAPR (fix-gateway ``database/flightplan.yaml``): 1 armed, 2 active.
APR_ARMED = 1
APR_ACTIVE = 2

FAIL = "fail"         # FPLAPRLVL failed: the instrument's red XXX
STALE = "stale"       # a key is old or bad, or FPLAPR is neither 1 nor 2: grey
FLAGGED = "flagged"   # a vertical flag on the held level: caution colour
ACTIVE = "active"     # active, no flag: green
ARMED = "armed"       # armed, no flag: white


def _int(reading):
    if reading is None or reading[3] or reading[0] is None:
        return None
    try:
        return int(reading[0])
    except (TypeError, ValueError):
        return None


def level_state(level, apr, vflgc):
    """``(text, state, FPLAPR)`` for the annunciation, or None when there is
    no level to show (``FPLAPRLVL`` undefined or empty). ``text`` is None for
    the ``FAIL`` state."""
    if level is None:
        return None
    value, old, bad, fail = level
    if fail:
        return None, FAIL, _int(apr)
    text = value.strip() if isinstance(value, str) else ""
    if not text:
        return None
    phase = _int(apr)
    flag = _int(vflgc)
    if old or bad or (apr is not None and (apr[1] or apr[2])) \
            or phase not in (APR_ARMED, APR_ACTIVE):
        state = STALE
    elif flag:
        state = FLAGGED
    elif phase == APR_ACTIVE:
        state = ACTIVE
    else:
        state = ARMED
    return text, state, phase


#: The colour token of each state.
TOKENS = {FAIL: "state.warning", STALE: "ink.muted", FLAGGED: "state.caution",
          ACTIVE: "state.valid", ARMED: "ink.primary"}


def color(state):
    """The built-in colour of a state's token."""
    return QColor.fromString(color_tokens.default_value(TOKENS[state]))
