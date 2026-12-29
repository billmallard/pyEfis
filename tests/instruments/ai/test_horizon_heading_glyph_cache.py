"""AIGLYPH1 (pyEfis#1095): the horizon heading labels draw with a pure
translate, so Qt's GL paint engine keeps one glyph cache for them.

The labels used to be drawn upright by rotating the rolled frame back by
+roll. That leaves the painter's m11/m22 at 1 +/- an ulp at most bank angles.
QTransform counts that as a translate, but the GL engine builds its glyph-cache
key with QTransform.fromScale(|m11|, |m22|), which keeps the ulp and compares
exactly, and Qt keeps four caches per font. On the Pi 5 each new key refilled
the glyph texture while the GPU still read it: every V3D "Blocking on resource
BO for bo map" FRAME1 caught (docs/perf/frame1/README.md).
"""
import math

import pytest
from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QImage, QPainter, QTransform

from pyefis.instruments.ai import AI

FPM_KEYS = ("VS", "GS", "TRACK", "HEAD")
ROLLS = [r / 10.0 for r in range(-300, 301, 7)]   # -30..+30 deg, 0.7 steps


class _Recorder(QPainter):
    """Records the transform and point of every label drawText."""

    def __init__(self, device):
        super().__init__(device)
        self.texts = []

    def drawText(self, *args):
        if isinstance(args[0], QPointF):
            self.texts.append((self.transform(), QPointF(args[0]), args[1]))
        return super().drawText(*args)


def _widget(fix, qtbot):
    for key in ("PITCH", "ROLL", "ALAT", "TAS") + FPM_KEYS:
        item = fix.db.get_item(key)
        item.old = item.bad = item.fail = False
    w = AI()
    qtbot.addWidget(w)
    w.resize(400, 300)
    w.show()
    qtbot.waitExposed(w)
    for k in FPM_KEYS:
        w._fpm_fail[k] = False
    w.horizon_heading_marks = True
    w._fpm_head = 87.0
    w._pitchAngle = 3.0
    return w


def _labels(w, roll):
    w._rollAngle = roll
    img = QImage(w.width(), w.height(), QImage.Format.Format_ARGB32_Premultiplied)
    p = _Recorder(img)
    try:
        w._draw_horizon_heading(p, w.width(), w.height())
    finally:
        p.end()
    return p.texts


def test_every_label_draws_with_an_exact_identity_linear_part(fix, qtbot):
    w = _widget(fix, qtbot)
    drawn = 0
    for roll in ROLLS:
        for t, _pt, lbl in _labels(w, roll):
            drawn += 1
            assert (t.m11(), t.m12(), t.m21(), t.m22()) == (1.0, 0.0, 0.0, 1.0), (
                roll, lbl)
            # The key Qt's GL engine builds for this draw is the identity one.
            key = QTransform.fromScale(abs(t.m11()), abs(t.m22()))
            assert key.type() == QTransform.TransformationType.TxNone
    assert drawn > len(ROLLS)   # control: labels were drawn at every roll


def test_labels_land_where_the_rotate_back_put_them(fix, qtbot):
    """No visible change: each label's origin maps to the same device point
    the old translate(x, y) + rotate(roll) gave, within float noise."""
    w = _widget(fix, qtbot)
    w_px, h_px = w.width(), w.height()
    for roll in (-25.0, -7.3, 0.0, 12.9, 30.0):
        labels = _labels(w, roll)
        assert labels
        rolled = QTransform()
        rolled.translate(w_px / 2.0, h_px / 2.0 - w._horizon_offset_px())
        rolled.rotate(-roll)
        for t, pt, lbl in labels:
            new = t.map(pt)
            # Invert the anchor out of the new transform, rebuild the old one.
            anchor = QPointF(t.dx(), t.dy())
            local, ok = rolled.inverted()
            assert ok
            a = local.map(anchor)
            # The anchor is the tick top on the rolled horizon line.
            ppd = getattr(w, "pixelsPerDeg", h_px / w.pitchDegreesShown)
            assert a.y() == pytest.approx(
                w._pitch_px(w._pitchAngle, ppd) - w.horizon_heading_tick_length)
            old = QTransform(rolled)
            old.translate(a.x(), a.y())
            old.rotate(roll)
            was = old.map(pt)
            assert math.hypot(new.x() - was.x(), new.y() - was.y()) < 1e-9, lbl

