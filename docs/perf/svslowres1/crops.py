#!/usr/bin/env python3
"""SVSLOWRES1 (AER-9540): the look at each scale, side by side.

    python3 docs/perf/svslowres1/crops.py <pi runs dir> docs/perf/svslowres1/captures

Each look-* run parked the aircraft (FEED_KEYS=parked) at one pose and grim
grabbed HDMI-A-2 three times; grab3 is used. grim on the Pi writes
RGB565-quantised pixels, so grabs are compared with each other, never with
absolute values. Per pose: the AI's area (the left 1248 x 1200) at half size
under each configuration, and one detail enlarged 3x nearest-neighbour.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

CONFIGS = [("dev", "dev (full resolution, 4x MSAA)"),
           ("s100", "this branch, default (1.0)"),
           ("s85", "render_scale 0.85"),
           ("s70", "render_scale 0.7"),
           ("s50", "render_scale 0.5")]
AI = (0, 0, 1248, 1200)
# The detail per pose: the ridge line and the hazard-band edges (ridge); the
# relief, a road and an airport flag in the near field (peaks).
DETAIL = {"ridge": (420, 380, 740, 620), "peaks": (600, 480, 920, 720)}
SCALE = 3


def font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    try:
        import matplotlib
        return ImageFont.truetype(os.path.join(os.path.dirname(matplotlib.__file__),
                                               "mpl-data", "fonts", "ttf", "DejaVuSans.ttf"), size)
    except Exception:
        return ImageFont.load_default()


def label(im, text):
    out = Image.new("RGB", (im.width, im.height + 34), (255, 255, 255))
    out.paste(im, (0, 34))
    ImageDraw.Draw(out).text((8, 6), text, fill=(0, 0, 0), font=font(20))
    return out


def sheet(tiles, cols):
    w, h = tiles[0].size
    rows = (len(tiles) + cols - 1) // cols
    out = Image.new("RGB", (cols * w + (cols - 1) * 8, rows * h + (rows - 1) * 8), (255, 255, 255))
    for i, t in enumerate(tiles):
        out.paste(t, ((i % cols) * (w + 8), (i // cols) * (h + 8)))
    return out


def main():
    runs, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    for pose, box in DETAIL.items():
        tiles_ai, tiles_det = [], []
        for key, text in CONFIGS:
            p = os.path.join(runs, "pi5-look-%s-%s" % (pose, key), "grab3.png")
            if not os.path.exists(p):
                print("missing", p)
                continue
            im = Image.open(p).convert("RGB")
            ai = im.crop(AI)
            ai.save(os.path.join(out, "%s-%s.png" % (pose, key)), optimize=True)
            tiles_ai.append(label(ai.resize((AI[2] // 2, AI[3] // 2), Image.Resampling.LANCZOS), text))
            det = im.crop(box)
            det = det.resize((det.width * SCALE, det.height * SCALE), Image.Resampling.NEAREST)
            tiles_det.append(label(det, text))
        if not tiles_ai:
            continue
        for name, tiles, cols in (("%s-ai.png" % pose, tiles_ai, 3),
                                  ("%s-detail-%dx.png" % (pose, SCALE), tiles_det, 3)):
            s = sheet(tiles, cols)
            s.save(os.path.join(out, name), optimize=True)
            print(name, s.size)


if __name__ == "__main__":
    main()
