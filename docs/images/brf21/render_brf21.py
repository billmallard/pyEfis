"""Render the user-waypoint creator's VOR prompts (BRF21, AER-7926).

Run through pytest for the ``fix`` fixture; FONT_DIR registers fonts where
the system has none:

    LD_LIBRARY_PATH=<qt libs> QT_QPA_PLATFORM=offscreen PYTHONPATH=src:. \
        FONT_DIR=<dir of .ttf> python3 -m pytest docs/images/brf21/render_brf21.py \
        --no-cov -p no:cacheprovider -q
"""
import glob
import os

from PyQt6.QtGui import QFontDatabase

from tests.instruments.flight_plan import test_flight_plan as t

OUT = os.path.dirname(os.path.abspath(__file__))


def test_render(fix, qtbot, tmp_path):
    for f in glob.glob(os.path.join(os.environ.get("FONT_DIR", ""), "*.ttf")):
        QFontDatabase.addApplicationFont(f)
    w = t._radial_widget(fix, qtbot, tmp_path)
    w.resize(800, 480)
    w._show_fpl_base()
    w._open_entry({"kind": "append"})
    w._entry_tab = "User"
    w._open_user_wpt_creator()
    t._enter(w, "IDENT (BLANK=AUTO)", "XING")
    t._enter(w, "COMMENT", "")
    w._modal["value"] = "VTU"
    w.grab().save(os.path.join(OUT, "1-ref-vor.png"))
    w._modal_enter()
    t._enter(w, "RADIAL", "360")
    t._enter(w, "DIST NM (BLANK=CROSS RADIAL)", "")
    t._enter(w, "2ND VOR", "RZS")
    t._enter(w, "2ND RADIAL", "270")
    w.grab().save(os.path.join(OUT, "2-do-not-cross.png"))
    t._enter(w, "2ND RADIAL", "090")
    w.grab().save(os.path.join(OUT, "3-created.png"))
