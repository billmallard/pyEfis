# AER-9391 (TRIMPAL1): the editor's saved trim screen on the Beelink

The panel editor saves the three trim palette entries as
`bench/pfd.yaml` (verbatim from makerplane-data
`configurator/tools/renders/AER-9377/saved.yaml`: a vertical bar gauge on
`TRIMP`, horizontal ones on `TRIMR` and `TRIMY`, all `bar_style: trim`).
This kit shows that screen following X-Plane's trim on the Beelink.

- **The session** (`bench/profile.yaml`) is an xplane-bench
  external-controller session, submitted with
  `"controller": {"kind": "external", "data_out": "10.110.10.241:49005", "hold_s": 900}`.
  X-Plane stays paused in the hold the whole time and nothing flies it.
- **The bench side** is `sim_follow.py` (maos-workspace
  `makerplane/processes/paperclip/scripts/`) with
  `--on-start "flock -w 300 /tmp/pyefis-bench.lock sh session.sh start"`.
  `session.sh` waits for the hold, starts a scratch pyEfis (`setup.sh`,
  `run.sh`: the bench's dev checkout, offscreen 1280x800, aural off, its PFD
  replaced by `pfd.yaml`; nothing of the bench's is written or restarted),
  sets each trim dataref by DREF (`xp.py`) and takes a SIGUSR1 frame with the
  three keys read from netfix at the same moment (`grab.sh`, `keys.py`).

Frames are the bench's fonts and bus, not a photo of its glass.
