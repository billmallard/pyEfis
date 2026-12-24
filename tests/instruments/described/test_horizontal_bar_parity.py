"""A described horizontal bar against HorizontalBar, op for op (INS9).

Both draw the same FIX key at 200x100. The shipped widget is recorded through
a QPainter subclass; the description is evaluated. Each state pins BOTH sides,
so a difference listed in docs/instrument_description_parity.md cannot drift
on either side without this going red. Where they agree is asserted as
agreement; every disagreement is one the INS8 ruling (Bill, 2026-11-26,
packet AER-6670) or the style contract makes on purpose.
"""

import pyavtools.fix as fixmod
import pytest

from pyefis.instruments import gauges
from tests.instruments.described import parity

RED, AMBER, YELLOW, GREEN = "#ff0000", "#ffaa00", "#ffff00", "#00ff00"
WHITE, GREY = "#ffffff", "#a0a0a4"
# The widget's bad number (helpers.SUSPECT_TAPE_COLOR, IFLAG2).
SUSPECT = "#ffb000"
# The widget's bad/fail/old colours (AbstractGauge *_bad_color).
DARK_RED, DARK_YELLOW, DARK_GREY = "#800000", "#808000", "#808080"
DIM = "66"


def _bar(red, caution, green):
    return [(0.0, 20.0, red), (20.0, 40.0, caution), (40.0, 160.0, green),
            (160.0, 180.0, caution), (180.0, 200.0, red)]


# key -> (widget summary, described summary)
EXPECTED = {
    "NUMOK": (
        {"bar": _bar(RED, YELLOW, GREEN), "indicator": (101.82, WHITE),
         "texts": [("OIL", WHITE), ("°C", WHITE), ("50.9", WHITE)]},
        {"bar": _bar(RED, AMBER, GREEN), "indicator": (101.82, WHITE),
         "texts": [("OIL", WHITE), ("degC", WHITE), ("50.9", WHITE)]}),
    "NUMHIGHALARM": (
        {"bar": _bar(RED, YELLOW, GREEN), "indicator": (190.38, WHITE),
         "texts": [("OIL", WHITE), ("°C", WHITE), ("95.2", RED)]},
        {"bar": _bar(RED, AMBER, GREEN), "indicator": (190.38, WHITE),
         "texts": [("OIL", WHITE), ("degC", WHITE), ("95.2", RED)]}),
    "NUMLOWWARN": (
        {"bar": _bar(RED, YELLOW, GREEN), "indicator": (36.92, WHITE),
         "texts": [("OIL", WHITE), ("°C", WHITE), ("18.5", YELLOW)]},
        {"bar": _bar(RED, AMBER, GREEN), "indicator": (36.92, WHITE),
         "texts": [("OIL", WHITE), ("degC", WHITE), ("18.5", AMBER)]}),
    "NUMANNUNCIATE": (
        {"bar": _bar(RED, YELLOW, GREEN), "indicator": (125.1, WHITE),
         "texts": [("OIL", RED), ("°C", RED), ("62.5", RED)]},
        {"bar": _bar(RED, AMBER, GREEN), "indicator": (125.1, WHITE),
         "texts": [("OIL", RED), ("degC", RED), ("62.5", RED)]}),
    "NUMBAD": (
        {"bar": _bar(DARK_RED, DARK_YELLOW, DARK_GREY),
         "indicator": (97.46, GREY),
         "texts": [("OIL", GREY), ("°C", GREY), ("48.7", SUSPECT)]},
        {"bar": _bar(RED, AMBER, GREEN), "indicator": (97.46, AMBER),
         "texts": [("OIL", WHITE), ("degC", WHITE), ("48.7", AMBER)]}),
    "NUMOLD": (
        {"bar": _bar(DARK_RED, DARK_YELLOW, DARK_GREY),
         "indicator": (0.0, GREY),
         "texts": [("OIL", GREY), ("°C", GREY), ("xxx", GREY)]},
        {"bar": _bar(RED + DIM, AMBER + DIM, GREEN + DIM), "indicator": None,
         "texts": [("OIL", WHITE), ("degC", WHITE), ("XXX", RED)]}),
    "NUMFAIL": (
        {"bar": _bar(DARK_RED, DARK_YELLOW, DARK_GREY),
         "indicator": (0.0, GREY),
         "texts": [("OIL", GREY), ("°C", GREY), ("xxx", GREY)]},
        {"bar": _bar(RED + DIM, AMBER + DIM, GREEN + DIM), "indicator": None,
         "texts": [("OIL", WHITE), ("degC", WHITE), ("XXX", RED)]}),
}


def _state(key):
    item = fixmod.db.get_item(key)
    return {"value": item.value, "old": item.old, "bad": item.bad,
            "fail": item.fail, "annunciate": item.annunciate,
            "aux": dict(item.aux)}


@pytest.mark.parametrize("key", list(EXPECTED))
def test_both_sides_per_state(key, fix, qtbot):
    """INSD-PAR-001: both sides pinned per state."""
    w = gauges.HorizontalBar(min_size=False)
    w.name = "OIL"
    w.setDbkey(key)
    qtbot.addWidget(w)
    w.resize(*parity.SPAN)
    w.show()
    qtbot.waitExposed(w)
    widget = parity.summary_widget(parity.record_horizontal_bar(w))
    described = parity.summary_described(parity.described_ops(_state(key)))
    want_widget, want_described = EXPECTED[key]
    assert widget == want_widget
    assert described == want_described


@pytest.mark.parametrize("key", ["NUMOK", "NUMHIGHALARM", "NUMLOWWARN",
                                 "NUMANNUNCIATE"])
def test_live_geometry_agrees(key):
    """INSD-PAR-001: wherever the value is live, the two draw the same bar runs and put the
    indicator at the same x; only the caution hue and the units text differ."""
    widget, described = EXPECTED[key]
    assert [r[:2] for r in widget["bar"]] == [r[:2] for r in described["bar"]]
    assert widget["indicator"][0] == described["indicator"][0]
    assert [t for t, _ in widget["texts"]][2] == \
        [t for t, _ in described["texts"]][2]
