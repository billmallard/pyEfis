# AER-7614 (BINDMERGE1) bench evidence

The Beelink bench, 2026-12-08. The live `databindings/default.yaml` was edited
to drop the ten MAPCTL2 entries (`TSBTN{id}53` to `62`), as on an install whose
file predates them. The Tessera APT key on the MAP page was pressed with the
firmware's own synthetic press (`AD_PRESS 7`, written to the panel's port by a
second writer; it enters the same queue as a touch). A rail tap has no
synthetic form, so `setup.sh` made the MAP page the panel's first page for the
run, and `restore.sh` put it back.

- `aer7614_apt_press_sheet.png`: the map half of the glass (x11grab), 0.75x.
  Top row dev 68a728fa, before and after the press: no change. Bottom row the
  branch, before and after: the KSBA symbol and the ARPT chip are gone, so the
  airports layer is off.
- `*-sigusr1.png`: pyEfis's own SIGUSR1 grabs, before and after, for dev and
  the branch. The GL attitude panel is blank in a SIGUSR1 grab on this box;
  that is expected.
- `bench_log.txt`: netfix reads of `MAPAIRPORTS` and `TSBTN153`, the merged-key
  log lines from the journal, and the pixel diffs.

Commands (bench `pyefis@10.110.10.241`, scripts copied to
`~/bench-scratch/aer7614/`):

```sh
flock -w 900 /tmp/pyefis-bench.lock sh -c 'sh setup.sh && ~/pyefis-venv/bin/python press.py dev'
# then: bench-deploy.sh --ref aer-7614/bindmerge1 --owner AVIONICS --issue AER-7614
flock -w 900 /tmp/pyefis-bench.lock ~/pyefis-venv/bin/python press.py branch
flock -w 900 /tmp/pyefis-bench.lock ~/pyefis-venv/bin/python press.py branch2   # layer back on
flock -w 900 /tmp/pyefis-bench.lock sh restore.sh
# then: bench-deploy.sh --restore --owner AVIONICS --issue AER-7614
```
