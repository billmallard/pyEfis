#  SPDX-License-Identifier: GPL-2.0-or-later
"""CERT12d (AER-7482): the frame-liveness (freeze) monitor.

A hung GUI thread leaves every PFD value frozen with its flags good, and the
link watchdog cannot see it because it runs on that thread.  The monitor's
check runs in a separate supervisor process, which kills pyEfis 3 s after the
last frame so systemd restarts it (Bill, 2026-12-06), behind six safeguards.

The process tests run tests/frame_monitor_victim.py: the real FrameMonitor
on a real Qt loop with the real supervisor, then block its GUI thread.  The
grace and loop-guard rules are also pinned on an injected clock."""

import json
import os
import signal
import subprocess
import sys
import tempfile
import time

import pytest
from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QWidget

import pyefis.system_menu as sm
from pyefis import fix_watchdog, frame_monitor, frame_supervisor

HERE = os.path.dirname(os.path.abspath(__file__))
VICTIM = os.path.join(HERE, "frame_monitor_victim.py")
SRC = os.path.join(os.path.dirname(HERE), "src")

# Process tests use short timings so the suite stays quick; the 3 s kill
# test uses Bill's real threshold.
FAST_TIMEOUT = 0.5
FAST_GRACE = 0.5
# Scheduling allowance on top of the 3 s threshold for the real-process kill
# test.  A loaded runner delays processes by a second or more (pyEfis#411),
# so that test proves the real supervisor kills a blocked GUI thread, never
# early; the exact moment (the first 50 ms check at or after 3 s from the
# last frame) is pinned on an injected clock in
# test_supervisor_fires_on_the_first_check_at_3_s.
KILL_SLACK_S = 1.0


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def victim(mode, state, timeout=FAST_TIMEOUT, grace=FAST_GRACE, *extra):
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [SRC] + [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p])
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    cmd = [sys.executable, VICTIM, mode, str(state), str(timeout), str(grace)]
    cmd += [str(e) for e in extra]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True, env=env)
    VICTIMS.append(p)
    return p


VICTIMS = []


def read_until(proc, prefix, limit_s=20.0):
    """The victim's first stdout line starting with ``prefix``, and the
    monotonic time it was read."""
    deadline = time.monotonic() + limit_s
    while time.monotonic() < deadline:
        line = proc.stdout.readline()
        if not line:
            break
        if line.startswith(prefix):
            return line.split(), time.monotonic()
    raise AssertionError("victim never printed %r" % prefix)


def finish(proc, limit_s=20.0):
    try:
        out, _ = proc.communicate(timeout=limit_s)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        raise
    return out


def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def wait_gone(pid, limit_s=5.0):
    deadline = time.monotonic() + limit_s
    while time.monotonic() < deadline:
        if not pid_alive(pid):
            return True
        time.sleep(0.02)
    return False


class FakeProc:
    """A supervisor on two pipes, for the injected-clock tests: the test
    writes its heartbeats and reads the bytes the monitor sends."""

    def __init__(self):
        r_in, w_in = os.pipe()       # monitor -> supervisor
        r_out, w_out = os.pipe()     # supervisor -> monitor
        self.stdin = os.fdopen(w_in, "wb", buffering=0)
        self.stdout = os.fdopen(r_out, "rb", buffering=0)
        self._sup_in = os.fdopen(r_in, "rb", buffering=0)
        self._sup_out = os.fdopen(w_out, "wb", buffering=0)
        os.set_blocking(r_in, False)
        self.returncode = None
        self.pid = -1
        self.killed = False

    def beat(self):
        self._sup_out.write(b"h")

    def received(self):
        try:
            return self._sup_in.read() or b""
        except BlockingIOError:
            return b""

    def poll(self):
        return self.returncode

    def kill(self):
        self.killed = True
        self.returncode = -9

    def wait(self, timeout=None):
        return self.returncode

    def close(self):
        for f in (self.stdin, self.stdout, self._sup_in, self._sup_out):
            f.close()


FAKES = []


@pytest.fixture(autouse=True)
def cleanup(monkeypatch):
    """Stop every monitor a test started before its fake pipes close: a
    live timer from one test must not tick into the next one's fds."""
    started = []
    real_start = frame_monitor.FrameMonitor.start

    def start(self):
        started.append(self)
        return real_start(self)
    monkeypatch.setattr(frame_monitor.FrameMonitor, "start", start)
    yield
    for mon in started:
        mon.stop()
    while VICTIMS:
        p = VICTIMS.pop()
        if p.poll() is None:
            p.kill()
            p.wait()
        p.stdout.close()
    while FAKES:
        FAKES.pop().close()


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def make(window=None, state_path=None, clock=None, boot="boot-a", **kw):
    procs = []
    if state_path is None:
        state_path = os.path.join(tempfile.mkdtemp(), "fm.json")

    def spawn(pid, timeout, state, stats):
        p = FakeProc()
        procs.append(p)
        FAKES.append(p)
        return p

    clock = clock or Clock()
    mon = frame_monitor.FrameMonitor(
        window, str(state_path), spawn=spawn, clock=clock,
        boot_id=lambda: boot, **kw)
    return mon, procs, clock


