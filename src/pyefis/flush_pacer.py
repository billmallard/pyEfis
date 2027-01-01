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

# Main-window flush pacer (FLUSH1, pyEfis#992, AER-8908).
#
# FIX keys arrive one at a time.  Each readout or tape a key touches calls
# update(), and Qt flushes the window for it.  A window that holds the SVS's
# QOpenGLWidget composes and swaps the whole window on every flush, so the
# main window flushed about twice per SVS frame (DSP3j, docs/perf/dsp3j).
#
# The pacer holds the main window's flushes until the attitude indicator's
# frame clock ticks, so one flush carries the new attitude and every readout
# change made since the last one.  Widgets keep their own update() calls;
# only when the window flushes changes, not what it draws.
#
# Qt posts one UpdateRequest to the top-level window per batch of update()
# calls and posts no other until that one is handled, so holding it costs
# nothing: the pacer swallows it and posts its own when released.
#
# Released by, whichever comes first:
#   - the frame clock of a visible attitude indicator in the window
#     (tick(), every tick, whether or not the pose changed, so a parked
#     aircraft's readouts still flush at the clock's rate);
#   - that indicator hiding (a screen switch must not wait for a clock that
#     has stopped);
#   - MAX_HOLD_MS with no tick (a stalled or stopped clock).
# A window with no visible clock (a screen with no attitude indicator) is
# not paced at all.

import weakref

from PyQt6.QtCore import QCoreApplication, QEvent, QObject, QTimer, Qt

# The longest a change can wait for a frame clock tick.  At the clock's 30 Hz
# a tick is due within 33 ms; the Pi 5's GUI thread runs the clock at about
# 7 Hz with two displays (DSP3j), so this sits above that interval and below
# the 250 ms response floor.
MAX_HOLD_MS = 200


class FlushPacer(QObject):
    """Paces *window*'s flushes to the frame clocks that register with it."""

    def __init__(self, window):
        super().__init__(window)
        self._window = window
        self._clocks = weakref.WeakSet()
        self._held = False
        self._open = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self.release)
        window.installEventFilter(self)

    def register(self, clock):
        """*clock* is a widget whose frame clock will call tick()."""
        self._clocks.add(clock)

    def active(self):
        return any(c.isVisible() for c in list(self._clocks))

    def tick(self, clock):
        """A frame clock ticked: let the next flush through, or post the one
        being held."""
        self._clocks.add(clock)
        if self._held:
            self.release()
        else:
            self._open = True

    def release(self):
        """Flush now whatever is held."""
        self._timer.stop()
        if not self._held:
            return
        self._held = False
        self._open = True
        QCoreApplication.postEvent(self._window,
                                   QEvent(QEvent.Type.UpdateRequest))

    def eventFilter(self, obj, ev):
        if obj is not self._window or ev.type() != QEvent.Type.UpdateRequest:
            return False
        if self._open or not self.active():
            self._open = False
            return False
        if not self._held:
            self._held = True
            self._timer.start(MAX_HOLD_MS)
        return True


def for_widget(widget):
    """The pacer of *widget*'s top-level window, or None."""
    try:
        return getattr(widget.window(), "flush_pacer", None)
    except RuntimeError:
        return None
