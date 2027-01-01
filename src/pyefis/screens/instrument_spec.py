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

"""Declarative instrument definitions -- the single source of truth for the
pyEfis instrument catalog.

One :class:`InstrumentSpec` record per instrument type is the contract that the
three "mirrors" derive from, so they can no longer drift apart:

  1. the screen-builder factory (constructs the widget, applies options),
  2. the editor schema exporter (:mod:`pyefis.editor.schema` -> ``schema.json``),
  3. the web configurator's instrument "twin" (renders the live preview).

An instrument has FOUR distinct kinds of input; keeping them separate is the
whole point of this module (see ``docs/instrument_spec.md``):

  1. Config properties (:attr:`InstrumentSpec.properties`, list of :class:`Prop`)
     Layout / appearance / feature options the panel designer sets in the
     editor. Written into the screen YAML and applied to the widget.
     e.g. ``aircraft_symbol``, ``show_tas``, ``startAngle``, ``decimal_places``.

  2. FIX-database values (:attr:`InstrumentSpec.fix_values`, list of
     :class:`FixValue`)
     Runtime values the instrument reads from fix-gateway (the FIX item's
     ``min`` / ``max`` / ``aux``), NOT set in the panel editor.
     e.g. V-speeds (Vne...), gauge warn/alarm bands, range. Described here so a
     future FIX-database editor can drive them; the panel editor only reads
     them (as preview).

  3. Preview hints (:attr:`InstrumentSpec.preview`, dict)
     Representative sample data so the configurator twin can draw a realistic
     instrument with no live FIX connection. Never written to a device.

  4. Container slots (:attr:`InstrumentSpec.containers`, list of
     :class:`ContainerSlot`)
     A property whose value is a *subtree* -- an ordered list of named,
     instrument-holding tabs -- rather than a leaf value. ``Prop`` is
     deliberately scalar-only (``__post_init__`` assumes a scalar default and,
     for ``enum``, a flat list), so a subtree isn't a leaf value with a longer
     enum; it needs its own category. e.g. ``tab_section``'s ``tabs``.

This module is intentionally **Qt-free** so the catalog can be validated and
the schema exported in CI without a display or the GL stack. The Qt-dependent
builder callable is bound onto the record in ``screenbuilder_factory.py``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from pyefis.screens import color_tokens

# Editor-facing field kinds; each maps to an input in the configurator's
# properties panel. ``fixkey`` is a free-text FIX-database key (rendered as a
# string input today, a key-picker once the FIX editor exists).
# ``aircraft_ref`` is a reference to an item on the aircraft profile (a fuel
# tank, a checklist), picked in the editor and resolved by the configurator at
# serve time into plain device options (FUEL1 brief section 5). The panel stores
# only the item id; the device never needs the reference itself.
PROP_KINDS = frozenset({
    "string", "number", "integer", "boolean", "enum", "color", "fixkey",
    "aircraft_ref",
})

# How a config property reaches the widget when a screen is built.
#   "attr"        -> setattr(widget, name, value)            (the common case)
#   "setter:<m>"  -> widget.<m>(value)                       (e.g. "setter:setDbkey")
#   "special"     -> handled explicitly in screenbuilder_options (unit switching,
#                    encoder ordering, nested svs config, ...)
APPLY_ATTR = "attr"

# The named sections of the editor's properties panel, in panel order
# (``Prop.group``). A closed list, so every instrument sorts its options into
# the same sections; a new section is a change here, not a free string on one
# option. ``{id: (label, what belongs in it)}``.
PROP_GROUPS = {
    "data": ("Data", "which FIX keys and sources feed the instrument"),
    "scale": ("Scale", "range, ticks, limits and the units it shows"),
    "display": ("Display", "what is drawn, its shape and its size"),
    "text": ("Text", "labels, number format and fonts"),
    "colour": ("Colour", "colours and opacity"),
    "layers": ("Layers", "overlays a map or terrain view can show or hide"),
    "behaviour": ("Behaviour", "timing, smoothing and what it does on its own"),
    "controls": ("Controls", "the knob, touch and live control keys"),
}

# How prominent an option is in the editor (``Prop.tier``): ``basic`` options
# are the few a new user sets; ``advanced`` ones wait behind a disclosure.
PROP_TIERS = ("basic", "advanced")

# A manual anchor (``Prop.doc``): ``Page`` or ``Page#anchor``, no spaces.
_DOC_ANCHOR = re.compile(r"[A-Za-z0-9_.-]+(#[A-Za-z0-9_.-]+)?")

# Where a category-2 value lives on the FIX item.
FIX_SOURCES = frozenset({"aux", "min", "max"})

# How a bound FIX key's *value* maps onto a bindable property (control_bindings.md
# section 5). A "setting" (read-write, on the value channel) -- NOT a category-2
# reference value (read-only, on min/max/aux). See #64 for why they stay distinct.
BINDING_SEMANTICS = frozenset({"bool", "index_ladder", "enum", "scalar"})


@dataclass
class Binding:
    """Marks a :class:`Prop` as *live-bindable*: the setting can also be driven at
    runtime by a FIX key, not only set once in the editor. A control (button /
    knob) writes the key; the widget subscribes and derives the property.

    ``semantics`` says how the key value maps to the property:
      * ``bool``          -- 0/1 <-> a boolean setting (a map layer);
      * ``index_ladder``  -- an int index into a comma-list option (map range);
      * ``enum``          -- an int index into the Prop's ``enum`` (orientation);
      * ``scalar``        -- the float value directly.
    ``key_option`` is the option that names the FIX key (defaults to
    ``<prop>_key``). ``ladder_option`` (index_ladder only) names the comma-list
    option the index steps through. ``step`` names the HMI action a control
    steps the setting with, when a fixed delta on the key cannot: the map's
    range is NM on the key and a rung of its own ladder a step, so
    ``step value`` (MAPNM1). The configurator writes ``{step: "KEY, 1"}``.
    """

    semantics: str
    key_option: str = ""
    ladder_option: str = ""
    step: str = ""

    def __post_init__(self):
        if self.semantics not in BINDING_SEMANTICS:
            raise ValueError(
                f"Binding: unknown semantics {self.semantics!r} "
                f"(expected one of {sorted(BINDING_SEMANTICS)})")
        if self.semantics == "index_ladder" and not self.ladder_option:
            raise ValueError(
                "Binding: semantics 'index_ladder' requires ladder_option=")


@dataclass
class Prop:
    """One editor-configurable property (category 1).

    ``name`` is BOTH the YAML option key and the widget attribute it is applied
    to (for ``apply="attr"``), so a property name maps 1:1 to widget state.

    ``kind="aircraft_ref"`` carries three more fields, and only that kind may
    set them:
      * ``source``   -- the aircraft-profile collection the editor picks from
                        (``aircraft.fuel.tanks``); required;
      * ``multi``    -- the option holds a list of ids rather than one;
      * ``resolves`` -- ``{device option: item field}`` the configurator's
                        resolver writes for the picked item (``{"dbkey":
                        "slot_key", "name": "label"}``). Each key must be
                        another property of the same instrument.
    The reference never reaches the widget: it is ``apply="special"`` and the
    screen builder skips it.

    Five optional fields tell the editor how to present the option; none of
    them reaches the widget (docs/instrument_spec.md, "Presentation fields"):
      * ``group``      -- the panel section, a :data:`PROP_GROUPS` id;
      * ``tier``       -- ``basic`` or ``advanced`` (:data:`PROP_TIERS`);
      * ``unit``       -- the unit of a number (``ft``, ``NM``, ``%``), or
                          ``none`` for a plain count or ratio;
      * ``depends_on`` -- a boolean or enum option of the same instrument that
                          must be on for this one to matter (checked by
                          :class:`InstrumentSpec`);
      * ``doc``        -- a manual anchor, ``Page`` or ``Page#anchor``.
    """

    name: str
    kind: str
    default: object = None
    label: str = ""
    enum: list | None = None
    minimum: float | None = None
    maximum: float | None = None
    step: float | None = None
    required: bool = False
    help: str = ""
    apply: str = APPLY_ATTR
    bindable: object = None   # a Binding when this setting is live-bindable
    token: str = ""           # colour props: the semantic token it reads
    source: str = ""          # aircraft_ref: the profile collection
    multi: bool = False       # aircraft_ref: a list of ids
    resolves: dict | None = None  # aircraft_ref: {device option: item field}
    group: str = ""           # editor panel section (PROP_GROUPS)
    tier: str = ""            # basic | advanced (PROP_TIERS)
    unit: str = ""            # the unit of a number, "none" if it has none
    depends_on: str = ""      # the boolean/enum option this one needs on
    doc: str = ""             # manual anchor, Page or Page#anchor

    def __post_init__(self):
        if self.kind not in PROP_KINDS:
            raise ValueError(
                f"Prop {self.name!r}: unknown kind {self.kind!r} "
                f"(expected one of {sorted(PROP_KINDS)})")
        if self.kind == "aircraft_ref":
            if not self.source:
                raise ValueError(
                    f"Prop {self.name!r}: kind 'aircraft_ref' requires "
                    f"source=")
            if self.default is not None:
                raise ValueError(
                    f"Prop {self.name!r}: kind 'aircraft_ref' takes no "
                    f"default (an id is aircraft-specific)")
            if self.resolves is not None and not (
                    isinstance(self.resolves, dict)
                    and all(isinstance(k, str) and isinstance(v, str)
                            and k and v
                            for k, v in self.resolves.items())):
                raise ValueError(
                    f"Prop {self.name!r}: resolves must map option names to "
                    f"item fields")
            if self.apply == APPLY_ATTR:
                self.apply = "special"
            if self.apply != "special":
                raise ValueError(
                    f"Prop {self.name!r}: kind 'aircraft_ref' is resolved "
                    f"before the device; apply must be 'special'")
        elif self.source or self.multi or self.resolves is not None:
            raise ValueError(
                f"Prop {self.name!r}: source/multi/resolves are only for kind "
                f"'aircraft_ref'")
        if self.kind == "enum" and not self.enum:
            raise ValueError(
                f"Prop {self.name!r}: kind 'enum' requires a non-empty enum=[...]")
        if self.kind == "enum" and self.default is not None \
                and self.default not in self.enum:
            raise ValueError(
                f"Prop {self.name!r}: default {self.default!r} not in enum "
                f"{self.enum}")
        if not (self.apply == APPLY_ATTR
                or self.apply.startswith("setter:")
                or self.apply == "special"):
            raise ValueError(
                f"Prop {self.name!r}: bad apply {self.apply!r}")
        if self.bindable is not None:
            if not isinstance(self.bindable, Binding):
                raise ValueError(
                    f"Prop {self.name!r}: bindable must be a Binding")
            if not self.bindable.key_option:
                self.bindable.key_option = f"{self.name}_key"
            if self.bindable.semantics == "enum" and self.kind != "enum":
                raise ValueError(
                    f"Prop {self.name!r}: bindable semantics 'enum' needs kind "
                    f"'enum'")
        if self.token:
            if self.kind != "color":
                raise ValueError(
                    f"Prop {self.name!r}: token= is only for kind 'color'")
            if self.token not in color_tokens.TOKENS:
                raise ValueError(
                    f"Prop {self.name!r}: unknown colour token {self.token!r}")
        if self.group and self.group not in PROP_GROUPS:
            raise ValueError(
                f"Prop {self.name!r}: unknown group {self.group!r} "
                f"(expected one of {list(PROP_GROUPS)})")
        if self.tier and self.tier not in PROP_TIERS:
            raise ValueError(
                f"Prop {self.name!r}: unknown tier {self.tier!r} "
                f"(expected one of {list(PROP_TIERS)})")
        if self.unit != self.unit.strip():
            raise ValueError(
                f"Prop {self.name!r}: unit {self.unit!r} has stray spaces")
        if self.depends_on == self.name:
            raise ValueError(
                f"Prop {self.name!r}: depends_on names itself")
        if self.doc and not _DOC_ANCHOR.fullmatch(self.doc):
            raise ValueError(
                f"Prop {self.name!r}: doc {self.doc!r} is not Page or "
                f"Page#anchor")
        if not self.label:
            self.label = self.name.replace("_", " ").capitalize()


@dataclass
class FixValue:
    """One value the instrument reads from fix-gateway at runtime (category 2).

    Documented for the spec and the future FIX-database editor; the panel
    editor does not set these. ``dbkey`` names which FIX key carries the value
    (empty = the instrument's primary FIX key)."""

    name: str
    source: str = "aux"
    label: str = ""
    dbkey: str = ""
    units: str = ""
    help: str = ""

    def __post_init__(self):
        if self.source not in FIX_SOURCES:
            raise ValueError(
                f"FixValue {self.name!r}: bad source {self.source!r} "
                f"(expected one of {sorted(FIX_SOURCES)})")
        if not self.label:
            self.label = self.name


@dataclass
class ContainerSlot:
    """One property whose value is a list of named instrument-holding tabs
    (category 4). Its value is a subtree, not a leaf -- Prop's scalar-default
    invariant doesn't apply here, which is exactly why this isn't a Prop."""

    name: str            # e.g. "tabs" -- the YAML key
    label: str = ""
    help: str = ""

    def __post_init__(self):
        if not self.label:
            self.label = self.name.replace("_", " ").capitalize()


# The YAML option that enrols an instrument in a screen's knob walk. It is
# ``apply="special"``: ``screenbuilder_options.apply_options`` appends the
# instrument to ``screen.encoder_list`` instead of setting an attribute.
ENCODER_ORDER = "encoder_order"


def is_encoder_option(name):
    """True for an option that configures how the knob edits an instrument:
    the ``encoder_*`` family plus ``touch_edit`` (touch the instrument to give
    it the knob). ``encoder_order`` is enrolment, not editing, so it is not
    one."""
    return name != ENCODER_ORDER and (
        name.startswith("encoder_") or name == "touch_edit")


@dataclass(frozen=True)
class EncoderSupport:
    """How an instrument takes the screen knob (pyEfis #97). Mirrors the
    ``enc_*`` protocol the ``EncoderController`` drives; a test builds the
    real widget and holds each flag to the methods it actually has.

      * ``selectable`` -- it can join the knob walk through ``encoder_order``
        (it has ``enc_selectable``). The widget may still decline at runtime,
        e.g. an autopilot panel with no writable box;
      * ``editable``   -- turning the inner knob acts on it once it has focus
        (``enc_changed``). False for a button, whose push is the whole action;
      * ``outer_ring`` -- the outer ring of a dual knob has its own action
        (``enc_outer_changed``), usually a coarse step.

    The options an instrument honours are not listed here: they are its own
    declared properties (see :func:`is_encoder_option`), so they are written
    once.
    """

    selectable: bool = False
    editable: bool = False
    outer_ring: bool = False


@dataclass
class InstrumentSpec:
    """The single source of truth for one instrument type.

    ``builder`` is the Qt factory callable; it is left ``None`` here and bound
    in ``screenbuilder_factory.py`` so this module stays Qt-free.
    """

    type: str
    label: str
    category: str
    builder: object = None
    dbkeys: list = field(default_factory=list)        # default FIX keys consumed
    properties: list = field(default_factory=list)    # category 1: list[Prop]
    fix_values: list = field(default_factory=list)    # category 2: list[FixValue]
    preview: dict = field(default_factory=dict)       # category 3: twin sample data
    containers: list = field(default_factory=list)    # category 4: list[ContainerSlot]
    keep_aspect: bool = False
    offscreen_renderable: bool = True
    svs_capable: bool = False
    # Can the widget be constructed standalone -- ``builder(None, {...})`` with
    # no live screen? False for widgets that dereference ``screen.parent`` (e.g.
    # for config_path), embed an external process, or whose GL surface hangs
    # under the offscreen platform. The registry gate skips building these (it
    # can still validate their metadata + schema); the running screen builder is
    # unaffected, since it always passes a real screen.
    builds_in_isolation: bool = True
    # Hidden from the configurator's instrument palette: a real, buildable type
    # that should not be offered for new placement -- either because it is
    # system-managed rather than user-placed (e.g. the data-management boot
    # screen) or because it has been deprecated in favour of a more capable type
    # (e.g. airspeed_box / heading_display, superseded by the Value Text widget).
    # It stays in the exported schema -- so the editor can still understand and
    # render a config that already uses it -- but is filtered out of the palette.
    hidden: bool = False
    # Knob support (pyEfis #97); None = the instrument ignores the knob.
    encoder: EncoderSupport | None = None

    def __post_init__(self):
        names = [p.name for p in self.properties]
        dupes = sorted({n for n in names if names.count(n) > 1})
        if dupes:
            raise ValueError(
                f"InstrumentSpec {self.type!r}: duplicate property names {dupes}")
        container_names = [c.name for c in self.containers]
        container_dupes = sorted(
            {n for n in container_names if container_names.count(n) > 1})
        if container_dupes:
            raise ValueError(
                f"InstrumentSpec {self.type!r}: duplicate container names "
                f"{container_dupes}")
        for p in self.properties:
            missing = sorted(set(p.resolves or {}) - set(names))
            if missing:
                raise ValueError(
                    f"InstrumentSpec {self.type!r}: {p.name!r} resolves "
                    f"options it does not declare {missing}")
        by_name = {p.name: p for p in self.properties}
        for p in self.properties:
            if not p.depends_on:
                continue
            gate = by_name.get(p.depends_on)
            if gate is None:
                raise ValueError(
                    f"InstrumentSpec {self.type!r}: {p.name!r} depends_on "
                    f"{p.depends_on!r}, which it does not declare")
            if gate.kind not in ("boolean", "enum"):
                raise ValueError(
                    f"InstrumentSpec {self.type!r}: {p.name!r} depends_on "
                    f"{p.depends_on!r}, a {gate.kind!r} option; it must be "
                    f"boolean or enum")
        for p in self.properties:
            seen, cur = [p.name], p.depends_on
            while cur:
                if cur in seen:
                    raise ValueError(
                        f"InstrumentSpec {self.type!r}: depends_on cycle "
                        f"{' -> '.join(seen + [cur])}")
                seen.append(cur)
                cur = by_name[cur].depends_on
        overlap = sorted(set(names) & set(container_names))
        if overlap:
            raise ValueError(
                f"InstrumentSpec {self.type!r}: names used as both a "
                f"property and a container slot {overlap}")
        if self.encoder is not None and not isinstance(
                self.encoder, EncoderSupport):
            raise ValueError(
                f"InstrumentSpec {self.type!r}: encoder must be an "
                f"EncoderSupport")
        selectable = self.encoder is not None and self.encoder.selectable
        order = self.prop(ENCODER_ORDER)
        if selectable != (order is not None):
            raise ValueError(
                f"InstrumentSpec {self.type!r}: declare {ENCODER_ORDER!r} "
                f"exactly when encoder.selectable is set")
        if order is not None and order.apply != "special":
            raise ValueError(
                f"InstrumentSpec {self.type!r}: {ENCODER_ORDER!r} is "
                f"enrolment, handled by apply_options; apply must be "
                f"'special'")
        editable = self.encoder is not None and self.encoder.editable
        knob_opts = sorted(n for n in names if is_encoder_option(n))
        if knob_opts and not editable:
            raise ValueError(
                f"InstrumentSpec {self.type!r}: knob options {knob_opts} "
                f"need encoder.editable")

    def prop(self, name):
        """Return the :class:`Prop` named *name*, or ``None``."""
        for p in self.properties:
            if p.name == name:
                return p
        return None

    def encoder_options(self):
        """Names of the knob options this instrument honours, in declared
        order (``encoder_order`` excluded; see :func:`is_encoder_option`)."""
        return [p.name for p in self.properties if is_encoder_option(p.name)]

    def defaults(self):
        """``{name: default}`` for every property that declares a default."""
        return {p.name: p.default for p in self.properties
                if p.default is not None}
