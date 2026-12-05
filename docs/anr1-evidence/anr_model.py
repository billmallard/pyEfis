"""ANR1 study model: how much an open-loop tonal anti-noise can cancel at the ear.

A lumped-element model of one headset ear cup, used by docs/anr_intercom_study.md.
It is a study aid, not a design tool: its parameters are chosen to reproduce the
published passive attenuation of a good circumaural cup (about 17 to 21 dB at 63 to
125 Hz, EN 352 data for the 3M Peltor Optime III) and the published loss from a
wide spectacle temple (9 to 14 dB). Every number the brief quotes from this file is
printed by `python3 anr_model.py`, and the figures are written beside it.

The cup:
    outside pressure P_out --[ Z_p = Z_cup || Z_leak ]--> cavity (compliance C) -- P_in
    Z_cup  : the cup moving on its cushion (acoustic mass, cushion compliance, loss)
    Z_leak : the gap under the cushion (a slit: viscous resistance plus mass)
    speaker: a volume-velocity source U into the cavity, shunted by Z_p to outside.

Then P_in = P_out * Zv / (Zv + Zp) and P_in per unit U = Zv * Zp / (Zv + Zp), so the
anti-noise drive that cancels P_in exactly is U = -P_out / Z_p. The cavity volume
drops out: what an open-loop canceller must know is the path impedance Z_p, which is
set by the cup (the headset model) and by the leak (this fit, today). The fit term is
what the study is about.
"""

import json
import sys

import numpy as np

RHO = 1.2  # kg/m^3
C_SOUND = 343.0  # m/s
MU = 1.81e-5  # Pa s, air viscosity
RHO_C2 = RHO * C_SOUND**2

# Cup and ear cavity. 180 cm^3 is a large aviation cup plus the ear canal.
V_CAV = 180e-6
C_CAV = V_CAV / RHO_C2
# Cup on its cushion: 0.15 kg moving mass over a 60 cm^2 cushion opening. The
# cushion compliance is set to C_CAV / 8, which gives about 19 dB of stiffness-
# controlled attenuation below the cup resonance, as a good passive cup measures.
A_CUP = 6e-3
M_CUP = 0.15 / A_CUP**2
C_CUSH = C_CAV / 8.0
Q_CUP = 1.5
C_SERIES = C_CAV * C_CUSH / (C_CAV + C_CUSH)
R_CUP = np.sqrt(M_CUP / C_SERIES) / Q_CUP
L_SEAL = 0.015  # m, the cushion's contact width the leak runs across

RNG = np.random.default_rng(7317)


def z_cup(w, cush=1.0):
    """cush scales the cushion compliance: clamping force and head shape, per fit."""
    return R_CUP + 1j * w * M_CUP + 1.0 / (1j * w * C_CUSH * cush)


def z_leak(w, slit_w, slit_h):
    """A rectangular slit under the cushion: viscous resistance plus end-corrected mass."""
    r = 12.0 * MU * L_SEAL / (slit_w * slit_h**3)
    m = 1.2 * RHO * L_SEAL / (slit_w * slit_h)
    return r + 1j * w * m


def z_path(w, slit_w, slit_h, cush=1.0):
    zc, zl = z_cup(w, cush), z_leak(w, slit_w, slit_h)
    return zc * zl / (zc + zl)


def z_cav(w):
    return 1.0 / (1j * w * C_CAV)


def passive_attenuation_db(f, slit_w, slit_h, cush=1.0):
    w = 2 * np.pi * f
    zv, zp = z_cav(w), z_path(w, slit_w, slit_h, cush)
    return -20 * np.log10(np.abs(zv / (zv + zp)))


def secondary_path(f, slit_w, slit_h, cush=1.0):
    """Pressure in the cup per unit speaker volume velocity."""
    w = 2 * np.pi * f
    zv, zp = z_cav(w), z_path(w, slit_w, slit_h, cush)
    return zv * zp / (zv + zp)


