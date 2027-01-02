#!/usr/bin/env python3
"""QUICK4 (AER-9718): a strip of one case's grim grabs, cropped to the main
output (HDMI-A-2, 1920x1200 at 0,0: the left 480x300 of each scale-0.25
grab of both outputs), each labelled with its time from the injection.

  python3 sheet.py RUN_DIR OUT.png [FROM_S TO_S]
"""
import glob
import os
import sys

from PIL import Image, ImageDraw


def inject_time(run):
    for ln in open(os.path.join(run, "events.log")):
        parts = ln.split()
        if "INJECT" in parts:
            return float(parts[0])
    raise SystemExit("no INJECT in " + run)


def main():
    run, out = sys.argv[1], sys.argv[2]
    lo = float(sys.argv[3]) if len(sys.argv) > 3 else -2.0
    hi = float(sys.argv[4]) if len(sys.argv) > 4 else 25.0
    t0 = inject_time(run)
    shots = []
    for f in sorted(glob.glob(os.path.join(run, "shots", "*.png"))):
        t = float(os.path.basename(f)[:-4]) - t0
        if lo <= t <= hi:
            shots.append((t, f))
    cols = 6
    w, h = 240, 150            # the main output at half the grab's scale
    rows = (len(shots) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * w, rows * (h + 18)), "white")
    d = ImageDraw.Draw(sheet)
    for i, (t, f) in enumerate(shots):
        x, y = (i % cols) * w, (i // cols) * (h + 18)
        im = Image.open(f).convert("RGB").crop((0, 0, 480, 300))
        sheet.paste(im.resize((w, h)), (x, y + 18))
        d.text((x + 4, y + 3), "%+.1f s" % t, fill="black")
    sheet.save(out)


if __name__ == "__main__":
    main()
