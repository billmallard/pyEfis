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

"""The draw-only instrument description contract (INS8): the schema, the
rules and the conformance corpus, held together. See
docs/instrument_description_spec.md."""

import copy
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from pyefis.editor import instrument_description as idesc
from pyefis.screens import color_tokens

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "conformance" / "instrument_description"
MANIFEST = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
CASES = MANIFEST["descriptions"]
VALID = [c for c in CASES if c["expect"] == "valid"]
INVALID = [c for c in CASES if c["expect"] != "valid"]


def _ids(cases):
    return [Path(c["file"]).stem for c in cases]


_PARSED = {}


@pytest.fixture(autouse=True)
def _parse_once(monkeypatch):
    """The YAML passes are pure, and slow on the 256 KiB art files; each file
    is read once per session. Every check after the parse still runs."""
    real = idesc._parse

    def cached(raw):
        # The mutation check replaces the parse-time checks _parse calls.
        key = (raw, idesc._refuse_aliases, idesc._refuse_duplicate_keys)
        if key not in _PARSED:
            _PARSED[key] = real(raw)
        doc, refusals = _PARSED[key]
        return copy.deepcopy(doc), list(refusals)
    monkeypatch.setattr(idesc, "_parse", cached)


def _rules(refusals):
    return {r.rule for r in refusals}


def test_manifest_lists_every_corpus_file():
    """INSD-COR-001: no corpus file sits outside the manifest, and the worked
    example is the first case."""
    on_disk = {p.relative_to(CORPUS).as_posix()
               for p in CORPUS.rglob("*") if p.suffix in (".yaml", ".json")
               and p.name != "manifest.json"}
    listed = {c["file"] for c in CASES} | {
        c["file"] for c in MANIFEST["display_lists"]} | {
        c["file"] for c in MANIFEST["cases"]}
    assert on_disk == listed
    assert CASES[0]["file"] == "valid/oil_pressure_dial.yaml"


def test_every_rule_has_an_invalid_case():
    """INSD-COR-002: each rule id is pinned by at least one refused file."""
    assert {c["expect"] for c in INVALID} == set(idesc.RULES)


@pytest.mark.parametrize("case", VALID, ids=_ids(VALID))
def test_valid_case_is_accepted(case):
    """INSD-VAL-001: the validator accepts every valid case, with B9 checked
    against the real registry."""
    assert idesc.validate_file(CORPUS / case["file"]) == []


@pytest.mark.parametrize("case", INVALID, ids=_ids(INVALID))
def test_invalid_case_is_refused_under_its_rule(case):
    """INSD-VAL-002: each invalid case is refused under its named rule, and
    under no other."""
    refusals = idesc.validate_file(CORPUS / case["file"])
    assert refusals, case["why"]
    assert _rules(refusals) == {case["expect"]}, [str(r) for r in refusals]


# --------------------------------------------------------------------------
# The mutation check. Removing a rule removes all of its enforcement: its
# semantic check, every schema keyword attributed to it, its closure
# vocabulary and any parse-time check it owns. Every case pinned to that rule
# must then come out wrong.
# --------------------------------------------------------------------------

_PARSE_CHECKS = {
    "B5": ("_refuse_size", "_refuse_aliases"),
    "S1": ("_refuse_duplicate_keys",),
}


def _strip_rule(schema, rule):
    """A copy of the schema without the keywords attributed to ``rule``."""
    schema = copy.deepcopy(schema)

    def visit(node):
        if not isinstance(node, dict):
            return
        for kw in [k for k in node if k in idesc._ASSERTIONS
                   and k not in ("$defs", "$ref", "properties", "items",
                                 "prefixItems")]:
            if kw == "additionalProperties" and node[kw] is not False:
                visit(node[kw])
                continue
            if idesc._attribute(node, kw) == rule:
                del node[kw]
                continue
            if kw in ("anyOf", "oneOf"):
                for sub in node[kw]:
                    visit(sub)
            elif kw == "propertyNames":
                visit(node[kw])
        for kw in ("$defs", "properties"):
            for sub in (node.get(kw) or {}).values():
                visit(sub)
        if "items" in node:
            visit(node["items"])
        for sub in node.get("prefixItems", ()):
            visit(sub)

    visit(schema)
    return schema


def _remove_rule(monkeypatch, rule):
    stripped = _strip_rule(idesc.load_schema(), rule)
    monkeypatch.setattr(idesc, "load_schema", lambda path=None: stripped)
    monkeypatch.setattr(idesc, "SEMANTIC_CHECKS", {
        k: v for k, v in idesc.SEMANTIC_CHECKS.items() if k != rule})
    monkeypatch.setattr(idesc, "CLOSURE_VOCABULARY", {
        k: v for k, v in idesc.CLOSURE_VOCABULARY.items() if k != rule})
    for name in _PARSE_CHECKS.get(rule, ()):
        monkeypatch.setattr(idesc, name, lambda *a: [])


