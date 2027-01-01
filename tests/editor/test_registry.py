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

"""The instrument-registry test gate -- makes drift between the three mirrors
impossible to merge.

The catalog's single source of truth is ``screenbuilder_factory.REGISTRY``
(``InstrumentSpec`` records). These tests assert:

  * every registered instrument is a real, buildable factory type;
  * a migrated instrument is removed from the legacy curated metadata in
    ``editor/schema.py`` (no double definition -> no drift);
  * the exported schema for a migrated type comes verbatim from its record;
  * the widget actually exposes every ``apply="attr"`` property the record
    declares -- so a renamed/typo'd property fails CI instead of silently
    doing nothing on the panel;
  * a widget's runtime ``LiveBind`` list matches its record's ``bindable``
    props field by field.

See docs/instrument_spec.md and docs/adding_an_instrument.md.
"""

import pytest

from PyQt6.QtGui import QColor

from pyefis.editor import schema as eschema
from pyefis.screens import instrument_spec as ispec
from pyefis.screens import screenbuilder_factory as factory


# Curated lookup tables in editor/schema.py that a migrated instrument must
# NOT also appear in (mapping name -> the container).
_CURATED = {
    "_CATEGORIES": eschema._CATEGORIES,
    "_LABELS": eschema._LABELS,
    "_REQUIRED_OPTIONS": eschema._REQUIRED_OPTIONS,
    "_OPTIONS": eschema._OPTIONS,
    "_NOT_OFFSCREEN_RENDERABLE": eschema._NOT_OFFSCREEN_RENDERABLE,
    "_SVS_CAPABLE": eschema._SVS_CAPABLE,
    "_KEEP_ASPECT": eschema._KEEP_ASPECT,
}


def _ctor_options(spec):
    """Minimal options a widget needs to construct -- its required props seeded
    with their declared defaults (e.g. static_text needs `text`)."""
    return {p.name: p.default for p in spec.properties
            if p.required and p.default is not None}


@pytest.fixture
def hmi_actions(qtbot):
    """Some widgets (e.g. Airspeed_Box) connect to the global hmi.actions signal
    hub in their constructor. Initialise it the way pyEfis does at startup (via
    hmi.initialize) so those widgets can be built in isolation."""
    from pyefis import hmi
    from pyefis.hmi import actionclass
    if hmi.actions is None:
        hmi.actions = actionclass.ActionClass()
        qtbot.addWidget(hmi.actions)
    return hmi.actions


def test_registry_types_are_real_factory_types():
    """A record can only describe an instrument the screen builder can build."""
    unknown = set(factory.REGISTRY) - set(factory.INSTRUMENT_FACTORIES)
    assert not unknown, f"REGISTRY has non-factory types: {unknown}"
    for t, spec in factory.REGISTRY.items():
        assert spec.type == t, f"REGISTRY key {t!r} != spec.type {spec.type!r}"
        assert callable(spec.builder), f"{t}: spec.builder is not callable"
        assert factory.INSTRUMENT_FACTORIES[t] is spec.builder, (
            f"{t}: INSTRUMENT_FACTORIES is not sourced from the registry")


def test_every_factory_type_has_a_record():
    """The curated fallback (eschema._entry_from_curation) is for a factory
    type with no record. Every type is migrated, so none may take it."""
    orphans = set(factory.INSTRUMENT_FACTORIES) - set(factory.REGISTRY)
    assert not orphans, (
        f"factory types with no REGISTRY record: {sorted(orphans)}")


def test_migrated_types_are_not_double_defined_in_curation():
    """Once an instrument is in the registry it owns the metadata; the curated
    fallback in editor/schema.py must not also define it."""
    for t in factory.REGISTRY:
        for name, container in _CURATED.items():
            assert t not in container, (
                f"{t} is migrated to REGISTRY but still in eschema.{name}; "
                f"remove it from the curated metadata")


