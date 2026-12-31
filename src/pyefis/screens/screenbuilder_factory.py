#  Copyright (c) 2026 Eric Blevins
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

import logging
import os

from PyQt6.QtCore import qRound

# CERT12c: instrument classes come from the lazy table, by name, so a screen
# imports only the instruments it places. Only core modules may be imported
# here directly (briefs/primary_flight_core.md, R1 and R2b).
from pyefis.instruments.autopilot import DEFAULT_BUTTONS as AUTOPILOT_DEFAULT_BUTTONS
from pyefis.screens.instrument_table import instrument
from pyefis.screens.instrument_spec import (
    ENCODER_ORDER, Binding, ContainerSlot, EncoderSupport, InstrumentSpec, Prop,
    FixValue)

log = logging.getLogger(__name__)


def build_weston(screen, config, font_percent=None, font_family=None, replace=None):
    options = config["options"]
    kwargs = {
        "socket": options["socket"],
        "ini": os.path.join(screen.parent.config_path, options["ini"]),
        "command": options["command"],
        "args": options["args"],
    }

    if (
        "span" in config
        and {"rows", "columns"} <= set(config["span"])
        and "row" in config
        and "column" in config
    ):
        _grid_x, _grid_y, grid_width, grid_height = screen.get_grid_coordinates(
            config["column"],
            config["row"],
        )
        kwargs["wide"] = qRound(grid_width * config["span"]["columns"])
        kwargs["high"] = qRound(grid_height * config["span"]["rows"])

    return instrument("Weston")(screen, **kwargs)


def build_altimeter_tape(
    screen, config, font_percent=None, font_family=None, replace=None
):
    # Forward the supported tape options from the screen config. Previously
    # only dbkey was passed, so minorDiv/majorDiv/maxalt/total_decimals/
    # font_mask in the YAML were silently ignored and the tape always used
    # its hardcoded defaults (e.g. a VS tape kept minorDiv=100 no matter what
    # the config said). Only keys present in the config are forwarded, so the
    # constructor defaults still apply to anything unset.
    opts = config.get("options") or {}
    kwargs = {}
    for k in ("dbkey", "maxalt", "majorDiv", "minorDiv", "total_decimals",
              "font_mask", "round_to", "numeric_box", "font_scale",
              "show_trend", "trend_lookahead", "show_baro", "altsel_box",
              "alt_bug_enabled", "alt_bug_color", "alt_bug_alert_color",
              "alt_bug_dbkey", "vs_bug", "vs_bug_color", "vs_bug_dbkey",
              "altsel_capture_color"):
        if k in opts:
            kwargs[k] = opts[k]
    return instrument("Altimeter_Tape")(
        screen, font_family=font_family, **kwargs)


def build_atitude_indicator(
    screen, config, font_percent=None, font_family=None, replace=None
):
    opts = config.get("options", {}) or {}
    show_fpm = opts.get("show_fpm", True)
    widget = instrument("AI")(
        screen, font_percent=font_percent, font_family=font_family,
        show_fpm=show_fpm,
    )
    widget.aircraft_symbol = opts.get("aircraft_symbol", "classic")
    widget.symbol_color = opts.get("symbol_color", "yellow")
    if "svs" in opts:
        widget.set_svs_config(opts["svs"])
    return widget


def _build_svs_cfg(opts):
    """Merge the legacy nested ``svs:`` dict with the flat ``svs_*`` editor
    options (svs_<key> -> <key>). Pulled out of build_virtual_vfr so a test
    can walk the declared svs_* prop table and confirm the stripped name it
    produces here is the same name svs.py's config.get() actually reads --
    see AER-680 (svs_perf_log was declared/documented but read unstripped)."""
    svs_cfg = dict(opts.get("svs") or {})
    svs_cfg.update({k[4:]: v for k, v in opts.items() if k.startswith("svs_")})
    return svs_cfg


# SVSFOV2 (AER-9257, Bill's ruling 2026-12-27): the synthetic-vision view
# defaults to a 30 deg pitch span, the span the terrain's horizontal scale is
# pinned to (projection.TERRAIN_HFOV_PITCH_DEG), so terrain is drawn at its
# true shape. This reverses AER-1973's 50 for virtual_vfr only; the plain
# Attitude Indicator keeps the AI widget's 50, which has no terrain to distort.
# An explicit pitchDegreesShown / visiblePitchAngle option still wins:
# apply_options runs after the builder.
SVS_PITCH_DEGREES_SHOWN = 30


def build_virtual_vfr(
    screen, config, font_percent=None, font_family=None, replace=None
):
    opts = config.get("options", {}) or {}
    # VVFR1 (AER-5417): the legacy CIFP screen-space overlay (VirtualVfr.py)
    # is gone; virtual_vfr is the attitude widget plus synthetic vision. The
    # type name stays because shipped screens and user configs name it.
    widget = instrument("AI")(screen, font_percent=font_percent, font_family=font_family)
    widget.pitchDegreesShown = SVS_PITCH_DEGREES_SHOWN
    # The label range follows the configured span (half of it), so a panel
    # that sets only pitchDegreesShown: 50 keeps its +-25 ladder rather than
    # inheriting this type's 15. apply_options coerces the option itself.
    try:
        span = float(opts.get("pitchDegreesShown", SVS_PITCH_DEGREES_SHOWN))
    except (TypeError, ValueError):
        span = SVS_PITCH_DEGREES_SHOWN
    widget.visiblePitchAngle = int(span / 2)
    widget.aircraft_symbol = opts.get("aircraft_symbol", "classic")
    widget.symbol_color = opts.get("symbol_color", "yellow")
    # SVS config: the legacy nested `svs:` dict, overlaid with the flat svs_*
    # editor options (svs_<key> -> <key>). Only configure SVS when it is
    # actually enabled (or a legacy block is present), so panels that don't use
    # synthetic vision are untouched.
    svs_cfg = _build_svs_cfg(opts)
    if opts.get("svs") or svs_cfg.get("enabled"):
        widget.set_svs_config(svs_cfg)
    return widget


def build_button(screen, config, font_percent=None, font_family=None, replace=None):
    opts = config.get("options", {}) or {}
    # Legacy: an external button YAML referenced by path (hand-authored panels).
    if opts.get("config"):
        return instrument("Button")(
            screen,
            config_file=os.path.join(screen.parent.config_path, opts["config"]),
            font_family=font_family,
            font_percent=font_percent,
        )
    # Inline: the instrument's options ARE the button definition (authored in the
    # configurator). Needs at least a dbkey to bind to.
    if opts.get("dbkey"):
        return instrument("Button")(screen, config=dict(opts), font_family=font_family,
                                    font_percent=font_percent)
    raise ValueError(
        "button needs options: either 'config:' (an external YAML) or inline "
        "fields including 'dbkey:'")


def build_tab_section(
    screen, config, font_percent=None, font_family=None, replace=None
):
    opts = config.get("options", {}) or {}
    return instrument("TabSection")(
        screen,
        tabs=config.get("tabs") or [],
        default_tab=opts.get("default_tab", 0),
        font_family=font_family,
        font_percent=font_percent,
    )


def build_static_text(
    screen, config, font_percent=None, font_family=None, replace=None
):
    return instrument("StaticText")(
        text=config["options"]["text"], parent=screen, font_family=font_family,
        fontsize=(1.0 if font_percent is None else font_percent),
    )


def build_data_status(
    screen, config, font_percent=None, font_family=None, replace=None
):
    opts = (config or {}).get("options", {}) or {}
    kwargs = {"parent": screen, "font_family": font_family,
              "font_percent": font_percent}
    if "status_path" in opts:
        kwargs["status_path"] = opts["status_path"]
    if "continue_screen" in opts:
        kwargs["continue_screen"] = opts["continue_screen"]
    if "update_command" in opts:
        kwargs["update_command"] = opts["update_command"]
    if "about_screen" in opts:
        kwargs["about_screen"] = opts["about_screen"]
    if "data_config_path" in opts:
        kwargs["data_config_path"] = opts["data_config_path"]
    return instrument("DataStatus")(**kwargs)


def build_about(
    screen, config, font_percent=None, font_family=None, replace=None
):
    opts = (config or {}).get("options", {}) or {}
    kwargs = {"parent": screen, "font_family": font_family}
    if "status_path" in opts:
        kwargs["status_path"] = opts["status_path"]
    if "back_screen" in opts:
        kwargs["back_screen"] = opts["back_screen"]
    if "ack_path" in opts:
        kwargs["ack_path"] = opts["ack_path"]
    return instrument("AboutSystem")(**kwargs)


def build_data_annunciation(
    screen, config, font_percent=None, font_family=None, replace=None
):
    opts = (config or {}).get("options", {}) or {}
    kwargs = {"parent": screen, "font_family": font_family,
              "font_percent": font_percent}
    if "status_path" in opts:
        kwargs["status_path"] = opts["status_path"]
    if "target_screen" in opts:
        kwargs["target_screen"] = opts["target_screen"]
    return instrument("DataAnnunciation")(**kwargs)


def build_listbox(screen, config, font_percent=None, font_family=None, replace=None):
    return instrument("ListBox")(
        screen,
        lists=config["options"]["lists"],
        replace=replace,
        font_family=font_family,
        font_percent=font_percent,
    )


def build_checklist(screen, config, font_percent=None, font_family=None, replace=None):
    # The `checklists` option is an inline structured payload consumed here
    # (apply="special"), not setattr'd onto the widget -- the button/listbox
    # precedent. Absent/malformed config yields an empty "No checklist" widget
    # (construct-never-raises), which is why this type builds in isolation.
    opts = config.get("options", {}) or {}
    return instrument("Checklist")(
        screen,
        checklists=opts.get("checklists"),
        font_family=font_family,
        font_percent=font_percent,
    )


def build_flight_plan(screen, config, font_percent=None, font_family=None, replace=None):
    # font_percent is the common option (already normalised to a fraction by
    # screenbuilder_preferences). The widget reads it as a multiplier on its
    # built-in text sizes, not a fraction of its height -- see
    # FlightPlan._font_scale.
    return instrument("FlightPlan")(screen, font_family=font_family,
                                    font_percent=font_percent)



def build_nav_status(screen, config, font_percent=None, font_family=None, replace=None):
    # font_percent is a multiplier on the chip's height-derived text size, the
    # same reading build_flight_plan gives it.
    return instrument("NavStatus")(screen, font_family=font_family,
                                   font_percent=font_percent)

def build_leg_line(screen, config, font_percent=None, font_family=None, replace=None):
    # font_percent is a multiplier on the line's height-derived text size,
    # the reading build_nav_status gives it.
    return instrument("LegLine")(screen, font_family=font_family,
                                 font_percent=font_percent)

def build_weather_page(screen, config, font_percent=None, font_family=None,
                       replace=None):
    # font_percent is a multiplier on the page's height-derived text sizes,
    # the reading build_nav_status gives it.
    return instrument("WeatherPage")(screen, font_family=font_family,
                                     font_percent=font_percent)

def build_autopilot_panel(screen, config, font_percent=None, font_family=None,
                          replace=None):
    # font_percent is a multiplier on the panel's box-derived text sizes, the
    # reading build_nav_status gives it.
    return instrument("AutopilotPanel")(screen, font_family=font_family,
                                        font_percent=font_percent)

def build_com_radio(screen, config, font_percent=None, font_family=None,
                    replace=None):
    # The panel-wide 8khz preference reaches the radio here: its
    # channel_spacing "auto" follows it (instruments/radio resolve_spacing).
    return instrument("ComRadio")(screen, font_family=font_family,
                                  font_percent=font_percent,
                                  preference_8khz=_preference_8khz(screen))


def build_nav_radio(screen, config, font_percent=None, font_family=None,
                    replace=None):
    return instrument("NavRadio")(screen, font_family=font_family,
                                  font_percent=font_percent)


def build_xpdr(screen, config, font_percent=None, font_family=None,
               replace=None):
    return instrument("Transponder")(screen, font_family=font_family,
                                     font_percent=font_percent)


def build_audio_panel(screen, config, font_percent=None, font_family=None,
                      replace=None):
    return instrument("AudioPanel")(screen, font_family=font_family,
                                    font_percent=font_percent)


def _preference_8khz(screen):
    """The panel's ``8khz`` style preference (``preferences.yaml``), False
    when the screen carries no preferences (a render, a test host)."""
    parent = getattr(screen, "parent", None)
    prefs = None if callable(parent) else getattr(parent, "preferences", None)
    style = prefs.get("style") if isinstance(prefs, dict) else None
    return bool(style.get("8khz", False)) if isinstance(style, dict) else False

# Every instrument type is migrated -- these legacy lookup tables are populated
# entirely from REGISTRY by the fold-back below. They remain (empty here) for
# existing consumers that import them.
INSTRUMENT_FACTORIES = {}

INSTRUMENT_DEFAULTS = {}

# Legacy per-type default options (curated). Empty now that every type is
# migrated; defaults come from each record's Prop defaults.
INSTRUMENT_DEFAULT_OPTIONS = {}


# ---------------------------------------------------------------------------
# Instrument registry -- the single source of truth for migrated instruments.
#
# Each InstrumentSpec carries the builder PLUS the full editor contract: the
# config properties (category 1), the FIX-database values the instrument reads
# (category 2), twin preview hints (category 3), and the editor flags. The
# editor schema exporter and (by derivation) the configurator twins read from
# here -- so the three mirrors can no longer drift. Every instrument type has a
# record; the curated dicts in pyefis.editor.schema are empty.
#
# A new instrument gets a record here and nowhere else (see
# docs/adding_an_instrument.md). A bindable Prop is restated by the widget's
# _live_binding_specs(); tests/editor/test_registry.py holds them together.
# ---------------------------------------------------------------------------
REGISTRY: dict[str, InstrumentSpec] = {}


def _register(spec: InstrumentSpec) -> InstrumentSpec:
    REGISTRY[spec.type] = spec
    return spec


# --- The screen knob (pyEfis #97) --------------------------------------------
# An instrument with ``enc_selectable`` joins the knob walk through
# ``encoder_order``; its record says so with ``encoder=EncoderSupport(...)``.
# tests/editor/test_registry.py holds every record's EncoderSupport to the
# real widget's enc_* methods.

def _encoder_order_prop():
    return Prop(ENCODER_ORDER, "integer", step=1, minimum=0, maximum=999999,
                apply="special", label="Knob order",
                help="place on the screen's knob walk: turning the knob "
                     "visits instruments in ascending order, and push gives "
                     "the highlighted one the knob; blank = not on the walk",
                group="controls", tier="advanced", unit="none")


# What each AbstractGauge-based widget (arc, bar and numeric gauges) does with
# the knob: push takes focus, the inner knob steps the value, the outer ring
# steps it coarse, push again writes it, and a timeout reverts it.
_GAUGE_KNOB = EncoderSupport(selectable=True, editable=True, outer_ring=True)


def _gauge_encoder_props():
    """The knob options every AbstractGauge honours (gauges/abstract.py).

    Not here, on purpose: ``encoder_revert`` (internal state, overwritten on
    every push) and ``encoder_num_excluded`` (a list the widget never reads).
    """
    return [
        _encoder_order_prop(),
        Prop("encoder_set_key", "fixkey", label="Knob writes key",
             help="FIX key the knob writes; blank = the key this gauge "
                  "displays",
             group="controls", tier="advanced"),
        Prop("encoder_multiplier", "number", default=1, label="Knob step",
             minimum=0.0001, maximum=10000,
             help="how much one inner-knob detent changes the value, in the "
                  "key's own units: 0.025 for a 25 kHz radio channel in MHz",
             group="controls", tier="advanced", unit="none"),
        Prop("encoder_coarse_multiplier", "number", default=10,
             label="Outer ring step factor",
             minimum=0.01, maximum=1000,
             help="the outer ring steps the value by knob step x this"
                  ", for big moves",
             group="controls", tier="advanced", unit="none"),
        Prop("encoder_set_scale", "number", default=1,
             label="Knob key scale",
             help="the knob writes the value times this, whole for an int "
                  "key: 1000 sends a MHz frequency to a kHz key",
             minimum=0.001, maximum=1000000,
             group="controls", tier="advanced", unit="none"),
        Prop("encoder_radio_spacing", "string", default="",
             label="Radio channel spacing",
             help="25 or 8.33: the knob tunes a radio's standby live, outer "
                  "ring 1 MHz wrapping 118-136, inner one channel wrapping "
                  "in the MHz; it keeps the knob (no timeout). Blank = off",
             group="controls", tier="advanced"),
        Prop("encoder_push_command", "fixkey", label="Knob push command key",
             help="radio tuning: the knob's push writes \"<seq> VERB\" to "
                  "this command key, e.g. COMCMD1",
             group="controls", tier="advanced"),
        Prop("encoder_push_verb", "string", default="SWAP",
             label="Knob push command",
             help="radio tuning: the command word the knob's push sends to "
                  "the command key, SWAP to swap active and standby",
             group="controls", tier="advanced"),
        Prop("encoder_set_real_time", "boolean", default=False,
             label="Write while turning",
             help="send each step to the FIX key as the knob turns; a "
                  "timeout before push still reverts it. Ignored with a "
                  "digit mask",
             group="controls", tier="advanced"),
        Prop("touch_edit", "boolean", default=False, label="Touch to edit",
             help="touch the gauge to give it the knob; it then marks focus "
                  "with a ring and edit icon",
             group="controls", tier="advanced"),
        Prop("encoder_num_mask", "string", label="Digit mask",
             help="set the value one digit at a time, e.g. 000.000 for a "
                  "radio frequency; push moves to the next digit. Blank = "
                  "step the whole value",
             group="controls", tier="advanced"),
        Prop("encoder_num_mask_blank_character", "string", default=" ",
             label="Digit mask blank",
             help="the character drawn in place of each digit not yet set "
                  "while entering a value digit by digit",
             group="controls", tier="advanced"),
        Prop("encoder_num_enforce_multiplier", "boolean", default=False,
             label="Digits follow knob step",
             help="digit entry offers only digits that give a multiple of "
                  "the knob step within the key's range",
             group="controls", tier="advanced"),
        Prop("encoder_num_require_confirm", "boolean", default=False,
             label="Confirm after last digit",
             help="after the last digit the value flashes and one more push "
                  "saves it",
             group="controls", tier="advanced"),
        Prop("encoder_num_8khz_channels", "boolean", default=False,
             label="8.33 kHz channels",
             help="digit entry shows 8.33 kHz channel numbers; use with a "
                  "knob step of 0.008333333333",
             group="controls", tier="advanced"),
        Prop("encoder_num_blink_time_on", "integer", default=300,
             label="Digit blink on (ms)",
             minimum=10, maximum=10000,
             help="how long the digit being set shows in each blink",
             group="controls", tier="advanced", unit="ms"),
        Prop("encoder_num_blink_time_off", "integer", default=100,
             label="Digit blink off (ms)",
             minimum=10, maximum=10000,
             help="how long the digit being set is hidden in each blink",
             group="controls", tier="advanced", unit="ms"),
    ]


def _bg_opacity_prop():
    """Shared background-opacity control for instruments that paint an opaque
    background box. Percent (0-100): 100 = solid (the default, unchanged), 0 =
    transparent so what's behind shows through. Percent (whole numbers) avoids
    the editor's decimal-input limitation. apply='attr' -> widget.bg_opacity."""
    return Prop("bg_opacity", "integer", default=100, minimum=0, maximum=100,
                step=1, label="Background opacity (%)",
                help="how solid the instrument's background is: 100 is "
                     "solid, 0 is clear, so the synthetic vision or map "
                     "behind it shows through. Lower it on an instrument "
                     "laid over another view",
                group="colour", tier="advanced", unit="%")


