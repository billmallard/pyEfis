"""QUICK6 (AER-9706): the capability inventory, the results tables, and the
builder probe on the offscreen platform."""

import importlib.util
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _load(name, *parts):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *parts))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


inventory = _load("quick6_inventory", "tools", "quick6", "inventory.py")
make_tables = _load("quick6_make_tables", "docs", "perf", "quick6", "make_tables.py")


def _run_inventory(src, capsys):
    old = sys.argv
    sys.argv = ["inventory.py", str(src)]
    try:
        inventory.main()
    finally:
        sys.argv = old
    return capsys.readouterr().out


def test_inventory_counts_a_file_once_per_row(tmp_path, capsys):
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.py").write_text("p.drawText(0, 0, 'x')\np.drawText(1, 1, 'y')\n"
                              "p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)\n")
    (src / "b.py").write_text("# p.drawText is only a comment here\n")
    out = _run_inventory(src, capsys)
    assert "| D1 | Text drawn with QPainter | 1 |" in out
    assert "| D6 | Composition modes | 1 |" in out
    assert "| S1 | OpenGL surface: QOpenGLWidget | 0 |" in out


def test_inventory_covers_every_qt_class_in_src(capsys):
    # the record says no Qt class in src/ is left without a row
    out = _run_inventory(os.path.join(ROOT, "src"), capsys)
    table = out.split("## Every Qt class", 1)[1]
    uncovered = [line for line in table.splitlines() if line.endswith("| - |")]
    assert uncovered == [], (
        "Qt classes in src/ with no QUICK6 capability row: add each to CLASS_ROW or ROWS in "
        "tools/quick6/inventory.py (and a row in docs/perf/quick6/README.md if it is new): %s" % uncovered)


def test_make_tables_marks_failures_and_skips_absent_columns(tmp_path, capsys):
    bl = tmp_path / "bl"
    pi = tmp_path / "pi"
    bl.mkdir()
    pi.mkdir()
    recs = [{"case": "effects", "check": "blur", "ok": True, "detail": "43"},
            {"case": "effects", "summary": True, "platform": "xcb", "pyqt": "6.8.0",
             "qt": "6.8.1", "backend": "(default)", "render_loop": "(default)"}]
    (bl / "x11-effects.jsonl").write_text("\n".join(json.dumps(r) for r in recs))
    bad = [dict(recs[0], ok=False), dict(recs[1], platform="eglfs")]
    (pi / "eglfs-effects.jsonl").write_text("\n".join(json.dumps(r) for r in bad))
    old = sys.argv
    sys.argv = ["make_tables.py", str(bl), str(pi)]
    try:
        make_tables.main()
    finally:
        sys.argv = old
    out = capsys.readouterr().out
    assert "| Check | Beelink X11 | Pi eglfs |" in out
    assert "| blur | pass | **FAIL** |" in out


def test_builder_probe_runs_on_the_offscreen_platform(tmp_path):
    pytest.importorskip("PyQt6.QtQuick")
    pytest.importorskip("OpenGL")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QUICK6_TMP=str(tmp_path))
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "quick6", "probe.py"), "builder"],
                       capture_output=True, text=True, timeout=120, env=env)
    lines = [json.loads(line) for line in r.stdout.splitlines() if line.startswith("{")]
    summary = [x for x in lines if x.get("summary")]
    assert summary, r.stdout + r.stderr
    failed = [x["check"] for x in lines if not x.get("summary") and not x["ok"]]
    # the software back end draws everything the builder probe uses
    assert failed == [], failed
    assert summary[0]["platform"] == "offscreen"