def run_ticks(mon, clock, procs, seconds, step=0.25):
    end = clock.t + seconds
    while clock.t < end:
        clock.t += step
        if mon.proc is not None:
            procs[-1].beat()
        mon.tick()


def amber_text_pixels(window, rect):
    img = window.grab(rect).toImage()
    amber = fix_watchdog.OFF_CUE_COLOR
    n = 0
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if (abs(c.red() - amber.red()) < 40
                    and abs(c.green() - amber.green()) < 40 and c.blue() < 60):
                n += 1
    return n


@pytest.fixture
def window(qtbot):
    w = QWidget()
    w.resize(800, 480)
    w.setStyleSheet("background: black;")
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    return w


def assert_cue_painted(window, mon):
    assert mon.cue is not None and mon.cue.isVisible()
    assert mon.cue.text == frame_monitor.OFF_CUE_TEXT
    window.repaint()
    # Inset past the border: an empty box must fail (AER-5983 lesson).
    assert amber_text_pixels(window, mon.cue.geometry().adjusted(5, 5, -5, -5)) > 100


# ---------------------------------------------------------------------------
# Bill's definition-of-done tests, against the real supervisor process
# ---------------------------------------------------------------------------

def test_blocked_gui_thread_after_arming_is_killed_within_3_s(tmp_path):
    """Block the GUI thread once armed: the supervisor kills pyEfis no later
    than 3 s after its last frame, with SIGKILL, and records the kill."""
    state = tmp_path / "fm.json"
    p = victim("hang-after-arm", state, frame_monitor.TIMEOUT_S, FAST_GRACE)
    (_, mono), _ = read_until(p, "BLOCK")
    block_at = float(mono)
    rc = p.wait(timeout=15)
    killed_at = time.monotonic()
    assert rc == -signal.SIGKILL
    elapsed = killed_at - block_at
    assert elapsed <= frame_monitor.TIMEOUT_S + KILL_SLACK_S, elapsed
    # Never early: the last kick came at most one kick period before the block.
    assert elapsed >= frame_monitor.TIMEOUT_S - frame_monitor.KICK_S - 0.05
    saved = json.loads(state.read_text())
    assert len(saved["kills"]) == 1
    assert saved["boot_id"] == frame_supervisor.boot_id()
    assert saved["last_gap_s"] >= frame_monitor.TIMEOUT_S


def test_supervisor_fires_on_the_first_check_at_3_s(tmp_path):
    """Kicks every 0.25 s, then none: the kill comes on the first check at
    or after 3.0 s from the last kick, not before, and not a check later."""
    r, w = os.pipe()
    out_r, out_w = os.pipe()
    t = [0.0]
    kicks = [0.25 * i for i in range(1, 9)]     # last kick at 2.0 s
    fired = []

    def clock():
        return t[0]

    real_select = frame_supervisor.select.select

    def fake_select(rl, wl, xl, timeout):
        # Deliver each kick when the clock reaches it; else advance 50 ms.
        if kicks and t[0] >= kicks[0]:
            kicks.pop(0)
            os.write(w, b"a" if not fired and len(kicks) == 7 else b"k")
            return real_select(rl, wl, xl, 0)
        t[0] = round(t[0] + frame_supervisor.CHECK_S, 6)
        return [], [], []

    def kill(pid, sig):
        fired.append(t[0])

    frame_supervisor.select.select = fake_select
    try:
        with os.fdopen(r, "rb", buffering=0) as rf, \
                os.fdopen(out_w, "wb", buffering=0) as wf:
            frame_supervisor.run(4242, 3.0, str(tmp_path / "s.json"), None,
                                 stdin=rf, stdout=wf, clock=clock, kill=kill,
                                 getppid=lambda: 4242)
    finally:
        frame_supervisor.select.select = real_select
        os.close(w)
        os.close(out_r)
    assert fired == [pytest.approx(5.0)]


def test_startup_stall_inside_the_grace_period_does_not_trip(tmp_path):
    """A stall four times the threshold, one second in: no kill, and the
    stall restarted the grace clock, so the monitor is not armed yet."""
    state = tmp_path / "fm.json"
    p = victim("stall-in-grace", state, FAST_TIMEOUT, 3.0, 4 * FAST_TIMEOUT)
    out = finish(p)
    assert p.returncode == 0, out
    assert "STATE grace None" in out
    assert json.loads(state.read_text())["kills"] == []    # never killed


