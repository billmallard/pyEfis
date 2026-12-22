"""Loading, building and painting described instruments (INS9)."""

import json
import logging
import math
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from pyefis.editor import instrument_description as idesc
from pyefis.instruments.described import evaluate as ev
from pyefis.instruments.described import loader, paint
from pyefis.instruments.described.widget import (
    INVALID_TEXT, DescribedInstrument, InvalidInstrument)
from pyefis.screens import instrument_table, screenbuilder_factory as factory

ROOT = Path(__file__).resolve().parents[3]
CORPUS = ROOT / "conformance" / "instrument_description"
MANIFEST = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
INVALID = [c for c in MANIFEST["descriptions"] if c["expect"] != "valid"]


@pytest.fixture(autouse=True)
def _clean_registry():
    yield
    factory.unregister_described()


def _write(tmp_path, *names):
    d = tmp_path / "instruments"
    d.mkdir(exist_ok=True)
    for n in names:
        shutil.copy(CORPUS / n, d / Path(n).name)
    return d


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------

def test_valid_description_registers_a_user_type(tmp_path):
    d = _write(tmp_path, "valid/oil_pressure_dial.yaml")
    assert instrument_table.load_descriptions(str(tmp_path)) == [
        "user.oil_press_dial"]
    spec = factory.REGISTRY["user.oil_press_dial"]
    assert spec.label == "Oil pressure (round dial)"
    assert spec.category == "engine"
    assert spec.dbkeys == ["OILP1"]
    assert [p.name for p in spec.properties] == [
        "dbkey", "show_readout", "show_bands", "face_color", "marking_color"]
    assert spec.prop("face_color").token == "surface.base"
    assert factory.INSTRUMENT_FACTORIES["user.oil_press_dial"] is spec.builder
    del d


@pytest.mark.parametrize("case", INVALID,
                         ids=[Path(c["file"]).stem for c in INVALID])
def test_refused_description_builds_the_placeholder(case, tmp_path, caplog,
                                                     qtbot):
    """INSD-LOAD-001: every invalid corpus file builds the placeholder, never
    a drawing, and the log names the rule the manifest pins it to."""
    _write(tmp_path, case["file"])
    with caplog.at_level(logging.ERROR):
        (type_name,) = instrument_table.load_descriptions(str(tmp_path))
    assert type_name.startswith("user.")
    assert f"REFUSED {case['expect']} " in caplog.text
    w = factory.create_instrument(None, {"type": type_name, "options": {}})
    qtbot.addWidget(w)
    assert isinstance(w, InvalidInstrument)
    assert w.rule == case["expect"]


def test_a_refused_file_never_takes_a_shipped_name(tmp_path):
    """INSD-LOAD-002: a refused file registers under user.<file name>."""
    _write(tmp_path, "invalid/b9_type_not_user.yaml")
    shipped = factory.REGISTRY["horizontal_bar_gauge"]
    assert instrument_table.load_descriptions(str(tmp_path)) == [
        "user.b9_type_not_user"]
    assert factory.REGISTRY["horizontal_bar_gauge"] is shipped


def test_shadowing_is_checked_against_shipped_types_only(tmp_path):
    # A second load of the same file is not "shadowed" by its own first load.
    _write(tmp_path, "valid/minimal.yaml")
    instrument_table.load_descriptions(str(tmp_path))
    loaded = loader.load_dir(tmp_path / "instruments")
    assert loaded["user.minimal_dial"][1] == []


def test_two_files_one_type_are_both_refused(tmp_path, caplog):
    """INSD-LOAD-002: two files, one type: the placeholder."""
    d = _write(tmp_path, "valid/minimal.yaml")
    shutil.copy(d / "minimal.yaml", d / "minimal_copy.yaml")
    with caplog.at_level(logging.ERROR):
        instrument_table.load_descriptions(str(tmp_path))
    assert "also declared by" in caplog.text
    built = factory.create_instrument(None, {"type": "user.minimal_dial"})
    assert isinstance(built, InvalidInstrument)


def test_a_screen_naming_a_missing_user_type_gets_the_placeholder(caplog):
    """INSD-LOAD-001: a user type no file provides builds the placeholder."""
    with caplog.at_level(logging.ERROR):
        w = factory.create_instrument(None, {"type": "user.nowhere"})
    assert isinstance(w, InvalidInstrument)
    assert "no description file provides it" in caplog.text
    with pytest.raises(ValueError):
        factory.create_instrument(None, {"type": "nowhere"})


