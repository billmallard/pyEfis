#  Copyright (c) 2026 Bill Mallard
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 59 Temple Place - Suite 330, Boston, MA 02111-1307, USA.

"""The editor palette's group catalog (groups.json).

TRIMPAL1 (pyEfis#1089): Pitch, Roll and Yaw Trim are ready-made entries,
one bar gauge each in the trim style (TRIMIND1), so a builder finds them in
the palette instead of setting six options on a plain bar gauge.
"""

import json
import os

import pytest
import yaml

from pyefis.editor import groups as egroups
from pyefis.editor import schema as eschema
from pyefis.instruments import gauges

CONFIG = os.path.join(os.path.dirname(__file__), "..", "..",
                      "src", "pyefis", "config")
TRIM = {
    "trim-pitch": ("includes/trim/pitch-slider-button-control.yaml",
                   gauges.VerticalBar),
    "trim-roll": ("includes/trim/roll-slider-button-control.yaml",
                  gauges.HorizontalBar),
    "trim-yaw": ("includes/trim/yaw-slider-button-control.yaml",
                 gauges.HorizontalBar),
}
WIDGET_SIZE = (100, 100)


def _by_id():
    return {g["id"]: g for g in egroups.build_groups()["groups"]}


def _stock_gauge(include):
    """The bar gauge of a stock trim include (its first instrument)."""
    with open(os.path.join(CONFIG, include), encoding="utf-8") as fh:
        doc = yaml.safe_load(fh)
    gauge = doc["instruments"][0]
    assert gauge["type"].endswith("_bar_gauge")
    return gauge


@pytest.fixture
def widget(qtbot):
    def make(cls):
        w = cls()
        w.resize(*WIDGET_SIZE)
        qtbot.addWidget(w)
        return w
    return make


@pytest.mark.parametrize("gid", sorted(TRIM))
def test_trim_entry_is_one_instrument_of_the_stock_type(gid):
    entry = _by_id()[gid]
    include, _ = TRIM[gid]
    assert entry["category"] == "trim"
    assert len(entry["instruments"]) == 1
    child = entry["instruments"][0]
    assert child["type"] == _stock_gauge(include)["type"]
    # The child fills the entry's box, so the dropped instrument is the
    # entry's defaultSpan exactly.
    assert (child["row"], child["column"]) == (0, 0)
    assert child["span"] == {"rows": entry["grid"]["rows"],
                             "columns": entry["grid"]["columns"]}


@pytest.mark.parametrize("gid", sorted(TRIM))
def test_trim_entry_options_equal_the_stock_include(gid, widget):
    """Every option of the stock include's gauge, less any the widget never
    reads (yaw's bar_width_percent: only VerticalBar has one)."""
    include, cls = TRIM[gid]
    stock = _stock_gauge(include)["options"]
    w = widget(cls)
    read = {k: v for k, v in stock.items()
            if k in eschema.build_schema()["instruments"][
                _stock_gauge(include)["type"]]["options"]
            or hasattr(w, k)}
    assert _by_id()[gid]["instruments"][0]["options"] == read
    assert set(stock) - set(read) <= {"bar_width_percent"}


@pytest.mark.parametrize("gid", sorted(TRIM))
def test_trim_entry_options_are_valid_against_the_schema(gid, widget):
    child = _by_id()[gid]["instruments"][0]
    specs = eschema.build_schema()["instruments"][child["type"]]["options"]
    w = widget(TRIM[gid][1])
    kinds = {"string": str, "fixkey": str, "boolean": bool, "integer": int}
    for name, value in child["options"].items():
        spec = specs.get(name)
        if spec is None:
            # Not declared (show_value): apply_options sets it as an
            # attribute, so the widget must carry one of the same type.
            assert hasattr(w, name), f"{gid}: {name} is neither declared nor read"
            assert type(getattr(w, name)) is type(value), name
            continue
        if spec["type"] == "enum":
            assert value in spec["enum"], f"{gid}: {name}={value!r}"
        else:
            assert isinstance(value, kinds[spec["type"]]), f"{gid}: {name}"
            if spec["type"] == "integer":
                assert not isinstance(value, bool), name
    assert child["options"]["bar_style"] == "trim"
    assert child["options"]["show_value"] is False
    assert child["options"]["show_units"] is False


def test_trim_default_sizes_are_tall_for_pitch_and_wide_for_roll_and_yaw():
    g = _by_id()
    pitch = g["trim-pitch"]["defaultSpan"]
    assert pitch["rows"] > pitch["columns"]
    for gid in ("trim-roll", "trim-yaw"):
        span = g[gid]["defaultSpan"]
        assert span["columns"] > span["rows"]


def test_the_engine_groups_are_unchanged():
    """The five CHT/EGT clusters keep their ids, order and child count; the
    trim entries come after them."""
    ids = [g["id"] for g in egroups.build_groups()["groups"]]
    assert ids == ["cht-4cyl", "egt-4cyl", "cht-2cyl", "egt-2cyl",
                   "engine-4cyl", "trim-pitch", "trim-roll", "trim-yaw"]
    counts = {g["id"]: len(g["instruments"])
              for g in egroups.build_groups()["groups"]}
    assert [counts[i] for i in ids[:5]] == [4, 4, 2, 2, 8]


def test_catalog_serialises():
    assert json.loads(egroups.to_json()) == egroups.build_groups()
