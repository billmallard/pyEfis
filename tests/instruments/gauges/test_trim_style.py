# The trim look of the bar gauges (TRIMIND1, pyEfis#1019).
# TRIMP, TRIMR and TRIMY are where the trim is, -100 to 100, + nose up,
# + right wing down, + nose right (fix-gateway TRIMSRC1, doc/trim_keys.md).
# bar_style "trim" draws a dark scale with a neutral mark at 0, the takeoff
# band from the key's takeoffLow and takeoffHigh aux when both are set, and a
# pointer beside the scale. Failed or old, there is no pointer, only a red X:
# a pointer held at 0 would read neutral.

import pytest
from PyQt6.QtGui import QColor

from pyefis.instruments import gauges, helpers

GAUGES = [gauges.VerticalBar, gauges.HorizontalBar]
SIZES = {gauges.VerticalBar: (100, 300), gauges.HorizontalBar: (300, 120)}
AUX = "Min,Max,takeoffLow,takeoffHigh"


def _trim(fix, key="TRIMP", value=0.0, takeoff=None):
    """A trim key as fix-gateway defines it (database/trims.yaml)."""
    fix.db.define_item(key, "Pitch Trim", "float", -100, 100, "", 50000, AUX)
    item = fix.db.get_item(key)
    if takeoff is not None:
        item.set_aux_value("takeoffLow", takeoff[0])
        item.set_aux_value("takeoffHigh", takeoff[1])
    item.bad = item.fail = item.old = False
    fix.db.set_value(key, value)
    return key


def _gauge(cls, fix, qtbot, key, high="UP", low="DN"):
    w = cls()
    w.name = "TRIM"
    w.show_value = False
    w.show_units = False
    w.bar_style = "trim"
    w.high_label = high
    w.low_label = low
    w.setDbkey(key)
    qtbot.addWidget(w)
    w.resize(*SIZES[cls])
    w.show()
    qtbot.waitExposed(w)
    w.resizeEvent(None)
    return w


def _img(w):
    return w.grab().toImage()


def _at(img, point):
    return img.pixelColor(int(point[0]), int(point[1]))


def _pointer_sample(w):
    """A point well inside the pointer triangle."""
    poly = w.pointerPolygon()
    tip, b1, b2 = poly[0], poly[1], poly[2]
    return ((tip.x() + b1.x() + b2.x()) / 3, (tip.y() + b1.y() + b2.y()) / 3)


def _scale_point(w, value):
    """The middle of the scale's cross-section at ``value``."""
    if isinstance(w, gauges.VerticalBar):
        return (w.barLeft + w.barWidth / 2, w.valueY(value))
    return (w.valueX(value), w.barTop + w.barHeight / 2)


def _along(w, value):
    """Position along the scale, growing toward the high end."""
    if isinstance(w, gauges.VerticalBar):
        return -w.valueY(value)
    return w.valueX(value)


def _pointer_along(w):
    tip = w.pointerPolygon()[0]
    return -tip.y() if isinstance(w, gauges.VerticalBar) else tip.x()


# --- the aux ---

def test_set_aux_data_reads_the_takeoff_range(qtbot):
    w = gauges.VerticalBar()
    qtbot.addWidget(w)
    w.setAuxData({"Min": -100, "Max": 100, "takeoffLow": 10, "takeoffHigh": 30})
    w.lowRange, w.highRange = -100, 100
    assert (w.takeoffLow, w.takeoffHigh) == (10, 30)
    assert w.takeoffBand() == (10, 30)


@pytest.mark.parametrize("aux", [
    {},
    {"takeoffLow": 10},
    {"takeoffHigh": 30},
    {"takeoffLow": None, "takeoffHigh": None},
    {"takeoffLow": 30, "takeoffHigh": 10},
    {"takeoffLow": 10, "takeoffHigh": 10},
    {"takeoffLow": float("nan"), "takeoffHigh": 30},
    {"takeoffLow": 120, "takeoffHigh": 150},
])
def test_no_band_unless_both_ends_are_set_and_in_order(qtbot, aux):
    w = gauges.VerticalBar()
    qtbot.addWidget(w)
    w.lowRange, w.highRange = -100, 100
    w.setAuxData({"takeoffLow": 10, "takeoffHigh": 30})
    w.setAuxData(aux)          # a later report clears a band it no longer has
    assert w.takeoffBand() is None


