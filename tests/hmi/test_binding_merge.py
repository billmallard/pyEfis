"""An edited databindings file still gets new stock bindings (BINDMERGE1).

create_config_dir never updates a bindings file the builder has edited, so on
the bench the Tessera MAP page was dead: the head pulsed TSBTN{id}53..62 and
the edited file lacked the MAPCTL2 lines.  At load the stock bindings now fill
every key the builder's list lacks; the builder's entries win where a key is
in both, and an entry with action: none removes a stock binding for good.
These tests load the real shipped bindings file.
"""
import logging

import pytest
import yaml

import pyefis.hmi as hmi
from pyefis.hmi import data

BINDINGS = "src/pyefis/config/databindings/default.yaml"

# MAPCTL2's map keys: slot -> the key a press toggles.
MAP_SLOTS = {53: "MAPAIRPORTS", 54: "MAPFIXES"}


def _stock():
    with open(BINDINGS) as f:
        return yaml.safe_load(f)["items"]


def _without(items, *keys):
    return [x for x in items if x["key"] not in keys]


def _pulse(key):
    # What fix-gateway's {pulse: KEY} writes: True, then False.
    data.fix.db.set_value(key, True)
    data.fix.db.set_value(key, False)


def _start(bindings, node_id=1):
    hmi.initialize({"databindings": bindings, "main": {"nodeID": node_id}})


def _loaded():
    return [str(b) for b in vars(data)["__bindings"]]


@pytest.fixture
def map_keys(fix, qapp):
    for slot in MAP_SLOTS:
        key = f"TSBTN1{slot}"
        fix.db.define_item(key, "Touch Button", "bool", None, None, "", 0, "")
        fix.db.set_value(key, False)
    for key, initial in (("MAPAIRPORTS", True), ("MAPFIXES", False)):
        fix.db.define_item(key, key, "bool", None, None, "", 0, "")
        fix.db.set_value(key, initial)
        fix.db.get_item(key).bad = False
        fix.db.get_item(key).fail = False
    return fix


def test_stock_bindings_are_the_shipped_file():
    assert data.stock_bindings() == _stock()


def test_an_edited_file_missing_the_map_lines_gains_them(map_keys, caplog):
    # The bench's case: a builder's file from before MAPCTL2.
    caplog.set_level(logging.INFO, logger="pyefis.hmi.data")
    # TSBTN{id}44 has two stock entries (show the screen, then the page)
    _start(_without(_stock(), "TSBTN{id}53", "TSBTN{id}54", "TSBTN{id}44"))
    assert data.binds("TSBTN153")
    _pulse("TSBTN153")
    assert map_keys.db.get_item("MAPAIRPORTS").value is False
    _pulse("TSBTN154")
    assert map_keys.db.get_item("MAPFIXES").value is True
    # One line per merged key, so the builder can see what was added
    added = [r.getMessage() for r in caplog.records
             if "added from the stock bindings" in r.getMessage()]
    assert len(added) == 3
    assert all(r.levelno == logging.INFO for r in caplog.records
               if "added from the stock bindings" in r.getMessage())
    assert "Data binding on TSBTN153 added" in caplog.text
    assert "Data binding on TSBTN154 added" in caplog.text
    assert caplog.text.count("Data binding on TSBTN144 added") == 1
    assert sum(1 for x in data.merge_stock([], _stock())
               if x["key"] == "TSBTN{id}44") == 2


def test_a_key_in_both_keeps_the_builders_entry(map_keys, caplog):
    # The builder moved the APT key to the waypoints layer.  Their entry runs
    # alone: the stock one on the same key is not added beside it.  Slot 54,
    # absent from the builder's file, is still merged.
    caplog.set_level(logging.INFO, logger="pyefis.hmi.data")
    builder = _without(_stock(), "TSBTN{id}53", "TSBTN{id}54")
    builder.append({"key": "TSBTN{id}53", "condition": True,
                    "action": "set value", "args": "MAPFIXES,true"})
    _start(builder)
    _pulse("TSBTN153")
    assert map_keys.db.get_item("MAPFIXES").value is True
    assert map_keys.db.get_item("MAPAIRPORTS").value is True
    assert "Data binding on TSBTN153 added" not in caplog.text
    assert "Data binding on TSBTN154 added" in caplog.text


def test_a_literal_node_key_counts_as_the_builders_entry(map_keys):
    # TSBTN153 written out for node 1 is the same key as TSBTN{id}53.
    builder = _without(_stock(), "TSBTN{id}53")
    builder.append({"key": "TSBTN153", "condition": True,
                    "action": "set value", "args": "MAPFIXES,true"})
    _start(builder)
    _pulse("TSBTN153")
    assert map_keys.db.get_item("MAPAIRPORTS").value is True


def test_action_none_removes_a_stock_binding(map_keys, caplog):
    caplog.set_level(logging.INFO, logger="pyefis.hmi.data")
    builder = _without(_stock(), "TSBTN{id}53", "TSBTN{id}54")
    builder.append({"key": "TSBTN{id}53", "action": "none"})
    _start(builder)
    assert not data.binds("TSBTN153")
    _pulse("TSBTN153")
    assert map_keys.db.get_item("MAPAIRPORTS").value is True
    assert "Data binding on TSBTN153 added" not in caplog.text
    # The opt-out is a convention, not a bad binding
    assert "Action Not Found" not in caplog.text
    # and it removes only its own key
    assert data.binds("TSBTN154")


def test_an_unedited_stock_file_loads_exactly_as_before(map_keys, caplog):
    caplog.set_level(logging.INFO, logger="pyefis.hmi.data")
    data.initialize(_stock(), 1)
    before = _loaded()
    _start(_stock())
    assert _loaded() == before
    assert "added from the stock bindings" not in caplog.text


def test_no_databindings_section_gets_no_stock_bindings(map_keys):
    # A config with no databindings at all is left with none.
    hmi.initialize({"main": {"nodeID": 1}})
    assert _loaded() == []
