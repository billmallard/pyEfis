"""Crop the HSI from each full-PFD grab and tile them 2x nearest-neighbour,
captioned. Usage: sheet.py <dir with the grabs> <font.ttf>"""
import os, sys
from PIL import Image, ImageDraw, ImageFont

D, FONT = sys.argv[1], sys.argv[2]
SCENES = [("lpv_armed", "LPV armed (FPLAPR 1)"), ("lpv", "LPV active"),
          ("lnav_vnav", "LNAV/VNAV active"), ("lnav_plus_v", "LNAV+V active (advisory)"),
          ("lpv_flagged", "LPV held, vertical flag (FPLVFLGC 4)"),
          ("lnav_no_vert", "LNAV: no vertical data")]
BOX = (455, 640, 800, 1045)        # the HSI on the Beelink PFD, 1920x1080
S = 2
w, h = BOX[2] - BOX[0], BOX[3] - BOX[1]
f = ImageFont.truetype(FONT, 30)
sheet = Image.new("RGB", (3 * w * S, 2 * (h * S + 48)), "black")
d = ImageDraw.Draw(sheet)
for i, (sc, lab) in enumerate(SCENES):
    im = Image.open(os.path.join(D, "pfd_" + sc + ".png")).convert("RGB").crop(BOX)
    im = im.resize((w * S, h * S), Image.NEAREST)
    x, y = (i % 3) * w * S, (i // 3) * (h * S + 48)
    d.text((x + 12, y + 8), lab, fill="white", font=f)
    sheet.paste(im, (x, y + 48))
sheet.save(os.path.join(D, "vnav3_hsi_sheet_2x.png"))