@pytest.mark.parametrize("rule", sorted(idesc.RULES))
def test_removing_a_rule_turns_its_cases_red(rule, monkeypatch):
    """INSD-VAL-003: with a rule's enforcement removed, every corpus case
    pinned to it is no longer refused under that rule alone -- the corpus
    test above would go red. A rule held twice (schema and semantic pass)
    must lose both to fail; a case that survives names a check this test
    does not know about."""
    cases = [c for c in INVALID if c["expect"] == rule]
    shipped = idesc.load_shipped_types()
    _remove_rule(monkeypatch, rule)
    survivors = []
    for case in cases:
        refusals = idesc.validate_file(CORPUS / case["file"],
                                       shipped_types=shipped)
        if _rules(refusals) == {rule}:
            survivors.append(case["file"])
    assert cases and not survivors


_POINTS_CASES = sorted(c["file"] for c in INVALID
                       if c["file"].startswith("invalid/s1_points_"))


def test_removing_the_scale_points_check_turns_its_cases_valid(monkeypatch):
    """INS17's S1 checks, one level finer than the rule: each scale.points
    case is refused by the points check and by nothing else, so the
    rule-level mutation above is red on them for the right reason."""
    assert len(_POINTS_CASES) == 3
    monkeypatch.setattr(idesc, "_scale_points_refusals", lambda points: ())
    for f in _POINTS_CASES:
        assert idesc.validate_file(CORPUS / f) == [], f


def test_scale_points_refusals_name_the_pair():
    refusals = idesc.validate_file(
        CORPUS / "invalid/s1_points_value_descending.yaml")
    assert [r.path for r in refusals] == ["scale.points[2][0]"]
    refusals = idesc.validate_file(CORPUS / "invalid/s1_points_off_scale.yaml")
    assert [r.path for r in refusals] == ["scale.points[1][1]"]


@pytest.mark.parametrize("rule", sorted(idesc.RULES))
def test_removing_a_rule_keeps_the_valid_cases_valid(rule, monkeypatch):
    """The mutation removes enforcement only: no valid case starts failing,
    so the red above comes from the removed rule and nothing else."""
    _remove_rule(monkeypatch, rule)
    for case in VALID:
        assert idesc.validate_file(CORPUS / case["file"]) == [], case["file"]


# --------------------------------------------------------------------------
# The schema and its walker.
# --------------------------------------------------------------------------

@pytest.mark.parametrize("path", [idesc.SCHEMA_PATH,
                                  idesc.DISPLAY_LIST_SCHEMA_PATH],
                         ids=["description", "display_list"])
def test_schema_uses_only_walker_keywords(path):
    """INSD-SCH-001: every keyword in both schemas is one the walker
    implements, so no constraint is silently skipped on the device."""
    idesc.check_schema_keywords(json.loads(path.read_text(encoding="utf-8")))


def test_walker_refuses_an_unknown_keyword():
    with pytest.raises(ValueError, match="uniqueItems"):
        idesc.check_schema_keywords(
            {"type": "object", "properties": {"a": {"uniqueItems": True}}})


def _corpus_documents():
    for case in CASES:
        doc, _ = idesc.parse((CORPUS / case["file"]).read_bytes())
        if doc is not None:
            yield case["file"], doc


def test_walker_agrees_with_jsonschema():
    """INSD-SCH-002: where the jsonschema package is installed, it reads both
    schemas as valid 2020-12 and gives the walker's verdict on every corpus
    file. (Not installed in CI; a local cross-check.)"""
    jsonschema = pytest.importorskip("jsonschema")
    v = jsonschema.Draft202012Validator
    for path in (idesc.SCHEMA_PATH, idesc.DISPLAY_LIST_SCHEMA_PATH):
        v.check_schema(json.loads(path.read_text(encoding="utf-8")))
    desc = v(idesc.load_schema())
    disagree = [f for f, doc in _corpus_documents()
                if desc.is_valid(doc) == bool(idesc.schema_errors(doc))]
    dl = v(idesc.load_schema(idesc.DISPLAY_LIST_SCHEMA_PATH))
    for case in MANIFEST["display_lists"]:
        doc = json.loads((CORPUS / case["file"]).read_text(encoding="utf-8"))
        if dl.is_valid(doc) == bool(idesc.validate_display_list(doc)):
            disagree.append(case["file"])
    assert disagree == []


def test_colour_tokens_match_the_style_contract():
    """The schema's token list is color_tokens.TOKENS, not a copy that can
    drift."""
    schema = idesc.load_schema()
    options = schema["$defs"]["option"]["oneOf"]
    colour = next(o for o in options
                  if o["properties"]["kind"].get("const") == "color")
    assert colour["properties"]["token"]["enum"] == sorted(color_tokens.TOKENS)


