# audio_panel renders (AER-8480, AUD4)

The real `audio_panel` widget, offscreen, over `tools/render_instrument.py`'s
in-memory FIX seed (the AUD0 block at four stations, the record's preview at
the crew's seats, a passenger's first boot at seats 3 and 4, `AUDPATH` 3 SIM).

- `pilot_800x480.png`: seat 1, the pilot.
- `passenger_800x480.png`: seat 3 (`station: 3`): MODE reads SET BY CREW,
  MIC 1 and MIC 2 read CREW ONLY, ALERTS are the seat's own choice.

```bash
export QT_QPA_PLATFORM=offscreen PYTHONPATH="$PWD/src:$PWD"
python tools/render_instrument.py audio_panel --width 800 --height 480 \
    -o docs/images/aer8480_audio_panel/pilot_800x480.png
python tools/render_instrument.py audio_panel --width 800 --height 480 \
    --options '{"station": 3}' -o docs/images/aer8480_audio_panel/passenger_800x480.png
```

The flag states (old, bad, fail, never written, missing) are the IFLAG sheet,
`docs/images/aer6952_iflag/audio_panel.png`.
