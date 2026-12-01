#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Evidence renders for the ADF bearing pointer (ADF2, AER-7013, pyEfis#629).

Renders the HSI at the Pi 5 panel's size (as tools/render_hsi_bearing_evidence.py)
with `bearing2_source: adf1`, pointer 1 on VOR1 beside it, and the CDI on GPS.
The scene is 15 NM north-west of Hunter Liggett NDB (HGT, 209 kHz, NASR 2613),
heading 130: the ADF needle points at HGT, a little right of the nose.

Rows are the receiver states: ADF (station heard), no station (ADF1BRG bad, the
400 kHz detune), tuned to HGT but not heard (the amber ident), ANT, and OFF.
Columns are heading_up and arc (north_up and track_up are going away under
HSIO1, pyEfis#687). Pointers are turned on by real
taps on the BRG tab, and the script asserts each state before it saves: what
the tap wrote to BRG2SRC (4), the label text, whether the needle is drawn, and
the looked-up ident. A render that does not show the behaviour fails.

The ident comes from the navaids pack given with --navaids: the nearest NDB on
the tuned frequency within 75 NM. The 2613 pack has four NDBs on 209 kHz
(GF, HGT, ITR, ZFP), so the nearest one is what is being chosen.

Writes ``sheet_1x.png`` and ``labels_zoom4x.png`` (the pointer-2 label of each
state, nearest-neighbour 4x, so the lighter ident can be seen; the first row is
the ident at the old alpha 150, for comparison).

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 tools/render_hsi_adf_evidence.py \\
        --navaids navaids.sqlite [--font DejaVuSans.ttf] OUTDIR
"""

import argparse
import math
import os
import sys
import time

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _REPO_ROOT)
sys.path.insert(0, os.path.join(_REPO_ROOT, "src"))

from tools import render_instrument as ri  # noqa: E402  (installs the mock FIX db)

import pyavtools.fix as fix  # noqa: E402
from PyQt6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

PANEL_W, PANEL_H, COLS, ROWS = 1920, 1200, 200, 110
HSI_W, HSI_H = round(45 * PANEL_W / COLS), round(39 * PANEL_H / ROWS)

HGT = (35.96116666, -121.18916666)
HEAD = 130.0
MAGVAR = 13.0                 # east, near HGT: true bearing minus this is magnetic
# Aircraft 15 NM from HGT on the 310 true radial, heading 130 magnetic.
_D = 15.0 / 60.0
LAT = HGT[0] + _D * math.cos(math.radians(310.0))
LON = HGT[1] + _D * math.sin(math.radians(310.0)) / math.cos(math.radians(HGT[0]))
ADF_BRG = (130.0 - MAGVAR) % 360.0 + 4.0     # station a few degrees right of the nose
VOR1_BRG = 40.0

#: (row label, ADF1MODE, ADF1FREQ, ADF1BRG bad, expected label, needle, ident)
STATES = (
    ("ADF, HGT heard", 2, 209.0, False, "2 ADF 209", True, "HGT"),
    ("no station (400 kHz)", 2, 400.0, True, "2 ADF 400 X", False, ""),
    ("209 kHz, HGT not heard", 2, 209.0, True, "2 ADF 209 X", False, "HGT"),
    ("ANT", 1, 209.0, False, "2 ANT 209", False, "HGT"),
    ("OFF", 0, 209.0, True, "2 ADF OFF", False, ""),
)
ORIENTATIONS = ("heading_up", "arc")


def _settle(app, n=30):
    for _ in range(n):
        app.processEvents()
        time.sleep(0.01)


def _define(key, val, lo, hi, dtype="float"):
    fix.db.define_item(key, key, dtype, lo, hi, "", 50000, "")
    fix.db.set_value(key, val)
    it = fix.db.get_item(key)
    it.bad = it.fail = it.old = False
    return it


def _seed(mode, freq, bad):
    for key, val in (("HEAD", HEAD), ("HEADBUG", 140.0), ("COURSE", 125.0),
                     ("NAVSRC", 2.0), ("NAVTYPE", 0.0), ("CDI", 0.1),
                     ("TOFROM", 1.0), ("TRACKM", 132.0), ("GS", 110.0),
                     ("VOR1BRG", VOR1_BRG), ("ADF1BRG", ADF_BRG),
                     ("BRG1", 0.0), ("BRG2", 0.0)):
        _define(key, val, -1.0 if key == "CDI" else 0.0, 359.9)
    _define("BRG1SRC", 2.0, 0.0, 4.0)
    _define("BRG2SRC", 2.0, 0.0, 4.0)
    _define("ADF1FREQ", freq, 190.0, 1799.5)
    _define("ADF1MODE", mode, 0, 3, dtype="int")
    _define("LAT", LAT, -90.0, 90.0)
    _define("LONG", LON, -180.0, 180.0)
    return bad


def _route_bearings(adf_bad, mode):
    # The fix-gateway "select" stands in: BRGn follows its BRGnSRC, with the
    # source's flags (ADF1BRG fails in ANT and OFF, is bad with no station).
    src = {0.0: "VOR1BRG", 4.0: "ADF1BRG"}
    for n in (1, 2):
        sel = fix.db.get_item("BRG%dSRC" % n).value
        if sel not in src:
            continue
        fix.db.set_value("BRG%d" % n, fix.db.get_item(src[sel]).value)
        it = fix.db.get_item("BRG%d" % n)
        if src[sel] == "ADF1BRG":
            it.bad = adf_bad
            it.fail = mode in (0, 1)


def _tap(h, rect):
    x, y, w, hh = rect
    QTest.mouseClick(h.viewport(), Qt.MouseButton.LeftButton,
                     pos=QPoint(int(x + w * 0.5), int(y + hh * 0.5)))


def render(app, navaids, state, orientation, layout="top_panel", ident_alpha=None):
    from pyefis.instruments.hsi import HSI

    name, mode, freq, bad, want_label, want_needle, want_ident = state
    _seed(mode, freq, bad)
    host = QWidget()
    host.setStyleSheet("background: black")
    host.resize(HSI_W, HSI_H)
    h = HSI(host, cdi_enabled=True, gsi_enabled=True,
            font_family="DejaVu Sans Condensed")
    for k, v in dict(bg_opacity=30, heading_bug_enabled=True, needle_width=2,
                     track_indicator_enabled=True, shadow_enabled=True,
                     center_symbol="aircraft", source_auto_color=True,
                     readout_layout=layout, orientation=orientation,
                     bearing1_enabled=True, bearing2_enabled=True,
                     bearing2_source="adf1", navaid_db_path=navaids).items():
        setattr(h, k, v)
    if ident_alpha is not None:
        h._IDENT_ALPHA = ident_alpha
    h.setGeometry(0, 0, HSI_W, HSI_H)
    host.show()
    _settle(app, 50)
    h.viewport().repaint()
    _settle(app)
    sent = []
    for _ in range(3):                         # NONE -> BRG 1 -> BRG 2 -> BOTH
        before = fix.db.get_item("BRG2SRC").value
        if layout == "top_panel":
            _tap(h, h._brg_tab_rect)
        else:
            _tap(h, next(r for r in (h._brg_label_rect[1], h._brg_label_rect[2])
                         if r is not None))
        if fix.db.get_item("BRG2SRC").value != before:
            sent.append(fix.db.get_item("BRG2SRC").value)
        _route_bearings(bad, mode)
        h.viewport().repaint()
        _settle(app)
    assert h._bearing_tab_label() == "BOTH", h._bearing_tab_label()
    assert sent == [4.0], sent                 # the ADF pointer wrote ADF1 (4)
    label, invalid = h._bearing_corner_label(2)
    assert label == want_label, (name, orientation, label)
    assert h._bearing_visible(2) is want_needle, (name, orientation)
    if want_needle and orientation == "arc":
        assert h._arc_in_sector(h._brg[2])
    assert h._bearing_ident(2) == want_ident, (name, h._bearing_ident(2))
    assert h._bearing_corner_label(1) == ("1 VOR1", False)
    assert h._brg_label_rect[2] is not None    # the readout is drawn
    img = host.grab().toImage()
    rect = h._brg_label_rect[2]
    host.close()
    return img, rect


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--navaids", required=True)
    ap.add_argument("--font", help="a TTF to register when DejaVu is not installed")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    ri._load_fonts()
    if a.font:
        fid = QFontDatabase.addApplicationFont(a.font)
        fam = QFontDatabase.applicationFontFamilies(fid)[0]
        for req in ("DejaVu Sans Condensed", "DejaVu Sans"):
            QFont.insertSubstitution(req, fam)
    ri._setup_fix()
    import pyefis.hmi as hmi
    if hmi.actions is None:
        hmi.initialize({})

    cols = ORIENTATIONS
    imgs, rects = {}, {}
    for st in STATES:
        for col in cols:
            imgs[(st[0], col)], rects[(st[0], col)] = render(
                app, a.navaids, st, col)
    before = render(app, a.navaids, STATES[0], "heading_up", ident_alpha=150)

    pad, label_h = 16, 22
    font = QFont("DejaVu Sans")
    font.setPixelSize(13)
    sheet = QImage(pad + len(cols) * (HSI_W + pad),
                   pad + len(STATES) * (label_h + HSI_H + pad),
                   QImage.Format.Format_RGB32)
    sheet.fill(QColor(40, 40, 40))
    p = QPainter(sheet)
    p.setFont(font)
    p.setPen(QColor(230, 230, 230))
    for r, st in enumerate(STATES):
        y = pad + r * (label_h + HSI_H + pad) + label_h
        for c, col in enumerate(cols):
            x = pad + c * (HSI_W + pad)
            p.drawText(x, y - 6, "%s: %s" % (st[0], col))
            p.drawImage(x, y, imgs[(st[0], col)])
    p.end()
    sheet.save(os.path.join(a.outdir, "sheet_1x.png"))

    z = 4
    crops = []
    x, y, w, hh = before[1]
    crops.append(("before: ident at alpha 150",
                  before[0].copy(QRect(int(x), int(y), int(w), int(hh)))))
    for st in STATES:
        x, y, w, hh = rects[(st[0], "heading_up")]
        b = QRect(int(x), int(y), int(w), int(hh)).intersected(QRect(0, 0, HSI_W, HSI_H))
        crops.append((st[0], imgs[(st[0], "heading_up")].copy(b)))
    cw = max(i.width() for _n, i in crops) * z
    ch = max(i.height() for _n, i in crops) * z
    zoom = QImage(pad + cw + pad, pad + len(crops) * (label_h + ch + pad),
                  QImage.Format.Format_RGB32)
    zoom.fill(QColor(40, 40, 40))
    p = QPainter(zoom)
    p.setFont(font)
    p.setPen(QColor(230, 230, 230))
    for i, (name, img) in enumerate(crops):
        y = pad + i * (label_h + ch + pad) + label_h
        p.drawText(pad, y - 6, name)
        p.drawImage(pad, y, img.scaled(img.width() * z, img.height() * z,
                                       Qt.AspectRatioMode.IgnoreAspectRatio,
                                       Qt.TransformationMode.FastTransformation))
    p.end()
    zoom.save(os.path.join(a.outdir, "labels_zoom4x.png"))
    print("hsi %dx%d, aircraft %.5f %.5f, %d renders -> %s"
          % (HSI_W, HSI_H, LAT, LON, len(imgs), a.outdir))


if __name__ == "__main__":
    main()
