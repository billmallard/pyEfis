"""The instrument-description evaluator (INS9).

Two halves: the corpus cases under conformance/instrument_description/cases/
must come out exactly (both evaluators are held to them), and a set of
closed-form pins that do not trust those files, since the cases were written
by this evaluator.
"""

import ast
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from pyefis.editor import instrument_description as idesc
from pyefis.instruments.described import evaluate as ev

ROOT = Path(__file__).resolve().parents[3]
CORPUS = ROOT / "conformance" / "instrument_description"
MANIFEST = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
CASES = MANIFEST["cases"]
PACKAGE = ROOT / "src" / "pyefis" / "instruments" / "described"

LIMITS = {"Min": 0, "Max": 100, "lowAlarm": 10, "lowWarn": 25,
          "highWarn": 80, "highAlarm": 90}


def _doc(name):
    return yaml.safe_load((CORPUS / "valid" / name).read_text("utf-8"))


def _st(value, aux=LIMITS, **flags):
    out = {"value": value, "old": False, "bad": False, "fail": False,
           "annunciate": False, "aux": dict(aux)}
    out.update(flags)
    return out


def _close(actual, expected, path="$"):
    """Equal, numbers to 0.01 px (spec section 7)."""
    if isinstance(expected, dict):
        assert isinstance(actual, dict) and set(actual) == set(expected), path
        for k in expected:
            _close(actual[k], expected[k], f"{path}.{k}")
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected), path
        for i, (a, e) in enumerate(zip(actual, expected)):
            _close(a, e, f"{path}[{i}]")
    elif isinstance(expected, (int, float)) and not isinstance(expected, bool):
        assert abs(actual - expected) <= 0.01 + 1e-9, (path, actual, expected)
    else:
        assert actual == expected, (path, actual, expected)


# --------------------------------------------------------------------------
# The corpus
# --------------------------------------------------------------------------

@pytest.mark.parametrize("case", CASES, ids=[Path(c["file"]).stem
                                              for c in CASES])
def test_case_evaluates_exactly(case):
    """INSD-EVAL-001: every case's display list, exactly."""
    data = json.loads((CORPUS / case["file"]).read_text(encoding="utf-8"))
    assert data["format"] == "makerplane.conformance_case/1"
    doc, refusals = idesc.parse((CORPUS / data["description"]).read_bytes())
    assert not refusals
    got = ev.evaluate(doc, data["options"], data["state"], data["span"],
                      font_family=data["font_family"], theme=data["theme"])
    _close(got, data["expect"])
    assert idesc.validate_display_list(got) == []


def test_every_valid_description_has_a_case():
    described = {json.loads((CORPUS / c["file"]).read_text())["description"]
                 for c in CASES}
    valid = {c["file"] for c in MANIFEST["descriptions"]
             if c["expect"] == "valid"}
    # limits, max_elements, art_limits and drawing_cost_limits test the
    # validator's bounds, not drawing (art_limits is evaluated below, against
    # the op bound).
    assert valid - described == {"valid/limits.yaml",
                                 "valid/max_elements.yaml",
                                 "valid/art_limits.yaml",
                                 "valid/drawing_cost_limits.yaml"}


def test_cases_tool_reports_no_drift():
    """The cases on disk are what tools/described_cases.py generates."""
    r = subprocess.run([sys.executable, "tools/described_cases.py",
                        "--check"], cwd=ROOT, capture_output=True, text=True,
                       env={"PYTHONPATH": "src", "PATH": ""})
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize("name", ["oil_pressure_dial.yaml",
                                  "horizontal_bar.yaml", "primitives.yaml",
                                  "limits.yaml", "max_elements.yaml",
                                  "art_face.yaml", "curve_in_draw.yaml",
                                  "printed_scale_asi.yaml",
                                  "printed_scale_bar.yaml"])
@pytest.mark.parametrize("flags", [{}, {"fail": True}, {"bad": True},
                                   {"annunciate": True}])
def test_every_valid_description_yields_a_schema_valid_list(name, flags):
    doc = _doc(name)
    state = {n: _st(50, **flags) for n in doc["inputs"]}
    dl = ev.evaluate(doc, {}, state, (333, 211))
    assert idesc.validate_display_list(dl) == []


# --------------------------------------------------------------------------
# Closed-form pins
# --------------------------------------------------------------------------

