# Builds the wiki images from the captures. Run from the pyEfis root with the
# configurator captures in SHOTS (capture.mjs) and the offscreen renders of
# map_dial.yaml there too (see README.md).
import os, shutil, sys
from PIL import Image
SHOTS, OUT = sys.argv[1], sys.argv[2]
EV = "docs/evidence/ins9_described_instruments/"

def strip(imgs, gap=8, bg=(40, 40, 40)):
    h = max(i.height for i in imgs); w = sum(i.width for i in imgs) + gap * (len(imgs) - 1)
    s = Image.new("RGB", (w, h), bg); x = 0
    for i in imgs:
        s.paste(i.convert("RGB"), (x, (h - i.height) // 2)); x += i.width + gap
    return s

strip([Image.open(EV + f"beelink_{n}.png").crop((10, 15, 465, 470))
       for n in ["1_live", "2_bad", "4_highwarn", "5_fail", "6_old"]]).save(f"{OUT}/device_states.png")
Image.open(EV + "offscreen_oil_live_fail_bad_invalid.png").crop((930, 0, 1230, 300)).save(f"{OUT}/invalid_placeholder.png")
strip([Image.open(f"{SHOTS}/map_{n}.png") for n in ["24_live", "29.5_live", "24_bad", "24_fail"]]).save(f"{OUT}/map_dial_states.png")
strip([Image.open(f"{SHOTS}/cfg_oil_{n}.png") for n in ["live", "bad", "old", "failed"]]).save(f"{OUT}/configurator_preview_states.png")
for a, b in [("cfg_palette", "configurator_palette"), ("cfg_props_preview", "configurator_properties"),
             ("cfg_refused", "configurator_refused")]:
    shutil.copy(f"{SHOTS}/{a}.png", f"{OUT}/{b}.png")