def test_schema_entry_matches_record():
    """The exported schema for a migrated type is its record, verbatim."""
    s = eschema.build_schema()
    for t, spec in factory.REGISTRY.items():
        entry = s["instruments"][t]
        assert entry["label"] == spec.label
        assert entry["category"] == spec.category
        assert entry["dbkeys"] == list(spec.dbkeys)
        assert entry["keep_aspect"] == spec.keep_aspect
        assert entry["svs_capable"] == spec.svs_capable
        assert entry["offscreen_renderable"] == spec.offscreen_renderable
        assert entry["hidden"] == spec.hidden
        assert entry["preview"] == spec.preview
        assert [c["name"] for c in entry["containers"]] == [
            c.name for c in spec.containers]
        enc = spec.encoder or ispec.EncoderSupport()
        assert entry["encoder"] == {
            "selectable": enc.selectable, "editable": enc.editable,
            "outer_ring": enc.outer_ring, "options": spec.encoder_options()}
        # Options are exactly the declared properties, in order.
        assert list(entry["options"]) == [p.name for p in spec.properties]
        for p in spec.properties:
            field = entry["options"][p.name]
            assert "type" in field
            if p.kind == "enum":
                assert field["enum"] == list(p.enum)
                assert field["default"] in field["enum"]
        # Required options mirror the record.
        assert entry["required_options"] == [
            p.name for p in spec.properties if p.required]


def test_records_are_well_formed():
    """Every property kind is known and enum defaults are valid (the dataclass
    enforces this at construction; assert it stays true through export)."""
    for t, spec in factory.REGISTRY.items():
        names = [p.name for p in spec.properties]
        assert len(names) == len(set(names)), f"{t}: duplicate property names"
        for p in spec.properties:
            assert p.kind in ispec.PROP_KINDS, f"{t}.{p.name}: bad kind {p.kind}"
        for fv in spec.fix_values:
            assert fv.source in ispec.FIX_SOURCES, (
                f"{t}.{fv.name}: bad fix source {fv.source}")


def test_widget_exposes_declared_attr_properties(fix, qtbot, hmi_actions):
    """The keystone anti-drift check: build the real widget and assert it
    exposes every ``apply='attr'`` property the record declares. A renamed or
    misspelt property fails here instead of silently doing nothing in the
    cockpit. (``fix`` defines the FIX db; ``qtbot`` provides the QApplication.)"""
    for t, spec in factory.REGISTRY.items():
        if not spec.builds_in_isolation:
            continue  # needs a real screen / external process / GL; see the flag
        config = {"type": t, "options": _ctor_options(spec)}
        widget = spec.builder(
            None, config, font_percent=0.05,
            font_family="DejaVu Sans Condensed", replace=None)
        qtbot.addWidget(widget)
        for p in spec.properties:
            if p.apply != ispec.APPLY_ATTR:
                continue
            assert hasattr(widget, p.name), (
                f"{t}: widget has no attribute '{p.name}' declared by its "
                f"InstrumentSpec -- the property would silently do nothing")


def test_attr_property_defaults_match_widget(fix, qtbot, hmi_actions):
    """Defaults rule: every apply='attr' property's default matches the widget's
    own constructor default, so the editor seeds exactly what the widget uses
    when an option is absent. Colours are compared by value (the editor uses hex,
    widgets sometimes use named colours); a widget default of None (free-text
    keys / names) is exempt."""
    for t, spec in factory.REGISTRY.items():
        if not spec.builds_in_isolation:
            continue  # needs a real screen / external process / GL; see the flag
        widget = spec.builder(
            None, {"type": t, "options": _ctor_options(spec)}, font_percent=0.05,
            font_family="DejaVu Sans Condensed", replace=None)
        qtbot.addWidget(widget)
        _assert_attr_defaults_match(t, spec, widget)