def test_mid_value_points_at_twelve_and_scales_with_the_span():
    # minimal.yaml: range 0..100 over -135..+135, so 50 is 0 degrees and the
    # shape is drawn unrotated, then the 100-unit canvas doubles to 200 px.
    dl = ev.evaluate(_doc("minimal.yaml"), {}, {"value": _st(50)}, (200, 200))
    (op,) = dl["ops"]
    assert op["polygon"]["points"] == [[96, 110], [100, 20], [104, 110]]


def test_pointer_rotates_clockwise_to_the_end_stop():
    # 100 is +135 degrees: the tip (0, -40) about (50, 50) lands at
    # (50 + 40 sin 135, 50 - 40 cos 135).
    dl = ev.evaluate(_doc("minimal.yaml"), {}, {"value": _st(100)}, (100, 100))
    tip = dl["ops"][0]["polygon"]["points"][1]
    a = math.radians(135)
    assert tip == [ev.rnd(50 + 40 * math.sin(a)), ev.rnd(50 - 40 * math.cos(a))]


def test_clamp_pins_and_no_clamp_overshoots():
    doc = _doc("minimal.yaml")
    unclamped = ev.evaluate(doc, {}, {"value": _st(200)}, (100, 100))
    doc["scale"]["clamp"] = True
    clamped = ev.evaluate(doc, {}, {"value": _st(200)}, (100, 100))
    end = ev.evaluate(doc, {}, {"value": _st(100)}, (100, 100))
    assert clamped["ops"] == end["ops"]
    assert unclamped["ops"] != end["ops"]


def test_canvas_is_centred_with_its_aspect_kept():
    # A 100x100 canvas in a 300x100 span: scale 1, offset 100 in x.
    dl = ev.evaluate(_doc("minimal.yaml"), {}, {"value": _st(50)}, (300, 100))
    assert dl["ops"][0]["polygon"]["points"][1] == [150, 10]


def test_band_regions_partial_limits():
    doc = _doc("oil_pressure_dial.yaml")
    scale = ev._Scale(doc, {"Min": 0, "Max": 100})
    aux = {k: None for k in ev._AUX}
    assert scale.regions(aux) == []
    aux.update(highWarn=80, highAlarm=90)
    assert scale.regions(aux) == [(0, 80, "state.valid"),
                                  (80, 90, "state.caution"),
                                  (90, 100, "state.warning")]
    aux = {k: None for k in ev._AUX}
    aux.update(lowWarn=20)
    assert scale.regions(aux) == [(0, 20, "state.caution"),
                                  (20, 100, "state.valid")]
    # A limit outside the range is clipped; a region left empty is dropped.
    aux.update(lowAlarm=-50, highAlarm=150)
    assert scale.regions(aux) == [(0, 20, "state.caution"),
                                  (20, 100, "state.valid")]


@pytest.mark.parametrize("limit, value, region, token", [
    ("lowAlarm", -10, (-50, 0, "state.warning"), "state.warning"),
    ("lowWarn", -10, (-50, 0, "state.caution"), "state.caution"),
    ("highWarn", 10, (0, 50, "state.caution"), "state.caution"),
    ("highAlarm", 10, (0, 50, "state.warning"), "state.warning"),
])
def test_a_limit_of_zero_is_a_limit_in_bands_and_value_alike(
        limit, value, region, token):
    """BRF7 (#788): 0 is a limit, not "no limit", for the regions and the
    value colour alike -- the rule the legacy gauges now share."""
    doc = _doc("oil_pressure_dial.yaml")
    scale = ev._Scale(doc, {"Min": -50, "Max": 50})
    aux = {k: None for k in ev._AUX}
    aux.update({"Min": -50, "Max": 50, limit: 0})
    assert region in scale.regions(aux)
    assert ev.band_token(_st(value, aux=aux)) == token
    # On the safe side of the limit the value is not coloured.
    assert ev.band_token(_st(-value, aux=aux)) == "ink.primary"


def test_band_colour_follows_abstract_gauge_order():
    aux = LIMITS
    assert ev.band_token(_st(50)) == "ink.primary"
    assert ev.band_token(_st(20)) == "state.caution"
    assert ev.band_token(_st(5)) == "state.warning"
    assert ev.band_token(_st(85)) == "state.caution"
    assert ev.band_token(_st(95)) == "state.warning"
    assert ev.band_token(_st(50, bad=True)) == "state.caution"
    assert ev.band_token(_st(50, bad=True, annunciate=True)) == "state.warning"
    assert ev.band_token(_st(50, fail=True)) is None
    assert ev.band_token(_st(50, old=True)) is None
    # A limit at exactly the value is not past it.
    assert ev.band_token(_st(aux["highWarn"])) == "ink.primary"


