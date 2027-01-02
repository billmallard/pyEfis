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

# Frame-liveness (freeze) monitor (CERT12d, AER-7482).
#
# Every value on the PFD is drawn by one GUI thread.  If that thread hangs,
# the glass keeps the last frame with every flag still good, and the link
# watchdog (fix_watchdog.py) cannot help: it is a Qt timer on the same
# thread (FHA section 3.1.1, O8).
#
# This monitor moves the check off the GUI thread.  A timer on the GUI
# thread kicks a supervisor PROCESS (frame_supervisor.py) every 250 ms; the
# supervisor, once armed, kills pyEfis after TIMEOUT_S without a kick, and
# systemd restarts it.  A hung GUI thread cannot paint a flag, and under
# eglfs nothing else can paint over it, so the failed look is a dark screen
# followed by a restart (Bill, 2026-12-06: N = 3 s, kill and restart).
#
# Bill's safeguards, all part of the definition of done:
#   1. Startup grace: the monitor arms only after the first paint of a
#      widget in the main window (or, for a Qt Quick main window, its first
#      presented frame) and then GRACE_S of kicks with no gap of TIMEOUT_S or
#      more.  A stall during grace restarts the grace clock.
#   2. Crash-loop guard: the supervisor records every kill in a state file
#      that survives the restart.  LOOP_LIMIT kills in one boot and the
#      next start comes up disarmed, and stays disarmed (latched) until a
#      power cycle (new boot id) or a pilot re-arm (Bill, 2026-12-07: per
#      boot, not per 15 min, so a stall that recurs every 20 min cannot
#      blank the PFD again and again).
#   3. Disarmed is shown: whenever the monitor is off after grace (loop
#      guard, pilot, supervisor dead or stuck, not supervised) the window
#      carries a steady amber FREEZE MONITOR OFF cue.  It also shows during
#      the grace after a freeze restart (Bill, 2026-12-07), so a hang that
#      recurs inside that grace freezes with the cue on it.
#   4. Pilot override: the system menu disarms it at any time, grace
#      included, with the same cue, and re-arms it.
#   5. Narrow blast radius: SIGKILL to the pyEfis process only.
#   6. Margin: both halves measure the longest GUI-thread stall (the log
#      here, the stats file from the supervisor) for the bench.
#
# Without a supervisor to restart pyEfis a kill would only leave the screen
# dark, which is worse than a frozen one.  So ``FrameMonitor: auto`` (the
# default) arms only under systemd (INVOCATION_ID set); off it, the monitor
# is off and shows the cue.  Never raises into boot: a monitor that cannot
# start costs the monitor, and shows the cue.
#
# Qt Quick windows (QUICK4, AER-9718).  A Qt Quick window draws on its own
# render thread.  A render thread that stalls blocks the GUI thread at the
# window's next sync, so the kick stops as it would for a widget stall.  That
# holds for every Qt Quick window, not only the main one: all of them sync
# from the one GUI thread, so a second display's stalled render thread
# freezes the main window at its next frame and the monitor kills pyEfis.
# What the kick cannot see is a render thread that is alive but presents
# nothing (a frame skipped every time, a lost swap chain): the GUI thread
# runs on.  So each watched Qt Quick window must present (``frameSwapped``):
# a tick that finds no frame since the last one asks for one (``update()``,
# which forces a render pass even when nothing changed, so a still screen
# presents too), and while that request has gone PRESENT_S unanswered the
# kick is held back.  The supervisor then kills 3 s after the last kick,
# so at most PRESENT_S + KICK_S + TIMEOUT_S after the last frame presented.
# A window that is hidden or not exposed is not asked.  ``frameSwapped`` is
# received by a GUI-thread object (a queued connection): no Python runs on a
# render thread.  A Qt Quick main window is watched from the start and opens
# the arming gate (safeguard 1) with its first presented frame, and its cue
# is a Qt Quick item.

import logging
import os
import subprocess
import sys
import time

from PyQt6.QtCore import (QCoreApplication, QEvent, QObject, QTimer, QUrl,
                          pyqtSignal, pyqtSlot)
from PyQt6.QtWidgets import QWidget

from pyefis import fix_watchdog
from pyefis import frame_supervisor

log = logging.getLogger(__name__)

TIMEOUT_S = 3.0         # Bill, 2026-12-06
GRACE_S = 30.0          # safeguard 1
LOOP_LIMIT = 2          # safeguard 2: two kills per boot
KICK_S = 0.25
DEAD_AFTER_S = 3.0      # supervisor heartbeats missing this long: dead
PRESENT_S = 0.5         # a Qt Quick frame asked for and not presented: no kick

