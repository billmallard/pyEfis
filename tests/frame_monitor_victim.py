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


if __name__ == "__main__":
    sys.exit(main())