def test_stop_disarms_before_teardown(tmp_path):
    """A normal exit disarms first, so a slow teardown is not a hang."""
    state = tmp_path / "fm.json"
    p = victim("stop-then-wait", state)
    out = finish(p)
    assert p.returncode == 0, out
    assert json.loads(state.read_text())["kills"] == []    # never killed


def test_two_hangs_in_one_boot_come_up_disarmed_with_the_cue(tmp_path):
    """Two real freeze kills, recorded by the real supervisor: the third
    start comes up disarmed (loop guard), and stays latched."""
    state = tmp_path / "fm.json"
    for _ in range(2):
        p = victim("hang-after-arm", state)
        read_until(p, "BLOCK")
        assert p.wait(timeout=15) == -signal.SIGKILL
    assert len(json.loads(state.read_text())["kills"]) == 2
    out = finish(victim("report", state))
    assert "STATE off loop-guard" in out
    assert json.loads(state.read_text())["latched"] is True
    # A hang now is not killed: the monitor never arms.
    p = victim("stall-in-grace", state, FAST_TIMEOUT, FAST_GRACE, 2.0)
    assert finish(p) and p.returncode == 0


def test_loop_guard_cue_is_shown(window, tmp_path):
    state = tmp_path / "fm.json"
    state.write_text(json.dumps(
        {"boot_id": "boot-a", "kills": [4900.0, 4990.0], "latched": False}))
    mon, procs, clock = make(window, state)
    mon.start()
    assert mon.state == frame_monitor.OFF
    assert mon.off_reason == frame_monitor.OFF_LOOP_GUARD
    assert_cue_painted(window, mon)
    assert mon.can_arm() and not mon.can_disarm()
    # Kicked for a long time: still never armed.
    run_ticks(mon, clock, procs, 120)
    assert mon.state == frame_monitor.OFF
    assert b"a" not in procs[-1].received()


def test_kill_leaves_fix_gateway_running(tmp_path):
    """A stand-in fix-gateway in the same session and process group as
    pyEfis outlives the freeze kill."""
    gateway = subprocess.Popen([sys.executable, "-c",
                                "import time; time.sleep(60)"])
    try:
        p = victim("hang-after-arm", tmp_path / "fm.json")
        (_, pid, sup_pid), _ = read_until(p, "PID")
        read_until(p, "BLOCK")
        assert p.wait(timeout=15) == -signal.SIGKILL
        assert gateway.poll() is None
        assert pid_alive(gateway.pid)
        # The supervisor goes too, once it has fired.
        assert wait_gone(int(sup_pid))
    finally:
        gateway.kill()
        gateway.wait()


def test_supervisor_kills_its_parent_only(tmp_path):
    """The kill is SIGKILL to the one pid, once; nothing else is signalled."""
    calls = []
    r, w = os.pipe()
    out_r, out_w = os.pipe()
    os.write(w, b"a")
    clock = Clock(0.0)

    def tick_clock():
        clock.t += 0.05
        return clock.t

    with os.fdopen(r, "rb", buffering=0) as rf, \
            os.fdopen(out_w, "wb", buffering=0) as wf:
        frame_supervisor.run(4242, 3.0, str(tmp_path / "s.json"), None,
                             stdin=rf, stdout=wf, clock=tick_clock,
                             kill=lambda pid, sig: calls.append((pid, sig)),
                             getppid=lambda: 4242)
    os.close(w)
    os.close(out_r)
    assert calls == [(4242, signal.SIGKILL)]
    with open(frame_supervisor.__file__) as f:
        src = f.read()
    for forbidden in ("killpg", "reboot", "systemctl", "shutdown"):
        assert forbidden + "(" not in src and '"' + forbidden not in src


def test_supervisor_never_kills_a_reparented_pid(tmp_path):
    calls = []
    r, w = os.pipe()
    out_r, out_w = os.pipe()
    os.write(w, b"a")
    clock = Clock(0.0)

    def tick_clock():
        clock.t += 0.05
        return clock.t

    with os.fdopen(r, "rb", buffering=0) as rf, \
            os.fdopen(out_w, "wb", buffering=0) as wf:
        frame_supervisor.run(4242, 3.0, str(tmp_path / "s.json"), None,
                             stdin=rf, stdout=wf, clock=tick_clock,
                             kill=lambda pid, sig: calls.append((pid, sig)),
                             getppid=lambda: 1)
    os.close(w)
    os.close(out_r)
    assert calls == []


# ---------------------------------------------------------------------------
# the pilot override
# ---------------------------------------------------------------------------

