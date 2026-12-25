"""A watched key that changes without changing what the button shows must
not re-apply the button's stylesheet (BTNPERF1, pyEfis #875).

The stock EMS button watches CHT11-14 and EGT11-14 so it can turn red on an
annunciation. A live engine source moved those values several times a second,
every change re-ran the conditions and re-applied a full Qt stylesheet, and the
Beelink's display froze at 100% CPU.
"""
from unittest import mock

import pytest
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QWidget

import pyefis.hmi as hmi
from pyefis.instruments import button, conditions

EMS_BUTTON = "src/pyefis/config/buttons/screen-ems-pfd.yaml"
ENGINE_KEYS = [f"{p}1{i}" for p in ("CHT", "EGT") for i in range(1, 5)]


@pytest.fixture
def parent():
    real_parent = QWidget()
    real_parent.screenName = "PFD"
    real_parent.parent = mock.Mock()
    real_parent.parent.nodeID = 1
    return real_parent


@pytest.fixture
def engine_keys(fix):
    for key in ENGINE_KEYS:
        fix.db.define_item(key, key, "float", 0, 2000, "degF", 50000,
                           "Min,Max,highWarn,highAlarm")
        fix.db.set_value(key, 300)
        item = fix.db.get_item(key)
        item.bad = item.fail = item.old = item.annunciate = False
    # The button's own key, defined and clean as the gateway has it: the
    # failed stand-in for a missing one draws the flagged look (IFLAG10).
    fix.db.define_item("TSBTN112", "Touch Button 12", "bool", None, None, "", 0, "")
    item = fix.db.get_item("TSBTN112")
    item.value = False
    item.bad = item.fail = item.old = False
    return fix


@pytest.fixture
def ems_button(engine_keys, parent, qtbot):
    hmi.initialize({})
    widget = button.Button(parent, config_file=EMS_BUTTON)
    qtbot.addWidget(parent)
    qtbot.addWidget(widget)
    parent.resize(200, 200)
    parent.show()
    widget.resize(100, 80)
    widget.show()
    qtbot.waitExposed(widget)
    return widget


def _count_restyles(widget):
    return mock.patch.object(widget._button, "setStyleSheet",
                             wraps=widget._button.setStyleSheet)


def test_value_changes_with_no_visible_change_never_restyle(engine_keys, ems_button):
    assert ems_button._style["bg"] == QColor("lightgray")
    egt = engine_keys.db.get_item("EGT11")
    with _count_restyles(ems_button) as restyle, \
            mock.patch.object(ems_button, "processConditions",
                              wraps=ems_button.processConditions) as evaluate:
        for n in range(1000):
            egt.value = 1200 + (n % 50)
    assert restyle.call_count == 0
    # Nothing the conditions read moved, so they were not re-run either.
    assert evaluate.call_count == 0
    assert ems_button._db_data["EGT11"] == egt.value


def test_annunciate_flip_restyles_once(engine_keys, ems_button):
    egt = engine_keys.db.get_item("EGT12")
    with _count_restyles(ems_button) as restyle:
        egt.annunciate = True
    assert restyle.call_count == 1
    assert ems_button._style["bg"] == QColor("red")
    with _count_restyles(ems_button) as restyle:
        for n in range(1000):
            egt.value = 1500 + (n % 50)
    assert restyle.call_count == 0
    assert ems_button._style["bg"] == QColor("red")
    with _count_restyles(ems_button) as restyle:
        egt.annunciate = False
    assert restyle.call_count == 1
    assert ems_button._style["bg"] == QColor("lightgray")


@pytest.mark.parametrize("annunciating", [False, True])
def test_rerunning_conditions_with_no_visible_change_never_restyles(
        engine_keys, ems_button, annunciating):
    # The restyle guard on its own, without the skip in dataChanged: a full
    # re-run of the conditions that lands on the same style applies nothing.
    # Annunciating, one pass sets grey and then red; only red is applied.
    engine_keys.db.get_item("CHT13").annunciate = annunciating
    with _count_restyles(ems_button) as restyle, \
            mock.patch.object(ems_button._button, "setFont",
                              wraps=ems_button._button.setFont) as refont:
        for _ in range(1000):
            ems_button.processConditions()
    assert restyle.call_count == 0
    assert refont.call_count == 0
    assert ems_button._style["bg"] == QColor("red" if annunciating else "lightgray")


def test_a_read_key_still_reruns_the_conditions(engine_keys, ems_button):
    # HIDEBUTTON is read by name, so a change to it re-runs the conditions
    # and the button hides.
    with _count_restyles(ems_button) as restyle:
        engine_keys.db.set_value("HIDEBUTTON", True)
    assert restyle.call_count == 1
    assert ems_button._style["bg"] == QColor("#00000000")


def test_a_screen_change_is_caught_by_the_next_key_change(engine_keys, ems_button):
    # The skip holds only while the screen the conditions last saw is current.
    ems_button.parent.screenName = "EMS"
    engine_keys.db.get_item("EGT11").value = 1234
    assert ems_button.title == "PFD"


def test_names_read_and_refresh_field(engine_keys):
    assert conditions.names_read(
        "SCREEN ne 'EMS' and [ CHT11.annunciate or EGT11.annunciate ]"
    ) >= {"SCREEN", "CHT11.annunciate", "EGT11.annunciate"}
    item = engine_keys.db.get_item("CHT11")
    data = conditions.item_fields(item)
    assert conditions.refresh_field(data, item, "value") == set()
    item.value = 412
    assert conditions.refresh_field(data, item, "value") == {"CHT11"}
    item.annunciate = True
    assert conditions.refresh_field(data, item, "annunciate") == {"CHT11.annunciate"}
    assert conditions.refresh_field(data, item, "unknown") == set()


def test_compile_when_is_cached():
    assert conditions.compile_when("A and B") is conditions.compile_when("A and B")
