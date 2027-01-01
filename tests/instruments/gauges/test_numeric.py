import pytest
from unittest import mock
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QBrush, QPen, QPaintEvent, QFontMetrics
from pyefis.instruments.gauges import numeric
import pyefis.hmi as hmi
from tests.utils import track_calls


@pytest.fixture
def app(qtbot):
    test_app = QApplication.instance()
    if test_app is None:
        test_app = QApplication([])
    return test_app


def test_numeric_gauge(fix,qtbot):
    widget = numeric.NumericDisplay()
    widget.setDbkey("NUM")
    widget.setupGauge()
    qtbot.addWidget(widget)
    widget.resize(300, 200)
    widget.show()
    qtbot.waitExposed(widget)
    widget.resizeEvent(None)
    assert widget.font_size == 200
    widget.font_mask = "0000"
    widget.resizeEvent(None)
    assert widget.font_size != 200
    oldvalueTextRect = widget.valueTextRect
    widget.show_units = True
    widget.units_font_mask = "XXX"
    widget.resizeEvent(None)
    assert oldvalueTextRect != widget.valueTextRect
    widget.font_ghost_mask = "0000"
    with track_calls(QColor, "setAlpha") as tracker:
        widget.paintEvent(None)
        assert tracker.was_called_with("setAlpha", widget.font_ghost_alpha)
        widget.font_ghost_mask = None
        widget.units_font_ghost_mask = "0000"
        widget.paintEvent(None)
        assert tracker.was_called_with("setAlpha", widget.font_ghost_alpha)
    widget.show_units = False
    widget.paintEvent(None)



# --- value_format "h:mm" (FUELC4, pyEfis#814): ENDUR is seconds ----------

@pytest.mark.parametrize("seconds,text", [
    (14520, "4:02"), (14579, "4:02"),   # minutes cut, never rounded up
    (59, "0:00"), (0, "0:00"), (86400, "24:00"), (-5, "0:00")])
def test_format_hmm(seconds, text):
    assert numeric.format_hmm(seconds) == text


def _endur(fix, qtbot, value, fail=False):
    fix.db.define_item("ENDUR", "Endurance", "int", 0, 86400, "s", 0, "")
    item = fix.db.get_item("ENDUR")
    item.value = value
    item.bad, item.fail = False, fail
    widget = numeric.NumericDisplay()
    qtbot.addWidget(widget)
    widget.value_format = "h:mm"
    widget.font_mask = "00:00"
    widget.setDbkey("ENDUR")
    return widget


def test_hmm_readout(fix, qtbot):
    widget = _endur(fix, qtbot, 14520)
    assert widget.valueText == " 4:02"
    widget.value_format = "number"
    widget.decimal_places = 0
    assert widget.valueText == "14520"


def test_hmm_failed_keeps_the_colon(fix, qtbot):
    widget = _endur(fix, qtbot, 0, fail=True)
    assert widget.valueText == "XX:XX"
