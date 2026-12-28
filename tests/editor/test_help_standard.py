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

"""The option presentation fields and the help-standard ratchet (DSC1)."""

import dataclasses

import pytest

from pyefis.editor import help_standard as hs
from pyefis.editor import schema as eschema
from pyefis.screens import instrument_spec as ispec
from pyefis.screens import screenbuilder_factory as factory
from pyefis.screens.instrument_spec import InstrumentSpec, Prop

GOOD_HELP = ("how far ahead the map draws, in nautical miles; shorten it "
             "for a busy terminal area")


def _good(**kw):
    """A number option that meets the whole standard; override one field to
    break one rule."""
    args = dict(name="lookahead_nm", kind="number", default=10.0,
                label="Look-ahead", help=GOOD_HELP, minimum=1.0,
                maximum=50.0, unit="NM", group="display", tier="basic")
    args.update(kw)
    return Prop(**args)


# --- the ratchet ------------------------------------------------------------

def test_registry_holds_to_the_baseline():
    """No option fails a rule the baseline does not list, and the baseline
    lists nothing that now passes -- so it can only shrink."""
    new, fixed = hs.compare(hs.audit(factory.REGISTRY), hs.load_baseline())
    assert not new, (
        "options that fail the help standard (docs/instrument_spec.md, "
        "'The help standard'); fix the option, do not add it to the "
        "baseline:\n" + "\n".join(f"  {t}.{n}: {r}" for t, n, r in new))
    assert not fixed, (
        "these now pass; run `python -m pyefis.editor.help_standard "
        "--write-baseline` to shrink the baseline:\n"
        + "\n".join(f"  {t}.{n}: {r}" for t, n, r in fixed))


def _registry_with(prop, onto="airspeed_tape"):
    reg = dict(factory.REGISTRY)
    spec = reg[onto]
    reg[onto] = dataclasses.replace(
        spec, properties=list(spec.properties) + [prop])
    return reg


def test_a_new_option_with_no_group_fails_the_ratchet():
    """The ratchet catches a new option added to a real record with no
    group; the same option with a group and tier passes (the control)."""
    baseline = hs.load_baseline()
    new, _ = hs.compare(hs.audit(_registry_with(_good(group=""))), baseline)
    assert new == [("airspeed_tape", "lookahead_nm", "no_group")]
    new, _ = hs.compare(hs.audit(_registry_with(_good())), baseline)
    assert new == []


def test_the_baseline_file_is_what_write_baseline_writes():
    """The committed file is in the one-line-per-option form, sorted, so a
    diff names the options a change fixed."""
    with open(hs.BASELINE, encoding="utf-8") as fh:
        text = fh.read()
    assert text == hs.dumps(hs.load_baseline())
    assert list(hs.load_baseline()) == sorted(hs.load_baseline())


# --- the rules ---------------------------------------------------------------

def test_a_good_option_passes_every_rule():
    assert hs.check_prop(_good()) == []


@pytest.mark.parametrize("override, rule", [
    ({"group": ""}, "no_group"),
    ({"tier": ""}, "no_tier"),
    ({"help": ""}, "help_missing"),
    ({"help": "how far ahead the map draws"}, "help_short"),
    ({"label": "How far ahead the map draws, in nautical miles",
      "help": "How far ahead the map draws, in nautical miles."},
     "help_restates_label"),
    ({"help": GOOD_HELP + "; the tiles come from map/tiles.sqlite"},
     "help_names_path"),
    ({"help": GOOD_HELP + " (see docs/manual)"}, "help_names_path"),
    ({"help": GOOD_HELP + " (AER-1234)"}, "help_names_backlog_id"),
    ({"help": GOOD_HELP + ", see #97"}, "help_names_backlog_id"),
    ({"help": GOOD_HELP + "; drawn by the TileRenderer"}, "help_names_code"),
    ({"help": GOOD_HELP + "; needs show_tas on"}, "help_names_code"),
    ({"help": GOOD_HELP + "; read in `paint`"}, "help_names_code"),
    ({"unit": ""}, "number_no_unit"),
    ({"maximum": None}, "number_no_range"),
])
def test_each_rule_fires_on_its_own_fault(override, rule):
    assert hs.check_prop(_good(**override)) == [rule]