def test_override_disarms_during_grace_and_shows_the_cue(window, qtbot):
    mon, procs, clock = make(window)
    mon.painted = True
    mon.start()
    run_ticks(mon, clock, procs, 5)
    assert mon.state == frame_monitor.GRACE
    assert mon.cue is None or not mon.cue.isVisible()
    window.frameMonitor = mon
    menu = sm.SystemMenu(window, [], px_per_mm=6.0)
    menu.open_menu()
    assert sm.SystemMenu.FREEZE_DISARM in menu.buttons
    qtbot.mouseClick(menu.buttons[sm.SystemMenu.FREEZE_DISARM],
                     Qt.MouseButton.LeftButton)
    assert mon.state == frame_monitor.OFF
    assert mon.off_reason == frame_monitor.OFF_PILOT
    assert procs[-1].received().endswith(b"d")
    assert_cue_painted(window, mon)
    # Grace running out later does not arm it.
    run_ticks(mon, clock, procs, 60)
    assert mon.state == frame_monitor.OFF
    assert b"a" not in procs[-1].received()


def test_override_disarms_when_armed_and_rearm_runs_grace_again(window, qtbot):
    mon, procs, clock = make(window)
    mon.painted = True
    mon.start()
    run_ticks(mon, clock, procs, frame_monitor.GRACE_S + 1)
    assert mon.state == frame_monitor.ARMED
    window.frameMonitor = mon
    menu = sm.SystemMenu(window, [], px_per_mm=6.0)
    menu.open_menu()
    qtbot.mouseClick(menu.buttons[sm.SystemMenu.FREEZE_DISARM],
                     Qt.MouseButton.LeftButton)
    assert mon.off_reason == frame_monitor.OFF_PILOT
    assert_cue_painted(window, mon)
    menu.open_menu()
    assert sm.SystemMenu.FREEZE_ARM in menu.buttons
    qtbot.mouseClick(menu.buttons[sm.SystemMenu.FREEZE_ARM],
                     Qt.MouseButton.LeftButton)
    assert mon.state == frame_monitor.GRACE
    assert mon.cue.isVisible()      # shown until it is armed again
    run_ticks(mon, clock, procs, frame_monitor.GRACE_S + 1)
    assert mon.state == frame_monitor.ARMED
    assert not mon.cue.isVisible()


def test_rearm_clears_the_loop_guard_latch(window, tmp_path):
    state = tmp_path / "fm.json"
    state.write_text(json.dumps(
        {"boot_id": "boot-a", "kills": [], "latched": True}))
    mon, procs, clock = make(window, state)
    mon.start()
    assert mon.off_reason == frame_monitor.OFF_LOOP_GUARD
    mon.arm()
    saved = json.loads(state.read_text())
    assert saved["latched"] is False and saved["kills"] == []
    mon.painted = True
    run_ticks(mon, clock, procs, frame_monitor.GRACE_S + 1)
    assert mon.state == frame_monitor.ARMED


# ---------------------------------------------------------------------------
# a dead or stuck supervisor shows the cue, never passes for armed
# ---------------------------------------------------------------------------

def test_dead_supervisor_shows_the_cue_and_is_never_armed(window, tmp_path):
    mon = frame_monitor.FrameMonitor(window, str(tmp_path / "fm.json"),
                                     timeout=FAST_TIMEOUT)
    mon.painted = True
    mon.start()
    try:
        assert mon.proc is not None
        sup = mon.proc.pid
        os.kill(sup, signal.SIGKILL)
        assert wait_gone(sup) or mon.proc.poll() is not None
        mon.proc.wait(timeout=5)
        mon.tick()
        assert mon.state == frame_monitor.OFF
        assert mon.off_reason == frame_monitor.OFF_DEAD
        assert not mon.can_disarm()
        assert_cue_painted(window, mon)
    finally:
        mon.stop()


def test_dead_supervisor_after_arming_shows_the_cue(window):
    mon, procs, clock = make(window)
    mon.painted = True
    mon.start()
    run_ticks(mon, clock, procs, frame_monitor.GRACE_S + 1)
    assert mon.state == frame_monitor.ARMED
    procs[-1].returncode = 1
    mon.tick()
    assert mon.off_reason == frame_monitor.OFF_DEAD
    assert_cue_painted(window, mon)


def test_stuck_supervisor_is_killed_and_shows_the_cue(window):
    """Alive but silent (no heartbeats): treated as dead, and killed, so it
    cannot fire later."""
    mon, procs, clock = make(window)
    mon.painted = True
    mon.start()
    run_ticks(mon, clock, procs, frame_monitor.GRACE_S + 1)
    assert mon.state == frame_monitor.ARMED
    for _ in range(int(frame_monitor.DEAD_AFTER_S / 0.25) + 2):
        clock.t += 0.25
        mon.tick()      # no beat
    assert mon.off_reason == frame_monitor.OFF_DEAD
    assert procs[-1].killed
    assert_cue_painted(window, mon)


def test_supervisor_that_cannot_start_shows_the_cue(window, tmp_path):
    def spawn(*a):
        raise OSError("no python")
    mon = frame_monitor.FrameMonitor(window, str(tmp_path / "fm.json"),
                                     spawn=spawn)
    mon.start()
    assert mon.off_reason == frame_monitor.OFF_DEAD
    assert_cue_painted(window, mon)


