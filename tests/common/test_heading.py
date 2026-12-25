#  SPDX-License-Identifier: GPL-2.0-or-later
"""One heading formatter (BRF6, billmallard/pyEfis#787).

North read ``360`` on the ND, the map and the flight plan page but ``000`` on
the HSI and the autopilot HDG box, and the two HSI formatters disagreed (one
rounded, one truncated). Every heading readout now formats through
``pyefis.common.heading``; north reads ``360`` (Bill, 2026-12-25).

The autopilot HDG box and the map pointer banner need a live widget, so their
cases sit with their own tests (``test_autopilot_panel.py``,
``test_map_graphical_edit.py``).
"""

import pathlib
import re
from types import SimpleNamespace

import pytest

from pyefis.common.heading import heading_digits, heading_text
from pyefis.flightplan import hold, proc_load
from pyefis.flightplan import model as fp_model
from pyefis.instruments import hsi
from pyefis.instruments.flight_plan import FlightPlan
from pyefis.instruments.map import nd


def _fpl_brg(v):
    page = SimpleNamespace(_bridge=SimpleNamespace(available=True, magvar_or_none=lambda: 0.0))
    return FlightPlan._brg_text(page, v)


def _fpl_dtk(v):
    page = SimpleNamespace(_leg_in=lambda i: (v, 12.0))
    return FlightPlan._column_text(page, "DTK", 0, 0)


def _leg_label(v):
    # A heading-to-altitude leg with no altitude: "HDG 360°".
    return proc_load.leg_label(fp_model.Waypoint(id="", type="user", lat=0.0, lon=0.0,
                                                 pt="VA", crs=v, alt="")).removeprefix("HDG ")


# Every call site that does not need a live widget, with what it adds.
SITES = {
    "hsi readout box": (hsi._deg, "°"),
    "hsi heading display": (hsi.HeadingDisplay._fmt_heading, "°"),
    "nd": (nd._fmt_deg, ""),
    "fpl bearing": (_fpl_brg, "°"),
    "fpl dtk column": (_fpl_dtk, "°"),
    "hold course": (hold.course_text, "°"),
    "procedure leg label": (_leg_label, "°"),
}


@pytest.mark.parametrize("name", SITES)
@pytest.mark.parametrize("value", [359.6, 0.2, 0.0, 360.0])
def test_north_reads_360_at_every_call_site(name, value):
    fmt, suffix = SITES[name]
    assert fmt(value) == "360" + suffix


@pytest.mark.parametrize("name", SITES)
def test_every_call_site_rounds_the_same(name):
    fmt, suffix = SITES[name]
    for value, text in ((0.6, "001"), (5.0, "005"), (89.5, "090"), (359.4, "359")):
        assert fmt(value) == text + suffix, (value, fmt(value))


def test_helper():
    assert heading_digits(359.6) == heading_digits(0.2) == "360"
    assert heading_digits(-0.6) == "359"
    assert heading_text(91.4, "°T") == "091°T"
    with pytest.raises(ValueError):
        heading_digits(float("nan"))


def test_hsi_readout_box_unusable_value():
    assert hsi._deg(None) == "---°"
    assert hsi._deg(float("nan")) == "---°"


# A three-digit angle format outside the helper is a second heading formatter.
_FORMATTER = re.compile(r"""%03d°|:03\.0f\}°|% 360 or 360|:03d\}°""")


def test_no_other_heading_formatter_in_the_source():
    src = pathlib.Path(__file__).resolve().parents[2] / "src" / "pyefis"
    hits = [f"{p.relative_to(src)}:{n}"
            for p in src.rglob("*.py") if p.name != "heading.py"
            for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
            if _FORMATTER.search(line)]
    assert hits == []
