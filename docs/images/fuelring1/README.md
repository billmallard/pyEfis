# FUELRING1 evidence (pyEfis#977, AER-8789)

Design document: `docs/fuel_range_rings.md`.

## Sample frames (section 9): mockups

`fuelring_climb.png`, `fuelring_wind.png`, `fuelring_alternate.png`,
`fuelring_states.png`. The map is the real `MovingMap` with the Beelink's
installed packs; the rings and the fuel-over-destination box are painted over
the grab by the tool, from the document's formulas. Every line style, colour
and size is a placeholder. The airplane is the model of section 1.2 with 40 gal
aboard. Regenerate on the Beelink (pyEfis `9ae3b8d` produced these):

    QT_QPA_PLATFORM=offscreen ~/pyefis-venv/bin/python \
        tools/render_fuelring_frames.py --data /data/makerplane-data \
        --font B612 --out out/

## Climb replay (section 1)

`model_errors.png` and `model_errors.md`: the model trip, plan 16 gph and 165
KTAS:

    python3 tools/fuelring_replay.py --model --plan-ff 16 --plan-tas 165 --out out/

The plan-error runs in section 1.2 use `--plan-ff 18.4` and `--plan-ff 13.6`.

`kit/`: the bench side of xplane-bench session 7bfdd15e413d. `profile.yaml` is
the session profile; `fuelclimb.py` flies the climb, cruise and descent and
logs `fuel.jsonl`; `session.sh` is the sim_follow.py start/stop hook;
`fake_xp.py` is the stand-in X-Plane it was rehearsed against
(`python3 fake_xp.py 49111 3` then `python3 fuelclimb.py out --xp 127.0.0.1
--port 49111`).
