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

"""Instrument schema exporter for the End-User Configuration Manager.

The visual editor needs a machine-readable description of every instrument it
can place: the palette of types, each type's default FIX dbkeys and options,
which options are required, and whether the type can be previewed offscreen
(GL/SVS widgets cannot -- they get a placeholder thumbnail instead).

The single source is the instrument registry,
``pyefis.screens.screenbuilder_factory.REGISTRY``: one ``InstrumentSpec`` record
per type carries the type list, default dbkeys, options and the editor
metadata (label, palette category, required options, offscreen-renderable /
SVS-capable / keep-aspect flags). Each entry is built from its record by
``_entry_from_spec``, so the schema cannot drift from what the screen builder
instantiates.

The curated tables below are empty: every type has a record. They and
``_entry_from_curation`` remain only as the fallback shape for a factory type
with no record, which tests/editor/test_registry.py does not allow.

CLI::

    python -m pyefis.editor.schema            # write JSON to stdout
    python -m pyefis.editor.schema -o out.json
"""

import argparse
import json
import re
import subprocess
from pathlib import Path

from pyefis.screens.screenbuilder_factory import (
    INSTRUMENT_DEFAULT_OPTIONS,
    INSTRUMENT_DEFAULTS,
    INSTRUMENT_FACTORIES,
    REGISTRY,
)
from pyefis.screens import instrument_spec as ispec
from pyefis.screens.screenbuilder_preferences import DEFAULT_FONT_FAMILY

# v3: instruments migrated to screenbuilder_factory.REGISTRY are sourced from
# their InstrumentSpec record; every instrument entry now also carries a
# `preview` block (category 3) and a `fix_values` list (category 2). (Every
# type is now migrated; the curated metadata in this module is empty.)
# v4: every instrument entry carries an `encoder` block -- how it takes the
# screen knob and which knob options it honours (pyEfis #97).
# Still v4: an option field may carry group/tier/unit/depends_on/doc/token and
# the schema lists option_groups/option_tiers (DSC1). The keys are additive, so
# an editor that ignores them reads the schema as before.
SCHEMA_VERSION = 4

# ---------------------------------------------------------------------------
# Curated editor-affordance metadata -- the pre-registry source, now empty.
# A migrated type may not appear here (tests/editor/test_registry.py); a new
# type gets a REGISTRY record instead.
# ---------------------------------------------------------------------------

# Palette grouping for the editor's instrument picker.
# Every instrument is migrated -- category, label, options, flags etc. all come
# from the registry records (_entry_from_spec). These curated tables are empty
# and retained only as the transitional fallback for any future un-migrated type.
_CATEGORIES = {}

# Human-friendly labels where the prettified type name isn't good enough.
_LABELS = {
    # All migrated -- labels come from registry records.
}

# Options the factory *requires* -- the screen builder raises (or the widget is
# meaningless) without them. Derived by reading the build_* factories.
_REQUIRED_OPTIONS = {
    # All types with required options are migrated; required_options now come
    # from each record's required Props.
}

# Types whose GL surface (or external compositor) does NOT initialise under the
# offscreen Qt platform, so they can't produce a server-side thumbnail. The
# render service returns a placeholder image for these.
# All migrated -- offscreen_renderable=False on the virtual_vfr / weston records
# now carries this. Empty set() not {} (which is a dict).
_NOT_OFFSCREEN_RENDERABLE = set()

# Types that can host the GL Synthetic Vision overlay via an `svs:` option.
# (The attitude indicator renders fine offscreen *without* svs; with svs its GL
# layer won't, so the render service placeholders when `svs` is present.)
# All migrated -- svs_capable comes from the atitude_indicator / virtual_vfr
# registry records. Empty set() not {} (which is a dict).
_SVS_CAPABLE = set()

# Fixed-aspect (round / square) instruments: the editor letterboxes these
# (object-fit: contain) instead of stretching, so a dial stays round. Tapes,
# bars and text stretch to their box.
# All keep-aspect instruments are migrated -- keep_aspect comes from their
# registry records (turn_coordinator, vsi_dial, arc_gauge, atitude_indicator,
# airspeed_dial, altimeter_dial, HSI). Empty set() not {} (which is a dict).
_KEEP_ASPECT = set()

