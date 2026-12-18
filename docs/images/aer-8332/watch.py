"""AER-8332 (BRF16): the pyEfis half of the bench run.

Builds the real ``ap_annunciator`` strip and the real CAS tone player from
this pyEfis tree, connected through pyavtools (the panel's own client) to the
private gateway of gateway.py (netfix 127.0.0.1:3491). Nothing here writes a
key except the strip's own tap, which drive.py asks for by creating
<outdir>/TAP: the watcher then calls ``ModeAnnunciator.acknowledge()``, the
method a touch on the strip runs.

The tone player writes to a file sink paced like a sound card (one 10 ms
chunk per 10 ms), so the scheduler runs on the audio clock as it does on the
bench speaker. ``tone.wav`` is what the speaker would have played, silence
included, from the watcher's start; ``tone.csv`` has a row per chunk.

Every 100 ms ``strip.csv`` gets APENG, APDISC and APDISCSRC as pyEfis reads
them, the strip's ``ap`` cell (role, colour) and the tone playing. A PNG of
the strip is saved at the first on-phase of the blink after each change of
the ``ap`` cell, and once a second while a disconnect alert holds.

Usage: watch.py <pyefis-tree> <outdir> [--netfix-port N]
Stops on <outdir>/STOP.
"""
import argparse
import csv
import os
import sys
import threading
import time
import wave

ap = argparse.ArgumentParser()
ap.add_argument("src")
ap.add_argument("out")
ap.add_argument("--netfix-port", type=int, default=3491)
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
STOP = os.path.join(a.out, "STOP")
TAP = os.path.join(a.out, "TAP")
FRAMES = os.path.join(a.out, "frames")
os.makedirs(FRAMES, exist_ok=True)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(a.src, "src"))

from PyQt6.QtCore import QTimer  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

import pyavtools.fix as fix  # noqa: E402

ev = open(os.path.join(a.out, "watch.log"), "a", buffering=1)


def log(*x):
    line = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + " ".join(map(str, x))
    ev.write(line + "\n")
    print(line, flush=True)


class PacedFileSink:
    """An AlsaSink stand-in: S16LE mono at tones.RATE into tone.wav, blocking
    for each chunk's duration as a device queue would. Gaps with nothing
    written become silence, so the file keeps wall-clock time."""

    def __init__(self, out, rate):
        self.rate = rate
        self.wav = wave.open(os.path.join(out, "tone.wav"), "wb")
        self.wav.setnchannels(1)
        self.wav.setsampwidth(2)
        self.wav.setframerate(rate)
        self.rows = csv.writer(open(os.path.join(out, "tone.csv"), "w",
                                    buffering=1, newline=""))
        self.rows.writerow(["utc", "tone", "frames", "event"])
        self.t0 = time.time()
        self.written = 0          # frames in the file
        self.player = None
        self.is_open = False
        self.lock = threading.Lock()

    def open(self):
        self.is_open = True
        return True

    def _pad_to_now(self):
        due = int((time.time() - self.t0) * self.rate)
        if due > self.written:
            self.wav.writeframes(b"\0\0" * (due - self.written))
            self.written = due

    def write(self, data):
        with self.lock:
            self._pad_to_now()
            n = len(data) // 2
            self.wav.writeframes(data)
            self.written += n
            ident = self.player._playing if self.player else None
            self.rows.writerow(["%.3f" % time.time(), ident, n, "write"])
        time.sleep(n / float(self.rate))
        return True

    def flush(self):
        with self.lock:
            self.rows.writerow(["%.3f" % time.time(), "", 0, "flush"])

    def close(self):
        with self.lock:
            if self.is_open:
                self._pad_to_now()
                self.wav.close()
            self.is_open = False


app = QApplication.instance() or QApplication([])
fix.initialize({"main": {"FixServer": "127.0.0.1",
                         "FixPort": str(a.netfix_port)}})

from pyefis.instruments.autopilot import fma, state as apstate  # noqa: E402
from pyefis.instruments.cas import aural, tones  # noqa: E402

strip = fma.ModeAnnunciator()
strip.resize(640, 48)
strip.show()
sink = PacedFileSink(a.out, tones.RATE)


class NoCAS:
    """No CAS on this private bus: the CAS input of the player is level 0, so
    the only alert tone is the autopilot disconnect's."""

    def poll(self):
        return self

    def aural_level(self):
        return 0


player = aural.TonePlayer(sink=sink, cas_model=NoCAS(), cas_on_panel=True,
                          volume=0.8, ap=strip.ap)
sink.player = player.player
rev = os.popen("git -C '%s' rev-parse --short HEAD 2>/dev/null" % a.src).read().strip()
if not rev and os.path.exists(os.path.join(a.src, "HEAD_SHA")):
    rev = open(os.path.join(a.src, "HEAD_SHA")).read().strip()[:8]
log("watch: pyEfis", rev or "?", "netfix 127.0.0.1:%d" % a.netfix_port)

rows = csv.writer(open(os.path.join(a.out, "strip.csv"), "w", buffering=1,
                       newline=""))
rows.writerow(["utc", "APENG", "APDISC", "APDISCSRC", "cause", "ap_cell",
               "ap_colour", "tone"])
last = {"cell": None, "saved": None, "since": 0.0, "pending": False}


def raw(key):
    try:
        item = fix.db.get_item(key)
    except KeyError:
        return "-"
    flags = "".join(c for c, f in (("o", item.old), ("b", item.bad),
                                   ("f", item.fail)) if f)
    return "%s%s" % (item.value, "/" + flags if flags else "")


def save(tag):
    t = time.time()
    name = "%s_%s.png" % (time.strftime("%H%M%S", time.gmtime(t)), tag)
    strip.grab().save(os.path.join(FRAMES, name))
    last["saved"] = t
    log("frame", name)


def tick():
    if os.path.exists(STOP):
        player.stop()
        sink.close()
        app.quit()
        return
    if os.path.exists(TAP):
        os.remove(TAP)
        ok = strip.acknowledge()
        log("tap: acknowledge() ->", ok)
    cells = strip.model.cells()
    cell = cells.get("ap")
    desc = (cell.role, strip._color(cell.role).name()) if cell else ("", "")
    on = int(strip.model.clock() / fma.BLINK_HALF_S) % 2 == 0
    now = time.time()
    if desc != last["cell"]:
        log("ap cell:", desc[0] or "(none)", desc[1], "cause:",
            strip.ap.disconnect_cause, "tone:", player.player._playing)
        last["cell"] = desc
        last["since"] = now
        last["pending"] = True
    if last["pending"] and (not cell or not cell.blink or on):
        save(desc[0] or "none")
        last["pending"] = False
    elif cell and cell.blink and on and now - (last["saved"] or 0) >= 1.0:
        save(desc[0])
    rows.writerow(["%.2f" % now, raw("APENG"), raw("APDISC"),
                   raw("APDISCSRC"), strip.ap.disconnect_cause or "",
                   desc[0], desc[1], player.player._playing or ""])


timer = QTimer()
timer.timeout.connect(tick)
timer.start(100)
app.exec()
fix.stop()
log("watch: stopped")
