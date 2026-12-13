#  SPDX-License-Identifier: GPL-2.0-or-later
"""Live tuning of a COM radio's standby frequency from the knob (TESS6,
AER-7228).

Bill's rulings on AER-7241 (2026-12-03): on a real radio the knob only ever
edits the standby frequency, and the radio tunes as you turn.  The outer
ring steps 1 MHz and wraps at the band edges (136 up is 118, 118 down is
136); the inner knob steps one channel and wraps inside the MHz (122.975
up is 122.000).  Channel spacing is 25 kHz, or 8.33 kHz, where the inner
knob steps through the ICAO channel names (118.000, 118.005, 118.010,
118.015, 118.025, ...).

A fast spin is handled as a Garmin box handles it: the knob never steps
from the radio's report, which lags.  The first detent seeds a local target
from the report; every detent after it steps the target.  Only the newest
target is sent, at most once per `SEND_INTERVAL_S`, and the last one is
always sent once the spin stops.  While the knob turns, and for
`SETTLE_S` after the last detent, the display shows the target; after
that it shows the radio's report again, so a request the radio refused or
changed shows as the radio has it.

The NAV radios (NAVR3, pyEfis #763) tune by the same rules on their own
band: 108.00 to 117.95 MHz on 50 kHz channels (AIM 1-1-3.a), the outer ring
wrapping 117 up to 108 and the inner knob 108.95 up to 108.00.  A Tuner
takes its band and spacing; the defaults are the COM radio's.

Times are monotonic seconds, passed in, so the rules test without Qt.
"""

BAND_LOW_MHZ = 118
BAND_HIGH_MHZ = 136          # the top MHz the outer ring reaches: 136.975
COM_BAND = (BAND_LOW_MHZ, BAND_HIGH_MHZ)
NAV_BAND = (108, 117)        # the top MHz is 117: 117.95
SPACING_25 = 25
SPACING_833 = 8.33
SPACING_50 = 50

# One request per X-Plane report frame: the bench's RREF rate is 10 Hz, so a
# faster stream only queues frequencies the sim shows for one frame each,
# and a slower one makes the last detent land late.
SEND_INTERVAL_S = 0.1
# How long the display holds the knob's target after the last detent: the
# send interval, the gateway's loop (up to 0.1 s), the sim taking the tune
# and its next report (up to 0.1 s) and the bus back to the panel, about
# 0.4 s at worst on the bench, with margin, but short enough that a refused
# tune shows the radio's frequency again within a second.
SETTLE_S = 1.0

# ICAO 8.33 kHz channel names in each 100 kHz: a 25 kHz channel and the
# three 8.33 kHz channel names after it, four times.
_NAMES_833_PER_100 = (0, 5, 10, 15, 25, 30, 35, 40, 50, 55, 60, 65, 75, 80, 85, 90)


def channel_offsets(spacing):
    """The kHz offsets inside one MHz the inner knob steps through."""
    if spacing == SPACING_833:
        return tuple(h * 100 + o for h in range(10) for o in _NAMES_833_PER_100)
    if spacing in (SPACING_25, SPACING_50):
        return tuple(range(0, 1000, spacing))
    raise ValueError("channel spacing is 25, 8.33 or 50, not %r" % (spacing,))


def _wrap_mhz(mhz, band=COM_BAND):
    low, high = band
    return low + (mhz - low) % (high - low + 1)


class Tuner:
    """The knob's target for one radio's standby frequency, in kHz, on
    `band` (the lowest and the highest MHz the outer ring reaches)."""

    def __init__(self, spacing=SPACING_25, band=COM_BAND):
        self.offsets = channel_offsets(spacing)
        self.band = tuple(band)
        self.target_khz = None
        self.last_detent = None     # time of the last detent
        self.last_sent = None       # time the last request went out
        self.sent_khz = None        # the last target sent
        self.dirty = False          # a target not sent yet

    def active(self, now):
        """True while the knob's target, not the report, is the display."""
        return self.last_detent is not None and now - self.last_detent < SETTLE_S

    def _seed(self, report_mhz):
        """The target from the radio's report, snapped onto the channel grid.
        A report outside the band (0, none) seeds from the nearer band edge,
        so the first detent from no frequency lands at the band's start."""
        khz = int(round(float(report_mhz) * 1000))
        low, high = self.band
        if khz < low * 1000:
            return low, 0
        if khz >= (high + 1) * 1000:
            return high, len(self.offsets) - 1
        mhz, off = divmod(khz, 1000)
        index = min(range(len(self.offsets)),
                    key=lambda i: abs(self.offsets[i] - off))
        return mhz, index

    def detent(self, now, report_mhz, inner=0, outer=0):
        """Step the target `inner` channels and `outer` MHz.  The target is
        seeded from `report_mhz` only when the knob is not mid-edit."""
        if self.active(now) and self.target_khz is not None:
            mhz, off = divmod(self.target_khz, 1000)
            index = self.offsets.index(off)
        else:
            mhz, index = self._seed(report_mhz)
        index = (index + inner) % len(self.offsets)
        mhz = _wrap_mhz(mhz + outer, self.band)
        self.target_khz = mhz * 1000 + self.offsets[index]
        self.last_detent = now
        self.dirty = True

    def due(self, now):
        """The target to send now, or None: the newest target, at most once
        per SEND_INTERVAL_S."""
        if not self.dirty:
            return None
        if self.last_sent is not None and now - self.last_sent < SEND_INTERVAL_S:
            return None
        self.dirty = False
        self.last_sent = now
        self.sent_khz = self.target_khz
        return self.target_khz

    def next_wake(self, now):
        """Seconds until the knob has something to do (a held-back send, or
        the display going back to the report), or None."""
        waits = []
        if self.dirty:
            since = SEND_INTERVAL_S if self.last_sent is None else now - self.last_sent
            waits.append(max(0.0, SEND_INTERVAL_S - since))
        if self.active(now):
            waits.append(max(0.0, SETTLE_S - (now - self.last_detent)))
        return min(waits) if waits else None

    def display_mhz(self, now, report_mhz):
        """What the gauge shows: the target mid-edit, the report otherwise."""
        if self.active(now) and self.target_khz is not None:
            return self.target_khz / 1000.0
        return report_mhz


def command_line(previous, verb):
    """A command for a channel encoded as FPLCMD is, "<seq> VERB": seq one
    past the seq of `previous`, the command on the bus now (none or
    unreadable: 1; past an int32's top: 1).  fix-gateway's Tessera page
    writes the same line (plugins/tessera/page.py command_line)."""
    try:
        seq = abs(int(str(previous or "").split()[0]))
    except (ValueError, IndexError):
        seq = 0
    return "{} {}".format(seq + 1 if seq < 2147483647 else 1, verb)