# Layout fields every instrument accepts at the screen-builder level (not
# instrument options). Informational, for the editor's inspector.
_LAYOUT_FIELDS = {
    "row": "Grid row of the top-left corner (0-based).",
    "column": "Grid column of the top-left corner (0-based).",
    "span": "{rows, columns}: how many grid cells the instrument occupies.",
    "move": "{shrink: percent, justify: [top|bottom|left|right]} fine placement.",
    "disabled": "Feature-flag name resolved via the preferences `enabled:` "
                "section (string), or a literal bool to hide the instrument.",
}

# Options accepted by (almost) every instrument, forwarded by the factory.
# font_family is an enum of fonts reliably present on a device: the DejaVu
# family of a stock Raspberry Pi OS, and B612, which pyEfis bundles
# (src/pyefis/fonts, FONT1). Instrument-style segmented fonts (DSEG7/DSEG14)
# would need a delivered font pack first.
_COMMON_OPTIONS = {
    "font_family": {
        # The screen builder's default, which every instrument draws in when
        # its config names none -- including value_text, whose widget
        # constructor says Open Sans but is always handed this one.
        "type": "enum", "default": DEFAULT_FONT_FAMILY, "label": "Font family",
        # DejaVu ships on every Pi, and pyEfis bundles B612 (FONT1). The other
        # sans-serifs (Inter/Roboto/Open Sans/Noto) are delivered by the font
        # pack. The editor loads them as web fonts for live preview.
        "enum": ["DejaVu Sans Condensed", "DejaVu Sans", "DejaVu Sans Mono",
                 "B612", "Inter", "Roboto", "Open Sans"],
    },
    "font_percent": {"type": "number", "default": None, "min": 0, "max": 1,
                     "step": 0.01, "label": "Font size (fraction of height)"},
}


# Curated, editor-facing editable options per type (beyond the common font
# options above). Drives the properties panel. Field metadata:
#   type: number|string|boolean|color|enum   default:   label:   [enum/min/max]
# A practical subset of what each widget accepts, kept in sync with the build_*
# factories + docs/screenbuilder.md. NOTE: V-speeds / gauge warn-alarm bands are
# NOT here -- those are FIX-database (fix-gateway) values, not layout (see #64).
# Every instrument is migrated -- options come from each registry record's
# Props. Empty, retained as the transitional fallback for future types.
_OPTIONS = {}


def _prettify(instrument_type):
    """Title-case a snake_case type name for display."""
    return instrument_type.replace("_", " ").title()


def _infer_type(value):
    """Best-effort JSON-schema-ish type name for a default option value."""
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, (list, tuple)):
        return "array"
    if isinstance(value, dict):
        return "object"
    return "string"


def _default_options(instrument_type):
    """Typed default-option metadata from INSTRUMENT_DEFAULT_OPTIONS."""
    raw = INSTRUMENT_DEFAULT_OPTIONS.get(instrument_type)
    if not raw:
        return {}
    return {
        name: {"type": _infer_type(value), "default": value}
        for name, value in raw.items()
    }


# Map an instrument_spec.Prop.kind to the editor's option-field "type". The
# editor renders one input per field type; "fixkey" is a FIX-database key,
# rendered as a type-ahead over the FIX key catalog (datalist#fixkeys), so it is
# carried through rather than flattened to a plain text input. "aircraft_ref"
# is a picker over an aircraft-profile collection; the field also carries its
# `source`, `multi` and `resolves` (FUEL1 brief section 5).
_KIND_TO_FIELD_TYPE = {
    "string": "string", "number": "number", "integer": "integer",
    "boolean": "boolean", "enum": "enum", "color": "color",
    "fixkey": "fixkey", "aircraft_ref": "aircraft_ref",
}


def _prop_to_field(p):
    """Render an ``instrument_spec.Prop`` as editor option-field metadata."""
    field = {"type": _KIND_TO_FIELD_TYPE[p.kind], "default": p.default,
             "label": p.label}
    if p.enum is not None:
        field["enum"] = list(p.enum)
    if p.minimum is not None:
        field["min"] = p.minimum
    if p.maximum is not None:
        field["max"] = p.maximum
    if p.step is not None:
        field["step"] = p.step
    if p.help:
        field["help"] = p.help
    # Presentation (DSC1). group and tier are always present, null until the
    # option is sorted, so the editor can tell "not yet sorted" from a typo;
    # the rest appear only when the option sets them.
    field["group"] = p.group or None
    field["tier"] = p.tier or None
    for key in ("unit", "depends_on", "doc", "token"):
        if getattr(p, key):
            field[key] = getattr(p, key)
    if p.kind == "aircraft_ref":
        # The editor fetches the picker's items from the refs endpoint for
        # `source`; the configurator's resolver writes `resolves` onto the
        # served config and drops the reference itself.
        field["source"] = p.source
        field["multi"] = p.multi
        field["resolves"] = dict(p.resolves or {})
    if p.bindable is not None:
        # A live-bindable setting (control_bindings.md): the configurator's
        # binding surface reads this to offer "drive this with a control" and to
        # write the <key_option> that names the FIX key.
        b = p.bindable
        field["bindable"] = {"semantics": b.semantics,
                             "key_option": b.key_option}
        if b.ladder_option:
            field["bindable"]["ladder_option"] = b.ladder_option
        if b.step:
            field["bindable"]["step"] = b.step
    return field