GRACE = "grace"
ARMED = "armed"
OFF = "off"

OFF_DISABLED = "disabled"            # FrameMonitor: false
OFF_NO_SUPERVISOR = "no-supervisor"  # auto, and not running under systemd
OFF_LOOP_GUARD = "loop-guard"        # two kills this boot
OFF_PILOT = "pilot"                  # disarmed from the system menu
OFF_DEAD = "monitor-dead"            # supervisor exited or stopped beating
OFF_START_FAILED = "start-failed"
OFF_STATE_UNWRITABLE = "state-unwritable"  # the loop guard could not record
# The pilot can arm from these; the others need a config change or systemd.
REARMABLE = (OFF_LOOP_GUARD, OFF_PILOT, OFF_DEAD)

# The wording and look are Bill's (safeguard 3); this is the proposal.
OFF_CUE_TEXT = "FREEZE MONITOR OFF"

SUPERVISOR_PATH = frame_supervisor.__file__


def default_state_path():
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(
        os.path.expanduser("~"), ".local", "state")
    return os.path.join(base, "pyefis", "frame_monitor.json")


def spawn_supervisor(pid, timeout, state_path, stats_path):
    """Start frame_supervisor.py as a child process.  ``-I``: it is
    standard-library only, so no PYTHONPATH or user site can break it."""
    cmd = [sys.executable, "-I", SUPERVISOR_PATH, "--pid", str(pid),
           "--timeout", repr(float(timeout)), "--state", state_path]
    if stats_path:
        cmd += ["--stats", stats_path]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            bufsize=0, close_fds=True)


def _close_pipes(proc):
    for f in (proc.stdin, proc.stdout):
        try:
            f.close()
        except Exception:
            pass


def is_quick_window(window):
    """True for a Qt Quick window (anything with a ``frameSwapped`` signal
    and a content item), never for a widget."""
    return (window is not None and not isinstance(window, QWidget)
            and hasattr(window, "frameSwapped")
            and hasattr(window, "contentItem"))


class _Presented(QObject):
    """Counts one Qt Quick window's presented frames.  It lives on the GUI
    thread, so the render thread's ``frameSwapped`` reaches it queued."""

    def __init__(self, window, parent):
        super().__init__(parent)
        self.window = window
        self.swaps = 0
        self.seen = 0
        self.asked = None       # when a frame was asked for and not yet seen
        self.late = False
        window.frameSwapped.connect(self.swapped)

    @pyqtSlot()
    def swapped(self):
        self.swaps += 1


_QUICK_CUE_QML = b"""
import QtQuick
Rectangle {
    property alias text: label.text
    property color amber
    property string family
    color: "#dc000000"
    radius: 3
    border.width: 2
    border.color: amber
    Text {
        id: label
        anchors.centerIn: parent
        color: parent.amber
        font.family: parent.family
        font.bold: true
        font.pixelSize: Math.max(12, Math.floor(parent.height * 0.6))
    }
}
"""


class QuickOffCue(QObject):
    """The FREEZE MONITOR OFF cue on a Qt Quick window: the widget cue's
    text, colour and place (fix_watchdog.cue_geometry), as a scene item
    above the window's content.  Drawn by Qt's own render thread."""

    def __init__(self, window, reason, text=OFF_CUE_TEXT, row=1,
                 font_family="DejaVu Sans Condensed"):
        super().__init__(window)
        from PyQt6.QtQml import QQmlComponent, QQmlEngine
        self.window = window
        self.reason = reason
        self.text = text
        self.row = row
        self._engine = QQmlEngine(self)
        self._component = QQmlComponent(self._engine)
        self._component.setData(_QUICK_CUE_QML, QUrl())
        item = self._component.create()
        if item is None:
            raise RuntimeError(self._component.errorString())
        self.item = item
        item.setProperty("text", text)
        item.setProperty("amber", fix_watchdog.OFF_CUE_COLOR)
        item.setProperty("family", font_family)
        item.setParentItem(window.contentItem())
        item.setZ(1e6)
        window.widthChanged.connect(self.fit_to_window)
        window.heightChanged.connect(self.fit_to_window)
        self.fit_to_window()

    def fit_to_window(self, *_):
        x, y, w, h = fix_watchdog.cue_geometry(
            self.window.width(), self.window.height(), self.text, self.row)
        for name, v in (("x", x), ("y", y), ("width", w), ("height", h)):
            self.item.setProperty(name, v)

    def setVisible(self, show):
        self.item.setVisible(bool(show))

    def isVisible(self):
        return self.item.isVisible()


