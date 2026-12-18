# INS12 prototype -- evidence only, never merged

Throwaway code from the INS12 spike (AER-8331, pyEfis#908). It measured real SVG faces for
`docs/instrument_art_spec.md` on `dev`. It is not product: INS15 and INS16 build the converter
from the spec, with their own tests. This branch is kept unmerged so the spec's numbers can
be regenerated; do not open a PR from it.

| File | What |
|---|---|
| `svg2art.py` | the converter: SVG to `art` elements in canvas units, refusals, warnings, stats |
| `render_art.py` | paints converted art with QPainter (`--qt`), or writes it as SVG nodes (`--svg`) |
| `compose.py`, `alt_live.yaml` | the Badseed altimeter art under a version 1 pointer and readout |
| `fetch_measured.sh` | fetches the three CC BY-SA faces into `measured/` (gitignored), hash-checked, for measurement only |
| `time_paint.py` | paint-only timing of each face's art, and of a cached blit |
| `time_parse.py` | the validator's three YAML passes over each converted `art` block |
| `env.sh` | offscreen Qt and headless Chromium in the agent sandbox, and `shot()` |

## Regenerate

From this directory, with a pyEfis `dev` checkout beside it at `../pyEfis`. The images use
only the two public-domain faces in `src/`:

```bash
. ./env.sh; mkdir -p out img; export BG='#707070'
for f in src/*.svg; do b=$(basename $f .svg)
  python3 svg2art.py $f -o out/$b.art.json
  shot $f img/${b}_before.png 300 300
  python3 render_art.py out/$b.art.json --span 300x300 --bg "$BG" --qt img/${b}_after_qt.png --svg out/$b.twin.svg
  shot out/$b.twin.svg img/${b}_after_svg.png 300 300
done
PYTHONPATH=../pyEfis/src python3 compose.py          # img/alt_composed_*.png (400 px, grey)
shot src/Altimeter.svg img/alt_src400.png 400 400
python3 -c "
from PIL import Image
n=['img/alt_src400.png']+['img/alt_composed_%s.png'%k for k in ['live700','live250','fail']]
o=Image.new('RGBA',(1600,400)); [o.paste(Image.open(f).convert('RGBA'),(400*i,0)) for i,f in enumerate(n)]; o.save('img/alt_composed.png')
o=Image.new('RGBA',(900,600))
for r,b in enumerate(['Altimeter','3-Pointer_Altimeter']):
  for c,k in enumerate(['before','after_qt','after_svg']): o.paste(Image.open('img/%s_%s.png'%(b,k)).convert('RGBA'),(300*c,300*r))
o.save('img/faces_before_after.png')"
```

The spec's numbers for the three CC BY-SA faces (element and point counts, paint and parse
times, B6 hits, the ASI's printed scale) are measurements only. To regenerate them, fetch the
files and run the converter and timing scripts on them; no image of them is made or kept:

```bash
./fetch_measured.sh
for f in measured/*.svg; do python3 svg2art.py $f -o out/$(basename $f .svg).art.json; done
python3 time_paint.py 480                            # on the Pi: ~/pyEfis/.venv/bin/python, QT_QPA_PLATFORM=offscreen
```

## Sources

Under the art-provenance rule in pyEfis `docs/instrument_art_spec.md` (Bill, 2026-12-17), only
public-domain faces are in `src/`. All from Wikimedia Commons, unmodified:

| File | Author | Licence | Where | Page |
|---|---|---|---|---|
| `Altimeter.svg` | Badseed | public domain | `src/` | https://commons.wikimedia.org/wiki/File:Altimeter.svg |
| `3-Pointer_Altimeter.svg` | Bsayusd | public domain | `src/` | https://commons.wikimedia.org/wiki/File:3-Pointer_Altimeter.svg |
| `Airspeed_indicator.svg` | Mysid | CC BY-SA 3.0 | measured only, fetched | https://commons.wikimedia.org/wiki/File:Airspeed_indicator.svg |
| `Airspeed_Indicator_mk.svg` | Marek Cel (original), Commons contributors | CC BY-SA 4.0 | measured only, fetched | https://commons.wikimedia.org/wiki/File:Airspeed_Indicator_mk.svg |
| `Altimeter_marekcel.svg` | Marek Cel | CC BY-SA 3.0 | measured only, fetched | https://commons.wikimedia.org/wiki/File:Altimeter_marekcel.svg |
