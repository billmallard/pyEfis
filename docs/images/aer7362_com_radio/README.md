# com_radio renders (AER-7362, pyEfis #750)

- `radio_screen.png`: the bench RADIO screen used for the X-Plane session,
  `radio_screen.yaml`, rendered offscreen at 1920x1080 over the render tool's
  demo COM values (`tools/render_instrument.py` `_DEMO_COM`). Top: COM1 with
  the volume and squelch row; bottom: COM2 without it. `render_screen.py` also
  prints where each radio's flip-flop key and standby box land on the screen,
  which the bench session clicks.
- `bench_dry_no_sim.png`: the same screen live on the Beelink (X11, 1920x1080,
  ffmpeg x11grab) during the hook rehearsal on 2026-12-05 at 16:17Z, with
  X-Plane not running: every frequency removed (red XXX), every lamp stale.
  The pointer is on COM1's flip-flop, where the rehearsal clicked; that
  click wrote `1 SWAP` to `COMCMD1`.
- The flag-state sheet is `../aer6952_iflag/com_radio.png`.

Regenerate, from the repo root (Linux, offscreen Qt):

```bash
export QT_QPA_PLATFORM=offscreen PYTHONPATH="$PWD/src:$PWD"
python docs/images/aer7362_com_radio/render_screen.py "$PWD" \
    docs/images/aer7362_com_radio/radio_screen.yaml \
    docs/images/aer7362_com_radio/radio_screen.png
python tools/render_flag_states.py --out /tmp/iflag --types com_radio
python tools/render_flag_states.py --out /tmp/iflag --types com_radio \
    --sheets docs/images/aer6952_iflag
```
