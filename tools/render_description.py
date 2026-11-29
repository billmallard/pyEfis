#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Render an instrument description to a PNG, or print its display list (INS9).

Runs the device's own evaluator and QPainter painter offscreen, with no FIX
database: the state comes from the command line.

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python tools/render_description.py \\
        FILE.yaml --value 55 --flags live -o out.png [--span 300x300]
    ... --aux Min=0,Max=100,lowAlarm=10,lowWarn=25,highWarn=80,highAlarm=90
    ... --flags fail|old|bad|annunciate|live   --json   (print the display list)

A refused file renders the INVALID INSTRUMENT placeholder and prints the
refusals, as the device does.
"""

import argparse
import json
import sys
from pathlib import Path

_AUX = "Min=0,Max=100,lowAlarm=10,lowWarn=25,highWarn=80,highAlarm=90"


def parse_aux(text):
    out = {}
    for part in filter(None, (text or "").split(",")):
        k, _, v = part.partition("=")
        out[k.strip()] = None if v.strip().lower() == "none" else float(v)
    return out


def state_for(doc, value, flags, aux):
    st = {"value": value, "old": flags == "old", "bad": flags == "bad",
          "fail": flags == "fail", "annunciate": flags == "annunciate",
          "aux": aux}
    return {name: dict(st) for name in doc["inputs"]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file", type=Path)
    ap.add_argument("--value", type=float, default=55.0)
    ap.add_argument("--flags", default="live",
                    choices=["live", "old", "bad", "fail", "annunciate"])
    ap.add_argument("--aux", default=_AUX)
    ap.add_argument("--span", default="300x300")
    ap.add_argument("--option", action="append", default=[],
                    help="name=value, an instance option (true/false for a "
                         "boolean)")
    ap.add_argument("-o", "--output", type=Path)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    from pyefis.editor import instrument_description as idesc
    from pyefis.instruments.described import evaluate as ev

    w, h = (int(x) for x in args.span.lower().split("x"))
    doc, refusals = idesc.parse(args.file.read_bytes())
    if doc is not None:
        refusals += idesc.validate(doc, shipped_types=_shipped())
    options = {}
    for o in args.option:
        k, _, v = o.partition("=")
        options[k] = {"true": True, "false": False}.get(v.lower(), v)
    dl = None
    if refusals:
        for r in refusals:
            print(f"REFUSED {r}", file=sys.stderr)
    else:
        dl = ev.evaluate(doc, options, state_for(doc, args.value, args.flags,
                                                 parse_aux(args.aux)), (w, h))
        if args.json:
            print(json.dumps(dl, indent=1))
    if args.output:
        from PyQt6.QtGui import QGuiApplication, QImage, QPainter, QColor
        app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
        img = QImage(w, h, QImage.Format.Format_ARGB32)
        img.fill(QColor("#000000"))
        p = QPainter(img)
        if dl is None:
            from pyefis.instruments.described.widget import paint_invalid
            paint_invalid(p, w, h, str((doc or {}).get("type", "")),
                          refusals[0].rule)
        else:
            from pyefis.instruments.described.paint import paint
            paint(p, dl)
        p.end()
        img.save(str(args.output))
        del app
    return 1 if refusals else 0


def _shipped():
    try:
        from pyefis.editor.instrument_description import load_shipped_types
        return load_shipped_types()
    except Exception:
        return frozenset()


if __name__ == "__main__":
    sys.exit(main())