def _ai_overlay_props(pitch_degrees_shown=50):
    """Full-granular pitch-ladder + bank-arc properties shared by the attitude
    indicator and the synthetic-vision view (both subclass AI). Prop names match
    the widget attributes (apply='attr'), so the gate verifies each exists and
    its default matches the widget. The tick-width / bank-size knobs only take
    effect when tick_autoscale is off (otherwise they scale with the font).

    ``pitch_degrees_shown`` is the type's default pitch span; the pitch label
    range follows it at half. 50 is the AI widget's own default (the plain
    Attitude Indicator); virtual_vfr passes SVS_PITCH_DEGREES_SHOWN and its
    builder sets the widget to match (SVSFOV2)."""
    return [
        Prop("pitchDegreesShown", "number", default=pitch_degrees_shown,
             minimum=10, maximum=90,
             label="Pitch field of view (deg)",
             help="how many degrees of pitch fit between the top and "
                  "bottom of the view: 30 is the default with synthetic "
                  "vision, 50 on the plain attitude indicator. Terrain is "
                  "drawn true to shape at 30; above 30 it keeps its width "
                  "and loses height (75% at 40, 60% at 50)",
             group="scale", tier="advanced", unit="deg",
             doc="Attitude-and-Synthetic-Vision#pitch-field-of-view-and-the-terrain"),
        Prop("minorDiv", "integer", default=1, minimum=1, maximum=90,
             label="Minor division (deg)",
             help="degrees of pitch between the shortest pitch ladder "
                  "marks",
             group="scale", tier="advanced", unit="deg"),
        Prop("majorDiv", "integer", default=5, minimum=1, maximum=90,
             label="Major division (deg)",
             help="degrees of pitch between the longer, unnumbered pitch "
                  "ladder lines",
             group="scale", tier="advanced", unit="deg"),
        Prop("numberedDiv", "integer", default=10, minimum=1, maximum=90,
             label="Numbered division (deg)",
             help="degrees of pitch between the pitch ladder lines that "
                  "carry a number",
             group="scale", tier="advanced", unit="deg"),
        Prop("visiblePitchAngle", "integer",
             default=int(pitch_degrees_shown / 2), minimum=1, maximum=90,
             label="Pitch label range (deg)",
             help="pitch ladder lines more than this many degrees from "
                  "the current pitch are hidden; by default half the "
                  "pitch field of view",
             group="scale", tier="advanced", unit="deg"),
        Prop("pitchOpacity", "number", default=0.6, minimum=0.0, maximum=1.0,
             label="Pitch ladder opacity",
             help="how solid the pitch ladder is drawn over the sky and "
                  "terrain: 0 = invisible, 1 = solid",
             group="colour", tier="advanced", unit="none"),
        Prop("bankOpacity", "number", default=1.0, minimum=0.0, maximum=1.0,
             label="Bank display opacity",
             help="how solid the bank scale, roll pointer, standard-rate "
                  "marks and slip ball are drawn: 0 = hidden, 1 = solid",
             group="colour", tier="advanced", unit="none"),
        Prop("horizonOpacity", "number", default=1.0, minimum=0.0,
             maximum=1.0, label="Horizon line opacity",
             help="how solid the white zero-pitch horizon line is drawn: "
                  "0 = hidden, 1 = solid",
             group="colour", tier="advanced", unit="none"),
        Prop("tick_autoscale", "boolean", default=True,
             label="Auto-scale tick widths to font",
             help="on: the pitch ladder marks and bank scale ticks are "
                  "sized from the text size. Off: they take the tick "
                  "widths and bank tick size set below",
             group="display", tier="advanced"),
        Prop("minorDivWidth", "integer", default=10, minimum=0, maximum=500,
             label="Minor tick width (px)",
             help="length of the shortest pitch ladder marks, used only "
                  "when auto-scale is off",
             group="display", tier="advanced", unit="px"),
        Prop("majorDivWidth", "integer", default=40, minimum=0, maximum=500,
             label="Major tick width (px)",
             help="length of the unnumbered pitch ladder lines, used only "
                  "when auto-scale is off",
             group="display", tier="advanced", unit="px"),
        Prop("numberedDivWidth", "integer", default=50, minimum=0,
             maximum=500, label="Numbered tick width (px)",
             help="length of the numbered pitch ladder lines, used only "
                  "when auto-scale is off",
             group="display", tier="advanced", unit="px"),
        Prop("drawBankMarkers", "boolean", default=True,
             label="Standard-rate bank markers",
             help="two open diamonds on the bank scale at the bank for a "
                  "standard-rate turn at the current true airspeed; hidden "
                  "at an unusual attitude",
             group="display", tier="advanced"),
        Prop("bankAngleMaximum", "integer", default=25, minimum=0,
             maximum=90, label="Max indicated bank (deg)",
             help="the most bank the standard-rate marks ever show, "
                  "however fast the aircraft: at 25 they stop moving at "
                  "about 170 knots true",
             group="scale", tier="advanced", unit="deg",
             depends_on="drawBankMarkers"),
        Prop("excessiveBankDeg", "integer", default=60, minimum=30,
             maximum=65, step=1, label="Excessive-bank caution (deg)",
             help="the bank scale and pointer turn amber past this bank; "
                  "set it above the steepest turn this aircraft is flown "
                  "in on purpose (60 clears the 45 and 50 deg steep turns)",
             group="scale", tier="basic", unit="deg",
             doc="Attitude-and-Synthetic-Vision#flying-training-turns"),
        Prop("bankBugTolerance", "number", default=5, minimum=1, maximum=10,
             step=1, label="Bank bug tolerance (+/- deg)",
             help="half-width of the cyan band around the target-bank bug; "
                  "the ACS steep turns are flown to +/-5",
             group="scale", tier="advanced", unit="deg",
             doc="Attitude-and-Synthetic-Vision#bank-bug"),
        Prop("touch_edit", "boolean", default=True,
             label="Touch to set bank bug",
             help="touch the bank scale, then turn the knob to set the "
                  "target-bank bug in 5 deg steps, from off up to 60 or "
                  "the excessive-bank caution if lower; push or the "
                  "timeout ends the edit",
             group="controls", tier="advanced",
             doc="Attitude-and-Synthetic-Vision#bank-bug"),
        Prop("bankMarkSize", "integer", default=10, minimum=1, maximum=100,
             label="Bank tick size (px)",
             help="size of the bank scale ticks and pointers, used only "
                  "when auto-scale is off",
             group="display", tier="advanced", unit="px"),
        Prop("bank_position", "number", default=50, minimum=0, maximum=100,
             label="Bank scale position (%)",
             help="height of the bank scale's centre, in percent up from "
                  "the bottom (50 = centred, the classic look); the "
                  "pointer and slip ball move with it",
             group="display", tier="advanced", unit="%"),
        Prop("bank_radius", "number", default=100.0 / 3.0, minimum=10,
             maximum=60, step=0.1, label="Bank scale radius (% height)",
             help="radius of the bank scale as a percent of the "
                  "instrument's height (33.3 = the classic third); a "
                  "radius set in pixels in a hand-written screen file "
                  "wins over it",
             group="display", tier="advanced", unit="%"),
        Prop("fd_style", "enum", default="single_cue",
             enum=["single_cue", "cross_pointer", "off"],
             label="Flight director style",
             help="single_cue: a magenta command chevron the aircraft symbol "
                  "flies into; cross_pointer: separate pitch and roll bars; "
                  "off: no flight director. Drawn only while the "
                  "autopilot's flight director is on and its commands "
                  "are current",
             group="display", tier="basic",
             doc="Attitude-and-Synthetic-Vision#flight-director"),
        Prop("pitch_ladder_avoid_bank", "boolean", default=False,
             label="Ladder stops below bank arc",
             help="on: the pitch ladder reaches up inside the bank scale "
                  "but stops short of the slip ball, so the two never "
                  "overlap",
             group="display", tier="advanced"),
        # Compass heading scale on the white horizon line.
        Prop("horizon_heading_marks", "boolean", default=False,
             label="Horizon heading marks",
             help="draws compass heading ticks and numbers along the "
                  "horizon line, so a heading can be read against the "
                  "terrain",
             group="display", tier="basic"),
        Prop("horizon_heading_interval", "integer", default=10, minimum=1,
             maximum=45, step=1, label="Heading tick interval (deg)",
             help="degrees of heading between the ticks on the horizon "
                  "line",
             group="scale", tier="advanced", unit="deg",
             depends_on="horizon_heading_marks"),
        Prop("horizon_heading_label_interval", "integer", default=20, minimum=5,
             maximum=90, step=5, label="Heading label interval (deg)",
             help="degrees of heading between the numbers on the horizon "
                  "line",
             group="scale", tier="advanced", unit="deg",
             depends_on="horizon_heading_marks"),
        Prop("horizon_heading_tick_length", "integer", default=5, minimum=1,
             maximum=30, step=1, label="Heading tick length (px)",
             help="how far the heading ticks reach above the horizon "
                  "line",
             group="display", tier="advanced", unit="px",
             depends_on="horizon_heading_marks"),
        Prop("horizon_heading_color", "color", default="#ffffff",
             label="Heading mark colour",
             help="colour of the heading ticks and numbers on the horizon "
                  "line",
             token="ink.primary", group="colour", tier="advanced",
             depends_on="horizon_heading_marks"),
    ]


def _svs_props():
    """Synthetic-vision (terrain) options for virtual_vfr. apply='special':
    build_virtual_vfr strips the ``svs_`` prefix and assembles these into the
    dict handed to ``set_svs_config``. They render on the device's GL terrain and
    are NOT shown in the editor twin preview (config-only; makerplane-data#7).
    Each is read only while synthetic vision is on, so all depend on
    ``svs_enabled``."""
    dev = "; drawn on the device only, not in the editor preview"
    on = {"depends_on": "svs_enabled"}
    svs = "Attitude-and-Synthetic-Vision#synthetic-vision"
    paths = "Attitude-and-Synthetic-Vision#in-yaml"
    return [
        Prop("svs_enabled", "boolean", default=False, apply="special",
             label="Synthetic vision enabled",
             help="draws terrain, water, runways, obstacles and traffic "
                  "behind the attitude display" + dev + ". Off shows the "
                  "plain sky and ground",
             group="display", tier="basic", doc=svs),
        Prop("svs_tile_path", "string", default="", apply="special",
             label="Terrain tile path",
             help="the folder of terrain elevation tiles on the device, "
                  "the same one the moving map reads. Synthetic vision "
                  "needs it to draw anything",
             group="data", tier="basic", doc=paths, **on),
        Prop("svs_range_nm", "number", default=50, minimum=1, maximum=200,
             apply="special", label="Range (NM)",
             help="how far ahead terrain is drawn; with auto range on, "
                  "this is the farthest it reaches" + dev,
             group="scale", tier="advanced", unit="NM", **on),
        Prop("svs_auto_range", "boolean", default=True, apply="special",
             label="Auto range by altitude",
             help="on: terrain is drawn out to the visible horizon for "
                  "the height above the ground, between the min auto "
                  "range and the range. Off: always to the range" + dev,
             group="behaviour", tier="advanced", **on),
        Prop("svs_min_range_nm", "number", default=8, minimum=0,
             maximum=200, apply="special", label="Min auto range (NM)",
             help="the shortest distance auto range draws terrain to, "
                  "however low the aircraft" + dev,
             group="scale", tier="advanced", unit="NM",
             depends_on="svs_auto_range"),
        Prop("svs_palette", "enum", default="clearance",
             enum=["clearance", "subdued", "high_contrast"], apply="special",
             label="Terrain palette",
             help="the colour scheme for terrain close below or above the "
                  "aircraft: clearance is the standard set, subdued is "
                  "darker, high_contrast is brighter" + dev,
             group="colour", tier="advanced", **on),
        # SVSSHADE2: defaults mirror pyefis.instruments.ai.terrain_shading
        # (screens/ is core and may not import it); a test pins them equal.
        Prop("svs_terrain_shading", "enum", default="relief",
             enum=["relief", "clearance"], apply="special",
             label="Terrain shading",
             help="relief = terrain coloured by elevation, like the "
                  "moving map, with amber, red and magenta only where "
                  "clearance is low; clearance = all terrain coloured by "
                  "its clearance below the aircraft" + dev,
             group="display", tier="basic", **on),
        # SVSNIGHT1: defaults mirror terrain_shading.DEFAULT_SCENE_PALETTE
        # and SCENE_PALETTES; a test pins them equal.
        Prop("svs_scene_palette", "enum", default="day",
             enum=["day", "night"], apply="special",
             label="Scene palette",
             help="night = a dark sky and darker terrain, water and roads "
                  "for night flying; the terrain alert colours do not "
                  "change",
             group="colour", tier="basic", **on),
        Prop("svs_follow_dimmer", "boolean", default=True, apply="special",
             label="Scene follows panel dimmer",
             help="the panel dimmer (DIM) also dims the sky, terrain, water "
                  "and roads; the terrain alert colours stay at full "
                  "brightness",
             group="behaviour", tier="advanced", **on),
        Prop("svs_clearance_green_ft", "number", default=1000, minimum=0,
             maximum=10000, apply="special",
             label="Safe clearance (ft)",
             help="terrain less than this far below the aircraft turns "
                  "amber; at or above it, it is green under clearance "
                  "shading" + dev,
             group="scale", tier="advanced", unit="ft", **on),
        Prop("svs_clearance_yellow_ft", "number", default=500, minimum=0,
             maximum=10000, apply="special",
             label="Caution clearance (ft)",
             help="terrain less than this far below the aircraft turns "
                  "red instead of amber" + dev,
             group="scale", tier="advanced", unit="ft", **on),
        Prop("svs_terrain_grid", "number", default=0.35, minimum=0.0,
             maximum=1.0, apply="special", label="Terrain grid",
             help="strength of a grid laid on the ground near the "
                  "aircraft, fading out by about 2 NM, that shows slope "
                  "and closure: 0 = off, 1 = strongest" + dev,
             group="display", tier="advanced", unit="none", **on),
        Prop("svs_terrain_texture", "number", default=0.35, minimum=0.0,
             maximum=1.0, apply="special", label="Terrain texture",
             help="strength of a fine surface texture on nearby terrain, "
                  "fading out by about 4 NM, that shows motion over "
                  "flat ground: 0 = off, 1 = strongest" + dev,
             group="display", tier="advanced", unit="none", **on),
        Prop("svs_safe_gradient", "boolean", default=True, apply="special",
             label="Safe-band gradient",
             help="under clearance shading, green terrain warms toward "
                  "tan as it nears the amber clearance, so rising ground "
                  "shows before it turns amber" + dev,
             group="display", tier="advanced", **on),
        Prop("svs_earth_curvature", "boolean", default=True, apply="special",
             label="Earth curvature",
             help="drops distant terrain for the curve of the earth, "
                  "about 2,100 ft at 50 NM, so far ridges sit at their "
                  "true height against the horizon" + dev,
             group="display", tier="advanced", **on),
        Prop("svs_haze", "boolean", default=True, apply="special",
             label="Distance haze",
             help="fades distant terrain and water toward a pale horizon "
                  "tone, which helps judge distance" + dev,
             group="display", tier="advanced", **on),
        Prop("svs_haze_distance_nm", "number", default=40, minimum=1,
             maximum=200, apply="special", label="Haze distance (NM)",
             help="how far away the haze is fully thick; a shorter "
                  "distance gives a hazier scene" + dev,
             group="display", tier="advanced", unit="NM",
             depends_on="svs_haze"),
        Prop("svs_nasr_db_path", "string", default="", apply="special",
             label="Airport db path",
             help="the airport database on the device, the same one the "
                  "moving map reads: runways, PAPI lights and airport "
                  "flags. Empty: no runways are drawn",
             group="data", tier="basic", doc=paths, **on),
        Prop("svs_airport_provider_dir", "string", default="",
             apply="special", label="Airport provider packs dir",
             help="a folder of extra airport packs, for example Canada's, "
                  "the same one the moving map reads; every pack in it is "
                  "found automatically",
             group="data", tier="advanced", doc=paths, **on),
        Prop("svs_dof_db_path", "string", default="", apply="special",
             label="Obstacle DB path",
             help="the obstacle database on the device: towers and other "
                  "charted obstacles drawn as poles. Empty: no obstacles",
             group="data", tier="advanced", doc=paths, **on),
        Prop("svs_water_db_path", "string", default="", apply="special",
             label="Water DB path",
             help="the water database on the device, the same one the "
                  "moving map reads: lakes and coastline drawn on the "
                  "terrain. Empty: no water outlines",
             group="data", tier="advanced", doc=paths, **on),
        Prop("svs_highway_db_path", "string", default="", apply="special",
             label="Highway DB path",
             help="the roads database on the device, the same one the "
                  "moving map reads. Empty: no roads are drawn",
             group="data", tier="advanced", doc=paths, **on),
        # Road ribbons (RD1, issue #161): the highways overlay draws as an
        # extruded true-scale casing + fill ribbon instead of a 1 px line.
        # Defaults reproduce today's class/tier/20 NM behaviour -- these
        # only change the look. Per-class width table (svs_road_widths_m,
        # metres per OSM way) is config-only (a dict has no simple editor
        # widget); see docs/wiki/Widgets-Attitude-and-SVS.md.
        Prop("svs_road_color", "color", default="#535353", apply="special",
             label="Road colour",
             help="fill colour of the roads drawn on the terrain" + dev,
             group="colour", tier="advanced", **on),
        Prop("svs_road_casing_color", "color", default="#4a4a4a",
             apply="special", label="Road casing colour",
             help="the darker edge drawn along each side of a road" + dev,
             group="colour", tier="advanced", **on),
        Prop("svs_road_casing_m", "number", default=2.5, minimum=0.0,
             maximum=20.0, apply="special", label="Road casing width (m)",
             help="how much wider than the road its darker edge is, on "
                  "each side" + dev,
             group="display", tier="advanced", unit="m", **on),
        Prop("svs_road_min_px", "number", default=1.5, minimum=0.5,
             maximum=10.0, step=0.1, apply="special",
             label="Road minimum width (px)",
             help="the narrowest a distant road is drawn on the screen, "
                  "so it does not vanish" + dev,
             group="display", tier="advanced", unit="px", **on),
        Prop("svs_road_subdivide_m", "number", default=150.0, minimum=20.0,
             maximum=1000.0, apply="special",
             label="Road subdivide length (m)",
             help="nearby road pieces longer than this are split so the "
                  "road follows rolling terrain; shorter is smoother and "
                  "costs more drawing" + dev,
             group="behaviour", tier="advanced", unit="m", **on),
        Prop("svs_road_subdivide_nm", "number", default=4.0, minimum=0.0,
             maximum=20.0, apply="special",
             label="Road subdivide range (NM)",
             help="how close to the aircraft roads are split to follow "
                  "the terrain; farther roads are drawn straight" + dev,
             group="behaviour", tier="advanced", unit="NM", **on),
        Prop("svs_road_lift_ft", "number", default=2.0, minimum=0.0,
             maximum=50.0, apply="special", label="Road lift (ft)",
             help="how far above the terrain surface roads are drawn, so "
                  "the ground does not cover them" + dev,
             group="display", tier="advanced", unit="ft", **on),
        Prop("svs_road_max_vertices", "integer", default=400_000,
             minimum=10_000, maximum=1_000_000, apply="special",
             label="Road vertex cap",
             help="a limit on how much road is drawn at once; past it the "
                  "smallest distant roads are dropped first. Lower it if "
                  "the scene stutters over a city" + dev,
             group="behaviour", tier="advanced", unit="none", **on),
        Prop("svs_papi", "boolean", default=True, apply="special",
             label="PAPI lights",
             help="draws a runway's PAPI lights at their published glide "
                  "path angle and side, only where the airport database "
                  "says one is installed" + dev,
             group="display", tier="advanced",
             doc=svs, **on),
        Prop("svs_traffic", "boolean", default=True, apply="special",
             label="Traffic",
             help="draws ADS-B traffic in the scene with the moving map's "
                  "symbols, relative altitude and climb or descent arrow; "
                  "terrain never hides it" + dev,
             group="display", tier="basic", **on),
        Prop("svs_traffic_range_nm", "number", default=10.0, minimum=1.0,
             maximum=50.0, apply="special", label="Traffic range (NM)",
             help="traffic farther than this is left to the moving "
                  "map" + dev,
             group="scale", tier="advanced", unit="NM",
             depends_on="svs_traffic"),
        Prop("svs_perf_log", "boolean", default=False, apply="special",
             label="Perf: log summary",
             help="writes a summary of drawing times to the log every 2 "
                  "seconds, to diagnose a slow scene on a bench. Leave it "
                  "off in the aircraft",
             group="behaviour", tier="advanced", **on),
    ]


_register(InstrumentSpec(
    type="atitude_indicator",
    label="Attitude Indicator",
    category="attitude",
    builder=build_atitude_indicator,
    dbkeys=["PITCH", "ROLL", "ALAT", "TAS"],
    keep_aspect=True,
    svs_capable=True,
    properties=[
        Prop("aircraft_symbol", "enum", default="classic",
             enum=["classic", "garmin", "brackets", "none"],
             label="Aircraft symbol",
             help="the fixed symbol pitch and bank are read against: "
                  "classic = split wing bars and a centre dot; garmin = "
                  "two-tone wings sloping down and out from the centre, "
                  "with short bars on the horizon; brackets "
                  "= two L-shaped brackets; none = no symbol, for a view "
                  "used only as a background",
             group="display", tier="basic"),
        Prop("symbol_color", "color", default="#ffff00", label="Symbol colour",
             help="colour of the fixed aircraft reference symbol in the "
                  "middle of the display",
             token="nav.ownship", group="colour", tier="advanced"),
        Prop("symbol_scale", "number", default=1.0, minimum=0.3, maximum=3.0,
             step=0.05, label="Symbol scale",
             help="makes the aircraft reference symbol larger or smaller, "
                  "wingspan and proportions together (1 = standard)",
             group="display", tier="advanced", unit="none"),
        Prop("show_fpm", "boolean", default=True, label="Flight-path marker",
             help="a circle with wings where the aircraft is actually "
                  "going, from GPS track and groundspeed and vertical "
                  "speed; needs VS, GS, TRACK and HEAD",
             group="display", tier="basic",
             doc="Attitude-and-Synthetic-Vision#flight-path-marker"),
        *_ai_overlay_props(),
        _encoder_order_prop(),
    ],
    encoder=EncoderSupport(selectable=True, editable=True),
    # Attitude is read directly (PITCH/ROLL); no FIX aux values.
    fix_values=[],
    # Representative pose for the twin (matches the render-tool demo so the
    # editor preview reads like a real panel).
    preview={"pitch": -2.0, "roll": 4.0, "slip": 1.0},
))

# Bind a gauge to a fuel tank on the aircraft profile (FUEL1 brief section 5).
# The configurator resolves the stored tank id at serve time into the plain
# `dbkey: FUELQ<slot>` and `name: <label>` options, so the widget is unchanged;
# a tank removed from the profile is served `unbound: true` instead.
def _tank_prop():
    return Prop("tank", "aircraft_ref", source="aircraft.fuel.tanks",
                resolves={"dbkey": "slot_key", "name": "label"},
                label="Tank",
                help="binds the gauge to a fuel tank from the aircraft page: "
                     "it then shows that tank's quantity under the tank's "
                     "name. Leave it empty to pick the FIX key yourself",
                group="data", tier="basic")


# Unit switching (AER-6586, INS3). screenbuilder_options switches an option's
# units only on a type whose record declares it, so these declarations decide
# which instruments switch. The readout starts in the first unit named here
# unless the preferences ``units:`` block names the other. Unticked, the
# readout shows the bus value and never converts, so the label names the
# units rather than reading as an optional extra (UNITLBL1, pyEfis#876):
# (label, the units the bus carries, the unit the readout starts in).
_UNIT_SWITCH_LABELS = {
    "temperature": ("Temperature in \N{DEGREE SIGN}F/\N{DEGREE SIGN}C "
                    "(Units button switches)",
                    "\N{DEGREE SIGN}C", "\N{DEGREE SIGN}F"),
    "temperature_difference": (
        "Temperature difference in \N{DEGREE SIGN}F/\N{DEGREE SIGN}C "
        "(Units button switches)",
        "\N{DEGREE SIGN}C, as a difference (a span)",
        "\N{DEGREE SIGN}F"),
    "pressure": ("Pressure in inHg/hPa (Units button switches)",
                 "inHg", "inHg"),
    "altitude": ("Altitude in ft/m (Units button switches)", "feet", "feet"),
}


