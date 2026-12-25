"""Stock and builder data-binding layers (BINDMERGE1).

The stock bindings ship in databindings/stock.yaml, which is replaced at
every upgrade and loads first; databindings/default.yaml is the builder's
layer and is never rewritten after the first start.  A builder's entry on a
key replaces every stock entry on it (keys compared after {id}), and
`action: none` removes the stock binding.  On the bench, an edited
bindings file that predated the MAPCTL2 lines left the Tessera MAP page dead;
with the stock layer a new stock binding reaches every install.  The map
page's toggles have since moved to the panel layer (BINDPANEL1), so the
override tests use stock keys that stay stock: declutter and CDI source.  These tests
load the real shipped files through the real include path.
"""
import logging
import shutil

import pytest
import yaml

import pyefis.hmi as hmi
from pyefis import cfg
from pyefis.hmi import data

CONFIG = "src/pyefis/config"
STOCK = CONFIG + "/databindings/stock.yaml"
TOP = CONFIG + "/default.yaml"

# MAPCTL2's map keys, which a panel layer binds: slot -> the key it toggles.
MAP_SLOTS = {53: "MAPAIRPORTS", 54: "MAPFIXES"}
# Two stock keys: the map's DECLUTTER (DCLTR3) and CDI source (DSP2).
STOCK_SLOTS = {50: "MAPDCLTR", 33: "NAVSRC"}


def _stock():
    with open(STOCK) as f:
        return yaml.safe_load(f)["items"]


def _pulse(key):
    # What fix-gateway's {pulse: KEY} writes: True, then False.
    data.fix.db.set_value(key, True)
    data.fix.db.set_value(key, False)


def _load(tmp_path, builder_items, panel_items=None):
    """The databindings list the real config yields with the shipped
    stock.yaml, a builder's default.yaml holding builder_items and, given
    panel_items, a panel layer holding them (else the shipped empty one)."""
    folder = tmp_path / "databindings"
    folder.mkdir(exist_ok=True)
    shutil.copy(STOCK, folder / "stock.yaml")
    (folder / "default.yaml").write_text(yaml.safe_dump({"items": builder_items}))
    with open(TOP) as f:
        top = yaml.safe_load(f)
    (tmp_path / "default.yaml").write_text(
        yaml.safe_dump({"databindings": top["databindings"]}))
    with open(CONFIG + "/preferences.yaml") as f:
        includes = yaml.safe_load(f)["includes"]
    prefs = {"includes": {k: includes[k] for k in (
        "DATABINDING_STOCK", "DATABINDING_MANAGED", "DATABINDING_CONFIG")}}
    if panel_items is None:
        shutil.copy(CONFIG + "/" + includes["DATABINDING_MANAGED"],
                    tmp_path / includes["DATABINDING_MANAGED"])
    else:
        # What config-pull writes, and names in preferences.yaml.custom.
        (folder / "managed.yaml").write_text(
            yaml.safe_dump({"layer": "panel", "items": panel_items}))
        prefs["includes"]["DATABINDING_MANAGED"] = "databindings/managed.yaml"
    return cfg.from_yaml(str(tmp_path / "default.yaml"), preferences=prefs)["databindings"]


def _start(bindings, node_id=1):
    hmi.initialize({"databindings": bindings, "main": {"nodeID": node_id}})


def _loaded():
    return [str(b) for b in vars(data)["__bindings"]]


@pytest.fixture
def map_keys(fix, qapp):
    for slot in list(MAP_SLOTS) + list(STOCK_SLOTS):
        key = f"TSBTN1{slot}"
        fix.db.define_item(key, "Touch Button", "bool", None, None, "", 0, "")
        fix.db.set_value(key, False)
    for key, initial in (("MAPAIRPORTS", True), ("MAPFIXES", False)):
        fix.db.define_item(key, key, "bool", None, None, "", 0, "")
        fix.db.set_value(key, initial)
        fix.db.get_item(key).bad = False
        fix.db.get_item(key).fail = False
    for key, hi in (("MAPDCLTR", 4), ("NAVSRC", 3)):
        fix.db.define_item(key, key, "int", 0, hi, "index", 0, "")
        fix.db.set_value(key, 0)
        fix.db.get_item(key).bad = False
        fix.db.get_item(key).fail = False
    return fix