# ---------------------------------------------------------------------------
# the grace rules, on an injected clock
# ---------------------------------------------------------------------------

def test_arms_only_after_first_paint_and_30_s_of_kicks(qtbot):
    w = QWidget()
    w.resize(320, 200)
    qtbot.addWidget(w)
    mon, procs, clock = make(w)
    mon.start()
    run_ticks(mon, clock, procs, frame_monitor.GRACE_S + 5)
    assert not mon.painted and mon.state == frame_monitor.GRACE
    w.show()
    qtbot.waitUntil(lambda: mon.painted, timeout=2000)
    run_ticks(mon, clock, procs, frame_monitor.GRACE_S - 1)
    assert mon.state == frame_monitor.GRACE
    run_ticks(mon, clock, procs, 1.5)
    assert mon.state == frame_monitor.ARMED
    assert b"a" in procs[-1].received()


def test_first_paint_of_a_child_opens_the_gate(qtbot):
    """Under eglfs only the widgets inside the window are painted, never the
    top-level itself (found on the Pi 5 bench): a child's paint counts, and
    a paint of a widget outside the window does not."""
    from PyQt6.QtCore import QRect
    from PyQt6.QtGui import QPaintEvent
    from PyQt6.QtWidgets import QApplication
    w = QWidget()
    child = QWidget(w)
    other = QWidget()
    qtbot.addWidget(w)
    qtbot.addWidget(other)
    mon, procs, clock = make(w)
    mon.start()
    QApplication.sendEvent(other, QPaintEvent(QRect(0, 0, 10, 10)))
    assert not mon.painted
    QApplication.sendEvent(child, QPaintEvent(QRect(0, 0, 10, 10)))
    assert mon.painted
    assert mon._app is None         # the app-wide filter is gone
    run_ticks(mon, clock, procs, frame_monitor.GRACE_S + 1)
    assert mon.state == frame_monitor.ARMED


def test_a_stall_in_grace_restarts_the_grace_clock():
    mon, procs, clock = make()
    mon.start()
    run_ticks(mon, clock, procs, frame_monitor.GRACE_S - 2)
    clock.t += frame_monitor.TIMEOUT_S + 1     # a stall over the threshold
    procs[-1].beat()
    mon.tick()
    run_ticks(mon, clock, procs, frame_monitor.GRACE_S - 1)
    assert mon.state == frame_monitor.GRACE
    run_ticks(mon, clock, procs, 1.5)
    assert mon.state == frame_monitor.ARMED


def test_grace_that_never_completes_shows_the_cue(window):
    """Never painted (or never steady) for a minute: not armed after grace,
    so the cue shows."""
    mon, procs, clock = make(window)
    mon.start()             # window already painted before the filter went on
    mon.painted = False
    run_ticks(mon, clock, procs, 2 * frame_monitor.GRACE_S - 1)
    assert not mon.cue_visible()
    run_ticks(mon, clock, procs, 1.5)
    assert mon.state == frame_monitor.GRACE
    assert_cue_painted(window, mon)


# ---------------------------------------------------------------------------
# the loop guard's rules
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("saved,latched", [
    ({"boot_id": "boot-a", "kills": [4990.0]}, False),          # one kill
    ({"boot_id": "boot-a", "kills": [10.0, 4990.0]}, True),     # two, 83 min apart
    ({"boot_id": "boot-a", "kills": [4200.0, 4990.0]}, True),   # two this boot
    ({"boot_id": "boot-b", "kills": [4900.0, 4990.0]}, False),  # power cycled
    ({"boot_id": "boot-b", "latched": True}, False),            # power cycled
    ({"boot_id": "boot-a", "kills": [], "latched": True}, True),  # still latched
    ("not json", False),
])
def test_loop_guard_rules(tmp_path, saved, latched):
    state = tmp_path / "fm.json"
    state.write_text(saved if isinstance(saved, str) else json.dumps(saved))
    mon, procs, clock = make(None, state)
    mon.start()
    assert (mon.off_reason == frame_monitor.OFF_LOOP_GUARD) is latched
    assert mon.proc is not None     # re-armable: the supervisor is up


def test_restarts_20_min_apart_latch_on_the_second(tmp_path):
    """Bill, 2026-12-07 (AER-7491 D1): the cap is two per boot. A stall
    that recurs every 20 min does not restart the PFD a third time, and
    the latch is written so it holds."""
    state = tmp_path / "fm.json"
    state.write_text(json.dumps(
        {"boot_id": "boot-a", "kills": [1000.0, 2200.0], "latched": False}))
    mon, procs, clock = make(None, state)
    mon.start()
    assert mon.off_reason == frame_monitor.OFF_LOOP_GUARD
    assert json.loads(state.read_text())["latched"] is True


