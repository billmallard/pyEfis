# Round Gauges

A legacy panel has round holes. pyEFIS can drive a round display in one of
them, such as a 480x480 panel behind a 3 1/8 inch (about 70 mm) bezel, as a
dedicated gauge. Each round gauge is its own pyEFIS process with one screen,
fed by the same fix-gateway as the main display. It reads the bus and writes
nothing to it.

Three gauges ship:

| Config file | Screen | What it shows |
|---|---|---|
| `round_att.yaml` | `ROUND_ATT` | The attitude indicator with synthetic vision, and the autopilot mode line |
| `round_hsi.yaml` | `ROUND_HSI` | The HSI |
| `round_eng.yaml` | `ROUND_ENG` | RPM (`TACH1`) and manifold pressure (`MAP1`) on two arcs |

The flight plan and the autopilot head never go on a round gauge. They stay on
the main display.

## What a round gauge is made of

- **The top config**, for example `round_att.yaml`. It loads the round main
  settings and the one screen, and sets which screen shows. It has no data
  bindings, no key bindings and no outputs, so the gauge cannot change a value
  on the bus.
- **`main/round.yaml`**, shared by all three: a 480x480 window (not full
  screen), the gateway address (`FixServer`, `FixPort`; the same gateway as the
  main display), `nodeID: 2`, and `AuralEnabled: false`, because the main
  display already plays the alert tones.
- **The screen**, under `screens/round/`. These are ordinary screen files on a
  48 by 48 grid, so each cell is 10 pixels. Only the circle inscribed in the
  square shows on the panel; the corners are behind the bezel. Keep anything
  that carries information inside that circle.

On the attitude gauge, synthetic vision is on, with the makerplane-data paths
under `/data/makerplane-data`. If the GPU or the data is not there, it falls
back to sky and ground with SVS UNAVAIL. On another box, point the `svs:` paths
at your data, or set `enabled: false`.

The files are copied into `~/makerplane/pyefis/config/` with the rest of the
shipped configuration the next time pyEFIS starts.

## Running a round gauge beside the main display (X11)

Start it as a second process, with its config file and the place for its
window:

```sh
pyefis --config-file ~/makerplane/pyefis/config/round_att.yaml \
       -geometry 480x480+1440+0
```

`-geometry WxH+X+Y` is Qt's X11 option. It puts the window's top-left corner
at X,Y on the X screen. Under X11 every monitor is a region of one large
screen, so the X,Y you choose decides which monitor the gauge lands on. Run
`xrandr` to see where each output sits. For example, with the main display
on `HDMI-1` at `1920x1080+0+0` and the round panel on `HDMI-2` at
`480x480+1920+0`, start the gauge with `-geometry 480x480+1920+0`.
Without a window manager (the kiosk), the window goes exactly there and has no
title bar.

Run one process per gauge. Each needs the same environment as the main display
(`DISPLAY`, and `QT_QPA_PLATFORM=xcb`).

As a systemd user service, give each gauge its own state directory, so its
freeze monitor keeps its own record and never shares one with the main display:

```ini
[Service]
Environment=DISPLAY=:0 QT_QPA_PLATFORM=xcb XDG_STATE_HOME=%h/.local/state/round_att
ExecStart=%h/pyefis-venv/bin/pyefis --config-file %h/makerplane/pyefis/config/round_att.yaml -geometry 480x480+1920+0
Restart=always
```

Under systemd, `auto start: AUTO_START` in the round config follows
`AUTO_START` in your preferences, as the main display's config does.

## What a round gauge does not do yet

- **On eglfs** (the Pi with no desktop), a second pyEFIS process cannot reach
  another output, because only one process can drive the display hardware.
  Round gauges there have to wait for one pyEFIS that drives several outputs.
- Some cues pyEFIS draws over any screen sit near the corners and edges of the
  square, outside the circle. The startup notice, for example, is a banner
  along the bottom.
