"""NANDISP1: the readers the conversion-site audit found reading a key raw.

Each reads a float key straight off its item and converted it: a NaN or inf
there aborted a paint or a knob step, or sent a real command made from it.
Each test calls the reader over a stand-in, so it is exact about what the
reader returns; all of them fail on dev.
"""
from types import SimpleNamespace

import pytest

NAN = float("nan")
INF = float("inf")
BAD = [NAN, INF, -INF]


def _item(value, fail=False, old=False, bad=False):
    return SimpleNamespace(value=value, fail=fail, old=old, bad=bad)


@pytest.mark.parametrize("value", BAD)
def test_the_map_reads_a_non_finite_magvar_as_not_published(fix, value):
    """map/__init__.py:2462 and map/nd.py:678 turned it into an int."""
    from pyefis.instruments.map import MovingMap
    fix.db.define_item("MAGVAR", "var", "float", -180.0, 180.0, "deg", 0, "")
    item = fix.db.get_item("MAGVAR")
    item._value = value
    assert MovingMap._magvar(None) is None
    item._value = -8.5
    assert MovingMap._magvar(None) == -8.5


@pytest.mark.parametrize("value", BAD)
def test_the_bridge_reads_a_non_finite_magvar_as_not_published(value):
    """The flight plan's bearings and the courses publish() writes."""
    from pyefis.flightplan.fixbridge import FixBridge
    bridge = SimpleNamespace(_get=lambda key: _item(value))
    assert FixBridge.magvar_or_none(bridge) is None


@pytest.mark.parametrize("value", BAD)
def test_a_bearing_from_a_non_finite_position_is_dashes(value):
    """flight_plan/__init__.py:2003, from a raw LAT/LONG."""
    from pyefis.instruments.flight_plan import FlightPlan
    page = SimpleNamespace(_bridge=SimpleNamespace(available=False))
    assert FlightPlan._brg_text(page, value) == "---°"
    assert FlightPlan._brg_text(page, 91.4) == "091°T"


@pytest.mark.parametrize("value", BAD)
def test_obs_on_a_non_finite_desired_track_sends_nothing(value):
    """flight_plan/__init__.py:2641: a NaN sent the command OBS 0, inf
    raised from the menu tap."""
    from pyefis.instruments.flight_plan import FlightPlan
    sent = []
    page = SimpleNamespace(
        _bridge=SimpleNamespace(available=True,
                                command=lambda *a, **k: sent.append(a)),
        _engine_value=lambda key, default: {"FPLSTATE": 0,
                                            "FPLCRS": value}[key],
        _on_obs_ack=None, _menu_open=True, update=lambda: None)
    FlightPlan._menu_obs(page)
    assert sent == []
    assert page._menu_open is False


@pytest.mark.parametrize("value", BAD)
def test_the_standby_knob_does_not_seed_from_a_non_finite_report(value):
    """gauges/radio_tuning.py:89 from ComRadio.detent."""
    from pyefis.instruments import radio
    w = SimpleNamespace(_bindings={
        radio.STANDBY_FREQ: SimpleNamespace(item=_item(value))})
    assert radio.ComRadio._standby_report(w) is None


@pytest.mark.parametrize("value", BAD)
def test_a_non_finite_frequency_shows_the_fail_text(value):
    """``"%07.3f" % nan`` drew ``0000nan`` in the normal colour."""
    from pyefis.instruments import radio
    w = SimpleNamespace(
        _bindings={radio.ACTIVE_FREQ: SimpleNamespace(item=_item(value))},
        FAIL_TEXT=radio.ComRadio.FAIL_TEXT, warning_color="#ff0000")
    text, _colour = radio.ComRadio.freq_look(w, radio.ACTIVE_FREQ)
    assert text == radio.ComRadio.FAIL_TEXT


@pytest.mark.parametrize("value", BAD)
def test_nav_status_reads_a_non_finite_key_as_failed(value):
    """WPDIS drew ``nan NM`` in the normal colour."""
    from pyefis.instruments.nav_status import NavStatus
    w = SimpleNamespace(_items={"WPDIS": _item(value)})
    assert NavStatus._read(w, "WPDIS")[3] is True