class FrameMonitor(QObject):
    changed = pyqtSignal()

    def __init__(self, window, state_path, supervised=True,
                 timeout=TIMEOUT_S, grace=GRACE_S, kick_s=KICK_S,
                 loop_limit=LOOP_LIMIT,
                 dead_after=DEAD_AFTER_S, stats_path=None,
                 spawn=spawn_supervisor, clock=time.monotonic,
                 boot_id=frame_supervisor.boot_id, off_reason=None,
                 present_s=PRESENT_S, parent=None):
        super().__init__(parent)
        self.window = window
        self.state_path = state_path
        self.stats_path = stats_path
        self.supervised = supervised
        self.timeout = float(timeout)
        self.grace = float(grace)
        # Still in grace this long after the first kick (no first paint, or
        # stalls keeping the grace clock from running out): show the cue.
        self.grace_cue = 2 * self.grace
        self.loop_limit = int(loop_limit)
        self.dead_after = float(dead_after)
        self.present_s = float(present_s)
        self.spawn = spawn
        self.clock = clock
        self.boot_id = boot_id
        self.proc = None
        self.state = OFF if off_reason else GRACE
        self.off_reason = off_reason
        self.painted = window is None
        self.max_gap = 0.0
        self.max_present_wait = 0.0
        self.cue = None
        self._watched = []
        self._first_tick = None
        self._last_tick = None
        self._grace_start = None
        # The cue shows in grace after a pilot re-arm or a freeze restart.
        self._grace_used = False
        self._last_beat = None
        self._timer = QTimer(self)
        self._timer.setInterval(int(kick_s * 1000))
        self._timer.timeout.connect(self.tick)
        # The first paint is caught by an application-wide filter, removed
        # once it fires: under eglfs the top-level window itself never gets a
        # Paint event (its children cover it), only the widgets inside it do.
        # A Qt Quick main window paints no widget: its first presented frame
        # opens the gate instead (tick).
        self._app = None
        if is_quick_window(window):
            self.watch(window)
        elif window is not None and not self.painted:
            self._app = QCoreApplication.instance()
            if self._app is not None:
                self._app.installEventFilter(self)

    def watch(self, window):
        """Require ``window``, a Qt Quick window, to present its frames (see
        the header).  Call it for every Qt Quick window pyEfis shows."""
        if any(w.window is window for w in self._watched):
            return
        self._watched.append(_Presented(window, self))

    # --- lifecycle ---
    def start(self):
        if self.state == GRACE and not self._state_writable():
            self._go_off(OFF_STATE_UNWRITABLE)
        kills = self._kills_this_boot() if self.state == GRACE else 0
        if kills >= self.loop_limit:
            self._go_off(OFF_LOOP_GUARD)
        elif kills:
            self._grace_used = True
            log.warning("frame monitor: %d freeze restart(s) this boot; "
                        "showing %s until armed", kills, OFF_CUE_TEXT)
        if self.state != OFF or self.off_reason in REARMABLE:
            self._spawn()
        self._timer.start()
        self._update_cue()

    def stop(self):
        """Disarm and let the supervisor go: called on a normal exit, before
        the slow teardown that would otherwise read as a hang."""
        self._timer.stop()
        self._drop_paint_filter()
        self._send(b"d")
        proc, self.proc = self.proc, None
        if proc is not None:
            try:
                proc.stdin.close()
                proc.wait(timeout=1.0)
            except Exception:
                proc.kill()
            _close_pipes(proc)

    # --- the kick ---
    def eventFilter(self, obj, event):
        if (event.type() == QEvent.Type.Paint and isinstance(obj, QWidget)
                and (obj is self.window or self.window.isAncestorOf(obj))):
            self.painted = True
            self._drop_paint_filter()
        return False

    def _drop_paint_filter(self):
        if self._app is not None:
            self._app.removeEventFilter(self)
            self._app = None

    def tick(self):
        now = self.clock()
        if self._first_tick is None:
            self._first_tick = now
        gap = 0.0 if self._last_tick is None else now - self._last_tick
        self._last_tick = now
        if gap > self.max_gap:
            self.max_gap = gap
            if gap > 0.5:
                log.info("frame monitor: GUI thread stalled %.2f s "
                         "(longest so far)", gap)
        presenting = self._presenting(now)
        if self.proc is not None:
            self._check_supervisor(now)
            if presenting:
                self._send(b"k")
        if self.state == GRACE:
            self._grace_tick(now, gap >= self.timeout or not presenting)
        self._update_cue()

    def _presenting(self, now):
        """False while a watched Qt Quick window has left a frame asked for
        unpresented PRESENT_S or longer.  Never raises."""
        ok = True
        for w in list(self._watched):
            try:
                if w.swaps != w.seen:
                    w.seen = w.swaps
                    w.asked = None
                    w.late = False
                    if w.window is self.window:
                        self.painted = True
                    continue
                if not (w.window.isVisible() and w.window.isExposed()):
                    w.asked = None
                    continue
                if w.asked is None:
                    w.asked = now
                    w.window.update()
                    continue
            except RuntimeError:        # the window was deleted
                self._watched.remove(w)
                continue
            waited = now - w.asked
            if waited > self.max_present_wait:
                self.max_present_wait = waited
            if waited >= self.present_s:
                ok = False
                if not w.late:
                    w.late = True
                    log.warning("frame monitor: a Qt Quick window has "
                                "presented no frame for %.2f s", waited)
        return ok

    def _grace_tick(self, now, stalled):
        if not self.painted or self.proc is None:
            return
        if self._grace_start is None or stalled:
            self._grace_start = now
        if now - self._grace_start >= self.grace:
            self._send(b"a")
            if self.proc is not None:
                self.state = ARMED
                log.warning("frame monitor armed: %.1f s without a frame "
                            "kills pyEfis for a restart", self.timeout)
                self.changed.emit()

    # --- the supervisor ---
    def _spawn(self):
        if not self.supervised or self.spawn is None:
            return
        try:
            self.proc = self.spawn(os.getpid(), self.timeout, self.state_path,
                                   self.stats_path)
            os.set_blocking(self.proc.stdin.fileno(), False)
            os.set_blocking(self.proc.stdout.fileno(), False)
            self._last_beat = self.clock()
        except Exception:
            log.critical("frame monitor: supervisor failed to start",
                         exc_info=True)
            self.proc = None
            self._go_off(OFF_DEAD)

    def _check_supervisor(self, now):
        try:
            while True:
                data = os.read(self.proc.stdout.fileno(), 4096)
                if not data:
                    return self._supervisor_dead("closed its pipe")
                self._last_beat = now
        except BlockingIOError:
            pass
        except OSError:
            return self._supervisor_dead("pipe error")
        if self.proc.poll() is not None:
            return self._supervisor_dead(
                "exited with %s" % self.proc.returncode)
        if now - self._last_beat > self.dead_after:
            return self._supervisor_dead(
                "silent for %.1f s" % (now - self._last_beat))

    def _send(self, byte):
        if self.proc is None:
            return
        try:
            os.write(self.proc.stdin.fileno(), byte)
        except BlockingIOError:
            self._supervisor_dead("not reading its pipe")
        except (OSError, ValueError):
            self._supervisor_dead("pipe closed")

    def _supervisor_dead(self, why):
        log.critical("frame monitor: supervisor %s; the freeze monitor is "
                     "OFF", why)
        proc, self.proc = self.proc, None
        if proc is not None:
            if proc.poll() is None:
                proc.kill()     # a stuck supervisor must never fire later
            _close_pipes(proc)
        self._go_off(OFF_DEAD)

    def _go_off(self, reason):
        changed = self.state != OFF or self.off_reason != reason
        self.state = OFF
        self.off_reason = reason
        if changed:
            log.warning("frame monitor off (%s): showing %s",
                        reason, OFF_CUE_TEXT)
            self.changed.emit()

    # --- the loop guard ---
    def _state_writable(self):
        """Write the state file and read it back before arming.  The
        supervisor records each kill there just before it sends it; if that
        write fails it kills anyway, and the next start would find no
        history and re-arm, so the loop guard would fail open (Safety and
        Compliance R1 on #765: a read-only home or a full card).  A monitor
        whose guard cannot record stays off, with the cue."""
        try:
            state = frame_supervisor.load_state(self.state_path)
            if state.get("boot_id") != self.boot_id():
                state = {"boot_id": self.boot_id(), "kills": [],
                         "latched": False}
            frame_supervisor.save_state(self.state_path, state)
            if frame_supervisor.load_state(self.state_path) != state:
                raise OSError("read back differs")
            return True
        except Exception:
            log.critical("frame monitor: cannot write %s, so the loop guard "
                         "cannot record a kill; the freeze monitor is OFF",
                         self.state_path, exc_info=True)
            return False

    def _load_this_boot(self):
        """The state file's record for this boot, or None (a power cycle,
        or an unreadable file: no history).  Never raises."""
        try:
            state = frame_supervisor.load_state(self.state_path)
        except Exception:
            log.error("frame monitor: could not read %s", self.state_path,
                      exc_info=True)
            return None
        if not isinstance(state, dict) or state.get("boot_id") != self.boot_id():
            return None
        return state

    def _kills_this_boot(self):
        """Freeze kills recorded this boot; a latched record counts as the
        limit.  At LOOP_LIMIT the latch is written, so a later start stays
        off even if the kill list is lost."""
        state = self._load_this_boot()
        if state is None:
            return 0
        if state.get("latched"):
            log.error("frame monitor: latched off by the loop guard "
                      "earlier this boot")
            return self.loop_limit
        kills = [k for k in state.get("kills", [])
                 if isinstance(k, (int, float))]
        if len(kills) >= self.loop_limit:
            log.error("frame monitor: %d freeze restarts this boot; "
                      "coming up disarmed", len(kills))
            state["latched"] = True
            try:
                frame_supervisor.save_state(self.state_path, state)
            except Exception:
                log.error("frame monitor: could not latch %s",
                          self.state_path, exc_info=True)
        return len(kills)

    # --- the pilot ---
    def can_disarm(self):
        return self.state in (GRACE, ARMED)

    def can_arm(self):
        return self.state == OFF and self.off_reason in REARMABLE

    def disarm(self):
        """Pilot override (safeguard 4)."""
        if not self.can_disarm():
            return
        self._send(b"d")
        log.warning("frame monitor disarmed by the pilot")
        self._go_off(OFF_PILOT)
        self._update_cue()

    def arm(self):
        """A deliberate re-arm: clears the loop guard's latch, then runs the
        grace period again (the cue stays until it arms)."""
        if not self.can_arm():
            return
        try:
            frame_supervisor.save_state(self.state_path, {
                "boot_id": self.boot_id(), "kills": [], "latched": False})
        except Exception:
            log.error("frame monitor: could not clear %s", self.state_path,
                      exc_info=True)
        self.state = GRACE
        self.off_reason = None
        self._grace_start = None
        self._grace_used = True
        if self.proc is None:
            self._spawn()
        log.warning("frame monitor re-armed by the pilot; arming after "
                    "%.0f s of frames", self.grace)
        self.changed.emit()
        self._update_cue()

    # --- the cue ---
    def cue_visible(self):
        if self.state == OFF:
            return True
        if self.state == GRACE:
            if self._grace_used:
                return True
            return (self._first_tick is not None
                    and self.clock() - self._first_tick >= self.grace_cue)
        return False

    def _update_cue(self):
        if self.window is None:
            return
        show = self.cue_visible()
        try:
            if show and self.cue is None and is_quick_window(self.window):
                self.cue = QuickOffCue(self.window, self.off_reason,
                                       text=OFF_CUE_TEXT, row=1)
            elif show and self.cue is None:
                self.cue = fix_watchdog.LinkMonitorOffCue(
                    self.window, self.off_reason, text=OFF_CUE_TEXT, row=1)
            if self.cue is not None:
                self.cue.reason = self.off_reason
                self.cue.setVisible(show)
        except Exception:
            log.error("could not show the %s cue", OFF_CUE_TEXT, exc_info=True)


