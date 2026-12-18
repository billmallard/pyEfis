"""Loading, building and painting described instruments (INS9)."""

import json
import logging
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PyQt6.QtGui import QColor, QImage, QPainter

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


# The cases whose lists hold a curve op or a gradient paint (INS13), which this
# painter does not draw until INS14. That item empties this set.
NOT_YET_PAINTED = {"cases/art_live.json", "cases/art_fail.json",
                   "cases/art_wide_span.json", "cases/curve_live.json",
                   "cases/curve_fail.json"}


def test_painter_draws_every_case(qtbot):
    painted = set()
    for case in MANIFEST["cases"]:
        dl = json.loads((CORPUS / case["file"]).read_text())["expect"]
        if paint.unsupported(dl):
            continue
        painted.add(case["file"])
        img = QImage(int(dl["width"]), int(dl["height"]),
                     QImage.Format.Format_ARGB32)
        p = QPainter(img)
        paint.paint(p, dl)
        p.end()
    assert {c["file"] for c in MANIFEST["cases"]} - painted == NOT_YET_PAINTED


def test_a_list_the_painter_cannot_draw_shows_the_placeholder(
        fix, qtbot, tmp_path, caplog, monkeypatch):
    """Never a partial drawing: until the painter draws curves and gradients
    (INS14), a description that needs them paints the placeholder and says
    why, and paint() is never called."""
    w = _build(tmp_path, qtbot, {"dbkey": "NUMOK"}, "valid/art_face.yaml")
    assert isinstance(w, DescribedInstrument)
    assert paint.unsupported(w.display_list()) == "a gradient fill (art[0])"
    import pyefis.instruments.described.widget as wmod
    drawn, painted = [], []
    monkeypatch.setattr(wmod, "paint_invalid", lambda p, *a: drawn.append(a))
    monkeypatch.setattr(paint, "paint", lambda *a: painted.append(a))
    with caplog.at_level(logging.ERROR):
        w.grab()
    assert drawn and not painted
    assert "cannot draw a gradient fill (art[0]) yet" in caplog.text


def test_unsupported_names_the_first_op_it_cannot_draw():
    assert paint.unsupported({"ops": [
        {"line": {"x1": 0, "y1": 0, "x2": 1, "y2": 1, "stroke": "#ffffff"}},
        {"curve": {"d": "M 0 0 L 1 1", "stroke": "#ffffff",
                   "from": "draw[1]"}}]}) == "the 'curve' op (draw[1])"
    assert paint.unsupported({"ops": [
        {"circle": {"cx": 1, "cy": 1, "r": 1, "fill": "#ffffff"}}]}) is None
