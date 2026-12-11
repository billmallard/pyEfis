# A warn or alarm limit of 0 is a limit, in the bands and the value colour
# alike (BRF7, pyEfis #788). The value colour has always tested
# ``!= None`` (AbstractGauge.setColors); the bands tested truthiness, so a
# limit of 0 coloured the value but drew no band.

import pytest
from PyQt6.QtGui import QColor

from pyefis.instruments import gauges
from pyefis.instruments.gauges import arc as arc_module

# The range straddles 0 so a band from or to 0 has width.
LO, HI = -50, 50


def _zero_limit_key(fix, key, limit):
    """A key whose only limit is ``limit`` = 0."""
    fix.db.define_item(key, "Number", "float", LO, HI, "psi", 50000,
                       "Min,Max,highWarn,highAlarm,lowWarn,lowAlarm")
    item = fix.db.get_item(key)
    item.set_aux_value("Min", LO)
    item.set_aux_value("Max", HI)
    item.set_aux_value(limit, 0)
    item.bad = item.fail = item.old = False
    # Past the limit: below it for a low limit, above it for a high one.
    fix.db.set_value(key, -10 if limit.startswith("low") else 10)
    return key


def _gauge(cls, fix, qtbot, limit, size):
    w = cls()
    w.setDbkey(_zero_limit_key(fix, "ZERO" + limit.upper(), limit))
    w.setupGauge()
    qtbot.addWidget(w)
    w.resize(*size)
    w.show()
    qtbot.waitExposed(w)
    w.resizeEvent(None)
    return w


def _band_colour(limit, w):
    return QColor(w.alarm_good_color if "Alarm" in limit
                  else w.warn_good_color)


LIMITS = ["lowAlarm", "lowWarn", "highAlarm", "highWarn"]


@pytest.mark.parametrize("limit", LIMITS)
def test_horizontal_bar_draws_a_band_at_a_zero_limit(fix, qtbot, limit):
    w = _gauge(gauges.HorizontalBar, fix, qtbot, limit, (300, 200))
    assert getattr(w, limit) == 0
    assert w.valueColor == _band_colour(limit, w)
    img = w.grab().toImage()
    # A quarter of the way in from the limited end, clear of the pointer.
    x = w.width() * (0.15 if limit.startswith("low") else 0.85)
    y = w.barTop + w.barHeight / 2
    assert img.pixelColor(int(x), int(y)) == _band_colour(limit, w)


@pytest.mark.parametrize("limit", LIMITS)
def test_vertical_bar_draws_a_band_at_a_zero_limit(fix, qtbot, limit):
    w = _gauge(gauges.VerticalBar, fix, qtbot, limit, (100, 300))
    assert getattr(w, limit) == 0
    assert w.valueColor == _band_colour(limit, w)
    img = w.grab().toImage()
    x = w.barLeft + w.barWidth / 2
    frac = 0.15 if limit.startswith("low") else 0.85
    y = w.barBottom - w.barHeight * frac
    assert img.pixelColor(int(x), int(y)) == _band_colour(limit, w)


@pytest.mark.parametrize("limit", LIMITS)
def test_arc_draws_a_band_at_a_zero_limit(fix, qtbot, limit, monkeypatch):
    w = _gauge(gauges.ArcGauge, fix, qtbot, limit, (300, 200))
    assert getattr(w, limit) == 0
    assert w.valueColor == _band_colour(limit, w)
    arcs = []
    real = arc_module.drawCircle

    def spy(p, x, y, r, start, span):
        arcs.append((p.pen().color(), span))
        real(p, x, y, r, start, span)

    monkeypatch.setattr(arc_module, "drawCircle", spy)
    w.grab()
    # 0 is mid-range, so the band is half the sweep.
    half = w.sweepAngle / 2
    band = [abs(span) for colour, span in arcs
            if colour == _band_colour(limit, w)]
    assert any(span == pytest.approx(half) for span in band), arcs


@pytest.mark.parametrize("cls", [gauges.HorizontalBar, gauges.VerticalBar,
                                 gauges.ArcGauge])
def test_an_unset_limit_still_draws_no_band(fix, qtbot, cls, monkeypatch):
    """None, not 0, is "no limit": a key with no limits stays all green."""
    fix.db.define_item("NOLIM", "Number", "float", LO, HI, "psi", 50000,
                       "Min,Max,highWarn,highAlarm,lowWarn,lowAlarm")
    item = fix.db.get_item("NOLIM")
    item.set_aux_value("Min", LO)
    item.set_aux_value("Max", HI)
    item.bad = item.fail = item.old = False
    fix.db.set_value("NOLIM", 10)
    w = cls()
    w.setDbkey("NOLIM")
    w.setupGauge()
    qtbot.addWidget(w)
    w.resize(300, 200)
    w.show()
    qtbot.waitExposed(w)
    w.resizeEvent(None)
    assert (w.lowWarn, w.lowAlarm, w.highWarn, w.highAlarm) == (None,) * 4
    img = w.grab().toImage()
    for colour in (w.warn_good_color, w.alarm_good_color):
        c = QColor(colour)
        hit = any(img.pixelColor(x, y) == c
                  for x in range(0, img.width(), 2)
                  for y in range(0, img.height(), 2))
        assert not hit, f"{cls.__name__} drew {colour} with no limit set"
