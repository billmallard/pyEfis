# ANR2: one cabin recording and its analysis

Supports `docs/anr_intercom_study.md` (ANR1) section 9; backlog item ANR2,
epic pyEfis#741, board AER-7359.

The study's option (a) numbers rest on two inputs it cannot model:

1. **How steady the boom-mic-to-ear ratio stays at each prop harmonic** after
   calibration, across head turns, boom moves and power changes. The model
   (`docs/anr1-evidence/anr_model.py`) assumes 0.5 dB / 3 deg or 1.5 dB / 10 deg.
2. **How much of the noise at the ear is tonal.** If the prop harmonics carry
   most of the energy below 500 Hz, a tonal canceller takes most of the drone
   off. If broadband dominates, it only removes the hum.

One four-track recording in the airplane measures both. This directory holds the
run sheet, the segment file and, after the flight, the results.

| File | What it is |
|---|---|
| `README.md` | This run sheet, and the commands |
| `segments_template.csv` | The segment file for the run sheet below, with times to fill in |
| `anr2_results.json`, `anr2_report.md` | Written by the script after the flight (not yet) |
| `measured_output.txt` | `anr_model.py --measured` on those results (not yet) |

## Equipment

The recorder and mics are Bill's purchase. Nothing connects to the aircraft's
audio wiring except a Y-tap at the headset plug.

- **A recorder with four synchronous inputs**: one clock for all four tracks,
  either one multichannel WAV or one mono WAV per track from the same take.
  Record at 48 kHz, 24-bit or 32-bit float. Turn off any low-cut filter and
  limiter on all four inputs: the prop fundamental sits at 70 to 130 Hz.
- **Track 1, boom mic**: a Y-tap at the headset's mic plug. The intercom
  already biases the mic (8 to 16 V), so this input must be high-impedance and
  AC-coupled, with the recorder's plug-in power **off**. That keeps the recorder
  from adding its own bias to the aircraft's mic line.
- **Track 2, ear**: a miniature omni electret (lavalier type) taped inside one
  cup at the ear canal entrance. Run its lead under the cushion where a glasses
  temple would sit. Plug-in power on.
- **Track 3, cabin**: a small omni at head height, clear of the headset.
- **Track 4, tach**. Either option works:
  - the engine monitor's tach pickup, brought down to line level; or
  - a photodiode taped inside the windshield, looking through the prop disc.
    In daylight it sees one pulse per blade, so set `--ppr` to the blade count.
    This needs no aircraft wiring.

  The script needs clean edges, not an accurate level. With one pulse per blade
  (or with a magneto pickup's several per rev), half-order and odd-order phases
  are ambiguous. Their magnitudes and their ratios between channels are not.
  The prop harmonics are unaffected either way.

## Run sheet

Each segment is one steady minute. Before each one, say its label (the cabin
mic records it). Wait five seconds, then stay quiet and hold the condition for
the full minute. Speech in a segment only adds noise to the estimate, but a
quiet minute measures better. Turn the COM and intercom volume down during the
segments: audio in the headset reaches the ear mic and not the boom.

| # | Phase | Power | Seat | Condition | What to do |
|---|---|---|---|---|---|
| 1-3 | Ground | three RPMs | g | `runup` | Run-up, one minute at each RPM |
| 4 | Climb | climb | 1 | `climb` | Steady climb |
| 5 | Cruise | A | 1 | `still` | Head still, boom where you wear it. **This is the calibration** |
| 6 | Cruise | A | 1 | `head_turn` | Turn your head slowly left, then right, as when scanning |
| 7 | Cruise | A | 1 | `boom_move` | Move the boom to touch your lips, then 2 cm away, then back |
| 8 | Cruise | A | 1 | `still` | Head still again (the repeat) |
| 9 | Cruise | B | 1 | `still` | Second power setting, headset untouched |
| 10 | Cruise | B | 1 | `head_turn` | As row 6 |
| 11-15 | Cruise | A | 2 to 6 | `still` | Take the headset off and put it back on, once per row. New seat number each time |
| 16 | Cruise | A | 7 | `still` | Re-seat with glasses on (`glasses` = yes) |
| 17 | Cruise | B | 7 | `still` | Glasses still on, power B |
| 18 | Descent | descent | 7 | `descent` | Steady descent |

Rows 5 to 17 are what the analysis needs. The others feed the tonal split only.
Keep the headset's own volume knob where it is for the whole flight. Note the
prop's blade count, and the RPM and manifold pressure for powers A and B.

## The segment file

After the flight, listen to the cabin track for the labels and write one row
per segment into a copy of `segments_template.csv`:

```
start_s,end_s,power,seat,condition,glasses,note
```

- `start_s`, `end_s`: seconds from the start of the recording.
- `power`: a label. Segments with the same label share a power setting.
- `seat`: the same value means the headset was not touched between them.
  Each re-seat gets a new value.
- `condition`: `still`, `head_turn`, `boom_move`, or anything else (`runup`,
  `climb`, `descent`); other conditions feed the tonal split only.
- `glasses`: `yes` when glasses are on.

## What the script reports

`tools/anr_recording_analysis.py` locks to the tach. In each one-second block
of each segment, it least-squares fits every tach-locked order up to 500 Hz on
each track. That gives each harmonic's phasor, and the ear's broadband residual.
Then:

- **Same fit (the model input)**: for each seating, every block's boom-to-ear
  ratio against that seating's first `still` segment. Reported per harmonic in
  RMS dB and RMS degrees, overall and split by head turn, boom move, power and
  repeat. This replaces the model's assumed reference drift.
- **Measurement floor**: the block-to-block scatter within the calibration
  segment itself. If the same-fit spread is no larger than the floor, the
  recording cannot tell drift from noise at that harmonic.
- **Re-seat** and **glasses**: the `still` ratio of each seating against each
  other, at one power (the most common, or `--reseat-power`). This is the
  passive cup's change with a new fit. The model's fit distribution predicts it,
  and `anr_model.py --measured` prints the model's figure beside the measured
  one, as a check on the model.
- **Tonal versus broadband at the ear**: the share of the band power that is
  tach-locked, the share that is harmonics 1 to 3, and how far the band level
  drops if those three lose 15 dB. Reported per segment and over the cruise
  segments.

No mic is calibrated and the tach's zero angle is arbitrary, so only ratios
and phase differences are reported.

## Commands

From the repo root, for one four-channel WAV (channels 1 to 4 as in the run
sheet) and a two-blade prop with one tach pulse per rev:

```bash
python3 tools/anr_recording_analysis.py \
    --boom rec.wav:1 --ear rec.wav:2 --cabin rec.wav:3 --tach rec.wav:4 \
    --segments docs/anr2-evidence/segments.csv --blades 2 --ppr 1 \
    --out docs/anr2-evidence
cd docs/anr1-evidence
python3 anr_model.py --measured ../anr2-evidence/anr2_results.json \
    > ../anr2-evidence/measured_output.txt
```

For one mono file per track, give each file without a channel
(`--boom TR1.WAV --ear TR2.WAV ...`). The reader memory-maps the files, so an
hour-long recording (about 2 GB, or RF64 past 4 GB) is read one block at a
time. Other options: `--tach-falling`, `--tach-threshold`, `--orders` (shaft
orders to report, for a geared engine), `--band`, `--block`. See `--help`.

`tests/tools/test_anr_recording_analysis.py` checks the script against a
synthetic recording with known phasors, known ratio changes per condition and
known tone and noise powers.