def test_axis_ticks_run_toward_the_axis():
    doc = _doc("horizontal_bar.yaml")   # axis y=30, ticks offset -10 length 6
    dl = ev.evaluate(doc, {}, {"qty": _st(0, {"Min": 0, "Max": 30})},
                     (240, 60))
    ticks = [o["line"] for o in dl["ops"]
             if "line" in o and o["line"]["from"] == "draw[3]"]
    # Offset -10 puts the tick at y 20; toward the axis is +6, to y 26.
    assert [(t["x1"], t["y1"], t["x2"], t["y2"]) for t in ticks[:2]] == [
        (20, 20, 20, 26), (53.33, 20, 53.33, 26)]
    assert len(ticks) == 7   # 0, 5, ... 30, ends included


def test_fill_bar_runs_from_the_range_start_to_the_value():
    doc = _doc("horizontal_bar.yaml")   # axis 20..220 for 0..30, width 14
    dl = ev.evaluate(doc, {}, {"qty": _st(15, {"Min": 0, "Max": 30})},
                     (240, 60))
    (bar,) = [o["polygon"] for o in dl["ops"]
              if "polygon" in o and o["polygon"]["from"] == "draw[2]"]
    assert bar["points"] == [[20, 23], [120, 23], [120, 37], [20, 37]]
    assert bar["fill"] == "#ffffff"


def test_reversed_range_maps_from_to_the_start_angle():
    doc = _doc("primitives.yaml")       # range 10 -> 0 over -90..+90
    scale = ev._Scale(doc, LIMITS)
    assert scale.angle(10) == -90 and scale.angle(0) == 90
    assert scale.marks(2.5) == [0, 2.5, 5, 7.5, 10]


def test_group_rotation_is_clockwise_about_its_translate():
    doc = {"canvas": {"width": 100, "height": 100}}
    base = ev._Frame((1.0, 0.0, 0.0, 0.0, 1.0, 0.0), 1.0, 0)
    fr = base.group({"translate": [50, 50], "rotate": 90})
    # (0, -10) is 12 o'clock from the group origin; 90 deg clockwise is 3.
    assert fr.pt(0, -10) == [60, 50]
    assert fr.rotation == 90
    del doc


# The printed numerals of the measured airspeed face behind
# valid/printed_scale_asi.yaml: the angle, in degrees clockwise from 12
# o'clock, of the graduation each numeral labels. Written here in degrees,
# independently of the file's fractions, so a wrong fraction fails.
ASI_NUMERALS = {40: 25.14, 60: 47.90, 80: 78.55, 100: 111.89, 120: 146.25,
                140: 181.16, 160: 212.95, 180: 245.32, 200: 277.01,
                220: 302.69, 240: 333.00}


def _pointer_angle(doc, value, span=(300, 300)):
    """The angle the pointer's tip makes about the dial centre, read back
    from the display list."""
    dl = ev.evaluate(doc, {}, {"value": _st(value, {"Min": 0, "Max": 300})},
                     span)
    (ptr,) = [o["polygon"] for o in dl["ops"]
              if "polygon" in o and o["polygon"]["from"] == "draw[4]"]
    x, y = ptr["points"][1]
    cx, cy = span[0] / 2, span[1] / 2
    return math.degrees(math.atan2(x - cx, cy - y)) % 360


@pytest.mark.parametrize("value", sorted(ASI_NUMERALS))
def test_pointer_lands_on_each_printed_numeral(value):
    """INSD-EVAL-005: on the measured face's breakpoints, the pointer is
    within 0.5 degrees of every printed numeral."""
    got = _pointer_angle(_doc("printed_scale_asi.yaml"), value)
    assert abs(got - ASI_NUMERALS[value]) <= 0.5, (value, got)


def test_a_linear_scale_misses_the_printed_numerals():
    """The control for the test above: the same face without its points is
    the version 1 straight line over the same arc, and misses by degrees."""
    doc = _doc("printed_scale_asi.yaml")
    del doc["scale"]["points"]
    misses = {v: abs(_pointer_angle(doc, v) - a)
              for v, a in ASI_NUMERALS.items()}
    assert misses[40] < 0.5 and misses[240] < 0.5   # the shared end points
    assert max(misses.values()) > 8                 # 80 kt: 8.2 degrees


