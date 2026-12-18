#  SPDX-License-Identifier: GPL-2.0-or-later
"""The autopilot state keys, read once per display (AFC1 contract).

fix-gateway ``database/autopilot.yaml`` and ``doc/autopilot_keys.md`` define
the keys. Every state and health key has a tol and the source rewrites it at
least once per tol, so a key that goes old means the source went quiet. A
display then shows "no autopilot data" and never the last value (brief
section 5.7, "stale is removed, not frozen").

:class:`APState` is the guarded subscription:

- Construction never raises. A gateway without ``autopilot.yaml`` (older than
  AFC1) logs a warning per missing key and leaves :attr:`available` False, so
  the host instrument still builds and draws nothing.
- :attr:`fresh` is True only while every key it reads is defined and none is
  old, bad or failed. One stale key blanks the whole reading: the keys
  describe one autopilot, and half of it is not a state.
- :attr:`seen_live` latches the first fresh reading. A key block in the
  default database exists whether or not an autopilot is installed, so "no
  data" is only worth showing once a source has been seen.

The disconnect's cause (``APDISCSRC``, APDISC1) is read beside the state
keys but is not one of them: a gateway older than APDISC1 lacks it, and that
must not blank the strip. :attr:`APState.disconnect_cause` reads an absent,
empty, stale or unknown cause as ``AUTO``, the alert that waits for an
acknowledge (fix-gateway ``doc/autopilot_keys.md``, the reader rule).

It only reads. Writing a request (one ``APCMD`` line, ``"<seq> VERB"``) is
:func:`send_request`, used by a display that offers one.
"""

import logging

from PyQt6.QtCore import QObject, pyqtSignal

import pyavtools.fix as fix

from pyefis.instruments import conditions

logger = logging.getLogger(__name__)

#: The state and health keys a mode annunciation reads (AFC1 section "State"
#: and "Health"). All have tol 2000 ms.
STATE_KEYS = ("APENG", "YDENG", "APLAT", "APLATARM", "APVERT", "APVERTARM",
              "APALTCAP", "APDISC")

#: Why the latched disconnect happened (fix-gateway APDISC1): ``PILOT`` or
#: ``AUTO``, ``""`` when none is latched. Optional, so not a state key.
CAUSE_KEY = "APDISCSRC"
#: The causes, as fix-gateway ``autopilot_names.DISC_SOURCES`` declares them.
CAUSE_PILOT = "PILOT"
CAUSE_AUTO = "AUTO"

#: The request key (pilot-written, tol 0): one ``"<seq> VERB"`` line per
#: request, as ``FPLCMD`` is (AFC9).
CMD_KEY = "APCMD"
#: Past this a request's seq wraps to 1.
SEQ_MAX = 2147483647


def mode_list(value):
    """An armed-mode list (``"GS,ALT"``) as names in the order given.
    Blanks and stray spaces are dropped; a non-string reads as empty."""
    if not isinstance(value, str):
        return []
    return [name.strip().upper() for name in value.split(",") if name.strip()]


def mode_name(value):
    """An active-mode key's value as a name, ``""`` for none."""
    return value.strip().upper() if isinstance(value, str) else ""