def start(window, config, state_path=None, environ=os.environ, **kw):
    """Start the freeze monitor from the ``main`` config section.

    ``FrameMonitor``: ``auto`` (default) arms under systemd only, ``true``
    arms under any supervisor, ``false`` turns it off (with the cue).
    ``FrameMonitorStateFile`` moves the loop guard's state file.
    Returns the monitor; never raises."""
    try:
        mode = config.get("FrameMonitor", "auto")
        path = state_path or config.get("FrameMonitorStateFile") \
            or default_state_path()
        stats = os.path.join(os.path.dirname(path), "frame_monitor_stats.json")
        reason = None
        if mode is False or str(mode).lower() in ("false", "off", "no"):
            reason = OFF_DISABLED
        elif str(mode).lower() == "auto" and not environ.get("INVOCATION_ID"):
            reason = OFF_NO_SUPERVISOR
        if reason:
            log.warning("frame monitor off (%s)", reason)
        mon = FrameMonitor(window, path, supervised=reason is None,
                           stats_path=stats, off_reason=reason, **kw)
        mon.start()
        return mon
    except Exception:
        log.critical("frame monitor failed to start", exc_info=True)
        try:
            mon = FrameMonitor(window, os.devnull, supervised=False,
                               spawn=None, off_reason=OFF_START_FAILED)
            mon._update_cue()
            return mon
        except Exception:
            log.critical("frame monitor cue failed too", exc_info=True)
            return None
