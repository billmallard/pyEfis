#  SPDX-License-Identifier: GPL-2.0-or-later
"""Renders docs/images/procsel1/*.png (PROCSEL1, pyEfis #1160) at the
Beelink's Flight Plan pane size, 649 x 993: the PROC page just opened with
an approach loaded. Not collected by pytest (no test_ prefix); run it
explicitly, against the installed procedures and airports packs:

    PROCSEL1_PACKS=/data/makerplane-data PROCSEL1_OUT=<name>.png \\
    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python -m pytest \\
        tests/instruments/flight_plan/render_procsel1_evidence.py --no-cov -q

The plan is RZS -> KSBA. The approach loaded is KOXR's RNAV 07 via VTU,
which the pilot picked on the PROC page: KSBA codes an ``R07`` too, so the
coded ident alone does not say which airport's is loaded. Uses only what
``dev`` already has, so the same file renders the page before the change.
``EVIDENCE_FONT_DIR`` names a directory of .ttf files to register first.
"""

import glob
import os

import pytest
from PyQt6.QtGui import QFontDatabase

from pyefis.flightplan import fixbridge
from pyefis.flightplan import model as fp_model
from tests.instruments.flight_plan.test_proc_page import (  # noqa: F401  (fixture)
    _engine_loads, page)
from tests.instruments.flight_plan.test_segment_rows import _define

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "..", "docs", "images", "procsel1")
PACKS = os.environ.get("PROCSEL1_PACKS", "/data/makerplane-data")
RZS = fp_model.Waypoint("RZS", "vor", 34.50953, -119.77099)
KSBA = fp_model.Waypoint("KSBA", "airport", 34.42621, -119.84037)


@pytest.fixture()
def _segment_codes(fix):
    """The coded segment fields (FPLX7), defined before the bridge probes."""
    for key, dtype, blank in fixbridge.segment_code_key_specs():
        _define(fix, key, dtype, blank)


def test_render(_segment_codes, page, fix):
    for ttf in glob.glob(os.path.join(os.environ.get("EVIDENCE_FONT_DIR", ""), "*.ttf")):
        QFontDatabase.addApplicationFont(ttf)
    w = page
    w.procedures_db_path = os.path.join(PACKS, "procedures", "current", "procedures.sqlite")
    w.nasr_db_path = os.path.join(PACKS, "navdata", "current", "airports.sqlite")
    w._plan = fp_model.FlightPlan(waypoints=[RZS.copy(), KSBA.copy()])
    w._commit()
    _engine_loads(w, fix)
    w._open_proc_page("approach")
    w._proc_set_airport("KOXR")
    w._proc_pick("proc", w._ensure_procedure_index().find("KOXR", "approach", "R07"))
    w._proc_pick("transition", "VTU")
    w._proc_load()
    assert w._page == "fpl", w._proc and w._proc["message"]
    _engine_loads(w, fix)
    assert [(s.kind, s.ident, s.pid) for s in w._plan.segments if s.kind == "approach"] == [
        ("approach", "RNAV07.VTU", "R07")]
    w._footer_proc()
    os.makedirs(OUT, exist_ok=True)
    w.grab().save(os.path.join(OUT, os.environ.get("PROCSEL1_OUT", "proc_opened.png")))