def _unit_switch_prop(name):
    label, bus, first = _UNIT_SWITCH_LABELS[name]
    return Prop(name, "boolean", default=False, apply="special", label=label,
                help=f"ticked: the readout starts in {first} (or the unit "
                     f"the preferences units: block names) and the Units "
                     f"button switches it; unticked: it shows the bus "
                     f"units, {bus}, and does not switch",
                group="scale", tier="advanced")


def _egt_mode_prop():
    return Prop("egt_mode_switching", "boolean", default=False,
                apply="special", label="EGT mode buttons",
                help="follows the screen's EGT mode buttons: Normalize shows "
                     "the change since you pressed it, Peak marks the hottest "
                     "value and reads the drop from it, Lean does both from a "
                     "fresh peak. Tick it on each EGT bar",
                group="controls", tier="advanced")


_register(InstrumentSpec(
    type="arc_gauge",
    label="Arc Gauge",
    category="gauge",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("ArcGauge")(
                 screen, min_size=False, font_family=font_family)),
    keep_aspect=True,
    properties=[
        Prop("dbkey", "fixkey", default="", label="FIX key",
             apply="setter:setDbkey",
             help="the FIX key whose value the gauge shows, such as TACH1 or "
                  "OILP1; its range and colour bands come from that key in "
                  "fix-gateway",
             group="data", tier="basic"),
        Prop("name", "string", default="", label="Name",
             help="label drawn on the gauge (e.g. OIL P, CHT)",
             group="text", tier="basic"),
        Prop("decimal_places", "integer", default=1, label="Decimal places",
             minimum=0, maximum=6,
             help="digits after the decimal point in the readout; 0 for a "
                  "whole number such as RPM or CHT",
             group="text", tier="basic", unit="none"),
        Prop("show_units", "boolean", default=False, label="Show units",
             help="adds the key's units after the readout, such as psi; "
                  "useful where the name does not already say it",
             group="text", tier="advanced"),
        Prop("segments", "integer", default=0, label="Segments",
             minimum=0, maximum=200,
             help="0 draws a solid arc; a number splits the arc into that "
                  "many blocks, LED style",
             group="display", tier="advanced", unit="none"),
        Prop("name_location", "enum", default="top", enum=["top", "right"],
             label="Name location",
             help="where the name goes: top puts it above the arc, right "
                  "puts it at the right, above the value; right suits a "
                  "wide, short cell",
             group="text", tier="advanced"),
        _unit_switch_prop("temperature"),
        _unit_switch_prop("pressure"),
        _tank_prop(),
        *_gauge_encoder_props(),
    ],
    encoder=_GAUGE_KNOB,
    # The colour-band thresholds and the value range are FIX-database values
    # (item min/max + aux), set in fix-gateway, not in the panel editor (#64).
    fix_values=[
        FixValue("Min", source="min", label="Range minimum"),
        FixValue("Max", source="max", label="Range maximum"),
        FixValue("lowAlarm", source="aux", label="Low alarm (red)"),
        FixValue("lowWarn", source="aux", label="Low warning (yellow)"),
        FixValue("highWarn", source="aux", label="High warning (yellow)"),
        FixValue("highAlarm", source="aux", label="High alarm (red)"),
    ],
    # Representative 5-zone bands + needle fill so the twin draws a realistic
    # red-yellow-green-yellow-red gauge with no live FIX (fractions of range;
    # the device uses the real min/max + warn/alarm aux).
    preview={"value": "72.0", "fill": 0.72, "low_alarm": 0.10,
             "low_warn": 0.20, "high_warn": 0.80, "high_alarm": 0.90},
))

_register(InstrumentSpec(
    type="airspeed_tape",
    label="Airspeed Tape",
    category="airspeed",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("Airspeed_Tape")(
                 screen, font_percent=font_percent)),
    dbkeys=["IAS"],
    properties=[
        Prop("edge_fade", "boolean", default=False,
             label="Fade tape edges",
             help="fades the top and bottom of the scrolling scale into "
                  "the background, so synthetic vision behind the tape "
                  "shows through at the ends",
             group="display", tier="advanced"),
        # NOTE: no editable dbkey -- Airspeed_Tape is hard-wired to IAS (it has
        # no setDbkey and reads the V-speed aux off that item). The old curated
        # schema offered a dbkey option that did nothing; dropped.
        Prop("show_tas", "boolean", default=True, label="Show TAS box",
             help="shows the true airspeed (TAS) in a box under the tape; "
                  "turn it off on a panel that shows TAS elsewhere",
             group="display", tier="basic"),
        Prop("show_trend", "boolean", default=True, label="Show trend arrow",
             help="draws an arrow along the tape from the current airspeed "
                  "to the airspeed you will have after the look-ahead time "
                  "at the present acceleration",
             group="display", tier="advanced"),
        Prop("trend_lookahead", "number", default=6.0,
             label="Trend look-ahead (s)",
             help="how far ahead the trend arrow reaches, in seconds at "
                  "the present acceleration; 6 is the usual value, 0 "
                  "draws no arrow",
             minimum=0, maximum=60,
             group="behaviour", tier="advanced", unit="s",
             depends_on="show_trend"),
        # AFC4: the autopilot's selected airspeed.
        Prop("ias_bug", "boolean", default=True, label="IASSEL bug and box",
             help="a target box at the top of the tape, shown whenever the "
                  "IASSEL key exists, and the IASSEL bug, shown while the "
                  "autopilot reports IAS active or armed",
             group="display", tier="basic"),
        Prop("ias_bug_color", "color", default="#00ffff",
             label="IASSEL bug color",
             help="colour of the IASSEL bug and the target box value",
             group="colour", tier="advanced", depends_on="ias_bug"),
        Prop("touch_edit", "boolean", default=True,
             label="Touch to set IASSEL",
             help="touch the IASSEL box, then turn the knob to set the "
                  "autopilot's target airspeed: inner ring 1 kt, outer ring "
                  "10 kt, push syncs to the current airspeed. Works in any "
                  "autopilot mode while the box is shown",
             group="controls", tier="advanced", depends_on="ias_bug"),
        _encoder_order_prop(),
    ],
    encoder=EncoderSupport(selectable=True, editable=True, outer_ring=True),
    # V-speeds come from the IAS item's aux (fix-gateway), not the panel editor.
    fix_values=[
        FixValue("Vs", source="aux", label="Stall, clean (Vs)", units="kt"),
        FixValue("Vs0", source="aux", label="Stall, landing (Vs0)", units="kt"),
        FixValue("Vno", source="aux", label="Max cruise (Vno)", units="kt"),
        FixValue("Vne", source="aux", label="Never-exceed (Vne)", units="kt"),
        FixValue("Vfe", source="aux", label="Flaps-extended (Vfe)", units="kt"),
    ],
    preview={"value": 110, "vs0": 40, "vs": 45, "vno": 125, "vne": 140,
             "vfe": 70},
))

_register(InstrumentSpec(
    type="vsi_dial",
    label="VSI Dial",
    category="vertical_speed",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("VSI_Dial")(screen, font_family=font_family)),
    dbkeys=["VS"],
    keep_aspect=True,
    # VSI_Dial is hard-wired to VS and exposes no editor options today; this
    # record migrates it for catalog completeness. Range is the FIX item's.
    properties=[],
    fix_values=[
        FixValue("Min", source="min", label="Range minimum", units="ft/min"),
        FixValue("Max", source="max", label="Range maximum", units="ft/min"),
    ],
    preview={"value": -350},
))

_register(InstrumentSpec(
    type="airspeed_dial",
    label="Airspeed Dial",
    category="airspeed",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("Airspeed")(screen, font_family=font_family)),
    dbkeys=["IAS"],
    keep_aspect=True,
    properties=[_bg_opacity_prop()],
    # Fixed steam-gauge face; IAS hard-wired. V-speed arcs come from IAS aux.
    fix_values=[
        FixValue("Vs", source="aux", label="Stall, clean (Vs)", units="kt"),
        FixValue("Vs0", source="aux", label="Stall, landing (Vs0)", units="kt"),
        FixValue("Vno", source="aux", label="Max cruise (Vno)", units="kt"),
        FixValue("Vne", source="aux", label="Never-exceed (Vne)", units="kt"),
        FixValue("Vfe", source="aux", label="Flaps-extended (Vfe)", units="kt"),
    ],
    preview={"value": 110},
))

_register(InstrumentSpec(
    type="altimeter_dial",
    label="Altimeter Dial",
    category="altitude",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("Altimeter")(screen, font_family=font_family)),
    dbkeys=["ALT"],
    keep_aspect=True,
    properties=[_bg_opacity_prop(), _unit_switch_prop("altitude")],
    preview={"value": 3500},
))

_register(InstrumentSpec(
    type="altimeter_tape",
    label="Altimeter Tape",
    category="altitude",
    builder=build_altimeter_tape,
    dbkeys=["ALT"],
    # All options are consumed by build_altimeter_tape at construction
    # (apply="special"); defaults are the Altimeter_Tape constructor defaults.
    properties=[
        Prop("edge_fade", "boolean", default=False,
             label="Fade tape edges",
             help="fades the top and bottom of the scrolling scale into "
                  "the background, so synthetic vision behind the tape "
                  "shows through at the ends",
             group="display", tier="advanced"),
        Prop("dbkey", "fixkey", default="ALT", label="FIX key", apply="special",
             help="the FIX key the tape shows: ALT for an altimeter, or VS "
                  "to make it a vertical-speed tape. A VS tape turns the "
                  "baro and selected-altitude boxes off and the VSSEL bug "
                  "on unless you set them",
             group="data", tier="basic"),
        Prop("maxalt", "integer", default=50000, label="Max altitude", apply="special",
             minimum=100, maximum=100000,
             help="the scale runs from minus this to plus this, in the "
                  "key's units (fpm on a VS tape); 50000 covers any "
                  "altitude, 4000 suits a VS tape",
             group="scale", tier="advanced", unit="ft"),
        Prop("majorDiv", "integer", default=200, label="Major division", apply="special",
             minimum=1, maximum=100000,
             help="the step between numbered ticks, in the key's units; "
                  "every 1000 is numbered as well. 500 suits a VS tape",
             group="scale", tier="basic", unit="ft"),
        Prop("minorDiv", "integer", default=100, label="Minor division", apply="special",
             minimum=1, maximum=10000,
             help="the step between the small ticks, in the key's units; "
                  "the scale draws a tick at every step, so a small step "
                  "on a wide scale makes a dense tape",
             group="scale", tier="basic", unit="ft"),
        Prop("total_decimals", "integer", default=5, label="Total digits", apply="special",
             minimum=2, maximum=9,
             help="how many digits the readout box shows, the last two "
                  "rolling like a drum; 5 shows up to 99999",
             group="text", tier="advanced", unit="none"),
        Prop("font_mask", "string", default="00000", label="Font mask", apply="special",
             help="the widest scale number you expect, as sample digits "
                  "(00000 for five): the scale numbers are sized so it fits",
             group="text", tier="advanced"),
        Prop("round_to", "number", default=0, label="Round readout to", apply="special",
             minimum=0, maximum=10000,
             help="rounds the number in the readout box to this step, in "
                  "the key's units, so a jittery value snaps instead of "
                  "rolling (50 suits a VS tape); 0 does not round. The "
                  "scale still moves smoothly",
             group="text", tier="advanced", unit="ft"),
        Prop("numeric_box", "boolean", default=True, label="Show numeric box", apply="special",
             help="the boxed readout of the current value across the "
                  "middle of the tape; off leaves only the scale and its "
                  "pointer",
             group="display", tier="advanced"),
        Prop("font_scale", "number", default=1.0, label="Scale-number font scale", apply="special",
             minimum=0.5, maximum=3.0,
             help="makes the numbers on the scale larger or smaller "
                  "(1 = the size the font mask gives)",
             group="text", tier="advanced", unit="none"),
        Prop("show_baro", "boolean", default=True, label="Baro setting box", apply="special",
             help="touch-selectable altimeter setting box at the bottom of the "
                  "tape (on for an ALT tape unless the screen has its own BARO "
                  "readout; off for a VS tape)",
             group="display", tier="basic"),
        # Selected altitude (pyEfis #310). Defaults follow the FIX key: on for
        # an ALT tape, off for a VS tape (the two share this class).
        Prop("altsel_box", "boolean", default=True,
             label="Selected-altitude box", apply="special",
             help="touch-settable ALTSEL box at the top of the tape "
                  "(on for an ALT tape, off for a VS tape)",
             group="display", tier="basic"),
        Prop("alt_bug_enabled", "boolean", default=True,
             label="Altitude bug", apply="special",
             help="draws the selected-altitude bug on the scale at the "
                  "value in the selected-altitude key",
             group="display", tier="advanced"),
        Prop("alt_bug_color", "color", default="#00ffff",
             label="Altitude bug color", apply="special",
             help="colour of the selected-altitude box text and bug",
             group="colour", tier="advanced"),
        Prop("alt_bug_alert_color", "color", default="#ffb000",
             label="Altitude alert color", apply="special",
             help="box text and bug colour while fix-gateway flags an "
                  "altitude deviation (the key's annunciate flag)",
             group="colour", tier="advanced"),
        Prop("alt_bug_dbkey", "fixkey", default="ALTSEL",
             label="Selected-altitude key", apply="special",
             help="the FIX key holding the selected altitude that the box "
                  "sets and the bug shows; ALTSEL unless your autopilot "
                  "uses another",
             group="data", tier="advanced"),
        # AFC4 autopilot cues.
        Prop("altsel_capture_color", "color", default="#00ff00",
             label="Altitude capture color", apply="special",
             help="selected-altitude box border while the autopilot "
                  "captures it (APALTCAP)",
             group="colour", tier="advanced", depends_on="altsel_box"),
        # Off, matching the widget for the default ALT tape (G99, pyEfis
        # #557): the editor shows this default, and a `vs_bug: true` it
        # writes would put an ft/min bug on an altitude scale.
        Prop("vs_bug", "boolean", default=False, label="VSSEL bug",
             apply="special",
             help="on a VS tape, the VSSEL bug while the autopilot reports "
                  "VS active (on for a VS tape, off for an ALT tape)",
             group="display", tier="advanced"),
        Prop("vs_bug_color", "color", default="#00ffff",
             label="VSSEL bug color", apply="special",
             help="colour of the autopilot's selected vertical-speed bug "
                  "on a VS tape",
             group="colour", tier="advanced", depends_on="vs_bug"),
        Prop("vs_bug_dbkey", "fixkey", default="VSSEL",
             label="Selected-VS key", apply="special",
             help="the FIX key holding the autopilot's selected vertical "
                  "speed for the bug; VSSEL unless your autopilot uses "
                  "another",
             group="data", tier="advanced", depends_on="vs_bug"),
        _unit_switch_prop("altitude"),
        _encoder_order_prop(),
    ],
    encoder=EncoderSupport(selectable=True, editable=True, outer_ring=True),
    preview={"value": 3500},
))

_register(InstrumentSpec(
    type="vsi_pfd",
    label="VSI (PFD)",
    category="vertical_speed",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("VSI_PFD")(screen, font_family=font_family)),
    dbkeys=["VS"],
    properties=[
        # AFC4: the autopilot's selected vertical speed.
        Prop("vs_bug", "boolean", default=True, label="VSSEL bug",
             help="the VSSEL bug on the scale while the autopilot reports "
                  "VS active",
             group="display", tier="advanced"),
        Prop("vs_bug_color", "color", default="#00ffff",
             label="VSSEL bug color",
             help="colour of the VSSEL bug and the target box value",
             group="colour", tier="advanced", depends_on="vs_bug"),
        # APTGT2: the selected vertical speed as a box at the top of the tape.
        Prop("vs_box", "boolean", default=True, label="VSSEL box",
             help="a box at the top of the tape showing the autopilot's "
                  "selected vertical speed (dashes when not set); turn off "
                  "on a narrow layout",
             group="display", tier="basic"),
        Prop("touch_edit", "boolean", default=True,
             label="Touch to set VSSEL",
             help="touch the VSSEL box, then turn the knob to set the "
                  "autopilot's target vertical speed: inner ring 100 fpm, "
                  "outer ring 500 fpm, push syncs to the current vertical "
                  "speed",
             group="controls", tier="advanced", depends_on="vs_box"),
        _encoder_order_prop(),
    ],
    encoder=EncoderSupport(selectable=True, editable=True, outer_ring=True),
    preview={"value": -350},
))

_register(InstrumentSpec(
    type="horizontal_situation_indicator",
    label="Horizontal Situation Indicator (HSI)",
    category="navigation",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("HSI")(screen, font_percent=font_percent,
                                             cdi_enabled=True, gsi_enabled=True,
                                             font_family=font_family)),
    dbkeys=["COURSE", "CDI", "GSI", "HEAD",
            "BRG1", "BRG2", "BRG1SRC", "BRG2SRC"],
    keep_aspect=True,
    # The factory enables CDI+GSI at construction; the editor toggles honour
    # self.cdi_enabled / self.gsi_enabled at paint time. COURSE/CDI/GSI/HEAD are
    # direct FIX keys (no aux), so no fix_values.
    properties=[
        Prop("cdi_enabled", "boolean", default=True, label="CDI",
             help="draws the course pointer and the deviation bar that "
                  "shows how far you are off the selected course, with its "
                  "NAV flag; turn it off for a heading-only compass",
             group="display", tier="basic"),
        Prop("gsi_enabled", "boolean", default=True, label="Glideslope",
             help="draws the vertical scale and diamond on the right of the "
                  "rose when the source has a glideslope or glidepath, with "
                  "its GS flag; turn it off on a panel with no vertical "
                  "guidance source",
             group="display", tier="basic"),
        Prop("fg_color", "color", default="#ffffff", label="Foreground",
             help="colour of the compass rose, its ticks and numerals, the "
                  "lubber line, the aircraft symbol and the readout text",
             token="ink.primary", group="colour", tier="advanced"),
        Prop("bg_color", "color", default="#000000", label="Background",
             help="fill colour of the round compass face; the corners "
                  "outside the rose are never filled",
             token="surface.base", group="colour", tier="advanced"),
        # Fills the compass disc (not the box); 0 = transparent over the SVS/PFD.
        _bg_opacity_prop(),
        Prop("needle_color", "color", default="#ffff00", label="Needle color",
             help="colour of the glideslope diamond when the nav-source "
                  "colour is off or no source is known; the deviation bar "
                  "always takes the course pointer colour",
             token="nav.ownship", group="colour", tier="advanced",
             depends_on="gsi_enabled"),
        Prop("needle_width", "integer", default=3, minimum=1, maximum=10,
             step=1, label="Needle width",
             help="line width of the course pointer, the deviation bar and "
                  "the bearing pointers; anything under 2 px draws as 2 px. "
                  "Thinner suits a small HSI",
             group="display", tier="advanced", unit="px"),
        Prop("course_color", "color", default="#ff00ff",
             label="Course pointer color",
             help="colour of the course pointer and deviation bar on a GPS "
                  "source, and on every source when the nav-source colour "
                  "is off",
             token="nav.course", group="colour", tier="advanced"),
        Prop("source_auto_color", "boolean", default=True,
             label="Source auto-color",
             help="colours the course pointer, deviation bar, glideslope "
                  "diamond and source tab by the nav source the pilot "
                  "selected (NAVSRC): magenta for GPS, green for a VOR or "
                  "localizer. Off: always the course pointer colour",
             group="colour", tier="advanced", doc="The-HSI#nav-sources"),
        Prop("vloc_color", "color", default="#00ff00", label="VOR/LOC color",
             help="colour of the course pointer, deviation bar and source "
                  "tab when a VOR or localizer receiver is the nav source",
             token="state.valid", group="colour", tier="advanced",
             depends_on="source_auto_color"),
        Prop("source_label_enabled", "boolean", default=True,
             label="Source label",
             help="shows which nav source the HSI is following (GPS, VLOC1, "
                  "VOR2, LOC1 and so on): a tab on the readout panel, or "
                  "plain text in a corner on the other layouts. Tapping it "
                  "steps to the next source",
             group="display", tier="advanced", doc="The-HSI#nav-sources"),
        Prop("heading_bug_enabled", "boolean", default=False,
             label="Heading bug",
             help="draws a bug on the rose at the selected heading "
                  "(HEADBUG), greyed when that value is stale. Turn it on "
                  "once an autopilot or this display publishes a selected "
                  "heading",
             group="display", tier="basic"),
        Prop("heading_bug_color", "color", default="#00ffff",
             label="Heading bug color",
             help="colour of the selected-heading bug on the rose; a stale "
                  "selected heading draws it grey whatever this is",
             token="nav.reference", group="colour", tier="advanced",
             depends_on="heading_bug_enabled"),
        Prop("touch_edit", "boolean", default=True,
             label="Touch to set HDG / CRS",
             help="touch the HDG or CRS readout, then turn the knob to set it: "
                  "HDG sets HEADBUG, CRS sets NAV1CRS or NAV2CRS for the "
                  "selected VLOC source. On GPS, CRS is editable only while "
                  "the flight plan is in OBS: it sets the OBS course, and push "
                  "syncs it to the bearing to the waypoint. Inner ring 1 "
                  "deg, outer ring 10 deg; push syncs HDG to the heading or "
                  "centres the CDI on CRS",
             group="controls", tier="advanced",
             doc="The-HSI#setting-heading-and-course"),
        Prop("track_indicator_enabled", "boolean", default=True,
             label="Track diamond",
             help="draws a diamond on the rose at the GPS ground track "
                  "(TRACKM), so the gap from the lubber line shows the wind "
                  "correction; it hides itself without a live track",
             group="display", tier="advanced"),
        Prop("track_color", "color", default="#ff00ff",
             label="Track diamond color",
             help="colour of the GPS ground-track diamond on the rose",
             token="nav.course", group="colour", tier="advanced",
             depends_on="track_indicator_enabled"),
        Prop("track_min_speed", "integer", default=5, minimum=0, maximum=50,
             step=1, label="Track min speed (kt)",
             help="hides the track diamond below this groundspeed, where a "
                  "GPS track wanders; raise it if the diamond swings while "
                  "taxiing",
             group="behaviour", tier="advanced", unit="kt",
             depends_on="track_indicator_enabled"),
        Prop("turn_rate_enabled", "boolean", default=True,
             label="Turn-rate trend",
             help="draws an arc from the lubber line to the heading you will "
                  "reach in 6 s at the present rate of turn (ROT), with marks "
                  "at half and standard rate; hidden while that rate is "
                  "missing or invalid",
             group="display", tier="advanced", doc="The-HSI#turn-rate"),
        Prop("turn_rate_color", "color", default="#ff00ff",
             label="Turn-rate trend color",
             help="colour of the turn-rate trend arc and its rate marks",
             token="nav.course", group="colour", tier="advanced",
             depends_on="turn_rate_enabled"),
        Prop("center_symbol", "enum", default="aircraft",
             enum=["aircraft", "none"], label="Center symbol",
             help="the fixed symbol at the centre of the rose: aircraft is a "
                  "small aircraft outline, none leaves the centre clear "
                  "(for a face over the moving map)",
             group="display", tier="advanced"),
        Prop("readout_layout", "enum", default="top_panel",
             enum=["top_panel", "corners", "split", "inside", "none"],
             label="Readout layout",
             help="where the heading, selected-heading and course readouts "
                  "go. top_panel: one HDG | MAG | CRS panel above the rose, "
                  "with the source and BRG tabs. corners: HDG and CRS boxes "
                  "in the top corners. split: the heading above the rose, "
                  "course and selected heading in the bottom corners. "
                  "inside: every readout inside the rose, for a round face. "
                  "none: no readouts",
             group="display", tier="basic", doc="The-HSI#in-the-configurator"),
        Prop("numeral_scale", "number", default=1.5, minimum=0.5, maximum=3.0,
             step=0.1, label="Numeral size",
             help="size of the heading numbers and N, E, S, W on the rose, "
                  "against the tick-label size (1.5 = standard); raise it on "
                  "a large HSI read from far away",
             group="text", tier="advanced", unit="none"),
        Prop("depth_rings", "boolean", default=False, label="Depth rings",
             help="draws two faint rings inside the rose; a styling cue "
                  "only, they mark no distance",
             group="display", tier="advanced"),
        Prop("shadow_enabled", "boolean", default=False, label="Drop shadow",
             help="draws a soft dark glow around the rose and under the "
                  "readout panel so the HSI stands off a busy map or "
                  "terrain behind it",
             group="display", tier="advanced"),
        Prop("bearing1_enabled", "boolean", default=False,
             label="Bearing pointer 1",
             help="makes the single-bar bearing pointer (BRG1) available. "
                  "It points at its one source, VOR1 or the ADF (Bearing "
                  "pointer 1 source). It starts Off; the BRG tab steps NONE, "
                  "BRG 1, BRG 2, BOTH, skipping a pointer on the CDI's own "
                  "source",
             group="display", tier="basic", doc="The-HSI#reading-it"),
        Prop("bearing1_source", "enum", default="vor1",
             enum=["vor1", "adf1"], label="Bearing pointer 1 source",
             help="what the single-bar pointer points at, fixed for this "
                  "installation: VOR1 (NAV1), or ADF1 for an aircraft with an "
                  "ADF. An ADF pointer's readout shows ADF, the tuned "
                  "frequency and the NDB ident from the navaid database; "
                  "ANT mode shows ANT and no needle",
             group="data", tier="basic", depends_on="bearing1_enabled",
             doc="The-HSI#adf"),
        Prop("bearing2_enabled", "boolean", default=False,
             label="Bearing pointer 2",
             help="makes the double-bar bearing pointer (BRG2) available. "
                  "It points at its one source, VOR2 or the ADF (Bearing "
                  "pointer 2 source). It starts Off; the BRG tab steps NONE, "
                  "BRG 1, BRG 2, BOTH, skipping a pointer on the CDI's own "
                  "source",
             group="display", tier="basic", doc="The-HSI#reading-it"),
        Prop("bearing2_source", "enum", default="vor2",
             enum=["vor2", "adf1"], label="Bearing pointer 2 source",
             help="what the double-bar pointer points at, fixed for this "
                  "installation: VOR2 (NAV2), or ADF1 -- the usual choice for "
                  "a panel with one NAV and one ADF",
             group="data", tier="basic", depends_on="bearing2_enabled",
             doc="The-HSI#adf"),
        Prop("bearing_color", "color", default="#00ffff",
             label="Bearing pointer color",
             help="colour of both bearing needles, their labels and the BRG "
                  "tab, whatever the source (source colour is the CDI's)",
             token="nav.reference", group="colour", tier="advanced"),
        Prop("navaid_db_path", "string", default="", label="Navaid db path",
             help="the navaid database from the navaids pack on the device, "
                  "for the ident of the NDB an ADF pointer is tuned to: the "
                  "nearest NDB on that frequency within 75 NM. Empty: the "
                  "ADF readout shows no ident",
             group="data", tier="advanced", doc="The-HSI#in-yaml"),
    ],
    encoder=EncoderSupport(editable=True, outer_ring=True),
    preview={"heading": 87, "course": 110, "track": 78, "gs": 120,
             "brg1": 30, "brg2": 250},
))

