#  Copyright (c) 2026 Bill Mallard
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

"""FIX keys that are not in the database yet (KEYLATE1, pyEfis #877).

An instrument built while the gateway lacks one of its keys shows that key
failed (IFLAG5). The gateway can define the key later: it restarts with more
cylinders, a plugin is turned on, or it comes up after pyEfis on boot. The
FIX client then defines the item on its own thread, and pyavtools sends no
notice of it: ``Database`` is not a QObject.

So pyEfis closes that gap itself, as ``fix_watchdog`` does for a hung link.
A binding path that finds its key missing calls :func:`watch`. While any key
is pending, a GUI-thread timer retries ``fix.db.get_item(key, wait=False)``;
on success it logs the key once ("now defined") and hands the item to every
callback waiting on it, on the GUI thread.

Callbacks are held weakly (a bound method's object, not the method), so a
widget dropped with its screen is not kept alive by a key that never comes.
A watch made against one database object is dropped when ``fix.db`` is a
different one (tests make a fresh database each).

Only the two binding paths that own their connections use this:
:class:`~pyefis.instruments.helpers.bugs.BugBinding` and the gauge base's
``setDbkey``. A key that goes away later needs nothing here: pyavtools keeps
the item and the client marks every item failed on a disconnect, and nothing
clears a key the restarted gateway no longer defines.
"""

import logging
import weakref

from PyQt6.QtCore import QObject, QTimer

import pyavtools.fix as fix

logger = logging.getLogger(__name__)

#: How often the pending keys are retried, in milliseconds. A gateway that
#: restarts takes seconds to come back, so a key a second late is not seen.
POLL_INTERVAL_MS = 1000


class _Watch:
    """One callback waiting on one key, held weakly."""

    def __init__(self, callback):
        self._ref = weakref.WeakMethod(callback)

    def callback(self):
        return self._ref()


class PendingKeys(QObject):
    """The keys some instrument is waiting on, retried on a timer."""

    def __init__(self, interval_ms=POLL_INTERVAL_MS, parent=None):
        super().__init__(parent)
        self._db = None
        self._watches = {}   # key -> [_Watch]
        self._timer = QTimer(self)
        self._timer.setInterval(interval_ms)
        self._timer.timeout.connect(self.poll)

    def watch(self, key, callback):
        """Call ``callback(item)`` once, on the GUI thread, when ``key`` is
        defined. ``callback`` must be a bound method. Returns a token for
        :meth:`cancel`."""
        self._check_db()
        entry = _Watch(callback)
        self._watches.setdefault(key, []).append(entry)
        if not self._timer.isActive():
            self._timer.start()
        return (key, entry)

    def cancel(self, token):
        """Drop one watch; safe on a token already fired or cancelled."""
        if token is None:
            return
        key, entry = token
        watches = self._watches.get(key)
        if watches and entry in watches:
            watches.remove(entry)
            if not watches:
                del self._watches[key]
        self._stop_if_idle()

    def pending(self):
        """The keys still waited on."""
        self._check_db()
        return set(self._watches)

    def poll(self):
        """Bind every pending key the database now defines."""
        if not self._check_db():
            return
        for key in list(self._watches):
            try:
                item = fix.db.get_item(key, wait=False)
            except KeyError:
                continue
            watches = self._watches.pop(key, [])
            callbacks = [w.callback() for w in watches]
            callbacks = [c for c in callbacks if c is not None]
            logger.info("FIX key %s now defined; bound", key)
            for callback in callbacks:
                try:
                    callback(item)
                except RuntimeError:
                    # The widget's C++ side was deleted with its screen.
                    pass
        self._stop_if_idle()

    def _check_db(self):
        """Drop every watch made against another database; False when there
        is no database at all."""
        db = getattr(fix, "db", None)
        if db is not self._db:
            self._db = db
            self._watches = {}
        if db is None:
            self._watches = {}
        self._stop_if_idle()
        return db is not None

    def _stop_if_idle(self):
        if not self._watches and self._timer.isActive():
            self._timer.stop()


_pending = None


def pending_keys():
    """The one :class:`PendingKeys`, made on first use (on the GUI thread,
    since instruments are built there)."""
    global _pending
    if _pending is None:
        _pending = PendingKeys()
    return _pending


def watch(key, callback):
    """:meth:`PendingKeys.watch` on the shared set."""
    return pending_keys().watch(key, callback)


def cancel(token):
    """:meth:`PendingKeys.cancel` on the shared set."""
    if _pending is not None:
        _pending.cancel(token)
