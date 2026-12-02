# DCLTR3 evidence: the moving map at declutter levels 0 to 3

`map_dcltr0.png` to `map_dcltr3.png`: one scene (KSBA, track 250, 20 NM,
800x480, fixes and airways on) at each declutter level. Level 0 is the map as
configured; 1 drops roads (and rivers, no pack on this box); 2 also fixes and
airways; 3 also navaids and airports. The status chip shows `DCLTR -n` on
levels 1 to 3 (MAP-DCL-003).

Rendered on the Beelink bench (2026-12-02, AER-7157) from the branch's `src/`
and `tools/` copied to `~/bench-scratch/AER-7157`, with the installed
makerplane-data packs:

```
QT_QPA_PLATFORM=offscreen ~/pyefis-venv/bin/python \
    tools/render_map_declutter_evidence.py --data /data/makerplane-data \
    --lat 34.4262 --lon -119.8404 --track 250 --range 20 --out out/
```

The tool needs `tests/mock_db` beside `tools/` (render_instrument.py imports it).
