#!/usr/bin/env python3
"""SVSTEX1 (AER-9538): the comparison images from svs_capture frames.

    python3 docs/perf/svstex1/crops.py <caps dir> <out dir> [suffix]

<caps dir> holds <pose>-dev-1.png and <pose>-pyEfis-1.png (pi.sh's caps step).
For each pose: dev and this branch side by side at half size, and a 4x
nearest-neighbour crop of both around the pixel where they differ most, with
the difference map (white = differs by more than 1 level, grey = by 1).
Prints each pose's difference histogram.
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

POSES = ("hills", "coast", "valley")
LABEL_H = 26


def labelled(img, text):
    out = Image.new("RGB", (img.width, img.height + LABEL_H), (0, 0, 0))
    out.paste(img, (0, LABEL_H))
    ImageDraw.Draw(out).text((6, 6), text, fill=(255, 255, 255))
    return out


def row(images, gap=8):
    w = sum(i.width for i in images) + gap * (len(images) - 1)
    h = max(i.height for i in images)
    out = Image.new("RGB", (w, h), (40, 40, 40))
    x = 0
    for i in images:
        out.paste(i, (x, 0))
        x += i.width + gap
    return out


def main(caps, out, suffix=""):
    os.makedirs(out, exist_ok=True)
    for pose in POSES:
        a_path = os.path.join(caps, "%s-dev-1.png" % pose)
        b_path = os.path.join(caps, "%s-pyEfis-1.png" % pose)
        if not (os.path.exists(a_path) and os.path.exists(b_path)):
            continue
        a, b = Image.open(a_path).convert("RGB"), Image.open(b_path).convert("RGB")
        da, db = np.asarray(a).astype(int), np.asarray(b).astype(int)
        d = np.abs(da - db).max(axis=2)
        hist = np.bincount(d.ravel())
        print("%s%s: %d px, differing %d (%.2f%%), by 1 level %d, by more %d (%.3f%%), max %d" % (
            pose, suffix, d.size, (d > 0).sum(), 100.0 * (d > 0).mean(), hist[1] if len(hist) > 1 else 0,
            (d > 1).sum(), 100.0 * (d > 1).mean(), d.max()))
        half = (a.width // 2, a.height // 2)
        row([labelled(a.resize(half, Image.LANCZOS), "dev"),
             labelled(b.resize(half, Image.LANCZOS), "lattice texture (this branch)")]
            ).save(os.path.join(out, "%s%s-side.png" % (pose, suffix)))
        y, x = np.unravel_index(np.argmax(d), d.shape)
        s = 96
        x0 = int(min(max(x - s // 2, 0), a.width - s))
        y0 = int(min(max(y - s // 2, 0), a.height - s))
        box = (x0, y0, x0 + s, y0 + s)
        dm = np.zeros(d.shape, np.uint8)
        dm[d == 1] = 110
        dm[d > 1] = 255
        dimg = Image.fromarray(dm).convert("RGB")
        z = (s * 4, s * 4)
        row([labelled(a.crop(box).resize(z, Image.NEAREST), "dev, 4x"),
             labelled(b.crop(box).resize(z, Image.NEAREST), "lattice texture, 4x"),
             labelled(dimg.crop(box).resize(z, Image.NEAREST), "differs: grey 1 level, white more")]
            ).save(os.path.join(out, "%s%s-worst-4x.png" % (pose, suffix)))


if __name__ == "__main__":
    main(*sys.argv[1:])