def test_fonts_match_the_common_font_list():
    from pyefis.editor import schema as eschema
    fonts = eschema._COMMON_OPTIONS["font_family"]["enum"]
    assert idesc.load_schema()["$defs"]["font"]["enum"] == fonts
    dl = idesc.load_schema(idesc.DISPLAY_LIST_SCHEMA_PATH)
    assert dl["$defs"]["op_text"]["properties"]["font"]["enum"] == fonts


@pytest.mark.parametrize("case", MANIFEST["display_lists"],
                         ids=_ids(MANIFEST["display_lists"]))
def test_display_list_corpus(case):
    """INSD-DL-001: the display-list schema accepts and refuses its cases."""
    doc = json.loads((CORPUS / case["file"]).read_text(encoding="utf-8"))
    errors = idesc.validate_display_list(doc)
    assert (errors == []) == (case["expect"] == "valid"), errors


# --------------------------------------------------------------------------
# B6's window and the semantic edges.
# --------------------------------------------------------------------------

@pytest.mark.parametrize("hex_color,inside", [
    ("#ff0000", True), ("#ffaa00", True), ("#cc6600", True),
    ("#ff6080", True), ("#a0522d", True),
    ("#ffff00", False), ("#ff00ff", False), ("#00ff00", False),
    ("#ffffff", False), ("#800000", True), ("#400000", False),
    ("#ffc0c0", False),
])
def test_red_amber_window(hex_color, inside):
    """B6's literal window: hue <= 50 or >= 335, saturation >= 0.5, value
    >= 0.35. Pale pink and near-black red are outside; yellow is outside."""
    assert idesc.is_red_or_amber(hex_color) is inside


def test_state_tokens_are_inside_the_window():
    for token in idesc.RED_AMBER_TOKENS:
        assert idesc.is_red_or_amber(color_tokens.default_value(token))
    assert not idesc.is_red_or_amber(color_tokens.default_value("state.valid"))


def test_b9_shadowing_is_case_insensitive():
    text = (CORPUS / "valid" / "minimal.yaml").read_text(encoding="utf-8")
    text = text.replace("type: user.minimal_dial", "type: user.arc_gauge")
    assert _rules(idesc.validate_text(text, shipped_types={"Arc_Gauge"})) \
        == {"B9"}


def test_unquoted_off_is_refused_not_drawn_as_false():
    """YAML reads an unquoted OFF as the boolean false; a text field refuses
    it instead of drawing "False"."""
    text = (CORPUS / "valid" / "minimal.yaml").read_text(encoding="utf-8")
    text += "  - text: {x: 50, y: 80, text: OFF, size: 10}\n"
    refusals = idesc.validate_text(text, shipped_types=())
    assert _rules(refusals) == {"S1"}
    assert "draw[1].text.text" in refusals[0].path


def test_not_utf8_is_refused():
    assert _rules(idesc.validate_text(b"format: \xff\n", shipped_types=())) \
        == {"S1"}


# --------------------------------------------------------------------------
# The CLI: a file is checked without being run.
# --------------------------------------------------------------------------

def _cli(*args):
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    return subprocess.run(
        [sys.executable, "-m", "pyefis.editor.instrument_description", *args],
        capture_output=True, text=True, env=env, cwd=ROOT, timeout=120)


def test_cli_accepts_and_refuses():
    """INSD-CLI-001: exit 0 on valid files, 1 naming the rule on a refused
    one."""
    ok = _cli(str(CORPUS / "valid" / "oil_pressure_dial.yaml"))
    assert ok.returncode == 0, ok.stderr
    assert ok.stdout.strip().endswith(": OK")
    bad = _cli("--json", str(CORPUS / "invalid" / "b6_literal_red_text.yaml"))
    assert bad.returncode == 1, bad.stderr
    record = json.loads(bad.stdout)
    assert record["valid"] is False
    assert [r["rule"] for r in record["refusals"]] == ["B6"]


def test_cli_reads_shipped_types_from_schema_json(tmp_path):
    schema_json = tmp_path / "schema.json"
    schema_json.write_text(json.dumps({"instruments": {"arc_gauge": {}}}))
    res = _cli("--shipped-types-from", str(schema_json),
               str(CORPUS / "invalid" / "b9_shadows_shipped.yaml"))
    assert res.returncode == 1
    assert "REFUSED B9" in res.stdout


def test_cli_cannot_run_without_shipped_types(tmp_path):
    res = _cli("--shipped-types-from", str(tmp_path / "missing.json"),
               str(CORPUS / "valid" / "minimal.yaml"))
    assert res.returncode == 2


# --------------------------------------------------------------------------
# Instrument art (INS13): docs/instrument_art_spec.md sections 3, 5 and 7.
# --------------------------------------------------------------------------

MINIMAL = (CORPUS / "valid" / "minimal.yaml").read_text(encoding="utf-8")


def _has_art(case):
    doc, _ = idesc.parse((CORPUS / case["file"]).read_bytes())
    return isinstance(doc, dict) and "art" in doc


def _with_art(lines, extra=""):
    return MINIMAL + "\nart:\n" + extra + "  draw:\n" + "".join(
        f"    - {line}\n" for line in lines)


