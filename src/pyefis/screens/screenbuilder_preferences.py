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

import functools
import importlib.resources
import logging
import re

import yaml

from pyefis.screens import color_tokens

log = logging.getLogger(__name__)

# The font every instrument draws in when its config names none: the screen
# builder passes it to every factory, so a widget's own constructor default is
# never reached on this path. The editor schema states it as
# common_options.font_family (pyefis.editor.schema).
DEFAULT_FONT_FAMILY = "DejaVu Sans Condensed"


def normalize_font_percent(value):
    """Font height as a fraction of the widget height. Accept a whole-number
    percent (40 = 40% of height) as well as the legacy decimal fraction (0.40):
    a value > 1 is read as a percent and scaled; <= 1 is already a fraction."""
    if value is None:
        return None
    value = float(value)
    return value / 100.0 if value > 1.0 else value


@functools.lru_cache(maxsize=None)
def _shipped_gauges():
    """The `gauges:` slots of the preferences.yaml this version ships. An
    edited preferences.yaml is kept on upgrade (the new one lands beside it as
    .dist), so it lacks any slot added since it was edited."""
    try:
        text = (importlib.resources.files("pyefis") / "config"
                / "preferences.yaml").read_text()
        return (yaml.safe_load(text) or {}).get("gauges") or {}
    except (OSError, yaml.YAMLError) as e:
        log.warning("cannot read the shipped preferences.yaml: %s", e)
        return {}


@functools.lru_cache(maxsize=None)
def _warn_missing_slot(name, shipped):
    if shipped:
        log.warning("preferences.yaml has no gauges slot %s (it is older or "
                    "edited); using the shipped %s. Copy it from "
                    "preferences.yaml.dist to change it.", name, name)
    else:
        log.warning("an instrument names preferences slot %s, which neither "
                    "preferences.yaml nor the shipped copy defines; its "
                    "slot settings are not applied.", name)


def _gauge_slot(name, preferences):
    """The `gauges:` slot an instrument names: the install's own, else the
    shipped one (pyEfis#867), else empty. A missing slot is logged once."""
    gauges = preferences.get("gauges") or {}
    if name in gauges:
        return gauges[name] or dict()
    shipped = _shipped_gauges()
    _warn_missing_slot(name, name in shipped)
    return shipped.get(name) or dict()


def apply_preferences(config, preferences):
    if "preferences" in config:
        specific_pref = _gauge_slot(config["preferences"], preferences)

        preference_name = re.sub("[^A-Za-z]", "", config["preferences"])
        for style in preferences["style"]:
            if not preferences["style"][style]:
                continue
            if preference_name in preferences["styles"]:
                if style in preferences["styles"][preference_name]:
                    pref = preferences["styles"][preference_name][style]
                    if pref is not None:
                        config["options"] = config.get("options", dict()) | pref

        config["options"] = config.get("options", dict()) | specific_pref

        if "styles" in specific_pref:
            for style in preferences["style"]:
                if not preferences["style"][style]:
                    continue
                pref = specific_pref["styles"].get(style, None)
                if pref is not None:
                    config["options"] = config.get("options", dict()) | pref

    # A generated cylinder bar's own key and name, over its template's block
    # (screenbuilder_cylinders).
    if "cylinder" in config:
        config["options"] = config.get("options", dict()) | config["cylinder"]

    # Colour tokens resolve LAST, on whatever value the cascade picked, so an
    # override can itself be a token (style contract section 7).
    from pyefis.screens import screenbuilder_factory
    color_tokens.apply_theme_colors(
        config, preferences,
        color_tokens.prop_tokens(
            screenbuilder_factory.REGISTRY.get(config.get("type"))))

    font_percent = None
    font_family = DEFAULT_FONT_FAMILY
    if "options" in config:
        if "font_percent" in config["options"]:
            font_percent = normalize_font_percent(
                config["options"]["font_percent"])
        if "font_family" in config["options"]:
            font_family = config["options"]["font_family"]

    return font_percent, font_family