def test_register_refuses_a_non_user_type():
    spec = loader.invalid_spec("user.x", "S1")
    spec.type = "horizontal_bar_gauge"
    with pytest.raises(ValueError):
        factory.register_described(spec)


def test_no_folder_imports_nothing(tmp_path):
    """A panel with no description files never loads the interpreter, so the
    core-only boot (tests/safety/test_core_boot.py) is unchanged."""
    code = (
        "import sys; from pyefis.screens import instrument_table as t; "
        f"assert t.load_descriptions({str(tmp_path)!r}) == []; "
        "sys.exit(any(m.startswith('pyefis.instruments.described') "
        "for m in sys.modules))")
    (tmp_path / "instruments").mkdir()
    (tmp_path / "instruments" / "README.txt").write_text("not a yaml")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                       env={"PYTHONPATH": "src", "PATH": "",
                            "QT_QPA_PLATFORM": "offscreen"})
    assert r.returncode == 0


# --------------------------------------------------------------------------
# The widget on the FIX database
# --------------------------------------------------------------------------

def _build(tmp_path, qtbot, options, name="valid/oil_pressure_dial.yaml"):
    _write(tmp_path, name)
    (type_name,) = instrument_table.load_descriptions(str(tmp_path))
    w = factory.create_instrument(None, {"type": type_name,
                                         "options": options})
    qtbot.addWidget(w)
    w.resize(200, 200)
    return w


def _texts(w):
    return [o["text"]["text"] for o in w.display_list()["ops"] if "text" in o]


def test_widget_reads_the_key_and_its_flags(fix, qtbot, tmp_path):
    """INSD-EVAL-002: the widget follows the key's value and flags live."""
    w = _build(tmp_path, qtbot, {"dbkey": "NUMOK"})
    assert isinstance(w, DescribedInstrument)
    assert w.state["value"]["value"] == pytest.approx(50.91)
    assert w.state["value"]["aux"]["lowWarn"] == 20
    assert "051" in _texts(w)
    item = fix.db.get_item("NUMOK")
    item.fail = True
    assert "XXX" in _texts(w) and "OFF" in _texts(w)
    item.fail = False
    item.bad = True
    ops = w.display_list()["ops"]
    readout = next(o["text"] for o in ops if "text" in o
                   and o["text"]["text"] == "051")
    assert readout["fill"] == "#ffaa00"
    item.bad = False
    fix.db.set_value("NUMOK", 88.0)
    assert "088" in _texts(w)


def test_option_set_after_build_rebinds_the_key(fix, qtbot, tmp_path):
    w = _build(tmp_path, qtbot, {"dbkey": "NUMOK"})
    w.dbkey = "NUMHIGHALARM"            # what apply_options does
    assert "095" in _texts(w)
    assert w.options["dbkey"] == "NUMHIGHALARM"


def test_missing_key_is_drawn_failed(fix, qtbot, tmp_path, caplog):
    with caplog.at_level(logging.WARNING):
        w = _build(tmp_path, qtbot, {"dbkey": "NOSUCHKEY"})
    assert "is not in the database" in caplog.text
    assert "XXX" in _texts(w)


def test_option_named_like_a_widget_method_cannot_replace_it(fix, qtbot,
                                                             tmp_path):
    d = tmp_path / "instruments"
    d.mkdir()
    text = (CORPUS / "valid" / "minimal.yaml").read_text()
    text = text.replace("  - {name: dbkey, kind: fixkey, default: OILP1}",
                        "  - {name: dbkey, kind: fixkey, default: NUMOK}\n"
                        "  - {name: update, kind: boolean, default: true}")
    text = text.replace("fill: ink.primary}",
                        "fill: ink.primary, visible_if: update}")
    (d / "m.yaml").write_text(text)
    (type_name,) = instrument_table.load_descriptions(str(tmp_path))
    w = factory.create_instrument(None, {"type": type_name, "options": {}})
    qtbot.addWidget(w)
    w.update = False                    # apply_options' setattr
    assert callable(w.update)
    assert w.options["update"] is False
    assert w.display_list()["ops"] == []


def test_widget_paints_and_grabs(fix, qtbot, tmp_path):
    w = _build(tmp_path, qtbot, {"dbkey": "NUMOK"})
    w.show()
    qtbot.waitExposed(w)
    img = w.grab().toImage()
    assert not img.isNull() and img.pixelColor(100, 3) != QColor("#000000")


