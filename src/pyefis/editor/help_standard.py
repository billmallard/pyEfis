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

"""The option help standard, as rules a machine can check (DSC1).

Every editor option is a :class:`~pyefis.screens.instrument_spec.Prop`, and
its ``help`` is the tooltip a panel designer reads. The standard
(docs/instrument_spec.md, "The help standard") asks a help to say what
changes on the screen and when you would change it, to give the unit and the
range, to name no file path, backlog id or code name, and not to restate the
label. The first two need a reader; the rest are checked here, together with
the presentation fields an option must carry:

  * ``no_group`` / ``no_tier``  -- ``Prop.group`` / ``Prop.tier`` unset;
  * ``help_missing``            -- no help at all;
  * ``help_short``              -- under :data:`MIN_HELP_CHARS` characters;
  * ``help_restates_label``     -- the help is the label, or barely more;
  * ``help_names_path``         -- a file path or file name;
  * ``help_names_backlog_id``   -- a board, issue or PR id (``AER-1234``,
                                   ``#97``, ``PR 97``);
  * ``help_names_code``         -- a class, function or option identifier
                                   (``SVSRenderer``, ``show_tas``, backticks),
                                   other than a unit, the product name or one
                                   of the instrument's own enum values;
  * ``number_no_unit``          -- a number or integer with no ``Prop.unit``;
  * ``number_no_range``         -- a number or integer without both a
                                   minimum and a maximum.

``tests/editor/test_help_standard.py`` holds the registry to a baseline
(``tests/editor/help_standard_baseline.json``) of today's failures: a failure
not in the baseline fails the test, and so does a baseline entry that now
passes, so the baseline can only shrink. After fixing options, rewrite it:

    python -m pyefis.editor.help_standard --write-baseline
"""

import argparse
import json
import re
from pathlib import Path

RULES = (
    "no_group", "no_tier",
    "help_missing", "help_short", "help_restates_label",
    "help_names_path", "help_names_backlog_id", "help_names_code",
    "number_no_unit", "number_no_range",
)

MIN_HELP_CHARS = 40

BASELINE = (Path(__file__).resolve().parents[3]
            / "tests" / "editor" / "help_standard_baseline.json")

_PATH = re.compile(
    r"(?:\b(?:src|tests|docs|tools|config|screens)/)"
    r"|(?:\b[\w-]+\.(?:py|ya?ml|json|md|js|mjs|ts|html|sqlite|csv|hgt)\b)")

# A board, issue or PR id: AER-1234, #97, PR 97. A backlog id (MAPNM1,
# FPLX6) has the same shape as a FIX key name (COMCMD1, TRIMIND1) -- MAPNM1 is
# both -- and a help may rightly name the keys an option reads, so that form is
# left to the reader.
_BACKLOG = re.compile(r"\b(?:AER-\d+|PR\s*#?\d+)\b|#\d+\b")

# A code name: CamelCase with an inner capital after a lower-case letter
# (SVSRenderer, QPainter, paintEvent), a snake_case identifier (show_tas,
# _draw_runways), a call (foo()), or anything in backticks.
_CODE = re.compile(
    r"`[^`]+`"
    r"|\b\w*[a-z][A-Z]\w*\b"
    r"|\b_?[a-z][a-z0-9]*_[a-z0-9_]+\b"
    r"|\b\w+\(\)")

# Words of that shape a pilot reads every day: units and the product.
_NOT_CODE = frozenset({"kHz", "MHz", "inHg", "dBZ", "hPa", "mBar", "pyEfis"})


def _norm(text):
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _restates_label(help_text, label):
    h, lab = _norm(help_text), _norm(label)
    if not lab:
        return False
    return h == lab or (h.startswith(lab) and len(h) - len(lab) < 15)


def _names_code(text, allowed):
    return any(m.group(0) not in allowed for m in _CODE.finditer(text))


def _enum_values(spec):
    """The values the editor offers in *spec*'s enum options. A help may name
    one (``cross_pointer``): the user picks it by that name."""
    if spec is None:
        return set()
    return {str(v) for p in spec.properties for v in (p.enum or [])}


def check_prop(p, spec=None):
    """The rules *p* (a ``Prop``) fails, in :data:`RULES` order. *spec* is
    the instrument it belongs to, whose enum values a help may name."""
    failed = set()
    if not p.group:
        failed.add("no_group")
    if not p.tier:
        failed.add("no_tier")
    text = (p.help or "").strip()
    if not text:
        failed.add("help_missing")
    else:
        if len(text) < MIN_HELP_CHARS:
            failed.add("help_short")
        if _restates_label(text, p.label):
            failed.add("help_restates_label")
        if _PATH.search(text):
            failed.add("help_names_path")
        if _BACKLOG.search(text):
            failed.add("help_names_backlog_id")
        if _names_code(text, _NOT_CODE | _enum_values(spec)):
            failed.add("help_names_code")
    if p.kind in ("number", "integer"):
        if not p.unit:
            failed.add("number_no_unit")
        if p.minimum is None or p.maximum is None:
            failed.add("number_no_range")
    return [r for r in RULES if r in failed]


def audit(registry):
    """``{"type.option": [rules failed]}`` over every record in *registry*,
    sorted, leaving out options that pass."""
    out = {}
    for t in sorted(registry):
        spec = registry[t]
        for p in sorted(spec.properties, key=lambda p: p.name):
            rules = check_prop(p, spec)
            if rules:
                out[f"{t}.{p.name}"] = rules
    return out


def _pairs(report):
    return {(*key.split(".", 1), r) for key, rules in report.items()
            for r in rules}


def dumps(report):
    """The baseline file's text: one option per line, so a diff names the
    options a change fixed."""
    lines = [f" {json.dumps(k)}: {json.dumps(v)}" for k, v in report.items()]
    return "{\n" + ",\n".join(lines) + "\n}\n"


def compare(report, baseline):
    """``(new, fixed)``: sorted ``(type, option, rule)`` failures not in the
    baseline, and baseline entries that no longer fail."""
    now, then = _pairs(report), _pairs(baseline)
    return sorted(now - then), sorted(then - now)


def load_baseline(path=BASELINE):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def counts(report):
    """``{rule: options failing it}``, every rule listed."""
    c = {r: 0 for r in RULES}
    for _t, _n, r in _pairs(report):
        c[r] += 1
    return c


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Check every editor option against the help standard.")
    parser.add_argument(
        "--write-baseline", action="store_true",
        help=f"rewrite {BASELINE.name} with today's failures")
    args = parser.parse_args(argv)

    from pyefis.screens.screenbuilder_factory import REGISTRY
    report = audit(REGISTRY)
    total = sum(len(s.properties) for s in REGISTRY.values())
    for rule, n in counts(report).items():
        print(f"{rule:24} {n:4} of {total}")
    if args.write_baseline:
        with open(BASELINE, "w", encoding="utf-8") as fh:
            fh.write(dumps(report))
        print(f"wrote {BASELINE}")
        return 0
    new, fixed = compare(report, load_baseline())
    for t, n, r in new:
        print(f"NEW   {t}.{n}: {r}")
    for t, n, r in fixed:
        print(f"FIXED {t}.{n}: {r} (rewrite the baseline)")
    return 1 if new or fixed else 0


if __name__ == "__main__":
    raise SystemExit(main())