def test_the_shipped_config_loads_stock_first_then_the_builders_file():
    with open(TOP) as f:
        top = yaml.safe_load(f)
    assert top["databindings"] == [{"include": "DATABINDING_STOCK"},
                                   {"include": "DATABINDING_MANAGED"},
                                   {"include": "DATABINDING_CONFIG"}]
    with open(CONFIG + "/databindings/default.yaml") as f:
        assert yaml.safe_load(f)["items"] is None
    # The panel slot ships empty, in a file of its own: config-pull owns
    # databindings/managed.yaml, and a stock file of that name would be
    # copied over it.
    with open(CONFIG + "/preferences.yaml") as f:
        managed = yaml.safe_load(f)["includes"]["DATABINDING_MANAGED"]
    assert managed != "databindings/managed.yaml"
    with open(CONFIG + "/" + managed) as f:
        assert yaml.safe_load(f) == {"layer": "panel", "items": []}


def test_the_panel_layer_loads_after_stock_and_before_the_builders(tmp_path, map_keys):
    # BINDPANEL1: config-pull writes a panel's bindings as `layer: panel` and
    # names the file as DATABINDING_MANAGED.  It replaces stock on a key, and
    # the builder's file replaces it.
    panel = [{"key": "TSBTN{id}53", "condition": True, "action": "set value",
              "args": "MAPFIXES,true"},
             {"key": "TSBTN{id}54", "condition": True, "action": "set value",
              "args": "MAPAIRPORTS,false"},
             {"key": "TSBTN{id}70", "condition": True, "action": "set value",
              "args": "MAPFIXES,false"}]
    own = {"key": "TSBTN{id}54", "condition": True, "action": "set value",
           "args": "MAPFIXES,true"}
    loaded = _load(tmp_path, [own], panel)
    assert [b.get("layer") for b in loaded] == \
        ["stock"] * len(_stock()) + ["panel"] * 3 + [None]

    kept = data.resolve_layers(loaded)
    on = {k: [b for b in kept if b["key"] == k]
          for k in ("TSBTN{id}53", "TSBTN{id}54", "TSBTN{id}70")}
    assert on["TSBTN{id}53"] == [dict(panel[0], layer="panel")]
    assert on["TSBTN{id}54"] == [own]
    assert on["TSBTN{id}70"] == [dict(panel[2], layer="panel")]

    # And on the bus: the APT key runs the panel's command, not stock's toggle.
    _start(loaded)
    _pulse("TSBTN153")
    assert map_keys.db.get_item("MAPFIXES").value is True
    assert map_keys.db.get_item("MAPAIRPORTS").value is True
    map_keys.db.set_value("MAPFIXES", False)
    _pulse("TSBTN154")
    assert map_keys.db.get_item("MAPFIXES").value is True
    assert map_keys.db.get_item("MAPAIRPORTS").value is True


def test_an_edited_file_missing_the_stock_lines_gains_them(tmp_path, map_keys, caplog):
    # The bench's case: a builder's own file that has never heard of a stock
    # binding (MAPCTL2's, then; DCLTR3's here).
    caplog.set_level(logging.INFO, logger="pyefis.hmi.data")
    own = {"key": "OILP1", "condition": "< 25", "action": "Show Screen", "args": "EMS"}
    _start(_load(tmp_path, [own]))
    assert data.binds("TSBTN150")
    _pulse("TSBTN150")
    assert map_keys.db.get_item("MAPDCLTR").value == 1
    _pulse("TSBTN133")
    assert map_keys.db.get_item("NAVSRC").value == 1
    # Nothing was overridden, so nothing is logged as such
    assert "Stock data binding" not in caplog.text