def test_band_is_held_to_the_scale(qtbot):
    w = gauges.VerticalBar()
    qtbot.addWidget(w)
    w.lowRange, w.highRange = -100, 100
    w.setAuxData({"takeoffLow": -150, "takeoffHigh": 20})
    assert w.takeoffBand() == (-100, 20)


# --- fresh data ---

@pytest.mark.parametrize("cls", GAUGES)
def test_pointer_moves_toward_the_high_end_as_the_value_rises(fix, qtbot, cls):
    """Nose-up trim is positive TRIMP and moves the pointer toward UP, the
    top (or the right): the direction AP TRIM's caution names."""
    key = _trim(fix, value=0.0)
    w = _gauge(cls, fix, qtbot, key)
    assert _pointer_along(w) == pytest.approx(_along(w, 0))
    fix.db.set_value(key, 60.0)
    assert _pointer_along(w) == pytest.approx(_along(w, 60))
    assert _pointer_along(w) > _along(w, 0)
    fix.db.set_value(key, -60.0)
    assert _pointer_along(w) < _along(w, 0)


@pytest.mark.parametrize("cls", GAUGES)
def test_pointer_is_held_to_the_scale_ends(fix, qtbot, cls):
    key = _trim(fix, value=0.0)
    w = _gauge(cls, fix, qtbot, key)
    w.setValue(250.0)          # a writer past its stops
    assert _pointer_along(w) == pytest.approx(_along(w, 100))


@pytest.mark.parametrize("cls", GAUGES)
def test_fresh_draws_the_pointer_and_the_neutral_mark(fix, qtbot, cls):
    w = _gauge(cls, fix, qtbot, _trim(fix, value=50.0))
    img = _img(w)
    assert _at(img, _pointer_sample(w)) == QColor(w.pen_good_color)
    assert _at(img, _scale_point(w, 0)) == QColor(w.text_good_color)
    # The scale is dark, not the bar's green.
    assert _at(img, _scale_point(w, -50)) == helpers.TRIM_SCALE_COLOR
    # No red X on live data.
    assert _at(img, _scale_point(w, 1)) != helpers.FAILED_TAPE_X_COLOR


@pytest.mark.parametrize("cls", GAUGES)
def test_takeoff_band_is_green_where_set(fix, qtbot, cls):
    w = _gauge(cls, fix, qtbot, _trim(fix, value=-40.0, takeoff=(10, 30)))
    img = _img(w)
    green = QColor(w.safe_good_color)
    assert _at(img, _scale_point(w, 20)) == green
    assert _at(img, _scale_point(w, 50)) == helpers.TRIM_SCALE_COLOR
    assert _at(img, _scale_point(w, 0 - 5)) == helpers.TRIM_SCALE_COLOR


@pytest.mark.parametrize("cls", GAUGES)
def test_no_takeoff_band_when_the_profile_sets_none(fix, qtbot, cls):
    w = _gauge(cls, fix, qtbot, _trim(fix, value=-40.0))
    img = _img(w)
    assert _at(img, _scale_point(w, 20)) == helpers.TRIM_SCALE_COLOR


# --- failed and old ---

def _set_flag(fix, key, flag):
    item = fix.db.get_item(key)
    setattr(item, flag, True)