def _assert_attr_defaults_match(t, spec, widget):
    for p in spec.properties:
        if p.apply != ispec.APPLY_ATTR or p.default is None:
            continue
        actual = getattr(widget, p.name)
        if actual is None:
            continue  # widget carries no default for this knob -- exempt
        if p.kind == "color":
            assert QColor(actual) == QColor(p.default), (
                f"{t}.{p.name}: widget default {actual!r} != spec "
                f"default {p.default!r}")
        elif p.kind in ("number", "integer"):
            assert float(actual) == float(p.default), (
                f"{t}.{p.name}: widget default {actual!r} != spec "
                f"default {p.default!r}")
        else:
            assert actual == p.default, (
                f"{t}.{p.name}: widget default {actual!r} != spec "
                f"default {p.default!r}")


def test_virtual_vfr_attr_defaults_match_widget(fix, qtbot, hmi_actions):
    """The defaults rule for virtual_vfr, which the loop above skips
    (builds_in_isolation=False: an enabled SVS needs a GL screen). With
    synthetic vision off its builder makes a plain AI and never touches GL,
    so every apply='attr' default can be read the same way. SVSFOV2 gives
    this type its own pitch span (30, label range 15) while
    atitude_indicator keeps 50/25; both now meet the rule with no
    exemption."""
    spec = factory.REGISTRY["virtual_vfr"]
    widget = spec.builder(
        None, {"type": "virtual_vfr", "options": {"svs_enabled": False}},
        font_percent=0.05, font_family="DejaVu Sans Condensed", replace=None)
    qtbot.addWidget(widget)
    _assert_attr_defaults_match("virtual_vfr", spec, widget)


def test_action_catalogue_matches_hmi_registry(qtbot, hmi_actions):
    """The Button action catalogue (schema._ACTIONS, soft-controls Phase B) must
    stay in lockstep with the real HMI action registry, so the configurator can
    never offer a verb the runtime doesn't handle -- or miss one it does. The
    three "style" verbs are handled locally by the Button widget, not the HMI
    hub, so they are exempt from the registry comparison."""
    from pyefis import hmi
    real = set(hmi.actions.signalMap)
    hmi_verbs = {a["verb"] for a in eschema._ACTIONS if a["group"] != "style"}
    assert hmi_verbs == real, (
        f"catalogue drift from HMI registry -- missing: {sorted(real - hmi_verbs)}, "
        f"extra: {sorted(hmi_verbs - real)}")
    catalogue = {a["verb"] for a in eschema._ACTIONS}
    assert {"set bg color", "set fg color", "set text"} <= catalogue


# Types that cannot be built standalone (builds_in_isolation=False), mapped to
# the widget class their builder makes, so the knob gate below still reads
# their real enc_* methods. A new such type fails the gate until it is added.
_CLASS_OF_UNBUILDABLE = {
    "about": "AboutSystem",
    "button": "Button",
    "data_annunciation": "DataAnnunciation",
    "data_status": "DataStatus",
    "listbox": "ListBox",
    "tab_section": "TabSection",
    "virtual_vfr": "AI",
    "weston": "Weston",
}


def _widget_class(t, spec, qtbot):
    from pyefis.screens.instrument_table import instrument
    if not spec.builds_in_isolation:
        return instrument(_CLASS_OF_UNBUILDABLE[t])
    widget = spec.builder(
        None, {"type": t, "options": _ctor_options(spec)}, font_percent=0.05,
        font_family="DejaVu Sans Condensed", replace=None)
    qtbot.addWidget(widget)
    return type(widget)


def test_encoder_support_matches_widget(fix, qtbot, hmi_actions):
    """The knob catalogue (pyEfis #97) against the widgets, the way the
    action catalogue is held to the HMI registry: each record's
    EncoderSupport must match the enc_* methods the real widget has, so the
    configurator can never offer the knob walk to an instrument that ignores
    it, or miss one that takes it. ``selectable`` is exactly the test
    apply_options uses to enrol an ``encoder_order``."""
    unbuildable = {t for t, spec in factory.REGISTRY.items()
                   if not spec.builds_in_isolation}
    assert unbuildable == set(_CLASS_OF_UNBUILDABLE), (
        "map every builds_in_isolation=False type to its widget class in "
        "_CLASS_OF_UNBUILDABLE")
    for t, spec in factory.REGISTRY.items():
        cls = _widget_class(t, spec, qtbot)
        real = {
            "selectable": callable(getattr(cls, "enc_selectable", None)),
            "editable": callable(getattr(cls, "enc_changed", None)),
            "outer_ring": callable(getattr(cls, "enc_outer_changed", None)),
        }
        enc = spec.encoder or ispec.EncoderSupport()
        declared = {"selectable": enc.selectable, "editable": enc.editable,
                    "outer_ring": enc.outer_ring}
        assert declared == real, (
            f"{t}: record says {declared}, widget {cls.__name__} has {real}")