def test_ticks_labels_and_bands_follow_the_points():
    doc = _doc("printed_scale_asi.yaml")
    aux = {"Min": 0, "Max": 300, "lowWarn": 50, "highWarn": 160,
           "highAlarm": 200}
    dl = ev.evaluate(doc, {}, {"value": _st(100, aux)}, (200, 200))

    def angle(x, y):
        return math.degrees(math.atan2(x - 100, 100 - y)) % 360

    ticks = [o["line"] for o in dl["ops"]
             if "line" in o and o["line"]["from"] == "draw[2]"]
    assert len(ticks) == 21                         # 40, 50, ... 240
    assert angle(ticks[4]["x1"], ticks[4]["y1"]) == pytest.approx(
        ASI_NUMERALS[80], abs=0.05)
    labels = [o["text"] for o in dl["ops"]
              if "text" in o and o["text"]["from"] == "draw[3]"]
    l80 = next(t for t in labels if t["text"] == "80")
    # A label is centred on its placement point, then moved down 0.35 size.
    assert angle(l80["x"], l80["y"] - 0.35 * 14) == pytest.approx(
        ASI_NUMERALS[80], abs=0.05)
    arcs = [o["arc"] for o in dl["ops"]
            if "arc" in o and o["arc"]["from"] == "draw[1]"]
    # caution 40..50, valid 50..160, caution 160..200, warning 200..240.
    assert [a["start"] for a in arcs] == pytest.approx(
        [ASI_NUMERALS[40], 25.14 + 0.07393 / 2 * 307.86, ASI_NUMERALS[160],
         ASI_NUMERALS[200]], abs=0.01)
    assert arcs[1]["start"] + arcs[1]["sweep"] == pytest.approx(
        ASI_NUMERALS[160], abs=0.01)


def test_fill_bar_and_pointer_follow_the_points_on_an_axis():
    # Axis 20..220 for 0..30, with 10 at half the bar: x 120, at span x2.
    doc = _doc("printed_scale_bar.yaml")
    dl = ev.evaluate(doc, {}, {"qty": _st(10, {"Min": 0, "Max": 30})},
                     (480, 120))
    (bar,) = [o["polygon"] for o in dl["ops"]
              if "polygon" in o and o["polygon"]["from"] == "draw[1]"]
    assert [p[0] for p in bar["points"]] == [40, 240, 240, 40]
    (ptr,) = [o["polygon"] for o in dl["ops"]
              if "polygon" in o and o["polygon"]["from"] == "draw[4]"]
    assert ptr["points"][2][0] == 240


def test_points_extrapolate_past_the_ends_and_clamp_pins_to_the_range():
    bar = ev._Scale(_doc("printed_scale_bar.yaml"), {"Min": 0, "Max": 30})
    # Past 30 the last segment continues: 0.5 + 10 / 20 * 0.5 at 40.
    assert bar.t(40) == pytest.approx(1.25)
    assert bar.t(-2) == pytest.approx(-0.1)
    asi = ev._Scale(_doc("printed_scale_asi.yaml"), {})
    assert asi.t(300) == asi.t(240) == 1.0
    assert asi.t(0) == asi.t(40) == 0.0
    assert asi.t(70) == pytest.approx((0.07393 + 0.17349) / 2)


def test_two_points_at_the_range_ends_are_the_linear_scale():
    doc = _doc("minimal.yaml")
    linear = ev._Scale(doc, {})
    doc["scale"]["points"] = [[0, 0], [100, 1]]
    piecewise = ev._Scale(doc, {})
    for v in (-20, 0, 12.5, 50, 99, 100, 130):
        assert piecewise.t(v) == pytest.approx(linear.t(v), abs=1e-12)


def _aux_range(doc):
    doc["scale"]["range"] = {"from": "aux.Min", "to": "aux.Max"}
    return doc


def test_marks_are_bounded_at_run_time():
    """INSD-EVAL-004: a bad aux range draws at most 128 ticks."""
    doc = _aux_range(_doc("minimal.yaml"))
    scale = ev._Scale(doc, {"Min": 0, "Max": 1e9})
    assert len(scale.marks(1)) == ev.MAX_MARKS


