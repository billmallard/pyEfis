import sys, sqlite3, collections, json
from pyefis.flightplan import proc_load as L
from pyefis.flightplan.procedures import ProcedureIndex
pack, out = sys.argv[1], sys.argv[2]; idx = ProcedureIndex(pack); c = sqlite3.connect(pack); res = {}
for apt, kind, ident in c.execute("select airport, kind, ident from procedures where kind in ('sid','star')"):
    proc = idx.find(apt, kind, ident)
    rws = L.runway_choices(idx, proc) or [None]
    for t in L.transition_choices(idx, proc):
        for r in rws:
            try: segs = L.assemble(idx, proc, t, r)
            except Exception as e: res[f"{apt} {kind} {ident} {t} {r}"] = str(e); continue
            res[f"{apt} {kind} {ident} {t} {r}"] = [(w.id, w.pt, w.alt, w.spd) for s in segs for w in s.legs]
json.dump(res, open(out, "w"))
print(len(res))
