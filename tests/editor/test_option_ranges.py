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

"""What pyEfis ships stays inside the ranges its records declare (ENCORD1).

A ``Prop`` range is a save refusal in the configurator: it exports with the
schema and the configurator refuses any design whose value falls outside it.
So every number a stock screen or include carries, and every number a palette
group drops, has to sit inside its option's range, or the stock design cannot
be saved. DSC2 gave ``encoder_order`` 0 to 999 while the stock knob walk is
numbered 1000xx to 6000xx; this test is the one that would have caught it.
"""

import glob
import os

import pytest
import yaml

from pyefis.editor import groups as egroups
from pyefis.screens.screenbuilder_factory import REGISTRY

CONFIG = os.path.join(os.path.dirname(__file__), "..", "..",
                      "src", "pyefis", "config")


def _instrument_options(node, type_=None):
    """``(type, options)`` for every instrument under *node*.

    A ganged instrument's children take its type less ``ganged_`` and its
    group's ``common_options``, as the screen builder gives them.
    """
    if isinstance(node, list):
        for item in node:
            yield from _instrument_options(item, type_)
        return
    if not isinstance(node, dict):
        return
    type_ = node.get("type", type_)
    if isinstance(type_, str):
        type_ = type_.replace("ganged_", "")
    if isinstance(node.get("common_options"), dict):
        yield type_, node["common_options"]
    if isinstance(node.get("options"), dict):
        yield type_, node["options"]
    for key, value in node.items():
        if key not in ("options", "common_options"):
            yield from _instrument_options(value, type_)


def _shipped():
    """``(where, type, options)`` over the stock config tree and the groups."""
    for path in sorted(glob.glob(os.path.join(CONFIG, "**", "*.yaml"),
                                 recursive=True)):
        with open(path, encoding="utf-8") as fh:
            try:
                doc = yaml.safe_load(fh)
            except yaml.YAMLError:
                continue
        where = os.path.relpath(path, CONFIG)
        for type_, options in _instrument_options(doc):
            yield where, type_, options
    for group in egroups.GROUPS:
        for type_, options in _instrument_options(group["instruments"]):
            yield f"groups:{group['id']}", type_, options


def _out_of_range():
    out = []
    for where, type_, options in _shipped():
        spec = REGISTRY.get(type_)
        if spec is None:
            continue
        props = {p.name: p for p in spec.properties}
        for name, value in options.items():
            prop = props.get(name)
            if prop is None or isinstance(value, bool) \
                    or not isinstance(value, (int, float)):
                continue
            if (prop.minimum is not None and value < prop.minimum) or \
                    (prop.maximum is not None and value > prop.maximum):
                out.append(f"{where}: {type_} {name} {value} is not allowed "
                           f"({prop.minimum} to {prop.maximum})")
    return out


def test_the_walk_finds_the_shipped_numbers():
    """The walk reaches a stock include, a ganged child and a group entry, so
    an empty failure list below means something."""
    seen = {(w, t, o.get("encoder_order")) for w, t, o in _shipped()}
    assert ("includes/trim/pitch-slider-button-control.yaml",
            "vertical_bar_gauge", 200010) in seen
    assert ("screens/ems.yaml", "button", 600031) in seen
    assert ("groups:trim-pitch", "vertical_bar_gauge", 200010) in seen


def test_every_shipped_number_is_inside_its_range():
    assert _out_of_range() == []


@pytest.mark.parametrize("value", [100001, 200010, 400028, 600034])
def test_the_documented_knob_blocks_fit_the_range(value):
    """docs/wiki/Customizing-Beyond-the-Configurator.md numbers the stock
    walk in blocks 1000xx to 6000xx."""
    prop = next(p for p in REGISTRY["button"].properties
                if p.name == "encoder_order")
    assert prop.minimum <= value <= prop.maximum