_register(InstrumentSpec(
    type="heading_tape",
    label="Heading Tape",
    category="navigation",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("DG_Tape")(screen, font_family=font_family)),
    dbkeys=["HEAD"],
    # DG_Tape is hard-wired to HEAD (no setDbkey); the old curated dbkey option
    # was a no-op and is dropped.
    preview={"heading": 87},
))


# Shared option set + FIX values for the AbstractGauge family (arc / bar /
# numeric). Colour bands + range are FIX-database values (item min/max + aux),
# set in fix-gateway, not the panel editor (#64).
def _gauge_fix_values():
    return [
        FixValue("Min", source="min", label="Range minimum"),
        FixValue("Max", source="max", label="Range maximum"),
        FixValue("lowAlarm", source="aux", label="Low alarm (red)"),
        FixValue("lowWarn", source="aux", label="Low warning (yellow)"),
        FixValue("highWarn", source="aux", label="High warning (yellow)"),
        FixValue("highAlarm", source="aux", label="High alarm (red)"),
    ]


def _bar_gauge_fix_values():
    return [
        *_gauge_fix_values(),
        FixValue("takeoffLow", source="aux",
                 label="Takeoff range low end (trim style)"),
        FixValue("takeoffHigh", source="aux",
                 label="Takeoff range high end (trim style)"),
    ]


def _bar_gauge_props():
    return [
        Prop("dbkey", "fixkey", default="", label="FIX key",
             apply="setter:setDbkey",
             help="the FIX key whose value the bar shows, such as OILP1 or "
                  "CHT11; its range and colour bands come from that key in "
                  "fix-gateway",
             group="data", tier="basic"),
        Prop("name", "string", default="", label="Name",
             help="label drawn on the gauge (e.g. OIL P, CHT)",
             group="text", tier="basic"),
        Prop("decimal_places", "integer", default=1, label="Decimal places",
             minimum=0, maximum=6,
             help="digits after the decimal point in the readout; 0 for a "
                  "whole number such as RPM or CHT",
             group="text", tier="basic", unit="none"),
        Prop("show_units", "boolean", default=True, label="Show units",
             help="adds the key's units after the readout, such as psi; "
                  "turn it off where the name already says it",
             group="text", tier="advanced"),
        Prop("segments", "integer", default=0, label="Segments",
             minimum=0, maximum=200,
             help="0 draws a solid bar; a number splits the bar into that "
                  "many blocks, LED style",
             group="display", tier="advanced", unit="none"),
        Prop("bar_style", "enum", default="bar", enum=["bar", "trim"],
             label="Style",
             help="bar: an ordinary bar gauge. trim: a trim indicator, a "
                  "dark scale with a neutral mark at 0, the takeoff band set "
                  "on the key in fix-gateway, a pointer beside the scale and "
                  "a red X when the trim position is failed or old",
             group="display", tier="basic"),
        Prop("high_label", "string", default="", label="High-end label",
             help="trim style: the word at the scale's high end (top or "
                  "right), e.g. UP for pitch trim",
             group="text", tier="advanced"),
        Prop("low_label", "string", default="", label="Low-end label",
             help="trim style: the word at the scale's low end (bottom or "
                  "left), e.g. DN for pitch trim",
             group="text", tier="advanced"),
        _unit_switch_prop("temperature"),
        _unit_switch_prop("temperature_difference"),
        _unit_switch_prop("pressure"),
        _tank_prop(),
        *_gauge_encoder_props(),
    ]


_register(InstrumentSpec(
    type="horizontal_bar_gauge",
    label="Horizontal Bar Gauge",
    category="gauge",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("HorizontalBar")(
                 screen, min_size=False, font_family=font_family)),
    properties=_bar_gauge_props(),
    fix_values=_bar_gauge_fix_values(),
    preview={"value": "72", "fill": 0.72},
    encoder=_GAUGE_KNOB,
))

_register(InstrumentSpec(
    type="vertical_bar_gauge",
    label="Vertical Bar Gauge",
    category="gauge",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("VerticalBar")(
                 screen, min_size=False, font_family=font_family)),
    properties=[*_bar_gauge_props(), _egt_mode_prop()],
    fix_values=_bar_gauge_fix_values(),
    preview={"value": "72", "fill": 0.72},
    encoder=_GAUGE_KNOB,
))

_register(InstrumentSpec(
    type="turn_coordinator",
    label="Turn Coordinator",
    category="attitude",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("TurnCoordinator")(screen, font_family=font_family)),
    dbkeys=["ROT", "ALAT"],
    keep_aspect=True,
    preview={"rate": 8, "ball": 2},
))

_register(InstrumentSpec(
    type="numeric_display",
    label="Numeric Display",
    category="text",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("NumericDisplay")(
                 screen, font_family=font_family)),
    properties=[
        Prop("dbkey", "fixkey", default="", label="FIX key",
             apply="setter:setDbkey",
             help="the FIX key whose value the readout shows, such as FUELF1 "
                  "or ENDUR; its colour bands come from that key in "
                  "fix-gateway",
             group="data", tier="basic"),
        Prop("decimal_places", "integer", default=1, label="Decimal places",
             minimum=0, maximum=6,
             help="digits after the decimal point in the readout; 0 for a "
                  "whole number",
             group="text", tier="basic", unit="none"),
        Prop("font_mask", "string", default="000", label="Font mask",
             help="the widest readout you expect, as sample characters "
                  "(000 for three digits, 0:00 for h:mm): the text is sized "
                  "to fit it in the box and the value is right-aligned to it",
             group="text", tier="basic"),
        Prop("show_units", "boolean", default=False, label="Show units",
             help="adds the key's units after the readout, such as gph; "
                  "useful where a label beside it does not already say it",
             group="text", tier="advanced"),
        Prop("value_format", "enum", default="number",
             enum=["number", "h:mm"], label="Value format",
             help="number: the value with its decimal places; h:mm: a key in "
                  "seconds as hours and whole minutes (ENDUR), minutes cut, "
                  "never rounded up",
             group="text", tier="advanced"),
        _unit_switch_prop("temperature"),
        _unit_switch_prop("pressure"),
        _unit_switch_prop("altitude"),
        *_gauge_encoder_props(),
    ],
    fix_values=_gauge_fix_values(),
    encoder=_GAUGE_KNOB,
))

_register(InstrumentSpec(
    type="value_text",
    label="Value Text",
    category="text",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("ValueDisplay")(
                 screen, font_family=font_family, font_percent=font_percent)),
    properties=[
        Prop("dbkey", "fixkey", default="", label="FIX key",
             apply="setter:setDbkey",
             help="the FIX key whose value the text shows; it shows xxx "
                  "while the key is old or failed",
             group="data", tier="basic"),
        Prop("font_mask", "string", default="", label="Font mask",
             help="the widest value you expect, as sample characters (000 "
                  "for three digits): the text is sized to fit it. Empty: "
                  "the text fills most of the box height",
             group="text", tier="advanced"),
        Prop("number_format", "string", default="", label="Number format",
             help="how the value is written: empty shows it as it comes; "
                  "000 rounds and pads it to 089; 000.0 adds one decimal, "
                  "089.0",
             group="text", tier="basic"),
        # Prefix label (e.g. HDG, CRS) before the value, with its own font /
        # size / colour. Empty prefix_text = no prefix.
        Prop("prefix_text", "string", default="", label="Prefix text",
             help="static label drawn before the value (e.g. HDG, CRS)",
             group="text", tier="basic"),
        Prop("prefix_font_family", "enum", default="Open Sans",
             enum=["DejaVu Sans Condensed", "DejaVu Sans", "DejaVu Sans Mono",
                   "B612", "Inter", "Roboto", "Open Sans"],
             label="Prefix font",
             help="the typeface of the prefix label; the value keeps the "
                  "panel's font",
             group="text", tier="advanced"),
        Prop("prefix_font_percent", "integer", default=50, minimum=1,
             maximum=100, step=1, label="Prefix font size (%)",
             help="prefix height as a percent of the widget height",
             group="text", tier="advanced", unit="%"),
        Prop("prefix_color", "color", default="#ffffff", label="Prefix colour",
             help="colour of the prefix label in front of the value",
             token="ink.secondary",
             group="colour", tier="advanced"),
        Prop("value_color", "color", default="#ffffff", label="Value colour",
             help="colour of the value while its key is good; a bad value "
                  "still turns amber and an annunciated one red",
             token="ink.primary",
             group="colour", tier="advanced"),
        # Optional visual box at the widget bounds (border + background); the box
        # size is the widget rect itself. border_width 0 + bg_opacity 0 = no box.
        Prop("border_color", "color", default="#ffffff", label="Border colour",
             help="colour of the box border; the box shows only with a "
                  "border width or a background opacity above 0",
             token="line.border",
             group="colour", tier="advanced"),
        Prop("border_width", "integer", default=0, minimum=0, maximum=20, step=1,
             label="Border width (px)",
             help="box border thickness in pixels; 0 = no border",
             group="display", tier="advanced", unit="px"),
        Prop("border_opacity", "integer", default=100, minimum=0, maximum=100,
             step=1, label="Border opacity (%)",
             help="how solid the box border is: 100 is solid, 0 hides it",
             group="colour", tier="advanced", unit="%"),
        Prop("bg_color", "color", default="#000000", label="Background colour",
             help="fill colour of the box behind the text, at the "
                  "background opacity",
             token="surface.base",
             group="colour", tier="advanced"),
        Prop("bg_opacity", "integer", default=0, minimum=0, maximum=100, step=1,
             label="Background opacity (%)",
             help="box background opacity; 0 = transparent (no fill)",
             group="colour", tier="advanced", unit="%"),
    ],
))

_register(InstrumentSpec(
    type="static_text",
    label="Static Text",
    category="text",
    builder=build_static_text,
    properties=[
        Prop("text", "string", default="Text", label="Text", required=True,
             apply="special",
             help="the words the box shows; they never change while the "
                  "panel runs",
             group="text", tier="basic"),
        Prop("alignment", "enum", default="AlignLeft",
             enum=["AlignLeft", "AlignCenter", "AlignRight"], label="Alignment",
             help="where the text sits across the box: AlignLeft, "
                  "AlignCenter or AlignRight",
             group="text", tier="advanced"),
        Prop("font_mask", "string", default="", label="Font mask",
             help="the widest text you expect, as sample characters: the "
                  "text is sized so it fits. Empty: sized to the box height",
             group="text", tier="advanced"),
    ],
))

_register(InstrumentSpec(
    type="airspeed_box",
    label="Airspeed Box",
    category="airspeed",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("Airspeed_Box")(screen, font_family=font_family)),
    dbkeys=["IAS", "GS", "TAS"],
    # Deprecated in favour of the Value Text widget (configurable prefix, value
    # colour and box). Hidden from the palette but kept in the schema so panels
    # that already place it still load and render.
    hidden=True,
))

_register(InstrumentSpec(
    type="airspeed_trend_tape",
    label="Airspeed Trend Tape",
    category="airspeed",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("AS_Trend_Tape")(screen, font_family=font_family)),
    dbkeys=["IAS"],
))

_register(InstrumentSpec(
    type="altimeter_trend_tape",
    label="Altimeter Trend Tape",
    category="altitude",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("Alt_Trend_Tape")(screen, font_family=font_family)),
    # The widget reads VS (vertical speed) directly; the legacy curated default
    # was "ALT", a key it never consumes.
    dbkeys=["VS"],
    preview={"value": 500},
    properties=[
        # AC 23.1311-1C 8.11 / AC 25-11B A.6: the VS range should suit the
        # airplane's climb/descent performance (VSI-DISP-001; closes the
        # vsi_widget_spec 7 "configurable range" open item).
        Prop("maxvs", "integer", default=2500, minimum=500, maximum=10000,
             step=100, label="Range (ft/min)",
             help="full scale, plus and minus; pick to suit the airplane's "
                  "climb/descent performance (AC 23.1311-1C 8.11)",
             group="scale", tier="basic", unit="fpm"),
        Prop("minorDiv", "integer", default=100, minimum=25, maximum=1000,
             step=25, label="Tick interval (ft/min)",
             help="draws a small tick every this many feet per minute "
                  "along the scale",
             group="scale", tier="advanced", unit="fpm"),
        Prop("numberedDiv", "integer", default=200, minimum=50, maximum=2000,
             step=50, label="Numbered interval (ft/min)",
             help="numbered graduation every N ft/min (labels print in "
                  "hundreds: 2400 ft/min prints as 24)",
             group="scale", tier="advanced", unit="fpm"),
        Prop("bg_color", "color", default="#000000", label="Background",
             help="fill colour of the tape face, at the background opacity",
             token="surface.base",
             group="colour", tier="advanced"),
        _bg_opacity_prop(),
        # APTGT2: the selected vertical speed as a box above the header.
        Prop("vs_box", "boolean", default=True, label="VSSEL box",
             help="a box at the top of the tape showing the autopilot's "
                  "selected vertical speed (dashes when not set); turn off "
                  "on a narrow layout",
             group="display", tier="basic"),
        Prop("touch_edit", "boolean", default=True,
             label="Touch to set VSSEL",
             help="touch the VSSEL box, then turn the knob to set the "
                  "autopilot's target vertical speed: inner ring 100 fpm, "
                  "outer ring 500 fpm, push syncs to the current vertical "
                  "speed",
             group="controls", tier="advanced", depends_on="vs_box"),
        _encoder_order_prop(),
    ],
    encoder=EncoderSupport(selectable=True, editable=True, outer_ring=True),
))

