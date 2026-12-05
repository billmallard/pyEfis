#  SPDX-License-Identifier: GPL-2.0-or-later
"""ANR2: tach-locked analysis of one cabin recording (boom mic, in-cup mic, cabin mic, tach).

The ANR1 study (docs/anr_intercom_study.md, section 9) rests option (a) on two
numbers it cannot model: how steady the boom-mic-to-ear ratio stays at each prop
harmonic, and how much of the noise at the ear is tonal. This script measures
both from one synchronous multitrack recording.

Method, per block of about a second inside each labelled segment:

1. The tach channel gives a shaft angle theta(t): one rising edge per
   1/ppr of a revolution, the angle interpolated linearly between edges.
2. Every channel is fitted, by least squares, to a sum of tach-locked tones
   x(t) = Re(sum_m A_m exp(j m theta(t))) over every shaft order m in the tonal
   set (half-orders by default, for a four-stroke's cam tones). A_m is that
   order's phasor; prop harmonic k is order k * blades.
3. The ear's residual (signal minus the fitted tones) is the broadband part.
   Tonal = total - broadband, in the analysis band (20 to 500 Hz by default).

Then:

- **same-fit drift**: per seating (the headset not touched), the boom-to-ear
  ratio of every block against that seating's first `still` segment. This is
  the study model's "reference drift" input (anr_model.py).
- **re-seat** and **glasses**: the `still` ratio of one seating against another,
  at one power. This is the passive-transfer change of a new fit, which the
  model draws from its fit distribution; it is reported beside, not fed in.
- **tonal split** at the ear, per segment and over the cruise segments.

The phasors are uncalibrated (no mic is calibrated) and the tach angle's zero
is arbitrary, so only ratios between channels and phase differences are
physical. Run with --help for the inputs; docs/anr2-evidence/README.md has the
run sheet, the segment file format and the commands.
"""

import argparse
import csv
import json
import os
import struct
import sys
from pathlib import Path

import numpy as np

ROLES = ("boom", "ear", "cabin", "tach")
SAME_FIT_KINDS = ("head_turn", "boom_move", "power", "repeat")


# ---------------------------------------------------------------------------
# WAV input (numpy only; no scipy in the CI environment)
# ---------------------------------------------------------------------------

class WavChannel:
    """One channel of a memory-mapped WAV file. Slicing returns float64 scaled to
    +/-1, so an hour-long recording is read one block at a time, never whole."""

    def __init__(self, mm, ch, decode):
        self._mm, self._ch, self._decode = mm, ch, decode

    def __len__(self):
        return self._mm.shape[0]

    def __getitem__(self, sl):
        return self._decode(self._mm[sl, self._ch])


def _pcm24(a):
    v = a[..., 0].astype(np.int32) | (a[..., 1].astype(np.int32) << 8) | (a[..., 2].astype(np.int32) << 16)
    return np.where(v & 0x800000, v - 0x1000000, v) / 8388608.0


def open_wav(path):
    """Return (rate, [WavChannel, ...]) for a WAV or RF64 file.

    PCM 16/24/32-bit and IEEE float 32/64, plain or WAVE_FORMAT_EXTENSIBLE.
    RF64 (the 64-bit form field recorders switch to past 4 GB) is read through
    its ds64 chunk. A data chunk cut short by a full card is read to its end.
    """
    total = os.path.getsize(path)
    fmt = data_off = data_size = ds64 = None
    with open(path, "rb") as fh:
        head = fh.read(12)
        if head[:4] not in (b"RIFF", b"RF64") or head[8:12] != b"WAVE":
            raise ValueError(f"{path}: not a RIFF/RF64 WAVE file")
        pos = 12
        while pos + 8 <= total:
            fh.seek(pos)
            cid, size = fh.read(4), struct.unpack("<I", fh.read(4))[0]
            if cid == b"ds64":
                ds64 = struct.unpack("<Q", fh.read(size)[8:16])[0]
            elif cid == b"fmt ":
                body = fh.read(size)
                fmt = struct.unpack("<HHIIHH", body[:16])
                if fmt[0] == 0xFFFE:
                    fmt = (struct.unpack("<H", body[24:26])[0],) + fmt[1:]
            elif cid == b"data":
                if size == 0xFFFFFFFF and ds64 is not None:
                    size = ds64
                data_off, data_size = pos + 8, min(size, total - pos - 8)
                if fmt is not None:
                    break
            pos += 8 + size + (size & 1)
    if fmt is None or data_off is None:
        raise ValueError(f"{path}: missing fmt or data chunk")
    tag, nch, rate, _, align, bits = fmt
    n = data_size // align
    if tag == 1 and bits == 24:
        mm = np.memmap(path, dtype=np.uint8, mode="r", offset=data_off, shape=(n, nch, 3))
        decode = _pcm24
    else:
        kinds = {(3, 32): ("<f4", 1.0), (3, 64): ("<f8", 1.0), (1, 16): ("<i2", 32768.0),
                 (1, 32): ("<i4", 2147483648.0)}
        if (tag, bits) not in kinds:
            raise ValueError(f"{path}: unsupported format tag {tag}, {bits} bits")
        dt, scale = kinds[(tag, bits)]
        mm = np.memmap(path, dtype=dt, mode="r", offset=data_off, shape=(n, nch))

        def decode(a, scale=scale):
            return np.asarray(a, dtype=np.float64) / scale
    return rate, [WavChannel(mm, c, decode) for c in range(nch)]