def reduction_db(gain_ratio):
    """Tone reduction for an anti-noise that is gain_ratio times the exact one.

    gain_ratio is complex: its magnitude is the level error and its angle the phase
    error. Negative results mean the anti-noise ADDS noise.
    """
    return -20 * np.log10(np.maximum(np.abs(1.0 - gain_ratio), 1e-6))


# Fit states. A "good seal" has a hairline gap; "glasses" puts a temple under the
# cushion. Slit heights are log-uniform over the stated range. Every fit also
# draws a cushion-compliance factor (lognormal, sigma CUSH_SIGMA): the clamping
# force and head shape change how stiffly the cup sits, which is what spreads a
# good fit's low-frequency attenuation by the 2 to 3 dB the EN 352 data shows.
FITS = {
    "good seal": dict(slit_w=(1e-3, 3e-3), slit_h=(0.03e-3, 0.12e-3)),
    "glasses": dict(slit_w=(3e-3, 6e-3), slit_h=(0.35e-3, 0.8e-3)),
}
CUSH_SIGMA = 0.3


def sample_fit(kind, n, rng=RNG):
    """One draw per fit: (slit width, slit height, cushion-compliance factor)."""
    p = FITS[kind]
    w = rng.uniform(*p["slit_w"], n)
    h = np.exp(rng.uniform(np.log(p["slit_h"][0]), np.log(p["slit_h"][1]), n))
    c = np.exp(rng.normal(0, CUSH_SIGMA, n))
    return w, h, c


def reference_drift(n, sigma_db, sigma_deg, rng=RNG):
    """The boom-mic-to-cup-field ratio moving after calibration.

    An assumption in the default run; measured by ANR2 (--measured)."""
    g = 10 ** (rng.normal(0, sigma_db, n) / 20)
    ph = np.deg2rad(rng.normal(0, sigma_deg, n))
    return g * np.exp(1j * ph)


def open_loop_trial(f, tune_kind, fly_kind, n, drift=(0.0, 0.0), extra_gain_db=0.0, rng=RNG):
    """Tune at one fit (by ear, assumed perfect at that moment), fly at another.

    Returns the tone reduction in dB per trial. The anti-noise is -P_ref / Zp_tuned;
    the cup needs -P_out / Zp_now, so the ratio delivered/needed is
    Zp_now / Zp_tuned times the reference drift times any downstream gain change.
    """
    w = 2 * np.pi * f
    tune = sample_fit(tune_kind, n, rng)
    fly = sample_fit(fly_kind, n, rng)
    ratio = z_path(w, *fly) / z_path(w, *tune)
    ratio = ratio * reference_drift(n, *drift, rng) * 10 ** (extra_gain_db / 20)
    return reduction_db(ratio)


def summary(x):
    return dict(
        median=float(np.median(x)),
        p10=float(np.percentile(x, 10)),
        adds_noise=float(np.mean(x < 0)),
    )


SCENARIOS = [
    ("same fit, reference drift 0.5 dB / 3 deg", "good seal", "good seal", (0.5, 3.0), 0.0, True),
    ("same fit, reference drift 1.5 dB / 10 deg", "good seal", "good seal", (1.5, 10.0), 0.0, True),
    ("re-seated (good seal both times)", "good seal", "good seal", (0.5, 3.0), 0.0, False),
    ("tuned without glasses, flown with", "good seal", "glasses", (0.5, 3.0), 0.0, False),
    ("re-seated, cup volume knob +6 dB", "good seal", "good seal", (0.5, 3.0), 6.0, False),
]


def run_scenarios(freqs=(80.0, 125.0, 250.0), n=20000):
    out = {}
    for f in freqs:
        for name, tk, fk, drift, extra, same in SCENARIOS:
            if same:
                # Same fit: only the reference moves.
                r = reduction_db(reference_drift(n, *drift) * 10 ** (extra / 20))
            else:
                r = open_loop_trial(f, tk, fk, n, drift, extra)
            out[(f, name)] = r
    return out