def test_paint_failure_shows_the_placeholder(fix, qtbot, tmp_path, caplog,
                                             monkeypatch):
    """INSD-EVAL-004: an evaluation past its bounds paints the placeholder."""
    w = _build(tmp_path, qtbot, {"dbkey": "NUMOK"})

    def boom(*a, **k):
        raise ev.EvaluationLimit("too many")
    monkeypatch.setattr(ev, "evaluate", boom)
    drawn = []
    import pyefis.instruments.described.widget as wmod
    monkeypatch.setattr(wmod, "paint_invalid",
                        lambda p, *a: drawn.append(a))
    with caplog.at_level(logging.ERROR):
        w.grab()
    assert drawn and drawn[0][-1] == "B5"
    assert INVALID_TEXT in caplog.text


# --------------------------------------------------------------------------
# The painter
# --------------------------------------------------------------------------

class _Recorder(QPainter):
    def __init__(self, dev):
        super().__init__(dev)
        self.calls = []

    def drawArc(self, rect, start, span):
        self.calls.append(("arc", start, span, self.pen().color().alpha()))
        super().drawArc(rect, start, span)

    def drawText(self, *args):
        self.calls.append(("text", args[-1], self.pen().color().name()))
        super().drawText(*args)


def test_painter_converts_angles_and_alpha(qtbot):
    img = QImage(100, 100, QImage.Format.Format_ARGB32)
    p = _Recorder(img)
    paint.paint(p, {"ops": [
        {"arc": {"cx": 50, "cy": 50, "r": 40, "start": -135, "sweep": 90,
                 "stroke": "#ff000066", "width": 2}},
        {"text": {"x": 50, "y": 50, "text": "<b>x</b>", "font": "DejaVu Sans",
                  "size": 10, "fill": "#00ff00", "anchor": "middle"}}]})
    p.end()
    # 12 o'clock -135 clockwise is Qt's 225; a clockwise sweep is negative.
    assert p.calls[0] == ("arc", 225 * 16, -90 * 16, 0x66)
    assert p.calls[1] == ("text", "<b>x</b>", "#00ff00")


def test_painter_draws_every_case(qtbot):
    """Every case's list, curves and gradients included (INS14)."""
    for case in MANIFEST["cases"]:
        dl = json.loads((CORPUS / case["file"]).read_text())["expect"]
        assert paint.unsupported(dl) is None, case["file"]
        img = QImage(int(dl["width"]), int(dl["height"]),
                     QImage.Format.Format_ARGB32)
        p = QPainter(img)
        paint.paint(p, dl)
        p.end()


def test_a_list_the_painter_cannot_draw_shows_the_placeholder(
        fix, qtbot, tmp_path, caplog, monkeypatch):
    """Never a partial drawing: an op kind this painter has no case for (a
    newer format's) paints the placeholder and says why."""
    w = _build(tmp_path, qtbot, {"dbkey": "NUMOK"})
    real = ev.evaluate

    def newer(*a, **k):
        dl = real(*a, **k)
        dl["ops"].append({"blob": {"from": "draw[9]"}})
        return dl
    monkeypatch.setattr(ev, "evaluate", newer)
    import pyefis.instruments.described.widget as wmod
    drawn, painted = [], []
    monkeypatch.setattr(wmod, "paint_invalid", lambda p, *a: drawn.append(a))
    monkeypatch.setattr(paint, "paint_ops", lambda *a: painted.append(a))
    with caplog.at_level(logging.ERROR):
        w.grab()
    assert drawn and not painted
    assert "cannot draw the 'blob' op (draw[9]) yet" in caplog.text


def test_unsupported_names_the_first_op_it_cannot_draw():
    assert paint.unsupported({"ops": [
        {"line": {"x1": 0, "y1": 0, "x2": 1, "y2": 1, "stroke": "#ffffff"}},
        {"blob": {"from": "draw[1]"}}]}) == "the 'blob' op (draw[1])"
    assert paint.unsupported({"ops": [
        {"curve": {"d": "M 0 0 L 1 1", "stroke": "#ffffff"}},
        {"circle": {"cx": 1, "cy": 1, "r": 1, "fill": {
            "linear": [0, 0, 1, 0],
            "stops": [[0, "#000000"], [1, "#ffffff"]]}}}]}) is None


# --------------------------------------------------------------------------
# The painter: curve, gradients, weight (INS14, art spec sections 3 and 4)
# --------------------------------------------------------------------------

def _draw(ops, w=100, h=100):
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor("#000000"))
    p = QPainter(img)
    paint.paint(p, {"ops": ops})
    p.end()
    return img


