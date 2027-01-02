"""FAFIF1 (pyEfis#1217) census: every en route transition of every approach in a pack,
loaded with the real loader. Prints counts and writes a JSON of each plan's
FAF (ident, slot index, pt) so two branches can be compared.

    PYTHONPATH=<tree>/src python census.py procedures.sqlite out.json
"""
import collections, json, sys
from pyefis.flightplan import proc_load as L
from pyefis.flightplan.procedures import ProcedureIndex

pack, out = sys.argv[1], sys.argv[2]
idx = ProcedureIndex(pack)
import sqlite3
c = sqlite3.connect(pack)
procs = c.execute("select id, airport, ident from procedures where kind='approach' order by airport, ident").fetchall()
res = {}
stats = collections.Counter()
nofaf = []
for pid, apt, ident in procs:
    proc = idx.find(apt, "approach", ident)
    if proc is None:
        continue
    final = L._common_legs(idx, proc)
    fl = [l.flags or 0 for l in final]
    first_missed = next((n for n, f in enumerate(fl) if f & L.PACK_FIRST_MISSED), len(fl))
    map_i = next((n for n, f in enumerate(fl[:first_missed]) if f & L.PACK_MAP), None)
    codes_faf = any(f & L.PACK_FAF and (map_i is None or n < map_i) for n, f in enumerate(fl[:first_missed]))
    for t in L.transition_choices(idx, proc):
        key = f"{apt} {ident} {t}"
        try:
            segs = L.assemble(idx, proc, t, magvar=0.0)
        except Exception as e:
            res[key] = {"err": str(e)}
            stats["error"] += 1
            continue
        legs = [w for s in segs for w in s.legs]
        apr = segs[0].legs
        faf = [(n, w.id, w.pt) for n, w in enumerate(apr) if w.role == "faf"]
        rmap = [(n, w.id, w.pt) for n, w in enumerate(apr) if w.role == "map"]
        res[key] = {"faf": faf[0] if faf else None, "map": rmap[0] if rmap else None,
                    "codes_faf": codes_faf, "vectors": t == L.VECTORS,
                    "legs": [(w.id, w.pt, w.role, w.alt) for w in apr]}
        if t == L.VECTORS:
            stats["vectors"] += 1
            continue
        stats["enroute"] += 1
        if codes_faf:
            stats["enroute_codes_faf"] += 1
            if not faf:
                stats["enroute_codes_faf_no_faf"] += 1
                nofaf.append(key)
json.dump(res, open(out, "w"), indent=0)
print(dict(stats))
print("no-FAF approaches:", len({k.rsplit(' ', 1)[0] for k in nofaf}), "airports:", len({k.split()[0] for k in nofaf}))
print(collections.Counter(k.split()[1][0] for k in nofaf))
