#  SPDX-License-Identifier: GPL-2.0-or-later
"""The standby knob's tuning rules (TESS6, AER-7228; Bill's rulings on
AER-7241): live tuning, outer ring 1 MHz wrapping at the band edges, inner
knob one channel wrapping inside the MHz, 25 or 8.33 kHz channels, and a
fast spin that never steps from the radio's lagging report."""

import pytest

from pyefis.instruments.gauges import radio_tuning as rt
from pyefis.instruments.gauges.radio_tuning import Tuner


def khz(t):
    return t.target_khz


def test_25_khz_grid_has_40_channels_a_mhz():
    offs = rt.channel_offsets(rt.SPACING_25)
    assert len(offs) == 40 and offs[:3] == (0, 25, 50) and offs[-1] == 975


def test_833_grid_steps_through_the_icao_channel_names():
    offs = rt.channel_offsets(rt.SPACING_833)
    assert len(offs) == 160
    assert offs[:9] == (0, 5, 10, 15, 25, 30, 35, 40, 50)
    assert offs[-1] == 990
    # No raw 8.333 kHz frequencies, and no name ending in 20, 45, 70 or 95.
    assert all(o % 5 == 0 and o % 25 != 20 for o in offs)


def test_unknown_spacing_is_refused():
    with pytest.raises(ValueError):
        rt.channel_offsets(12.5)


def test_inner_knob_wraps_inside_the_mhz():
    t = Tuner()
    t.detent(0.0, 122.975, inner=1)
    assert khz(t) == 122000
    t.detent(0.1, 122.975, inner=-1)
    assert khz(t) == 122975


@pytest.mark.parametrize("start, outer, want", [
    (136.250, 1, 118250),     # 136 up wraps to 118 (Bill, AER-7241)
    (118.250, -1, 136250),    # 118 down wraps to 136
    (122.800, 3, 125800),
    (122.800, 19, 122800),    # 19 MHz is the whole band: back where it began
])
def test_outer_ring_steps_a_mhz_and_wraps_at_the_band_edges(start, outer, want):
    t = Tuner()
    t.detent(0.0, start, outer=outer)
    assert khz(t) == want


def test_833_inner_knob_steps_channel_names():
    t = Tuner(rt.SPACING_833)
    seen = []
    t.detent(0.0, 118.000, inner=1)
    seen.append(khz(t))
    for i in range(4):
        t.detent(0.1 * (i + 1), 118.000, inner=1)
        seen.append(khz(t))
    assert seen == [118005, 118010, 118015, 118025, 118030]
    t2 = Tuner(rt.SPACING_833)
    t2.detent(0.0, 118.990, inner=1)
    assert khz(t2) == 118000


def test_the_first_detent_seeds_from_the_report_on_the_grid():
    t = Tuner()
    t.detent(0.0, 122.8124, inner=1)      # snapped to 122.800, then one up
    assert khz(t) == 122825
    t833 = Tuner(rt.SPACING_833)
    t833.detent(0.0, 118.0069, inner=0, outer=1)  # nearest name 118.005
    assert khz(t833) == 119005


# --- the NAV band (NAVR3, pyEfis #763) -------------------------------------

def test_50_khz_grid_has_20_channels_a_mhz():
    offs = rt.channel_offsets(rt.SPACING_50)
    assert len(offs) == 20 and offs[:3] == (0, 50, 100) and offs[-1] == 950


def nav():
    return Tuner(rt.SPACING_50, rt.NAV_BAND)


def test_nav_inner_knob_steps_50_khz_and_wraps_inside_the_mhz():
    t = nav()
    t.detent(0.0, 113.900, inner=1)
    assert khz(t) == 113950
    t.detent(0.1, 113.900, inner=1)          # 113.95 up wraps to 113.00
    assert khz(t) == 113000
    t.detent(0.2, 113.900, inner=-1)
    assert khz(t) == 113950


