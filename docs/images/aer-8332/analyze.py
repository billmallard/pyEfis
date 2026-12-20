"""AER-8332 (BRF16): each disconnect alert of a run, from watch.py's logs.

For every stretch where pyEfis read APDISC True (strip.csv), prints the cause
and strip colour it showed, how long it held, how many disconnect tones were
heard whole inside it, and how long after APDISC dropped the last disconnect
audio was handed to the sink (R5: the tone stops with the latch).

A tone is heard whole when the sink was handed at least its sound's frames
in one unbroken run of disconnect chunks (``tones.TONES``, 0.52 s of a
1.1 s cycle). The player polls the bus every 100 ms and writes 10 ms chunks,
so the cut-off is bounded by about 0.11 s.

Usage: analyze.py <outdir> [<pyefis-tree>]   (writes <outdir>/alerts.md too)
"""
import csv
import os
import sys

out = sys.argv[1]
sys.path.insert(0, os.path.join(sys.argv[2] if len(sys.argv) > 2 else ".", "src"))
from pyefis.instruments.cas import tones  # noqa: E402

TONE = {t.id: t for t in tones.TONES}[tones.DISCONNECT]
SOUND, PERIOD = TONE.sound_frames, TONE.period_frames
strip = list(csv.DictReader(open(os.path.join(out, "strip.csv"))))
chunks = list(csv.DictReader(open(os.path.join(out, "tone.csv"))))

alerts, cur = [], None
for r in strip:
    on = r["APDISC"].split("/")[0] == "True"
    t = float(r["utc"])
    if on and cur is None:
        cur = {"start": t, "cause": r["cause"], "cell": r["ap_cell"],
               "colour": r["ap_colour"], "src": r["APDISCSRC"]}
    elif not on and cur is not None:
        cur["end"] = t
        alerts.append(cur)
        cur = None

lines = ["| # | APDISCSRC | cause read | cell | colour | held (s) | whole tones | "
         "last tone audio after the drop (s) | flush after the drop |",
         "|---|---|---|---|---|---|---|---|---|"]
for i, al in enumerate(alerts, 1):
    # A run of disconnect chunks goes on through each cycle's silent gap, so
    # a sound is heard whole each time the run passes SOUND within a period.
    whole, run, last = 0, 0, None
    for c in chunks:
        t = float(c["utc"])
        if c["event"] == "flush":
            run = 0
            continue
        if c["tone"] == tones.DISCONNECT and al["start"] - 0.2 <= t <= al["end"] + 1.0:
            before = run % PERIOD
            run += int(c["frames"])
            last = t
            if before < SOUND <= before + int(c["frames"]):
                whole += 1
        else:
            run = 0
    flush = [float(c["utc"]) for c in chunks if c["event"] == "flush"
             and al["end"] - 0.2 <= float(c["utc"]) <= al["end"] + 1.0]
    lines.append("| %d | %s | %s | %s | %s | %.1f | %d | %s | %s |" % (
        i, al["src"] or '""', al["cause"], al["cell"], al["colour"],
        al["end"] - al["start"], whole,
        "%.2f" % (last - al["end"]) if last else "-",
        "%.2f" % (flush[0] - al["end"]) if flush else "-"))
text = "\n".join(lines)
print(text)
open(os.path.join(out, "alerts.md"), "w").write(text + "\n")