def test_minimal_with_a_curve_is_valid_and_with_path_is_b4():
    """The primitive is `curve`: an element named `path` is still refused
    under B4, as a file-path word, and nothing else."""
    curve = MINIMAL + '  - curve: {d: "M 10 50 L 90 50", stroke: ink.primary}\n'
    assert idesc.validate_text(curve, shipped_types=()) == []
    path = curve.replace("- curve:", "- path:")
    assert _rules(idesc.validate_text(path, shipped_types=())) == {"B4"}


def test_art_validates_and_a_file_without_it_reads_as_before():
    """INSA-FMT-001: files with `art` validate under makerplane.instrument/1.
    Every file without it keeps its version 1 verdict, including the 64 KiB
    limit, which art does not lift."""
    with_art = [c for c in VALID if _has_art(c)]
    assert {c["file"] for c in with_art} == {
        "valid/art_face.yaml", "valid/art_limits.yaml",
        "valid/drawing_cost_limits.yaml"}
    for case in with_art:
        doc, _ = idesc.parse((CORPUS / case["file"]).read_bytes())
        assert doc["format"] == idesc.FORMAT
        assert idesc.validate_file(CORPUS / case["file"]) == []
    big = (CORPUS / "invalid" / "b5_file_size_no_art.yaml").read_bytes()
    assert len(big) == idesc.MAX_FILE_BYTES + 1
    assert [str(r) for r in idesc.validate_text(big, shipped_types=())] == [
        f"B5 (file): {len(big)} bytes, at most {idesc.MAX_FILE_BYTES}"]


@pytest.mark.parametrize("name,rule", [
    ("b1_art_input", "B1"),                 # an input
    ("b7_art_pointer", "B7"),               # a value-bound primitive
    ("b7_art_readout", "B7"),
    ("b1_art_token_colour", "B1"),          # a token
    ("b1_art_option_colour", "B1"),         # an option, as a colour
    ("b1_art_element_visible_if", "B1"),    # an option, as visible_if
])
def test_no_art_element_names_an_input_primitive_token_or_option(name, rule):
    """INSA-FMT-002: each way an art element could reach something live is
    refused, under the rule the spec names for it."""
    assert _rules(idesc.validate_file(
        CORPUS / "invalid" / f"{name}.yaml", shipped_types=())) == {rule}


_ART_PAINTS = [("curve", '{d: "M 10 10 L 90 90", %s}', ("fill", "stroke")),
               ("circle", "{cx: 50, cy: 50, r: 40, %s}", ("fill", "stroke")),
               ("rect", "{x: 10, y: 10, w: 80, h: 80, %s}", ("fill", "stroke")),
               ("polygon", "{points: [[0, 0], [9, 0], [9, 9]], %s}",
                ("fill", "stroke")),
               ("line", "{x1: 0, y1: 0, x2: 9, y2: 9, %s}", ("stroke",)),
               ("polyline", "{points: [[0, 0], [9, 9]], %s}", ("stroke",)),
               ("arc", "{cx: 50, cy: 50, r: 40, start: 0, sweep: 90, %s}",
                ("stroke",)),
               ("text", "{x: 5, y: 5, text: A, size: 9, %s}", ("fill",))]
_RED_AMBER = ["#ff0000", "#FF0000", "#ffaa00", "#cc3300", "#ffcc00",
              "#ff000001"]


@pytest.mark.parametrize("colour", _RED_AMBER)
def test_red_or_amber_anywhere_in_art_is_b6(colour):
    """INSA-B6-001: every colour field of every art primitive, and every
    gradient stop, refuses red and amber under B6 alone, at any alpha.
    A neutral in the same place is valid, so the refusal is the colour's."""
    for kind, body, fields in _ART_PAINTS:
        for field in fields:
            other = {"line": "stroke", "polyline": "stroke", "arc": "stroke",
                     "text": "fill"}.get(kind)
            def text(c):
                paint = f"{field}: \"{c}\""
                if other and other != field:
                    paint += f", {other}: \"#ffffff\""
                return _with_art([f"{kind}: " + body % paint])
            assert idesc.validate_text(text("#c0c0c0"), shipped_types=()) \
                == [], (kind, field)
            assert _rules(idesc.validate_text(text(colour), shipped_types=())
                          ) == {"B6"}, (kind, field)
    for i in (0, 1):
        stops = ['[0, "#202020"]', '[1, "#808080"]']
        stops[i] = stops[i].replace("#202020" if i == 0 else "#808080",
                                    colour)
        text = _with_art(["circle: {cx: 50, cy: 50, r: 40, fill: gradient.g}"],
                         "  gradients:\n    g: {linear: [0, 0, 9, 0], stops: ["
                         + ", ".join(stops) + "]}\n")
        refusals = idesc.validate_text(text, shipped_types=())
        assert _rules(refusals) == {"B6"}
        assert refusals[0].path == f"art.gradients.g.stops[{i}]"