def test_cue_shows_in_grace_after_a_freeze_restart(window, tmp_path):
    """Bill, 2026-12-07 (AER-7491 D2): after one freeze restart the cue is
    up through the whole grace, so a hang that recurs there freezes with
    the cue on it. It goes once the monitor arms."""
    state = tmp_path / "fm.json"
    state.write_text(json.dumps(
        {"boot_id": "boot-a", "kills": [4990.0], "latched": False}))
    mon, procs, clock = make(window, state)
    mon.painted = True
    mon.start()
    assert mon.state == frame_monitor.GRACE
    assert_cue_painted(window, mon)
    run_ticks(mon, clock, procs, frame_monitor.GRACE_S - 1)
    assert mon.state == frame_monitor.GRACE and mon.cue.isVisible()
    run_ticks(mon, clock, procs, 1.5)
    assert mon.state == frame_monitor.ARMED
    assert not mon.cue.isVisible()


def test_no_cue_in_grace_after_a_power_cycle(window, tmp_path):
    """A kill from an earlier boot is no restart: the first 60 s of grace
    stay clean (FMON-2)."""
    state = tmp_path / "fm.json"
    state.write_text(json.dumps(
        {"boot_id": "boot-old", "kills": [4990.0], "latched": False}))
    mon, procs, clock = make(window, state)
    mon.painted = True
    mon.start()
    run_ticks(mon, clock, procs, 5)
    assert mon.state == frame_monitor.GRACE
    assert mon.cue is None or not mon.cue.isVisible()


def test_unwritable_state_file_keeps_the_monitor_off(window, tmp_path):
    """Safety and Compliance R1 on #765: if the loop guard cannot record a
    kill, the next start would re-arm with no history and the cap would be
    gone. A state file that cannot be written means off, with the cue, and
    no supervisor that could kill."""
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("x")
    mon, procs, clock = make(window, blocker / "fm.json")
    mon.painted = True
    mon.start()
    assert mon.state == frame_monitor.OFF
    assert mon.off_reason == frame_monitor.OFF_STATE_UNWRITABLE
    assert procs == [] and mon.proc is None
    assert not mon.can_arm() and not mon.can_disarm()
    run_ticks(mon, clock, procs, frame_monitor.GRACE_S + 5)
    assert mon.state == frame_monitor.OFF
    assert_cue_painted(window, mon)


def test_writable_state_file_is_probed_before_arming(tmp_path):
    """The probe writes the file (fresh boot: an empty history) and arms."""
    state = tmp_path / "sub" / "fm.json"
    mon, procs, clock = make(None, state)
    mon.start()
    assert json.loads(state.read_text()) == {
        "boot_id": "boot-a", "kills": [], "latched": False}
    run_ticks(mon, clock, procs, frame_monitor.GRACE_S + 1)
    assert mon.state == frame_monitor.ARMED


def test_record_kill_resets_on_a_new_boot(tmp_path, monkeypatch):
    path = str(tmp_path / "fm.json")
    frame_supervisor.save_state(path, {"boot_id": "old", "kills": [1.0, 2.0],
                                       "latched": True})
    monkeypatch.setattr(frame_supervisor, "boot_id", lambda: "new")
    frame_supervisor.record_kill(path, 3.2)
    saved = frame_supervisor.load_state(path)
    assert saved["boot_id"] == "new" and len(saved["kills"]) == 1
    assert saved["latched"] is False


# ---------------------------------------------------------------------------
# start(): when it runs, and the cue when it does not
# ---------------------------------------------------------------------------

def test_no_supervisor_means_off_with_the_cue(window, tmp_path):
    mon = frame_monitor.start(window, {}, state_path=str(tmp_path / "f.json"),
                              environ={})
    assert mon.off_reason == frame_monitor.OFF_NO_SUPERVISOR
    assert mon.proc is None
    assert not mon.can_arm() and not mon.can_disarm()
    assert_cue_painted(window, mon)


def test_disabled_means_off_with_the_cue(window, tmp_path):
    mon = frame_monitor.start(window, {"FrameMonitor": False},
                              state_path=str(tmp_path / "f.json"),
                              environ={"INVOCATION_ID": "x"})
    assert mon.off_reason == frame_monitor.OFF_DISABLED
    assert mon.proc is None
    assert_cue_painted(window, mon)


def test_under_systemd_it_starts_the_supervisor(window, tmp_path):
    mon = frame_monitor.start(window, {}, state_path=str(tmp_path / "f.json"),
                              environ={"INVOCATION_ID": "x"})
    try:
        assert mon.state == frame_monitor.GRACE
        assert mon.proc is not None and mon.proc.poll() is None
        assert mon.cue is None or not mon.cue.isVisible()
    finally:
        mon.stop()


