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

# The frame-liveness supervisor (CERT12d, AER-7482): the half of the freeze
# monitor that runs OUTSIDE pyEfis.
#
# pyEfis starts this file as its own child process (frame_monitor.py) and
# kicks it down a pipe from the GUI thread.  It is a process, not a thread,
# so nothing the GUI thread does can stop it: a GUI thread stuck in C code
# that holds the GIL (a Qt or GL call that never returns) would starve a
# Python thread in the same process, but not this.
#
# Standard library only, and it imports nothing from pyefis: it must start
# and run even when the package is half-broken.
#
# Protocol on stdin, one byte each:
#   k  kick: the GUI thread is alive
#   a  arm: from now on, TIMEOUT seconds without a kick kills pyEfis
#   d  disarm
# EOF on stdin means pyEfis has gone: the supervisor exits.
#
# On stdout it writes ``h`` twice a second, so pyEfis can tell a dead or
# stuck supervisor from a quiet one and show the cue (never pass for armed).
#
# The kill is SIGKILL to the one pyEfis process (``--pid``, checked to still
# be this process's parent).  Never the process group, never the host, never
# fix-gateway (Bill's ruling, safeguard 5).  systemd's Restart=always brings
# pyEfis back.  Before it kills, it appends the kill to the state file, so
# the next start can see two kills in 15 minutes and come up disarmed
# (safeguard 2).

import argparse
import json
import os
import select
import signal
import sys
import time

HEARTBEAT_S = 0.5
CHECK_S = 0.05
TOP_GAPS = 10


def boot_clock():
    """Seconds since boot, the same in every process of one boot."""
    try:
        return time.clock_gettime(time.CLOCK_BOOTTIME)
    except (AttributeError, OSError):
        return time.monotonic()


def boot_id():
    try:
        with open("/proc/sys/kernel/random/boot_id") as f:
            return f.read().strip()
    except OSError:
        return ""


def load_state(path):
    try:
        with open(path) as f:
            state = json.load(f)
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def save_state(path, state, sync=True):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f)
        f.flush()
        if sync:
            os.fsync(f.fileno())
    os.replace(tmp, path)


def record_kill(path, gap):
    """Append this kill to the persisted counter.  A different boot id is a
    power cycle: the old history is dropped.  Not fsynced: it is written
    just before the kill and must not delay it (an fsync can take hundreds
    of ms on an SD card).  The page cache outlives the killed process; only
    a power loss can drop the record, and a power cycle clears the guard
    anyway."""
    state = load_state(path)
    bid = boot_id()
    if state.get("boot_id") != bid:
        state = {"boot_id": bid, "kills": [], "latched": False}
    kills = [k for k in state.get("kills", []) if isinstance(k, (int, float))]
    kills.append(boot_clock())
    state["kills"] = kills
    state["last_gap_s"] = round(gap, 3)
    save_state(path, state, sync=False)


def save_stats(path, max_gap, over, top=()):
    """The margin record (safeguard 6): the longest gap between kicks, how
    many passed 0.5 s, and the largest few with the boot-clock time each
    ended, so a bench run can match them to what the display was doing."""
    if not path:
        return
    try:
        save_state(path, {"max_gap_s": round(max_gap, 3),
                          "gaps_over_0_5_s": over,
                          "top_gaps": [[round(g, 3), round(t, 1)]
                                       for g, t in top],
                          "at": boot_clock()}, sync=False)
    except OSError:
        pass


def log(msg):
    try:
        sys.stderr.write("pyefis frame supervisor: %s\n" % msg)
        sys.stderr.flush()
    except (OSError, ValueError):
        pass


def run(pid, timeout, state_path, stats_path=None, stdin=None, stdout=None,
        clock=time.monotonic, kill=os.kill, getppid=os.getppid):
    """The supervisor loop.  Returns an exit code; after a kill it returns
    once the kill is sent."""
    rfd = (stdin or sys.stdin).fileno()
    wfd = (stdout or sys.stdout).fileno()
    os.set_blocking(wfd, False)
    armed = False
    now = clock()
    last_kick = now
    last_beat = 0.0
    max_gap = 0.0
    over = 0
    top = []        # [(gap, boot-clock time)], largest first
    in_gap = False
    while True:
        now = clock()
        if now - last_beat >= HEARTBEAT_S:
            last_beat = now
            try:
                os.write(wfd, b"h")
            except BlockingIOError:
                pass        # pyEfis is not reading; a kick decides, not this
            except OSError:
                return 0    # pyEfis closed its end: it has gone
        r, _, _ = select.select([rfd], [], [], CHECK_S)
        if r:
            data = os.read(rfd, 4096)
            if not data:
                return 0    # EOF: pyEfis exited (or died some other way)
            now = clock()
            gap = now - last_kick
            if gap > max_gap:
                max_gap = gap
            if gap > 0.3 and (len(top) < TOP_GAPS or gap > top[-1][0]):
                top = sorted(top + [(gap, boot_clock())], reverse=True)
                top = top[:TOP_GAPS]
                save_stats(stats_path, max_gap, over, top)
            last_kick = now
            in_gap = False
            for b in data:
                if b == ord("a"):
                    armed = True
                    log("armed: %.1f s without a frame kills pyEfis" % timeout)
                elif b == ord("d"):
                    armed = False
                    log("disarmed")
            continue
        now = clock()       # after the wait, or every check is 50 ms late
        gap = now - last_kick
        if gap > 0.5 and not in_gap:
            in_gap = True
            over += 1
            save_stats(stats_path, max(max_gap, gap), over, top)
        if armed and gap >= timeout:
            if getppid() != pid:
                log("parent %d is gone; not killing" % pid)
                return 0
            log("no frame for %.2f s: killing pyEfis (pid %d) for a restart"
                % (gap, pid))
            try:
                record_kill(state_path, gap)
            except OSError as e:
                log("could not record the kill: %s" % e)
            kill(pid, signal.SIGKILL)
            return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pid", type=int, required=True)
    p.add_argument("--timeout", type=float, required=True)
    p.add_argument("--state", required=True)
    p.add_argument("--stats", default=None)
    a = p.parse_args(argv)
    # Ctrl-C at a terminal reaches the whole group; pyEfis decides when this
    # process goes (EOF on stdin), so a stray SIGINT must not end it early.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    return run(a.pid, a.timeout, a.state, a.stats)


if __name__ == "__main__":
    sys.exit(main())
