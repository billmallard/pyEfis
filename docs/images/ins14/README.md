# INS14 evidence: the art painter and cache (AER-8435, pyEfis#918)

## Sources

| File | What | Source |
|---|---|---|
| `alt_badseed.yaml` | the Badseed altimeter as an `art` block under v1 live parts | [File:Altimeter.svg](https://commons.wikimedia.org/wiki/File:Altimeter.svg), Badseed, **public domain**; converted by the INS12 prototype; the dial disc and the live parts are our own work |
| `alt_live.png`, `alt_bad.png`, `alt_old.png`, `alt_fail.png`, `alt_states.png` | that file drawn by the device widget at 700 ft in each quality state, 480 px | rendered on the Pi 5 bench |

No CC BY-SA face is in this directory (art spec, "Provenance of instrument art"). The timing
of the three CC BY-SA faces quoted in the PR was measured from files fetched into a scratch
directory by the INS12 prototype's `fetch_measured.sh`, and deleted.

## Regenerate

The face, from the INS12 prototype (branch `aer-8331/ins12-prototype-pd`, commit `a35c35a2`,
`ins12_prototype/`). Its converter predates `weight`; add the two lines below after its
`anchor` handling in `svg2art.py` so bold text stays bold (art spec section 3.4):

```python
            if tc.get("font-weight", "normal") in ("bold", "600", "700", "800", "900", "bolder"):
                body["weight"] = "bold"
```

```bash
python3 svg2art.py src/Altimeter.svg -o out/Altimeter.art.json          # in ins12_prototype/
python3 docs/images/ins14/build_face.py <path>/out/Altimeter.art.json  # in pyEfis; validates it
```

The captures, the timing and the stress cases, on the Pi 5 (pyEfis's venv, Qt 6.8.2), in a
scratch clone, under the bench lock:

```bash
export QT_QPA_PLATFORM=offscreen PYTHONPATH=src:.
~/pyEfis/.venv/bin/python docs/images/ins14/capture.py
~/pyEfis/.venv/bin/python tools/time_described_art.py \
    conformance/instrument_description/valid/art_face.yaml \
    docs/images/ins14/alt_badseed.yaml \
    conformance/instrument_description/valid/art_limits.yaml
~/pyEfis/.venv/bin/python docs/images/ins14/stress.py --span 480 800
```

`capture.py` and the timing draw through `DescribedInstrument` itself (the art cache
included), reading the key through the in-memory FIX client the tests use. They are offscreen
renders on the Pi, not grabs of the live eglfs display: the Pi has no screenshot path
(AER-2002). The widget paints with the same raster engine either way.