def test_pilot_words_are_not_code_or_ids():
    """Units, the product name, FIX key names and the instrument's own enum
    values are what a pilot or panel designer reads; none trips a rule."""
    words = ("sets kHz spacing and inHg or hPa; names COMCMD1 and MAPNM1 in "
             "pyEfis; pick cross_pointer for two bars")
    p = _good(help=words)
    spec = InstrumentSpec(type="t", label="T", category="other", properties=[
        p, Prop("fd_style", "enum", default="single_cue",
                enum=["single_cue", "cross_pointer"])])
    assert hs.check_prop(p, spec) == []
    assert hs.check_prop(p) == ["help_names_code"]   # no spec, no enum values


def test_only_numbers_need_a_unit_and_a_range():
    p = _good(kind="boolean", default=True, minimum=None, maximum=None,
              unit="")
    assert hs.check_prop(p) == []


# --- the semantic checks -----------------------------------------------------

@pytest.mark.parametrize("override, message", [
    ({"group": "misc"}, "unknown group"),
    ({"tier": "expert"}, "unknown tier"),
    ({"unit": " NM"}, "stray spaces"),
    ({"depends_on": "lookahead_nm"}, "names itself"),
    ({"doc": "Moving map#range"}, "Page or Page#anchor"),
])
def test_prop_rejects_a_bad_presentation_field(override, message):
    with pytest.raises(ValueError, match=message):
        _good(**override)


def test_closed_lists_are_what_the_schema_offers():
    s = eschema.build_schema()
    assert [g["id"] for g in s["option_groups"]] == list(ispec.PROP_GROUPS)
    assert all(g["label"] and g["help"] for g in s["option_groups"])
    assert s["option_tiers"] == ["basic", "advanced"]


def _spec(*props):
    return InstrumentSpec(type="t", label="T", category="other",
                          properties=list(props))


def test_depends_on_names_a_boolean_or_enum_of_the_same_instrument():
    gate = Prop("layer_roads", "boolean", default=True)
    _spec(gate, _good(depends_on="layer_roads"))              # accepted
    _spec(Prop("style", "enum", default="a", enum=["a", "b"]),
          _good(depends_on="style"))                          # accepted
    with pytest.raises(ValueError, match="does not declare"):
        _spec(_good(depends_on="layer_roads"))
    with pytest.raises(ValueError, match="must be boolean or enum"):
        _spec(Prop("range_nm", "number", default=5.0),
              _good(depends_on="range_nm"))


def test_depends_on_may_not_cycle():
    a = Prop("a", "boolean", default=True, depends_on="b")
    b = Prop("b", "boolean", default=True, depends_on="a")
    with pytest.raises(ValueError, match="cycle"):
        _spec(a, b)


# --- the round trip ----------------------------------------------------------

def test_presentation_fields_reach_the_schema():
    gate = Prop("layer_roads", "boolean", default=True)
    colour = Prop("road_color", "color", default="#ffffff",
                  token="ink.primary")
    p = _good(depends_on="layer_roads", doc="Moving-Map#range")
    entry = eschema._entry_from_spec(_spec(gate, colour, p))
    field = entry["options"]["lookahead_nm"]
    assert {k: field[k] for k in
            ("group", "tier", "unit", "depends_on", "doc")} == {
        "group": "display", "tier": "basic", "unit": "NM",
        "depends_on": "layer_roads", "doc": "Moving-Map#range"}
    assert entry["options"]["road_color"]["token"] == "ink.primary"
    # Unsorted: group and tier are present and null, the rest absent.
    bare = entry["options"]["layer_roads"]
    assert bare["group"] is None and bare["tier"] is None
    assert not {"unit", "depends_on", "doc", "token"} & set(bare)


def test_every_registry_option_exports_its_fields():
    """The round trip over the real catalog: what each Prop says is what
    schema.json carries, token included."""
    s = eschema.build_schema()
    tokens = 0
    for t, spec in factory.REGISTRY.items():
        for p in spec.properties:
            field = s["instruments"][t]["options"][p.name]
            assert field["group"] == (p.group or None), (t, p.name)
            assert field["tier"] == (p.tier or None), (t, p.name)
            for key in ("unit", "depends_on", "doc", "token"):
                assert field.get(key, "") == getattr(p, key), (t, p.name, key)
            tokens += bool(p.token)
    assert tokens, "no option carries a token; the export is untested"
