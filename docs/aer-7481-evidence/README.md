# AER-7481 (CASCHIME1) evidence: the power-up chime

## The recordings (for the project owner's ear)

What the player writes to the audio device, byte for byte, at the default volume
(`AuralVolume` 0.8), 48 kHz 16-bit mono. The sound is the project owner's to change
after the merge; it is a data change in `tones.TONES`.

| File | What it is |
|---|---|
| `chime.wav` | The power-up chime alone: 784, 988 then 1175 Hz (0.14, 0.14, 0.45 s, each dying away), once |
| `chime_then_caution.wav` | The chime, then at 2.0 s one caution cycle (1100 then 880 Hz), to hear the two side by side |
| `caution_at_start.wav` | A caution standing at start holds the chime (an alert outranks it); at 5.5 s the caution is acknowledged and the chime plays |
| `chime_spectrogram.png` | The spectrogram of `chime_then_caution.wav`: the chime rises, the caution falls. The upper bands are each note's second harmonic |
| `beelink/bench_chime.wav` | The bytes the Beelink's audio device received from the branch's player (below) |

Regenerate:

    PYTHONPATH=src QT_QPA_PLATFORM=offscreen python3 docs/aer-7481-evidence/make_recordings.py docs/aer-7481-evidence
    python3 docs/aer-7481-evidence/spectrogram.py docs/aer-7481-evidence

## The Beelink bench (2026-12-06, X11 kiosk, HDA Intel PCH / Realtek ALC897, headphone jack)

The branch's `TonePlayer`, built with the arguments `gui.py` passes, on the Beelink's
ALSA `default` (dmix, `Master` at 80% and unmuted), through an ALSA `file` tee
(`beelink/asound.conf`) that plays on to `default` and records every byte. Nothing
came from the bus: no `CASSEQ` and no `APDISC` (`CAS live: False` in `beelink/run.log`).
It ran from a scratch copy of the branch's `src/` (`git archive`), under the bench
lock, beside the live pyEfis, which shares the device through dmix. The scratch copy
was removed afterwards; the checkout and the active config were not touched.

    21:54:26.440 built TonePlayer on 'aer7481tap' in 0.139 s; CAS live: False
    21:54:26.444 aural: playing on ALSA device 'aer7481tap'
    21:54:26.444 aural: chime tone
    21:54:27.246 aural: silent
    21:54:30.484 pending after 4 s: []

The tee received 86,400 bytes, which is one 0.9 s chime cycle, **byte-identical** to
`Scheduler(volume=0.8).cycles["chime"]`, and nothing after it in the 4 s run. So the
device got exactly one chime, at once, with no bus input.

What this does not show:

- **The analogue output.** The tee records what pyEfis handed the device, not what
  came out of the jack. Hearing it through the mixer, the cable and a headset is the
  pilot's check, which is the point of the chime.
- **A full pyEfis boot on the bench.** The Beelink holds a staged review of another
  change (fix-gateway on `aer-7458/aud2-audio-rail`), so the branch was not staged and
  pyEfis was not restarted. The Pi 5 is not the aircraft's aural host
  (`AuralEnabled: false` is served by the configurator, `main/managed.yaml`), so it
  plays nothing. That `gui.py` builds the player with the chime queued at boot is
  pinned by `test_gui_aural_host_chimes_and_aural_off_does_not`.
