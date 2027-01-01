# The FUELQt.redDepth red band (FUELT2d, AER-8269; ruled on AER-8264).
# The gateway carries the depth of the 14 CFR 25.1553 red band below the
# calibrated zero as an aux; the configurator applies the rule. The gauge
# extends its scale down by that depth and paints the strip in the alarm
# colour. Absent, unset or 0 draws today's gauge.

import pytest
from PyQt6.QtGui import QColor

from pyefis.instruments import gauges
from pyefis.instruments.gauges import arc as arc_module

GAUGES = [gauges.VerticalBar, gauges.HorizontalBar, gauges.ArcGauge]
SIZES = {gauges.VerticalBar: (100, 300), gauges.HorizontalBar: (300, 200),
         gauges.ArcGauge: (300, 200)}
AUX = "Min,Max,lowWarn,lowAlarm,redDepth"
OLD_AUX = "Min,Max,lowWarn,lowAlarm"


def _tank(fix, key, aux=AUX, depth=None, low_alarm=None, value=20.0):
    """A 0-39 gal tank as fix-gateway defines FUELQt (database/misc.yaml)."""
    fix.db.define_item(key, "Fuel Quantity", "float", 0, 200, "gal", 50000,
                       aux)
    item = fix.db.get_item(key)
    item.set_aux_value("Min", 0)
    item.set_aux_value("Max", 39)
    if low_alarm is not None:
        item.set_aux_value("lowAlarm", low_alarm)
    if depth is not None:
        item.set_aux_value("redDepth", depth)
    item.bad = item.fail = item.old = False
    fix.db.set_value(key, value)
    return key


def _gauge(cls, fix, qtbot, key):
    w = cls()
    w.name = "L Fuel"
    w.setDbkey(key)
    w.setupGauge()
    qtbot.addWidget(w)
    w.resize(*SIZES[cls])
    w.show()
    qtbot.waitExposed(w)
    w.resizeEvent(None)
    return w


def _red(w):
    return QColor(w.alarm_good_color)


def test_set_aux_data_reads_red_depth_with_the_conversion(qtbot):
    w = gauges.VerticalBar()
    qtbot.addWidget(w)
    w.setAuxData({"Min": 0, "Max": 39, "redDepth": 4})
    assert w.redDepth == 4
    assert (w.lowRange, w.scaleLow) == (0, -4)
    # Litres: the depth converts as volume does.
    w.conversionFunction = lambda x: x * 3.78541
    w.setAuxData({"Min": 0, "Max": 39, "redDepth": 4})
    assert w.redDepth == pytest.approx(15.14164)
    assert w.scaleLow == pytest.approx(-15.14164)


@pytest.mark.parametrize("aux", [{}, {"redDepth": None}, {"redDepth": 0},
                                 {"redDepth": -2}])
def test_no_band_for_absent_unset_zero_or_negative(qtbot, aux):
    w = gauges.VerticalBar()
    qtbot.addWidget(w)
    w.setAuxData({"Min": 0, "Max": 39, "redDepth": 4})
    w.setAuxData(dict({"Min": 0, "Max": 39}, **aux))
    assert w.redDepth == 0
    assert w.scaleLow == w.lowRange == 0


@pytest.mark.parametrize("cls", GAUGES)
def test_scale_bottom_is_minus_red_depth(fix, qtbot, cls):
    w = _gauge(cls, fix, qtbot, _tank(fix, "FUELQ1", depth=4))
    assert w.scaleLow == -4
    assert w.highRange == 39
    # Zero, where FUELQn is floored, sits 4/43 of the scale from the bottom.
    assert w.interpolate(0, 43) == pytest.approx(4)
    assert w.interpolate(-4, 43) == pytest.approx(0)


def test_vertical_bar_paints_the_strip_red(fix, qtbot):
    w = _gauge(gauges.VerticalBar, fix, qtbot,
               _tank(fix, "FUELQ1", depth=4, value=0.0))
    img = w.grab().toImage()
    x = int(w.barLeft + w.barWidth / 2)
    strip = w.interpolate(0, w.barHeight)
    # Inside the strip: red. Just above zero, past the pointer: green.
    assert img.pixelColor(x, int(w.barBottom - strip / 2)) == _red(w)
    assert img.pixelColor(x, int(w.barBottom - strip - 8)) == QColor(
        w.safe_good_color)
    # The pointer at 0 sits on the strip's top edge, never inside it.
    y_pointer = w.barTop + (w.barHeight - w.interpolate(0, w.barHeight))
    assert y_pointer == pytest.approx(w.barBottom - strip)


def test_horizontal_bar_paints_the_strip_red(fix, qtbot):
    w = _gauge(gauges.HorizontalBar, fix, qtbot,
               _tank(fix, "FUELQ1", depth=4, value=20.0))
    img = w.grab().toImage()
    y = int(w.barTop + w.barHeight / 2)
    strip = w.interpolate(0, w.width())
    assert img.pixelColor(int(strip / 2), y) == _red(w)
    assert img.pixelColor(int(strip + 8), y) == QColor(w.safe_good_color)


def _arcs(w, monkeypatch):
    arcs = []
    real = arc_module.drawCircle

    def spy(p, x, y, r, start, span):
        arcs.append((QColor(p.pen().color()), start, span))
        real(p, x, y, r, start, span)

    monkeypatch.setattr(arc_module, "drawCircle", spy)
    w.grab()
    return arcs