@pytest.mark.parametrize("name", [
    "b5_art_elements", "b5_curve_points", "b5_art_total_points",
    "b5_curve_d_length", "b5_art_gradients", "b5_gradient_stops",
    "b5_art_file_size", "b5_art_cost"])
def test_art_past_each_limit_is_b5(name):
    """INSA-B5-001: one past each art limit of section 7 is refused under B5
    alone; art_limits.yaml, at every limit at once, is valid."""
    assert _rules(idesc.validate_file(CORPUS / "invalid" / f"{name}.yaml",
                                      shipped_types=())) == {"B5"}


def test_the_limit_file_sits_exactly_at_every_art_limit():
    raw = (CORPUS / "valid" / "art_limits.yaml").read_bytes()
    assert len(raw) == idesc.MAX_ART_FILE_BYTES
    doc, _ = idesc.parse(raw)
    art = doc["art"]
    assert len(art["draw"]) == 1024
    assert len(art["gradients"]) == 32
    assert {len(g["stops"]) for g in art["gradients"].values()} == {16}
    curves = [el["curve"]["d"] for el in art["draw"] if "curve" in el]
    assert [idesc.curve_points(d) for d in curves] == [
        idesc.MAX_CURVE_POINTS] * 4
    assert sum(map(idesc.curve_points, curves)) == idesc.MAX_FILE_CURVE_POINTS
    assert max(map(len, curves)) == 90112
    assert idesc.validate(doc, shipped_types=()) == []