def _encoder_entry(spec):
    """The ``encoder`` block for one instrument (pyEfis #97): whether it can
    join the knob walk (``encoder_order``), whether the knob edits it once it
    has focus, whether the outer ring has its own action, and the knob options
    it honours. The options are its own declared properties, so their field
    metadata is under ``options``; this lists the names. ``None`` (or an
    unmigrated type) exports all-false with no options."""
    enc = getattr(spec, "encoder", None)
    return {
        "selectable": bool(enc and enc.selectable),
        "editable": bool(enc and enc.editable),
        "outer_ring": bool(enc and enc.outer_ring),
        "options": spec.encoder_options() if spec is not None else [],
    }


def _entry_from_spec(spec):
    """Schema entry for a migrated instrument, sourced entirely from its
    registry record (category 1 properties + category 2 fix_values +
    category 3 preview). This is the single source of truth."""
    return {
        "label": spec.label,
        "category": spec.category,
        "dbkeys": list(spec.dbkeys),
        "default_options": {
            p.name: {"type": _KIND_TO_FIELD_TYPE[p.kind], "default": p.default}
            for p in spec.properties if p.default is not None},
        "required_options": [p.name for p in spec.properties if p.required],
        "options": {p.name: _prop_to_field(p) for p in spec.properties},
        "offscreen_renderable": spec.offscreen_renderable,
        "svs_capable": spec.svs_capable,
        "keep_aspect": spec.keep_aspect,
        "hidden": spec.hidden,
        "preview": dict(spec.preview),
        "fix_values": [
            {"name": fv.name, "source": fv.source, "label": fv.label,
             "dbkey": fv.dbkey, "units": fv.units, "help": fv.help}
            for fv in spec.fix_values],
        "containers": [
            {"name": c.name, "label": c.label, "help": c.help}
            for c in spec.containers],
        "encoder": _encoder_entry(spec),
    }


def _entry_from_curation(instrument_type):
    """Schema entry for a factory type with no REGISTRY record, from the
    curated metadata in this module. Every type has a record and the curated
    tables are empty, so no shipped type takes this path; it keeps the entry
    shape uniform should one ever appear. ``preview``/``fix_values`` are empty
    here for that reason."""
    return {
        "label": _LABELS.get(instrument_type, _prettify(instrument_type)),
        "category": _CATEGORIES.get(instrument_type, "other"),
        "dbkeys": list(INSTRUMENT_DEFAULTS.get(instrument_type, []) or []),
        "default_options": _default_options(instrument_type),
        "required_options": list(_REQUIRED_OPTIONS.get(instrument_type, [])),
        "options": _OPTIONS.get(instrument_type, {}),
        "offscreen_renderable":
            instrument_type not in _NOT_OFFSCREEN_RENDERABLE,
        "svs_capable": instrument_type in _SVS_CAPABLE,
        "keep_aspect": instrument_type in _KEEP_ASPECT,
        "hidden": False,
        "preview": {},
        "fix_values": [],
        "containers": [],
        "encoder": _encoder_entry(None),
    }


