"""MEMSTALL1: does a queued-signal stream that exceeds the GUI thread's
capacity starve a QTimer completely, or only slow it?

A worker thread emits `changed` at RATE/s (like pyavtools' client thread
writing DB_Item values); the slot runs on the main thread and costs COST_MS of
pure-Python work.  A 250 ms QTimer (the frame monitor's kick) records its gaps.
The stream runs LOAD_S, then stops; we keep running until the backlog drains.
usage: qstarve.py RATE COST_MS LOAD_S [spin|sleep]
"""
import json
import sys
import threading
import time

from PyQt6.QtCore import QCoreApplication, QObject, QTimer, pyqtSignal

RATE, COST, LOAD = float(sys.argv[1]), float(sys.argv[2]) / 1000, float(sys.argv[3])
MODE = sys.argv[4] if len(sys.argv) > 4 else "spin"


class Item(QObject):
    changed = pyqtSignal(float)


class Sink(QObject):
    n = 0

    def on(self, v):
        if MODE == "sleep":      # GIL released, like C++/GL work
            time.sleep(COST)
        else:
            end = time.perf_counter() + COST
            while time.perf_counter() < end:
                pass
        Sink.n += 1


app = QCoreApplication([])
item, sink = Item(), Sink()
item.changed.connect(sink.on)   # emitted from the worker: a queued call
sent = [0]
gaps = []
last = [time.monotonic()]
t0 = time.monotonic()


def kick():
    now = time.monotonic()
    gaps.append((round(now - t0, 2), round(now - last[0], 3)))
    last[0] = now


def worker():
    nxt = time.monotonic()
    while time.monotonic() - t0 < LOAD:
        item.changed.emit(1.0)
        sent[0] += 1
        nxt += 1.0 / RATE
        d = nxt - time.monotonic()
        if d > 0:
            time.sleep(d)


def done():
    if time.monotonic() - t0 > LOAD and Sink.n >= sent[0]:
        g = max(x[1] for x in gaps)
        print(json.dumps({"rate": RATE, "cost_ms": COST * 1000, "mode": MODE, "dispatcher": type(app.eventDispatcher()).__name__ if hasattr(app,"eventDispatcher") else "", "demand": round(RATE * COST, 2),
                          "sent": sent[0], "handled": Sink.n,
                          "max_gap_s": g, "kicks_in_load": sum(1 for t, _ in gaps if t <= LOAD),
                          "drained_at_s": round(time.monotonic() - t0, 2),
                          "top_gaps": sorted(gaps, key=lambda x: -x[1])[:4]}))
        app.quit()


tk = QTimer(); tk.timeout.connect(kick); tk.start(250)
td = QTimer(); td.timeout.connect(done); td.start(50)
threading.Thread(target=worker, daemon=True).start()
app.exec()