def test_art_limit_files_are_what_the_tool_writes():
    r = subprocess.run([sys.executable, "tools/described_art_corpus.py",
                        "--check"], cwd=ROOT, capture_output=True, text=True,
                       env={"PYTHONPATH": "src", "PATH": ""}, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize("d,points", [
    ("M 0 0", 1), ("M 0 0 L 1 1 Z", 2), ("M 0 0 Q 1 1 2 2", 3),
    ("M 0 0 C 1 1 2 2 3 3 Z M 4 4", 5), ("not a path", 0), (None, 0)])
def test_curve_points(d, points):
    assert idesc.curve_points(d) == points


def _d_pattern():
    return idesc.load_schema()["$defs"]["curve_d"]["pattern"]


@pytest.mark.parametrize("d,ok", [
    ("M 0 0", True), ("M -12345.67 99999.9 L 1 2 Z", True),
    ("M 1 2 Z Z", True), ("M 0 0 C 1 2 3 4 5 6 Q 1 2 3 4 M 5 6", True),
    ("L 0 0", False), ("M 0", False), ("M 0 0 ", False), ("M  0 0", False),
    ("M 0 0 l 1 1", False), ("M 0 0 A 1 1 0 0 1 2 2", False),
    ("M 123456 0", False), ("M 1.234 0", False), ("M 1e3 0", False),
    ("M 0 0,L 1 1", False), ("M 0 0 H 5", False), ("M .5 0", False)])
def test_curve_grammar(d, ok):
    assert (re.search(_d_pattern(), d) is not None) is ok


def test_curve_grammar_is_linear_to_refuse():
    """The longest d, broken at its last character, is refused quickly: the
    pattern has no ambiguous repetition to backtrack through."""
    d = "M 1 2" + " L -12345.67 -12345.67" * 4095
    for bad in (d + " X", d + " L 1", d[:-1] + "."):
        start = time.perf_counter()
        assert re.search(_d_pattern(), bad) is None
        assert time.perf_counter() - start < 1.0


def test_walker_reads_prefix_items():
    schema = {"type": "array", "prefixItems": [{"type": "number"},
                                               {"type": "string"}],
              "items": {"type": "boolean"}}
    w = idesc._Walker(schema)
    assert w.errors([1, "a", True]) == []
    assert [r.path for r in w.errors(["a", 1, 2])] == ["[0]", "[1]", "[2]"]


def test_value_bound_words_are_b7_in_every_static_layer():
    """A pointer, fill_bar or readout is refused under B7 in on_fail and in
    art alike: the closure vocabulary names them."""
    for word in idesc.VALUE_BOUND_KINDS:
        assert word in idesc.CLOSURE_VOCABULARY["B7"]
    on_fail = MINIMAL + "\non_fail:\n  - readout: {x: 5, y: 5, mask: '0', size: 9}\n"
    assert _rules(idesc.validate_text(on_fail, shipped_types=())) == {"B7"}


# Where each INS13 case is refused, and why. Version 1 refused every file with
# art as "B1 (file): unknown field 'art'", and every file over 64 KiB on its
# size, so a rule id alone cannot show that the new check, not the old
# closure, refused it. This table fails against dev for every art case.
_ART_REFUSALS = {
    "b1_art_token_colour": ("art.draw[0].circle.fill", "'surface.base'"),
    "b1_art_option_colour": ("art.draw[0].circle.fill", "'face_color'"),
    "b1_art_element_visible_if": ("art.draw[0].circle",
                                  "unknown field 'visible_if'"),
    "b1_art_input": ("art.draw[0].circle", "unknown field 'input'"),
    "b1_art_visible_if_not_boolean": ("art.visible_if",
                                      "not a declared boolean option"),
    "b1_art_ticks": ("art.draw[0]", "unknown field 'ticks'"),
    "b1_art_group": ("art.draw[0]", "unknown field 'group'"),
    "b1_art_undeclared_gradient": ("art.draw[0].circle.fill",
                                   "names no gradient"),
    "b1_art_gradient_on_line": ("art.draw[0].line.stroke",
                                "'gradient.bezel' does not match"),
    "b1_curve_arc_command": ("draw[1].curve.d", "does not match its grammar"),
    "b1_curve_relative_command": ("art.draw[0].curve.d",
                                  "does not match its grammar"),
    "b5_art_elements": ("art.draw", "1025 items, at most 1024"),
    "b5_curve_points": ("art.draw[0].curve.d", "4097 points, at most 4096"),
    "b5_art_total_points": ("", "16385 curve points in the file"),
    "b5_curve_d_length": ("art.draw[0].curve.d", "90113 characters"),
    "b5_art_gradients": ("art.gradients", "33 fields, at most 32"),
    "b5_gradient_stops": ("art.gradients.g0.stops", "17 items, at most 16"),
    "b5_art_file_size": ("", "at most 262144 even with art"),
    "b6_art_red_radial": ("art.draw[0].curve.stroke", "#ff0000"),
    "b6_art_translucent_red": ("art.draw[0].circle.fill", "#ff000040"),
    "b6_art_amber_stop": ("art.gradients.brass.stops[1]", "#cc8800"),
    "b6_art_orange_text": ("art.draw[0].text.fill", "#ffcc00"),
    "b6_curve_red_in_draw": ("draw[1].curve.stroke", "#ff0000"),
    "b7_art_pointer": ("art.draw[0]", "unknown field 'pointer'"),
    "b7_art_readout": ("art.draw[0]", "unknown field 'readout'"),
    "b8_art_source_markup": ("art.source.name", "'<b>face</b>.svg'"),
    "s1_text_weight": ("draw[1].text.weight", "'heavy'"),
    "s1_curve_cap": ("draw[1].curve.cap", "'rounded'"),
    "s1_art_empty_draw": ("art.draw", "0 items, at least 1"),
    "s1_art_text_without_fill": ("art.draw[0].text",
                                 "missing required field 'fill'"),
    "s1_gradient_descending": ("art.gradients.bezel.stops",
                               "offsets must ascend"),
    "s1_gradient_one_stop": ("art.gradients.bezel.stops", "1 items"),
    "s1_gradient_linear_and_radial": ("art.gradients.bezel",
                                      "more than one alternative"),
}


@pytest.mark.parametrize("name", sorted(_ART_REFUSALS))
def test_each_art_case_is_refused_for_its_own_reason(name):
    path, words = _ART_REFUSALS[name]
    refusals = idesc.validate_file(CORPUS / "invalid" / f"{name}.yaml",
                                   shipped_types=())
    assert [(r.path, words in r.message) for r in refusals] == [(path, True)], \
        [str(r) for r in refusals]


# --------------------------------------------------------------------------
# B5's drawing cost (INS19 and INS20, docs/instrument_art_spec.md section 7)
# --------------------------------------------------------------------------

_ONCE = "once per cache key (draw and on_fail outside the value-bound run), " \
    "at most 144"
_COST_REFUSALS = {
    "b5_frame_cost": ("draw", f"{idesc.MAX_FRAME_COST + 0.3:g} canvas sides "
                              f"each frame (from the first value-bound "
                              f"element to the last), at most "
                              f"{idesc.MAX_FRAME_COST}"),
    "b5_static_cost": ("draw", "144.3 canvas sides " + _ONCE),
    "b5_art_cost": ("art", "256.3 canvas sides, at most 256"),
    "b5_cost_wide_curve": ("art", "canvas sides, at most 256"),
    "b5_cost_gradient_circles": ("art", "canvas sides, at most 256"),
    "b5_cost_wide_polylines": ("draw", _ONCE),
    "b5_cost_curve_in_draw": ("draw", _ONCE),
}


@pytest.mark.parametrize("name", sorted(_COST_REFUSALS))
def test_each_cost_case_is_refused_for_its_own_reason(name):
    """INSA-B5-002: past each drawing-cost cap, and each INS14 stress file,
    is refused under B5 for its cost and nothing else."""
    path, words = _COST_REFUSALS[name]
    refusals = idesc.validate_file(CORPUS / "invalid" / f"{name}.yaml",
                                   shipped_types=())
    assert [(r.rule, r.path, words in r.message) for r in refusals] == [
        ("B5", path, True)], [str(r) for r in refusals]


def test_the_stress_cases_pass_every_count_limit(monkeypatch):
    """Without the cost check the INS14 stress files are valid: no count
    limit bounds what they cost to draw."""
    monkeypatch.setattr(idesc, "drawing_cost", lambda doc: None)
    for name in _COST_REFUSALS:
        if name.startswith("b5_cost_"):
            assert idesc.validate_file(CORPUS / "invalid" / f"{name}.yaml",
                                       shipped_types=()) == [], name


@pytest.mark.parametrize("case", CASES, ids=_ids(CASES))
def test_each_description_costs_what_the_manifest_says(case):
    """INSA-B5-002: the drawing cost is the twin's contract, number for
    number. Every description that parses carries its cost in the manifest,
    and the configurator's runner holds its twin to the same figures."""
    doc, _ = idesc.parse((CORPUS / case["file"]).read_bytes())
    cost = idesc.drawing_cost(doc) if isinstance(doc, dict) else None
    if cost is None:
        assert "cost" not in case
        return
    assert set(case["cost"]) == {"frame", "static", "art"}
    for key, value in cost.items():
        assert case["cost"][key] == pytest.approx(value, rel=0, abs=1e-9), key


def test_the_shared_run_time_bounds_are_the_ones_drawn():
    """The cost counts what the evaluator and painter draw: they read the
    mark bound, the box geometry and the smallest dash from the validator."""
    from pyefis.instruments.described import evaluate as ev
    assert ev.MAX_MARKS is idesc.MAX_MARKS
    for name in ("CHAR_ADVANCE", "BOX_PAD", "BOX_HEIGHT"):
        assert getattr(ev, name) is getattr(idesc, name), name
    paint_src = (ROOT / "src/pyefis/instruments/described/paint.py"
                 ).read_text(encoding="utf-8")
    assert "max(d / width, MIN_DASH)" in paint_src


def test_the_cost_file_sits_just_under_the_three_caps():
    doc, _ = idesc.parse(
        (CORPUS / "valid" / "drawing_cost_limits.yaml").read_bytes())
    cost = idesc.drawing_cost(doc)
    assert idesc.MAX_FRAME_COST - 0.35 <= cost["frame"] \
        <= idesc.MAX_FRAME_COST - 0.3
    assert idesc.MAX_STATIC_COST - 0.35 <= cost["static"] \
        <= idesc.MAX_STATIC_COST - 0.3
    assert idesc.MAX_ART_COST - 0.35 <= cost["art"] <= idesc.MAX_ART_COST - 0.3
    assert idesc.validate(doc, shipped_types=()) == []


def _draw_cost(lines, scale=None):
    text = MINIMAL + "".join(f"  - {line}\n" for line in lines)
    doc, refusals = idesc.parse(text)
    assert not refusals
    if scale:
        doc["scale"].update(scale)
    return _layers_cost(idesc.drawing_cost(doc)) - _layers_cost(
        idesc.drawing_cost(idesc.parse(MINIMAL)[0]))


def _layers_cost(cost):
    return cost["frame"] + cost["static"]


_ZIGZAG = [[(i % 2) * 100, (i * 7) % 100] for i in range(64)]


def test_one_dense_path_costs_more_than_the_same_lines_apart():
    """The same 63 canvas-crossing segments drawn as one path cost 30 to 100
    times more than drawn as separate lines (spec section 7): one row
    crosses the one path's outline many times."""
    one = _draw_cost([f"polyline: {{points: {_ZIGZAG}, stroke: ink.primary}}"])
    apart = _draw_cost([
        f"line: {{x1: {a[0]}, y1: {a[1]}, x2: {b[0]}, y2: {b[1]}, "
        f"stroke: ink.primary}}" for a, b in zip(_ZIGZAG, _ZIGZAG[1:])])
    assert one > 3 * apart


def test_a_group_transform_does_not_change_the_cost():
    line = f"polyline: {{points: {_ZIGZAG}, stroke: ink.primary, width: 2}}"
    plain = _draw_cost([line])
    for rot in (30, 45, 90):
        moved = _draw_cost([f"group: {{rotate: {rot}, translate: [7, 9], "
                            f"draw: [{{{line}}}]}}"])
        assert moved == pytest.approx(plain, rel=1e-12)


def test_each_dash_is_a_piece_of_the_outline():
    """A stroke with a dash pattern costs each dash, at its painted length:
    the painter keeps every dash entry at least a hundredth of the width."""
    arc = "arc: {cx: 50, cy: 50, r: 40, start: 0, sweep: 360, " \
          "stroke: ink.primary, width: 4"
    solid = _draw_cost([arc + "}"])
    coarse = _draw_cost([arc + ", dash: [4, 4]}"])
    fine = _draw_cost([arc + ", dash: [0.4, 0.4]}"])
    finest = _draw_cost([arc + ", dash: [0.0001, 0.0001]}"])
    clamped = _draw_cost([arc + ", dash: [0.04, 0.04]}"])
    assert solid < coarse < fine < finest
    assert finest == pytest.approx(clamped)


@pytest.mark.parametrize("kinds, run", [
    (["circle", "pointer", "circle", "readout", "text"], (1, 4)),
    (["pointer"], (0, 1)),
    (["ticks", "fill_bar"], (1, 2)),
    (["circle", "text", "bands"], (3, 3)),
    ([], (0, 0)),
])
def test_the_frame_run_is_first_to_last_value_bound_element(kinds, run):
    """INS20: only the elements from the first value-bound one to the last
    are drawn every frame. The rest keep their place in the paint order by
    being drawn below or above the run, once per cache key; a face with no
    value-bound element has an empty run at its end."""
    assert idesc.frame_run(kinds) == run


def test_the_frame_cost_counts_the_run_and_the_rest_once_per_key():
    """The worked oil dial: its pointer, pivot cap and readout are the run;
    face, bands, ticks, labels, caption and the OFF flag are static. Moving
    a circle from below the run into it moves its cost between the parts,
    and the two parts always add up to the whole."""
    doc, _ = idesc.parse((CORPUS / "valid" / "oil_pressure_dial.yaml")
                         .read_bytes())
    cost = idesc.drawing_cost(doc)
    cap = MINIMAL.split("draw:\n")[0] + "draw:\n"
    ring = "circle: {cx: 50, cy: 50, r: 40, stroke: ink.primary}"
    pointer = MINIMAL.split("draw:\n")[1].strip()[2:]
    below = idesc.drawing_cost(idesc.parse(
        cap + f"  - {ring}\n  - {pointer}\n  - {pointer}\n")[0])
    inside = idesc.drawing_cost(idesc.parse(
        cap + f"  - {pointer}\n  - {ring}\n  - {pointer}\n")[0])
    assert inside["frame"] - below["frame"] == pytest.approx(
        below["static"] - inside["static"]) and below["static"] > 0
    assert inside["static"] == 0
    assert cost["frame"] < 2 and cost["static"] > 97


def test_hidden_elements_still_count():
    """visible_if is an installer's switch, so the cost counts the element
    whether it is on or off."""
    text = MINIMAL.replace("options:\n", "options:\n  - {name: show, kind: "
                           "boolean, default: false}\n") + \
        "  - circle: {cx: 50, cy: 50, r: 40, stroke: ink.primary, " \
        "visible_if: show}\n"
    shown = MINIMAL + "  - circle: {cx: 50, cy: 50, r: 40, " \
        "stroke: ink.primary}\n"
    assert idesc.validate_text(text, shipped_types=()) == []
    assert idesc.drawing_cost(idesc.parse(text)[0]) == \
        idesc.drawing_cost(idesc.parse(shown)[0])


def test_marks_from_the_key_limits_count_the_evaluator_bound():
    """A range from aux.Min and aux.Max is unknown when the file is checked:
    ticks and labels count the evaluator's 128 marks, a literal range its
    own."""
    ticks = "ticks: {r: 45, every: 10, length: 5, stroke: ink.primary}"
    literal = _draw_cost([ticks])
    keyed = _draw_cost([ticks], {"range": {"from": "aux.Min",
                                           "to": "aux.Max"}})
    assert keyed == pytest.approx(literal * 128 / 11)
    labels = "tick_labels: {r: 35, every: 10, size: 6}"
    assert _draw_cost([labels], {"range": {"from": "aux.Min",
                                           "to": "aux.Max"}}) > \
        _draw_cost([labels]) * 128 / 11


def test_cost_leaves_out_what_the_schema_refuses():
    """A malformed element adds nothing to the cost (the schema pass refuses
    it), and neither a string nor a boolean is read as a number."""
    base = idesc.drawing_cost(idesc.parse(MINIMAL)[0])
    for bad in ('circle: {cx: 50, cy: 50, r: "40", stroke: ink.primary}',
                "circle: {cx: 50, cy: 50, r: true, stroke: ink.primary}",
                'curve: {d: "M 0 0 L 1e3 0", stroke: ink.primary}',
                'curve: {d: "L 0 0", stroke: ink.primary}'):
        text = MINIMAL + f"  - {bad}\n"
        doc, _ = idesc.parse(text)
        assert idesc.drawing_cost(doc) == base, bad
        assert "B5" not in _rules(idesc.validate(doc, shipped_types=())), bad


def test_the_measured_faces_cost_under_the_art_cap():
    """The public-domain Badseed altimeter (INS14 evidence) and the worked
    art face sit well under the art cap; section 7 lists all five measured
    faces."""
    for path, low, high in (
            (ROOT / "docs/images/ins14/alt_badseed.yaml", 45, 56),
            (CORPUS / "valid/art_face.yaml", 15, 25)):
        doc, _ = idesc.parse(path.read_bytes())
        assert low < idesc.drawing_cost(doc)["art"] < high, path
        assert "B5" not in _rules(idesc.validate(doc, shipped_types=()))