_register(InstrumentSpec(
    type="moving_map",
    label="Moving Map",
    category="navigation",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("MovingMap")(
                 screen, font_family=font_family)),
    dbkeys=["LAT", "LONG", "TRACKM", "TRACK"],
    properties=[
        Prop("range_nm", "number", default=10.0, minimum=1, maximum=500,
             label="Range (NM)",
             help="distance the map shows from ownship to the top edge, or "
                  "to the compass arc in ND mode, when the screen opens; "
                  "the pilot can change it in flight",
             bindable=Binding("scalar", key_option="range_key",
                              step="step value"),
             group="scale", tier="basic", unit="NM",
             doc="Moving-Map#using-it"),
        Prop("range_key", "fixkey", default="",
             label="Range control key",
             help="optional FIX key, normally MAPRANGE, that carries the "
                  "range in NM at runtime: the map publishes its range "
                  "there, snaps a written range to the nearest rung of the "
                  "range ladder, and the range buttons step along the "
                  "ladder. Empty = the range is fixed",
             group="controls", tier="advanced"),
        Prop("range_ladder", "string", default="2,5,10,20,40,80,160",
             label="Range ladder",
             help="the ranges in NM the range buttons, the zoom rail and "
                  "the knob's outer ring step through, as a comma list "
                  "from closest to farthest",
             group="scale", tier="advanced"),
        Prop("zoom_rail", "boolean", default=False,
             label="Zoom rail",
             help="a one-finger range control under the range readout: a "
                  "vertical rail with one detent per range ladder rung, "
                  "zoom in at the top. Tap +/- to step one rung, tap the "
                  "rail to jump to a rung, or drag the thumb. It claims "
                  "every touch in a strip 20 mm wide",
             group="controls", tier="advanced"),
        Prop("zoom_rail_side", "enum", default="left",
             enum=["left", "right"], label="Zoom rail side",
             help="the map edge the zoom rail sits on; pick the side away "
                  "from the pilot's other controls",
             group="controls", tier="advanced", depends_on="zoom_rail"),
        Prop("orientation", "enum", default="track_up",
             enum=["track_up", "north_up"], label="Orientation",
             help="track_up turns the map so the aircraft's track points "
                  "up; north_up keeps north up and turns the ownship "
                  "symbol instead",
             bindable=Binding("enum", key_option="orientation_key"),
             group="display", tier="basic"),
        Prop("orientation_key", "fixkey", default="",
             label="Orientation control key",
             help="optional FIX key that switches the orientation at "
                  "runtime: 0 = track_up, 1 = north_up. Empty = the "
                  "orientation is fixed",
             group="controls", tier="advanced"),
        Prop("nd_mode", "enum", default="off",
             enum=["off", "expanded", "ctr"],
             label="ND mode",
             help="off = the plain moving map. expanded = a navigation "
                  "display: a track-up compass arc at the range, ownship "
                  "low on the screen, corner data blocks and a vertical "
                  "deviation scale at the right edge. ctr = the same with "
                  "a full compass rose and ownship in the centre. While "
                  "on, it places ownship itself and draws track up, unless "
                  "the orientation control key says north up",
             bindable=Binding("enum", key_option="nd_mode_key"),
             group="display", tier="basic",
             doc="Moving-Map#nd-mode-expanded-map"),
        Prop("nd_mode_key", "fixkey", default="",
             label="ND mode control key",
             help="optional FIX key that switches the ND mode at runtime: "
                  "0 = off, 1 = expanded, 2 = ctr. Empty = the mode is "
                  "fixed",
             group="controls", tier="advanced"),
        Prop("declutter", "enum", default=0, enum=[0, 1, 2, 3, 4],
             label="Declutter level",
             help="how much the map hides to show the route more clearly. "
                  "0 = the map as configured; 1 hides roads, rivers and "
                  "the VFR charts; 2 also airways; 3 also waypoints; 4 "
                  "also navaids, airspace, airports with their "
                  "flight-category dots, and the glide ring. The route, "
                  "traffic, terrain, radar and range rings stay. A layer "
                  "that is off stays off at every level",
             bindable=Binding("enum", key_option="declutter_key"),
             group="layers", tier="advanced",
             doc="Moving-Map#what-hides-as-you-zoom-out"),
        Prop("declutter_key", "fixkey", default="",
             label="Declutter control key",
             help="optional FIX key that sets the declutter level at "
                  "runtime, 0 to 4; a value outside that is clamped. "
                  "Empty = the level is fixed",
             group="controls", tier="advanced"),
        Prop("declutter_levels", "string", default="",
             label="Declutter table override",
             help="moves a layer to another declutter level, as a comma "
                  "list of layer:level, for example 'airports:2,roads:2'; "
                  "level 0 = never hidden. The route, traffic and terrain "
                  "cannot be moved",
             group="layers", tier="advanced",
             doc="Moving-Map#what-hides-as-you-zoom-out"),
        Prop("layer_panel", "boolean", default=False,
             label="Layer panel",
             help="puts a LAYERS key at the bottom left of the map. It "
                  "opens one-tap toggles for airports, airspace, "
                  "waypoints, navaids, airways, roads, rivers, glide and "
                  "traffic: filled = on, outline = off, dimmed with DCLTR "
                  "= on but hidden by the declutter level. Traffic off "
                  "shows TFC OFF and still draws alerted targets",
             group="controls", tier="advanced", doc="Moving-Map#using-it"),
        Prop("layer_keys", "string", default="",
             label="Layer control key prefix",
             help="optional FIX key prefix that carries each toggle "
                  "layer's on/off at runtime, so a button, another screen "
                  "or a restart shares it. MAP binds MAPAIRPORTS, "
                  "MAPAIRSPACE, MAPFIXES, MAPNAVAIDS, MAPAIRWAYS, MAPROADS, "
                  "MAPRIVERS, MAPGLIDE and MAPTRAFFIC. Empty = each layer "
                  "switch stays local to this map",
             group="controls", tier="advanced"),
        Prop("touch_gestures", "boolean", default=True,
             label="Touch gestures",
             help="on: pinch to zoom, two-finger drag to pan and twist to "
                  "rotate; a tap selects what is under it, and a "
                  "double-tap or the CTR chip re-centres. A mouse wheel "
                  "and drag do the same on a desktop. Off: the map "
                  "ignores touch and mouse input",
             group="controls", tier="basic", doc="Moving-Map#using-it"),
        Prop("gesture_timeout", "number", default=30, minimum=0, maximum=600,
             label="Gesture auto-revert (s)",
             help="seconds after the pilot pans or rotates the map before "
                  "it re-centres on ownship in the configured orientation. "
                  "0 = it stays where it was left until a double-tap or "
                  "the CTR chip",
             group="behaviour", tier="advanced", unit="s",
             depends_on="touch_gestures"),
        Prop("gesture_frame_rate", "number", default=30, minimum=10,
             maximum=60, label="Gesture frame rate (Hz)",
             help="how often the map redraws while a finger is moving it; "
                  "lower it if a pinch stutters on a slow display. The "
                  "normal rate applies the rest of the time",
             group="behaviour", tier="advanced", unit="Hz",
             depends_on="touch_gestures"),
        Prop("pinch_rotate_threshold_deg", "number", default=15, minimum=0,
             maximum=90, label="Pinch rotate threshold (deg)",
             help="how far two fingers must twist before a pinch rotates "
                  "the map; below it a pinch only zooms, so finger wobble "
                  "does not turn the map",
             group="behaviour", tier="advanced", unit="deg",
             depends_on="touch_gestures"),
        Prop("pinch_pan_threshold_px", "number", default=20, minimum=0,
             maximum=200, label="Pinch pan threshold (px)",
             help="how far the middle of two fingers must move before a "
                  "pinch pans the map; below it a pinch only zooms",
             group="behaviour", tier="advanced", unit="px",
             depends_on="touch_gestures"),
        Prop("ownship_position", "number", default=50, minimum=0,
             maximum=100, label="Ownship position (%)",
             help="how far up the map the ownship symbol sits, in percent "
                  "from the bottom: 50 = centred, 30 shows more of what "
                  "is ahead. ND mode sets its own",
             group="display", tier="basic", unit="%"),
        Prop("symbol_color", "color", default="#ffff00",
             label="Ownship colour",
             help="colour of the top-down ownship symbol at the centre of "
                  "the map",
             token="nav.ownship", group="colour", tier="advanced"),
        Prop("map_style", "enum", default="standard",
             enum=["standard", "nav_only", "vfr"], label="Map style",
             help="standard = the terrain map. nav_only = no terrain "
                  "relief, whatever the terrain layer says, and the "
                  "navigation layers redrawn for a plain black background; "
                  "water is drawn flat if the water switch is on. vfr = "
                  "the standard map with the VFR chart under it, if the "
                  "VFR charts layer is on and a chart pack is installed; "
                  "otherwise standard",
             bindable=Binding("enum", key_option="map_style_key"),
             group="display", tier="advanced"),
        Prop("map_style_key", "fixkey", default="",
             label="Map style control key",
             help="optional FIX key, normally MAPSTYLE, that switches the "
                  "style at runtime: 0 = standard, 1 = nav_only, 2 = vfr. "
                  "The STYLE button cycles it and the map redraws at once. "
                  "Empty = the style is fixed",
             group="controls", tier="advanced"),
        Prop("layer_water", "boolean", default=True,
             label="Layer: water (nav_only)",
             help="in the nav_only style, lakes and coastline as a flat "
                  "dark-blue fill. In the standard style water is part of "
                  "the terrain image and this switch does nothing",
             group="layers", tier="advanced"),
        Prop("layer_range_rings", "boolean", default=True,
             label="Layer: range rings",
             help="rings around ownship at set fractions of the range, "
                  "half and full by default, so distances can be read "
                  "off the map",
             group="layers", tier="basic"),
        Prop("range_ring_fractions", "string", default="0.5,1",
             label="Range ring fractions",
             help="where the rings sit, as a comma list of fractions of "
                  "the range (1 = the top edge): 0.5,1 = half and full "
                  "range; 0.25,0.5,0.75,1 = four even rings. Values "
                  "outside 0 to 2 are ignored",
             group="layers", tier="advanced",
             depends_on="layer_range_rings"),
        Prop("range_ring_labels", "boolean", default=True,
             label="Range ring labels",
             help="prints each ring's distance on the ring. The range "
                  "readout at the top left shows the range either way",
             group="text", tier="advanced", depends_on="layer_range_rings"),
        Prop("range_ring_label_angle", "integer", default=0, minimum=0,
             maximum=359, step=1, label="Range ring label position (deg)",
             help="where the labels sit on each ring, clockwise from "
                  "straight up on the screen: 0 = top, 90 = right, "
                  "180 = bottom, 270 = left. Move them off a data block",
             group="text", tier="advanced", unit="deg",
             depends_on="range_ring_labels"),
        Prop("range_ring_color", "color", default="#ffffff",
             label="Range ring colour",
             help="colour of the range rings and their distance labels",
             group="colour", tier="advanced",
             depends_on="layer_range_rings"),
        Prop("range_ring_opacity", "integer", default=55, minimum=0,
             maximum=100, step=1, label="Range ring opacity (%)",
             help="how solid the rings and their labels are: 0 = "
                  "invisible, 100 = solid",
             group="colour", tier="advanced", unit="%",
             depends_on="layer_range_rings"),
        Prop("range_ring_width", "number", default=0, minimum=0,
             maximum=10, step=0.5, label="Range ring width (px)",
             help="line width of the rings; 0 = sized to the map, 0.2% "
                  "of its width and at least 1 px",
             group="display", tier="advanced", unit="px",
             depends_on="layer_range_rings"),
        Prop("range_ring_label_size", "integer", default=0, minimum=0,
             maximum=48, step=1, label="Range ring label size (px)",
             help="text height of the ring labels; 0 = sized to the map, "
                  "2.5% of its width and at least 8 px",
             group="text", tier="advanced", unit="px",
             depends_on="range_ring_labels"),
        Prop("layer_terrain", "boolean", default=True,
             label="Layer: terrain",
             help="shaded terrain relief coloured by elevation, like a "
                  "sectional chart. Needs the terrain tile path",
             group="layers", tier="basic"),
        Prop("tile_path", "string", default="",
             label="Terrain tile path",
             help="the folder of terrain elevation tiles on the device, "
                  "the same one synthetic vision reads. Empty: the "
                  "terrain layer and caution mode have nothing to draw",
             group="data", tier="basic", doc="Moving-Map#in-yaml"),
        Prop("layer_charts", "boolean", default=False,
             label="Layer: VFR charts",
             help="allows the vfr map style: FAA sectional and terminal "
                  "area charts under every other layer, ownship on top; "
                  "the terminal chart is used where one exists at close "
                  "range. The chart shows only in the vfr style, which the "
                  "STYLE button and the LAYERS panel's VFR charts row "
                  "switch. Off: both skip vfr",
             group="layers", tier="advanced"),
        Prop("charts_max_nm", "number", default=40.0, minimum=0,
             maximum=320, step=5, label="VFR charts: max range (NM)",
             help="the charts are hidden when the map range is above "
                  "this, where they are too small to read",
             group="layers", tier="advanced", unit="NM",
             depends_on="layer_charts"),
        Prop("charts_path", "string", default="",
             label="VFR charts path",
             help="where the VFR charts packs are installed on the device: "
                  "one pack file, a folder of them, or an extracted pack. "
                  "Use the charts folder under the data root "
                  "(/data/makerplane-data/charts), which covers every "
                  "installed region; the Data Status page shows it under "
                  "the VFR Charts row",
             group="data", tier="advanced", depends_on="layer_charts",
             doc="Moving-Map#in-the-configurator"),
        Prop("charts_cache_mb", "number", default=32.0, minimum=4,
             maximum=512, step=4, label="VFR charts: tile cache (MB)",
             help="memory kept for chart tiles already decoded, about "
                  "0.4 MB each; raise it if charts redraw slowly while "
                  "panning on a device with memory to spare",
             group="behaviour", tier="advanced", unit="MB",
             depends_on="layer_charts"),
        Prop("layer_roads", "boolean", default=True,
             label="Layer: roads",
             help="roads from the highways pack, more of them as you "
                  "zoom in: interstates out to the roads range, trunk "
                  "roads at 40 NM and in, primary at 20 NM, secondary "
                  "at 5 NM",
             group="layers", tier="advanced",
             doc="Moving-Map#what-hides-as-you-zoom-out"),
        Prop("roads_max_nm", "number", default=80.0, minimum=0,
             maximum=320, step=5, label="Roads: max range (NM)",
             help="roads are hidden when the map range is above this; "
                  "interstates alone draw from 40 NM out to it. The "
                  "closer-in road classes do not move",
             group="layers", tier="advanced", unit="NM"),
        Prop("highway_db_path", "string", default="",
             label="Roads db path",
             help="the roads database from the highways pack on the "
                  "device, the same one synthetic vision reads. Empty: "
                  "no roads are drawn",
             group="data", tier="advanced", doc="Moving-Map#in-yaml"),
        Prop("road_color", "color", default="#c0c0c0",
             label="Road colour",
             help="colour of the road lines; the smaller road classes "
                  "draw thinner and slightly transparent",
             token="map.road", group="colour", tier="advanced"),
        Prop("road_casing_color", "color", default="#5a5a5a",
             label="Road casing colour",
             help="outline drawn under a road once the map is zoomed in "
                  "far enough to draw it at its true width, a few NM and "
                  "in",
             group="colour", tier="advanced"),
        Prop("layer_rivers", "boolean", default=True,
             label="Layer: rivers",
             help="rivers and waterways as lines from the rivers pack: "
                  "major rivers when zoomed out, canals and streams "
                  "added close in",
             group="layers", tier="advanced"),
        Prop("rivers_max_nm", "number", default=60.0, minimum=0,
             maximum=320, step=5, label="Rivers: max range (NM)",
             help="rivers are hidden when the map range is above this; "
                  "major rivers alone draw from 25 NM out to it. The "
                  "closer-in classes do not move",
             group="layers", tier="advanced", unit="NM"),
        Prop("river_db_path", "string", default="",
             label="Rivers db path",
             help="the rivers database from the rivers pack on the "
                  "device. Empty: no rivers are drawn",
             group="data", tier="advanced", doc="Moving-Map#in-yaml"),
        Prop("river_color", "color", default="#4a6d8c",
             label="River colour",
             help="colour of the river lines; smaller waterways draw "
                  "thinner and slightly transparent",
             token="map.water", group="colour", tier="advanced"),
        Prop("layer_airports", "boolean", default=True,
             label="Layer: airports",
             help="airport symbols in the sectional chart's style, with "
                  "ident labels close in; fewer as you zoom out. Needs "
                  "the airport database",
             group="layers", tier="basic",
             doc="Moving-Map#what-hides-as-you-zoom-out"),
        Prop("airports_max_nm", "number", default=80.0, minimum=0,
             maximum=320, step=5, label="Airports: max range (NM)",
             help="every airport is drawn when the map range is at or "
                  "below this; above it only airports with a long hard "
                  "runway draw, out to the far range",
             group="layers", tier="advanced", unit="NM"),
        Prop("airports_far_max_nm", "number", default=250.0, minimum=0,
             maximum=320, step=5, label="Airports: far range (NM)",
             help="from the max range out to this range, airports with a "
                  "long hard runway still draw, without idents; at or "
                  "below the max range, no airport draws past it",
             group="layers", tier="advanced", unit="NM"),
        Prop("airports_far_min_rwy_ft", "number", default=5000.0,
             minimum=0, maximum=15000, step=100,
             label="Airports: far runway length (ft)",
             help="the shortest hard runway an airport needs to stay on "
                  "the map past the max range",
             group="layers", tier="advanced", unit="ft"),
        Prop("airports_ident_max_nm", "number", default=40.0, minimum=0,
             maximum=320, step=5, label="Airports: ident range (NM)",
             help="airport idents are printed when the map range is at "
                  "or below this; symbols alone above it",
             group="layers", tier="advanced", unit="NM"),
        Prop("nasr_db_path", "string", default="",
             label="Airport db path",
             help="the airport database from the navigation data pack on "
                  "the device, the same one synthetic vision reads. "
                  "Empty: no airports are drawn",
             group="data", tier="basic", doc="Moving-Map#in-yaml"),
        Prop("airport_provider_dir", "string", default="",
             label="Airport provider packs dir",
             help="a folder of extra airport packs, for example Canada's, "
                  "drawn with the main airport database; every pack in it "
                  "is found automatically",
             group="data", tier="advanced", doc="Moving-Map#in-yaml"),
        Prop("layer_airspace", "boolean", default=True,
             label="Layer: airspace",
             help="Class B, C and D and special-use outlines in the "
                  "sectional chart's styles: B solid blue, C solid "
                  "magenta, D dashed blue, special use a hatched border, "
                  "with floor and ceiling labels close in. Needs the "
                  "airspace database",
             group="layers", tier="advanced"),
        Prop("airspace_max_nm", "number", default=160.0, minimum=0,
             maximum=320, step=5, label="Airspace: max range (NM)",
             help="no airspace is drawn when the map range is above this",
             group="layers", tier="advanced", unit="NM"),
        Prop("airspace_d_max_nm", "number", default=80.0, minimum=0,
             maximum=320, step=5, label="Airspace: Class D range (NM)",
             help="Class D is drawn when the map range is at or below "
                  "this; B, C and special use out to the max range",
             group="layers", tier="advanced", unit="NM"),
        Prop("airspace_label_max_nm", "number", default=40.0, minimum=0,
             maximum=320, step=5, label="Airspace: label range (NM)",
             help="floor and ceiling labels are printed when the map "
                  "range is at or below this; outlines alone above it",
             group="layers", tier="advanced", unit="NM"),
        Prop("airspace_db_path", "string", default="",
             label="Airspace db path",
             help="the airspace database from the airspace pack on the "
                  "device. Empty or unreadable: the airspace layer draws "
                  "nothing",
             group="data", tier="advanced", doc="Moving-Map#in-yaml"),
        Prop("layer_navaids", "boolean", default=True,
             label="Layer: navaids",
             help="VOR and NDB symbols with their ident and, close in, "
                  "their frequency. Needs the navaid database",
             group="layers", tier="advanced"),
        Prop("navaids_max_nm", "number", default=160.0, minimum=0,
             maximum=320, step=5, label="Navaids: max range (NM)",
             help="navaid symbols are hidden when the map range is above "
                  "this",
             group="layers", tier="advanced", unit="NM"),
        Prop("navaids_freq_max_nm", "number", default=40.0, minimum=0,
             maximum=320, step=5, label="Navaids: frequency range (NM)",
             help="navaid frequencies are printed beside the ident when "
                  "the map range is at or below this; ident alone above "
                  "it",
             group="layers", tier="advanced", unit="NM"),
        Prop("layer_fixes", "boolean", default=False,
             label="Layer: waypoints",
             help="named waypoints as open triangles, close in only; see "
                  "the waypoints range. Needs the navaid database",
             group="layers", tier="advanced"),
        Prop("fixes_max_nm", "number", default=20.0, minimum=0,
             maximum=320, step=5, label="Waypoints: max range (NM)",
             help="waypoints are hidden when the map range is above "
                  "this; at most 400 are drawn at any range",
             group="layers", tier="advanced", unit="NM"),
        Prop("layer_airways", "boolean", default=False,
             label="Layer: airways",
             help="victor airways and T-routes as lines with their "
                  "idents. Needs the navaid or procedures database",
             group="layers", tier="advanced"),
        Prop("airways_max_nm", "number", default=160.0, minimum=0,
             maximum=320, step=5, label="Airways: max range (NM)",
             help="airway lines are hidden when the map range is above "
                  "this",
             group="layers", tier="advanced", unit="NM"),
        Prop("airways_label_max_nm", "number", default=80.0, minimum=0,
             maximum=320, step=5, label="Airways: ident range (NM)",
             help="airway idents are printed when the map range is at or "
                  "below this; lines alone above it",
             group="layers", tier="advanced", unit="NM"),
        Prop("procedures_db_path", "string", default="",
             label="Procedures db path",
             help="the procedures database on the device, the same one "
                  "the flight plan uses. With it the airways layer draws "
                  "the airways a flight plan routes on; without it, the "
                  "airways in the navaid database",
             group="data", tier="advanced", doc="Moving-Map#in-yaml"),
        Prop("navaid_db_path", "string", default="",
             label="Navaid db path",
             help="the navaid database from the navaids pack on the "
                  "device: VORs, NDBs, waypoints and airways. Empty: "
                  "those layers draw nothing",
             group="data", tier="advanced", doc="Moving-Map#in-yaml"),
        Prop("layer_flight_plan", "boolean", default=True,
             label="Layer: flight plan",
             help="the active route: flown, active and next legs, "
                  "waypoint symbols, a direct-to line, and the extended "
                  "final course while the plan waits at the missed "
                  "approach point. It needs no database",
             group="layers", tier="basic", doc="Moving-Map#the-flight-plan"),
        Prop("flight_plan_max_nm", "number", default=160.0, minimum=0,
             maximum=320, step=5, label="Flight plan: symbol range (NM)",
             help="route waypoint symbols are hidden when the map range "
                  "is above this; the legs always draw",
             group="layers", tier="advanced", unit="NM",
             depends_on="layer_flight_plan"),
        Prop("flight_plan_ident_max_nm", "number", default=80.0, minimum=0,
             maximum=320, step=5, label="Flight plan: ident range (NM)",
             help="route waypoint idents are printed when the map range "
                  "is at or below this; symbols alone above it",
             group="layers", tier="advanced", unit="NM",
             depends_on="layer_flight_plan"),
        Prop("layer_glide", "boolean", default=False,
             label="Layer: glide ring",
             help="the engine-out glide reach estimate from the gateway's "
                  "glide plugin: an outline around ownship labelled as "
                  "an estimate (WIND HELD while the wind is held from "
                  "before a turn), or a short reason when there is no "
                  "ring (NO WIND, NO TERRAIN, NO DATA). Reachable "
                  "airports are marked. The GLIDE button and the layer "
                  "panel toggle it; declutter level 4 hides it",
             group="layers", tier="advanced", doc="Moving-Map#glide-ring"),
        Prop("layer_traffic", "boolean", default=True,
             label="Layer: traffic",
             help="ADS-B traffic: relative altitude (needs PALT), a trend "
                  "arrow, alerted targets flashing yellow, degraded "
                  "targets drawn open and stale ones grey; TFC FAIL when "
                  "a working receiver stops. Off: the map shows TFC OFF "
                  "and still draws alerted targets. Declutter never "
                  "hides it",
             group="layers", tier="basic", doc="Moving-Map#traffic"),
        Prop("layer_nexrad", "boolean", default=False,
             label="Layer: radar",
             help="whether the map opens with NEXRAD radar on: green, "
                  "yellow, red and magenta from 20 dBZ, with a legend "
                  "giving the oldest data's time. Needs a weather source "
                  "on the gateway: FIS-B from an ADS-B receiver, or the "
                  "internet",
             bindable=Binding("bool", key_option="nexrad_key"),
             group="layers", tier="advanced", doc="Moving-Map#weather"),
        Prop("nexrad_key", "fixkey", default="",
             label="Radar control key",
             help="optional FIX key, normally MAPRADAR, that carries the "
                  "radar's on/off at runtime: the RADAR button toggles "
                  "it, the map follows a write, and the RADAR key on the "
                  "map publishes there. Empty = the radar stays local to "
                  "this map",
             group="controls", tier="advanced"),
        Prop("nexrad_control", "boolean", default=False,
             label="Radar toggle on the map",
             help="puts a RADAR key at the bottom right of the map: tap "
                  "the legend to turn the radar off, RADAR OFF to turn it "
                  "on again",
             group="controls", tier="advanced"),
        Prop("nexrad_refresh_s", "number", default=15, minimum=1,
             maximum=600, label="Radar refresh (s)",
             help="how often the map asks the gateway for new radar; with "
                  "no answer for three periods the radar is taken off "
                  "and the legend says NOT UPDATED",
             group="behaviour", tier="advanced", unit="s"),
        Prop("layer_flight_category", "boolean", default=False,
             label="Layer: flight category",
             help="whether the map opens with METAR flight category dots "
                  "on the airports: VFR green, MVFR blue, IFR red, LIFR "
                  "magenta, with a legend; no current METAR, no dot. "
                  "Needs a weather source on the gateway: FIS-B from an "
                  "ADS-B receiver, or the internet",
             bindable=Binding("bool", key_option="flight_category_key"),
             group="layers", tier="advanced", doc="Moving-Map#weather"),
        Prop("flight_category_key", "fixkey", default="",
             label="Flight category control key",
             help="optional FIX key, normally MAPMETAR, that carries the "
                  "flight category dots' on/off at runtime: the METAR "
                  "button toggles it and the map follows a write. Empty "
                  "= fixed",
             group="controls", tier="advanced"),
        Prop("flight_category_refresh_s", "number", default=30, minimum=1,
             maximum=600, label="Flight category refresh (s)",
             help="how often the map asks the gateway for new flight "
                  "categories; with no answer for three periods the dots "
                  "are taken off and the legend says NOT UPDATED",
             group="behaviour", tier="advanced", unit="s"),
        Prop("terrain_mode", "enum", default="relief",
             enum=["relief", "caution"], label="Terrain mode",
             help="relief = terrain coloured by elevation only. caution = "
                  "the same relief with terrain close below the aircraft "
                  "painted amber and red by clearance, and terrain above "
                  "it magenta, as synthetic vision does. Caution needs "
                  "TALT, the GPS height; without it the map shows relief "
                  "and TERR UNAVAIL",
             group="display", tier="advanced", depends_on="layer_terrain"),
        Prop("terrain_palette", "enum", default="clearance",
             enum=["clearance", "subdued", "high_contrast"],
             label="Terrain hazard palette",
             help="the colour scheme for the caution mode's clearance "
                  "colours, the same schemes synthetic vision offers",
             group="colour", tier="advanced", depends_on="layer_terrain"),
        Prop("clearance_green_ft", "number", default=1000, minimum=0,
             maximum=10000, label="Caution clearance (ft)",
             help="caution mode: terrain less than this far below the "
                  "aircraft turns amber. The default matches synthetic "
                  "vision",
             group="scale", tier="advanced", unit="ft",
             depends_on="layer_terrain"),
        Prop("clearance_yellow_ft", "number", default=500, minimum=0,
             maximum=10000, label="Warning clearance (ft)",
             help="caution mode: terrain less than this far below the "
                  "aircraft turns red. The default matches synthetic "
                  "vision",
             group="scale", tier="advanced", unit="ft",
             depends_on="layer_terrain"),
        Prop("water_db_path", "string", default="",
             label="Water db path",
             help="the water database from the water pack on the device, "
                  "the same one synthetic vision reads. With it, lakes "
                  "and coastline are drawn into the terrain with crisp "
                  "edges",
             group="data", tier="advanced", doc="Moving-Map#in-yaml"),
        Prop("water_max_vertices", "number", default=512, minimum=16,
             maximum=1024, step=16, label="Water vertex cap",
             help="the most points one lake or coastline keeps when it "
                  "is drawn: higher shows more shoreline detail, lower "
                  "redraws faster on a slow device",
             group="behaviour", tier="advanced", unit="none"),
        Prop("water_raster", "enum", default="numpy",
             enum=["numpy", "qt"], label="Water raster path",
             help="how water is filled into the terrain image: numpy is "
                  "the fast fill and the default; qt is the older, slower "
                  "fill, kept for comparison",
             group="behaviour", tier="advanced"),
        Prop("water_polygon_max_nm", "number", default=20.0, minimum=0,
             maximum=320, step=5, label="Water polygon cutover (NM)",
             help="above this map range, water comes from the terrain "
                  "pack's own coarser water mask instead of the crisp "
                  "lake and coastline outlines, which is faster; packs "
                  "without a mask always draw the outlines",
             group="behaviour", tier="advanced", unit="NM"),
        Prop("map_perf_log", "boolean", default=False,
             label="Perf: log summary",
             help="writes a summary of drawing times and frame counts to "
                  "the log every 2 seconds, to diagnose a slow map on a "
                  "bench. Leave it off in the aircraft",
             group="behaviour", tier="advanced"),
        Prop("map_perf_overlay", "boolean", default=False,
             label="Perf: overlay chip",
             help="draws a small chip of drawing-time figures on the map, "
                  "to diagnose a slow map on a bench. Leave it off in the "
                  "aircraft",
             group="behaviour", tier="advanced"),
    ],
    # The knob by the focus action only (TESS2, AER-6622): not in the walk.
    encoder=EncoderSupport(editable=True, outer_ring=True),
))