# --- Button conditions/actions catalogue (soft-controls Phase B) -------------
# The action verbs a Button's conditions can trigger, with the argument shape
# the configurator's action editor should collect for each. pyEfis owns this
# (docs: makerplane-data/docs/soft_controls_configurator.md section 11.4).
# Non-"style" verbs are HMI actions (pyefis.hmi.actionclass.ActionClass); the
# three "style" verbs are handled locally by the Button widget. A test asserts
# this list stays in lockstep with the real HMI action registry.
#
# arg.kind vocabulary the editor renders an input for:
#   none | fixkey | fixkey_number | fixkey_fixkey | screen | color | text
#   | string | raw
_ACTIONS = [
    # --- FIX-database value ---
    {"verb": "change value", "label": "Change value by", "group": "value",
     "arg": {"kind": "fixkey_number", "number_label": "Delta"},
     "help": "add a delta to a FIX key (clamped at its min/max)"},
    {"verb": "change value wrap", "label": "Change value (wrap)", "group": "value",
     "arg": {"kind": "fixkey_number", "number_label": "Delta"},
     "help": "add a delta, wrapping within the key's range. An optional third "
             "field sets the circle: \"HEADBUG, -1, 360\" steps 000 to 359"},
    {"verb": "set value", "label": "Set value", "group": "value",
     "arg": {"kind": "fixkey_number", "number_label": "Value"},
     "help": "set a FIX key to a fixed value"},
    {"verb": "sync value", "label": "Copy value", "group": "value",
     "arg": {"kind": "fixkey_fixkey", "labels": ["Into key", "From key"]},
     "help": "copy one key's value into another"},
    {"verb": "toggle bit", "label": "Toggle", "group": "value",
     "arg": {"kind": "fixkey"},
     "help": "flip a boolean FIX key on/off"},
    {"verb": "focus", "label": "Focus for the knob", "group": "value",
     "arg": {"kind": "fixkey"},
     "help": "give the knob to the value on the showing screen that edits "
             "this key, as a touch on it would (nothing if none shows)"},
    {"verb": "release focus", "label": "Release the knob", "group": "value",
     "arg": {"kind": "none"},
     "help": "the value holding the knob lets go of it, as a touch elsewhere "
             "on the glass makes it (nothing if none holds it)"},
    {"verb": "step value", "label": "Step on the value's scale", "group": "value",
     "arg": {"kind": "fixkey_number", "number_label": "Steps"},
     "help": "step the value on the showing screen that edits this key along "
             "its own scale: a moving map's range moves one rung of its ladder "
             "a step (nothing if none shows)"},
    # --- screen navigation ---
    {"verb": "show screen", "label": "Show screen", "group": "screen",
     "arg": {"kind": "screen"}, "help": "jump to a named screen"},
    {"verb": "show screen for", "label": "Show screen for instrument",
     "group": "screen", "arg": {"kind": "string"},
     "help": "'<instrument type>, <screen>': stay on the showing screen if it "
             "holds that instrument (in any tab), else jump to the screen"},
    {"verb": "show next screen", "label": "Next screen", "group": "screen",
     "arg": {"kind": "none"}, "help": "cycle to the next screen"},
    {"verb": "show previous screen", "label": "Previous screen", "group": "screen",
     "arg": {"kind": "none"}, "help": "cycle to the previous screen"},
    # --- the button's own appearance (handled locally by the widget) ---
    {"verb": "set bg color", "label": "Set background colour", "group": "style",
     "arg": {"kind": "color"}, "help": "change the button's fill colour"},
    {"verb": "set fg color", "label": "Set text colour", "group": "style",
     "arg": {"kind": "color"}, "help": "change the button's label colour"},
    {"verb": "set text", "label": "Set text", "group": "style",
     "arg": {"kind": "text"}, "help": "change the button's label"},
    # --- instrument modes / units ---
    {"verb": "set airspeed mode", "label": "Set airspeed mode", "group": "mode",
     "arg": {"kind": "string"}, "help": "switch the airspeed display mode"},
    {"verb": "set egt mode", "label": "Set EGT mode", "group": "mode",
     "arg": {"kind": "string"}, "help": "switch the EGT gauge display mode"},
    {"verb": "set instrument units", "label": "Set instrument units", "group": "mode",
     "arg": {"kind": "string"}, "help": "switch an instrument's units"},
    # --- interactive checklist (P1.1) ---
    # The argument is the target checklist group (its `hmi_group` option); blank
    # drives every checklist on the screen.
    {"verb": "checklist next item", "label": "Checklist: next item",
     "group": "checklist", "arg": {"kind": "string"},
     "help": "move the checklist cursor to the next item (blank arg = all "
             "checklists; else a target group)"},
    {"verb": "checklist previous item", "label": "Checklist: previous item",
     "group": "checklist", "arg": {"kind": "string"},
     "help": "move the checklist cursor to the previous item"},
    {"verb": "checklist toggle item", "label": "Checklist: toggle item",
     "group": "checklist", "arg": {"kind": "string"},
     "help": "acknowledge / un-acknowledge the current checklist item"},
    {"verb": "checklist next unacked", "label": "Checklist: next unacknowledged",
     "group": "checklist", "arg": {"kind": "string"},
     "help": "jump to the next un-acknowledged checklist item"},
    {"verb": "checklist next list", "label": "Checklist: next list",
     "group": "checklist", "arg": {"kind": "string"},
     "help": "switch to the next checklist in the set"},
    {"verb": "checklist previous list", "label": "Checklist: previous list",
     "group": "checklist", "arg": {"kind": "string"},
     "help": "switch to the previous checklist in the set"},
    {"verb": "checklist reset", "label": "Checklist: reset",
     "group": "checklist", "arg": {"kind": "string"},
     "help": "clear every acknowledgement in the active checklist"},
    # --- flight plan (FP5a) ---
    # The argument is "<payload> [group]": payload first, an optional trailing
    # word names the target flight_plan instrument's hmi_group (blank = every
    # flight_plan instrument on the screen), mirroring the checklist broadcast.
    {"verb": "flightplan page", "label": "Flight plan: show page",
     "group": "flightplan", "arg": {"kind": "string"},
     "help": "switch the flight_plan instrument's page ('fpl', 'entry', "
             "'dto', 'catalog', 'proc' or 'charts'), or 'menu' to open the "
             "FPL page's menu"},
    {"verb": "flightplan direct to", "label": "Flight plan: direct to",
     "group": "flightplan", "arg": {"kind": "string"},
     "help": "blank opens the Direct To page; an ident stages and activates "
             "direct-to that waypoint immediately"},
    # --- HMI menu navigation ---
    {"verb": "activate menu", "label": "Activate menu", "group": "menu",
     "arg": {"kind": "string"}, "help": "open an HMI menu"},
    {"verb": "activate menu item", "label": "Activate menu item", "group": "menu",
     "arg": {"kind": "string"}, "help": "select an item in the active menu"},
    {"verb": "menu encoder", "label": "Menu encoder", "group": "menu",
     "arg": {"kind": "string"}, "help": "route encoder turns to the active menu"},
    {"verb": "set menu focus", "label": "Set menu focus", "group": "menu",
     "arg": {"kind": "string"}, "help": "move focus within the menu"},
    # --- advanced / escape hatches ---
    {"verb": "exit", "label": "Send command / exit", "group": "advanced",
     "arg": {"kind": "string"},
     "help": "send a command to named instruments (<names>:<command>)"},
    {"verb": "evaluate", "label": "Evaluate (raw Python)", "group": "advanced",
     "arg": {"kind": "raw"},
     "warn": "runs arbitrary Python on the device -- use with care",
     "help": "evaluate a raw Python expression (advanced)"},
]