class APState(QObject):
    """The AFC1 state keys, subscribed once. ``changed`` fires on any value
    or quality change of any of them."""

    changed = pyqtSignal()

    def __init__(self, keys=STATE_KEYS, parent=None):
        super().__init__(parent)
        self.keys = tuple(keys)
        self._items = {}
        self.missing = []
        for key in self.keys:
            try:
                item = fix.db.get_item(key)
            except KeyError:
                self.missing.append(key)
                continue
            self._items[key] = item
            try:
                item.valueChanged[item.dtype].connect(self._emit)
            except (KeyError, TypeError):
                item.valueChanged[str].connect(self._emit)
            for sig in (item.oldChanged, item.badChanged, item.failChanged):
                sig.connect(self._emit)
        if self.missing:
            logger.warning("autopilot: FIX keys %s not defined by the "
                           "gateway (fix-gateway older than AFC1); no "
                           "autopilot annunciation", ",".join(self.missing))
        try:
            self._cause = fix.db.get_item(CAUSE_KEY)
        except KeyError:
            self._cause = None
            if not self.missing:
                logger.warning("autopilot: FIX key %s not defined by the "
                               "gateway (fix-gateway older than APDISC1); "
                               "every disconnect is shown as automatic",
                               CAUSE_KEY)
        else:
            conditions.connect_item(self._cause, self._emit)
        self.seen_live = False
        # APENG as of the last fresh reading: was the autopilot flying when
        # the source went quiet?
        self.last_engaged = False
        self._latch()

    def _latch(self):
        if self.fresh:
            self.seen_live = True
            self.last_engaged = bool(self.value("APENG"))

    def _emit(self, *_):
        self._latch()
        self.changed.emit()

    @property
    def available(self):
        return not self.missing

    @property
    def fresh(self):
        if not self.available:
            return False
        for item in self._items.values():
            if item.old or item.bad or item.fail:
                return False
        return True

    @property
    def stale_after_live(self):
        """The source was seen and has gone quiet: the "no autopilot data"
        state."""
        return self.available and self.seen_live and not self.fresh

    def value(self, key):
        item = self._items.get(key)
        return None if item is None else item.value

    # -- the reading, valid only while fresh --------------------------------
    @property
    def disconnected(self):
        """A disconnect alert holds: ``APDISC`` set on a fresh reading. The
        mode strip flashes on it and the disconnect tone sounds on it (CAS4),
        one rule for both."""
        return self.fresh and bool(self.value("APDISC"))

    @property
    def disconnect_cause(self):
        """Why the disconnect alert holds: :data:`CAUSE_PILOT` only when the
        source says so on a good ``APDISCSRC``; :data:`CAUSE_AUTO` for any
        other alert (absent key, ``""``, stale or an unknown name: when
        unsure, the alert that waits). None when no alert holds."""
        if not self.disconnected:
            return None
        item = self._cause
        if item is None or item.old or item.bad or item.fail:
            return CAUSE_AUTO
        value = item.value
        if isinstance(value, str) and value.strip().upper() == CAUSE_PILOT:
            return CAUSE_PILOT
        return CAUSE_AUTO

    @property
    def lateral(self):
        return mode_name(self.value("APLAT"))

    @property
    def lateral_armed(self):
        return mode_list(self.value("APLATARM"))

    @property
    def vertical(self):
        return mode_name(self.value("APVERT"))

    @property
    def vertical_armed(self):
        return mode_list(self.value("APVERTARM"))

    def vertical_active_is(self, mode):
        """Is ``mode`` the active vertical mode, on a fresh reading?"""
        return self.fresh and self.vertical == mode

    def vertical_reported(self, mode):
        """Is ``mode`` the active or an armed vertical mode, on a fresh
        reading?"""
        return self.fresh and (self.vertical == mode
                               or mode in self.vertical_armed)

    @property
    def capturing(self):
        """``APALTCAP`` on a fresh reading: capturing ``ALTSEL``."""
        return self.fresh and bool(self.value("APALTCAP"))


def request_line(current, command):
    """The ``APCMD`` line for ``command``: ``"<seq> VERB"``, its seq one past
    the seq of the line on the bus (``current``), wrapping to 1 past
    :data:`SEQ_MAX`. A line that does not parse counts as seq 0 (AFC9)."""
    try:
        seq = int(str(current or "").split()[0])
    except (IndexError, ValueError):
        seq = 0
    nxt = seq + 1
    return "%d %s" % (nxt if 0 < nxt <= SEQ_MAX else 1, command)


def send_request(command, item=None):
    """Write one request: one ``APCMD`` line, ``"<seq> VERB"`` (AFC9). The
    request and its seq land in one write, so another head's press cannot
    come between them, and the seq is taken from the line on the bus, so the
    source acts on a request from each head once. ``item`` is the ``APCMD``
    item when the caller holds it. It goes to the gateway with
    ``output_value()``; a local set alone never leaves pyEfis. Returns False,
    writing nothing, when the key is missing."""
    if item is None:
        try:
            item = fix.db.get_item(CMD_KEY)
        except KeyError:
            logger.warning("autopilot: %s not defined; request %s not sent",
                           CMD_KEY, command)
            return False
    item.bad = False
    item.fail = False
    item.value = request_line(item.value, command)
    item.output_value()
    return True
