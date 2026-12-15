"""KEYLATE1 (AER-8209, pyEfis #877): a FIX key defined after pyEfis starts.

On 2026-12-14 the Beelink's pyEfis started while fix-gateway had 4
cylinders. CHT15/16 and EGT15/16 were drawn failed (IFLAG5), the gateway came
back seconds later with 6 cylinders, and the bars stayed failed until pyEfis
was restarted by hand.

Here a key is removed from the database, the instrument is built on it, then
the key is defined the way the FIX client defines it (``define_item``, then a
value report that clears the flags) and the pending-key timer is ticked. The
instrument must then follow the key's value and flags like one built on it.
"""
import logging
import time

import pytest
from PyQt6.QtWidgets import QApplication, QWidget

import pyefis.hmi as hmi
from pyefis.instruments.gauges.horizontalBar import HorizontalBar
from pyefis.instruments.helpers import late_keys
from pyefis.instruments.helpers.bugs import STATE_MISSING, STATE_OK, BugBinding
from pyefis.screens.screenbuilder import Screen


@pytest.fixture(autouse=True)
def hmi_actions():
    hmi.initialize({})
    yield


def _items(fix):
    return fix.db._Database__items


def _remove(fix, key):
    _items(fix).pop(key, None)


def _define(fix, key, value):
    """What the FIX client does for a key the gateway has just defined: a
    definition (pyavtools sets it bad and failed), its aux, then a value
    report with the flags clear."""
    fix.db.define_item(key, "Number", "float", 0, 100, "degC", 50000,
                       "Min,Max,highWarn,highAlarm,lowWarn,lowAlarm")
    item = fix.db.get_item(key)
    for name, aux in (("Min", 0), ("lowAlarm", 10), ("lowWarn", 20),
                      ("highWarn", 80), ("highAlarm", 90), ("Max", 100)):
        item.set_aux_value(name, aux)
    item.value = value
    item.old = item.bad = item.fail = False
    return item


def _tick():
    late_keys.pending_keys().poll()


def _gauge(qtbot, key):
    gauge = HorizontalBar()
    qtbot.addWidget(gauge)
    gauge.resize(300, 80)
    gauge.setDbkey(key)
    return gauge


def test_a_gauge_binds_to_a_key_defined_later(fix, qtbot):
    _remove(fix, "CHT15")
    gauge = _gauge(qtbot, "CHT15")
    assert gauge.key_missing and gauge.fail
    assert not gauge.unbound  # the configured option stays its own state
    assert gauge.valueText == "xxx"
    assert "CHT15" in late_keys.pending_keys().pending()

    item = _define(fix, "CHT15", 42.0)
    _tick()

    assert not gauge.key_missing
    assert not gauge.fail
    assert gauge.value == pytest.approx(42.0)
    assert gauge.highRange == 100 and gauge.highAlarm == 90
    assert gauge.enc_selectable()
    assert "CHT15" not in late_keys.pending_keys().pending()

    # Then it follows the key as one built on it would.
    item.value = 61.5
    assert gauge.value == pytest.approx(61.5)
    item.bad = True
    assert gauge.bad
    item.bad = False
    item.fail = True
    assert gauge.fail and gauge.valueText == "xxx"


def test_a_key_still_missing_stays_failed(fix, qtbot):
    _remove(fix, "CHT16")
    gauge = _gauge(qtbot, "CHT16")
    _tick()
    _tick()
    assert gauge.key_missing and gauge.fail
    assert "CHT16" in late_keys.pending_keys().pending()


def test_a_removed_key_falls_back_to_the_failed_look(fix, qtbot):
    """The gateway restarts with fewer keys: the client marks every item
    failed on the disconnect and redefines only the keys the gateway still
    has, so the dropped one stays failed. pyavtools keeps its item."""
    _define(fix, "CHT15", 50.0)
    _define(fix, "CHT11", 50.0)
    dropped = _gauge(qtbot, "CHT15")
    kept = _gauge(qtbot, "CHT11")
    assert not dropped.fail and not kept.fail

    fix.db.mark_all_fail()          # the gateway went away
    _define(fix, "CHT11", 55.0)     # and came back without CHT15
    _tick()

    assert dropped.fail and dropped.valueText == "xxx"
    assert not kept.fail and kept.value == pytest.approx(55.0)


def test_a_configured_unbound_gauge_never_binds(fix, qtbot):
    _remove(fix, "CHT15")
    gauge = HorizontalBar()
    qtbot.addWidget(gauge)
    gauge.setUnbound()
    gauge.setDbkey("CHT15")
    _define(fix, "CHT15", 42.0)
    _tick()
    assert gauge.unbound and gauge.fail and gauge.value == 0.0


def test_a_binding_binds_to_a_key_defined_later(fix):
    _remove(fix, "ALTSEL")
    binding = BugBinding("ALTSEL", warn=False)
    assert binding.item is None and binding.state == STATE_MISSING
    seen = []
    binding.bound.connect(lambda: seen.append("bound"))
    binding.changed.connect(lambda: seen.append("changed"))

    item = _define(fix, "ALTSEL", 30.0)
    _tick()

    assert binding.item is item
    assert binding.state == STATE_OK and binding.value == 30.0
    assert seen[:2] == ["bound", "changed"]
    seen.clear()
    item.value = 31.0
    assert seen == ["changed"]
    item.fail = True
    assert binding.state != STATE_OK


