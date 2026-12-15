# KEYLATE1 bench evidence (AER-8209, pyEfis #877)

Captured on the Beelink (`10.110.10.241`) on 2026-12-15, with no change to the live
bench. `pyefis.service`, `fixgw.service` and both live config trees were left as they were.

- **Gateway:** the bench's own fix-gateway install (`dev` e71d43ac) on a copy of its live
  config, on port 3591. Only NETFIX, SYSTEM, COMPUTE and ANNUNCIATE are on. It starts with
  `c: 4`, restarts with `c: 6`, then restarts with `c: 4` again. At `c: 4` the profile's
  `aircraft.ini` loses its cylinder 5 and 6 lines, because a 4-cylinder gateway refuses to
  start on them.
- **pyEfis:** a scratch copy of the bench's live config, built on the live panel
  (`screens/managed.yaml`: CHT11-16 and EGT11-16 as six fixed bars each). The Engine tab
  is opened at start, and the copy runs offscreen at 1920x1080 against port 3591. Two src
  trees were run: `dev` (50c36e15) and this branch.
- **Feeder:** writes every cylinder's CHT and EGT twice a second over netfix, plus IAS and
  GS at 120 kt. The airspeed and groundspeed make pyEfis boot the PFD rather than the
  nav-data page.
- **Grabs:** SIGUSR1, at 35 s after start (gateway `c: 4`), 20 s after the `c: 6` restart,
  and 20 s after the restart back to `c: 4`.

These are offscreen frames rendered with the bench's fonts and bus. They are not a photo
of the kiosk glass, so the AI/SVS panel is blank.

| File | What it shows |
|---|---|
| `branch_engine_tab_x2.png` | Branch Engine tab, scaled 2x nearest-neighbour. Left to right: gateway `c: 4` (cylinders 5 and 6 failed), `c: 6` (5 and 6 live), back to `c: 4` (5 and 6 failed again). |
| `dev_control_engine_tab_x2.png` | `dev` Engine tab, scaled 2x. Left: gateway `c: 4`. Right: `c: 6`, where cylinders 5 and 6 are still failed. |
| `branch-*.png`, `dev-*.png` | The full 1920x1080 frames the crops come from. |
| `log_excerpt.txt` | From the same runs: the pyEfis lines for the missing keys, binding, link and watchdog, and the gateway's warnings. |

## Regenerate

```sh
D=~/bench-scratch/aer8209          # on the Beelink
mkdir -p $D/dev $D/branch          # put each pyEfis src tree in $D/<variant>/src
cp setup.sh run.sh $D/
sh $D/setup.sh                     # copies and edits the live configs (see the file)
sh $D/run.sh dev; sh $D/run.sh branch
ls $D/out                          # <variant>-{1-gateway-c4,2-gateway-c6,3-gateway-c4-again}.png
```

The crops are `x 1250..1920, y 0..280` of each frame, joined with an 8 px gap and scaled
2x.

## Not caused by this change: the gateway sometimes drops pyEfis after a restart

In some runs, just after a gateway restart, fix-gateway logged `Dropping client ...: it
stopped reading and its send queue is full (10000 messages)`. pyEfis then reconnected
2 s later. Out of the runs whose gateway log was kept, this happened in 1 of 3 on `dev`
and 2 of 4 on the branch. It happened on `dev` without this change, so it is not caused
by it. The window it fell in varied. In one early branch run (whose log was later
overwritten), the link watchdog held all data failed for about 25 s after the reconnect.
In the runs the frames above come from, the link was back before every grab: cylinders
1 to 4 read live in both `c: 6` frames.