def test_gauges_declare_every_knob_option_they_read(fix, qtbot, hmi_actions):
    """Every AbstractGauge widget honours the same knob options, so each
    declares the full set and nothing else; and every option in the set is
    read by the gauge code, not just initialised (``encoder_num_excluded`` is
    set in __init__ and never read, so it stays out)."""
    import inspect
    import re
    from pyefis.instruments.gauges.abstract import AbstractGauge
    source = inspect.getsource(AbstractGauge)
    full = None
    for t, spec in factory.REGISTRY.items():
        cls = _widget_class(t, spec, qtbot)
        opts = spec.encoder_options()
        if not issubclass(cls, AbstractGauge):
            assert not [o for o in opts if o != "touch_edit"], (
                f"{t}: gauge knob options on a non-gauge widget: {opts}")
            continue
        full = full or opts
        assert opts == full, f"{t}: knob options {opts} != {full}"
    assert full, "no AbstractGauge type in the registry"
    for name in full:
        reads = len(re.findall(rf"self\.{name}\b(?!\s*=[^=])", source))
        assert reads, f"AbstractGauge never reads {name}"


def test_virtual_vfr_dbkeys_are_the_keys_the_widget_reads():
    """The virtual_vfr record lists the FIX keys the widget consumes: the
    attitude keys plus LAT/LONG/TALT for the SVS camera (TALT, not
    the baro-corrected ALT: SVSALT1). COURSE went with the
    legacy CIFP overlay, its only reader (VVFR1, AER-5417); HEAD was never
    read (#46)."""
    dbkeys = factory.REGISTRY["virtual_vfr"].dbkeys
    assert set(dbkeys) == {"PITCH", "ROLL", "ALAT", "TAS", "LAT", "LONG", "TALT"}
    assert "COURSE" not in dbkeys and "HEAD" not in dbkeys


def test_data_status_is_hidden_from_the_palette():
    """The data-management boot screen is system-managed (gui forces it on
    boot), so data_status is hidden from the configurator palette, while the
    data-currency annunciator placed on flight screens stays visible."""
    s = eschema.build_schema()
    assert factory.REGISTRY["data_status"].hidden is True
    assert s["instruments"]["data_status"]["hidden"] is True
    assert s["instruments"]["data_annunciation"]["hidden"] is False
    hidden = {t for t, e in s["instruments"].items() if e.get("hidden")}
    assert "data_status" in hidden


def test_superseded_types_are_hidden_from_the_palette():
    """airspeed_box and heading_display are deprecated in favour of the Value
    Text widget, so they are hidden from the palette -- but they remain real,
    buildable types in the schema so panels that already place them still load
    and render."""
    s = eschema.build_schema()
    for t in ("airspeed_box", "heading_display"):
        assert factory.REGISTRY[t].hidden is True, t
        assert s["instruments"][t]["hidden"] is True, t
        # still present + buildable -- hidden only suppresses palette placement
        assert t in factory.INSTRUMENT_FACTORIES, t


# --- Live bindings: the widget's LiveBind list against the record (INS2) ----
# A widget that takes runtime control keys lists them in _live_binding_specs(),
# which restates the semantics, key option, ladder and enum of each ``bindable``
# Prop. These tests hold the two together, field by field.