def _rgb(img, x, y):
    c = img.pixelColor(x, y)
    return (c.red(), c.green(), c.blue())


def test_curve_draws_every_command():
    """M, L, C, Q and Z: a filled shape whose cubic and quadratic sides
    bulge out past the straight chords between their end points."""
    img = _draw([{"curve": {
        "d": "M 10 50 C 10 0 90 0 90 50 Q 50 100 10 50 Z",
        "fill": "#ffffff"}}])
    assert _rgb(img, 50, 50) == (255, 255, 255)
    assert _rgb(img, 50, 20) == (255, 255, 255)    # inside the cubic's bulge
    assert _rgb(img, 50, 70) == (255, 255, 255)    # inside the quad's bulge
    assert _rgb(img, 50, 5) == (0, 0, 0)
    assert _rgb(img, 50, 85) == (0, 0, 0)


def test_curve_path_parses_the_grammar_and_closes():
    path = paint.curve_path("M 0 0 L 10 0 L 10 10 Z M 20 20 L 30 20 L 30 30")
    assert path.elementCount() == 7          # Z adds the closing line
    assert path.elementAt(3).x == 0 and path.elementAt(3).y == 0


def test_curve_fill_rule():
    """Two nested squares drawn the same way round: nonzero fills the hole,
    evenodd leaves it."""
    d = ("M 10 10 L 90 10 L 90 90 L 10 90 Z "
         "M 30 30 L 70 30 L 70 70 L 30 70 Z")
    nonzero = _draw([{"curve": {"d": d, "fill": "#ffffff",
                                "fill_rule": "nonzero"}}])
    evenodd = _draw([{"curve": {"d": d, "fill": "#ffffff",
                                "fill_rule": "evenodd"}}])
    assert _rgb(nonzero, 50, 50) == (255, 255, 255)
    assert _rgb(evenodd, 50, 50) == (0, 0, 0)
    assert _rgb(evenodd, 20, 50) == (255, 255, 255)


class _PenRecorder(QPainter):
    def __init__(self, dev):
        super().__init__(dev)
        self.pens, self.fonts = [], []

    def drawPath(self, path):
        self.pens.append(QPen(self.pen()))
        super().drawPath(path)

    def drawText(self, *args):
        self.fonts.append(QFont(self.font()))
        super().drawText(*args)


@pytest.mark.parametrize("cap,join,qcap,qjoin", [
    ("butt", "miter", Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.SvgMiterJoin),
    ("round", "round", Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin),
    ("square", "bevel", Qt.PenCapStyle.SquareCap,
     Qt.PenJoinStyle.BevelJoin)])
def test_curve_cap_and_join(cap, join, qcap, qjoin):
    img = QImage(50, 50, QImage.Format.Format_ARGB32)
    p = _PenRecorder(img)
    paint.paint(p, {"ops": [{"curve": {
        "d": "M 5 5 L 40 5 L 5 40", "stroke": "#ffffff", "width": 3,
        "dash": [6, 3], "cap": cap, "join": join}}]})
    p.end()
    (pen,) = p.pens
    assert pen.capStyle() == qcap and pen.joinStyle() == qjoin
    assert pen.miterLimit() == 4 and pen.widthF() == 3
    assert pen.dashPattern() == [2.0, 1.0]       # in units of the width


@pytest.mark.parametrize("ratio,bevelled", [(3.5, False), (4.5, True)])
def test_a_miter_past_svgs_limit_is_bevelled(ratio, bevelled):
    """SVG's miter limit 4: a corner whose miter length is ``ratio`` stroke
    widths (1 / sin of half its angle) keeps its point under 4 and is cut to
    a bevel past it, as a browser draws it. Qt's own MiterJoin would clip
    the point instead."""
    half = math.asin(1 / ratio)
    h = 80 * math.tan(half)
    img = _draw([{"curve": {"d": f"M 10 {100 - h:.2f} L 90 100 L 10 "
                                 f"{100 + h:.2f}",
                            "stroke": "#ffffff", "width": 6}}], 200, 200)
    tip = max(x for x in range(200) if img.pixelColor(x, 100).red() > 127)
    # The miter's point is at 90 + 3 ratio; a bevel ends within a pixel of
    # the corner.
    if bevelled:
        assert tip <= 91
    else:
        assert tip >= 90 + 3 * ratio - 3


