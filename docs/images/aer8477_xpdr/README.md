# xpdr evidence (XPDR3, pyEfis #919, AER-8477)

![the xpdr instrument on the Beelink against X-Plane, nine cases](bench_run2/sheet.png)

- `states.png`: the instrument in nine states, 400x240 each at 1:1, the
  real widget over the mock FIX db, offscreen: the report; the X-Plane bench
  (no `XPDRALT` or `XPDRADSB` writer, so no altitude and a dashed ADS-B
  lamp); the keypad with `77--` pending; a sent code not yet reported; a knob
  edit with its cursor; IDENT and STBY lit from the report; 7700, 7500 and
  7777 annunciated from `XPDRSPECIAL`.

      IFLAG_FONT_DIR=<dir of DejaVu TTFs, if not installed> QT_QPA_PLATFORM=offscreen \
        python docs/images/aer8477_xpdr/states.py . docs/images/aer8477_xpdr/states.png

- `radio_screen.png`: the bench RADIO screen (`radio_screen.yaml`, one `xpdr`)
  rendered offscreen at 1920x1080 over the mock FIX db seeded with the
  registry preview (1200, ALT, replying, ADS-B Out on). It also gives the
  click targets `bench_run1/xpdr3.py` uses: the code (372,298), the keys at
  rest (IDENT 341,518; VFR 810,518; STBY 224,622; ON 458,622; ALT 693,622;
  OFF 927,622) and the keypad (0-4 on y=518, 5-7, CLR, BKSP on y=622).

      IFLAG_FONT_DIR=<dir of DejaVu TTFs, if not installed> QT_QPA_PLATFORM=offscreen \
        python docs/images/aer8477_xpdr/render_screen.py . \
        docs/images/aer8477_xpdr/radio_screen.yaml docs/images/aer8477_xpdr/radio_screen.png

- `bench_dry_no_sim.png`: the same screen live on the Beelink (X11,
  1920x1080, x11grab), 2026-12-19 16:30Z, branch
  `aer-8477/xpdr3-glass-instrument` at `1afc8964` staged with
  `bench-deploy.sh --ref`, from `DRY=1 sh bench_run1/session.sh start` with
  no simulator running. Every XPDR key is old, so the instrument shows its
  stale look: red `XXXX` and `XXX`, the REPLY and ADS-B lamps, IDENT and the
  mode keys dashed, the special-code tile dashed, no altitude or flight ID.
  (`FREEZE MONITOR OFF` is the bench's own annunciation.) In the same
  rehearsal a click on IDENT wrote `XPDRCMD` = `1 IDENT` on the bench gateway,
  and nothing else (1 PASS, 0 FAIL).
- `bench_dry_keypad.png`: the same rehearsal, after a touch on the code and
  the digits 1 and 2: the keypad in place of the keys, the pending `12--` in
  the edit colour with the focus ring, and no `XPDRCMD` write. CLR twice then
  closed it. `session.sh stop` put the bench back on `dev` with its config
  restored.

- `bench_run1/`: the X-Plane session kit. `profile.yaml` is the sim-bench
  profile (V27 from HENER, autopilot coupled by the driver); `session.sh` the
  `sim_follow.py` hooks; `add_xpdr_block.py` turns on fix-gateway's XPDR1
  X-Plane `xpdr:` adapter (`vfr_code: 1200`) for the session only, since the
  bench's runtime `connections/xplane.yaml` has none; `xpdr3.py` drives the
  glass (xdotool clicks) and the knob (ENC3, ENC4, BTN3 on netfix) and judges
  each case on the bus: A the keypad sends one `CODE 4521` and nothing before
  the fourth digit; B IDENT one write per press, lit from `XPDRIDENT`; C the
  mode keys; D 7700 annunciated from `XPDRSPECIAL`; E VFR; F the knob dials
  2345 and the push sends; G the sim's transponder failure shows the fail
  look. Copy `bench-deploy.sh` and `sim_follow.py` from maos-workspace
  `processes/paperclip/scripts/` beside it, then
  `python3 sim_follow.py --sid <id> --dir . --on-start "sh session.sh start" --on-end "sh session.sh stop"`.

- `bench_run2/`: **the X-Plane run, 10 PASS, 0 FAIL.** xplane-bench session
  `ed88196058bb`, flown in daylight on 2026-12-19 on Bill's approval
  (01:53-02:08Z on the 20th), on the Beelink with pyEfis `dev` at `303fb756`
  (#935 merged) staged by `session.sh` (`BR=dev`). `steps.jsonl` is
  `xpdr3.py`'s record (every step with the bus at that moment), `seq.out` its
  log, `session.log` the hooks', and `frames/` an x11grab (1920x1080) after
  each case. Every verdict is judged on the bus: `XPDRCMD` as pyEfis wrote it
  (`1 CODE 4521`, `2 IDENT`, `3 IDENT`, `4 MODE STBY`, `5 MODE ALT`,
  `6 CODE 7700`, `7 VFR`, `8 CODE 2345`), and the XPDR keys as the adapter
  reported X-Plane. Case A also checks that no command left before the fourth
  digit. `XPDRALT` and `XPDRADSB` read old throughout (no writer on the bench),
  so the altitude is blank and the ADS-B lamp dashed. `sheet.png` is nine of
  the frames, the instrument's area at 1:2 (`python bench_run2/make_sheet.py`).
- The first session, `cf667d0d72ec` (bench `~/bench-scratch/aer-8477/session1`),
  is **invalid** and is not evidence either way. An hour before it flew, the
  bench's active fix-gateway config had been caught up with the checkout, which
  added fix-gateway's `xpdr:` block, shipped `enabled: false`. The
  `add_xpdr_block.py` of that time copied a file that already had the block
  unchanged, so the adapter stayed off and `xpdr3.py` aborted ("X-Plane never
  reported the transponder"). `bench_run1/add_xpdr_block.py` now turns an
  existing block on, as session 2's did.
- The IFLAG contact sheet is `../aer6952_iflag/xpdr.png`
  (`tools/render_flag_states.py`, the command is in its sidecar).
