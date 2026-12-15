# AER-7614 (BINDMERGE1) bench evidence: stock and builder binding layers

The Beelink bench, 2026-12-09. `stage.sh` installs a builder bindings file
and restarts pyEfis; `press.py` presses the Tessera APT key with the firmware's
own synthetic press (`AD_PRESS 7`, a second writer on the panel's port, the
same queue as a touch) and records `MAPAIRPORTS`, `MAPFIXES` and `TSBTN153`
over netfix, with x11grab and SIGUSR1 frames before and after. A rail tap has
no synthetic form, so `stage.sh backup` made the MAP page the panel's first
page for the run; `stage.sh restore` put it back.

- `aer7614_layers_sheet.png`: the map half of the glass (x11grab), 0.75x.
  Row 1, dev with #774: a builder file with its own `TSBTN153` entry; one press
  turns airports off as well (the appended stock toggle also fired). Row 2,
  this branch, the bench's real 12-04 edited file without the MAPCTL2 lines:
  the press turns the airports layer off. Row 3, this branch, the file with
  its own `TSBTN153`: waypoints come on and airports stay on.
- `branch-old-*-sigusr1.png`: pyEfis's SIGUSR1 grabs for row 2. The GL
  attitude panel is blank in a SIGUSR1 grab on this box; that is expected.
- `installed-old.yaml`, `installed-lit.yaml`: the builder files installed.
  `after-first-start.yaml`: the old file after the one-time migration.
- `bench_log.txt`: journal lines, netfix reads, file shas, frame diffs.

Commands (bench `pyefis@10.110.10.241`, scripts in `~/bench-scratch/aer7614b/`):

```sh
L="flock -w 900 /tmp/pyefis-bench.lock"
$L sh -c 'sh stage.sh backup && sh stage.sh lit && ~/pyefis-venv/bin/python press.py dev-lit'
# bench-deploy.sh --ref aer-7614/bindmerge1 --owner AVIONICS --issue AER-7614
$L sh -c 'sh stage.sh old && ~/pyefis-venv/bin/python setvals.py MAPAIRPORTS=1 MAPFIXES=0 && ~/pyefis-venv/bin/python press.py branch-old && sh stage.sh restart'
$L sh -c 'sh stage.sh lit && ~/pyefis-venv/bin/python setvals.py MAPAIRPORTS=1 MAPFIXES=0 && ~/pyefis-venv/bin/python press.py branch-lit'
# bench-deploy.sh --restore, then: $L sh stage.sh restore (with dev running)
```
