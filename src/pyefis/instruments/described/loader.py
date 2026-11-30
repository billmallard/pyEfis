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

"""Load ``user.*`` instrument descriptions and register them (INS9).

At startup ``instrument_table.load_descriptions`` hands this module the
config directory's ``instruments/`` folder when it holds any ``*.yaml``. Each
file is validated (``pyefis.editor.instrument_description``); a valid one
becomes an ``InstrumentSpec`` whose builder is the interpreter, a refused one
an ``InvalidInstrument`` placeholder under the same type, with every refusal
logged by rule id. A file is never applied in part.
"""

import logging
from pathlib import Path

from pyefis.editor import instrument_description as idesc
from pyefis.screens import screenbuilder_factory as factory
from pyefis.screens.instrument_spec import InstrumentSpec, Prop

log = logging.getLogger(__name__)

USER_PREFIX = "user."


def _builder(doc):
    def build(screen, config, font_percent=None, font_family=None,
              replace=None):
        from pyefis.instruments.described.widget import DescribedInstrument
        return DescribedInstrument(screen, doc, (config or {}).get("options"),
                                   font_family=font_family,
                                   theme=_theme(screen))
    return build


def _invalid_builder(type_name, rule):
    def build(screen, config, font_percent=None, font_family=None,
              replace=None):
        from pyefis.instruments.described.widget import InvalidInstrument
        return InvalidInstrument(screen, type_name, rule)
    return build


def _theme(screen):
    from pyefis.screens import color_tokens
    try:
        return color_tokens.theme_colors(screen.parent.preferences)
    except AttributeError:
        return {}


def spec_for(doc, source=""):
    """The registry record for one valid description: its options are the
    properties panel, its fixkey defaults the instrument's default keys."""
    props = []
    for o in doc.get("options") or []:
        props.append(Prop(o["name"], o["kind"], default=o.get("default"),
                          label=o.get("label", ""), token=o.get("token", ""),
                          help=f"from {source}" if source else ""))
    return InstrumentSpec(
        type=doc["type"], label=doc["label"],
        category=doc.get("category", "user"), builder=_builder(doc),
        dbkeys=[o["default"] for o in doc.get("options") or []
                if o["kind"] == "fixkey"],
        properties=props, preview={"described": True})


def invalid_spec(type_name, rule):
    return InstrumentSpec(type=type_name, label=type_name, category="user",
                          builder=_invalid_builder(type_name, rule),
                          hidden=True)


def _declared_type(doc, path):
    """The type a file registers under: its own ``user.*`` type when it names
    one, else ``user.<file stem>``. A refused file never takes a shipped name."""
    t = doc.get("type") if isinstance(doc, dict) else None
    if isinstance(t, str) and t.startswith(USER_PREFIX):
        return t
    return USER_PREFIX + path.stem.lower()


def load_dir(directory, shipped=None):
    """Validate every ``*.yaml`` in ``directory``, sorted by name. Returns
    ``{type: (spec, refusals, path)}``; nothing is registered."""
    if shipped is None:
        shipped = frozenset(t for t in factory.REGISTRY
                            if not t.startswith(USER_PREFIX))
    out = {}
    for path in sorted(Path(directory).glob("*.yaml")):
        try:
            raw = path.read_bytes()
        except OSError as exc:
            log.error("instrument description %s: cannot read (%s)", path, exc)
            continue
        doc, refusals = idesc.parse(raw)
        if doc is not None:
            refusals = refusals + idesc.validate(doc, shipped_types=shipped)
        type_name = _declared_type(doc, path)
        if type_name in out:
            log.error("instrument description %s: type %s is also declared "
                      "by %s; both are refused", path, type_name,
                      out[type_name][2])
            refusals = refusals or [idesc.Refusal(
                "S1", "type", f"{type_name} is declared by two files")]
            out[type_name] = (invalid_spec(type_name, "S1"), refusals, path)
            continue
        for r in refusals:
            log.error("instrument description %s: REFUSED %s", path, r)
        if refusals:
            out[type_name] = (invalid_spec(type_name, refusals[0].rule),
                              refusals, path)
        else:
            log.info("instrument description %s: registered %s", path,
                     type_name)
            out[type_name] = (spec_for(doc, path.name), [], path)
    return out


def register_dir(directory):
    """Load ``directory`` and register each type. Returns the type names."""
    loaded = load_dir(directory)
    for type_name, (spec, _refusals, _path) in loaded.items():
        factory.register_described(spec)
    return sorted(loaded)
