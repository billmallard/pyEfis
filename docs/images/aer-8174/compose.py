"""Contact sheets and luminance metrics for the SVSSUN1 renders (AER-8174).

Run from the directory holding render.sh's out/ frames and times.txt:
    python3 compose.py out
Writes sheet_<scene>.png here and prints the metrics table in the finding.
"""
import sys

import numpy as np
from PIL import Image, ImageDraw

SCENES = ("coastal", "mountains", "approach", "final")
LIGHTS = ("fixed", "morning", "noon", "afternoon", "dusk")
W, H = 400, 300


def classify(a):
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
    sky = (b > r + 40) & (b > g)                     # sky and water
    haz = (((r > g + 50) & (r > 110))                # amber / red
           | ((r > 110) & (b > 90) & (g < r - 50)))  # magenta
    ground = ~sky & ~haz
    ground[: a.shape[0] // 2] = False                # lower half only
    return luma, ground, haz


def main(src):
    times = {}
    for line in open("times.txt"):
        n, lab, utc, az, el = line.split()
        times[(n, lab)] = (utc, az, el)
    print("| scene | light | UTC | ground luma | lower-half luma std "
          "| hazard px | hazard luma |")
    print("|---|---|---|---|---|---|---|")
    for sc in SCENES:
        sheet = Image.new("RGB", (W * len(LIGHTS), H + 24), "black")
        d = ImageDraw.Draw(sheet)
        for i, lab in enumerate(LIGHTS):
            im = Image.open(f"{src}/{sc}_{lab}.png").convert("RGB")
            sheet.paste(im.resize((W, H), Image.LANCZOS), (i * W, 24))
            if lab == "fixed":
                cap, utc = "fixed light (az 315, el 54.7)", "-"
            else:
                utc, az, el = times[(sc, lab)]
                cap = f"{lab}: sun az {az}, el {el}"
            d.text((i * W + 6, 6), cap, fill="white")
            a = np.asarray(im).astype(float)
            luma, ground, haz = classify(a)
            print(f"| {sc} | {lab} | {utc} | {luma[ground].mean():.1f} "
                  f"| {luma[a.shape[0] // 2:].std():.1f} | {haz.sum()} "
                  f"| {luma[haz].mean():.1f} |")
        sheet.save(f"sheet_{sc}.png", optimize=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "out")
