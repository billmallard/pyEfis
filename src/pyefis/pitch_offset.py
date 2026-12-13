#  SPDX-License-Identifier: GPL-2.0-or-later
"""The AHRS pitch offset ``PITCHSET``, set from the system menu (BACKLOG
PSET2, pyEfis#761).

The offset trims the attitude for how the AHRS is mounted: the gateway's
``rpi_bno055`` adds it to the sensor pitch before it writes ``PITCH``. It is
an installation value, "configurable live in the aircraft, but rarely seen or
touched in any way" (Bill, 2026-12-06), so it lives one page down in the
system menu, never on a flight screen and never on a knob.

The gateway owns the bound and the persistence (PSET1, fix-gateway#316): the
key's range is -10 to +10 deg, it is held (``tol: 0``) and ``state_persist``
restores it at boot. This model adds the deliberate sequence on top:

* a pending value, stepped in ``STEP_DEG``, that writes nothing;
* ``confirm`` writes it once, and only when it is inside the bound, differs
  from what the gateway holds, and the key is usable;
* then it asks the gateway for the key and reports what the reply holds, so
  a clamp or a refused write shows; no reply within ``READBACK_TIMEOUT_S``
  is reported as such, never as success;
* ``discard`` drops a pending value: the menu calls it on close, on a tap
  outside, on its idle timeout and on Back.

A key the database does not have, one flagged bad or failed, or one holding
a value that is not a number, leaves the entry unavailable and nothing is
written: a write carries the item's flags, and a failed offset written back
would stop the AHRS applying it. A NaN arrives unflagged (pyavtools' bound
check lets it through), and stepping from one would raise inside a Qt slot
and abort the display (AER-8001). Like every FIX consumer here, construction
never raises.
"""

import logging
import math

import pyavtools.fix as fix
from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from pyefis.instruments.helpers.bugs import BugBinding

log = logging.getLogger(__name__)

KEY = "PITCHSET"
# Bill's bound (PSET1); the gateway's key has the same min and max.
LIMIT_DEG = 10.0
STEP_DEG = 0.1
READBACK_TIMEOUT_S = 2.0

# Where a confirm stands.
NONE = "none"            # nothing confirmed since the page opened
VERIFYING = "verifying"  # written; waiting for the gateway's reply
READ_BACK = "read_back"  # the gateway replied; readback holds its value
NO_REPLY = "no_reply"    # no reply in time: the write is unconfirmed


def _tenths(value):
    return round(float(value) * 10) / 10.0


class PitchOffset(QObject):
    """The pending value, the one write and the read-back for ``PITCHSET``.
    ``changed`` fires on any change the page shows."""

    changed = pyqtSignal()

    def __init__(self, readback_timeout_s=READBACK_TIMEOUT_S, parent=None):
        super().__init__(parent)
        self.item = None
        self.pending = None
        self.status = NONE
        self.readback = None       # (value, bad, fail) from the reply
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(int(readback_timeout_s * 1000))
        self.timer.timeout.connect(self._no_reply)
        try:
            # The shared one-key helper carries the flag subscriptions.
            self.binding = BugBinding(KEY, parent=self, warn=False)
            self.binding.qualityChanged.connect(self._on_flags)
            item = self.binding.item
            if item is None:
                log.warning("pitch offset: the database has no %s; the system "
                            "menu entry is unavailable", KEY)
            else:
                # Every write, not every change: the gateway's read-back
                # usually repeats the value this display just set.
                item.valueWrite[float].connect(self._on_write)
                self.item = item
        except Exception:
            log.error("pitch offset: could not subscribe to %s; the system "
                      "menu entry is unavailable", KEY, exc_info=True)
            self.item = None

    # --- what the page shows ---
    def available(self):
        item = self.item
        return (item is not None and not item.bad and not item.fail
                and math.isfinite(self.current()))

    def current(self):
        """What the gateway holds, as this display last heard it."""
        return None if self.item is None else float(self.item.value)

    def shown(self):
        """The value the page offers: the pending one, else the current."""
        return self.pending if self.pending is not None else self.current()

    def can_step(self, direction):
        """A step never moves the value further outside the bound; one
        toward zero is always allowed."""
        base = self.shown()
        if not self.available() or base is None:
            return False
        nxt = _tenths(base + direction * STEP_DEG)
        return abs(nxt) <= LIMIT_DEG or abs(nxt) < abs(base)

    def can_confirm(self):
        return (self.available() and self.pending is not None
                and abs(self.pending) <= LIMIT_DEG + 1e-9
                and self.pending != _tenths(self.current())
                and self.status != VERIFYING)

    # --- the sequence ---
    def step(self, direction):
        if not self.can_step(direction):
            return False
        self.pending = _tenths(self.shown() + direction * STEP_DEG)
        if self.status != VERIFYING:
            self.status = NONE
        self.changed.emit()
        return True

    def discard(self):
        if self.pending is not None:
            log.info("pitch offset: unconfirmed %+.1f deg discarded",
                     self.pending)
            self.pending = None
            self.changed.emit()

    def reset(self):
        """A fresh page: no pending value and no old confirm result."""
        self.pending = None
        if self.status != VERIFYING:
            self.status = NONE
            self.readback = None
        self.changed.emit()

    def confirm(self):
        """Write the pending value once and ask the gateway for it back.
        Returns True when it wrote."""
        if not self.can_confirm():
            return False
        value, was = self.pending, self.current()
        item = self.item
        self.pending = None
        item.value = value
        if not item.output:
            # An item configured as an output has already sent the change.
            item.output_value()
        log.info("pitch offset: %+.1f deg confirmed (was %+.1f); reading back",
                 value, was)
        self.status = VERIFYING
        self.readback = None
        fix.db.queue_out("@r{0}\n".format(KEY).encode())
        self.timer.start()
        self.changed.emit()
        return True

    # --- the gateway's side ---
    def _on_write(self, value):
        # Not the local write in confirm(): it runs before VERIFYING is set.
        if self.status == VERIFYING:
            self.timer.stop()
            item = self.item
            self.readback = (float(value), bool(item.bad), bool(item.fail))
            self.status = READ_BACK
            log.info("pitch offset: the gateway holds %+.1f deg%s", value,
                     " (flagged bad or failed)" if item.bad or item.fail else "")
        self.changed.emit()

    def _on_flags(self):
        self.changed.emit()

    def _no_reply(self):
        if self.status == VERIFYING:
            self.status = NO_REPLY
            log.warning("pitch offset: no reply from the gateway in %.1f s; "
                        "the offset is unconfirmed", self.timer.interval() / 1000)
            self.changed.emit()
