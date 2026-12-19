#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Draw alt_badseed.yaml in each quality state with the device widget (INS14
evidence, AER-8435; see README.md).

The widget reads ALT through the in-memory FIX client; each state sets the
key's flags as fix-gateway would. Writes alt_<state>.png, the strip
alt_states.png and the 4x drum-window inset alt_drum_zoom.png beside this
file.

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src:. python docs/images/ins14/capture.py
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPAN = 480
STATES = [("live", {}), ("bad", {"bad": True}), ("old", {"old": True}),
          ("fail", {"fail": True})]


def main():
    import tests.mock_db.client
    import tests.mock_db.scheduler
    sys.modules["pyavtools.fix.client"] = tests.mock_db.client
    sys.modules["pyavtools.scheduler"] = tests.mock_db.scheduler
    import pyavtools.fix as fix
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QColor, QImage, QPainter
    from PyQt6.QtWidgets import QApplication, QWidget
    from pyefis.editor import instrument_description as idesc
    from pyefis.instruments.described.widget import DescribedInstrument
    app = QApplication.instance() or QApplication(sys.argv[:1])
    fix.initialize({"main": {"FixServer": "localhost", "FixPort": "3490"}})
    fix.db.define_item("ALT", "Altitude", "float", 0, 1000, "ft", 50000,
                       "Min,Max")
    fix.db.set_value("ALT", 700.0)
    doc, refusals = idesc.parse((HERE / "alt_badseed.yaml").read_bytes())
    refusals += idesc.validate(doc, shipped_types=frozenset())
    assert not refusals, refusals
    w = DescribedInstrument(None, doc)
    w.resize(SPAN, SPAN)
    item = fix.db.get_item("ALT")
    strip = QImage(SPAN * len(STATES), SPAN, QImage.Format.Format_ARGB32)
    sp = QPainter(strip)
    for i, (name, flags) in enumerate(STATES):
        for flag in ("old", "bad", "fail", "annunciate"):
            setattr(item, flag, flags.get(flag, False))
        img = QImage(SPAN, SPAN, QImage.Format.Format_ARGB32)
        img.fill(QColor("#000000"))
        w.render(img, flags=QWidget.RenderFlag.DrawChildren)
        img.save(str(HERE / f"alt_{name}.png"))
        sp.drawImage(SPAN * i, 0, img)
    sp.end()
    strip.save(str(HERE / "alt_states.png"))
    # The drum windows, live and fail, 4x nearest-neighbour: the gap between
    # a digit and its box is a few pixels.
    zoom = QImage(960, 240, QImage.Format.Format_ARGB32)
    zp = QPainter(zoom)
    for k, i in enumerate((0, 3)):
        zp.drawImage(480 * k, 0, strip.copy(170 + SPAN * i, 165, 120, 60)
                     .scaled(480, 240, transformMode=Qt.TransformationMode
                             .FastTransformation))
    zp.end()
    zoom.save(str(HERE / "alt_drum_zoom.png"))
    print("art images drawn:", w.art_renders, "for", len(STATES), "states")
    del app


if __name__ == "__main__":
    main()