_register(InstrumentSpec(
    type="wind_display",
    label="Wind Display",
    category="wind",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("WindDisplay")(screen, font_family=font_family)),
    dbkeys=["HWIND", "XWIND"],
))

# --- Special / non-instrument types --------------------------------------
# These are migrated for catalog completeness but, unlike the gauges/dials,
# cannot be built in isolation (they need a live screen for config_path, embed
# an external process, or read host files), so builds_in_isolation=False keeps
# them out of the gate's construction probe. Their config is consumed inside the
# builder (apply="special"), not setattr'd onto the widget.

_register(InstrumentSpec(
    type="weston",
    label="Weston",
    category="system",
    builder=build_weston,
    # Upstream feature (Eric Blevins, 2023): embeds a weston/waydroid surface
    # under X11. Linux/X11 only -- inert on other platforms.
    offscreen_renderable=False,
    builds_in_isolation=False,
    properties=[
        Prop("socket", "string", required=True, apply="special",
             label="Wayland socket",
             help="the name of the socket the embedded compositor opens; "
                  "the program inside it connects by this name. Required",
             group="data", tier="basic"),
        Prop("ini", "string", required=True, apply="special",
             label="weston.ini",
             help="the compositor's settings file, named relative to the "
                  "panel's config folder. Required",
             group="data", tier="basic"),
        Prop("command", "string", required=True, apply="special",
             label="Command",
             help="the program the compositor runs inside this panel cell. "
                  "Required",
             group="data", tier="basic"),
        Prop("args", "string", required=True, apply="special",
             label="Arguments",
             help="the arguments passed to that program, written as one "
                  "line. Required; leave it empty for none",
             group="data", tier="basic"),
    ],
))

# A soft touchscreen button (Eric Blevins' Button widget). Its definition is
# either inline (these options -- authored in the configurator) or an external
# YAML referenced by the legacy 'config' path. All props are apply="special":
# build_button consumes the options directly (the widget reads self.config), so
# they are NOT setattr'd onto the widget. The conditions/actions behaviour block
# is a later phase (docs: makerplane-data/docs/soft_controls_configurator.md).
_register(InstrumentSpec(
    type="button",
    label="Button",
    category="control",
    builder=build_button,
    builds_in_isolation=False,
    offscreen_renderable=False,
    properties=[
        Prop("text", "string", default="", apply="special",
             label="Text",
             help="the words on the button; type \\n where a second line "
                  "should start",
             group="text", tier="basic"),
        Prop("type", "enum", default="simple",
             enum=["simple", "toggle", "repeat"], apply="special",
             label="Type",
             help="simple = click; toggle = on/off state; repeat = "
                  "auto-repeat while held",
             group="behaviour", tier="basic"),
        Prop("dbkey", "fixkey", default="", required=True, apply="special",
             label="FIX key",
             help="backing touchscreen-button key (TSBTN...); the configurator "
                  "assigns it automatically",
             group="data", tier="advanced"),
        Prop("bg_color", "color", default="#101418", apply="special",
             label="Background colour",
             help="fill colour of the button face, unless the background "
                  "is transparent",
             token="surface.raised",
             group="colour", tier="advanced"),
        Prop("fg_color", "color", default="#00ffff", apply="special",
             label="Text colour",
             help="colour of the words on the button, on its face or over "
                  "what is behind it",
             token="accent",
             group="colour", tier="advanced"),
        Prop("transparent", "boolean", default=False, apply="special",
             label="Transparent background",
             help="draw no fill so what is behind the button shows through",
             group="colour", tier="advanced"),
        Prop("hover_show", "boolean", default=False, apply="special",
             label="Show only on hover",
             help="hide the button until the pointer is over it",
             group="display", tier="advanced"),
        # Legacy: an external button YAML referenced by path (hand-authored
        # panels). Leave blank to use the inline fields above.
        Prop("config", "string", default="", apply="special",
             label="Config file (legacy)",
             help="legacy: the name of a separate button file from a "
                  "hand-written panel; leave it empty to use the fields above",
             group="data", tier="advanced"),
        _encoder_order_prop(),
    ],
    encoder=EncoderSupport(selectable=True),
))

_register(InstrumentSpec(
    type="listbox",
    label="Listbox",
    category="list",
    builder=build_listbox,
    builds_in_isolation=False,
    properties=[
        # Structured option (list of {name, file}); represented as a single
        # config value until the Prop model grows an explicit list/object kind.
        Prop("lists", "string", required=True, apply="special",
             label="Lists",
             help="the lists the box offers: each has a name shown to pick "
                  "it and a list file read from the panel's config folder",
             group="data", tier="basic",
             doc="Widgets-Text-and-Interactive#listbox"),
        _encoder_order_prop(),
    ],
    encoder=EncoderSupport(selectable=True, editable=True),
))

# Interactive checklist (CAP-115, backlog P1.1 -- Phase 1). Config is an inline
# structured `checklists` payload (apply="special", consumed in build_checklist
# like button/listbox); the appearance colours are plain apply="attr" knobs. The
# widget reads NO FIX keys and constructs with no config (empty "No checklist"
# state), so unlike button/listbox it builds in isolation. Phase 3 replaces the
# inline payload with a `checklist_ref` binding -- the widget is unchanged.
_register(InstrumentSpec(
    type="checklist",
    label="Checklist",
    category="list",
    builder=build_checklist,
    builds_in_isolation=True,
    offscreen_renderable=True,
    properties=[
        Prop("checklists", "string", apply="special", label="Checklists",
             help="the checklists this instrument offers, each with a "
                  "title, a category and its challenge and response items, "
                  "optionally in sections",
             group="data", tier="basic",
             doc="Widgets-Text-and-Interactive#checklist"),
        Prop("hmi_group", "string", default="", label="HMI group",
             help="a name screen buttons use to work this checklist when a "
                  "screen has more than one; blank answers every button",
             group="controls", tier="advanced"),
        Prop("text_color", "color", default="#ffffff", label="Item colour",
             help="colour of an un-acknowledged item's challenge text",
             token="ink.primary",
             group="colour", tier="advanced"),
        Prop("response_color", "color", default="#00ffff",
             label="Response colour",
             help="colour of the challenge-response value (the right-hand text)",
             token="accent",
             group="colour", tier="advanced"),
        Prop("done_color", "color", default="#00ff00",
             label="Acknowledged colour",
             help="colour of an item once it has been acknowledged",
             token="state.valid",
             group="colour", tier="advanced"),
        Prop("current_color", "color", default="#ffaa00",
             label="Current-row colour",
             help="highlight colour of the current row while the encoder is "
                  "controlling the checklist",
             token="state.caution",
             group="colour", tier="advanced"),
        Prop("section_color", "color", default="#aaaaaa",
             label="Section colour",
             help="colour of section subheaders and the progress line",
             token="ink.muted",
             group="colour", tier="advanced"),
        _encoder_order_prop(),
    ],
    encoder=EncoderSupport(selectable=True, editable=True),
))

# `flight_plan` (FP5a/b, billmallard/pyEfis#185, #187): an app-like
# instrument, same "builds in isolation, construct-never-raises" shape as
# checklist, but reads the FP1 route block via flightplan.fixbridge.FixBridge
# instead of taking its state inline -- missing FIX keys just mean
# `available=False` (annunciate, read-only), never a raise. Touch,
# physical-keyboard and encoder (FP5c) input are all wired.
_register(InstrumentSpec(
    type="flight_plan",
    label="Flight Plan",
    category="navigation",
    builder=build_flight_plan,
    builds_in_isolation=True,
    offscreen_renderable=True,
    dbkeys=["FPLCOUNT", "FPLNAME", "FPLSEQ", "FPLSTATE", "FPLACTLEG", "FPLAPR",
            "FPLINTEG"],
    properties=[
        Prop("flightplan_dir", "string", default="", label="Flight plan directory",
             help="the folder on the device where stored routes, user "
                  "waypoints and the recent list are kept. Empty: routes "
                  "cannot be stored, and the Recent and User tabs are empty",
             group="data", tier="basic", doc="Flight-Plan#in-yaml"),
        Prop("nasr_db_path", "string", default="", label="Airport db path",
             help="the airport database from the navdata pack on the "
                  "device, for airport idents, Nearest and NRST APT; the "
                  "same file the moving map uses",
             group="data", tier="basic", doc="Flight-Plan#in-yaml"),
        Prop("navaid_db_path", "string", default="", label="Navaid db path",
             help="the navaid database from the navaids pack on the "
                  "device, for navaid and fix idents and airways; the same "
                  "file the moving map uses",
             group="data", tier="basic", doc="Flight-Plan#in-yaml"),
        Prop("procedures_db_path", "string", default="", label="Procedures db path",
             help="the procedures database from the procedures pack on "
                  "the device, for departures, arrivals and approaches on "
                  "the PROC page. Empty: no procedures to load",
             group="data", tier="advanced", doc="Flight-Plan#in-yaml"),
        Prop("plates_path", "string", default="", label="Plates pack path",
             help="FAA d-TPP plates pack, or a directory holding one or more "
                  "regional plates packs, for the Charts page. Blank "
                  "hides the FPL page's CHARTS key",
             group="data", tier="advanced", doc="Flight-Plan#charts"),
        Prop("hold_speed_kt", "number", default=90.0, minimum=40.0, maximum=250.0,
             step=5.0, label="Hold speed (kt)",
             help="speed a hold coded in minutes is turned into a distance at "
                  "when the PROC page loads it (one minute at 90 kt = 1.5 nm); "
                  "the bus carries no leg time",
             group="behaviour", tier="advanced", unit="kt",
             doc="Flight-Plan#building-a-hold"),
        Prop("xplane_import", "boolean", default=False, label="X-Plane importer",
             help="takes an edit made in X-Plane's flight plan into the "
                  "route, when fix-gateway crossfills both ways (XFILL 2): "
                  "rebuilt from this display's navdata, or refused naming "
                  "what is missing. Turn it on for one display only",
             group="behaviour", tier="advanced",
             doc="Flight-Plan#in-the-configurator"),
        Prop("columns", "string", default="DTK,DIS,CUM", label="Columns",
             help="comma-separated FPL page data columns, in order; choices "
                  "DTK, DIS, CUM, ETE, ETA. ETE fills on the active leg "
                  "only, and ETA is accepted but left blank today",
             group="display", tier="advanced"),
        Prop("keypad", "boolean", default=True, label="On-screen keypad",
             help="show the gloved-finger on-screen keypad on the Entry/"
                  "Direct To Waypoint pages and any text/lat-lon prompt",
             group="controls", tier="basic"),
        Prop("keyboard", "boolean", default=False, label="Physical keyboard",
             help="let a physical keyboard drive an open ident-entry surface "
                  "(Entry page, Direct To page's Waypoint tab, or a text/"
                  "lat-lon prompt) while it is open",
             group="controls", tier="advanced",
             doc="Flight-Plan#the-knob-and-a-keyboard"),
        Prop("default_page", "enum", default="fpl", enum=["fpl", "entry"],
             label="Default page",
             help="the page shown when the screen opens: fpl, the flight "
                  "plan list, or entry, the waypoint entry page",
             group="behaviour", tier="advanced"),
        Prop("hmi_group", "string", default="", label="HMI group",
             help="a name screen buttons use to open this page or start a "
                  "Direct-To on it, when a screen has more than one flight "
                  "plan; blank answers every button",
             group="controls", tier="advanced", doc="Flight-Plan#in-yaml"),
        Prop("active_color", "color", default="#ff00ff", label="Active leg colour",
             help="text colour of the active (TO) leg's row in the list",
             group="colour", tier="advanced"),
        Prop("future_color", "color", default="#ffffff", label="Future leg colour",
             help="text colour of the legs still to fly after the active one",
             group="colour", tier="advanced"),
        Prop("past_color", "color", default="#808080", label="Past leg colour",
             help="text colour of the legs already flown, above the "
                  "active one",
             group="colour", tier="advanced"),
        Prop("row_height_mm", "number", default=14.0, minimum=6.0, maximum=30.0,
             step=0.5, label="List row height (mm)",
             help="physical height of one flight-plan row on the glass. "
                  "Geometry, not text size: it sets the row pitch, the type "
                  "icon and the row font. A taller pane shows MORE legs at "
                  "this height rather than fewer, larger ones. Needs the "
                  "screen size in the display's main settings to be right",
             group="display", tier="advanced", unit="mm"),
        _encoder_order_prop(),
    ],
    encoder=EncoderSupport(selectable=True, editable=True, outer_ring=True),
    preview={"name": "KSBA-GVO-KSMX",
             "waypoints": [{"id": "KSBA"}, {"id": "GVO"}, {"id": "KSMX"}]},
))

# `weather_page` (WXD2, CAP-402, billmallard/pyEfis#655): one station's
# FIS-B text weather by kind, read from the gateway through
# pyefis.weather_client (the @xweather request, not FIX keys). Spec:
# docs/weather_page_spec.md. The constructor starts nothing; the request
# worker starts when the page is shown, so it builds in isolation.
_register(InstrumentSpec(
    type="weather_page",
    label="Weather (FIS-B)",
    category="navigation",
    builder=build_weather_page,
    builds_in_isolation=True,
    offscreen_renderable=True,
    dbkeys=["LAT", "LONG", "FPLCOUNT", "FPLSEQ"],
    properties=[
        Prop("station_source", "enum", default="nearest",
             enum=["nearest", "destination", "typed"], label="Station",
             help="station shown first: the nearest airport, the active "
                  "flight plan's destination airport, or the typed station "
                  "below; the pilot can change it on the page",
             group="data", tier="basic"),
        Prop("station", "string", default="", label="Typed station",
             help="station identifier used when Station is typed (KSBA)",
             group="data", tier="basic"),
        Prop("nasr_db_path", "string", default="", label="Airport db path",
             help="the airport database from the navdata pack on the "
                  "device, used to find the nearest airport; the same file "
                  "the flight plan uses. Empty: NRST shows no station",
             group="data", tier="basic",
             doc="Widgets-Navigation#weather_page"),
        Prop("refresh_s", "number", default=30.0, minimum=5.0, maximum=300.0,
             step=5.0, label="Refresh (s)",
             help="how often the page asks the gateway again; the page is "
                  "drawn old after three periods with no answer",
             group="behaviour", tier="advanced", unit="s"),
    ],
    preview={"station": "KCVG"},
))

# `nav_status` (FP7, billmallard/pyEfis#189): the GNX 375 from-to-next field
# (guide 3-41/3-42) as a one-line chip -- WPFROM > WPNAME > WPNEXT, the
# FPLSTATE badge, optional WPDIS/WPETE and FPLPHASE, the loaded procedure's
# type and AIRAC cycle (amber EXPIRED once it has expired; PA9) and FPLTURN.
# Reads engine outputs only; undefined keys read as absent (underscores), never
# a raise. A tap fires
# the `flightplan page fpl` HMI action (after `show screen <tap_screen>` when
# set), so a PFD-corner chip can open the plan on the flight-plan screen.
_register(InstrumentSpec(
    type="nav_status",
    label="Nav Status",
    category="navigation",
    builder=build_nav_status,
    builds_in_isolation=True,
    offscreen_renderable=True,
    dbkeys=["FPLSTATE", "FPLPHASE", "WPFROM", "WPNAME", "WPNEXT", "WPDIS",
            "WPETE", "FPLAPRTYPE", "FPLDBCYC", "FPLTURN"],
    properties=[
        Prop("show_distance", "boolean", default=True, label="Show distance",
             help="shows the distance to the TO waypoint (WPDIS) in nautical "
                  "miles",
             group="display", tier="basic"),
        Prop("show_ete", "boolean", default=True, label="Show ETE",
             help="time to the TO waypoint (WPETE), H:MM; '--:--' below 30 kt "
                  "ground speed",
             group="display", tier="basic"),
        Prop("show_phase", "boolean", default=True, label="Show phase",
             help="flight phase / CDI scale annunciation (FPLPHASE): ENR, "
                  "TERM, LNAV, ... green; LOI yellow; on an approach the "
                  "engine's service level (FPLAPRLVL), white armed, green "
                  "active, yellow under a vertical flag",
             group="display", tier="advanced"),
        Prop("show_procedure", "boolean", default=True, label="Show procedure",
             help="loaded approach type (FPLAPRTYPE) and AIRAC cycle "
                  "(FPLDBCYC); the cycle and EXPIRED in amber once it has "
                  "expired",
             group="display", tier="advanced"),
        Prop("show_turn", "boolean", default=True, label="Show turn",
             help="TURN L / TURN R while the engine flies the coded turn that "
                  "opens a DF leg (FPLTURN)",
             group="display", tier="advanced"),
        Prop("hmi_group", "string", default="", label="HMI group",
             help="which flight plan page a tap opens, by the name set on "
                  "that flight plan; blank opens any flight plan page",
             group="controls", tier="advanced",
             doc="Flight-Plan#the-nav-status-line"),
        Prop("tap_screen", "string", default="", label="Tap screen",
             help="the screen to switch to before opening the flight plan "
                  "page on a tap, when the flight plan sits on another "
                  "screen; blank stays on this one",
             group="controls", tier="basic",
             doc="Flight-Plan#the-nav-status-line"),
        Prop("active_color", "color", default="#ff00ff",
             label="Active waypoint colour",
             help="colour of the TO waypoint ident (WPNAME)",
             group="colour", tier="advanced"),
        Prop("text_color", "color", default="#ffffff", label="Text colour",
             help="colour of the FROM/NEXT idents, separators and data",
             group="colour", tier="advanced"),
    ],
    preview={"state": "LEG", "from": "KSBA", "to": "GVO", "next": "RZS",
             "dis": "12.4 NM", "ete": "0:06", "phase": "TERM"},
))

