"""Build sheet.png from the X-Plane run's frames (left half of each, 1:2).

    python docs/images/aer7591_nav_radio/bench_run1/make_sheet.py
"""
import os

from PIL import Image, ImageDraw, ImageFont

O = os.path.dirname(os.path.abspath(__file__))
CELLS = [
    ("00_start", "start: NAV1 108.70 / 112.35"),
    ("D", "D: knob dials 113.80"),
    ("E", "E: glass flip-flop NAV1"),
    ("F", "F: ident GVO, VOR tag"),
    ("G", "G: knob push swaps"),
    ("I", "I: sim tunes RZS 114.90"),
]
W, H, CAP = 480, 540, 34

sheet = Image.new("RGB", (3 * W, 2 * (H + CAP)), "black")
font = ImageFont.load_default(size=22)
draw = ImageDraw.Draw(sheet)
for i, (name, caption) in enumerate(CELLS):
    frame = Image.open(os.path.join(O, "frames", "case_" + name + ".png")).convert("RGB")
    frame = frame.crop((0, 0, 960, 1080)).resize((W, H), Image.LANCZOS)
    x, y = (i % 3) * W, (i // 3) * (H + CAP)
    draw.text((x + 10, y + 5), caption, fill="white", font=font)
    sheet.paste(frame, (x, y + CAP))
sheet.save(os.path.join(O, "sheet.png"))