def test_an_unbound_binding_does_not_bind_later(fix):
    _remove(fix, "ALTSEL")
    binding = BugBinding("ALTSEL", warn=False)
    binding.unbind()
    _define(fix, "ALTSEL", 30.0)
    _tick()
    assert binding.item is None


def test_the_key_is_logged_once_missing_and_once_defined(fix, qtbot, caplog):
    caplog.set_level(logging.INFO)
    _remove(fix, "CHT15")
    gauge = _gauge(qtbot, "CHT15")
    BugBinding("CHT15", warn=False)  # the cylinder group's shared binding
    _tick()
    missing = [r for r in caplog.records
               if "CHT15 not in the database" in r.getMessage()]
    assert len(missing) == 1

    _define(fix, "CHT15", 42.0)
    _tick()
    _tick()
    defined = [r for r in caplog.records
               if r.getMessage() == "FIX key CHT15 now defined; bound"]
    assert len(defined) == 1
    assert not gauge.fail


def test_a_dropped_widget_is_not_kept_or_called(fix, qtbot):
    _remove(fix, "CHT15")
    gauge = HorizontalBar()
    gauge.setDbkey("CHT15")
    gauge.deleteLater()
    QApplication.instance().processEvents()
    del gauge
    _define(fix, "CHT15", 42.0)
    _tick()  # neither raises nor resurrects it
    assert "CHT15" not in late_keys.pending_keys().pending()


def test_the_timer_runs_only_while_a_key_is_pending(fix, qtbot):
    pending = late_keys.pending_keys()
    _remove(fix, "CHT15")
    gauge = _gauge(qtbot, "CHT15")
    assert pending._timer.isActive()
    _define(fix, "CHT15", 42.0)
    _tick()
    assert not pending._timer.isActive()
    assert not gauge.fail


def test_the_timer_binds_without_a_manual_tick(fix, qtbot, monkeypatch):
    pending = late_keys.pending_keys()
    pending._timer.setInterval(20)
    try:
        _remove(fix, "CHT15")
        gauge = _gauge(qtbot, "CHT15")
        _define(fix, "CHT15", 42.0)
        qtbot.waitUntil(lambda: not gauge.key_missing, timeout=2000)
        assert gauge.value == pytest.approx(42.0)
    finally:
        pending._timer.setInterval(late_keys.POLL_INTERVAL_MS)


def test_a_watch_on_an_older_database_is_dropped(fix):
    _remove(fix, "CHT15")
    BugBinding("CHT15", warn=False)
    assert "CHT15" in late_keys.pending_keys().pending()
    fix.initialize({"main": {"FixServer": "localhost", "FixPort": "3490"}})
    assert late_keys.pending_keys().pending() == set()


# -- on a built screen: the late bar draws as one built on the key ------------

class _Parent(QWidget):
    def __init__(self, screen_config):
        super().__init__()
        self._screen_config = screen_config
        self.config_path = "tests/data/listbox/"
        self.nodeID = 1
        self.preferences = {
            "style": {"basic": True, "dseg": False, "segmented": False,
                      "ghost": False},
            "styles": {}, "gauges": {}, "enabled": {}, "includes": {},
            "buttons": {},
        }

    def get_config_item(self, child, key):
        return self._screen_config.get(key)

    def getRunningScreen(self):
        return "TEST"


def _settle():
    app = QApplication.instance()
    for _ in range(10):
        app.processEvents()
        time.sleep(0.01)


def _build(qtbot, key):
    parent = _Parent({
        "layout": {"rows": 10, "columns": 10},
        "instruments": [{"type": "horizontal_bar_gauge", "row": 0,
                         "column": 0, "span": {"rows": 10, "columns": 10},
                         "options": {"dbkey": key, "name": "CHT"}}],
        "encoder": None, "encoder_button": None, "encoder_timeout": None,
    })
    qtbot.addWidget(parent)
    screen = Screen(parent)
    screen.screenName = "TEST"
    parent.resize(300, 80)
    screen.resize(300, 80)
    screen.init_screen()
    parent.show()
    screen.show()
    qtbot.waitExposed(parent)
    _settle()
    return screen


def _pixels(screen):
    image = screen.grab().toImage()
    return bytes(image.constBits().asarray(image.sizeInBytes()))


def test_a_late_bar_draws_as_a_bar_built_on_the_key(fix, qtbot):
    _define(fix, "CHT15", 63.0)
    live = _build(qtbot, "CHT15")
    want = _pixels(live)
    live.parent.close()

    _remove(fix, "CHT15")
    late = _build(qtbot, "CHT15")
    failed = _pixels(late)
    assert failed != want  # the failed look first

    _define(fix, "CHT15", 63.0)
    _tick()
    _settle()
    assert _pixels(late) == want