@pytest.mark.parametrize("cls", GAUGES)
@pytest.mark.parametrize("flag", ["fail", "old"])
def test_failed_or_old_draws_a_red_x_and_no_pointer(fix, qtbot, cls, flag):
    key = _trim(fix, value=50.0)
    w = _gauge(cls, fix, qtbot, key)
    fresh_pointer = _pointer_sample(w)
    _set_flag(fix, key, flag)
    assert w.failed
    img = _img(w)
    scale = w.scaleRect()
    assert _at(img, (scale.center().x(), scale.center().y())) == \
        helpers.FAILED_TAPE_X_COLOR
    # Neither where the pointer was nor at neutral, where the removed value
    # (0) would put it.
    zero_pointer = _pointer_sample(w)
    for point in (fresh_pointer, zero_pointer):
        assert _at(img, point) != QColor(w.pen_good_color)
        assert _at(img, point) != QColor(w.pen_bad_color)


@pytest.mark.parametrize("cls", GAUGES)
def test_a_nonfinite_value_draws_the_failed_look(fix, qtbot, cls):
    key = _trim(fix, value=50.0)
    w = _gauge(cls, fix, qtbot, key)
    w.setValue(float("nan"))
    img = _img(w)
    scale = w.scaleRect()
    assert _at(img, (scale.center().x(), scale.center().y())) == \
        helpers.FAILED_TAPE_X_COLOR
    assert _at(img, _pointer_sample(w)) != QColor(w.pen_good_color)


@pytest.mark.parametrize("cls", GAUGES)
def test_the_pointer_returns_when_the_data_does(fix, qtbot, cls):
    key = _trim(fix, value=50.0)
    w = _gauge(cls, fix, qtbot, key)
    item = fix.db.get_item(key)
    item.old = True
    item.old = False
    assert not w.failed
    assert _pointer_along(w) == pytest.approx(_along(w, 50))
    img = _img(w)
    assert _at(img, _pointer_sample(w)) == QColor(w.pen_good_color)


@pytest.mark.parametrize("cls", GAUGES)
def test_a_key_the_gateway_does_not_define_draws_the_failed_look(fix, qtbot, cls):
    w = _gauge(cls, fix, qtbot, "TRIMNOSUCHKEY")
    assert w.failed
    img = _img(w)
    scale = w.scaleRect()
    assert _at(img, (scale.center().x(), scale.center().y())) == \
        helpers.FAILED_TAPE_X_COLOR


# --- layout ---

def test_vertical_labels_take_their_own_rows(fix, qtbot):
    key = _trim(fix)
    plain = _gauge(gauges.VerticalBar, fix, qtbot, key, high="", low="")
    labelled = _gauge(gauges.VerticalBar, fix, qtbot, key)
    assert labelled.barTop > plain.barTop
    assert labelled.barBottom < plain.barBottom
    assert labelled.highLabelRect.bottom() <= labelled.barTop
    assert labelled.lowLabelRect.top() >= labelled.barBottom


@pytest.mark.parametrize("cls", GAUGES)
def test_bar_style_leaves_the_gauge_as_before(fix, qtbot, cls):
    """The labels and the takeoff aux change nothing in the bar style."""
    key = _trim(fix, value=50.0, takeoff=(10, 30))
    w = _gauge(cls, fix, qtbot, key)
    w.bar_style = "bar"
    w.resizeEvent(None)
    img = _img(w)
    assert _at(img, _scale_point(w, -50)) == QColor(w.safe_good_color)
    assert _at(img, _scale_point(w, 20)) == QColor(w.safe_good_color)


def test_vertical_value_and_units_clear_the_low_label(fix, qtbot):
    """AER-9162's oracle: with show_value on, the value was drawn on the low
    label (both rects started at the same y)."""
    key = _trim(fix, value=150.0)
    w = gauges.VerticalBar()
    w.name = "TRIM"
    w.bar_style = "trim"
    w.high_label, w.low_label = "UP", "DN"
    w.setDbkey(key)
    qtbot.addWidget(w)
    w.resize(96, 353)
    w.resizeEvent(None)
    assert w.lowLabelRect.top() >= w.barBottom
    assert w.valueTextRect.top() >= w.lowLabelRect.bottom()
    assert w.unitsTextRect.top() >= w.valueTextRect.bottom() - 1
    assert w.unitsTextRect.bottom() <= w.height() + w.text_gap
