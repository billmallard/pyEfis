"""IFLAG10: a toggle button honours its own key's old and fail flags.

The gateway flags the key when its writer stops (old) or fails; the state the
toggle last showed may then not be the one the gateway holds. Flagged, the
toggle shows no state, draws in the flagged colours and a press reaches
nothing; cleared, it takes up its key's value again. A simple button shows no
state and its press is often local (a screen change), so it keeps working:
every key goes failed when the gateway link drops."""
from unittest import mock

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget

import pyefis.hmi as hmi
from pyefis.instruments import button


@pytest.fixture
def parent():
    p = QWidget()
    p.screenName = "TEST"
    p.parent = mock.Mock()
    p.parent.nodeID = 1
    return p


def _toggle(parent, qtbot, key="TSBTN{id}4"):
    hmi.initialize({})
    widget = button.Button(parent, config={"type": "toggle", "text": "AP",
                                           "dbkey": key})
    qtbot.addWidget(parent)
    qtbot.addWidget(widget)
    parent.resize(200, 200)
    parent.show()
    widget.resize(100, 80)
    widget.show()
    qtbot.waitExposed(widget)
    return widget


@pytest.mark.parametrize("flag", ["old", "fail"])
def test_a_flagged_toggle_shows_no_state(fix, parent, qtbot, flag):
    widget = _toggle(parent, qtbot)
    fix.db.set_value("TSBTN14", True)
    assert widget._button.isChecked()
    setattr(fix.db.get_item("TSBTN14"), flag, True)
    assert not widget._button.isChecked()
    assert not widget._button.isEnabled()
    assert button.FLAGGED_BG in widget._applied_sheet
    assert button.FLAGGED_FG in widget._applied_sheet


@pytest.mark.parametrize("flag", ["old", "fail"])
@pytest.mark.parametrize("press", ["touch", "encoder"])
def test_a_flagged_toggle_cannot_act(fix, parent, qtbot, flag, press):
    widget = _toggle(parent, qtbot)
    item = fix.db.get_item("TSBTN14")
    setattr(item, flag, True)
    if press == "touch":
        qtbot.mouseClick(widget._button, Qt.MouseButton.LeftButton)
    else:
        widget.enc_select()
    assert item.value is False
    assert not widget._button.isChecked()


@pytest.mark.parametrize("flag", ["old", "fail"])
def test_a_value_written_while_flagged_is_not_shown(fix, parent, qtbot, flag):
    widget = _toggle(parent, qtbot)
    item = fix.db.get_item("TSBTN14")
    setattr(item, flag, True)
    item.value = True
    assert not widget._button.isChecked()


@pytest.mark.parametrize("flag", ["old", "fail"])
def test_clearing_the_flag_restores_the_keys_state(fix, parent, qtbot, flag):
    widget = _toggle(parent, qtbot)
    item = fix.db.get_item("TSBTN14")
    fix.db.set_value("TSBTN14", True)
    normal_sheet = widget._applied_sheet
    setattr(item, flag, True)
    setattr(item, flag, False)
    assert widget._button.isChecked()
    assert widget._button.isEnabled()
    assert widget._applied_sheet == normal_sheet


def test_a_flagged_toggle_built_flagged_shows_no_state(fix, parent, qtbot):
    item = fix.db.get_item("TSBTN14")
    item.value = True
    item.fail = True
    widget = _toggle(parent, qtbot)
    assert not widget._button.isChecked()
    assert not widget._button.isEnabled()


def test_a_condition_cannot_enable_a_flagged_button(fix, parent, qtbot):
    widget = _toggle(parent, qtbot)
    fix.db.get_item("TSBTN14").old = True
    widget.setStyle("button", "enable")
    assert not widget._button.isEnabled()


def test_an_encoder_highlight_still_shows_on_a_flagged_button(fix, parent, qtbot):
    widget = _toggle(parent, qtbot)
    fix.db.get_item("TSBTN14").fail = True
    widget.enc_highlight(True)
    assert "#ffa500" in widget._applied_sheet


@pytest.mark.parametrize("flag", ["old", "fail"])
def test_a_simple_button_still_acts_on_a_flagged_key(fix, parent, qtbot, flag):
    hmi.initialize({})
    widget = button.Button(parent, config_file="tests/data/buttons/simple.yaml")
    qtbot.addWidget(parent)
    qtbot.addWidget(widget)
    parent.resize(200, 200)
    parent.show()
    widget.resize(100, 80)
    widget.show()
    qtbot.waitExposed(widget)
    normal_sheet = widget._applied_sheet
    setattr(fix.db.get_item("TSBTN10"), flag, True)
    assert widget._button.isEnabled()
    assert widget._applied_sheet == normal_sheet
    with qtbot.waitSignal(hmi.actions.setInstUnits, timeout=2000):
        qtbot.mouseClick(widget._button, Qt.MouseButton.LeftButton)
