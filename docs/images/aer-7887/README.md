# NRSTHELI1: a fixed-wing aircraft's nearest list leaves heliports off (AER-7887)

## Bench (Beelink, 2026-12-12)

The live panel on the Beelink bench, `bench-deploy.sh --ref
aer-7887/nrstheli1-no-heliports` (pyEfis 7d7eb007), right-hand pane cropped
(x 1248-1920, 672x1080) from an `ffmpeg -f x11grab` frame. Position parked
(old) just south of KSBA, the same as the NRSTRWY1 frames in
`docs/images/aer-7814/`. Reached by taps: the `Flight Plan` tab, `DIRECT TO`,
`NRST APT`.

The bench's installed airports pack (2612) was built before the pack carried
a facility type. For frames 1 and 2 the flight-plan widget's `nasr_db_path`
in the bench's `screens/managed.yaml` was pointed at a pack built by this
branch's `tools/build_airport_db.py` from the FAA's NASR 26 Nov 2026 APT CSVs,
the same cycle. For frame 2 the preference below was added to
`preferences.yaml.custom`. Both files were restored afterwards (`cmp`
identical), and the bench was returned to `dev`.

```yaml
aircraft:
  category: fixed_wing
```

| File | What it shows |
|------|---------------|
| `bench_no_category.png` | The new pack, no category: every heliport listed (3CN2, 33CN, CA98, ...). Pixel-identical to `docs/images/aer-7814/bench_unset.png`. |
| `bench_fixed_wing.png` | The new pack, `fixed_wing`: no heliports. KSBA, KIZA, 0CA4, CA97, 44CA, KOXR, ... and the list fills on out to KVNY at 68 NM. |
| `bench_fixed_wing_old_pack.png` | `fixed_wing` with the bench's own pack, which has no facility type: every heliport listed, as before. Pixel-identical to `bench_unset.png` too. |

`bench.sh` is the script that produced them (run on the bench under
`flock -w 900 /tmp/pyefis-bench.lock`). Build the pack with:

```bash
python3 tools/build_airport_db.py --nasr-dir <dir with APT_BASE.csv, APT_RWY.csv, APT_RWY_END.csv> \
    --output airports.sqlite
```

The CSVs are in `https://nfdc.faa.gov/webContent/28DaySub/extra/26_Nov_2026_APT_CSV.zip`.
Pixel identity was checked with `PIL.ImageChops.difference(a, b).getbbox() is None`.

## The profile pulled (Beelink, 2026-12-12, after makerplane-data#379)

`bench_pulled_fixed_wing.png` is the same list, with the category served by
the configurator instead of set by hand. pyEfis 97b3da50 and makerplane-data
a6ea19f were on the bench. The bench's dev-configurator project has a
fixed-wing aircraft profile (AER-7920). `pyefis-data config-pull` printed
`aircraft category: fixed_wing` and added `aircraft: {category: fixed_wing}`
(with `units: {Pressure: inHg}`) to `preferences.yaml.custom`. The bench keeps
that pulled config. Only `nasr_db_path` was pointed at the same scratch pack as
above, and `screens/managed.yaml` was then restored (`cmp` identical).
`bench_pulled.sh` is the script.

The list is the same 25 fields in the same order as `bench_fixed_wing.png`,
with no heliports. Every bearing reads 2 to 3 degrees higher. Distances and
order are unchanged, so this is the magnetic reference, not the list. The bench
gateway took the WMM pack (fix-gateway #524, MAGVAR2) between the two frames.
