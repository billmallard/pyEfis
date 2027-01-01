"""MEMSTALL1 (AER-8915): per-phase summary of one memstall.sh run directory.
GUI-thread CPU and state/wchan counts, V3D busy, CMA range and vmstat deltas,
split into before / during / after the memory load.  usage: analyze.py <run dir>"""
import json,sys,collections
d=sys.argv[1]
L=[json.loads(l) for l in open(d+"/samples.jsonl")]
meta={}
for l in open(d+"/run.log"):
    p=l.split()
    if p and p[0] in("load_start","load_end"): meta[p[0]]=float(p[1])
ls,le=meta["load_start"],meta["load_end"]
def ph(t): return "1pre" if t<ls else ("2load" if t<le else "3post")
HZ=100
acc=collections.defaultdict(collections.Counter); prev={}
vmf={}; vml={}; cma=collections.defaultdict(list); gpu=collections.defaultdict(float); gprev={}
for r in L:
    P=ph(r["t"]); vmf.setdefault(P,r["vm"]); vml[P]=r["vm"]; cma[P].append(r["vm"]["CmaFree"])
    for grp in("py","lw"):
        for pid,p in r[grp].items():
            for tid,g in p["th"].items():
                name = "GUI" if tid==pid else g["c"]
                k=(grp,pid,tid)
                if k in prev:
                    pu,pk,pt=prev[k]; dt=r["t"]-pt
                    a=acc[(grp,name,P)]; a["dt"]+=dt; a["cpu"]+=(g["u"]+g["k"]-pu-pk)/HZ
                    if name=="GUI": a["S_"+g["s"]]+=1; a["W_"+(g["w"] or "-")]+=1
                prev[k]=(g["u"],g["k"],r["t"])
            e=sum(v for kk,v in p["drm"].items() if "engine-render" in kk or "engine-bin" in kk)
            if (grp,pid) in gprev:
                pe,pt=gprev[(grp,pid)]; gpu[(grp,P)]+= (e-pe)/1e9; gpu[(grp,P,"dt")]+=r["t"]-pt
            gprev[(grp,pid)]=(e,r["t"])
out=collections.defaultdict(list)
for (grp,name,P),a in sorted(acc.items()):
    dt=a.pop("dt"); c=a.pop("cpu")
    if c/dt<0.03 and name!="GUI": continue
    out[P].append("%s:%s %.0f%%"%(grp,name,100*c/dt) + ((" "+str(a.most_common(4))) if name=="GUI" else ""))
for P in sorted(out):
    print(P, "CmaFree kB min/max", min(cma[P]), max(cma[P]))
    print("   vm delta", {k:vml[P][k]-vmf[P][k] for k in vmf[P] if k not in("CmaFree","MemFree","Dirty","nr_free_cma") and vml[P][k]!=vmf[P][k]})
    for grp in("py","lw"):
        dt=gpu.get((grp,P,"dt"),0)
        if dt: print("   %s V3D busy %.1f%%"%(grp,100*gpu[(grp,P)]/dt))
    for s in out[P]: print("  ",s)
