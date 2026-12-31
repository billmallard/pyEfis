#!/usr/bin/env python3
"""SVSMSAA1 (AER-9539): the captures side by side. GPUSPLIT1's crops.py with
this item's variants, and a second detail on the symbology.

    python3 docs/perf/svsmsaa1/crops.py <pi runs dir> docs/perf/svsmsaa1/captures

Each cap-* run held the aircraft still (FEED_KEYS=parked) and grim grabbed
HDMI-A-2 three times; grab3 is used. grim on the Pi writes RGB565-quantised
pixels, so compare grabs to each other, never to absolute values. For each
lever: the AI's whole area at half size, and one detail (the coast at the
horizon, 480x320 px) enlarged 2x nearest-neighbour, beside the base.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

LEVERS = [("base", "dev as it is (4x MSAA over everything)"),
          ("split", "terrain single-sample, symbology 4x"),
          ("split-fxaa", "terrain single-sample + edge filter, symbology 4x"),
          ("msaa1", "msaa_samples 1 (MSAA off for the whole AI)")]
AI = (0, 0, 1248, 1200)          # the AI's 130 of 200 columns, full height
DETAIL = (760, 360, 1240, 680)   # the coastline at the horizon
SYMB = (400, 110, 880, 430)      # the bank scale's ticks, the roll pointer, the horizon line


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


def main():
    runs, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    tiles_ai, tiles_det, tiles_sym = [], [], []
    for key, text in LEVERS:
        p = os.path.join(runs, "pi5-cap-%s" % key, "grab3.png")
        if not os.path.exists(p):
            print("missing", p)
            continue
        im = Image.open(p).convert("RGB")
        ai = im.crop(AI).resize((AI[2] // 2, AI[3] // 2), Image.Resampling.LANCZOS)
        det = im.crop(DETAIL)
        det = det.resize((det.width * 2, det.height * 2), Image.Resampling.NEAREST)
        tiles_ai.append(label(ai, text))
        tiles_det.append(label(det, text))
        sym = im.crop(SYMB)
        tiles_sym.append(label(sym.resize((sym.width * 2, sym.height * 2), Image.Resampling.NEAREST), text))
    for name, tiles, cols in (("levers-ai.png", tiles_ai, 2), ("levers-detail-2x.png", tiles_det, 2),
                              ("levers-symbology-2x.png", tiles_sym, 2)):
        w, h = tiles[0].size
        rows = (len(tiles) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * w + (cols - 1) * 8, rows * h + (rows - 1) * 8), (255, 255, 255))
        for i, t in enumerate(tiles):
            sheet.paste(t, ((i % cols) * (w + 8), (i // cols) * (h + 8)))
        sheet.save(os.path.join(out, name), optimize=True)
        print(name, sheet.size)


if __name__ == "__main__":
    main()
