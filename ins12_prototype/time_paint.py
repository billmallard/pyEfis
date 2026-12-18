"""Paint-only timing of converted art at a span (EVIDENCE ONLY, AER-8331)."""
import glob, json, os, statistics, sys, time
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
from PyQt6.QtGui import QGuiApplication, QImage, QPainter, QColor
import render_art
app = QGuiApplication(sys.argv[:1])
W = int(sys.argv[1]) if len(sys.argv) > 1 else 480
for f in sorted(glob.glob(os.path.join(here, "out/*.art.json"))):
    d = json.load(open(f))
    ts = []
    for i in range(9):
        img = QImage(W, W, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(QColor("#000000"))
        t0 = time.perf_counter()
        p = QPainter(img)
        render_art.paint_onto(p, d["art"], d["canvas"], W, W)
        p.end()
        ts.append(time.perf_counter() - t0)
    # The cached path: blit a prepared image.
    tb = []
    dst = QImage(W, W, QImage.Format.Format_ARGB32_Premultiplied)
    for i in range(50):
        t0 = time.perf_counter()
        p = QPainter(dst); p.drawImage(0, 0, img); p.end()
        tb.append(time.perf_counter() - t0)
    print(f"{os.path.basename(f):32s} elements={len(d['art']):4d} paint_ms_median={statistics.median(ts)*1000:7.1f} blit_ms_median={statistics.median(tb)*1000:5.2f}")
