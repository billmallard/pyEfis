# nav_radio evidence (NAVR3, pyEfis #763, AER-7591)

- `radio_screen.png`: the session's RADIO screen (`radio_screen.yaml`, two
  `nav_radio` instruments) rendered offscreen at 1920x1080 over the mock FIX
  db seeded with the registry preview (NAV1 and NAV2 on RZS, 114.90, VOR).
  It also gives the click targets `bench_run1/navr3.py` uses: NAV1 standby
  (429,382), NAV1 flip-flop (853,274), NAV2 flip-flop (853,804).

      IFLAG_FONT_DIR=<dir of DejaVu TTFs, if not installed> QT_QPA_PLATFORM=offscreen \
        python docs/images/aer7591_nav_radio/render_screen.py . \
        docs/images/aer7591_nav_radio/radio_screen.yaml docs/images/aer7591_nav_radio/radio_screen.png

- `bench_dry_no_sim.png`: the same screen live on the Beelink (X11,
  1920x1080, x11grab), 2026-12-08 16:00Z, branch `aer-7591/navr3-nav-radio`
  at `3e722bd0` staged with `bench-deploy.sh --ref`, from
  `DRY=1 sh bench_run1/session.sh start` with no simulator running. Every NAV
  key is old, so both radios show the fail look: red `XXX.XX` frequencies, no
  ident, the stale (dashed) tag. In the same rehearsal a click on NAV1's
  flip-flop wrote `NAVCMD1` = `1 SWAP` on the bench gateway (1 PASS, 0 FAIL);
  `session.sh stop` put the bench back on `dev` with its config restored.

- `bench_run1/`: the X-Plane session kit (see `navr3.py`'s header for the
  cases). `profile.yaml` is the sim-bench profile; `session.sh` the
  `sim_follow.py` hooks; `add_nav_block.py` turns on fix-gateway's NAVR1 X-Plane
  NAV adapter for the session only, since the bench's runtime
  `connections/xplane.yaml` predates it.

- `bench_run1/frames/case_<case>.png`, `seq.out`, `steps.jsonl`: the X-Plane run, sim-bench
  session `c0ab6a9cc17c`, 2026-12-09 05:16-05:33Z, on the Beelink with this
  branch at `14deb9a4` staged. `seq.out` is `navr3.py`'s verdict log (9 PASS,
  0 FAIL); each case is judged on X-Plane's reports on the bus, and each
  frame is an x11grab (1920x1080) taken right after its case. `sheet.png` is
  six of them, left half only, at 1:2 (`python bench_run1/make_sheet.py`).

- The IFLAG contact sheet is `../aer6952_iflag/nav_radio.png`
  (`tools/render_flag_states.py`, the command is in its sidecar).
