"""Cut a Knoxville-area water db for the SVS captures (AER-7164).

OSM 'water' rows from a TN rebuild, plus the published pack's non-OSM rows
(Natural Earth lakes, ocean), so the before/after pair differs only in the
builder that made the OSM rows.

    python cut.py REPO_ROOT BUILD.sqlite PUBLISHED.sqlite OUT.sqlite
"""
import importlib.util
import sqlite3
import sys
from pathlib import Path

root = Path(sys.argv[1])
spec = importlib.util.spec_from_file_location(
    "m", root / "docs/images/aer4669/measure.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
build, pub, out = sys.argv[2:5]
box = [35.40, 36.50, -84.85, -83.35]
Path(out).unlink(missing_ok=True)
d = sqlite3.connect(out)
d.executescript(m.bw.SCHEMA)
b = sqlite3.connect(f"file:{build}?mode=ro", uri=True)
p = sqlite3.connect(f"file:{pub}?mode=ro", uri=True)
n1 = m._copy_rows(b, d, box)
n2 = m._copy_rows(p, d, box, ("lake", "ocean"))
d.commit()
print(out, n1, "rebuild rows +", n2, "published lake/ocean rows")
