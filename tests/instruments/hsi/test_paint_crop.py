#  SPDX-License-Identifier: GPL-2.0-or-later
"""HSIPAINT1 (pyEfis#1096): the HSI's paint copies only the drawn part of its
widget-sized cache images (rose, overlay, readout shadow), and the colour
walk behind the source-tab label is memoised. Both must leave the frame
pixel-identical; these tests compare against the whole-image blits."""

import random

import pytest
from PyQt6.QtCore import QPointF, QRect
from PyQt6.QtGui import QColor, QImage

from pyefis.instruments import helpers


def _hsi(qtbot, w=432, h=425, **opts):
    from pyefis.instruments import hsi
    i = hsi.HSI(font_percent=0.05, cdi_enabled=True, gsi_enabled=True)
    opts = dict(dict(shadow_enabled=True, heading_bug_enabled=True,
                     track_indicator_enabled=True, readout_layout="top_panel"),
                **opts)
    for k, v in opts.items():
        setattr(i, k, v)
    qtbot.addWidget(i)
    i.resize(w, h)
    i.show()
    qtbot.waitExposed(i)
    return i


@pytest.mark.parametrize("layout", ["top_panel", "corners"])
def test_cropped_blits_match_whole_blits(fix, qtbot, layout):
    h = _hsi(qtbot, readout_layout=layout)
    # The crops must be in use, or this compares the whole blit with itself.
    assert h._blit_is_1to1(QPointF(0, 0), h.overlay, h.rect().size())
    for hdg in (0.0, 0.3, 37.0, 87.2, 133.75, 271.4, 359.8):
        h.setHeading(hdg)
        cropped = h.grab().toImage()
        h._blit_is_1to1 = lambda *a, **k: False      # every blit whole
        whole = h.grab().toImage()
        del h._blit_is_1to1
        assert cropped == whole, hdg


def test_rose_reach_box_holds_the_rotated_rose_at_every_heading(fix, qtbot):
    h = _hsi(qtbot)
    for i in range(0, 720, 7):
        h.setHeading(i * 0.5)
        img = h._rotated_rose_image()
        box = h._rose_reach_box(img.devicePixelRatio())
        drawn = helpers.opaque_rect(img)
        assert drawn is not None and box.contains(drawn), (i * 0.5, drawn, box)
    # and it is a real crop, not the whole widget
    assert box.width() * box.height() < 0.8 * h.width() * h.height()


def test_scaled_blit_is_not_cropped(fix, qtbot):
    h = _hsi(qtbot)
    img = QImage(h.width() * 2, h.height() * 2,
                 QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(2.0)
    assert not h._blit_is_1to1(QPointF(0, 0), img)
    assert not h._blit_is_1to1(QPointF(0.5, 0), h.overlay)
    assert h._blit_is_1to1(QPointF(-3, -3), h.overlay)


def _brute_rect(img):
    xs, ys = [], []
    for y in range(img.height()):
        for x in range(img.width()):
            if img.pixel(x, y) >> 24:
                xs.append(x)
                ys.append(y)
    if not xs:
        return None
    return QRect(min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)


def test_opaque_rect_matches_a_pixel_scan():
    rnd = random.Random(1096)
    for w in (1, 7, 8, 9, 17, 33):
        for _ in range(6):
            hgt = rnd.randint(1, 9)
            img = QImage(w, hgt, QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(0)
            for _ in range(rnd.randint(0, 3)):
                img.setPixel(rnd.randrange(w), rnd.randrange(hgt),
                             rnd.choice((0x01000000, 0x80402010, 0xFFFFFFFF)))
            assert helpers.opaque_rect(img) == _brute_rect(img), (w, hgt)


def _dev_darken(color, target_ratio, step=0.01):
    # darken_to_contrast before the memo, verbatim.
    bg = QColor(color)
    h, s, v, a = bg.getHsvF()
    vv = v
    while vv > 0.0:
        candidate = QColor.fromHsvF(h, s, vv, a)
        if helpers.contrast_ratio(candidate, bg) >= target_ratio:
            return candidate
        vv -= step
    return QColor.fromHsvF(h, s, 0.0, a)


def test_darken_memo_returns_what_the_walk_returns():
    for col in ("#ff00ff", "#00ff00", "#00ffff", QColor(200, 120, 40, 128)):
        want = _dev_darken(col, helpers.SOURCE_LABEL_MIN_CONTRAST)
        assert helpers.darken_to_contrast(col).getHsvF() == want.getHsvF()
        assert helpers.darken_to_contrast(col) == want
        assert helpers.darken_to_contrast(col) == want     # the memo's hit
    got = helpers.darken_to_contrast("#ff00ff")
    got.setRed(1)                                          # callers may mutate
    assert helpers.darken_to_contrast("#ff00ff").red() != 1
