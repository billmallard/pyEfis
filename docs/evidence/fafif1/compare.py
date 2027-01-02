import json, collections
import sys
a, b = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
n = collections.Counter(); ex = collections.defaultdict(list)
assert a.keys() == b.keys()
for k in a:
    x, y = a[k], b[k]
    if "err" in x or "err" in y:
        n["err_same" if x == y else "err_changed"] += 1; ex["err"].append((k, x.get("err"), y.get("err"))); continue
    if x["faf"]:
        same = x["faf"][1:] == y["faf"][1:] if y["faf"] else False
        n["had_faf_same" if same else "had_faf_CHANGED"] += 1
        if not same: ex["faf_changed"].append((k, x["faf"], y["faf"]))
    elif y["faf"]:
        n["gained_faf"] += 1; n["gained_at_" + y["faf"][2]] += 1
    else:
        n["still_none"] += 1; ex["none"].append(k)
    if (x["map"] or [0])[1:] != (y["map"] or [0])[1:]: n["map_changed"] += 1
    if x["legs"] != y["legs"]:
        xl, yl = x["legs"], y["legs"]
        if len(xl) != len(yl): n["slot_added" if len(yl) == len(xl) + 1 else "len_other"] += 1
        else:
            for p, q in zip(xl, yl):
                if p[3] != q[3]: n["alt_changed"] += 1; ex["alt"].append((k, p, q))
                if p[2] != q[2] and not (q[2] == "faf"): n["role_changed_other"] += 1; ex["role"].append((k, p, q))
print(dict(n))
for kk, v in ex.items(): print(kk, len(v), v[:6])