def test_too_many_ops_raises_rather_than_drawing_part():
    """INSD-EVAL-004: past 4096 ops, an error, never a partial list."""
    # A bad aux range turns 40 tick elements into 40 x 128 ops.
    doc = _aux_range(_doc("minimal.yaml"))
    doc["draw"] = [{"ticks": {"r": 40, "every": 1, "length": 2,
                              "stroke": "ink.primary"}}] * 40
    with pytest.raises(ev.EvaluationLimit):
        ev.evaluate(doc, {}, {"value": _st(5, {"Min": 0, "Max": 1000})},
                    (100, 100))


def test_text_box_estimate():
    doc = _doc("oil_pressure_dial.yaml")
    dl = ev.evaluate(doc, {}, {"value": _st(1, fail=True)}, (200, 200))
    rect = next(o["rect"] for o in dl["ops"] if "rect" in o)
    # "OFF", size 18, middle at x 100, baseline 66: width 0.6 * 18 * 3.
    w = 0.6 * 18 * 3
    assert rect["x"] == ev.rnd(100 - w / 2 - 0.2 * 18)
    assert rect["y"] == ev.rnd(66 - 0.9 * 18)
    assert rect["w"] == ev.rnd(w + 0.4 * 18)
    assert rect["h"] == ev.rnd(1.2 * 18)


def test_on_fail_drawn_only_when_an_input_is_lost():
    """INSD-EVAL-002: the on_fail layer is drawn on fail and old only."""
    doc = _doc("oil_pressure_dial.yaml")
    froms = lambda dl: {o[next(iter(o))]["from"] for o in dl["ops"]}
    for flags, drawn in (({}, False), ({"bad": True}, False),
                         ({"fail": True}, True), ({"old": True}, True)):
        dl = ev.evaluate(doc, {}, {"value": _st(50, **flags)}, (200, 200))
        assert ("on_fail[0]" in froms(dl)) is drawn


def test_dim_is_alpha_on_the_band_colours():
    """INSD-EVAL-002: on fail the bands keep their places at alpha 66."""
    doc = _doc("oil_pressure_dial.yaml")
    dl = ev.evaluate(doc, {}, {"value": _st(50, fail=True)}, (200, 200))
    arcs = [o["arc"]["stroke"] for o in dl["ops"] if "arc" in o]
    assert arcs == ["#ff000066", "#ffaa0066", "#00ff0066", "#ffaa0066",
                    "#ff000066"]


@pytest.mark.parametrize("value,decimals,digits,text", [
    (62.55, 1, 1, "62.5"),   # the exact binary value is below the tie
    (2.5, 0, 1, "3"), (-2.5, 0, 1, "-3"), (0.125, 2, 1, "0.13"),
    (-0.004, 2, 1, "0.00"), (-5, 0, 3, "-05"), (5, 0, 3, "005"),
    (89.05, 1, 3, "089.0"), (123.4, 1, 2, "123.4"), (7, 2, 1, "7.00"),
])
def test_format_number(value, decimals, digits, text):
    assert ev.format_number(value, decimals, digits) == text


def test_mask_and_decimals():
    assert ev.mask_format("000") == (3, 0)
    assert ev.mask_format("00.0") == (2, 1)
    assert ev.mask_format("00.0", 2) == (2, 2)


def test_rnd_is_half_up_without_negative_zero():
    assert ev.rnd(0.005) == 0.01
    assert ev.rnd(-0.004) == 0.0 and math.copysign(1, ev.rnd(-0.004)) == 1
    assert ev.rnd(33.525) in (33.52, 33.53)


# --------------------------------------------------------------------------
# B6 and B2 at run time
# --------------------------------------------------------------------------

def test_instance_red_on_a_draw_colour_falls_back_to_the_default():
    """INSD-EVAL-003: an instance red on a draw-layer colour is not drawn."""
    doc = _doc("oil_pressure_dial.yaml")
    dl = ev.evaluate(doc, {"face_color": "#ff0000"}, {"value": _st(50)},
                     (200, 200))
    assert dl["ops"][0]["circle"]["fill"] == "#000000"
    assert ev.instance_option_problems(doc, {"face_color": "#ff0000"})


def test_instance_colour_that_is_not_a_colour_falls_back():
    doc = _doc("oil_pressure_dial.yaml")
    dl = ev.evaluate(doc, {"face_color": "red"}, {"value": _st(50)},
                     (200, 200))
    assert dl["ops"][0]["circle"]["fill"] == "#000000"