def _binding_mismatches(spec, binds):
    """Every difference between *spec*'s bindable props and *binds* (a
    widget's LiveBind list), as readable strings; empty when they agree."""
    problems = []
    names = {p.name for p in spec.properties}
    fixkeys = {p.name for p in spec.properties if p.kind == "fixkey"}
    declared = {p.name: p for p in spec.properties if p.bindable}
    live = {}
    for b in binds:
        if b.attr in live:
            problems.append(f"{b.attr}: two LiveBinds on the widget")
        live[b.attr] = b
    for name in sorted(set(declared) - set(live)):
        problems.append(f"{name}: bindable in the record, no LiveBind")
    for name in sorted(set(live) - set(declared)):
        problems.append(f"{name}: LiveBind on the widget, not bindable in "
                        "the record")
    for name in sorted(set(declared) & set(live)):
        p, b = declared[name], live[name]
        enum = (tuple(p.enum or ()) if p.bindable.semantics == "enum"
                else ())
        want = {"semantics": p.bindable.semantics,
                "key_option": p.bindable.key_option or f"{name}_key",
                "ladder_option": p.bindable.ladder_option,
                "enum": enum}
        got = {"semantics": b.semantics, "key_option": b.key_option,
               "ladder_option": b.ladder_option, "enum": tuple(b.enum)}
        for field_name, value in want.items():
            if got[field_name] != value:
                problems.append(f"{name}.{field_name}: record {value!r}, "
                                f"widget {got[field_name]!r}")
        if want["key_option"] not in fixkeys:
            problems.append(f"{name}: key option {want['key_option']!r} is "
                            "not a fixkey prop of the record")
        if want["ladder_option"] and want["ladder_option"] not in names:
            problems.append(f"{name}: ladder option "
                            f"{want['ladder_option']!r} is not a prop of the "
                            "record")
    return problems


def _live_binds(t, spec, qtbot):
    """The widget's LiveBind list, or None if its class takes no live
    bindings."""
    cls = _widget_class(t, spec, qtbot)
    if not hasattr(cls, "_live_binding_specs"):
        return None
    assert spec.builds_in_isolation, (
        f"{t}: {cls.__name__} has _live_binding_specs but cannot be built "
        "standalone; teach this test to read its bindings")
    widget = spec.builder(
        None, {"type": t, "options": _ctor_options(spec)}, font_percent=0.05,
        font_family="DejaVu Sans Condensed", replace=None)
    qtbot.addWidget(widget)
    return widget._live_binding_specs()


def test_live_bindings_match_the_record(fix, qtbot, hmi_actions):
    """Every widget with _live_binding_specs agrees with its record's
    bindable props on semantics, key option, ladder option and enum; and a
    record with bindable props has a widget that reads them."""
    checked = []
    for t, spec in factory.REGISTRY.items():
        binds = _live_binds(t, spec, qtbot)
        if binds is None:
            bindable = [p.name for p in spec.properties if p.bindable]
            assert not bindable, (
                f"{t}: record marks {bindable} bindable, but the widget has "
                "no _live_binding_specs to read them")
            continue
        assert _binding_mismatches(spec, binds) == [], t
        checked.append(t)
    assert "moving_map" in checked     # the check is not vacuous


@pytest.mark.parametrize("change", [
    {"semantics": "bool"},
    {"key_option": "range_ctl_key"},
    {"ladder_option": "range_steps"},
    {"enum": ("north_up", "track_up")},
    {"attr": "range_nautical"},
])
def test_live_binding_check_catches_a_seeded_mismatch(fix, qtbot,
                                                      hmi_actions, change):
    """Seed one wrong field into the map's real LiveBind list: the check
    must name it. ``enum`` is seeded on the orientation binding (reordered,
    so 0 would select north-up), the rest on range."""
    import dataclasses
    spec = factory.REGISTRY["moving_map"]
    binds = _live_binds("moving_map", spec, qtbot)
    attr = "orientation" if "enum" in change else "range_nm"
    seeded = [dataclasses.replace(b, **change) if b.attr == attr else b
              for b in binds]
    problems = _binding_mismatches(spec, seeded)
    assert problems, change
    field_name = next(iter(change))
    if field_name != "attr":
        assert any(f".{field_name}:" in p for p in problems), problems
