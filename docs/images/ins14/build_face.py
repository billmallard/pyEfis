#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Build alt_badseed.yaml: the Badseed altimeter (public domain) as art under
version 1 live parts. INS14 evidence (AER-8435); see README.md.

    python3 build_face.py Altimeter.art.json     # the INS12 converter's output

The art is the INS12 prototype converter's output with its `path` written as
`curve`. Left out, as in the INS12 composed image (art spec section 11): the
two red markers and the amber ALT badge, which B6 refuses (section 5); the
needle, its hub and counterweight, the printed drum digits and the printed
barometric setting, which are static values (section 6): the live pointer
and readout replace the first three, and nothing shows the setting. The live
parts are black, to read on this light face.

Added (our own work): a light dial disc beneath everything. The source leaves
the dial as a hole in its black plate, for the page behind it to show
through; on a black panel its black numerals would not show.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DIAL = {"cx": 196.47, "cy": 197.45, "r": 170, "fill": "#eeeeee"}
DROP = {2, 4, 17, 18, 31, 42, 43, 44, 55} | set(range(45, 53))

HEAD = """\
# INS14 evidence (AER-8435): the Badseed altimeter as described-instrument art.
# Source: https://commons.wikimedia.org/wiki/File:Altimeter.svg (Badseed,
# public domain), converted by the INS12 prototype (pyEfis branch
# aer-8331/ins12-prototype-pd, a35c35a2) and docs/images/ins14/build_face.py.
# One pointer revolution is 1000 ft, as the face's 0-9 dial prints it.

format: makerplane.instrument/1
type: user.alt_badseed
label: Altimeter (Badseed art)
family: scale_gauge

options:
  - {name: dbkey, kind: fixkey, default: ALT}

inputs:
  value: {option: dbkey}

canvas: {width: 393.94, height: 387.88}

scale:
  input: value
  range: {from: 0, to: 1000}
  angle: {start: 0, sweep: 360, center: {x: 196.47, y: 197.45}}
  clamp: true

"""

TAIL = """
draw:
  - pointer:
      pivot: {x: 196.47, y: 197.45}
      shape: [[-5, 20], [0, -130], [5, 20]]
      fill: "#000000"
  - circle: {cx: 196.47, cy: 197.45, r: 8, fill: "#000000"}
  - readout: {x: 188.7, y: 172, mask: "00000", size: 30, fill: "#000000", anchor: middle}
"""


def main(src):
    art = json.loads(Path(src).read_text())
    els = []
    for i, el in enumerate(art["art"]):
        if i in DROP:
            continue
        (kind, body), = el.items()
        els.append({("curve" if kind == "path" else kind): body})
    els.insert(0, {"circle": DIAL})
    lines = [HEAD, "art:\n  draw:\n"]
    for el in els:
        lines.append(f"    - {json.dumps(el, separators=(', ', ': '))}\n")
    out = HERE / "alt_badseed.yaml"
    out.write_text("".join(lines) + TAIL)
    sys.path.insert(0, str(ROOT / "src"))
    from pyefis.editor import instrument_description as idesc
    doc, refusals = idesc.parse(out.read_bytes())
    if doc is not None:
        refusals += idesc.validate(doc, shipped_types=frozenset())
    for r in refusals:
        print("REFUSED", r)
    print(out.name, len(els), "art elements,", out.stat().st_size, "bytes")
    return 1 if refusals else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
