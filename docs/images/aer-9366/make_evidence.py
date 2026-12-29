#!/usr/bin/env python3
"""CHARTSMOOTH1 (AER-9366): strips and a timing table from a bench run of
run.sh (this directory).

    python3 make_evidence.py <bench out dir> <run log> <bench name>

Strips: the same ground patch around ownship from dev and the fix (and,
north up, the source tile at its own pitch, nearest-scaled to the patch),
enlarged 2x nearest-neighbour. Table: median of the per-run medians of
_paint_layers ms, per variant, orientation and range.
"""
import re
import statistics
import sys
from collections import defaultdict

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPainter
from PyQt6.QtWidgets import QApplication

OUT, LOG, BENCH = sys.argv[1], sys.argv[2], sys.argv[3]
SCALE = 2                       # nearest-neighbour enlargement of the crops
CW, CH = 300, 200               # crop, screen px


def strips(meta):
    for (o, r), m in sorted(meta.items()):
        dev = QImage(f"{OUT}/dev-{o}-{r}-r1.png")
        fix = QImage(f"{OUT}/fix-{o}-{r}-r1.png")
        if dev.isNull() or fix.isNull():
            continue
        # The ground ahead of ownship: centre of the upper middle.
        cx, cy = dev.width() // 2, int(dev.height() * 0.45)
        crops = [dev.copy(cx - CW // 2, cy - CH // 2, CW, CH),
                 fix.copy(cx - CW // 2, cy - CH // 2, CW, CH)]
        labels = ["dev", "fix"]
        src = QImage(f"{OUT}/src-{o}-{r}.png")
        if o == "north_up" and not src.isNull() and m.get("pitch"):
            f = m["pitch"] / m["smpp"]          # screen px per source px
            sw, sh = int(CW / f), int(CH / f)
            scx = src.width() // 2 + int((cx - dev.width() / 2) / f)
            scy = src.height() // 2 + int((cy - dev.height() / 2) / f)
            crops.append(src.copy(scx - sw // 2, scy - sh // 2, sw, sh)
                         .scaled(CW, CH, Qt.AspectRatioMode.IgnoreAspectRatio,
                                 Qt.TransformationMode.FastTransformation))
            labels.append(f"source k={m['k']} ({m['pitch']:.0f} m/px)")
        w = len(crops) * (CW * SCALE + 8) - 8
        out = QImage(w, CH * SCALE + 30, QImage.Format.Format_RGB32)
        out.fill(QColor(30, 30, 30))
        p = QPainter(out)
        p.setPen(QColor(255, 255, 255))
        p.setFont(QFont("DejaVu Sans", 13))
        for i, (c, lab) in enumerate(zip(crops, labels)):
            x = i * (CW * SCALE + 8)
            p.drawImage(QRect(x, 30, CW * SCALE, CH * SCALE), c)
            p.drawText(x + 4, 21, f"{lab}  {o.replace('_', ' ')} {r} NM")
        p.end()
        name = f"{BENCH}-{o}-{r}.png"
        out.save(name)
        print("wrote", name)


def main():
    app = QApplication([])  # noqa: F841 -- held for the painters
    paint = defaultdict(list)
    meta = {}
    wait = defaultdict(list)
    for line in open(LOG):
        m = re.match(r"rep(\d) (\w+)-(\w+_up)-(\d+): (.*)", line)
        if not m:
            continue
        _rep, t, o, r, rest = m.groups()
        p = re.search(r"_paint_layers median ([\d.]+) ms", rest)
        if p:
            paint[(t, o, int(r))].append(float(p.group(1)))
        w = re.search(r"longest wait (\d+) ms", rest)
        if w:
            wait[(t, o, int(r))].append(int(w.group(1)))
        s = re.search(r"source: k=(\d) pitch ([\d.]+) m", rest)
        if s:
            meta.setdefault((o, int(r)), {}).update(
                k=int(s.group(1)), pitch=float(s.group(2)))
        sm = re.search(r"screen mpp ([\d.]+) m", rest)
        if sm and t == "fix":
            meta.setdefault((o, int(r)), {})["smpp"] = float(sm.group(1))
    variants = ["dev", "fix", "noskip", "near"]
    print(f"\n{BENCH}: layer paint ms (median of runs)\n")
    print("| orientation | range NM | " + " | ".join(variants) + " |")
    print("|---|---|" + "---|" * len(variants))
    for o in ("track_up", "north_up"):
        for r in (5, 10, 20, 40):
            cells = []
            for t in variants:
                v = paint.get((t, o, r))
                cells.append(f"{statistics.median(v):.1f}" if v else "-")
            print(f"| {o.replace('_', ' ')} | {r} | " + " | ".join(cells) + " |")
    print(f"\n{BENCH}: GUI thread's longest wait during the chart build, ms (max of runs)\n")
    print("| orientation | range NM | dev | fix |")
    print("|---|---|---|---|")
    for o in ("track_up", "north_up"):
        for r in (5, 10, 20, 40):
            print(f"| {o.replace('_', ' ')} | {r} | "
                  + " | ".join(str(max(wait.get((t, o, r), [0])))
                               for t in ("dev", "fix")) + " |")
    strips(meta)


if __name__ == "__main__":
    main()
