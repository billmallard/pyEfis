# FUELRING1 evidence (pyEfis#977, AER-8789)

Design document: `docs/fuel_range_rings.md`.

## Sample frames (section 9): mockups

`fuelring_climb.png`, `fuelring_wind.png`, `fuelring_alternate.png`,
`fuelring_states.png`. The map is the real `MovingMap` with the Beelink's
installed packs; the rings and the fuel-over-destination box are painted over
the grab by the tool, from the document's formulas. Every line style, colour
and size is a placeholder. The airplane is the model of section 1.2 with 40 gal
aboard. Regenerate on the Beelink (pyEfis `9ae3b8d` produced the climb and wind
frames, `7af53a5` the alternate and states frames):

    QT_QPA_PLATFORM=offscreen ~/pyefis-venv/bin/python \
        tools/render_fuelring_frames.py --data /data/makerplane-data \
        --font B612 --out out/

## Climb replay (section 1)

`model_errors.png` and `model_errors.md`: the model trip, plan 16 gph and 165
KTAS:

    python3 tools/fuelring_replay.py --model --plan-ff 16 --plan-tas 165 --out out/

The plan-error runs in section 1.2 use `--plan-ff 18.4` and `--plan-ff 13.6`.

X-Plane replays (section 1.3), from the committed recordings:

    python3 tools/fuelring_replay.py --xplane docs/images/fuelring1/run1/fuel.jsonl.gz \
        --skip-s 103 --plan-ff 16.7 --plan-tas 159 --name xplane_run1 --out out/
    python3 tools/fuelring_replay.py --xplane docs/images/fuelring1/run2/fuel.jsonl.gz \
        --skip-s 28.8 --plan-ff 16.7 --plan-tas 159 --name xplane_run2 --out out/

`--skip-s` drops the air start: the recording's first row to the hook's CLIMB
line in `runN/fuelclimb.log`. `run1/` is session 7bfdd15e413d (1,000 fpm cap,
a 150 KIAS cruise climb), `run2/` is session e5d1276a0355 (2,500 fpm cap, 115
KIAS). Each holds the gzipped `fuel.jsonl`, the hook's log, the follower's
`events.log` and the session timeline.

`kit/`: the bench side. `profile.yaml` is run 1's session profile and
`profile_run2.yaml` run 2's; `fuelclimb.py` (as flown on run 2: `LEAN = False`,
`CLIMB_MAX` 2,500) flies the climb, cruise and descent and logs `fuel.jsonl`;
`session.sh` is the sim_follow.py start/stop hook; `fake_xp.py` is the
stand-in X-Plane it was rehearsed against (`python3 fake_xp.py 49111 3` then
`python3 fuelclimb.py out --xp 127.0.0.1 --port 49111`).