def test_a_zero_width_stroke_draws_nothing():
    """SVG draws no outline at width 0; Qt's zero-width pen is a 1 px line."""
    img = _draw([{"line": {"x1": 10, "y1": 50, "x2": 90, "y2": 50,
                           "stroke": "#ffffff", "width": 0}},
                 {"curve": {"d": "M 10 20 L 90 20", "stroke": "#ffffff",
                            "width": 0}}])
    assert _rgb(img, 50, 50) == (0, 0, 0)
    assert _rgb(img, 50, 20) == (0, 0, 0)


def test_linear_gradient_fill_pads_past_its_ends():
    img = _draw([{"rect": {"x": 0, "y": 0, "w": 100, "h": 100, "fill": {
        "linear": [25, 0, 75, 0],
        "stops": [[0, "#000000"], [1, "#ffffff"]]}}}])
    assert _rgb(img, 5, 50) == (0, 0, 0)            # pad before the start
    assert _rgb(img, 95, 50) == (255, 255, 255)     # pad past the end
    mid = _rgb(img, 50, 50)[0]
    assert 120 <= mid <= 136
    assert _rgb(img, 50, 5) == _rgb(img, 50, 95)    # constant across y


def test_equal_offsets_make_a_hard_edge():
    """[0.5, red-free grey] then [0.5, white]: SVG's hard edge. Qt keeps one
    stop per offset, so without the nudge the first colour would vanish."""
    img = _draw([{"rect": {"x": 0, "y": 0, "w": 100, "h": 100, "fill": {
        "linear": [0, 0, 100, 0],
        "stops": [[0, "#404040"], [0.5, "#404040"], [0.5, "#ffffff"],
                  [1, "#ffffff"]]}}}])
    assert _rgb(img, 45, 50) == (64, 64, 64)
    assert _rgb(img, 55, 50) == (255, 255, 255)


def test_stop_offsets_are_distinct_and_in_range():
    assert paint.stop_offsets([0, 0.5, 0.5, 1]) == [0, 0.5, 0.5 + 1e-6, 1]
    out = paint.stop_offsets([0, 1, 1])
    assert out[-1] == 1 and out[1] == pytest.approx(1 - 1e-6) and out[0] == 0
    assert paint.stop_offsets([0, 0]) == [0, 1e-6]


def test_radial_gradient_under_a_matrix_is_elliptical():
    """radial [0, 0, 1] under matrix [40, 0, 0, 20, 50, 50]: an ellipse
    40 wide and 20 tall about (50, 50). Points 30 px out along x are inside
    it; 30 px out along y are past its edge, where the pad holds the last
    stop."""
    img = _draw([{"rect": {"x": 0, "y": 0, "w": 100, "h": 100, "fill": {
        "radial": [0, 0, 1], "matrix": [40, 0, 0, 20, 50, 50],
        "stops": [[0, "#ffffff"], [1, "#000000"]]}}}])
    assert _rgb(img, 50, 50)[0] >= 245
    # Half the radius along each axis is the same level: 20 px out along x,
    # 10 px out along y.
    assert abs(_rgb(img, 70, 50)[0] - _rgb(img, 50, 60)[0]) <= 8
    assert 100 <= _rgb(img, 70, 50)[0] <= 140
    assert _rgb(img, 80, 50)[0] > 30                 # 0.75 along x: inside
    assert _rgb(img, 50, 80) == (0, 0, 0)           # 1.5 along y: padded


def test_gradient_stroke_and_alpha_stops():
    img = _draw([{"curve": {"d": "M 0 50 L 100 50", "width": 10, "stroke": {
        "linear": [0, 0, 100, 0],
        "stops": [[0, "#ffffff"], [1, "#ffffff00"]]}}}])
    assert _rgb(img, 2, 50)[0] >= 245
    assert _rgb(img, 98, 50)[0] <= 10
    assert _rgb(img, 50, 30) == (0, 0, 0)


@pytest.mark.parametrize("kind,body", [
    ("circle", {"cx": 50, "cy": 50, "r": 45}),
    ("polygon", {"points": [[5, 5], [95, 5], [95, 95], [5, 95]]})])
def test_gradient_fill_on_each_paintable_kind(kind, body):
    img = _draw([{kind: {**body, "fill": {
        "linear": [0, 0, 100, 0],
        "stops": [[0, "#000000"], [1, "#ffffff"]]}}}])
    assert _rgb(img, 20, 50)[0] < _rgb(img, 50, 50)[0] < _rgb(img, 80, 50)[0]