def test_theme_red_on_a_mutable_token_falls_back():
    """INSD-EVAL-003: a theme cannot turn a mutable token red."""
    doc = _doc("oil_pressure_dial.yaml")
    dl = ev.evaluate(doc, {}, {"value": _st(50)}, (200, 200),
                     theme={"line.border": "#ff0000",
                            "surface.base": "#202020"})
    face = dl["ops"][0]["circle"]
    assert face["stroke"] == "#ffffff" and face["fill"] == "#202020"


def test_state_tokens_ignore_the_theme():
    doc = _doc("oil_pressure_dial.yaml")
    dl = ev.evaluate(doc, {}, {"value": _st(50, fail=True)}, (200, 200),
                     theme={"state.warning": "#00ff00"})
    xxx = next(o["text"] for o in dl["ops"]
               if "text" in o and o["text"]["text"] == "XXX")
    assert xxx["fill"] == "#ff0000"


def test_evaluate_imports_no_qt():
    code = ("import sys, pyefis.instruments.described.evaluate; "
            "sys.exit(any(m.startswith('PyQt6') for m in sys.modules))")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                       env={"PYTHONPATH": "src", "PATH": ""})
    assert r.returncode == 0


_WRITE_CALLS = {"set_value", "output_value", "queue_out", "writeValue",
                "set_aux_value", "send"}
_WRITE_ATTRS = {"value", "old", "bad", "fail", "annunciate"}


