#!/usr/bin/env python3
"""GLPASS1 (AER-9469): compare the live-window grabs of dev and the prototype.

    python3 compare.py <runs dir> <bench> <out dir> [x,y,w,h] > compare-<bench>.md

Only the region x,y,w,h is compared (default 0,0,1248,1200: the AI's rectangle
on the 1920x1200 PFD, the only area glpass.py changes). The right column (the
moving map and the flight-plan page) is left out: its live radar and traffic
differ between runs, and the prototype does not draw it.

Each grab-<variant> run holds 12 grabs of the main window taken 5 s apart on a
parked feed (attitude and position held; air data and engine still move). A
pixel is "moving" when it differs between any two grabs of the same run; the
comparison is made only where neither dev nor the variant moves, between the
two runs' first grabs. Differences are grouped into 16 px cells and then into
clusters of touching cells; each cluster gets its box, pixel count, largest
channel difference, and a crop (dev above, variant below, 4x nearest-neighbour)
in <out dir>.
"""
import glob
import os
import sys

import numpy as np
from PIL import Image

CELL = 16
SCALE = 4


def load(run):
    files = sorted(glob.glob(os.path.join(run, "grab*.png")) +
                   glob.glob(os.path.join(run, "probe1.jsonl.shot*.png")),
                   key=lambda p: int("".join(c for c in os.path.basename(p) if c.isdigit()) or 0))
    return [np.asarray(Image.open(p).convert("RGB")).astype(np.int16) for p in files], files


def moving(stack):
    m = np.zeros(stack[0].shape[:2], bool)
    for a in stack[1:]:
        m |= (np.abs(a - stack[0]).max(axis=2) > 0)
    return m


def clusters(mask):
    """Connected groups of CELL x CELL cells holding any set pixel."""
    h, w = mask.shape
    gh, gw = (h + CELL - 1) // CELL, (w + CELL - 1) // CELL
    grid = np.zeros((gh, gw), bool)
    ys, xs = np.nonzero(mask)
    grid[ys // CELL, xs // CELL] = True
    seen = np.zeros_like(grid)
    out = []
    for gy, gx in zip(*np.nonzero(grid)):
        if seen[gy, gx]:
            continue
        stack, cells = [(gy, gx)], []
        seen[gy, gx] = True
        while stack:
            y, x = stack.pop()
            cells.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < gh and 0 <= nx < gw and grid[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        stack.append((ny, nx))
        cy = [c[0] for c in cells]
        cx = [c[1] for c in cells]
        out.append((min(cx) * CELL, min(cy) * CELL, min(w, (max(cx) + 1) * CELL), min(h, (max(cy) + 1) * CELL)))
    return out


def main(top, bench, outdir, region="0,0,1248,1200"):
    rx, ry, rw, rh = (int(v) for v in region.split(","))
    os.makedirs(outdir, exist_ok=True)
    dev, dev_files = load(os.path.join(top, "%s-grab-dev" % bench))
    print("# GLPASS1 grab comparison, %s\n" % bench)
    print("Built by `compare.py`. dev: %d grabs. Region compared: x %d, y %d, %dx%d. A pixel counts only where "
          "neither run's own grabs move.\n" % (len(dev), rx, ry, rw, rh))
    if not dev:
        print("No dev grabs.")
        return
    inside = np.zeros(dev[0].shape[:2], bool)
    inside[ry:ry + rh, rx:rx + rw] = True
    mdev = moving(dev)
    print("| Variant | Grabs | Moving in dev / in variant (px) | Compared px | Differing px | of them > 8 levels "
          "| > 32 levels | Clusters |")
    print("|---|---|---|---|---|---|---|---|")
    details = []
    for v in ("gl", "img"):
        st, files = load(os.path.join(top, "%s-grab-%s" % (bench, v)))
        if not st:
            continue
        mv = moving(st)
        keep = ~(mdev | mv) & inside
        d = np.abs(st[0] - dev[0]).max(axis=2)
        diff = (d > 0) & keep
        cl = clusters(diff)
        print("| %s | %d | %d / %d | %d | %d | %d | %d | %d |" % (
            v, len(st), int(mdev.sum()), int(mv.sum()), int(keep.sum()), int(diff.sum()),
            int(((d > 8) & keep).sum()), int(((d > 32) & keep).sum()), len(cl)))
        rows = []
        for i, (x0, y0, x1, y1) in enumerate(sorted(cl, key=lambda b: -int(diff[b[1]:b[3], b[0]:b[2]].sum()))):
            n = int(diff[y0:y1, x0:x1].sum())
            mx = int((d * keep)[y0:y1, x0:x1].max())
            crop = None
            if i < 12:
                pad = 8
                X0, Y0 = max(0, x0 - pad), max(0, y0 - pad)
                X1, Y1 = min(d.shape[1], x1 + pad), min(d.shape[0], y1 + pad)
                a = Image.fromarray(dev[0][Y0:Y1, X0:X1].astype(np.uint8))
                b = Image.fromarray(st[0][Y0:Y1, X0:X1].astype(np.uint8))
                W, H = (X1 - X0) * SCALE, (Y1 - Y0) * SCALE
                img = Image.new("RGB", (W, H * 2 + 4), (255, 0, 255))
                img.paste(a.resize((W, H), Image.NEAREST), (0, 0))
                img.paste(b.resize((W, H), Image.NEAREST), (0, H + 4))
                crop = "%s-%s-%02d.png" % (bench, v, i)
                img.save(os.path.join(outdir, crop))
            rows.append((x0, y0, x1 - x0, y1 - y0, n, mx, crop))
        details.append((v, rows, files[0]))
    print("\ndev's first grab: `%s`\n" % os.path.relpath(dev_files[0], top))
    for v, rows, f0 in details:
        print("## %s against dev\n\n%s's first grab: `%s`\n" % (v, v, os.path.relpath(f0, top)))
        print("| Box x, y, w x h | Differing px | Largest difference (of 255) | Crop |")
        print("|---|---|---|---|")
        for x, y, w, h, n, mx, crop in rows:
            print("| %d, %d, %dx%d | %d | %d | %s |" % (x, y, w, h, n, mx, crop or "-"))
        print()


if __name__ == "__main__":
    main(*sys.argv[1:5])