# --- Annunciator tile catalogue (ANN1) ----------------------------------------
# The fields of one `tiles` entry of the `annunciator` instrument and the level
# rule, for the configurator's tile and binding editor (ANN2), so it lists none
# of them by hand. pyEfis owns this; a test holds it in lockstep with
# instruments/annunciator and instruments/tile (kept Qt-free here).
#
# kind vocabulary: string | fixkey | fixkey_list | condition (the Button
# grammar) | enum | map (value -> text) | number.
# At most one field with "binding": true may be set per tile; with none the
# tile is lit while the key's value is truthy.
_ANNUNCIATOR_LEVELS = ["warning", "caution", "status", "advisory", "info", "off"]
_ANNUNCIATOR = {
    "tile_fields": [
        {"name": "label", "kind": "string", "label": "Label",
         "help": "the caption; also the default on and off text"},
        {"name": "key", "kind": "fixkey", "label": "FIX key", "required": True,
         "help": "the key the tile follows"},
        {"name": "when", "kind": "condition", "label": "Condition",
         "binding": True,
         "help": "lit while this Button-grammar condition is true"},
        {"name": "flag", "kind": "enum", "label": "Key flag", "binding": True,
         "enum": ["annunciate", "old", "bad", "fail"],
         "help": "lit while the key's own flag is set"},
        {"name": "enum", "kind": "map", "label": "Value to text",
         "binding": True,
         "help": "shows the text mapped to the key's value"},
        {"name": "condition_keys", "kind": "fixkey_list",
         "label": "Other keys read",
         "help": "other keys the condition reads (each must be fresh too)"},
        {"name": "on_text", "kind": "string", "label": "On text",
         "help": "text while lit; blank = the label"},
        {"name": "off_text", "kind": "string", "label": "Off text",
         "help": "text while off (drawn dim); blank = the label"},
        {"name": "level", "kind": "enum", "label": "Level",
         "enum": _ANNUNCIATOR_LEVELS, "default": "advisory",
         "help": "the colour while lit"},
        {"name": "flash_on_change", "kind": "number",
         "label": "Flash on change (s)", "default": 0, "minimum": 0,
         "help": "seconds a change is boxed and flashes; 0 = never"},
    ],
    "levels": _ANNUNCIATOR_LEVELS,
    # Bill, 2026-11-22: red and amber only from the key's own annunciate flag
    # (and CAS messages, with CAS3). Any other binding asking for them is drawn
    # at the fallback level and logged.
    "alert_levels": ["warning", "caution"],
    "alert_bindings": [{"field": "flag", "value": "annunciate"}],
    "alert_fallback_level": "advisory",
}