# `leg_line` (GOMISS4, billmallard/pyEfis#1157): one line under the PFD's
# mode strip -- the leg being flown and what ends it, then what comes next;
# on the approach, the missed approach in one line. Worded from the active
# slot's own coding (FPLfPT/CRS/ALT/ID/TURN) and the engine's FPLSTATE,
# FPLACTLEG, FPLSUSPMAP, FPLCRS, WPNAME and FPLTURN; never writes. The words
# are docs/leg_line_widget_spec.md's table, one row per path terminator.
_register(InstrumentSpec(
    type="leg_line",
    label="Leg Line",
    category="navigation",
    builder=build_leg_line,
    builds_in_isolation=True,
    offscreen_renderable=True,
    dbkeys=["FPLSTATE", "FPLACTLEG", "FPLSUSPMAP", "FPLCRS", "WPNAME",
            "FPLTURN", "FPLSEQ", "FPLLDSEQ"],
    properties=[
        Prop("show_next", "boolean", default=True, label="Show what comes next",
             help="after the leg being flown, shows the next leg; on an "
                  "approach, the missed approach in one line. Turn it off "
                  "where the line is too narrow to read both",
             group="display", tier="basic"),
        Prop("active_color", "color", default="#ff00ff",
             label="Leg colour",
             help="colour of the leg being flown and what ends it, on the "
                  "left",
             group="colour", tier="advanced"),
        Prop("text_color", "color", default="#ffffff", label="Text colour",
             help="colour of what comes next, on the right: the next leg, "
                  "or the missed approach on an approach",
             group="colour", tier="advanced"),
    ],
    preview={"now": "RIGHT TURN DIRECT BOYVA",
             "then": "then HOLD AT BOYVA, RIGHT TURNS, 4600 FT"},
))

# AFC4 (makerplane brief autopilot_control_head_plan.md section 5.5 item 1):
# the autopilot mode annunciation strip, across the top of the attitude
# display. Reads the AFC1 state keys only; writes APCMD DISC solely to
# acknowledge a disconnect alert.
def build_ap_annunciator(screen, config, font_percent=None, font_family=None,
                         replace=None):
    return instrument("ModeAnnunciator")(screen, font_family=font_family,
                                         font_percent=font_percent)


_register(InstrumentSpec(
    type="ap_annunciator",
    label="Autopilot Mode Annunciator",
    category="attitude",
    builder=build_ap_annunciator,
    builds_in_isolation=True,
    offscreen_renderable=True,
    dbkeys=["APENG", "YDENG", "APLAT", "APLATARM", "APVERT", "APVERTARM",
            "APALTCAP", "APALTREF", "APDISC", "APDISCSRC", "VSSEL",
            "IASSEL"],
    properties=[
        Prop("ap_position", "enum", default="left", enum=["left", "center"],
             label="AP/YD position",
             help="left: AP YD | lateral | vertical; center: lateral | "
                  "AP YD | vertical, the control head's order",
             group="display", tier="basic"),
        Prop("mode_flash_s", "number", default=10.0,
             label="Mode change flash (s)",
             help="how long a newly active mode is boxed and flashes, in "
                  "seconds; 0 or less turns the flash off",
             group="behaviour", tier="advanced", unit="s"),
        Prop("touch_ack", "boolean", default=True,
             label="Tap acknowledges disconnect",
             help="a tap on the strip sends APCMD DISC while a disconnect "
                  "alert (APDISC) is shown and the autopilot is disengaged: "
                  "the fallback to a second press of the disconnect switch. "
                  "A pilot disconnect clears itself and needs no tap",
             group="controls", tier="advanced"),
        Prop("active_color", "color", default="#00ff00",
             label="Active mode colour",
             help="active modes and AP/YD engaged (AC 25-11B Table 5-1: "
                  "engaged modes green)",
             group="colour", tier="advanced"),
        Prop("armed_color", "color", default="#ffffff",
             label="Armed mode colour",
             help="colour of the armed modes, the ones waiting to become "
                  "active",
             group="colour", tier="advanced"),
        Prop("warning_color", "color", default="#ff0000",
             label="Disconnect warning colour",
             help="the flashing AP of an automatic disconnect (APDISC with "
                  "APDISCSRC AUTO, empty or absent), held until "
                  "acknowledged",
             group="colour", tier="advanced"),
        Prop("background_color", "color", default="#000000",
             label="Background colour",
             help="fill colour of the strip behind the modes, at the "
                  "background opacity",
             group="colour", tier="advanced"),
        Prop("background_opacity", "number", default=0.75,
             label="Background opacity",
             help="how solid the strip's fill is, from 0 (clear, the "
                  "attitude display shows through) to 1 (solid); a value "
                  "outside that is held at the nearer end",
             group="colour", tier="advanced", unit="none"),
    ],
    preview={"lat": "HDG", "lat_arm": "GPS", "ap": "AP", "yd": "YD",
             "vert": "VS +500", "vert_arm": "ALT"},
))

# ANN1 (makerplane BACKLOG): a block of lamps, each bound to one FIX key by a
# Button-grammar condition, one of the key's own flags, or an enum-to-text map.
# Reads only. Red and amber light only from the key's own annunciate flag
# (Bill, 2026-11-22); a local condition asking for them draws at advisory.
def build_annunciator(screen, config, font_percent=None, font_family=None,
                      replace=None):
    opts = config.get("options", {}) or {}
    return instrument("Annunciator")(screen, font_family=font_family,
                                     font_percent=font_percent,
                                     tiles=opts.get("tiles") or [])


_register(InstrumentSpec(
    type="annunciator",
    label="Annunciator",
    category="text",
    builder=build_annunciator,
    builds_in_isolation=True,
    offscreen_renderable=True,
    properties=[
        # Structured option (a list of tile mappings); represented as a
        # single config value until the Prop model grows a list/object kind,
        # as checklist's `checklists`. The configurator edits it with the
        # Button's conditions editor (ANN2).
        Prop("tiles", "string", default=None, apply="setter:setTiles",
             label="Tiles",
             help="the lamps, in order. Each watches one FIX key and lights "
                  "on a condition, on one of the key's quality flags, or "
                  "shows a text per value; it has a label, on and off "
                  "text, a colour level and how long a change flashes. "
                  "Warning and caution levels light only from the key's "
                  "own annunciate flag, set by fix-gateway's limits",
             group="data", tier="basic",
             doc="Widgets-Text-and-Interactive#annunciator"),
        Prop("rows", "integer", default=1, minimum=1, maximum=12, step=1,
             label="Rows",
             help="how many rows the lamps are laid out in; the column "
                  "count follows from the number of lamps unless set",
             group="display", tier="basic", unit="none"),
        Prop("cols", "integer", default=0, minimum=0, maximum=12, step=1,
             label="Columns",
             help="columns of tiles; 0 = as many as the tiles need",
             group="display", tier="basic", unit="none"),
        Prop("gap_px", "integer", default=4, minimum=0, maximum=40, step=1,
             label="Tile gap (px)",
             help="space between the lamps and around the block; 0 butts "
                  "them together",
             group="display", tier="advanced", unit="px"),
        Prop("border_width", "integer", default=2, minimum=1, maximum=20,
             step=1, label="Tile outline (px)",
             help="tile outline thickness; doubled while a change flashes",
             group="display", tier="advanced", unit="px"),
        Prop("corner_radius", "integer", default=4, minimum=0, maximum=40,
             step=1, label="Corner radius (px)",
             help="how rounded each lamp's corners are; 0 draws square "
                  "lamps",
             group="display", tier="advanced", unit="px"),
        Prop("bg_color", "color", default="#000000",
             label="Background colour",
             help="fill colour of the block behind the lamps, at the "
                  "background opacity",
             token="surface.base",
             group="colour", tier="advanced"),
        Prop("bg_opacity", "integer", default=75, minimum=0, maximum=100,
             step=1, label="Background opacity (%)",
             help="how solid the block behind the lamps is: 100 is solid, "
                  "0 is clear, so the view behind shows between the lamps",
             group="colour", tier="advanced", unit="%"),
        Prop("status_color", "color", default="#00ff00",
             label="Status colour",
             help="text and outline colour of a lit lamp at level status, "
                  "for something on or normal",
             token="state.valid",
             group="colour", tier="advanced"),
        Prop("advisory_color", "color", default="#ffffff",
             label="Advisory colour",
             help="text and outline colour of a lit lamp at level "
                  "advisory, the default level",
             token="ink.primary",
             group="colour", tier="advanced"),
        Prop("info_color", "color", default="#00ffff",
             label="Info colour",
             help="text and outline colour of a lit lamp at level info",
             token="accent",
             group="colour", tier="advanced"),
        Prop("off_color", "color", default="#aaaaaa",
             label="Off colour",
             help="colour of a lamp that is off, drawn dim with its off text",
             token="ink.muted",
             group="colour", tier="advanced"),
        Prop("caution_color", "color", default="#ffaa00",
             label="Caution colour",
             help="colour of a lit lamp at level caution; only a lamp lit "
                  "by the key's annunciate flag can use it",
             token="state.caution",
             group="colour", tier="advanced"),
        Prop("warning_color", "color", default="#ff0000",
             label="Warning colour",
             help="colour of a lit lamp at level warning; only a lamp lit "
                  "by the key's annunciate flag can use it",
             token="state.warning",
             group="colour", tier="advanced"),
    ],
    preview={"tiles": [
        {"text": "GEAR DN", "level": "status"},
        {"text": "PITOT HT", "level": "advisory"},
        {"text": "FUEL PUMP", "level": "off"},
        {"text": "ALT2 ON", "level": "status"},
        {"text": "TRIM", "level": "caution"},
        {"text": "GPS", "level": "info"},
    ]},
))

# CAS3 (makerplane brief crew_alerting.md section 6): the crew alerting
# window and its compact marker. Both read the CAS2 list (fix-gateway
# database/cas.yaml) and write CASACK only, to acknowledge.
def build_cas_window(screen, config, font_percent=None, font_family=None,
                     replace=None):
    return instrument("CASWindow")(screen, font_family=font_family,
                                   font_percent=font_percent)


def build_cas_marker(screen, config, font_percent=None, font_family=None,
                     replace=None):
    return instrument("CASMarker")(screen, font_family=font_family,
                                   font_percent=font_percent)


def build_fuel_load(screen, config, font_percent=None, font_family=None,
                    replace=None):
    # font_percent is a multiplier on the tile's height-derived text sizes,
    # the reading build_cas_marker gives it.
    return instrument("FuelLoad")(screen, font_family=font_family,
                                  font_percent=font_percent)


_CAS_DBKEYS = ["CASMSG{}".format(n) for n in range(1, 13)] + [
    "CASCNT", "CASTOP", "CASSEQ", "CASACK"]


def _cas_props():
    return [
        Prop("warning_color", "color", default="#ff0000",
             label="Warning colour",
             help="warning lines (red; AC 25.1322-1 reserves it)",
             group="colour", tier="advanced"),
        Prop("caution_color", "color", default="#ffaa00",
             label="Caution colour",
             help="caution lines (amber; AC 25.1322-1 reserves it)",
             group="colour", tier="advanced"),
        Prop("advisory_color", "color", default="#ffffff",
             label="Advisory colour",
             help="colour of the advisory lines, the least urgent level; "
                  "white by default",
             group="colour", tier="advanced"),
        Prop("background_color", "color", default="#000000",
             label="Background colour",
             help="the fill behind the lines while any is shown",
             group="colour", tier="advanced"),
        Prop("background_opacity", "number", default=0.75,
             label="Background opacity",
             help="how solid the fill behind the lines is, from 0 (clear) "
                  "to 1 (solid); a value outside that is held at the "
                  "nearer end",
             group="colour", tier="advanced", unit="none"),
        Prop("status_path", "string", default="~/.makerplane/pyefis/status.json",
             label="Updater status file",
             help="the data updater's status file on the device, read so "
                  "the window can show CATALOG REFUSED; every alerting "
                  "window on a display reads the first one's file",
             group="data", tier="advanced"),
    ]


_register(InstrumentSpec(
    type="cas_window",
    label="CAS Window",
    category="system",
    builder=build_cas_window,
    builds_in_isolation=True,
    offscreen_renderable=True,
    dbkeys=_CAS_DBKEYS,
    properties=[
        Prop("lines", "integer", default=4, minimum=1, maximum=12, step=1,
             label="Lines",
             help="message lines the window holds; past that the last line "
                  "is +k, and a touch on it opens the full list",
             group="display", tier="basic", unit="none"),
    ] + _cas_props(),
    preview={"lines": ["3|0|APLINK|AP LINK LOST|", "2|0|NAVFAIL|NAV FAIL|",
                       "1|1|CASTEST|CAS TEST|"]},
))

_register(InstrumentSpec(
    type="cas_marker",
    label="CAS Marker",
    category="system",
    builder=build_cas_marker,
    builds_in_isolation=True,
    offscreen_renderable=True,
    dbkeys=_CAS_DBKEYS,
    properties=_cas_props(),
    preview={"level": "caution", "text": "CAUTION"},
))

# `fuel_load` (FUELC4, pyEfis#814, CAP-304): the fuel computer's load
# control. A tile showing FUELSTAT as words and the last FUELCMD answer; a
# touch opens a panel that writes one "<seq> VERB [gal] [@START]" line and
# shows FUELCMDACK and FUELMSG. Spec: docs/fuel_computer.md. The readouts are
# numeric_display gauges on FUELUSED, FUELREM and ENDUR.
_register(InstrumentSpec(
    type="fuel_load",
    label="Fuel Load",
    category="control",
    builder=build_fuel_load,
    builds_in_isolation=True,
    offscreen_renderable=True,
    dbkeys=["FUELCMD", "FUELCMDACK", "FUELMSG", "FUELSTAT"],
    properties=[
        Prop("start_default", "boolean", default=True,
             label="As of start, by default",
             help="the panel opens with AS OF START on, so FULL, TABS and SET "
                  "apply the load as of engine start (@START) and keep the "
                  "burn since; the gateway refuses it without a tach",
             group="behaviour", tier="basic"),
    ],
    preview={"status": "LOAD SET", "result": "DONE FULL 48.0"},
))

# The autopilot mode controller (AFC3, brief autopilot_control_head_plan.md
# sections 5.1-5.4). Presses write one APCMD line; every key is drawn from
# the state the autopilot source reports, never from the press.
_register(InstrumentSpec(
    type="autopilot_panel",
    label="Autopilot Panel",
    category="navigation",
    builder=build_autopilot_panel,
    builds_in_isolation=True,
    offscreen_renderable=True,
    dbkeys=["APCMD", "APENG", "FDENG", "YDENG", "APLAT",
            "APLATARM", "APVERT", "APVERTARM", "APALTCAP", "APCAPS", "APMSG",
            "HEADBUG", "VSSEL", "IASSEL", "ALTSEL", "HEAD", "VS", "IAS",
            "ALT"],
    properties=[
        Prop("layout", "enum", default="full", enum=["full", "compact"],
             label="Layout", apply="setter:setPanelLayout",
             help="full: three columns (lateral, centre, vertical), each "
                  "with its value boxes over its keys; compact: two rows, "
                  "the boxes over one row of keys, for small panels and "
                  "side strips",
             group="display", tier="basic", doc="Autopilot#layout"),
        Prop("buttons", "string", default=AUTOPILOT_DEFAULT_BUTTONS,
             label="Buttons",
             help="comma list of the keys shown, from APR, NAV, HDG, TRK, "
                  "AP, FD, YD, LVL, IAS, VNAV, VS, ALT; drop YD for an "
                  "airplane with no yaw damper. TRK is off by default. A key "
                  "the autopilot cannot fly is greyed, never hidden",
             group="display", tier="basic"),
        Prop("touch_edit", "boolean", default=True, label="Touch to edit",
             help="touch a value box (HDG, VS, IAS, ALT SEL) to give it the "
                  "knob: inner/outer steps, push to sync",
             group="controls", tier="advanced",
             doc="Autopilot#the-target-boxes"),
        Prop("active_color", "color", default="#00ff00",
             label="Active colour",
             help="indicator bar of an active mode, and the accent on the "
                  "active vertical mode's box",
             token="state.valid",
             group="colour", tier="advanced"),
        Prop("armed_color", "color", default="#ffffff",
             label="Armed colour",
             help="outline of an armed mode's indicator bar",
             token="ink.primary",
             group="colour", tier="advanced"),
        Prop("caution_color", "color", default="#ffaa00",
             label="Caution colour",
             help="a request not taken, and the no-autopilot-data message",
             token="state.caution",
             group="colour", tier="advanced"),
        Prop("key_color", "color", default="#101418", label="Key colour",
             help="face colour of every mode key except LVL",
             token="surface.raised",
             group="colour", tier="advanced"),
        Prop("level_color", "color", default="#1f5fbf", label="LVL colour",
             help="the LVL key's own face colour, so it can be found "
                  "without looking for its label",
             group="colour", tier="advanced"),
        Prop("text_color", "color", default="#ffffff", label="Text colour",
             help="colour of the key labels and the autopilot's message "
                  "line",
             token="ink.primary",
             group="colour", tier="advanced"),
        Prop("muted_color", "color", default="#aaaaaa",
             label="Unavailable colour",
             help="colour of greyed keys the autopilot cannot fly, and of "
                  "the value box labels",
             token="ink.muted",
             group="colour", tier="advanced"),
        Prop("line_color", "color", default="#ffffff", label="Line colour",
             help="colour of the borders round the mode keys and the "
                  "value boxes",
             token="line.border",
             group="colour", tier="advanced"),
        Prop("target_color", "color", default="#00ffff",
             label="Target colour",
             help="colour of the selected values in the boxes: heading, "
                  "vertical speed, airspeed and altitude",
             token="nav.reference",
             group="colour", tier="advanced"),
        Prop("bg_color", "color", default="#000000", label="Background",
             help="colour of the ground behind the keys and boxes; black "
                  "matches the rest of the panel",
             token="surface.base",
             group="colour", tier="advanced"),
        _encoder_order_prop(),
    ],
    encoder=EncoderSupport(selectable=True, editable=True, outer_ring=True),
    preview={"hdg": "270", "vs": "+500", "ias": "---", "altsel": "8500",
             "active": ["AP", "FD", "HDG", "VS"], "armed": ["ALT", "NAV"],
             "unavailable": ["VNAV"], "message": ""},
))

# One COM radio (TESS6c, pyEfis #750), the glass twin of the Tessera COM
# page. It reads the COM contract (fix-gateway database/com_radio.yaml) and
# writes only COMSTDFREQSETd (the knob) and COMCMDd (SWAP).
_register(InstrumentSpec(
    type="com_radio",
    label="COM Radio",
    category="navigation",
    builder=build_com_radio,
    builds_in_isolation=True,
    offscreen_renderable=True,
    dbkeys=["COMACTFREQ1", "COMACTNAME1", "COMSTDFREQ1", "COMSTDNAME1",
            "COMACTTX1", "COMACTRX1", "COMSTDRX1", "COMRXVOL1",
            "COMSQUELCH1", "COMSTDFREQSET1", "COMCMD1"],
    properties=[
        Prop("radio_id", "integer", default=1, minimum=1, maximum=9, step=1,
             label="Radio",
             help="which COM radio: 1 reads COMACTFREQ1, COMSTDFREQ1 and "
                  "the rest, and tunes through COMSTDFREQSET1 and COMCMD1",
             group="data", tier="basic", unit="none"),
        Prop("channel_spacing", "enum", default="auto",
             enum=["auto", "25", "8.33"], label="Channel spacing",
             help="the knob's inner step: 25 kHz, or 8.33 kHz through the "
                  "ICAO channel names; auto follows the panel's 8khz "
                  "preference (25 kHz while it is off), and 25 or 8.33 "
                  "overrides it for this radio",
             group="controls", tier="basic"),
        Prop("show_volume", "boolean", default=False, label="Show volume",
             help="a row under the frequencies with the radio's RX volume "
                  "(COMRXVOLd)",
             group="display", tier="advanced"),
        Prop("show_squelch", "boolean", default=False, label="Show squelch",
             help="adds the radio's squelch setting (COMSQUELCHd) to the "
                  "volume row",
             group="display", tier="advanced"),
        Prop("touch_edit", "boolean", default=True, label="Touch to tune",
             help="touch the standby frequency to give it the knob: outer "
                  "ring 1 MHz, inner one channel, push to flip-flop",
             group="controls", tier="advanced"),
        Prop("active_color", "color", default="#ffffff",
             label="Active colour",
             help="colour of the active frequency, the one the radio is "
                  "transmitting and receiving on",
             token="ink.primary",
             group="colour", tier="advanced"),
        Prop("standby_color", "color", default="#00ffff",
             label="Standby colour",
             help="colour of the standby frequency, the one the knob tunes "
                  "before a flip-flop",
             token="nav.reference",
             group="colour", tier="advanced"),
        Prop("lamp_color", "color", default="#00ff00", label="Lamp colour",
             help="a lit TX or RX lamp, and the outline of an unlit one",
             token="state.valid",
             group="colour", tier="advanced"),
        Prop("label_color", "color", default="#aaaaaa", label="Label colour",
             help="the COM and STBY labels, the names, and a lamp with no "
                  "fresh report",
             token="ink.muted",
             group="colour", tier="advanced"),
        Prop("caution_color", "color", default="#ffaa00",
             label="Caution colour",
             help="a frequency or name the radio reports as bad",
             token="state.caution",
             group="colour", tier="advanced"),
        Prop("warning_color", "color", default="#ff0000",
             label="Fail colour",
             help="the XXX that replaces a frequency with no fresh report",
             token="state.warning",
             group="colour", tier="advanced"),
        Prop("key_color", "color", default="#101418", label="Key colour",
             help="face colour of the flip-flop key that swaps active and "
                  "standby",
             token="surface.raised",
             group="colour", tier="advanced"),
        Prop("line_color", "color", default="#ffffff", label="Line colour",
             help="the flip-flop key and the standby box borders",
             token="line.border",
             group="colour", tier="advanced"),
        Prop("bg_color", "color", default="#000000", label="Background",
             help="colour of the ground behind the whole radio; black "
                  "matches the rest of the panel", token="surface.base",
             group="colour", tier="advanced"),
        _encoder_order_prop(),
    ],
    encoder=EncoderSupport(selectable=True, editable=True, outer_ring=True),
    preview={"active": "121.500", "active_name": "GUARD",
             "standby": "124.775", "standby_name": "SBA ATIS",
             "tx": False, "rx": True, "standby_rx": False,
             "volume": "6", "squelch": "2"},
))