def test_text_weight():
    img = QImage(100, 50, QImage.Format.Format_ARGB32)
    p = _PenRecorder(img)
    base = {"x": 5, "y": 30, "text": "OIL", "font": "DejaVu Sans",
            "size": 20, "fill": "#ffffff", "anchor": "start"}
    paint.paint(p, {"ops": [{"text": {**base, "weight": "bold"}},
                            {"text": {**base, "weight": "normal"}},
                            {"text": base}]})
    p.end()
    assert [f.bold() for f in p.fonts] == [True, False, False]


# --------------------------------------------------------------------------
# The art cache (INS14, art spec section 8, INSA-PAINT-001)
# --------------------------------------------------------------------------

def _art_widget(tmp_path, qtbot, fix):
    w = _build(tmp_path, qtbot, {"dbkey": "NUMOK"}, "valid/art_face.yaml")
    assert isinstance(w, DescribedInstrument)
    w.resize(300, 300)
    return w


def _frame(w):
    img = QImage(w.width(), w.height(), QImage.Format.Format_ARGB32)
    img.fill(QColor("#000000"))
    w.render(img, flags=QWidget.RenderFlag(0))
    return img


def test_art_is_drawn_once_and_a_value_change_does_not_redraw_it(
        fix, qtbot, tmp_path):
    """INSA-PAINT-001: the value, every flag and the theme leave the art
    image alone; the live parts still follow the value."""
    w = _art_widget(tmp_path, qtbot, fix)
    first = _frame(w)
    assert w.art_renders == 1
    image = w._art.image
    fix.db.set_value("NUMOK", 88.0)
    moved = _frame(w)
    assert "088" in _texts(w) and moved != first
    item = fix.db.get_item("NUMOK")
    for flag in ("old", "bad", "fail", "annunciate"):
        setattr(item, flag, True)
        _frame(w)
        setattr(item, flag, False)
    w.theme = {"ink.primary": "#123456", "surface.base": "#654321"}
    _frame(w)
    assert w.art_renders == 1 and w._art.image is image


@pytest.mark.parametrize("change", ["span", "visible_if", "font_family",
                                    "description"])
def test_what_the_art_reads_redraws_it(change, fix, qtbot, tmp_path):
    w = _art_widget(tmp_path, qtbot, fix)
    _frame(w)
    if change == "span":
        w.resize(240, 300)
    elif change == "visible_if":
        w.show_art = False
    elif change == "font_family":
        w.font_family = "DejaVu Sans Mono"
    else:
        w.doc = dict(w.doc)
    _frame(w)
    hidden = change == "visible_if"
    assert w.art_renders == (1 if hidden else 2)
    assert (w._art.ops == []) == hidden


def test_the_cached_frame_matches_painting_the_whole_list(
        fix, qtbot, tmp_path):
    """Drawing the art from its image changes when it is drawn, not what is
    drawn: the frame matches the whole list painted straight through, in
    every quality state (INSA-B7-001's painter half)."""
    w = _art_widget(tmp_path, qtbot, fix)
    item = fix.db.get_item("NUMOK")
    for flag in (None, "old", "bad", "fail"):
        if flag:
            setattr(item, flag, True)
        # Both frames through a plain QPainter on an image: QWidget.render
        # rasterises text differently under a subpixel fontconfig (Ubuntu's),
        # with or without art, which is not what this compares.
        cached = QImage(300, 300, QImage.Format.Format_ARGB32)
        cached.fill(QColor("#000000"))
        p = QPainter(cached)
        w.paint_frame(p)
        p.end()
        direct = QImage(300, 300, QImage.Format.Format_ARGB32)
        direct.fill(QColor("#000000"))
        p = QPainter(direct)
        paint.paint(p, w.display_list())
        p.end()
        worst = max(abs(a - b) for a, b in zip(
            _bytes(cached), _bytes(direct)))
        assert worst <= 2, (flag, worst)
        if flag:
            setattr(item, flag, False)
    assert w.art_renders == 1


def _bytes(img):
    img = img.convertToFormat(QImage.Format.Format_ARGB32)
    return bytes(img.constBits().asarray(img.sizeInBytes()))