def test_start_never_raises(window, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("bad")
    monkeypatch.setattr(frame_monitor.FrameMonitor, "start", boom)
    mon = frame_monitor.start(window, {}, environ={"INVOCATION_ID": "x"})
    assert mon is not None and mon.off_reason == frame_monitor.OFF_START_FAILED
    assert_cue_painted(window, mon)


def test_freeze_cue_sits_below_the_link_cue(window):
    link = fix_watchdog.show_off_cue(window, fix_watchdog.OFF_DISABLED)
    mon = frame_monitor.start(window, {}, environ={})
    assert mon.cue.geometry().top() > link.geometry().bottom()
    assert not mon.cue.geometry().intersects(link.geometry())
    assert window.rect().contains(mon.cue.geometry())
    assert mon.cue.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    window.resize(1024, 600)
    assert mon.cue.geometry().center().x() in (511, 512)



def test_supervisor_records_the_longest_gaps(tmp_path):
    """The margin record the bench reads (safeguard 6): a 1.2 s stall is the
    longest gap, and is listed with its time."""
    state = tmp_path / "fm.json"
    p = victim("stall-in-grace", state, FAST_TIMEOUT, 3.0, 1.2)
    finish(p)
    assert p.returncode == 0
    stats = json.loads((tmp_path / "fm.json.stats").read_text())
    assert 1.2 <= stats["max_gap_s"] < 2.0
    assert stats["gaps_over_0_5_s"] >= 1
    assert stats["top_gaps"][0][0] == stats["max_gap_s"]
    assert len(stats["top_gaps"]) <= frame_supervisor.TOP_GAPS


# ---------------------------------------------------------------------------
# Qt Quick windows (QUICK4, AER-9718)
# ---------------------------------------------------------------------------

@pytest.fixture
def quick():
    pytest.importorskip("PyQt6.QtQuick")
    pytest.importorskip("PyQt6.QtQml")


def test_stalled_render_thread_is_killed_within_3_s(quick, tmp_path):
    """Bill's definition of done for QUICK4: once armed on a Qt Quick main
    window, block its render thread (Qt Quick's threaded loop, a real render
    thread).  The GUI thread blocks at the next sync, and the supervisor
    kills pyEfis within the 3 s."""
    state = tmp_path / "fm.json"
    p = victim("quick-render-stall", state, frame_monitor.TIMEOUT_S, FAST_GRACE)
    (_, mono), _ = read_until(p, "BLOCK")
    block_at = float(mono)
    rc = p.wait(timeout=15)
    elapsed = time.monotonic() - block_at
    assert rc == -signal.SIGKILL
    assert elapsed <= frame_monitor.TIMEOUT_S + KILL_SLACK_S, elapsed
    assert elapsed >= frame_monitor.TIMEOUT_S - frame_monitor.KICK_S - 0.05
    assert len(json.loads(state.read_text())["kills"]) == 1


def test_a_second_windows_stalled_render_thread_kills_pyefis(quick, tmp_path):
    """The stall is in a second Qt Quick window, not the main one: its sync
    holds the one GUI thread, so the main window freezes too and the monitor
    kills pyEfis within the 3 s."""
    p = victim("quick-second-stall", tmp_path / "fm.json",
               frame_monitor.TIMEOUT_S, FAST_GRACE)
    (_, mono), _ = read_until(p, "BLOCK")
    block_at = float(mono)
    rc = p.wait(timeout=15)
    elapsed = time.monotonic() - block_at
    assert rc == -signal.SIGKILL
    assert elapsed <= frame_monitor.TIMEOUT_S + KILL_SLACK_S, elapsed


def test_a_window_that_presents_nothing_is_killed(quick, tmp_path):
    """The GUI and render threads run on but no frame is seen: the kick is
    held back PRESENT_S after a frame goes unpresented, and the supervisor
    kills 3 s after the last kick.  Before QUICK4 this one ran on."""
    p = victim("quick-no-present", tmp_path / "fm.json",
               frame_monitor.TIMEOUT_S, FAST_GRACE)
    (_, mono), _ = read_until(p, "BLOCK")
    block_at = float(mono)
    rc = p.wait(timeout=15)
    elapsed = time.monotonic() - block_at
    assert rc == -signal.SIGKILL
    limit = (frame_monitor.TIMEOUT_S + frame_monitor.PRESENT_S
             + frame_monitor.KICK_S + KILL_SLACK_S)
    assert frame_monitor.TIMEOUT_S - 0.05 <= elapsed <= limit, elapsed


@pytest.mark.parametrize("mode", ["quick-still", "quick-hidden"])
def test_a_still_or_hidden_window_is_never_killed(quick, tmp_path, mode):
    """A window whose picture never changes presents no frame by itself (Qt
    skips a render with nothing changed); the monitor asks for one, so it is
    not taken for a stall.  A hidden window is not asked.  Both run three
    timeouts armed and exit normally, and the frameSwapped receiver ran on
    the GUI thread only: no Python on a render thread."""
    p = victim(mode, tmp_path / "fm.json")
    out = finish(p)
    assert p.returncode == 0, out
    assert "STATE armed None" in out
    threads = [ln.split()[1:] for ln in out.splitlines()
               if ln.startswith("SLOT_THREADS")]
    assert threads and all(t in (["MainThread"], []) for t in threads)
    if mode == "quick-still":
        assert threads == [["MainThread"]]


class FakeQuick(QObject):
    """A Qt Quick window as the monitor sees it, for the injected clock."""
    frameSwapped = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.exposed = True
        self.updates = 0

    def contentItem(self):
        return None

    def isVisible(self):
        return self.exposed

    def isExposed(self):
        return self.exposed

    def update(self):
        self.updates += 1


def kicks(proc):
    return proc.received().count(b"k")


def test_a_quick_main_window_arms_on_its_first_presented_frame():
    w = FakeQuick()
    mon, procs, clock = make(w)
    mon.start()
    assert mon._app is None         # no widget paint filter on a Qt Quick window
    run_ticks(mon, clock, procs, frame_monitor.GRACE_S + 5)
    assert not mon.painted and mon.state == frame_monitor.GRACE
    w.frameSwapped.emit()
    run_ticks(mon, clock, procs, 0.25)
    assert mon.painted
    for _ in range(int(frame_monitor.GRACE_S / 0.25) + 2):
        w.frameSwapped.emit()
        run_ticks(mon, clock, procs, 0.25)
    assert mon.state == frame_monitor.ARMED


def test_kick_is_held_back_while_a_frame_goes_unpresented():
    w = FakeQuick()
    mon, procs, clock = make(w, grace=1.0)
    mon.start()
    for _ in range(12):
        w.frameSwapped.emit()
        run_ticks(mon, clock, procs, 0.25)
    assert mon.state == frame_monitor.ARMED
    procs[-1].received()
    run_ticks(mon, clock, procs, 0.25)     # no frame: one is asked for
    assert w.updates == 1 and kicks(procs[-1]) == 1
    run_ticks(mon, clock, procs, 0.25)     # 0.25 s unanswered: still kicked
    assert kicks(procs[-1]) == 1
    run_ticks(mon, clock, procs, 2.0)      # PRESENT_S and on: no kick
    assert kicks(procs[-1]) == 0
    assert w.updates == 1                  # asked once, not every tick
    w.frameSwapped.emit()                  # it presents again: kicks resume
    run_ticks(mon, clock, procs, 0.25)
    assert kicks(procs[-1]) == 1
    assert mon.max_present_wait >= 2.0


def test_a_window_not_exposed_is_not_asked_and_not_held():
    w = FakeQuick()
    mon, procs, clock = make(w, grace=1.0)
    mon.start()
    for _ in range(12):
        w.frameSwapped.emit()
        run_ticks(mon, clock, procs, 0.25)
    w.exposed = False
    procs[-1].received()
    run_ticks(mon, clock, procs, 5.0)
    assert w.updates == 0
    assert kicks(procs[-1]) == 20


def test_a_watched_second_window_holds_the_kick_too():
    """A Qt Quick second window's unpresented frame holds the kick: asked
    for on the first tick, kicked while it is younger than PRESENT_S."""
    second = FakeQuick()
    mon, procs, clock = make(None, grace=1.0)
    mon.watch(second)
    mon.watch(second)               # once only
    assert len(mon._watched) == 1
    mon.start()
    run_ticks(mon, clock, procs, 2.0)
    assert kicks(procs[-1]) == 2 and second.updates == 1


def test_quick_main_window_shows_the_cue(quick, qtbot, tmp_path):
    from PyQt6.QtQuick import QQuickWindow
    w = QQuickWindow()
    w.resize(800, 480)
    w.setColor(QColor(0, 0, 0))
    w.show()
    qtbot.waitExposed(w)
    mon = frame_monitor.start(w, {"FrameMonitor": False},
                              state_path=str(tmp_path / "fm.json"))
    try:
        assert isinstance(mon.cue, frame_monitor.QuickOffCue)
        assert mon.cue.isVisible() and mon.cue.text == frame_monitor.OFF_CUE_TEXT
        x, y, cw, ch = fix_watchdog.cue_geometry(800, 480, mon.cue.text, 1)
        assert (mon.cue.item.x(), mon.cue.item.y()) == (x, y)
        img = w.grabWindow()
        amber = fix_watchdog.OFF_CUE_COLOR
        n = 0
        for yy in range(y + 5, y + ch - 5):
            for xx in range(x + 5, x + cw - 5):
                c = img.pixelColor(xx, yy)
                if (abs(c.red() - amber.red()) < 40
                        and abs(c.green() - amber.green()) < 40
                        and c.blue() < 60):
                    n += 1
        assert n > 100, n
        mon.cue.setVisible(False)
        assert not mon.cue.isVisible()
    finally:
        mon.stop()
        w.close()
