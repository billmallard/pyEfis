#!/usr/bin/env python3
"""MAPGL1 (AER-9468): compare mapgrab.py captures of two trees, frame by frame.

    python3 compare.py <before dir> <after dir> [--diff <dir>]

Each dir is one mapgrab.py --out. Prints one markdown row per frame: the
pixels that differ, the largest difference in any channel (0-255), how many
differ by more than 8 levels, and the box they lie in. With --diff, writes
for each differing frame a picture of where (white: over 8 levels, grey: 1-8)
beside both frames. Needs PIL and numpy, not Qt.
"""
import argparse
import json
import os

import numpy as np
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument("before")
ap.add_argument("after")
ap.add_argument("--diff", default="")
a = ap.parse_args()

ja, jb = (json.load(open(os.path.join(d, "grabs.json"))) for d in (a.before, a.after))
for name, j in (("before", ja), ("after", jb)):
    print("<!-- %s: rev %s gl %s smooth %s platform %s, %s -->" % (
        name, j["rev"][:8], j["gl"], j["smooth"], j["platform"], j["map_module"]))
print("| Set | Frame | Pixels differ | Max level | Over 8 levels | Box (x0,y0,x1,y1) | GL child (after) |")
print("|---|---|---|---|---|---|---|")
tot = 0
for name, fa in ja["sets"].items():
    fb = jb["sets"].get(name)
    if fb is None:
        print("| %s | - | missing in after | | | | |" % name)
        continue
    for ra, rb in zip(fa, fb):
        A = np.asarray(Image.open(os.path.join(a.before, name, ra["png"])).convert("RGB")).astype(np.int16)
        B = np.asarray(Image.open(os.path.join(a.after, name, rb["png"])).convert("RGB")).astype(np.int16)
        if A.shape != B.shape:
            print("| %s | t = %.2f | size %s vs %s | | | | |" % (name, ra["t"], A.shape, B.shape))
            continue
        d = np.abs(A - B).max(axis=2)
        n, big = int((d > 0).sum()), int((d > 8).sum())
        tot += n > 0
        box = ""
        if n:
            ys, xs = np.nonzero(d)
            box = "%d,%d,%d,%d" % (xs.min(), ys.min(), xs.max(), ys.max())
            if a.diff:
                os.makedirs(a.diff, exist_ok=True)
                m = np.where(d > 8, 255, np.where(d > 0, 110, 0)).astype(np.uint8)
                strip = np.concatenate([A.astype(np.uint8), B.astype(np.uint8),
                                        np.repeat(m[:, :, None], 3, axis=2)], axis=1)
                Image.fromarray(strip).save(os.path.join(
                    a.diff, "%s-t%06.2f.png" % (name, ra["t"])))
        print("| %s | t = %.2f | %d (%.2f%%) | %d | %d | %s | %s |" % (
            name, ra["t"], n, 100.0 * n / d.size, int(d.max()), big, box, rb.get("gl_child")))
print("\n%d frame(s) differ." % tot)