def adaptive_convergence_margin(freqs=(80.0, 125.0, 250.0), n=20000):
    """Option (b): an error mic in the cup closes the loop per harmonic.

    A narrowband filtered-x LMS loop converges when the phase of its secondary-path
    model is within 90 deg of the true path. Model = nominal good-seal fit; truth =
    every fit, glasses included. Returns the worst phase error found per frequency.
    """
    res = {}
    for f in freqs:
        nominal = secondary_path(f, 2e-3, 0.06e-3)
        worst = 0.0
        for kind in FITS:
            err = np.degrees(np.abs(np.angle(secondary_path(f, *sample_fit(kind, n)) / nominal)))
            worst = max(worst, float(err.max()))
        res[f] = worst
    return res


def reference_snr():
    """Boom-mic reference SNR per harmonic, against the mic's own electrical noise.

    Assumptions, each stated in the brief section 3.1: a 3-blade prop at 2500 RPM
    (BPF 125 Hz); the BPF tone at 102 dB SPL at the head, each higher harmonic 7 dB
    lower (the 5 to 10 dB per harmonic of Smith 1989, via NTSB ERA16FA161); a
    first-order gradient capsule, flat at mid-band, so its plane-wave response
    falls 6 dB per octave below 1 kHz; a second-order roll-off at 100 Hz, the low
    end of the published boom-mic response; electrical noise 10 dB SPL in 1 Hz
    (a conservative figure for an electret at low frequency); a 1 Hz estimation
    band. A cabin field near or below its first modes has a smaller gradient than
    a plane wave, so the real pickup can be 10 to 20 dB lower again.
    """
    rows = []
    for k in range(1, 5):
        f = 125.0 * k
        level = 102.0 - 7.0 * (k - 1)
        grad = 20 * np.log10(f / 1000.0)
        x = f / 100.0
        hpf = 20 * np.log10(x**2 / np.sqrt((1 - x**2) ** 2 + (np.sqrt(2) * x) ** 2))
        noise = 10.0
        rows.append((k, f, level, grad, hpf, level + grad + hpf - noise))
    return rows


def main():
    print("Passive attenuation of the modelled cup (dB):")
    for kind in FITS:
        fit = sample_fit(kind, 4000)
        for f in (63.0, 125.0, 250.0):
            a = passive_attenuation_db(f, *fit)
            print(f"  {kind:10s} {f:5.0f} Hz  median {np.median(a):5.1f}  SD {a.std():4.1f}  "
                  f"10-90% {np.percentile(a, 10):5.1f} .. {np.percentile(a, 90):5.1f}")
    f0 = 1 / (2 * np.pi * np.sqrt(M_CUP * C_SERIES))
    print(f"  cup resonance {f0:.0f} Hz")

    print("\nOpen-loop error budget (single error source alone):")
    for g in (0.5, 1.0, 2.0, 3.0, 6.0):
        print(f"  level error {g:3.1f} dB -> {reduction_db(10 ** (g / 20)):5.1f} dB")
    for p in (3, 6, 10, 20, 30, 60):
        print(f"  phase error {p:3d} deg -> {reduction_db(np.exp(1j * np.deg2rad(p))):5.1f} dB")

    print("\nOption (a), open loop, tone reduction at the ear (dB):")
    res = run_scenarios()
    for (f, name), r in res.items():
        s = summary(r)
        print(f"  {f:5.0f} Hz  {name:44s} median {s['median']:5.1f}  "
              f"worst 10% {s['p10']:6.1f}  adds noise {100 * s['adds_noise']:4.1f}%")

    print("\nBoom-mic reference SNR per harmonic in a 1 Hz band (plane-wave case):")
    for k, f, level, grad, hpf, snr in reference_snr():
        print(f"  h{k} {f:5.0f} Hz  tone {level:5.1f} dB SPL  gradient {grad:6.1f}  "
              f"roll-off {hpf:5.1f}  SNR {snr:5.1f} dB")

    print("\nOption (b), adaptive with an error mic: worst secondary-path phase error")
    print("against a nominal profile (converges if < 90 deg):")
    for f, worst in adaptive_convergence_margin().items():
        print(f"  {f:5.0f} Hz  {worst:5.1f} deg")
    return res