def test_an_art_evaluation_past_its_bounds_shows_the_placeholder(
        fix, qtbot, tmp_path, monkeypatch, caplog):
    """A curve point past 99999.99 px (B5 at run time): the placeholder, and
    the failed evaluation is kept rather than retried every frame."""
    w = _art_widget(tmp_path, qtbot, fix)
    calls = []

    def boom(*a, **k):
        calls.append(a)
        raise ev.EvaluationLimit("a curve point past 99999.99 px")
    monkeypatch.setattr(ev, "evaluate_art", boom)
    import pyefis.instruments.described.widget as wmod
    drawn = []
    monkeypatch.setattr(wmod, "paint_invalid", lambda p, *a: drawn.append(a))
    with caplog.at_level(logging.ERROR):
        _frame(w)
        _frame(w)
    assert len(drawn) == 2 and drawn[0][-1] == "B5"
    assert len(calls) == 1 and w.art_renders == 0


# --------------------------------------------------------------------------
# The static cache (INS20, art spec section 8)
# --------------------------------------------------------------------------

VALID = [c["file"] for c in MANIFEST["descriptions"] if c["expect"] == "valid"]


def _corpus_widget(qtbot, name, span=(240, 200)):
    """A corpus file's widget with every key option on NUMOK, which carries
    all four limits."""
    doc, refusals = idesc.parse((CORPUS / name).read_bytes())
    assert not refusals
    keys = {o["name"]: "NUMOK" for o in doc.get("options") or []
            if o["kind"] == "fixkey"}
    w = DescribedInstrument(None, doc, options=keys)
    qtbot.addWidget(w)
    w.resize(*span)
    return w


def _cached_frame(w):
    img = QImage(w.width(), w.height(), QImage.Format.Format_ARGB32)
    img.fill(QColor("#000000"))
    p = QPainter(img)
    w.paint_frame(p)
    p.end()
    return img


def _direct_frame(w, dl):
    """The frame as drawn before INS20: the art from its image (INS14), then
    every other op of the list straight through."""
    img = QImage(w.width(), w.height(), QImage.Format.Format_ARGB32)
    img.fill(QColor("#000000"))
    p = QPainter(img)
    art = w._art_image()
    if art is not None:
        p.drawImage(0, 0, art)
    paint.paint_ops(p, dl["ops"][len(w._art.ops):])
    p.end()
    return img


_QUALITY = (None, "old", "bad", "fail", "annunciate")


@pytest.mark.parametrize("name", VALID)
def test_the_split_list_is_the_whole_list_in_every_quality_state(
        name, fix, qtbot):
    """The art, the static parts below and above the value-bound run and the
    run itself, concatenated, are exactly the list evaluated in one piece:
    every valid corpus file, every quality state, two values."""
    w = _corpus_widget(qtbot, name)
    item = fix.db.get_item("NUMOK")
    for flag in _QUALITY:
        if flag:
            setattr(item, flag, True)
        for value in (50.91, 97.0):
            fix.db.set_value("NUMOK", value)
            whole = ev.evaluate(w.doc, w.options, w.state,
                                (w.width(), w.height()),
                                font_family=w.font_family, theme=w.theme)
            assert w.display_list() == whole, (flag, value)
        if flag:
            setattr(item, flag, False)


# Compositing an image rounds where translucent paint stacks: a dimmed band
# (lost), or antialiased glyph edges over a transparent part of the image,
# round by 1 of 255. Where many identical antialiased shapes stack on the same
# pixels, drawn straight through each edge pixel is blended once per shape in
# 8 bits, from the image once, and the difference grows with the stack. Two
# corpus files stack by construction, at 240 x 200: max_elements 255 circles
# on one spot (up to 5 of 255 on 8 pixels), and drawing_cost_limits 63 texts
# on one line (up to 20 of 255 on under 800 pixels, of 48000).
ROUNDING = 1
_STACKED = {"valid/max_elements.yaml": (5, 16),
            "valid/drawing_cost_limits.yaml": (20, 800)}


@pytest.mark.parametrize("name", VALID)
def test_cached_and_uncached_frames_match_in_every_quality_state(
        name, fix, qtbot):
    """INSA-PAINT-002: drawing the static parts from their images changes
    when they are drawn, not what is drawn. Every valid corpus file, in
    every quality state, matches the frame drawn before INS20 to within
    the rounding of a composited image: 1 of 255 where translucent paint
    meets transparency, more only where a file stacks many identical
    antialiased shapes on the same pixels."""
    w = _corpus_widget(qtbot, name)
    item = fix.db.get_item("NUMOK")
    worst, pixels = {}, {}
    for flag in _QUALITY:
        if flag:
            setattr(item, flag, True)
        cached = _bytes(_cached_frame(w))
        direct = _bytes(_direct_frame(w, w.display_list()))
        worst[flag] = max((abs(a - b) for a, b in zip(cached, direct)),
                          default=0)
        pixels[flag] = sum(cached[i:i + 4] != direct[i:i + 4]
                           for i in range(0, len(cached), 4))
        if flag:
            setattr(item, flag, False)
    most, count = _STACKED.get(name, (ROUNDING, 2000))
    assert max(worst.values()) <= most and max(pixels.values()) <= count, \
        (worst, pixels)


