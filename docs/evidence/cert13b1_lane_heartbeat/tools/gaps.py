import re, sys, datetime as dt
pat = re.compile(r'^(\S+) \S+ \S+\[(\d+)\]: (.*)$')
def parse(path):
    runs = {}; order = []
    sup2run = {}
    for line in open(path):
        m = pat.match(line.strip())
        if not m: continue
        t = dt.datetime.fromisoformat(m.group(1)); pid = m.group(2); msg = m.group(3)
        if 'Starting pyEFIS' in msg:
            runs[pid] = dict(start=t, stalls=[], armed=None, kill=None, restarts=None); order.append(pid); continue
        if pid not in runs:
            if 'frame supervisor' in msg:
                if 'killing pyEfis' in msg:
                    kp = re.search(r'pid (\d+)', msg).group(1)
                    if kp in runs: runs[kp]['kill'] = (t, msg)
                continue
            runs[pid] = dict(start=None, stalls=[], armed=None, kill=None, restarts=None); order.append(pid)
        r = runs[pid]
        s = re.search(r'stalled ([\d.]+) s', msg)
        if s: r['stalls'].append((t, float(s.group(1))))
        if 'frame monitor armed' in msg and r['armed'] is None: r['armed'] = t
        f = re.search(r'(\d+) freeze restart', msg)
        if f: r['restarts'] = int(f.group(1))
    return [ (p, runs[p]) for p in order ]
for path in sys.argv[1:]:
    rs = parse(path)
    print("==", path, "runs", len(rs))
    allpre=[]; allpost=[]; rows=[]
    for pid, r in rs:
        st = r['start'] or (r['stalls'][0][0] if r['stalls'] else None)
        pre = [v for t,v in r['stalls'] if r['armed'] is None or t <= r['armed']]
        post = [ (t,v) for t,v in r['stalls'] if r['armed'] is not None and t > r['armed']]
        mx = max([v for t,v in r['stalls']], default=0)
        allpre += pre; allpost += [v for t,v in post]
        rows.append((pid, st, r['armed'], mx, max(pre, default=0), post, r['kill'], r['restarts']))
    for row in rows:
        pid, st, ar, mx, mpre, post, kill, rest = row
        if mx >= 0.9 or post or kill or rest:
            el = lambda t: "%+.0fs" % (t - st).total_seconds() if st else "?"
            print(pid, st.isoformat() if st else None, "armed", el(ar) if ar else None, "max %.2f" % mx, "pre-arm max %.2f" % mpre,
                  "post-arm", [("%.2f" % v, el(t)) for t,v in post], "KILL" if kill else "", "restarts=%s" % rest if rest else "")
    print("runs with any logged stall >0.5:", sum(1 for r in rows if r[3] > 0))
    print("max pre-arm (startup/grace): %.2f" % max(allpre, default=0))
    print("max post-arm (logged): %.2f" % max(allpost, default=0), "n=", len(allpost))
    import collections
    hist = collections.Counter(round(r[3],1) for r in rows if r[3]>0)
    print("per-run max histogram (0.1 s bins):", sorted(hist.items()))