def test_arc_paints_the_strip_red_and_green_stops_at_zero(fix, qtbot,
                                                          monkeypatch):
    w = _gauge(gauges.ArcGauge, fix, qtbot, _tank(fix, "FUELQ1", depth=4))
    arcs = _arcs(w, monkeypatch)
    band = w.sweepAngle * 4 / 43
    low_end = w.startAngle + w.sweepAngle
    red = [(s, span) for c, s, span in arcs if c == _red(w)]
    assert (low_end, pytest.approx(-band)) in red
    green = [(s, span) for c, s, span in arcs
             if c == QColor(w.safe_good_color)]
    # The green arc runs from the top of the scale down to zero, not past it.
    ((g_start, g_span),) = green
    assert g_start == w.startAngle
    assert g_start + g_span == pytest.approx(low_end - band)


@pytest.mark.parametrize("cls", GAUGES)
def test_low_alarm_band_still_drawn_beside_the_strip(fix, qtbot, cls,
                                                    monkeypatch):
    """With a builder lowAlarm of 6 gal the red runs from -4 to 6: the
    strip and the low-fuel band meet at zero."""
    w = _gauge(cls, fix, qtbot,
               _tank(fix, "FUELQ1", depth=4, low_alarm=6, value=20.0))
    assert w.lowAlarm == 6
    if cls is gauges.ArcGauge:
        arcs = _arcs(w, monkeypatch)
        spans = [span for c, s, span in arcs if c == _red(w)]
        assert pytest.approx(-w.sweepAngle * 10 / 43) in spans
        return
    img = w.grab().toImage()
    if cls is gauges.VerticalBar:
        x = int(w.barLeft + w.barWidth / 2)
        y = int(w.barBottom - w.interpolate(5, w.barHeight))
    else:
        x = int(w.interpolate(5, w.width()))
        y = int(w.barTop + w.barHeight / 2)
    assert img.pixelColor(x, y) == _red(w)


@pytest.mark.parametrize("cls", GAUGES)
@pytest.mark.parametrize("depth", [None, 0])
def test_no_band_draws_the_same_as_an_older_gateway(fix, qtbot, cls, depth):
    """A key without the aux (an older gateway) and one with redDepth
    unset or 0 draw byte-identical gauges, with no strip."""
    old = _gauge(cls, fix, qtbot, _tank(fix, "OLDQ", aux=OLD_AUX,
                                        low_alarm=6))
    new = _gauge(cls, fix, qtbot, _tank(fix, "NEWQ", depth=depth,
                                        low_alarm=6))
    assert old.redDepth == new.redDepth == 0
    assert old.scaleLow == new.scaleLow == 0
    assert old.grab().toImage() == new.grab().toImage()


@pytest.mark.parametrize("cls", GAUGES)
def test_the_band_follows_an_aux_change(fix, qtbot, cls):
    key = _tank(fix, "FUELQ2")
    w = _gauge(cls, fix, qtbot, key)
    before = w.grab().toImage()
    fix.db.get_item(key).set_aux_value("redDepth", 4)
    assert w.scaleLow == -4
    assert w.grab().toImage() != before
    fix.db.get_item(key).set_aux_value("redDepth", 0)
    assert w.scaleLow == 0
    assert w.grab().toImage() == before


# The zero mark (Bill on pyEfis#905, AER-8278): a thin line at zero, between
# the band and the builder's low red, that still shows past the pointer when
# the tank reads empty.

def _bright(c):
    # The pen colour, white; the test grab's window background is light grey.
    return min(c.red(), c.green(), c.blue()) > 250


@pytest.mark.parametrize("value", [20.0, 0.0])
def test_vertical_bar_marks_zero_past_the_pointer(fix, qtbot, value):
    w = _gauge(gauges.VerticalBar, fix, qtbot,
               _tank(fix, "FUELQ1", depth=4, low_alarm=6, value=value))
    img = w.grab().toImage()
    y = int(w.barBottom - w.interpolate(0, w.barHeight) - 0.5)
    # Outside the bar and past the pointer's end: background unless marked.
    assert w.lineLeft > 3
    assert img.pixelColor(2, y) == QColor(w.penColor)
    if value:
        # Across the red, between the band and lowAlarm.
        assert img.pixelColor(int(w.barLeft + w.barWidth / 2), y) == QColor(
            w.penColor)


@pytest.mark.parametrize("value", [20.0, 0.0])
def test_horizontal_bar_marks_zero_past_the_pointer(fix, qtbot, value):
    w = _gauge(gauges.HorizontalBar, fix, qtbot,
               _tank(fix, "FUELQ1", depth=4, low_alarm=6, value=value))
    img = w.grab().toImage()
    x = int(w.interpolate(0, w.width()))
    # Above the bar, past the pointer's top (barTop - 4).
    assert img.pixelColor(x, int(w.barTop - 5)) == QColor(w.penColor)
    if value:
        assert img.pixelColor(x, int(w.barTop + w.barHeight / 2)) == QColor(
            w.penColor)


@pytest.mark.parametrize("value", [20.0, 0.0])
def test_arc_marks_zero_past_the_needle(fix, qtbot, value):
    import math
    w = _gauge(gauges.ArcGauge, fix, qtbot,
               _tank(fix, "FUELQ1", depth=4, low_alarm=6, value=value))
    img = w.grab().toImage()
    a = math.radians(w.startAngle + w.sweepAngle * (1 - 4 / 43))
    r = w.arcRadius
    # Outside the band's outer edge and past the needle's tip (1.1 r).
    lo = max(r + w.r_height * 0.09 + 1, r * 1.1 + 2)
    hi = r + w.r_height * 0.09 + w.r_height * 0.06 - 1
    assert hi > lo
    hits = 0
    for i in range(5):
        rad = lo + (hi - lo) * i / 4
        x = w.arcCenter.x() + math.cos(a) * rad
        y = w.arcCenter.y() - math.sin(a) * rad
        if any(_bright(img.pixelColor(int(x) + dx, int(y) + dy))
               for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
            hits += 1
    assert hits == 5
