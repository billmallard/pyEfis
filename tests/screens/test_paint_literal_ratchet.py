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

"""The colour-literal ratchet (DSN1, design debt D3 and D4).

Per file, the count of ``QColor(`` and of ``#rrggbb`` under
``src/pyefis/instruments``, and of ``setStyleSheet(`` under ``src/pyefis``,
may not rise above the baseline, and a file the baseline does not list may not
have any. Comments and docstrings do not count. A file whose count falls must
lower its baseline in the same change, so the baseline only shrinks:

    python tests/screens/test_paint_literal_ratchet.py --write-baseline

A new colour belongs in a token (``pyefis.screens.color_tokens``) or a
widget's colour option, not in paint code.
"""

import io
import json
import re
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "pyefis"
BASELINE = Path(__file__).with_name("paint_literal_baseline.json")

# name -> (tree it is counted under, pattern). The patterns are the design
# register's (briefs/design_audit.md, D3 and D4), counted by occurrence.
RULES = {
    "QColor(": (SRC / "instruments", re.compile(r"QColor\(")),
    "#rrggbb": (SRC / "instruments", re.compile(r"#[0-9a-fA-F]{6}\b")),
    "setStyleSheet(": (SRC, re.compile(r"setStyleSheet\(")),
}

_SKIP = {tokenize.NL, tokenize.COMMENT, tokenize.ENCODING}
_STATEMENT_START = {None, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT}


def _strip(source):
    """The source with comments and docstrings blanked to spaces.

    A docstring is any statement that is only a string literal (an implicit
    concatenation included); line structure is kept.
    """
    lines = source.splitlines(keepends=True)
    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    blank = [t for t in tokens if t.type == tokenize.COMMENT]
    prev = None
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.type in _SKIP:
            i += 1
            continue
        if tok.type == tokenize.STRING and prev in _STATEMENT_START:
            j = i
            run = []
            while j < len(tokens) and tokens[j].type in _SKIP | {tokenize.STRING}:
                if tokens[j].type == tokenize.STRING:
                    run.append(tokens[j])
                j += 1
            if j == len(tokens) or tokens[j].type in (tokenize.NEWLINE,
                                                      tokenize.ENDMARKER):
                blank.extend(run)
        prev = tok.type
        i += 1
    for tok in blank:
        (r0, c0), (r1, c1) = tok.start, tok.end
        for r in range(r0, r1 + 1):
            line = lines[r - 1]
            a = c0 if r == r0 else 0
            b = c1 if r == r1 else len(line.rstrip("\r\n"))
            lines[r - 1] = line[:a] + " " * (b - a) + line[b:]
    return "".join(lines)


def count(source):
    """{rule: occurrences} for one file's source, comments and docstrings out."""
    code = _strip(source)
    return {name: len(pat.findall(code)) for name, (_, pat) in RULES.items()}


def measure():
    """{rule: {repo-relative path: count}}, nonzero counts only."""
    out = {name: {} for name in RULES}
    for path in sorted(SRC.rglob("*.py")):
        counts = count(path.read_text(encoding="utf-8"))
        rel = path.relative_to(ROOT).as_posix()
        for name, (tree, _) in RULES.items():
            if counts[name] and tree in path.parents:
                out[name][rel] = counts[name]
    return out


def load_baseline():
    with open(BASELINE, encoding="utf-8") as fh:
        return json.load(fh)


def dumps(data):
    return json.dumps(data, indent=1, sort_keys=True) + "\n"


def compare(measured, baseline):
    """(rose, fell): lists of (rule, path, baseline count, measured count)."""
    rose, fell = [], []
    for name in RULES:
        now, base = measured.get(name, {}), baseline.get(name, {})
        for path in sorted(set(now) | set(base)):
            n, b = now.get(path, 0), base.get(path, 0)
            if n > b:
                rose.append((name, path, b, n))
            elif n < b:
                fell.append((name, path, b, n))
    return rose, fell


def _lines(rows):
    return "\n".join(f"  {path}: {name} {b} -> {n}" for name, path, b, n in rows)


# --- the ratchet ------------------------------------------------------------

def test_colour_literals_hold_to_the_baseline():
    """No file's count rises, no new file has any, and the baseline lists
    nothing that has fallen -- so it can only shrink."""
    rose, fell = compare(measure(), load_baseline())
    assert not rose, (
        "colour literals rose in paint code (design debt D3/D4). Use a colour "
        "token (pyefis.screens.color_tokens) or a colour option instead; do "
        "not raise the baseline:\n" + _lines(rose))
    assert not fell, (
        "these counts fell; lower the baseline in this change with "
        "`python tests/screens/test_paint_literal_ratchet.py "
        "--write-baseline`:\n" + _lines(fell))


def test_the_baseline_file_is_what_write_baseline_writes():
    text = BASELINE.read_text(encoding="utf-8")
    assert text == dumps(load_baseline())
    assert set(load_baseline()) == set(RULES)


# --- the counter ------------------------------------------------------------

def test_a_new_literal_in_a_widget_fails_the_ratchet():
    measured = measure()
    path = "src/pyefis/instruments/new_widget/__init__.py"
    for name, n in count('pen = QColor("#123456")\n').items():
        if RULES[name][0] == SRC / "instruments":
            measured[name][path] = measured[name].get(path, 0) + n
    rose, _ = compare(measured, load_baseline())
    assert {(name, p) for name, p, _, _ in rose} == {
        ("QColor(", path), ("#rrggbb", path)}


def test_comments_and_docstrings_do_not_count():
    source = '''"""Draws QColor("#ffffff")."""
# QColor("#000000") setStyleSheet(
def f():
    """QColor(1, 2, 3)"""
    "#abcdef" "#abcdef"
    return QColor("#123456")  # QColor("#654321")
'''
    assert count(source) == {"QColor(": 1, "#rrggbb": 1, "setStyleSheet(": 0}


def test_strings_that_are_not_docstrings_count():
    source = ('w.setStyleSheet("color: #ff0000")\n'
              'C = {"a": QColor("#00ff00")}\n'
              'x = ("#0000ff"\n     "#0000ff")\n')
    assert count(source) == {"QColor(": 1, "#rrggbb": 4, "setStyleSheet(": 1}


def test_only_six_digit_hex_counts():
    assert count('a = "#fff #ffffff00 #ffffff"\n')["#rrggbb"] == 1


if __name__ == "__main__":
    if sys.argv[1:] != ["--write-baseline"]:
        sys.exit("usage: test_paint_literal_ratchet.py --write-baseline")
    BASELINE.write_text(dumps(measure()), encoding="utf-8")
    m = measure()
    print(", ".join(f"{k} {sum(v.values())}" for k, v in m.items()))