def passive_transfer_spread(f, tune_kind, fly_kind, n, rng):
    """RMS dB and deg of the inside/outside transfer between two fits: the model's
    counterpart of ANR2's re-seat and glasses spread (boom-to-ear, same seat)."""
    w = 2 * np.pi * f
    zv = z_cav(w)
    t_tune = zv / (zv + z_path(w, *sample_fit(tune_kind, n, rng)))
    t_fly = zv / (zv + z_path(w, *sample_fit(fly_kind, n, rng)))
    r = t_fly / t_tune
    return (float(np.sqrt(np.mean((20 * np.log10(np.abs(r))) ** 2))),
            float(np.sqrt(np.mean(np.degrees(np.angle(r)) ** 2))))


def measured(path, n=20000):
    """Section 3.3 re-run with ANR2's measured same-fit drift per harmonic.

    path is the anr2_results.json that tools/anr_recording_analysis.py writes.
    The measured drift replaces the assumed 0.5 dB / 3 deg in every scenario, at
    each harmonic's measured frequency. Own seed, so the default run is unchanged.
    """
    rng = np.random.default_rng(7359)
    res = json.loads(open(path).read())
    rows = [s for s in SCENARIOS if not s[5]]
    print(f"Option (a), open loop, with the drift measured by ANR2 ({path}):")
    for h in res["harmonics"]:
        d = h["same_fit_drift"]
        if d is None:
            print(f"  h{h['k']}: no same-fit segments; nothing to run")
            continue
        f, drift = h["freq_hz"], (d["sigma_db"], d["sigma_deg"])
        print(f"  h{h['k']} {f:5.0f} Hz  measured same-fit drift {drift[0]:.2f} dB / {drift[1]:.1f} deg "
              f"(floor {h['measurement_floor']['sigma_db']:.2f} dB / "
              f"{h['measurement_floor']['sigma_deg']:.1f} deg)")
        out = [("same fit, measured drift", reduction_db(reference_drift(n, *drift, rng)))]
        for name, tk, fk, _drift, extra, _same in rows:
            out.append((name.replace("re-seated", "re-seated, measured drift", 1),
                        open_loop_trial(f, tk, fk, n, drift, extra, rng)))
        for name, r in out:
            s = summary(r)
            print(f"    {name:52s} median {s['median']:5.1f}  worst 10% {s['p10']:6.1f}  "
                  f"adds noise {100 * s['adds_noise']:4.1f}%")
        for label, key, fk in (("re-seat", "reseat", "good seal"), ("glasses", "glasses", "glasses")):
            m = h[key]
            mod = passive_transfer_spread(f, "good seal", fk, n, rng)
            got = "not recorded" if m is None else f"{m['sigma_db']:.2f} dB / {m['sigma_deg']:.1f} deg"
            print(f"    {label} passive-transfer spread: measured {got}; model {mod[0]:.2f} dB / {mod[1]:.1f} deg")