def test_a_key_in_both_keeps_the_builders_entry(tmp_path, map_keys, caplog):
    # The builder moved the DECLUTTER key to the waypoints layer.  Their
    # entry runs alone: the stock one on the same key is replaced.
    caplog.set_level(logging.INFO, logger="pyefis.hmi.data")
    _start(_load(tmp_path, [{"key": "TSBTN{id}50", "condition": True,
                             "action": "set value", "args": "MAPFIXES,true"}]))
    _pulse("TSBTN150")
    assert map_keys.db.get_item("MAPFIXES").value is True
    assert map_keys.db.get_item("MAPDCLTR").value == 0
    assert "Stock data binding on TSBTN150 overridden" in caplog.text
    # One INFO line per overridden stock key
    lines = [r for r in caplog.records if "Stock data binding" in r.getMessage()]
    assert len(lines) == 1 and lines[0].levelno == logging.INFO


def test_a_literal_node_key_replaces_the_stock_id_key(tmp_path, map_keys, caplog):
    # On node 1, TSBTN150 written out is the same key as TSBTN{id}50, so the
    # stock step does not fire beside the builder's command.
    caplog.set_level(logging.INFO, logger="pyefis.hmi.data")
    _start(_load(tmp_path, [{"key": "TSBTN150", "condition": True,
                             "action": "set value", "args": "MAPFIXES,true"}]))
    _pulse("TSBTN150")
    assert map_keys.db.get_item("MAPFIXES").value is True
    assert map_keys.db.get_item("MAPDCLTR").value == 0
    assert "Stock data binding on TSBTN150 overridden" in caplog.text


def test_action_none_removes_a_stock_binding(tmp_path, map_keys, caplog):
    caplog.set_level(logging.INFO, logger="pyefis.hmi.data")
    _start(_load(tmp_path, [{"key": "TSBTN{id}50", "action": "none"}]))
    assert not data.binds("TSBTN150")
    _pulse("TSBTN150")
    assert map_keys.db.get_item("MAPDCLTR").value == 0
    assert "Stock data binding on TSBTN150 removed by action: none" in caplog.text
    # The opt-out is a convention, not a bad binding
    assert "Action Not Found" not in caplog.text
    # and it removes only its own key
    assert data.binds("TSBTN133")


def test_an_unedited_install_loads_exactly_as_before(tmp_path, map_keys, caplog):
    # Before the split, the stock entries were the whole bindings list.
    caplog.set_level(logging.INFO, logger="pyefis.hmi.data")
    data.initialize(_stock(), 1)
    before = _loaded()
    _start(_load(tmp_path, None))
    assert _loaded() == before
    assert "Stock data binding" not in caplog.text


def test_a_key_with_two_stock_entries_keeps_both_or_loses_both(tmp_path):
    # TSBTN{id}44 is a launcher: show the screen, then the page.
    pair = [b for b in _stock() if b["key"] == "TSBTN{id}44"]
    assert len(pair) == 2
    kept = data.resolve_layers(_load(tmp_path, None))
    assert [b for b in kept if b["key"] == "TSBTN{id}44"] == \
        [dict(b, layer="stock") for b in pair]
    own = {"key": "TSBTN{id}44", "condition": True, "action": "show screen",
           "args": "EMS"}
    kept = data.resolve_layers(_load(tmp_path, [own]))
    assert [b for b in kept if b["key"] == "TSBTN{id}44"] == [own]


def test_untagged_lists_load_as_one_layer():
    # A list with no layer tags (a test or a hand-made config) keeps every
    # entry, as before the stock layer.
    items = [{"key": "A", "action": "x"}, {"key": "A", "action": "y"}]
    assert data.resolve_layers(items) == items
