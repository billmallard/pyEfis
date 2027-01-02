# QUICK6 captures (AER-9706)

`probes.png`: each probe's own window grab (`QQuickWindow.grabWindow`), 1:1, from the record runs: Beelink X11
(`raw-beelink.tgz`, run `20270102T124432`), Pi 5 labwc and eglfs (`raw-pi5.tgz`, run `20270102T064235`). These are the
pixels the checks in `docs/perf/quick6/results.md` read. Made with:

```sh
QT_QPA_PLATFORM=offscreen python3 tools/quick6/sheet.py <beelink run> <pi5 run> docs/images/aer-9706/probes.png
```

The run directories' `png-*` folders (not kept in the tarballs) hold the grabs.
