#  SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for tools/anr_recording_analysis.py (ANR2, AER-7359).

A synthetic recording with known answers: a tach whose edges sit exactly on
whole shaft revolutions, tones at known phasors on the boom, ear and cabin
channels, white broadband noise of known power on the ear, and segments whose
boom-to-ear ratio moves by known amounts (head turn, boom move, power change,
five re-seats, glasses). The script must recover each of them.

Plain numpy + pytest; no Qt. The tool is loaded by file path, as the other
tools/ tests do.
"""

import importlib.util
import json
import struct
from pathlib import Path

import numpy as np
import pytest

_ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("anr_recording_analysis",
                                               _ROOT / "tools" / "anr_recording_analysis.py")
anr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(anr)

RATE = 8000
BLADES = 2
BAND = (20.0, 500.0)
SEG_S = 6.0

# Boom phasor per harmonic (orders 2, 4, 6, 8), the seating-1 boom-to-ear ratio,
# and the cabin's ratio to the boom. Half-orders 0.5 and 1.5 carry engine tones
# that are fitted but not reported.
BOOM = {2: 0.20 * np.exp(1j * 0.3), 4: 0.09 * np.exp(-1j * 1.1), 6: 0.04 * np.exp(1j * 2.0),
        8: 0.02 * np.exp(-1j * 2.6)}
EAR_RATIO = {2: 0.50 * np.exp(1j * 0.8), 4: 0.35 * np.exp(-1j * 0.4), 6: 0.25 * np.exp(1j * 1.4),
             8: 0.15 * np.exp(1j * 0.2)}
CABIN_RATIO = 3.0 * np.exp(1j * 1.0)
ENGINE = {0.5: 0.03 * np.exp(1j * 0.7), 1.5: 0.025 * np.exp(-1j * 0.9)}
# Broadband on the ear: quiet for the ratio tests (the 4th harmonic still has
# 50 dB SNR per block), loud for the tonal split.
QUIET_RMS = 0.0005
NOISE_RMS = 0.02


def _z(db, deg):
    return 10 ** (db / 20) * np.exp(1j * np.deg2rad(deg))


# Per segment: power (rpm), seat, condition, glasses, and the factor on the
# seating-1 ratio. Seat 1 is the calibration seating.
SEGMENTS = [
    ("cruise_a", 2400, "1", "still", False, _z(0, 0)),
    ("cruise_a", 2400, "1", "head_turn", False, _z(1.0, 5.0)),
    ("cruise_a", 2400, "1", "boom_move", False, _z(-0.5, -3.0)),
    ("cruise_b", 2200, "1", "still", False, _z(0.3, 2.0)),
    ("cruise_a", 2400, "2", "still", False, _z(2.0, 10.0)),
    ("cruise_a", 2400, "3", "still", False, _z(-1.0, -6.0)),
    ("cruise_a", 2400, "4", "still", False, _z(0.5, 4.0)),
    ("cruise_a", 2400, "5", "still", False, _z(-2.0, 8.0)),
    ("cruise_a", 2400, "6", "still", True, _z(-6.0, 30.0)),
]


def synth(seed=7359, noise_rms=QUIET_RMS, wobble=20.0):
    """The recording: (tracks, segment rows, truth). RPM wobbles inside each segment."""
    rng = np.random.default_rng(seed)
    n_seg = int(SEG_S * RATE)
    n = n_seg * len(SEGMENTS)
    t = np.arange(n) / RATE
    rpm = np.empty(n)
    for i, (_, r, *_rest) in enumerate(SEGMENTS):
        rpm[i * n_seg:(i + 1) * n_seg] = r + wobble * np.sin(2 * np.pi * 0.4 * t[:n_seg])
    theta = 2 * np.pi * np.cumsum(rpm / 60.0) / RATE
    factor = np.repeat([s[5] for s in SEGMENTS], n_seg)
    boom = np.zeros(n)
    ear = np.zeros(n)
    cabin = np.zeros(n)
    for m, a in BOOM.items():
        z = np.exp(1j * m * theta)
        boom += np.real(a * z)
        ear += np.real(a * EAR_RATIO[m] * factor * z)
        cabin += np.real(a * CABIN_RATIO * z)
    for m, a in ENGINE.items():
        z = np.exp(1j * m * theta)
        boom += np.real(a * z)
        ear += np.real(a * 0.4 * z)
    ear += rng.normal(0, noise_rms, n)
    boom += rng.normal(0, noise_rms / 10, n)
    # Tach: a 50 % duty wave with smooth edges, rising exactly as theta crosses
    # each whole revolution.
    tach = np.tanh(np.sin(theta) / 0.05)
    rows = [dict(start_s=i * SEG_S, end_s=(i + 1) * SEG_S, power=p, seat=seat, condition=c,
                 glasses=g, note="") for i, (p, _r, seat, c, g, _f) in enumerate(SEGMENTS)]
    return dict(boom=boom, ear=ear, cabin=cabin, tach=tach), rows, dict(theta=theta, rpm=rpm)


@pytest.fixture(scope="module")
def result():
    tracks, rows, _ = synth()
    return anr.analyse(tracks, RATE, rows, BLADES, ppr=1, band=BAND)


def test_tach_edges_land_on_whole_revolutions():
    tracks, _, truth = synth()
    edges = anr.tach_edges(tracks["tach"], RATE)
    rev = truth["theta"] / (2 * np.pi)
    # Time at which each whole revolution was crossed, from the true angle.
    want = np.interp(np.arange(np.ceil(rev[0]), np.floor(rev[-1]) + 1), rev, np.arange(rev.size) / RATE)
    assert edges.size == want.size
    assert np.max(np.abs(edges - want)) < 0.05 / RATE


def test_tach_chatter_above_the_low_threshold_fires_once():
    # Each rising edge rings back down to mid level (above lo) and up again:
    # hi is crossed twice per revolution, but the trigger is armed only by lo.
    tracks, _, truth = synth()
    tach = tracks["tach"].copy()
    rising = np.flatnonzero((tach[:-1] < 0.9) & (tach[1:] >= 0.9)) + 1
    for i in rising:
        tach[i + 3:i + 6] = 0.1
    edges = anr.tach_edges(tach, RATE)
    assert edges.size == anr.tach_edges(tracks["tach"], RATE).size


def test_tach_read_in_chunks_matches_whole():
    tracks, _, _ = synth()
    whole = anr.tach_edges(tracks["tach"], RATE)
    # Odd chunk size, so chunk boundaries fall on edges and mid-crossings.
    chunked = anr.tach_edges(tracks["tach"], RATE, chunk=997)
    assert chunked.size == whole.size
    assert np.max(np.abs(chunked - whole)) < 1e-12
    # A slow tach (a magnetic pickup's sine) puts its mid and hi crossings
    # dozens of samples apart, so chunk boundaries fall between them.
    slow = np.sin(2 * np.pi * 7.0 * np.arange(20 * RATE) / RATE)
    whole = anr.tach_edges(slow, RATE)
    chunked = anr.tach_edges(slow, RATE, chunk=997)
    assert whole.size == 139
    assert chunked.size == whole.size
    assert np.max(np.abs(chunked - whole)) < 1e-12


def test_missed_tach_pulse_drops_its_blocks():
    # Hold the tach high through one revolution inside segment 0's third
    # block: that block is dropped, the rest are still analysed.
    tracks, rows, truth = synth()
    clean = anr.analyse(tracks, RATE, rows[:1], BLADES, ppr=1, band=BAND)["segments"][0]["blocks"]
    rev = truth["theta"] / (2 * np.pi)
    sel = (rev > 96.3) & (rev < 97.1)
    assert 2.0 < np.flatnonzero(sel)[0] / RATE < 2.9
    tracks["tach"] = tracks["tach"].copy()
    tracks["tach"][sel] = 1.0
    res = anr.analyse(tracks, RATE, rows[:1], BLADES, ppr=1, band=BAND)
    assert res["tach"]["glitches"] >= 1
    assert res["segments"][0]["blocks"] == clean - 1


def test_glitch_mask_flags_a_missed_pulse():
    edges = np.arange(100) * 0.025
    edges = np.delete(edges, 50)
    bad = anr.glitch_mask(edges)
    assert bad.sum() == 1 and bad[49]


def test_known_phasors_are_recovered_per_block():
    tracks, rows, _ = synth(noise_rms=0.0)
    edges = anr.tach_edges(tracks["tach"], RATE)
    orders = anr.tonal_orders([2, 4, 6, 8], BAND, 2500, 0.5)
    blocks = anr.analyse_segment(tracks, RATE, edges, anr.glitch_mask(edges), rows[0], 1, orders, BAND, 1.0)
    assert len(blocks) >= 4
    # 5e-3 is 0.04 dB / 0.3 deg: the tach edge timing (a few microseconds at
    # 8 kHz) is the whole error at order 8, and it is common to every channel.
    for b in blocks:
        for m, a in BOOM.items():
            got = b["A"]["boom"][orders.index(m)]
            assert abs(got / a - 1) < 5e-3, (m, got, a)
            want_ear = a * EAR_RATIO[m]
            assert abs(b["A"]["ear"][orders.index(m)] / want_ear - 1) < 5e-3
            assert abs(b["A"]["cabin"][orders.index(m)] / (a * CABIN_RATIO) - 1) < 5e-3
        # A half order's absolute phase is ambiguous by 180 deg with one tach
        # pulse per rev (which revolution of the cam cycle came first is not
        # known); its magnitude and its ratio between channels are not.
        for m, a in ENGINE.items():
            i = orders.index(m)
            assert abs(abs(b["A"]["boom"][i]) / abs(a) - 1) < 5e-3
            assert abs(b["A"]["ear"][i] / b["A"]["boom"][i] / 0.4 - 1) < 2e-3


def test_segment_ratios_match_truth(result):
    for row, seg in zip(result["segments"], SEGMENTS):
        for r in row["boom_to_ear"]:
            d, p = anr.db_deg(EAR_RATIO[int(r["order"])] * seg[5])
            assert r["ratio_db"] == pytest.approx(d, abs=0.05)
            assert r["ratio_deg"] == pytest.approx(p, abs=0.5)


def _rms(factors):
    d, p = anr.db_deg(np.array(factors))
    return np.sqrt(np.mean(d ** 2)), np.sqrt(np.mean(p ** 2))


def test_same_fit_drift_per_condition(result):
    for h in result["harmonics"]:
        c = h["same_fit_by_condition"]
        assert c["head_turn"]["sigma_db"] == pytest.approx(1.0, abs=0.05)
        assert c["head_turn"]["sigma_deg"] == pytest.approx(5.0, abs=0.5)
        assert c["boom_move"]["sigma_db"] == pytest.approx(0.5, abs=0.05)
        assert c["boom_move"]["sigma_deg"] == pytest.approx(3.0, abs=0.5)
        assert c["power"]["sigma_db"] == pytest.approx(0.3, abs=0.05)
        assert c["power"]["sigma_deg"] == pytest.approx(2.0, abs=0.5)
        assert c["repeat"] is None
        # Pooled over equal-length segments: RMS of the three factors.
        want_db, want_deg = _rms([_z(1.0, 5.0), _z(-0.5, -3.0), _z(0.3, 2.0)])
        assert h["same_fit_drift"]["sigma_db"] == pytest.approx(want_db, abs=0.05)
        assert h["same_fit_drift"]["sigma_deg"] == pytest.approx(want_deg, abs=0.5)


def test_reseat_and_glasses_spread(result):
    seats = [s[5] for s in SEGMENTS if s[3] == "still" and s[1] == 2400 and not s[4]]
    assert len(seats) == 5
    pairs = [a / b for i, a in enumerate(seats) for j, b in enumerate(seats) if i != j]
    want_db, want_deg = _rms(pairs)
    gl_db, gl_deg = _rms([_z(-6.0, 30.0) / s for s in seats])
    assert result["settings"]["reseat_power"] == "cruise_a"
    for h in result["harmonics"]:
        assert h["reseat_seats"] == 5 and h["reseat"]["n"] == 20
        assert h["reseat"]["sigma_db"] == pytest.approx(want_db, abs=0.05)
        assert h["reseat"]["sigma_deg"] == pytest.approx(want_deg, abs=0.5)
        assert h["glasses_seats"] == 1
        assert h["glasses"]["sigma_db"] == pytest.approx(gl_db, abs=0.05)
        assert h["glasses"]["sigma_deg"] == pytest.approx(gl_deg, abs=0.5)


def test_harmonic_frequency_at_reseat_power(result):
    for h in result["harmonics"]:
        assert h["freq_hz"] == pytest.approx(h["order"] * 2400 / 60, rel=2e-3)


def test_measurement_floor_tracks_noise(result):
    tracks, rows, _ = synth(noise_rms=NOISE_RMS)
    noisy = anr.analyse(tracks, RATE, rows[:1], BLADES, ppr=1, band=BAND)
    for quiet, loud in zip(result["harmonics"], noisy["harmonics"]):
        assert quiet["measurement_floor"]["sigma_db"] < 0.05
        assert loud["measurement_floor"]["sigma_db"] > 3 * quiet["measurement_floor"]["sigma_db"]


def test_tonal_split_matches_known_powers():
    # Seat-1 still segment: tone power from the phasors, noise power from its
    # variance times the band's share of the Nyquist range.
    tracks, rows, _ = synth(noise_rms=NOISE_RMS)
    row = anr.analyse(tracks, RATE, rows[:1], BLADES, ppr=1, band=BAND)["segments"][0]
    tone = sum(abs(a * EAR_RATIO[m]) ** 2 / 2 for m, a in BOOM.items())
    tone += sum(abs(a * 0.4) ** 2 / 2 for a in ENGINE.values())
    noise = NOISE_RMS ** 2 * (BAND[1] - BAND[0]) / (RATE / 2)
    assert row["tonal"]["tonal_fraction"] == pytest.approx(tone / (tone + noise), abs=0.01)
    harm = sum(abs(BOOM[m] * EAR_RATIO[m]) ** 2 / 2 for m in (2, 4, 6))
    assert row["tonal"]["harmonic_fraction"] == pytest.approx(harm / (tone + noise), abs=0.01)
    after = tone + noise - harm * (1 - 10 ** -1.5)
    assert row["tonal"]["band_drop_db"] == pytest.approx(10 * np.log10((tone + noise) / after), abs=0.1)


def test_broadband_only_reads_near_zero_tonal():
    tracks, rows, _ = synth()
    tracks["ear"] = np.random.default_rng(1).normal(0, 0.05, tracks["ear"].size)
    res = anr.analyse(tracks, RATE, rows[:1], BLADES, ppr=1, band=BAND)
    assert abs(res["segments"][0]["tonal"]["tonal_fraction"]) < 0.02


def _write_wav(path, x, bits):
    """Multichannel PCM (16/24) or float32 WAV, written by hand."""
    n, ch = x.shape
    if bits == 32:
        tag, raw = 3, x.astype("<f4").tobytes()
    elif bits == 16:
        tag, raw = 1, np.round(x * 32767).astype("<i2").tobytes()
    else:
        v = np.round(x * 8388607).astype(np.int32)
        raw = np.stack([v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF], axis=-1).astype(np.uint8).tobytes()
        tag = 1
    fmt = struct.pack("<HHIIHH", tag, ch, RATE, RATE * ch * bits // 8, ch * bits // 8, bits)
    body = b"WAVE" + b"fmt " + struct.pack("<I", 16) + fmt + b"data" + struct.pack("<I", len(raw)) + raw
    Path(path).write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)


def test_open_wav_slices_lazily_and_reads_rf64(tmp_path):
    x = np.random.default_rng(3).uniform(-0.9, 0.9, (5000, 4))
    _write_wav(tmp_path / "x.wav", x, 24)
    rate, chans = anr.open_wav(tmp_path / "x.wav")
    assert len(chans) == 4 and len(chans[2]) == 5000
    assert np.max(np.abs(chans[2][1000:1010] - x[1000:1010, 2])) < 2.0 ** -22
    # The same audio as RF64: RIFF size and data size 0xFFFFFFFF, the true
    # sizes in a ds64 chunk ahead of fmt.
    raw = (tmp_path / "x.wav").read_bytes()
    fmt_and_data = raw[12:]
    data_len = len(raw) - raw.index(b"data") - 8
    ds64 = b"ds64" + struct.pack("<I", 28) + struct.pack("<QQQI", 0, data_len, 5000, 0)
    body = fmt_and_data.replace(b"data" + struct.pack("<I", data_len), b"data" + struct.pack("<I", 0xFFFFFFFF), 1)
    # Field recorders append metadata (iXML, bext) after the audio; only the
    # ds64 size keeps it out of the samples.
    trailer = b"iXML" + struct.pack("<I", 100) + bytes(100)
    (tmp_path / "r.wav").write_bytes(b"RF64" + struct.pack("<I", 0xFFFFFFFF) + b"WAVE" + ds64 + body + trailer)
    rate, y = anr.read_wav(tmp_path / "r.wav")
    assert rate == RATE and y.shape == x.shape
    assert np.max(np.abs(y - x)) < 2.0 ** -22


@pytest.mark.parametrize("bits", [16, 24, 32])
def test_read_wav_round_trip(tmp_path, bits):
    x = np.random.default_rng(bits).uniform(-0.9, 0.9, (1000, 3))
    _write_wav(tmp_path / "x.wav", x, bits)
    rate, y = anr.read_wav(tmp_path / "x.wav")
    assert rate == RATE and y.shape == x.shape
    assert np.max(np.abs(y - x)) < (1e-6 if bits == 32 else 2.0 ** -(bits - 2))


def test_cli_end_to_end(tmp_path):
    tracks, rows, _ = synth()
    peak = max(np.max(np.abs(v)) for v in tracks.values())
    x = np.column_stack([tracks[r] / (1.1 * peak) for r in ("boom", "ear", "cabin", "tach")])
    _write_wav(tmp_path / "rec.wav", x, 24)
    seg = tmp_path / "segments.csv"
    seg.write_text("start_s,end_s,power,seat,condition,glasses,note\n" + "".join(
        f"{r['start_s']},{r['end_s']},{r['power']},{r['seat']},{r['condition']},"
        f"{'yes' if r['glasses'] else ''},\n" for r in rows))
    wav = tmp_path / "rec.wav"
    rc = anr.main([f"--boom={wav}:1", f"--ear={wav}:2", f"--cabin={wav}:3", f"--tach={wav}:4",
                   f"--segments={seg}", "--blades=2", f"--out={tmp_path / 'out'}"])
    assert rc == 0
    res = json.loads((tmp_path / "out" / "anr2_results.json").read_text())
    h1 = res["harmonics"][0]
    assert h1["same_fit_by_condition"]["head_turn"]["sigma_db"] == pytest.approx(1.0, abs=0.05)
    assert "| 1 (order 2) |" in (tmp_path / "out" / "anr2_report.md").read_text()


def test_study_model_reruns_with_the_measured_drift(tmp_path, capsys):
    # The results file is what docs/anr1-evidence/anr_model.py --measured reads:
    # each harmonic's measured drift goes in where the assumed 0.5 dB / 3 deg was.
    tracks, rows, _ = synth()
    res = anr.analyse(tracks, RATE, rows, BLADES, ppr=1, band=BAND)
    (tmp_path / "r.json").write_text(json.dumps(res))
    spec = importlib.util.spec_from_file_location(
        "anr_model", _ROOT / "docs" / "anr1-evidence" / "anr_model.py")
    model = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(model)
    model.measured(str(tmp_path / "r.json"), n=2000)
    out = capsys.readouterr().out
    d = res["harmonics"][0]["same_fit_drift"]
    assert f"h1    80 Hz  measured same-fit drift {d['sigma_db']:.2f} dB / {d['sigma_deg']:.1f} deg" in out
    assert out.count("same fit, measured drift") == 4
    assert out.count("re-seated, measured drift (good seal both times)") == 4
    g = res["harmonics"][0]["glasses"]
    assert f"glasses passive-transfer spread: measured {g['sigma_db']:.2f} dB / {g['sigma_deg']:.1f} deg" in out
