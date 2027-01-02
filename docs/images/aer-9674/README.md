# AER-9674 (QUICK2): capture sheets

Built from the `cap-*`, `capns-*` and `cap-menu-*` runs in `docs/perf/quick2/raw-*.tgz` (their PNGs are not in
the tarballs) by:

```sh
SHEET_FONT=<DejaVuSans.ttf> QT_QPA_PLATFORM=offscreen python3 tools/quick2/sheet.py <runs dir> beelink docs/images/aer-9674/beelink
SHEET_FONT=<DejaVuSans.ttf> QT_QPA_PLATFORM=offscreen python3 tools/quick2/sheet.py <runs dir> pi5 docs/images/aer-9674/pi5
```

- `*/hsi.png`: the HSI's rectangle (411,742 425x425 in the main window, 20 px margin) on the screen (Beelink:
  scrot of the X screen, the main window on HDMI-2; Pi: grim of HDMI-A-2) beside `save_screenshot`'s grab, 1:1.
  The Pi's plain `QQuickWidget` and container rows are the supervisor-off reruns (`capns-*`).
- `beelink/menu.png`: the main window with the system menu open, on the screen, half size. The Pi's menu sheet is
  not kept: its stack-on-top and container runs were killed by the frame supervisor at the grab (README).
