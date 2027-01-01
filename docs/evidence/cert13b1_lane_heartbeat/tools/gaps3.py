import re, sys, datetime as dt
exec(open(__file__.replace('gaps3','gaps2')).read().split("for path in sys.argv")[0])
for path in sys.argv[1:]:
    ev=load(path)
    starts=sorted(t for t,p,msg in ev if 'Starting pyEFIS' in msg)
    armed={}; runstart={}
    for t,p,msg in ev:
        if 'frame monitor armed' in msg and p not in armed: armed[p]=t
        if 'Starting pyEFIS' in msg: runstart[p]=t
    end=ev[-1][0]
    # observed armed running time: from armed to next start (or end of log)
    hours=0
    for p,a in armed.items():
        nxt=[x for x in starts if x>a]; hours+=((nxt[0] if nxt else end)-a).total_seconds()/3600
    run_stalls={}
    for t,p,msg in ev:
        s=re.search(r'stalled ([\d.]+) s',msg)
        if not s or p not in armed or t<=armed[p]: continue
        nxt=[x for x in starts if x>t]
        if nxt and (nxt[0]-t).total_seconds()<15: continue
        run_stalls.setdefault(p,[]).append(float(s.group(1)))
    mx=[max(v) for v in run_stalls.values()]
    print(path, "runs armed=%d"%len(armed), "armed hours=%.0f"%hours, "span",ev[0][0].date(),end.date())
    for th in (1.0,1.5,2.0,2.5,3.0):
        print("  runs whose logged running stall reached %.1f s: %d"%(th,sum(1 for m in mx if m>=th)))
