"""NANKEY1 (fix-gateway#537), the gauge side.

A NaN compares false with every limit, so a gauge handed a NaN with clean
flags showed no warn or alarm colour: an oil pressure already in its alarm
went back to the normal colour (pyEfis now draws its fail look instead,
NANDISP1).  The gateway now refuses a non-finite value on
a float key, keeps the last finite one and sets bad.  These tests show what the
gauge draws in each case: the first is the hazard the gateway closed, the
second what a gauge shows for the same event now.
"""

from unittest import mock

import pytest
from PyQt6.QtGui import QColor

from pyefis.instruments import helpers
from pyefis.instruments.gauges import abstract

LIMITS = {"Min": 0, "Max": 120, "lowAlarm": 25, "lowWarn": 30,
          "highWarn": 95, "highAlarm": 100}


@pytest.fixture
def gauge(qtbot):
    widget = abstract.AbstractGauge()
    qtbot.addWidget(widget)
    widget.resize(120, 80)
    widget.update = mock.Mock()
    widget.lowRange = 0
    widget.highRange = 120
    widget.setAuxData(dict(LIMITS))
    return widget


def _shows_limit_colour(widget):
    return widget.valueColor in (widget.warnColor, widget.alarmColor)


def _look(widget):
    return (widget.valueColor.name(), widget.bgColor.name(),
            widget.textColor.name(), widget.valueText)


@pytest.mark.parametrize("reading", [10.0, 110.0])
def test_a_nan_with_clean_flags_takes_the_fail_look(gauge, reading):
    """It used to show no warn or alarm colour (the hazard above). Since
    NANDISP1 (pyEfis#943) the gauge decides a non-finite value is a failed
    one, as the gateway now flags it bad: the fail look, never the normal
    colour."""
    gauge.value = reading
    assert gauge.valueColor == QColor(gauge.alarm_good_color)
    gauge.failFlag(True)
    want = _look(gauge)
    gauge.fail = False
    gauge.value = reading
    gauge.value = float("nan")
    assert _look(gauge) == want
    assert gauge.valueColor != QColor(gauge.text_good_color)
    assert gauge.bgColor == QColor(gauge.bg_bad_color)


@pytest.mark.parametrize("reading", [10.0, 110.0])
def test_now_the_last_value_is_kept_and_bad_shows(gauge, reading):
    gauge.value = reading
    gauge.badFlag(True)          # the gateway's answer to the NaN
    assert gauge.value == reading
    # The number stays, in amber (IFLAG2, FHA A8).
    assert gauge.valueColor == helpers.SUSPECT_TAPE_COLOR
    assert gauge.bgColor == QColor(gauge.bg_bad_color)
    assert gauge.textColor == QColor(gauge.text_bad_color)


def test_before_a_nan_limit_never_alarmed(gauge):
    gauge.setAuxData({"lowAlarm": float("nan"), "lowWarn": float("nan")})
    gauge.value = 10.0
    assert not _shows_limit_colour(gauge)


def test_now_the_limit_is_kept_and_bad_shows(gauge):
    # The gateway kept lowAlarm 25 and set bad on the key.
    gauge.value = 10.0
    gauge.badFlag(True)
    assert gauge.lowAlarm == 25
    # A bad number is amber, not a limit colour (IFLAG2, FHA A8).
    assert gauge.valueColor == helpers.SUSPECT_TAPE_COLOR
    assert gauge.bgColor == QColor(gauge.bg_bad_color)
