# BRF7 (#788) evidence: a limit of 0 draws its band

`OILP` on a -50..50 range whose only limit is a low alarm of 0, value -10.
Left: horizontal bar; right: vertical bar. Gauge text is hidden (the render
host has no fonts); the value colour is pinned by
`tests/instruments/gauges/test_zero_limit.py`, as is the arc gauge.

- `before.png` -- `dev` at debc4abe: the value is past the alarm, but no red band.
- `after.png` -- this branch: red band from the range start to 0.

Regenerate (offscreen Qt):

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 docs/images/brf7/render.py docs/images/brf7/after.png
git archive debc4abe src | tar -x -C /tmp/devsrc
QT_QPA_PLATFORM=offscreen PYTHONPATH=/tmp/devsrc/src python3 docs/images/brf7/render.py docs/images/brf7/before.png
```