def test_the_static_images_are_drawn_once_per_key(fix, qtbot):
    """INSA-PAINT-002: a value change evaluates and paints only the run: the
    static images are not redrawn, and the frame still follows the value."""
    w = _corpus_widget(qtbot, "valid/oil_pressure_dial.yaml")
    first = _cached_frame(w)
    assert w.static_renders == 1
    under = w._static.under_image
    assert under is not None and w._static.over_image is None
    for value in (12.0, 88.0, 97.5):
        fix.db.set_value("NUMOK", value)
        assert _cached_frame(w) != first
    item = fix.db.get_item("NUMOK")
    item.bad = True                     # bad colours only the run
    _cached_frame(w)
    assert w.static_renders == 1 and w._static.under_image is under


def _set_limit(fix):
    fix.db.get_item("NUMOK").set_aux_value("lowWarn", 30)


_REDRAWS = {
    "span": lambda w, fix: w.resize(260, 200),
    "option": lambda w, fix: setattr(w, "show_bands", False),
    "theme": lambda w, fix: setattr(w, "theme", {"ink.primary": "#123456"}),
    "font_family": lambda w, fix: setattr(w, "font_family",
                                          "DejaVu Sans Mono"),
    "description": lambda w, fix: setattr(w, "doc", dict(w.doc)),
    "fail": lambda w, fix: setattr(fix.db.get_item("NUMOK"), "fail", True),
    "old": lambda w, fix: setattr(fix.db.get_item("NUMOK"), "old", True),
    "annunciate": lambda w, fix: setattr(fix.db.get_item("NUMOK"),
                                         "annunciate", True),
    "limit": lambda w, fix: _set_limit(fix),
}


@pytest.mark.parametrize("change", sorted(_REDRAWS))
def test_what_the_static_parts_read_redraws_them(change, fix, qtbot):
    """Everything the static elements read but the value is in the key:
    each change below draws the images again, and the frame matches the
    whole list painted straight through after it."""
    w = _corpus_widget(qtbot, "valid/oil_pressure_dial.yaml")
    _cached_frame(w)
    _REDRAWS[change](w, fix)
    cached = _bytes(_cached_frame(w))
    assert w.static_renders == 2
    direct = _bytes(_direct_frame(w, w.display_list()))
    assert cached == direct


def test_on_fail_is_drawn_above_the_run_only_while_lost(fix, qtbot):
    """The OFF flag is the oil dial's only static element above its run: it
    has an image only while the key is failed, and the run (the red XXX)
    is drawn beneath it."""
    w = _corpus_widget(qtbot, "valid/oil_pressure_dial.yaml")
    _cached_frame(w)
    assert w._static.over == []
    fix.db.get_item("NUMOK").fail = True
    _cached_frame(w)
    assert [o["text"]["text"] for o in w._static.over if "text" in o] == [
        "OFF"]
    assert w._static.over_image is not None


def test_a_static_evaluation_past_its_bounds_shows_the_placeholder(
        fix, qtbot, monkeypatch):
    """The whole list keeps the evaluator's op bound when it is split, and
    a failed static evaluation is kept rather than retried every frame."""
    w = _corpus_widget(qtbot, "valid/oil_pressure_dial.yaml")
    import pyefis.instruments.described.widget as wmod
    drawn = []
    monkeypatch.setattr(wmod, "paint_invalid", lambda p, *a: drawn.append(a))
    monkeypatch.setattr(ev, "MAX_OPS", 20)
    _cached_frame(w)
    assert drawn and drawn[-1][-1] == "B5"
    calls = []
    real = ev.evaluate

    def counting(*a, **k):
        calls.append(k.get("elements"))
        return real(*a, **k)
    monkeypatch.setattr(ev, "MAX_OPS", 4096)
    w._static = None
    monkeypatch.setattr(ev, "evaluate", counting)
    _cached_frame(w)
    _cached_frame(w)
    start, stop, count = ev.runs(w.doc)
    assert calls == [range(0, start), range(stop, count),
                     range(start, stop), range(start, stop)]
