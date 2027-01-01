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

# FIX client reconnect: one sender per connection (AER-8672).
#
# On every (re)connect the pinned pyavtools ClientThread makes a new
# SendThread on the SAME send queue and queues ``@l``.  The gateway's answer
# to ``@l`` drives the re-definition of every item, and each definition
# re-sends ``@s`` (subscribe) and ``@r`` (read).  So the client does
# re-subscribe after a drop -- provided ``@l`` reaches the new socket.  Two
# ways it does not, both from the old sender outliving its connection:
#
#   * Reset (RST): recv() raises and the client reconnects without stopping
#     the old sender.  That thread is still blocked on the shared queue, so
#     it takes ``@l``, fails to send it on the dead socket, and exits.
#   * Orderly close (FIN) after the old sender already died on a write to
#     the closed socket: the client's stop() puts ``exit`` on the queue for a
#     thread that is gone.  The new sender sends what is ahead of it, reads
#     ``exit`` and quits before ``@l``.  This is the bench case: the gateway
#     drops a client that stopped reading with shutdown(SHUT_RDWR), and
#     pyEfis kept queuing writes and link pings meanwhile.
#
# Either way nothing is subscribed on the new link and the glass stays
# failed until restart.  pyEfis cannot fix the library (no fork;
# pyproject.toml pins makerplane/pyAvTools), so ``install`` swaps the
# client's SendThread constructor for one that, when a sender is built for
# a new connection, retires the previous sender on that queue and drops stale
# ``exit`` sentinels before ``@l`` is queued.
# The test_upstream_client_loses_reconnect_* tests pin the library's defect,
# so a pyavtools bump that fixes it says this override can go.

import logging
import threading

log = logging.getLogger(__name__)

EXIT = "exit"          # pyavtools SendThread's stop sentinel
RETIRE_TIMEOUT_S = 3.0  # the client's socket timeout is 1 s

_MARK = "_pyefis_retiring_sender"


def retiring_init(upstream_init):
    """Wrap pyavtools' ``SendThread.__init__`` so a new sender retires the
    previous sender on its queue.  The class is patched in place, not
    subclassed: upstream's ``super(SendThread, self)`` resolves the module
    global, which a subclass put there would recurse into."""

    def __init__(self, sock, queue):
        upstream_init(self, sock, queue)
        previous = getattr(queue, _MARK, None)
        setattr(queue, _MARK, self)
        if previous is not None:
            _retire(previous, queue)
        _drop_stale_exits(queue)

    setattr(__init__, _MARK, True)
    return __init__


def _retire(previous, queue):
    if previous.is_alive():
        # Head of the queue: the old sender is its only consumer until the
        # new one starts, so it takes this before anything meant for the
        # new socket.
        with queue.mutex:
            queue.queue.appendleft(EXIT)
            queue.unfinished_tasks += 1
            queue.not_empty.notify()
        previous.join(RETIRE_TIMEOUT_S)
        if previous.is_alive():
            log.error("FIX client: previous sender did not stop; a message "
                      "may be lost on the new connection")
        else:
            log.info("FIX client: retired the sender of the dropped connection")
    try:
        previous.sock.close()
    except Exception:
        pass


def _drop_stale_exits(queue):
    # Every exit on the queue now was meant for a sender that is gone: the
    # client only stops a sender right before it joins it, and the new one
    # has not started.
    with queue.mutex:
        kept = [m for m in queue.queue if not (isinstance(m, str) and m == EXIT)]
        dropped = len(queue.queue) - len(kept)
        if dropped:
            queue.queue.clear()
            queue.queue.extend(kept)
            queue.unfinished_tasks = max(0, queue.unfinished_tasks - dropped)
    if dropped:
        log.info("FIX client: dropped %d stale stop request(s) before "
                 "reconnecting", dropped)


def install(client_module=None):
    """Make ``client_module`` (default ``pyavtools.fix.client``) start each
    connection with a sender of its own.  Call before ``fix.initialize``.
    Idempotent; skips a client whose SendThread is not a thread (the test
    mock)."""
    if client_module is None:
        import pyavtools.fix.client as client_module
    sender = getattr(client_module, "SendThread", None)
    if not (isinstance(sender, type) and issubclass(sender, threading.Thread)):
        log.debug("FIX client SendThread is not a thread; reconnect fix "
                  "not installed")
        return
    if getattr(sender.__init__, _MARK, False):
        return
    sender.__init__ = retiring_init(sender.__init__)