# One NAV radio (NAVR3, pyEfis #763), the glass twin of the Tessera NAV
# page, in the module and the drawing of com_radio. It reads the NAVR1 keys
# (fix-gateway doc/nav_radio_keys.md) and writes only NAVnSTDFREQSET (the
# knob, 50 kHz on 108.00-117.95), NAVCMDn (SWAP) and the radio's course
# NAVnCRS (NAVCRS1), as the HSI's CRS edit does.
_register(InstrumentSpec(
    type="nav_radio",
    label="NAV Radio",
    category="navigation",
    builder=build_nav_radio,
    builds_in_isolation=True,
    offscreen_renderable=True,
    dbkeys=["NAV1FREQ", "NAV1STDFREQ", "NAV1ID", "NAV1TYPE", "NAV1CRS",
            "VOR1BRG", "NAV1STDFREQSET", "NAVCMD1"],
    properties=[
        Prop("radio_id", "integer", default=1, minimum=1, maximum=2, step=1,
             label="Radio",
             help="which NAV radio: 1 reads NAV1FREQ, NAV1STDFREQ, NAV1ID and "
                  "NAV1TYPE, tunes through NAV1STDFREQSET and NAVCMD1, and "
                  "sets the course NAV1CRS",
             group="data", tier="basic", unit="none"),
        Prop("touch_edit", "boolean", default=True, label="Touch to tune",
             help="touch the standby frequency to give it the knob: outer "
                  "ring 1 MHz, inner one 50 kHz channel, push to flip-flop. "
                  "Touch CRS to set the course: inner 1 deg, outer 10 deg, "
                  "push to the bearing to the station",
             group="controls", tier="advanced"),
        Prop("active_color", "color", default="#ffffff",
             label="Active colour",
             help="colour of the active frequency, the station the radio "
                  "is receiving",
             token="ink.primary",
             group="colour", tier="advanced"),
        Prop("standby_color", "color", default="#00ffff",
             label="Standby colour",
             help="colour of the standby frequency, the one the knob tunes "
                  "before a flip-flop",
             token="nav.reference",
             group="colour", tier="advanced"),
        Prop("tag_color", "color", default="#00ff00", label="Tag colour",
             help="the VOR or LOC tag of the tuned station and the course, "
                  "as the HSI's VOR/LOC source colour",
             token="state.valid",
             group="colour", tier="advanced"),
        Prop("label_color", "color", default="#aaaaaa", label="Label colour",
             help="the NAV, STBY and CRS labels, the station ident, a tag "
                  "with no fresh report and a course with none",
             token="ink.muted",
             group="colour", tier="advanced"),
        Prop("caution_color", "color", default="#ffaa00",
             label="Caution colour",
             help="a frequency, ident or tag the radio reports as bad",
             token="state.caution",
             group="colour", tier="advanced"),
        Prop("warning_color", "color", default="#ff0000",
             label="Fail colour",
             help="the XXX that replaces a frequency with no fresh report",
             token="state.warning",
             group="colour", tier="advanced"),
        Prop("key_color", "color", default="#101418", label="Key colour",
             help="face colour of the flip-flop key that swaps active and "
                  "standby",
             token="surface.raised",
             group="colour", tier="advanced"),
        Prop("line_color", "color", default="#ffffff", label="Line colour",
             help="the flip-flop key and the standby and course box borders",
             token="line.border",
             group="colour", tier="advanced"),
        Prop("bg_color", "color", default="#000000", label="Background",
             help="colour of the ground behind the whole radio; black "
                  "matches the rest of the panel", token="surface.base",
             group="colour", tier="advanced"),
        _encoder_order_prop(),
    ],
    encoder=EncoderSupport(selectable=True, editable=True, outer_ring=True),
    preview={"active": "114.90", "ident": "RZS", "type": "VOR",
             "standby": "110.30", "course": "090"},
))

# The transponder's control head (XPDR3, pyEfis #919), the glass twin of the
# Tessera XPDR page, beside com_radio and nav_radio. It reads the XPDR1 keys
# (fix-gateway doc/transponder_keys.md) and writes only XPDRCMD: CODE, VFR,
# MODE and IDENT. A code being entered is its own edit state, never a key.
_register(InstrumentSpec(
    type="xpdr",
    label="Transponder",
    category="navigation",
    builder=build_xpdr,
    builds_in_isolation=True,
    offscreen_renderable=True,
    dbkeys=["XPDRCODE", "XPDRMODE", "XPDRREPLY", "XPDRIDENT", "XPDRALT",
            "XPDRADSB", "XPDRFLTID", "XPDRSPECIAL", "XPDRCMD"],
    properties=[
        Prop("touch_edit", "boolean", default=True, label="Touch to enter",
             help="touch the code for a 0-7 keypad, which sends the code on "
                  "the fourth digit; the knob then edits it too: outer ring "
                  "picks a digit, inner changes it, push sends",
             group="controls", tier="advanced"),
        Prop("show_altitude", "boolean", default=True,
             label="Show altitude",
             help="the pressure altitude the transponder reports (XPDRALT), "
                  "labelled PA; blank while it reports none, never the "
                  "air data altitude",
             group="display", tier="basic"),
        Prop("show_adsb", "boolean", default=True, label="Show ADS-B",
             help="the ADS-B Out lamp (XPDRADSB), dashed while the "
                  "transponder reports no ADS-B state",
             group="display", tier="basic"),
        Prop("show_flight_id", "boolean", default=True,
             label="Show flight ID",
             help="the flight ID the transponder reports (XPDRFLTID)",
             group="display", tier="basic"),
        Prop("active_color", "color", default="#ffffff",
             label="Code colour",
             help="colour of the squawk code and mode the transponder "
                  "reports",
             token="ink.primary",
             group="colour", tier="advanced"),
        Prop("edit_color", "color", default="#00ffff", label="Edit colour",
             help="a code being entered, and a sent code until the "
                  "transponder reports it",
             token="nav.reference",
             group="colour", tier="advanced"),
        Prop("lamp_color", "color", default="#00ff00", label="Lamp colour",
             help="a lit REPLY or ADS-B lamp, a lit IDENT or mode key, and "
                  "the outline of an unlit lamp",
             token="state.valid",
             group="colour", tier="advanced"),
        Prop("label_color", "color", default="#aaaaaa", label="Label colour",
             help="the XPDR label, altitude and flight ID, and a lamp or key "
                  "with no fresh report",
             token="ink.muted",
             group="colour", tier="advanced"),
        Prop("caution_color", "color", default="#ffaa00",
             label="Caution colour",
             help="a value the transponder reports as bad, and code 7777 "
                  "with RESERVED",
             token="state.caution",
             group="colour", tier="advanced"),
        Prop("warning_color", "color", default="#ff0000",
             label="Warning colour",
             help="the XXXX that replaces a code with no fresh report, and "
                  "an emergency code (7500, 7600, 7700) with its word",
             token="state.warning",
             group="colour", tier="advanced"),
        Prop("key_color", "color", default="#101418", label="Key colour",
             help="face colour of the mode, IDENT and VFR keys",
             token="surface.raised",
             group="colour", tier="advanced"),
        Prop("line_color", "color", default="#ffffff", label="Line colour",
             help="colour of the key borders and the code box border",
             token="line.border",
             group="colour", tier="advanced"),
        Prop("bg_color", "color", default="#000000", label="Background",
             help="colour of the ground behind the whole transponder; "
                  "black matches the rest of the panel",
             token="surface.base",
             group="colour", tier="advanced"),
        _encoder_order_prop(),
    ],
    encoder=EncoderSupport(selectable=True, editable=True, outer_ring=True),
    preview={"code": "1200", "mode": "ALT", "reply": True, "ident": False,
             "altitude": "4500", "adsb": True, "flight_id": "N827MP",
             "special": ""},
))

# The audio panel (AUD4, pyEfis #931), the glass twin of the Tessera AUDIO
# page: a second control head. It reads the AUD0 key block (fix-gateway
# database/audio_panel.yaml) for the seat it shows and writes only AUDCMD.
_register(InstrumentSpec(
    type="audio_panel",
    label="Audio Panel",
    category="control",
    builder=build_audio_panel,
    builds_in_isolation=True,
    offscreen_renderable=True,
    dbkeys=["AUD1MIC", "AUD1COM1", "AUD1COM2", "AUD1NAV1", "AUD1NAV2",
            "AUD1ADF1", "AUD1MKR", "AUD1ALRT", "AUD1ISO", "AUD1AUX",
            "AUD1VOL", "AUD1ALRTV", "AUD1AUXV", "AUDMODE", "AUDSQL",
            "AUDPATH", "AUDCMD"],
    properties=[
        Prop("station", "integer", default=1, minimum=1, maximum=8, step=1,
             label="Seat",
             help="the headset station shown at start: 1 the pilot, 2 the "
                  "copilot, 3 to 8 the passengers. SEAT steps through the "
                  "stations the installation has; a seat it lacks shows its "
                  "last",
             group="data", tier="basic", unit="none"),
        Prop("text_color", "color", default="#ffffff", label="Text colour",
             help="colour of the key names, the levels, and the DIGITAL or "
                  "SIM audio path",
             token="ink.primary",
             group="colour", tier="advanced"),
        Prop("label_color", "color", default="#aaaaaa", label="Label colour",
             help="captions, NONE, and a key with no data or no press",
             token="ink.muted",
             group="colour", tier="advanced"),
        Prop("lamp_color", "color", default="#00ff00", label="Lamp colour",
             help="a lit key: the seat hears it, or it is selected",
             token="state.valid",
             group="colour", tier="advanced"),
        Prop("mode_color", "color", default="#4d8dff", label="Mode colour",
             help="the intercom mode shown on MODE (ISO, CREW or ALL), as "
                  "the Tessera page's",
             group="colour", tier="advanced"),
        Prop("caution_color", "color", default="#ffaa00",
             label="Caution colour",
             help="AUDIO PATH ANALOG, UNKNOWN, PENDING or NO DATA, and a "
                  "level the gateway flags bad",
             token="state.caution",
             group="colour", tier="advanced"),
        Prop("key_color", "color", default="#101418", label="Key colour",
             help="face colour of every key on the audio panel",
             token="surface.raised",
             group="colour", tier="advanced"),
        Prop("line_color", "color", default="#ffffff", label="Line colour",
             help="colour of the border round each key that takes a press; "
                  "a key that only shows a state has none",
             token="line.border",
             group="colour", tier="advanced"),
        Prop("bg_color", "color", default="#000000", label="Background",
             help="ground behind the keys, and the text on a lit key",
             token="surface.base",
             group="colour", tier="advanced"),
    ],
    preview={"stations": 4, "mode": "ALL", "mic": 1,
             "com1": True, "com2": True, "nav1": False, "nav2": False,
             "adf": False, "mkr": True, "iso": False, "alerts": True,
             "aux": False, "path": "SIM", "volume": -12, "alert_level": 10,
             "squelch": 3, "aux_level": -12},
))

_register(InstrumentSpec(
    type="data_status",
    label="Data Status",
    category="system",
    builder=build_data_status,
    builds_in_isolation=False,
    # The data-management boot screen is built-in (gui forces it on boot); it is
    # not a user-placed instrument, so hide it from the configurator palette.
    hidden=True,
    # The builder also accepts optional status_path / continue_screen /
    # update_command / data_config_path; left out of the panel (they default sensibly) until there
    # is a reason to expose host-path plumbing in the editor.
))

_register(InstrumentSpec(
    type="about",
    label="About / System",
    category="system",
    builder=build_about,
    builds_in_isolation=False,
    # Built-in like data_status (gui injects the bundled About screen), so it
    # is not a user-placed instrument.
    hidden=True,
    properties=[
        Prop("back_screen", "string", default="DataStatus",
             label="Back screen",
             help="the screen the Back key returns to, by its name in the "
                  "panel; the data status screen unless set",
             group="behaviour", tier="basic"),
    ],
))

_register(InstrumentSpec(
    type="data_annunciation",
    label="Data Annunciation",
    category="system",
    builder=build_data_annunciation,
    builds_in_isolation=False,
    # Optional status_path / target_screen handled by the builder; not exposed.
))

_register(InstrumentSpec(
    type="virtual_vfr",
    label="Virtual VFR / Synthetic Vision",
    category="attitude",
    builder=build_virtual_vfr,
    # The attitude keys plus the position keys the SVS camera reads. COURSE
    # went with the legacy CIFP overlay (VVFR1, AER-5417), its only reader.
    dbkeys=["PITCH", "LAT", "LONG", "TALT", "ROLL", "ALAT", "TAS"],
    svs_capable=True,
    offscreen_renderable=False,   # QOpenGLWidget SVS terrain; hangs offscreen
    builds_in_isolation=False,    # GL widget needs a real screen
    # Not keep_aspect: the SVS view fills its box (a wide PFD background),
    # unlike the square attitude dial.
    properties=[
        Prop("aircraft_symbol", "enum", default="classic",
             enum=["classic", "garmin", "brackets", "none"],
             label="Aircraft symbol",
             help="the fixed symbol pitch and bank are read against: "
                  "classic = split wing bars and a centre dot; garmin = "
                  "two-tone wings sloping down and out from the centre, "
                  "with short bars on the horizon; brackets "
                  "= two L-shaped brackets; none = no symbol, for a view "
                  "used only as a background",
             group="display", tier="basic"),
        Prop("symbol_color", "color", default="#ffff00", label="Symbol colour",
             help="colour of the fixed aircraft reference symbol in the "
                  "middle of the display",
             token="nav.ownship", group="colour", tier="advanced"),
        Prop("symbol_scale", "number", default=1.0, minimum=0.3, maximum=3.0,
             step=0.05, label="Symbol scale",
             help="makes the aircraft reference symbol larger or smaller, "
                  "wingspan and proportions together (1 = standard)",
             group="display", tier="advanced", unit="none"),
        # SVS-only: raise the level-flight horizon so the ground area expands
        # (more room for instruments like the HSI in the lower third). The whole
        # attitude reference -- horizon, ladder, symbol, terrain -- shifts up
        # together, so level flight still reads correctly. 50 = centred default,
        # which leaves the plain Attitude Indicator unchanged.
        Prop("horizon_position", "integer", default=50, minimum=40, maximum=80,
             step=1, label="Horizon position (% up)",
             help="how far up the screen the horizon sits in level flight, "
                  "in percent from the bottom: 50 = centred, about 67 = "
                  "two-thirds up, which leaves more ground below for an "
                  "HSI. Everything on the display moves up together",
             group="display", tier="basic", unit="%"),
        # Editor preview only: the device renders real SVS terrain; this picks
        # which stylised backdrop the configurator twin shows for layout.
        Prop("preview_scene", "enum", default="mountains",
             enum=["mountains", "approach", "final"],
             label="Preview scene (editor)", apply="special",
             help="which sample terrain the editor shows behind the "
                  "instrument while you lay out the panel. The device "
                  "always draws the real terrain",
             group="display", tier="advanced"),
        Prop("show_fpm", "boolean", default=True, label="Flight-path marker",
             help="a circle with wings where the aircraft is actually "
                  "going, from GPS track and groundspeed and vertical "
                  "speed; needs VS, GS, TRACK and HEAD",
             group="display", tier="basic",
             doc="Attitude-and-Synthetic-Vision#flight-path-marker"),
        *_ai_overlay_props(SVS_PITCH_DEGREES_SHOWN),
        *_svs_props(),
        _encoder_order_prop(),
    ],
    encoder=EncoderSupport(selectable=True, editable=True),
))

_register(InstrumentSpec(
    type="heading_display",
    label="Heading Display",
    category="navigation",
    builder=(lambda screen, config, font_percent=None, font_family=None,
             replace=None: instrument("HeadingDisplay")(screen, font_family=font_family)),
    dbkeys=["HEAD"],
    # Deprecated in favour of the Value Text widget (a HEAD-bound value with a
    # "HDG" prefix, colour and box). Hidden from the palette but kept in the
    # schema so panels that already place it still load and render.
    hidden=True,
    properties=[
        # Default fg is ink.primary (#ffffff), the colour of every other primary
        # readout and of the value_text that replaces this widget (style
        # contract S2). It was light grey (#aaaaaa) on ink.muted, a role for
        # inactive text, while the shipped SVS include already overrode it to
        # white. font_size is intentionally NOT exposed: the widget
        # recomputes it from the box size on resize (fit_to_mask), so it was a
        # no-op option. Use the common font_percent to scale instead.
        Prop("fg_color", "color", default="#ffffff", label="Foreground",
             help="colour of the heading digits and the degree sign in "
                  "the box",
             token="ink.primary",
             group="colour", tier="advanced"),
        Prop("bg_color", "color", default="#000000", label="Background",
             help="fill colour of the box behind the heading, at the "
                  "background opacity",
             token="surface.base",
             group="colour", tier="advanced"),
        _bg_opacity_prop(),
    ],
))

_register(InstrumentSpec(
    type="tab_section",
    label="Tab Section",
    category="container",
    builder=build_tab_section,
    properties=[
        Prop("default_tab", "integer", default=0, minimum=0,
             label="Default tab",
             help="which tab shows when the screen opens, counting from 0 "
                  "for the first; it always opens there, not on the tab last "
                  "used. A number past the last tab opens the first",
             maximum=20,
             group="behaviour", tier="basic", unit="none"),
        Prop("tab_position", "enum", default="top",
             enum=["top", "bottom", "left", "right"], label="Tab bar edge",
             help="which edge of the container the tab bar sits on; "
                  "left/right also rotate the tab labels",
             group="display", tier="advanced"),
        # Unset (None) means no override -- the tab bar reads the inherited
        # central-palette legibility floor (screenbuilder.py Screen.__init__)
        # instead. Consistent with how HSI/tapes expose fg_color/bg_color,
        # except those always carry a concrete default; here None lets a
        # panel differ from the floor only when it chooses to.
        Prop("fg_color", "color", default=None, label="Tab bar foreground",
             help="tab label colour; unset inherits the screen's legible "
                  "default",
             group="colour", tier="advanced"),
        Prop("bg_color", "color", default=None, label="Tab bar background",
             help="tab bar fill colour; unset inherits the screen's "
                  "legible default",
             group="colour", tier="advanced"),
    ],
    containers=[
        ContainerSlot(
            name="tabs", label="Tabs",
            help="ordered list of {label, layout, instruments} tab pages; "
                 "each tab is built as its own nested screen (same "
                 "layout+instruments shape as a top-level screen) laid out "
                 "against this container's own box, not the screen's"),
    ],
    # Building real nested content recurses create_instrument() through a
    # full nested Screen (FIX subscriptions, config_path, preferences) --
    # needs the real enclosing screen, like weston/button's external config:
    # path. See instrument_spec.py's builds_in_isolation docstring.
    builds_in_isolation=False,
))


# Fold the registry back into the legacy lookup tables so existing consumers
# keep working AND migrated instruments are sourced from the registry (the
# single source of truth). As instruments migrate, these literal dicts shrink;
# once everything is migrated they can be removed entirely.
for _t, _spec in REGISTRY.items():
    if _spec.builder is not None:
        INSTRUMENT_FACTORIES[_t] = _spec.builder
    if _spec.dbkeys:
        INSTRUMENT_DEFAULTS[_t] = list(_spec.dbkeys)


# Described types (INS9): ``user.*`` instruments loaded at startup from the
# config directory's description files by pyefis.instruments.described.loader.
# They join the registry under their own namespace only, so they can never
# replace a shipped type.
USER_PREFIX = "user."


def register_described(spec: InstrumentSpec) -> InstrumentSpec:
    if not spec.type.startswith(USER_PREFIX):
        raise ValueError(f"a described type is named user.*, not {spec.type!r}")
    REGISTRY[spec.type] = spec
    INSTRUMENT_FACTORIES[spec.type] = spec.builder
    if spec.dbkeys:
        INSTRUMENT_DEFAULTS[spec.type] = list(spec.dbkeys)
    return spec


def unregister_described():
    """Drop every described type (tests, and a reload)."""
    for table in (REGISTRY, INSTRUMENT_FACTORIES, INSTRUMENT_DEFAULTS):
        for t in [t for t in table if t.startswith(USER_PREFIX)]:
            del table[t]


def create_instrument(
    screen, config, font_percent=None, font_family=None, replace=None
):
    factory = INSTRUMENT_FACTORIES.get(config["type"])
    if factory is None and str(config["type"]).startswith(USER_PREFIX):
        # A screen names a described type no description file provides: the
        # placeholder, not a screen that fails to build.
        log.error("instrument type '%s': no description file provides it; "
                  "showing INVALID INSTRUMENT", config["type"])
        return instrument("InvalidInstrument")(screen, config["type"], "")
    if factory is None:
        raise ValueError(f"Unknown instrument type '{config['type']}'")
    return factory(
        screen,
        config,
        font_percent=font_percent,
        font_family=font_family,
        replace=replace,
    )


def get_instrument_defaults(instrument_type):
    return INSTRUMENT_DEFAULTS.get(instrument_type)


def get_instrument_default_options(instrument_type):
    return INSTRUMENT_DEFAULT_OPTIONS.get(instrument_type, False)
