# MISSHDG2: a heading leg in the missed, on the PFD and the map

Backlog item MISSHDG2 (pyEfis#1219, board AER-9722). The KHKY ILS RWY 24
missed as cycle 2613 codes it: `CA 241.4 +1700`, `VI 340 R`, `CF BZM 094 R
+4000`, `HM BZM`. fix-gateway MISSHDG1 (fix-gateway#908) flies the `VI`
coupled and joins the course; this item makes the displays say so.

## What these are: a replay of the bench's flight, not a photo of its glass

Each `pfd_map_<moment>.png` is the Beelink's served screen
(`screens/managed.yaml`, the config copied read-only from the bench on
2027-01-02) at 1920 x 1080, run offscreen in the agent container against a
private fix-gateway (netfix only, its own port). It is fed, by `feed.py`, the
keys the bench logged at that moment of MISSHDG1's KHKY flight in X-Plane
(fix-gateway `doc/evidence/misshdg1/k1/fix.jsonl.gz`, session d4bbf27cdb61,
2027-01-02 06:42Z): the engine's `FPLPHASE`, `FPLCRS`, `FPLTURN`, `FPLMSG`,
`WPNAME`, `WPDIS` and their fail flags, the autopilot's modes, position,
attitude and air data. The route is fix-gateway's encoder's KHKY ILS 24
(the same slots as `tests/flightplan/fixtures/heading_legs.json`).

What the log does not hold, and `feed.py` writes from the engine's contract:
`FPLFRLAT/LON` and `WPLAT/LON` (flagged failed on the heading leg; on the
`CF` its 50 nm course anchor and BZM), the CDI routed from `FPLCDI` with its
flag on `NAVSRC` 2, and `TRACKM`. The bench flew a route with two more slots
before the FAF, so `FPLACTLEG` is moved onto these slots.

What differs from the bench's glass:

- **The leg line is added** under the mode strip (row 7, column 30, 4 rows by
  72 columns), as GOMISS4's pictures placed it. The served panel does not
  carry it yet: where it sits is Bill's look.
- **No synthetic vision.** Offscreen Qt has no OpenGL; SVS is off in the copy
  and `wrap.py` gives the attitude a raster viewport.
- **The fonts are this container's** (B612 bundled; DejaVu Sans for a widget
  asking for DejaVu Sans Condensed).
- **No sensors, no navdata, no weather:** the map's base layers and the
  annunciators show what a bus with only these keys gives them.

## The moments

| File | Moment (from `FPLPHASE` rising to `HEADING`) | Leg line | HSI | Map |
|---|---|---|---|---|
| `pfd_map_heading.png` | t+60 s, on the 340 leg | `HEADING 340°, THEN JOIN 094° TO BZM` | NAV flag, `HEADING` under it, pointer 340 | the heading, magenta dash-dot, from the climb's end to BZM's course |
| `pfd_map_join.png` | t+160 s, the fly-by turn onto 094 (`FPLPHASE` TERM, the `VI` still active) | the same | needle back, no flag, pointer 094 | the same; the engine turns ahead of the drawn point, by the turn's lead |
| `pfd_map_course.png` | 15 s after `SEQ HDG 340 -> BZM` | `094° TO BZM`, then the hold | needle, pointer 094 | the course to BZM active |

`leg_line_<moment>_2x.png` and `hsi_<moment>_2x.png` are crops (x 280-990,
y 60-112; x 460-800, y 640-1040) enlarged 2x nearest-neighbour;
`map_<moment>.png` is the map's centre, 1:1.

On KHKY the engine writes `FPLTURN` empty throughout the heading leg: the
right turn from 241 to 340 is the short way, and the engine publishes a turn
only while it is owed the long way. So the flown line names no turn (the
spec, `docs/leg_line_widget_spec.md` 3.1.1).

## Regenerate

```sh
# a private gateway: database only, netfix on a free port (3710 here)
python3 -m fixgw.server --config-file gw.yaml   # from a fix-gateway dev checkout
# CAP holds bcfg/config: the Beelink's ~/makerplane/pyefis/config, copied, with
# FixPort 3710, screenWidth/Height 1920/1080, screenFullSize False,
# AuralEnabled false, a scratch FrameMonitorStateFile, svs off, and the
# leg_line above added under ap_annunciator in screens/managed.yaml
CAP=<scratch> K1=<fix-gateway>/doc/evidence/misshdg1/k1/fix.jsonl.gz \
  QT_QPA_PLATFORM=offscreen PYTHONPATH=<this checkout>/src \
  sh run.sh heading        # heading | join | course
```

`gw.yaml` is GOMISS4's (`../gomiss4/gw.yaml`) with the port changed.
