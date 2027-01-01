#!/usr/bin/env python3
"""MAPGL1 (AER-9468): the record's pictures from one mapgrab.py batch.

    python3 crops.py <grabs dir> <out dir>

<grabs dir> holds dev/, gl/, gls/ and glt/ (one bench, one batch). Writes:
  frames.png   track up, standard style, t = 12.5 s: dev | prototype | turn mode, full size
  labels.png   the same three, 4x (nearest neighbour) around KSBA's labels
  chart.png    track up, VFR style, t = 12.5 s: dev (nearest-pixel turn) | prototype with
               gl_smooth (the GPU filters the turned chart), 4x (nearest neighbour)
  diff.png     dev against the prototype, track up, standard: white over 8 levels,
               grey 1-8 levels, black identical
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

top, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)


def load(tree, name, t="012.50"):
    return Image.open(os.path.join(top, tree, name, "t%s.png" % t)).convert("RGB")


def strip(images, labels, scale=1, box=None):
    ims = []
    for im in images:
        if box:
            im = im.crop(box)
        if scale != 1:
            im = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
        ims.append(im)
    gap, bar = 6, 22
    w = sum(i.width for i in ims) + gap * (len(ims) - 1)
    h = max(i.height for i in ims) + bar
    canvas = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(canvas)
    x = 0
    for im, lab in zip(ims, labels):
        canvas.paste(im, (x, bar))
        d.text((x + 4, 4), lab, fill=(0, 0, 0))
        x += im.width + gap
    return canvas


std = "tu-standard-fresh"
dev, gl, glt = load("dev", std), load("gl", std), load("glt", std)
strip([dev, gl, glt], ["dev", "prototype (window layers on the GPU)", "turn mode (5 deg steps)"]).save(
    os.path.join(out, "frames.png"))
# KSBA's labels sit left of and above ownship (331, 272) in this frame.
box = (250, 180, 420, 290)
strip([dev, gl, glt], ["dev", "prototype", "turn mode"], scale=4, box=box).save(os.path.join(out, "labels.png"))
vfr = "tu-vfr-fresh"
cbox = (60, 330, 230, 440)
strip([load("dev", vfr), load("gls", vfr)], ["dev: nearest-pixel turn", "prototype, gl_smooth: GPU-filtered turn"],
      scale=4, box=cbox).save(os.path.join(out, "chart.png"))
a = np.asarray(dev).astype(int)
b = np.asarray(gl).astype(int)
d = np.abs(a - b).max(axis=2)
m = np.where(d > 8, 255, np.where(d > 0, 110, 0)).astype(np.uint8)
Image.fromarray(m).save(os.path.join(out, "diff.png"))
print("wrote", sorted(os.listdir(out)))
