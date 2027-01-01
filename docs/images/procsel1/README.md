# PROCSEL1 evidence (billmallard/pyEfis#1160)

The PROC page just opened from the FPL footer with an approach loaded. Plan
RZS -> KSBA; the approach loaded is KOXR's RNAV 07 via VTU. KSBA codes an
`R07` too (the installed pack codes `R07` at 114 airports), so the coded ident
alone does not say which airport's approach is loaded.

| File | Source | What it shows |
|---|---|---|
| `before_proc_opened_dev.png` | `dev` d8668f03 | Airport KSBA (the destination), approach and transition blank, although `LOADED: RNAV07.VTU` |
| `after_proc_opened.png` | this branch | Airport KOXR, approach RNAV07, transition VTU, the loaded legs previewed and LOAD live |
| `bench_beelink_proc_opened.png` | this branch, c90fdd19, run on the Beelink | The same page rendered on the bench itself: the bench's Python, Qt 6.8 and fonts, and its installed packs read in place from `/data/makerplane-data` |

`before`/`after` were rendered in the agent container with DejaVu fonts. The bench image
came from `bench_grab.sh`, run on the Beelink on 2026-12-30 under the bench lock. All three are offscreen renders of the real `FlightPlan` widget at the Beelink's
Flight Plan pane size (649 x 993), with the bench's installed procedures and
airports packs (AIRAC 2613, from the Beelink's `/data/makerplane-data`), with the bus faked
in-process, so neither the bench's gateway nor its display was touched (both
were held for perf runs). They are not photos of the glass.

```sh
PACKS=<dir holding procedures/current/procedures.sqlite and navdata/current/airports.sqlite>
FONTS=<dir of .ttf files>
# after (this branch):
PROCSEL1_PACKS=$PACKS EVIDENCE_FONT_DIR=$FONTS PROCSEL1_OUT=after_proc_opened.png \
QT_QPA_PLATFORM=offscreen PYTHONPATH=src:. python -m pytest \
    tests/instruments/flight_plan/render_procsel1_evidence.py --no-cov -q
# before: the same command with PYTHONPATH=<a dev checkout>/src:. and
# PROCSEL1_OUT=before_proc_opened_dev.png (the script uses only what dev has).
```
