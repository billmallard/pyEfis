#  Copyright (c) 2026 MakerPlane
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.

# FIX value coalescing: once per frame, not once per message (FIXCOAL1,
# pyEfis#995, AER-9059).
#
# The pinned pyavtools client sets each item's value on its own thread, and
# every valueChanged it emits there reaches the GUI thread as one queued
# event per connected slot.  At a 50 Hz feed of 36 keys that is thousands of
# events a second, each a slot call and an update(), and the GUI thread spent
# its frames on them: the Beelink's SVS fell from 26 to 6/s (DSP3j,
# docs/perf/dsp3j).  A slot that only stores a value needs the latest one,
# once per frame.
#
# ``install`` replaces the client's handle_value in place.  For a float item
# it does what the library does (flags, then store, clamp, timestamp, output,
# valueWrite) except valueChanged: the item is marked pending, and ``drain``
# emits valueChanged on the GUI thread, once, with the latest value, for each
# pending item whose value differs from the one its slots last saw.  The
# slots then run as direct calls.
#
# Not coalesced, so nothing is lost or reordered:
#   - quality flags (annunciate/old/bad/fail) and aux data: their own signals,
#     emitted per message as before, so an alert shows on the next frame;
#   - valueWrite: per message as before (its slots count writes);
#   - bool, int and str items: button presses, counters and messages are
#     events, and two in one frame must both arrive;
#   - every write pyEfis makes itself (a knob, a menu, a tool): it goes
#     through DB_Item.value, which this leaves alone.
# The item's value and timestamp are set at once, so a reader of
# ``item.value`` and the link watchdog see every message.
#
# A slot that needs to know WHEN its value arrived asks ``value_time()``:
# the drain delivers up to a frame after the message, and a slot that takes
# the delivery for the arrival dates a position fix up to 33 ms late, a
# different amount each fix. At 65 kt that is the aircraft moved up to a
# metre along its track and back, every fix (pyEfis #1049).
#
# Drained, whichever comes first:
#   - each tick of a visible attitude indicator's frame clock, before it
#     samples the pose (``drain`` from AI._frame_tick), so a frame shows the
#     values that arrived before it;
#   - FALLBACK_MS after the last drain, for a screen or a window with no
#     ticking clock: a steady feed drains at 30 Hz, and a value that arrives
#     after a quiet spell drains at once.  While a clock has drained within
#     CLOCK_FRESH_MS the fallback waits for it instead, so a ticking screen
#     drains once a frame.
#
# The library cannot be changed (no fork; pyproject.toml pins
# makerplane/pyAvTools).  test_handle_value_matches_upstream pins this to the
# library's handle_value for every item it takes over, so a pyavtools bump
# that changes either path fails there.

import logging
import threading
import time
from datetime import datetime, timezone

from PyQt6.QtCore import QCoreApplication, QEvent, QObject, QTimer, Qt

import pyavtools.fix
import pyavtools.fix.client

log = logging.getLogger(__name__)

# One frame at the frame clock's 30 Hz: the fallback's drain interval, and the
# longest a value waits on a screen with no ticking clock.
FALLBACK_MS = 33
# A clock that drained this recently is ticking; the fallback leaves it to it.
# Above the 30 Hz interval, below the Pi 5's two-display 7 Hz one (DSP3j), so
# a clock that slow still gets fallback drains between its ticks.
CLOCK_FRESH_MS = 100

_WAKE = QEvent.Type(QEvent.registerEventType())

_upstream = None    # the library's handle_value, while installed
_patched = None     # the client class it was taken from
coalescer = None    # the running Coalescer, while installed