@pytest.mark.parametrize("start, outer, want", [
    (117.950, 1, 108950),     # 117 up wraps to 108
    (108.100, -1, 117100),    # 108 down wraps to 117
    (110.300, 3, 113300),
    (110.300, 10, 110300),    # 10 MHz is the whole band
])
def test_nav_outer_ring_wraps_at_the_nav_band_edges(start, outer, want):
    t = nav()
    t.detent(0.0, start, outer=outer)
    assert khz(t) == want


def test_nav_seed_snaps_to_the_50_khz_grid():
    t = nav()
    t.detent(0.0, 113.92, inner=1)           # nearest channel 113.90
    assert khz(t) == 113950


@pytest.mark.parametrize("tuner, report, want", [
    (nav, 0.0, 108050),        # no frequency: from 108.00, one channel up
    (nav, 121.5, 117000),      # above the band: from 117.95, wraps in the MHz
    (Tuner, 0.0, 118025),      # the COM band the same way
])
def test_a_report_outside_the_band_seeds_from_the_nearer_edge(tuner, report, want):
    t = tuner()
    t.detent(0.0, report, inner=1)
    assert khz(t) == want


def test_a_fast_spin_lands_exactly_n_steps_from_the_start():
    """30 detents in 0.3 s, while the report never moves (it lags): the
    target is 30 channels on, the display never goes backwards, and the
    last target reaches the radio.  (40 would be a whole MHz, back to the
    start: the inner knob wraps.)"""
    t = Tuner()
    report = 122.000
    shown, sent = [], []
    now = 0.0
    for _ in range(30):
        t.detent(now, report, inner=1)
        shown.append(t.display_mhz(now, report))
        k = t.due(now)
        if k is not None:
            sent.append(k)
        now += 0.01
    # The spin stops: the knob wakes when the held-back send is due.
    now += t.next_wake(now)
    k = t.due(now)
    if k is not None:
        sent.append(k)
    assert khz(t) == 122000 + 30 * 25 == 122750
    assert all(b > a for a, b in zip(shown, shown[1:]))
    assert sent[-1] == 122750
    # Coalesced: about one send per 0.1 s, not one per detent.
    assert len(sent) <= 5


def test_sends_are_at_most_one_per_interval_and_the_last_always_goes():
    t = Tuner()
    t.detent(0.00, 122.8, inner=1)
    assert t.due(0.00) == 122825             # the first detent goes at once
    t.detent(0.02, 122.8, inner=1)
    t.detent(0.04, 122.8, inner=1)
    assert t.due(0.05) is None               # held back: inside the interval
    assert t.next_wake(0.05) == pytest.approx(0.05)
    assert t.due(0.10) == 122875             # the newest, not 122.850
    assert t.due(0.20) is None               # nothing new to send
    assert t.dirty is False


def test_the_display_returns_to_the_report_after_the_settle_time():
    t = Tuner()
    t.detent(0.0, 122.8, inner=2)
    assert t.due(0.0) == 122850
    assert t.display_mhz(0.5, 122.8) == pytest.approx(122.85)
    later = rt.SETTLE_S + 0.01
    assert t.display_mhz(later, 122.8) == pytest.approx(122.8)  # refused: report wins
    assert t.next_wake(later) is None


def test_after_the_settle_time_the_next_detent_seeds_from_the_report_again():
    # The radio took something else (or refused): the knob starts from what
    # the radio has, not from its own stale target.
    t = Tuner()
    t.detent(0.0, 122.8, inner=2)
    t.detent(rt.SETTLE_S + 0.5, 124.1, inner=1)
    assert khz(t) == 124125


def test_mid_edit_the_report_is_ignored():
    t = Tuner()
    t.detent(0.0, 122.8, inner=1)
    t.detent(0.2, 119.0, inner=1)      # a stale or foreign report mid-spin
    assert khz(t) == 122850


@pytest.mark.parametrize("previous, written", [
    ("", "1 SWAP"), (None, "1 SWAP"), ("9 SWAP", "10 SWAP"),
    ("-3 SWAP", "4 SWAP"), ("junk", "1 SWAP"), ("2147483647 SWAP", "1 SWAP"),
])
def test_command_line(previous, written):
    assert rt.command_line(previous, "SWAP") == written
