# NRSTRWY1: short runways dimmed in the Direct-To nearest list (AER-7814)

## Bench (Beelink, 2026-12-11)

The live panel on the Beelink bench, `bench-deploy.sh --ref
aer-7814/nrstrwy1-dim-short-runways` (pyEfis d4dd023), right-hand pane
cropped (x 1248-1920, 672x1080) from an `ffmpeg -f x11grab` frame. The real
NASR airports pack; position parked (old) at 34.393N 119.841W, just south of
KSBA. The preference was added to the bench's `preferences.yaml.custom` for
the run and restored afterwards (`cmp` identical):

```yaml
nearest:
  min_runway_ft: 3000
```

Reached by taps: the `Flight Plan` tab, `DIRECT TO`, `NRST APT`.

| File | What it shows |
|------|---------------|
| `bench_min3000.png` | Preference set: every field under 3000 ft grey (KIZA 2803, KSZP 2665, CA97, 44CA, 5CN4, CL25), and every heliport too (its 40-96 ft pad is its "runway"). KSBA, 0CA4, KOXR, L88 (3380), KLPC, KCMA and KNTD stay white. |
| `bench_min3000_kiza_selected.png` | KIZA tapped: its row is selected, drawn dim cyan. |
| `bench_unset.png` | The same build with the preference removed: the same list, nothing dimmed. |

## Offscreen renders

Offscreen renders of the real `FlightPlan` widget's paint (Qt `offscreen`
platform, DejaVu fonts), Direct To page, NRST APT tab, 960x1080 (the
Beelink's right-hand pane). The nearest index is a stub holding the airports
around Santa Ynez with their longest-runway lengths; the aircraft is 4 NM
northwest of KIZA. The preference is `nearest: {min_runway_ft: 3000}`.

| File | What it shows |
|------|---------------|
| `before_min3000.png` | `dev` before this change, preference set: nothing dimmed. |
| `after_min3000.png` | This change, preference set: KIZA (2804), L52 (2325) and KSZP (2702) grey; still listed, length still drawn. |
| `after_min3000_sel.png` | As above with KSZP selected from its row: dim cyan. |
| `after_unset.png` | This change, no preference: byte-identical to `before_min3000.png`. |

Regenerate (from the repo root; `render.py` uses the in-memory FIX database
from `tests/mock_db`, as `conftest.py` does):

```bash
export QT_QPA_PLATFORM=offscreen PYTHONPATH=src
python3 docs/images/aer-7814/render.py docs/images/aer-7814/after_min3000.png 3000
python3 docs/images/aer-7814/render.py docs/images/aer-7814/after_min3000_sel.png 3000 KSZP
python3 docs/images/aer-7814/render.py docs/images/aer-7814/after_unset.png none
# before: the same command from a checkout of dev before this change
python3 docs/images/aer-7814/render.py before_min3000.png 3000
```
