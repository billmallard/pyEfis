# A pyEfis stand-in for tests/test_frame_monitor.py (CERT12d, AER-7482).
#
# Runs the REAL FrameMonitor on a Qt event loop, with the REAL supervisor
# process, then does one thing to its GUI thread.  Not a test module (no
# test_ prefix): the tests run it with subprocess and watch how it ends.
#
#   python frame_monitor_victim.py MODE STATE_FILE TIMEOUT GRACE [STALL]
#
# MODE:
#   hang-after-arm   block the GUI thread for 30 s once the monitor arms
#   stall-in-grace   block it for STALL s one second in, then run to 4.5 s
#   stop-then-wait   once armed, stop() the monitor (a normal exit), then
#                    block for 3 x TIMEOUT before exiting 0
#   report           start, print the state, exit
#
# Qt Quick modes (QUICK4, AER-9718): the monitor watches a QQuickWindow main
# window on Qt Quick's threaded render loop (a real render thread, the
# software backend under offscreen), whose colour changes every 50 ms:
#   quick-render-stall  once armed, block the main window's render thread
#                       for 30 s (the injection is the only Python there)
#   quick-second-stall  the same, in a second watched Qt Quick window
#   quick-no-present    once armed, cut the window's frameSwapped (the GUI
#                       and render threads run on, no frame is seen)
#   quick-still         a window that never changes, armed, runs 3 x TIMEOUT
#   quick-hidden        once armed, hide the window, run 3 x TIMEOUT
# Each also prints ``SLOT_THREADS <names>``: the threads the monitor's
# frameSwapped receiver ran on (it must be the GUI thread only).
#
# Prints ``BLOCK <monotonic>`` just before a block and ``STATE <state>
# <reason>`` before a normal exit.

import os
import sys
import time

from PyQt6.QtCore import QCoreApplication, QTimer

from pyefis import frame_monitor


def say(*parts):
    print(*parts, flush=True)


def main():
    mode, state = sys.argv[1], sys.argv[2]
    timeout, grace = float(sys.argv[3]), float(sys.argv[4])
    stall = float(sys.argv[5]) if len(sys.argv) > 5 else 0.0
    if mode.startswith("quick-"):
        return quick(mode, state, timeout, grace)
    app = QCoreApplication([])
    mon = frame_monitor.FrameMonitor(None, state, timeout=timeout, grace=grace,
                                     stats_path=state + ".stats")
    mon.start()
    say("PID", os.getpid(), mon.proc.pid if mon.proc else 0)

    def finish():
        say("STATE", mon.state, mon.off_reason)
        mon.stop()
        app.quit()

    def when_armed(action):
        def check():
            if mon.state == frame_monitor.ARMED:
                poll.stop()
                action()
        poll = QTimer(app)
        poll.timeout.connect(check)
        poll.start(20)
        return poll

    if mode == "hang-after-arm":
        def hang():
            say("BLOCK", repr(time.monotonic()))
            time.sleep(30)
            finish()
        keep = when_armed(hang)
    elif mode == "stall-in-grace":
        def do_stall():
            say("BLOCK", repr(time.monotonic()))
            time.sleep(stall)
        QTimer.singleShot(1000, do_stall)
        QTimer.singleShot(4500, finish)
    elif mode == "stop-then-wait":
        def stop_and_wait():
            mon.stop()
            say("BLOCK", repr(time.monotonic()))
            time.sleep(3 * timeout)
            say("STATE", mon.state, mon.off_reason)
            app.quit()
        keep = when_armed(stop_and_wait)
    elif mode == "report":
        QTimer.singleShot(100, finish)
    else:
        raise SystemExit("unknown mode " + mode)
    app.exec()
    return 0


def when_armed(app, mon, action):
    def check():
        if mon.state == frame_monitor.ARMED:
            poll.stop()
            action()
    poll = QTimer(app)
    poll.timeout.connect(check)
    poll.start(20)
    return poll


def quick(mode, state, timeout, grace):
    os.environ.setdefault("QSG_RENDER_LOOP", "threaded")
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QColor, QGuiApplication
    from PyQt6.QtQuick import QQuickWindow
    from PyQt6.QtCore import pyqtSlot
    import threading
    slot_threads = set()
    counted = frame_monitor._Presented.swapped

    @pyqtSlot()
    def swapped(self):
        slot_threads.add(threading.current_thread().name)
        counted(self)
    frame_monitor._Presented.swapped = swapped
    app = QGuiApplication([])
    windows = []
    for i in range(2 if mode == "quick-second-stall" else 1):
        w = QQuickWindow()
        w.resize(320, 200)
        w.setColor(QColor(0, 0, 0))
        w.show()
        windows.append(w)
    main_w, last = windows[0], windows[-1]
    mon = frame_monitor.FrameMonitor(main_w, state, timeout=timeout,
                                     grace=grace, stats_path=state + ".stats")
    for w in windows[1:]:
        mon.watch(w)
    mon.start()
    say("PID", os.getpid(), mon.proc.pid if mon.proc else 0)
    shade = [0]

    def animate():
        shade[0] = (shade[0] + 8) % 256
        for w in windows:
            w.setColor(QColor(shade[0], 0, 0))
    if mode != "quick-still":
        anim = QTimer(app)
        anim.timeout.connect(animate)
        anim.start(50)

    def finish():
        say("SLOT_THREADS", *sorted(slot_threads))
        say("STATE", mon.state, mon.off_reason)
        mon.stop()
        app.quit()

    def run_on():
        QTimer.singleShot(int(3000 * timeout), finish)

    stall = [False]

    def before_rendering():
        if stall[0]:
            stall[0] = False
            time.sleep(30)
    last.beforeRendering.connect(before_rendering,
                                 Qt.ConnectionType.DirectConnection)

    def inject():
        say("BLOCK", repr(time.monotonic()))
        if mode in ("quick-render-stall", "quick-second-stall"):
            stall[0] = True
            last.update()
        elif mode == "quick-no-present":
            last.frameSwapped.disconnect()
            run_on()
        elif mode == "quick-hidden":
            last.hide()
            run_on()
        elif mode == "quick-still":
            run_on()
        else:
            raise SystemExit("unknown mode " + mode)
    keep = when_armed(app, mon, inject)  # noqa: F841
    app.exec()
    return 0


if __name__ == "__main__":
    sys.exit(main())