def test_the_interpreter_writes_no_fix_key():
    """INSD-RO-001 (B2): no module of the interpreter assigns an item's value or flags, or
    calls a write. fix-gateway's writer ratchet (tools/check_fix_writers.py)
    holds the same line in CI; this keeps it visible here."""
    found = []
    for path in sorted(PACKAGE.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(
                    node.func, ast.Attribute) and node.func.attr in _WRITE_CALLS:
                found.append(f"{path.name}:{node.lineno} {node.func.attr}()")
            targets = node.targets if isinstance(node, ast.Assign) else (
                [node.target] if isinstance(node, (ast.AugAssign,
                                                   ast.AnnAssign)) else [])
            for t in targets:
                if isinstance(t, ast.Attribute) and t.attr in _WRITE_ATTRS:
                    found.append(f"{path.name}:{t.lineno} .{t.attr} =")
    assert found == []


# --------------------------------------------------------------------------
# Art, curves, gradients and weight (INS13, docs/instrument_art_spec.md
# section 4)
# --------------------------------------------------------------------------

def _froms(dl):
    return [o[next(iter(o))]["from"] for o in dl["ops"]]


def _art_ops(dl):
    return [o for o in dl["ops"] if o[next(iter(o))]["from"].startswith("art[")]


def test_art_comes_first_in_order():
    dl = ev.evaluate(_doc("art_face.yaml"), {}, {"value": _st(62)}, (300, 300))
    froms = _froms(dl)
    n = len(_doc("art_face.yaml")["art"]["draw"])
    assert froms[:n] == [f"art[{i}]" for i in range(n)]
    assert not any(f.startswith("art[") for f in froms[n:])


@pytest.mark.parametrize("flags", [{"fail": True}, {"old": True},
                                   {"bad": True}, {"annunciate": True},
                                   {"value": None}])
def test_art_is_drawn_unchanged_in_every_quality_state(flags):
    """INSA-B7-001 (evaluator half): the art ops are the same in every
    state; only the live parts change."""
    doc = _doc("art_face.yaml")
    live = ev.evaluate(doc, {}, {"value": _st(62)}, (300, 300))
    value = flags.pop("value", 62)
    other = ev.evaluate(doc, {}, {"value": _st(value, **flags)}, (300, 300))
    assert _art_ops(other) == _art_ops(live)
    assert other["ops"] != live["ops"]


def test_art_visible_if_hides_the_layer_only():
    doc = _doc("art_face.yaml")
    shown = ev.evaluate(doc, {}, {"value": _st(62)}, (300, 300))
    hidden = ev.evaluate(doc, {"show_art": False}, {"value": _st(62)},
                         (300, 300))
    assert _art_ops(hidden) == []
    assert hidden["ops"] == shown["ops"][len(_art_ops(shown)):]


def test_art_reads_no_theme():
    doc = _doc("art_face.yaml")
    plain = ev.evaluate(doc, {}, {"value": _st(62)}, (300, 300))
    themed = ev.evaluate(doc, {}, {"value": _st(62)}, (300, 300),
                         theme={t: "#123456" for t in
                                ("ink.primary", "ink.secondary",
                                 "surface.base", "line.border")})
    assert _art_ops(themed) == _art_ops(plain)


def test_gradient_without_a_matrix_maps_its_points():
    # glass: linear [100, 16, 100, 184]. A 200-unit canvas in 400x200 is
    # scale 1, offset 100 in x.
    dl = ev.evaluate(_doc("art_face.yaml"), {}, {"value": _st(62)}, (400, 200))
    glass = dl["ops"][7]["rect"]["fill"]
    assert glass["linear"] == [200, 16, 200, 184] and "matrix" not in glass
    dl = ev.evaluate(_doc("art_face.yaml"), {}, {"value": _st(62)}, (300, 300))
    assert dl["ops"][7]["rect"]["fill"]["linear"] == [150, 24, 150, 276]


@pytest.mark.parametrize("span,matrix", [
    ((300, 300), [147, 0, 0, 141, 150, 150]),     # scale 1.5
    ((400, 200), [98, 0, 0, 94, 200, 100])])      # scale 1, offset 100
def test_gradient_matrix_is_span_times_matrix(span, matrix):
    # bezel: radial [0, 0, 1] under [98, 0, 0, 94, 100, 100]; the points
    # stay in gradient space.
    dl = ev.evaluate(_doc("art_face.yaml"), {}, {"value": _st(62)}, span)
    bezel = dl["ops"][0]["circle"]["fill"]
    assert bezel["radial"] == [0, 0, 1]
    assert bezel["matrix"] == matrix


def test_gradient_matrix_composition_closed_form():
    """A skewed matrix: span (A..F) times file (a..f), in SVG's order, the
    linear entries to 0.00001 and the translation to 0.01."""
    base = ev._Frame((1.5, 0.0, 10.0, 0.0, 1.5, 20.0), 1.5, 0)
    grad = {"linear": [0, 0, 1, 0], "matrix": [0.333333, 0.25, -0.125, 2,
                                               3.333, -4.444],
            "stops": [[0, "#000000"], [1, "#FFFFFF80"]]}
    out = ev._gradient(grad, base)
    assert out["matrix"] == [0.5, 0.375, -0.1875, 3, 15, 13.33]
    assert out["stops"] == [[0, "#000000"], [1, "#ffffff80"]]


def test_curve_points_map_to_the_span():
    doc = _doc("minimal.yaml")
    doc["draw"] = [{"curve": {"d": "M 10 20 L 30.5 40 Q 1 2 3.25 4 "
                              "C 0 0 50 50 100 100 Z", "fill": "#808080"}}]
    (op,) = ev.evaluate(doc, {}, {"value": _st(50)}, (200, 200))["ops"]
    assert op["curve"] == {"d": "M 20 40 L 61 80 Q 2 4 6.5 8 "
                                "C 0 0 100 100 200 200 Z",
                           "fill": "#808080", "fill_rule": "nonzero",
                           "from": "draw[0]"}


def test_curve_stroke_carries_cap_and_join_and_fill_carries_the_rule():
    doc = _doc("minimal.yaml")
    doc["draw"] = [{"curve": {"d": "M 0 0 L 1 1", "stroke": "ink.primary",
                              "cap": "round", "fill_rule": "evenodd"}}]
    (op,) = ev.evaluate(doc, {}, {"value": _st(50)}, (100, 100))["ops"]
    assert op["curve"] == {"d": "M 0 0 L 1 1", "stroke": "#ffffff",
                           "width": 1, "cap": "round", "join": "miter",
                           "from": "draw[0]"}


@pytest.mark.parametrize("v,text", [(0.0, "0"), (12.5, "12.5"), (3.0, "3"),
                                    (-0.01, "-0.01"), (100.1, "100.1"),
                                    (99999.99, "99999.99")])
def test_d_number(v, text):
    assert ev.d_number(v) == text


def test_a_curve_point_past_the_grammar_refuses_the_list():
    """A point mapped past 99999.99 px cannot be written in the grammar:
    the evaluation stops, and the widget shows its placeholder."""
    doc = _doc("minimal.yaml")
    doc["draw"] = [{"curve": {"d": "M 0 0 L 99999 0", "stroke": "#808080"}}]
    with pytest.raises(ev.EvaluationLimit):
        ev.evaluate(doc, {}, {"value": _st(50)}, (200, 200))


def test_text_weight_is_carried_only_when_given():
    doc = _doc("curve_in_draw.yaml")
    dl = ev.evaluate(doc, {}, {"value": _st(50, fail=True)}, (200, 200))
    texts = [o["text"] for o in dl["ops"] if "text" in o]
    assert [t.get("weight") for t in texts] == ["bold"]
    oil = ev.evaluate(_doc("oil_pressure_dial.yaml"), {},
                      {"value": _st(50)}, (200, 200))
    assert not any("weight" in o["text"] for o in oil["ops"] if "text" in o)


def test_art_limits_evaluates_within_the_op_bound():
    """Every art element of the at-cap file draws, and the list is still
    under MAX_OPS and schema-valid."""
    doc, _ = idesc.parse((CORPUS / "valid" / "art_limits.yaml").read_bytes())
    dl = ev.evaluate(doc, {}, {"value": _st(50)}, (333, 211))
    assert len(_art_ops(dl)) == 1024
    assert len(dl["ops"]) <= ev.MAX_OPS
    assert idesc.validate_display_list(dl) == []


def test_display_list_d_bound_holds_for_the_worst_valid_d():
    """A description d of p points and z closings is at least 5 + 6 (p - 1)
    + 2 z characters; in span pixels it is at most 21 + 22 (p - 1) + 2 z.
    Over every p up to 4096 with the description under 90112 characters,
    the span form stays within the display list's bound, and reaches it
    within a character."""
    bound = idesc.load_schema(idesc.DISPLAY_LIST_SCHEMA_PATH)[
        "$defs"]["op_curve"]["properties"]["d"]["maxLength"]
    worst = 0
    for p in range(1, 4097):
        z = (90112 - (5 + 6 * (p - 1))) // 2
        worst = max(worst, 21 + 22 * (p - 1) + 2 * z)
    assert worst <= bound <= worst + 1
    wide = "-12345.67"
    p, z = 4096, (90112 - (5 + 6 * 4095)) // 2
    d = " ".join([f"M {wide} {wide}"] + [f"L {wide} {wide}"] * (p - 1)
                 + ["Z"] * z)
    assert len(d) == worst
    dl = {"format": "makerplane.display_list/1", "width": 1, "height": 1,
          "ops": [{"curve": {"d": d, "fill": "#808080"}}]}
    assert idesc.validate_display_list(dl) == []


# --------------------------------------------------------------------------
# The art evaluated once (INS14, docs/instrument_art_spec.md section 8)
# --------------------------------------------------------------------------

@pytest.mark.parametrize("case", CASES, ids=[Path(c["file"]).stem
                                              for c in CASES])
def test_reusing_the_art_ops_gives_the_same_list(case):
    """The widget evaluates the art once per span and hands it back: the
    list is the case's own, op for op."""
    data = json.loads((CORPUS / case["file"]).read_text(encoding="utf-8"))
    doc, _ = idesc.parse((CORPUS / data["description"]).read_bytes())
    art = ev.evaluate_art(doc, data["options"], data["span"],
                          font_family=data["font_family"])
    got = ev.evaluate(doc, data["options"], data["state"], data["span"],
                      font_family=data["font_family"], theme=data["theme"],
                      art=art)
    assert got == ev.evaluate(doc, data["options"], data["state"],
                              data["span"], font_family=data["font_family"],
                              theme=data["theme"])


def test_the_art_reads_no_state_and_no_theme():
    """What the cache keys on is all the art reads: the state and the theme
    are not arguments, and a theme that recolours every token leaves the art
    ops of a full evaluation unchanged."""
    doc = _doc("art_face.yaml")
    art = ev.evaluate_art(doc, {}, (300, 300))
    themed = ev.evaluate(doc, {}, {"value": _st(5, fail=True)}, (300, 300),
                         theme={"ink.primary": "#123456",
                                "surface.base": "#654321"})
    assert art == _art_ops(themed)
    assert ev.evaluate_art(doc, {"show_art": False}, (300, 300)) == []
    assert ev.evaluate_art(_doc("minimal.yaml"), {}, (300, 300)) == []


def test_reused_art_still_counts_toward_the_op_bound():
    doc = _doc("art_face.yaml")
    art = ev.evaluate_art(doc, {}, (300, 300))
    with pytest.raises(ev.EvaluationLimit):
        ev.evaluate(doc, {}, {"value": _st(62)}, (300, 300),
                    art=art * (ev.MAX_OPS // len(art) + 1))