def figures(res):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink, ink2, grid = "#0b0b0b", "#52514e", "#e4e3df"
    series = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]
    plt.rcParams.update({
        "font.size": 10, "axes.edgecolor": ink2, "axes.labelcolor": ink,
        "xtick.color": ink2, "ytick.color": ink2, "axes.grid": True,
        "grid.color": grid, "grid.linewidth": 0.8, "axes.spines.top": False,
        "axes.spines.right": False, "figure.facecolor": "#fcfcfb",
        "axes.facecolor": "#fcfcfb",
    })

    # 1. The open-loop error budget: reduction vs level and phase error.
    g = np.linspace(-6, 6, 241)
    p = np.linspace(-60, 60, 241)
    G, P = np.meshgrid(g, p)
    R = reduction_db(10 ** (G / 20) * np.exp(1j * np.deg2rad(P)))
    fig, ax = plt.subplots(figsize=(7, 4.6))
    levels = [-6, 0, 3, 6, 10, 15, 20, 30]
    cs = ax.contourf(G, P, np.clip(R, -6, 30), levels=levels, cmap="Blues")
    cl = ax.contour(G, P, R, levels=[0, 6, 10, 20], colors=ink, linewidths=0.9)
    ax.clabel(cl, fmt="%d dB", fontsize=9)
    ax.set_xlabel("anti-noise level error (dB)")
    ax.set_ylabel("anti-noise phase error (deg)")
    ax.set_title("Tone reduction at the ear for a given anti-noise error\n"
                 "(below the 0 dB line the anti-noise adds noise)", color=ink, fontsize=11)
    fig.colorbar(cs, ax=ax, label="tone reduction (dB)")
    fig.tight_layout()
    fig.savefig("error_budget.png", dpi=130)
    plt.close(fig)

    # 2. Distribution of option (a) reduction at 125 Hz per scenario.
    fig, ax = plt.subplots(figsize=(7.5, 5.4))
    for i, (name, *_rest) in enumerate(SCENARIOS):
        r = np.sort(res[(125.0, name)])
        y = np.linspace(0, 1, r.size)
        ax.plot(r, y, color=series[i], linewidth=2, label=name)
    ax.axvline(0, color=ink2, linewidth=1, linestyle="--")
    ax.text(-0.6, 0.95, "adds noise", color=ink2, fontsize=9, ha="right")
    ax.text(0.6, 0.95, "reduces", color=ink2, fontsize=9, ha="left")
    ax.set_xlim(-10, 40)
    ax.set_xlabel("tone reduction at the ear, 125 Hz (dB)")
    ax.set_ylabel("fraction of trials at or below")
    ax.set_title("Option (a), open loop: reduction after calibration by ear",
                 color=ink, fontsize=11)
    ax.legend(fontsize=8, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2)
    fig.tight_layout()
    fig.savefig("open_loop_cdf_125hz.png", dpi=130)
    plt.close(fig)

    # 3. The model's passive attenuation against the published anchors.
    f = np.geomspace(31.5, 1000, 200)
    fig, ax = plt.subplots(figsize=(7, 4.2))
    for i, kind in enumerate(FITS):
        fit = sample_fit(kind, 2000)
        a = np.array([passive_attenuation_db(fi, *fit) for fi in f])
        ax.fill_between(f, np.percentile(a, 10, axis=1), np.percentile(a, 90, axis=1),
                        color=series[i], alpha=0.18, linewidth=0)
        ax.plot(f, np.median(a, axis=1), color=series[i], linewidth=2, label=f"model, {kind}")
    ax.errorbar([63, 125], [20.8, 17.4], yerr=[3.1, 2.1], fmt="o", color=ink, ms=6,
                capsize=3, label="Optime III, EN 352 mean +/- 1 SD")
    ax.set_xscale("log")
    ax.set_xticks([31.5, 63, 125, 250, 500, 1000])
    ax.set_xticklabels(["31.5", "63", "125", "250", "500", "1k"])
    ax.set_xlabel("frequency (Hz)")
    ax.set_ylabel("passive attenuation (dB)")
    ax.set_title("Modelled cup vs published data (band = 10th-90th percentile of fits)",
                 color=ink, fontsize=11)
    ax.legend(fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig("passive_model_check.png", dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--measured":
        measured(sys.argv[2])
    else:
        figures(main())
