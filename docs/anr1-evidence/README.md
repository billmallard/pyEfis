# ANR1 evidence: the cup model and its figures

Supports `docs/anr_intercom_study.md` (ANR1, pyEfis#743, board AER-7317).

## Regenerate

```bash
cd docs/anr1-evidence
python3 anr_model.py > model_output.txt
```

Needs numpy and matplotlib. The random seed is fixed (7317), so the output and
the three PNGs regenerate byte-for-byte on the same library versions (written
with numpy 2.5.2, matplotlib 3.11.2).

With the measured inputs from the ANR2 recording (`docs/anr2-evidence/`):

```bash
python3 anr_model.py --measured ../anr2-evidence/anr2_results.json \
    > ../anr2-evidence/measured_output.txt
```

That re-runs the section 3.3 scenarios with each harmonic's measured same-fit
drift in place of the assumed one, at the measured harmonic frequencies, and
prints the measured re-seat and glasses spread beside the model's. It has its
own seed (7359), so the default run above is unchanged.

| File | What it is |
|---|---|
| `anr_model.py` | Lumped model of one ear cup, the open-loop error budget, the Monte Carlo of option (a), the option (b) convergence check, the reference SNR table |
| `model_output.txt` | Every number the brief quotes from the model |
| `passive_model_check.png` | The modelled cup's passive attenuation against the EN 352 Optime III points |
| `error_budget.png` | Tone reduction against anti-noise level and phase error (model-independent) |
| `open_loop_cdf_125hz.png` | Option (a) reduction at 125 Hz after calibration by ear, five scenarios |

## What the model is, and is not

- It is a study aid. Its parameters were chosen to reproduce published passive
  attenuation (EN 352 Optime III, and the spectacle-temple loss), not measured on
  a headset. Its glasses loss at 125 Hz is smaller than the published figures, so
  it is optimistic for option (a).
- The speaker is a fit-independent volume source. A real driver's output also
  changes with the load the leak puts on it. That is not modelled.
- The "reference drift" (how the boom-mic-to-ear ratio moves after calibration)
  is an **input**, not a result: 0.5 dB / 3 deg and 1.5 dB / 10 deg are
  assumptions. The recording in brief section 9 measures it, and `--measured`
  runs the model with the measured value.
- Every option (a) scenario assumes the by-ear null was perfect at the moment of
  tuning. How deep a person actually tunes is not modelled.