def read_wav(path):
    """Return (rate, samples) with samples float64 of shape (n, channels), whole."""
    rate, chans = open_wav(path)
    return rate, np.column_stack([c[:] for c in chans])


def load_tracks(specs):
    """specs: {role: "PATH[:CHANNEL]"} (CHANNEL 1-based). Returns (rate, {role: WavChannel})."""
    cache, tracks, rate = {}, {}, None
    for role, spec in specs.items():
        path, _, ch = spec.rpartition(":") if spec.rsplit(":", 1)[-1].isdigit() else (spec, "", "1")
        if path not in cache:
            cache[path] = open_wav(path)
        r, chans = cache[path]
        if rate is not None and r != rate:
            raise ValueError(f"{role}: sample rate {r} differs from {rate}")
        rate = r
        tracks[role] = chans[int(ch) - 1]
    return rate, tracks


# ---------------------------------------------------------------------------
# Tach: edges -> shaft angle
# ---------------------------------------------------------------------------

def tach_edges(tach, rate, threshold=None, hysteresis=0.2, falling=False, chunk=1 << 22):
    """Times (s) of the tach's active edges, with a Schmitt trigger.

    threshold defaults to the midpoint of the 5th and 95th percentiles;
    hysteresis is a fraction of that span. An event is armed by a crossing
    below lo and fired by the next crossing above hi; its time is the last
    crossing of the mid threshold before it, interpolated between samples.
    The track is read in chunks, carrying the trigger state across them.
    """
    sign = -1.0 if falling else 1.0
    n = len(tach)
    p5, p95 = np.percentile(sign * np.asarray(tach[::max(1, n // 4_000_000)], dtype=np.float64), [5, 95])
    mid = (p5 + p95) / 2 if threshold is None else sign * threshold
    half = hysteresis * (p95 - p5) / 2
    hi, lo = mid + half, mid - half
    # The first up fires only if the recording starts below lo: one that
    # starts high is not an edge.
    armed = sign * float(np.asarray(tach[0:1], dtype=np.float64)[0]) < lo
    last_mid = (-1, np.nan)
    out = []
    for c0 in range(0, n, chunk):
        a = max(c0 - 1, 0)
        x = sign * np.asarray(tach[a:c0 + chunk], dtype=np.float64)
        if x.size < 2:
            break
        ups = np.flatnonzero((x[:-1] <= hi) & (x[1:] > hi)) + 1
        downs = np.flatnonzero((x[:-1] >= lo) & (x[1:] < lo)) + 1
        mids = np.flatnonzero((x[:-1] <= mid) & (x[1:] > mid)) + 1
        mid_t = (a + mids - 1 + (mid - x[mids - 1]) / (x[mids] - x[mids - 1])) / rate
        # Merge the crossings in time order; an up fires only when the event
        # before it was a down, so chatter around hi fires once.
        idx = np.concatenate((ups, downs))
        kind = np.concatenate((np.ones(ups.size, dtype=bool), np.zeros(downs.size, dtype=bool)))
        order = np.argsort(idx, kind="stable")
        idx, kind = idx[order], kind[order]
        fire = idx[kind & np.concatenate(([armed], ~kind[:-1]))]
        k = np.searchsorted(mids, fire, side="right") - 1
        out.append(np.where(k >= 0, mid_t[np.maximum(k, 0)] if mids.size else np.nan, last_mid[1]))
        if kind.size:
            armed = not kind[-1]
        if mids.size:
            last_mid = (a + mids[-1], mid_t[-1])
    edges = np.concatenate(out) if out else np.empty(0)
    return edges[np.isfinite(edges)]


def glitch_mask(edges, tol=0.3, window=9):
    """True for each edge interval more than tol away from its local median."""
    d = np.diff(edges)
    if d.size < window:
        return np.zeros(d.size, dtype=bool)
    pad = window // 2
    dp = np.pad(d, pad, mode="edge")
    med = np.median(np.lib.stride_tricks.sliding_window_view(dp, window), axis=1)
    return np.abs(d / med - 1.0) > tol


def shaft_angle(t, edges, ppr):
    """Shaft angle (rad) at times t, linear between edges; NaN outside them."""
    rev = np.arange(edges.size) / ppr
    theta = 2 * np.pi * np.interp(t, edges, rev)
    theta[(t < edges[0]) | (t > edges[-1])] = np.nan
    return theta


# ---------------------------------------------------------------------------
# Tach-locked tone fit
# ---------------------------------------------------------------------------

def fit_orders(theta, x, orders):
    """Least-squares phasors of each shaft order, plus the residual.

    x: (n,) or (n, channels). Returns (A, residual): A is complex, shape
    (len(orders),) or (len(orders), channels), with x ~ Re(sum A_m e^{j m theta}).
    A constant column takes out DC.
    """
    m = np.asarray(orders, dtype=np.float64)
    ph = np.outer(theta, m)
    design = np.hstack([np.cos(ph), np.sin(ph), np.ones((theta.size, 1))])
    # Normal equations: the orders are distinct and a block spans dozens of
    # revolutions, so the Gram matrix is well conditioned, and this is ~20x
    # faster than an SVD least-squares on a 48 kHz block.
    coef = np.linalg.solve(design.T @ design, design.T @ x)
    k = m.size
    A = coef[:k] - 1j * coef[k:2 * k]
    return A, x - design @ coef


def band_power(x, rate, band):
    """Mean-square power of x inside band (Hz), by FFT (Parseval)."""
    n = x.shape[0]
    X = np.fft.rfft(x, axis=0)
    f = np.fft.rfftfreq(n, 1.0 / rate)
    sel = (f >= band[0]) & (f <= band[1])
    w = np.where((f == 0) | ((n % 2 == 0) & (f == rate / 2)), 1.0, 2.0)
    return np.sum((np.abs(X[sel]) ** 2).T * w[sel], axis=-1) / n ** 2


# ---------------------------------------------------------------------------
# Segments
# ---------------------------------------------------------------------------

def read_segments(path):
    """CSV with header start_s,end_s,power,seat,condition[,glasses][,note]. See the README."""
    rows = []
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            rows.append(dict(start_s=float(r["start_s"]), end_s=float(r["end_s"]),
                             power=r["power"].strip(), seat=r["seat"].strip(),
                             condition=r["condition"].strip(),
                             glasses=(r.get("glasses") or "").strip().lower() in ("y", "yes", "1", "true"),
                             note=(r.get("note") or "").strip()))
    return rows


def tonal_orders(harmonic_orders, band, rpm, step):
    """The fitted order set: every multiple of step up to the band's top at the
    highest RPM seen, plus the harmonic orders themselves."""
    top = band[1] / (rpm / 60.0)
    base = set(np.round(np.arange(step, top + 1e-9, step), 6).tolist())
    return sorted(base | {float(o) for o in harmonic_orders})


def analyse_segment(tracks, rate, edges, bad, seg, ppr, orders, band, block_s):
    """Phasors per block per channel, and the ear's tonal split, for one segment."""
    n_blk = max(int(round(block_s * rate)), 16)
    i0 = int(np.ceil(seg["start_s"] * rate))
    i1 = min(int(np.floor(seg["end_s"] * rate)), min(len(tracks[c]) for c in tracks))
    chans = [c for c in ("boom", "ear", "cabin") if c in tracks]
    blocks = []
    for s in range(i0, i1 - n_blk + 1, n_blk):
        t = (s + np.arange(n_blk)) / rate
        if t[0] < edges[0] or t[-1] > edges[-1]:
            continue
        k0 = np.searchsorted(edges, t[0], side="right") - 1
        k1 = np.searchsorted(edges, t[-1], side="left")
        if bad[max(k0, 0):k1].any():
            continue
        theta = shaft_angle(t, edges, ppr)
        x = np.column_stack([tracks[c][s:s + n_blk] for c in chans])
        A, resid = fit_orders(theta, x, orders)
        rpm = 60.0 * (k1 - k0) / ppr / (edges[k1] - edges[k0])
        e = chans.index("ear")
        total = band_power(x[:, e], rate, band)
        broad_raw = band_power(resid[:, e], rate, band)
        # The fit also removes the broadband in 2 dimensions per fitted order
        # inside the band (out of 2 * B * T): scale that loss back in.
        n_in = sum(1 for o in orders if band[0] <= o * rpm / 60.0 <= band[1])
        dof = 2 * (band[1] - band[0]) * n_blk / rate
        broad = broad_raw * dof / max(dof - 2 * n_in, 1.0)
        blocks.append(dict(rpm=rpm, A={c: A[:, i] for i, c in enumerate(chans)},
                           total=float(total), broadband=float(min(broad, total))))
    return blocks


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------

def db_deg(z):
    z = np.asarray(z, dtype=complex)
    return 20 * np.log10(np.abs(z)), np.degrees(np.angle(z))


def spread(dev):
    """RMS and max of the dB and degree deviations of complex ratios from 1."""
    if len(dev) == 0:
        return None
    d, p = db_deg(dev)
    return dict(sigma_db=float(np.sqrt(np.mean(d ** 2))), sigma_deg=float(np.sqrt(np.mean(p ** 2))),
                max_db=float(np.max(np.abs(d))), max_deg=float(np.max(np.abs(p))), n=int(len(dev)))


def h1(blocks, hi, num="ear", den="boom"):
    """H1 ratio num/den at fitted-order index hi, over blocks."""
    a = np.array([b["A"][num][hi] for b in blocks])
    r = np.array([b["A"][den][hi] for b in blocks])
    return complex(np.sum(a * np.conj(r)) / np.sum(np.abs(r) ** 2))


def summarise(segs, harmonic_orders, orders, reseat_power=None):
    """The per-harmonic statistics the study needs, from analysed segments."""
    out = []
    usable = [s for s in segs if s["blocks"]]
    still = [s for s in usable if s["condition"] == "still"]
    powers = [s["power"] for s in still]
    if reseat_power is None and powers:
        reseat_power = max(set(powers), key=powers.count)
    for k, order in enumerate(harmonic_orders, start=1):
        hi = orders.index(float(order))
        # Same fit: every block of a seating against its first `still` segment.
        by_kind = {kind: [] for kind in SAME_FIT_KINDS}
        floor = []
        for seat in dict.fromkeys(s["seat"] for s in usable):
            mine = [s for s in usable if s["seat"] == seat]
            ref = next((s for s in mine if s["condition"] == "still"), None)
            if ref is None:
                continue
            r_ref = h1(ref["blocks"], hi)
            floor += [b["A"]["ear"][hi] / b["A"]["boom"][hi] / r_ref for b in ref["blocks"]]
            for s in mine:
                if s is ref:
                    continue
                if s["condition"] in ("head_turn", "boom_move"):
                    kind = s["condition"]
                elif s["condition"] == "still":
                    kind = "repeat" if s["power"] == ref["power"] else "power"
                else:
                    continue
                by_kind[kind] += [b["A"]["ear"][hi] / b["A"]["boom"][hi] / r_ref for b in s["blocks"]]
        pooled = [d for v in by_kind.values() for d in v]
        # Re-seat: one `still` H1 per seating at the re-seat power, without and with glasses.
        per_seat = {}
        for s in still:
            if s["power"] == reseat_power and s["seat"] not in per_seat:
                per_seat[s["seat"]] = (h1(s["blocks"], hi), s["glasses"])
        plain = [v for v, g in per_seat.values() if not g]
        specs = [v for v, g in per_seat.values() if g]
        pairs = [a / b for i, a in enumerate(plain) for j, b in enumerate(plain) if i != j]
        gl = [g / p for g in specs for p in plain]
        rpm = np.median([b["rpm"] for s in still if s["power"] == reseat_power for b in s["blocks"]]) \
            if reseat_power else float("nan")
        out.append(dict(
            k=k, order=float(order), freq_hz=float(order * rpm / 60.0),
            same_fit_drift=spread(pooled),
            same_fit_by_condition={kind: spread(v) for kind, v in by_kind.items()},
            measurement_floor=spread(floor),
            reseat=spread(pairs), reseat_seats=len(plain),
            glasses=spread(gl), glasses_seats=len(specs)))
    return out, reseat_power


def tonal_split(blocks, harmonic_idx, cut_db=15.0):
    """Ear tonal fraction, and the band level drop if the harmonics lose cut_db."""
    total = sum(b["total"] for b in blocks)
    broad = sum(b["broadband"] for b in blocks)
    harm = sum(float(np.sum(np.abs(b["A"]["ear"][harmonic_idx]) ** 2) / 2) for b in blocks)
    tonal = total - broad
    after = total - harm * (1 - 10 ** (-cut_db / 10))
    return dict(tonal_fraction=float(tonal / total) if total else float("nan"),
                harmonic_fraction=float(harm / total) if total else float("nan"),
                band_drop_db=float(10 * np.log10(total / after)) if after > 0 else float("inf"),
                cut_db=cut_db, n_blocks=len(blocks))


def analyse(tracks, rate, segments, blades, ppr, n_harmonics=4, orders=None, band=(20.0, 500.0),
            order_step=0.5, block_s=1.0, threshold=None, hysteresis=0.2, falling=False,
            reseat_power=None, cut_db=15.0, cruise_conditions=("still", "head_turn", "boom_move")):
    """Run the whole analysis on loaded tracks. Returns the results dict."""
    edges = tach_edges(tracks["tach"], rate, threshold, hysteresis, falling)
    if edges.size < 16:
        raise ValueError(f"tach: only {edges.size} edges found; check --ppr, --tach-threshold")
    bad = glitch_mask(edges)
    harmonic_orders = list(orders) if orders else [blades * k for k in range(1, n_harmonics + 1)]
    rpm_max = 60.0 * ppr ** -1 / np.percentile(np.diff(edges)[~bad], 1)
    fit_set = tonal_orders(harmonic_orders, band, rpm_max, order_step)
    segs = []
    for seg in segments:
        blocks = analyse_segment(tracks, rate, edges, bad, seg, ppr, fit_set, band, block_s)
        segs.append(dict(seg, blocks=blocks))
    harmonics, rp = summarise(segs, harmonic_orders, fit_set, reseat_power)
    hidx = [fit_set.index(float(o)) for o in harmonic_orders[:3]]
    seg_out = []
    for s in segs:
        row = {k: s[k] for k in ("start_s", "end_s", "power", "seat", "condition", "glasses", "note")}
        row["blocks"] = len(s["blocks"])
        if s["blocks"]:
            row["rpm"] = float(np.median([b["rpm"] for b in s["blocks"]]))
            ratios = []
            for o in harmonic_orders:
                d, p = db_deg(h1(s["blocks"], fit_set.index(float(o))))
                ratios.append(dict(order=float(o), ratio_db=float(d), ratio_deg=float(p)))
            row["boom_to_ear"] = ratios
            row["tonal"] = tonal_split(s["blocks"], hidx, cut_db)
        seg_out.append(row)
    cruise = [b for s in segs if s["condition"] in cruise_conditions for b in s["blocks"]]
    return dict(
        version=1,
        settings=dict(rate=rate, blades=blades, ppr=ppr, band_hz=list(band), order_step=order_step,
                      block_s=block_s, fitted_orders=fit_set, harmonic_orders=harmonic_orders,
                      reseat_power=rp),
        tach=dict(edges=int(edges.size), glitches=int(bad.sum())),
        harmonics=harmonics,
        tonal_cruise=tonal_split(cruise, hidx, cut_db) if cruise else None,
        segments=seg_out,
    )


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def _fmt(s, key):
    return "-" if s is None else f"{s[key]:.2f}"


def report(res):
    lines = ["# ANR2 recording analysis", ""]
    st = res["settings"]
    lines += [f"Blades {st['blades']}, tach {st['ppr']} pulse(s)/rev, band {st['band_hz'][0]:g} to "
              f"{st['band_hz'][1]:g} Hz, {st['block_s']:g} s blocks, re-seat power "
              f"`{st['reseat_power']}`. Tach: {res['tach']['edges']} edges, "
              f"{res['tach']['glitches']} glitch intervals dropped.", ""]
    lines += ["## Boom-to-ear ratio spread per harmonic (RMS dB / RMS deg)", "",
              "| Harmonic | Freq. | Same fit (model input) | Head turn | Boom move | Power | "
              "Measurement floor | Re-seat | Glasses |",
              "|---|---|---|---|---|---|---|---|---|"]
    for h in res["harmonics"]:
        c = h["same_fit_by_condition"]

        def cell(s):
            return "-" if s is None else f"{s['sigma_db']:.2f} / {s['sigma_deg']:.1f}"
        lines.append(f"| {h['k']} (order {h['order']:g}) | {h['freq_hz']:.0f} Hz | "
                     f"{cell(h['same_fit_drift'])} | {cell(c['head_turn'])} | {cell(c['boom_move'])} | "
                     f"{cell(c['power'])} | {cell(h['measurement_floor'])} | {cell(h['reseat'])} | "
                     f"{cell(h['glasses'])} |")
    t = res["tonal_cruise"]
    if t:
        lines += ["", "## Tonal versus broadband at the ear (cruise segments)", "",
                  f"Tonal (all tach-locked orders): {100 * t['tonal_fraction']:.1f} % of the band power. "
                  f"Harmonics 1 to 3 alone: {100 * t['harmonic_fraction']:.1f} %. Taking "
                  f"{t['cut_db']:g} dB off harmonics 1 to 3 lowers the band level by "
                  f"{t['band_drop_db']:.1f} dB ({t['n_blocks']} blocks)."]
    lines += ["", "## Segments", "",
              "| Start | End | Power | Seat | Condition | Blocks | RPM | Tonal % | Ratio h1 (dB / deg) |",
              "|---|---|---|---|---|---|---|---|---|"]
    for s in res["segments"]:
        if not s["blocks"]:
            lines.append(f"| {s['start_s']:g} | {s['end_s']:g} | {s['power']} | {s['seat']} | "
                         f"{s['condition']} | 0 | - | - | - |")
            continue
        r = s["boom_to_ear"][0]
        lines.append(f"| {s['start_s']:g} | {s['end_s']:g} | {s['power']} | {s['seat']} | {s['condition']} | "
                     f"{s['blocks']} | {s['rpm']:.0f} | {100 * s['tonal']['tonal_fraction']:.1f} | "
                     f"{r['ratio_db']:.2f} / {r['ratio_deg']:.1f} |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    for role in ROLES:
        ap.add_argument(f"--{role}", required=role in ("boom", "ear", "tach"), metavar="WAV[:CH]",
                        help=f"the {role} track: a WAV file, and its 1-based channel if multichannel")
    ap.add_argument("--segments", required=True, help="segment CSV (see docs/anr2-evidence/README.md)")
    ap.add_argument("--blades", type=int, required=True, help="prop blades (harmonic k = order k*blades)")
    ap.add_argument("--ppr", type=float, default=1.0, help="tach pulses per shaft revolution")
    ap.add_argument("--harmonics", type=int, default=4)
    ap.add_argument("--orders", help="comma list of shaft orders to report instead of k*blades")
    ap.add_argument("--band", default="20,500", help="analysis band in Hz, lo,hi")
    ap.add_argument("--order-step", type=float, default=0.5, help="fitted order spacing (0.5 = four-stroke)")
    ap.add_argument("--block", type=float, default=1.0, help="block length in seconds")
    ap.add_argument("--tach-threshold", type=float)
    ap.add_argument("--tach-hysteresis", type=float, default=0.2)
    ap.add_argument("--tach-falling", action="store_true")
    ap.add_argument("--reseat-power", help="power label whose `still` segments the re-seat spread uses")
    ap.add_argument("--out", help="directory for anr2_results.json and anr2_report.md")
    a = ap.parse_args(argv)
    specs = {r: getattr(a, r) for r in ROLES if getattr(a, r)}
    rate, tracks = load_tracks(specs)
    res = analyse(tracks, rate, read_segments(a.segments), a.blades, a.ppr, a.harmonics,
                  [float(o) for o in a.orders.split(",")] if a.orders else None,
                  tuple(float(v) for v in a.band.split(",")), a.order_step, a.block,
                  a.tach_threshold, a.tach_hysteresis, a.tach_falling, a.reseat_power)
    res["inputs"] = specs
    text = report(res)
    if a.out:
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "anr2_results.json").write_text(json.dumps(res, indent=1) + "\n")
        (out / "anr2_report.md").write_text(text)
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
