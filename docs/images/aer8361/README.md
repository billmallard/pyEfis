# APTGT1 bench evidence (AER-8361)

Live Beelink PFD (X11, real glass via `ffmpeg -f x11grab` of `:0`), pyEfis
staged at `aer-8361/aptgt1-iassel-box` @ 955cecd0 with `bench-deploy.sh --ref`,
then restored to `dev`. X-Plane was off: IAS and every autopilot key were old,
`APENG` False, `APVERT` empty.

- `live_pfd_ap_off.png` -- the PFD with the autopilot off and IAS old: the
  IASSEL box at the top of the airspeed tape shows `---` (IASSEL 0), over the
  failed tape's red X, like the ALTSEL box (3000) on the altitude tape.
- `box_states_3x.png` -- the box, 3x nearest-neighbour, left to right:
  IASSEL set to 90 over netfix; after a Tessera IAS SEL press (`TSBTN143`
  pulsed, nodeID 1), the cyan focus ring; one wheel detent up (the inner knob
  while focused), IASSEL read back 91.0; focus released (`TSBTN140`) and
  IASSEL restored to 0.
- `ias_sel_key_map_tab.png` -- the whole screen at the focus step, half size:
  the right pane is on the Map tab, so the key reached the tape, not the
  autopilot panel.

Reproduce: stage the branch, then on the box
`flock -w 900 /tmp/pyefis-bench.lock sh seq.sh` (this directory) and copy
`/tmp/aer8361_*.png`. Crops: `(130,40,280,130)` scaled 3x for the strip,
`(100,0,1250,700)` for the PFD.
