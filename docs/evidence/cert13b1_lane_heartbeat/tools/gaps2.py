import re, sys, datetime as dt
pat = re.compile(r'^(\S+) \S+ \S+\[(\d+)\]: (.*)$')
def load(path):
    ev=[]
    for line in open(path):
        m=pat.match(line.strip())
        if m: ev.append((dt.datetime.fromisoformat(m.group(1)), m.group(2), m.group(3)))
    return ev
for path in sys.argv[1:]:
    ev=load(path)
    starts=sorted(t for t,p,msg in ev if 'Starting pyEFIS' in msg)
    armed={}
    for t,p,msg in ev:
        if 'frame monitor armed' in msg and p not in armed: armed[p]=t
    runstart={}
    for t,p,msg in ev:
        if 'Starting pyEFIS' in msg: runstart[p]=t
    rows=[]
    for t,p,msg in ev:
        s=re.search(r'stalled ([\d.]+) s',msg)
        if not s: continue
        v=float(s.group(1))
        nxt=[x for x in starts if x>t]
        dn=(nxt[0]-t).total_seconds() if nxt else None
        st=runstart.get(p); a=armed.get(p)
        phase = 'startup' if (a is None or t<=a) else ('shutdown' if dn is not None and dn<15 else 'running')
        rows.append((v,t,phase,(t-st).total_seconds() if st else None,dn))
    print("==",path)
    for ph in ('startup','running','shutdown'):
        vs=sorted([r for r in rows if r[2]==ph],reverse=True)
        print(ph, "n=%d"%len(vs), "max=%s"%(vs[0][0] if vs else None))
        for r in vs[:8]: print("   %.2f s at %s (+%ss after start, next start in %s s)"%(r[0],r[1].isoformat(),r[3],r[4]))