def _build_commit(here=None):
    """The 40-hex pyEfis commit this schema is built from, or None.

    The editor shows it in its header tooltip, so a served schema.json says
    which pyEfis it describes. None when this module is not in a git checkout
    (an installed wheel), when git is unavailable, or when a tracked file
    differs from HEAD: such a tree is not that commit, and a stamp naming it
    would be wrong. Untracked files (build output) do not count.
    """
    here = Path(here or __file__).resolve()
    try:
        def git(*args):
            r = subprocess.run(["git", "-C", str(here.parent), *args],
                               capture_output=True, text=True, timeout=10)
            return r.stdout.strip() if r.returncode == 0 else None
        top = git("rev-parse", "--show-toplevel")
        if top is None or (Path(top) / "src/pyefis/editor/schema.py").resolve() != here:
            return None  # not pyEfis's own checkout
        sha = git("rev-parse", "HEAD")
        if git("status", "--porcelain", "--untracked-files=no") != "":
            return None
    except (OSError, subprocess.SubprocessError):
        return None
    return sha if sha and re.fullmatch(r"[0-9a-f]{40}", sha) else None


def build_schema():
    """Return the full instrument schema as a JSON-serialisable dict.

    The type list is exactly the keys of ``INSTRUMENT_FACTORIES`` so the schema
    always matches what the screen builder can create. Each entry comes from
    its ``screenbuilder_factory.REGISTRY`` record (the single source of truth);
    a type with no record would fall back to the empty curated metadata here.
    """
    instruments = {}
    for instrument_type in sorted(INSTRUMENT_FACTORIES):
        spec = REGISTRY.get(instrument_type)
        instruments[instrument_type] = (
            _entry_from_spec(spec) if spec is not None
            else _entry_from_curation(instrument_type))

    categories = set(_CATEGORIES.values()) | {
        spec.category for spec in REGISTRY.values()}
    out = {
        "schema_version": SCHEMA_VERSION,
        "generated_from": "pyefis.screens.screenbuilder_factory",
        "grid": {
            "note": "Coordinates are on the screen's normalised grid; each "
                    "screen defines its own rows/columns (the shipped screens "
                    "use 110 rows x 200 columns, ~16:9). z-order is the "
                    "instrument list order: later entries paint on top.",
        },
        "layout_fields": _LAYOUT_FIELDS,
        "common_options": _COMMON_OPTIONS,
        # The closed lists an option's `group` and `tier` come from, in the
        # order the properties panel shows them.
        "option_groups": [
            {"id": gid, "label": label, "help": hint}
            for gid, (label, hint) in ispec.PROP_GROUPS.items()],
        "option_tiers": list(ispec.PROP_TIERS),
        "categories": sorted(categories),
        "instruments": instruments,
        "actions": _ACTIONS,
        "annunciator": _ANNUNCIATOR,
    }
    commit = _build_commit()
    if commit:
        out["pyefis_commit"] = commit
    return out


def to_json(indent=2):
    """Render the schema to a JSON string."""
    return json.dumps(build_schema(), indent=indent)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Export the pyEfis instrument schema for the config editor."
    )
    parser.add_argument(
        "-o", "--output", help="write JSON here (default: stdout)")
    parser.add_argument(
        "--indent", type=int, default=2, help="JSON indent (default 2)")
    args = parser.parse_args(argv)

    text = to_json(indent=args.indent)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        print(f"wrote {args.output} ({len(build_schema()['instruments'])} "
              f"instrument types)")
    else:
        print(text)


if __name__ == "__main__":
    main()
