"""
TUNE ADF from an NDB on the moving map (ADF3, CAP-216, billmallard/pyEfis#630).

A tap on an NDB opens the map banner (FP10); when the NDB's frequency is one
the ADF can tune (roadmap 9.1: kHz, 190.0-1799.5, 0.5 kHz steps) and the bus
has ``ADF1FREQ``, the banner offers TUNE ADF, which writes that frequency to
``ADF1FREQ``. The receiver tunes from the bus (on the sim bench, fix-gateway's
X-Plane ADF adapter).
"""
import pytest

from pyefis import kiosk
from pyefis.instruments import map as moving_map
from tests.instruments.test_map_graphical_edit import (LAT0, LON0, _map, _paint,
                                                       _put_navaids, _tap)


def _sent(fix):
    """(key, value) of each value write the panel sent to the gateway."""
    out = []
    for call in fix.db.clientthread.sendqueue.put.call_args_list:
        parts = call.args[0].decode().rstrip("\n").split(";")
        if len(parts) == 3:                 # a value write, not a request
            out.append((parts[0], parts[1]))
    return out


@pytest.fixture
def adf_bus(fix):
    # As fix-gateway's database/ahrs.yaml defines it (ADF1).
    fix.db.define_item("ADF1FREQ", "ADF1 frequency (kHz)", "float", 190.0,
                       1799.5, "kHz", 2000, "")
    fix.db.set_value("ADF1FREQ", 362.0)
    item = fix.db.get_item("ADF1FREQ")
    item.bad = item.fail = item.old = False
    return item


def _ndb_map(qtbot, ident="HGT", freq="209", ntype="NDB"):
    m = _map(qtbot)
    _put_navaids(m, [(ident, ntype, freq, LAT0, LON0 + 0.02)])
    x = m._transform()
    pt = x.to_screen(LAT0, LON0 + 0.02)
    _tap(m, pt.x(), pt.y())
    return m


def _labels(m):
    _paint(m)
    return {cb.__name__ for _r, cb in m._ui_targets if hasattr(cb, "__name__")}


# --- which frequencies an ADF can tune ---------------------------------------

@pytest.mark.parametrize("text, khz", [
    ("209", 209.0), ("190", 190.0), ("1799.5", 1799.5), ("415.5", 415.5),
    (" 362 ", 362.0), ("1750.0", 1750.0)])
def test_adf_khz_takes_the_band_in_half_khz_steps(text, khz):
    assert moving_map.adf_khz(text) == khz


@pytest.mark.parametrize("text", [
    None, "", "abc", "189.5", "1800", "209.3", "113.9", "nan", "inf"])
def test_adf_khz_refuses_what_the_adf_cannot_tune(text):
    assert moving_map.adf_khz(text) is None


# --- the banner ---------------------------------------------------------------

def test_an_ndb_offers_tune_adf(fix, adf_bus, qtbot):
    m = _ndb_map(qtbot)
    assert m.pointer_waypoint().type == "ndb"
    assert m.pointer_adf_khz() == 209.0
    assert "banner_tune_adf" in _labels(m)


def test_tune_adf_writes_the_ndb_frequency_to_adf1freq(fix, adf_bus, qtbot):
    m = _ndb_map(qtbot, freq="415.5")
    m.banner_tune_adf()
    assert adf_bus.value == 415.5
    assert ("ADF1FREQ", "415.5") in _sent(fix)
    assert m.pointer is None
    assert m._toast == "ADF HGT 415.5 KHZ"


def test_tapping_the_soft_key_tunes(fix, adf_bus, qtbot):
    m = _ndb_map(qtbot)
    _paint(m)
    rect = next(r for r, cb in m._ui_targets
                if getattr(cb, "__name__", "") == "banner_tune_adf")
    _tap(m, rect.center().x(), rect.center().y())
    assert ("ADF1FREQ", "209.0") in _sent(fix)


@pytest.mark.parametrize("ntype, freq", [
    ("VOR", "113.9"),            # not an NDB
    ("VOR", "362"),              # not an NDB, though the number would tune
    ("NDB", ""),                 # no frequency in the pack
    ("NDB", "1800"),             # outside the ADF band
    ("NDB", "209.3"),            # not on a 0.5 kHz step
])
def test_no_tune_adf_when_the_adf_cannot_tune_it(fix, adf_bus, qtbot, ntype, freq):
    m = _ndb_map(qtbot, ntype=ntype, freq=freq)
    assert m.pointer_adf_khz() is None
    assert "banner_tune_adf" not in _labels(m)
    m.banner_tune_adf()                     # a stray call writes nothing
    assert all(k != "ADF1FREQ" for k, _v in _sent(fix))
    assert adf_bus.value == 362.0


def test_no_tune_adf_without_the_adf_key(fix, qtbot):
    """A gateway without roadmap 9.1's ADF block: the banner is as before."""
    m = _ndb_map(qtbot)
    assert m.pointer_adf_khz() is None
    assert "banner_tune_adf" not in _labels(m)
    m.banner_tune_adf()
    assert m.pointer is not None


def test_the_kiosk_does_not_tune(fix, adf_bus, qtbot, monkeypatch):
    monkeypatch.setattr(kiosk, "locked", lambda: True)
    m = _ndb_map(qtbot)
    assert "banner_tune_adf" not in _labels(m)
    m.banner_tune_adf()
    assert adf_bus.value == 362.0


def test_the_other_banner_keys_stay(fix, adf_bus, qtbot):
    labels = _labels(_ndb_map(qtbot))
    assert {"banner_create_wpt", "banner_info", "clear_pointer",
            "banner_tune_adf"} <= labels