class Coalescer(QObject):
    """Holds float items the FIX client changed until the next drain."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lock = threading.Lock()
        self._pending = {}       # item -> the value its slots last saw
        self._arrived = {}       # item -> time.monotonic() of its latest change
        self._value_time = None  # the arrival of the value drain() is emitting
        self._scheduled = False  # a wake is posted or the fallback is armed
        self._clock_drained = None
        self._drained = None     # monotonic time of the last drain
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._fallback)

    def mark(self, item, seen):
        """*item* changed on the client thread; *seen* is its value before."""
        with self._lock:
            if item not in self._pending:
                self._pending[item] = seen
            self._arrived[item] = time.monotonic()
            if self._scheduled:
                return
            self._scheduled = True
        QCoreApplication.postEvent(self, QEvent(_WAKE))

    def event(self, ev):
        if ev.type() == _WAKE:
            if not self._timer.isActive():
                self._timer.start(self._until_due())
            return True
        return super().event(ev)

    def _until_due(self):
        """ms until FALLBACK_MS has passed since the last drain."""
        if self._drained is None:
            return 0
        since = (time.monotonic() - self._drained) * 1000.0
        return max(0, int(FALLBACK_MS - since))

    def _fallback(self):
        last = self._clock_drained
        if (last is not None
                and (time.monotonic() - last) * 1000.0 < CLOCK_FRESH_MS):
            self._timer.start(FALLBACK_MS)
            return
        with self._lock:
            self._scheduled = False
        self.drain()

    def drain(self, clock=False):
        """Emit valueChanged for every pending item, latest value only."""
        self._drained = time.monotonic()
        if clock:
            self._clock_drained = self._drained
        with self._lock:
            if not self._pending:
                return
            pending, self._pending = self._pending, {}
            arrived, self._arrived = self._arrived, {}
        for item, seen in pending.items():
            if item.dtype is not float:
                continue
            value = item._value
            if value != seen:
                self._value_time = arrived.get(item)
                try:
                    item.valueChanged[float].emit(value)
                finally:
                    self._value_time = None


def _flag(field, i):
    try:
        return field[i] == '1'
    except IndexError:
        return None


def _handle_value(self, d):
    c = coalescer
    if c is None:
        return _upstream(self, d)
    x = d.strip().split(';')
    if "." in x[0]:
        return _upstream(self, d)
    item = self.db.get_item(x[0], wait=False)
    if item.dtype is not float or len(x) < 2:
        return _upstream(self, d)
    # pyavtools ClientThread.handle_value and DB_Item.value's setter for a
    # float, with valueChanged left to the coalescer.
    flags = x[2] if len(x) > 2 else ""
    for i, name in enumerate(("annunciate", "old", "bad", "fail")):
        f = _flag(flags, i)
        if f is not None:
            setattr(item, name, f)
    if (str(item.value) != x[1]) and item.output:
        item.block_output = True
    last = item._value
    try:
        item._value = float(x[1])
    except ValueError:
        pyavtools.fix.log.error(
            "Bad value '" + str(x[1]) + "' given for " + item.description)
    try:
        if item._value < item._min: item._value = item._min
    except Exception:
        pass
    try:
        if item._value > item._max: item._value = item._max
    except Exception:
        pass
    item.timestamp = datetime.now(timezone.utc)
    if last != item._value:
        c.mark(item, last)
        if item.output:
            item.output_value()
    item.valueWrite[float].emit(item._value)


def install(parent=None, client_class=None):
    """Coalesce float value changes from the FIX client (*client_class*, by
    default the library's ClientThread).  Call on the GUI thread, after the
    screens are built.  Returns the Coalescer, or None when it could not
    start: never raises, and then every message goes straight through, as
    before."""
    global _upstream, _patched, coalescer
    if coalescer is not None:
        return coalescer
    try:
        c = Coalescer(parent)
        cls = client_class or pyavtools.fix.client.ClientThread
        _upstream = cls.handle_value
        cls.handle_value = _handle_value
        _patched = cls
    except Exception:
        log.error("FIX value coalescing failed to start; values go "
                  "straight through", exc_info=True)
        return None
    coalescer = c
    log.info("FIX value coalescing on: float values once per frame")
    return coalescer


def uninstall():
    """Restore the library's handle_value, after a last drain."""
    global _upstream, _patched, coalescer
    if coalescer is not None:
        c, coalescer = coalescer, None
        c.drain()
        c._timer.stop()
    if _patched is not None:
        _patched.handle_value = _upstream
        _patched = _upstream = None


def value_time():
    """For a valueChanged slot: the ``time.monotonic()`` at which the value
    it is being called with arrived from the gateway, or None when the slot
    was not called by a drain (coalescing off, a write pyEfis made itself,
    a test) and the value arrived now."""
    c = coalescer
    return c._value_time if c is not None else None


def drain():
    """A frame clock is about to sample: apply what is pending.  No-op when
    coalescing is off."""
    c = coalescer
    if c is not None:
        c.drain(clock=True)
