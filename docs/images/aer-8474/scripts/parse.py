"""Parse map perf report blocks from a pyEfis journal (AER-8474)."""
import re, sys, json
def parse(path):
    out, cur = [], None
    for ln in open(path):
        m = re.search(r"python\[\d+\]: (.*)$", ln.rstrip("\n"))
        if not m: continue
        t = m.group(1)
        h = re.search(r"(\d\d:\d\d:\d\d):pyefis.instruments.map.perf - Map perf: (\d+) frames.*paint ms p50=([\d.]+) p95=([\d.]+) max=([\d.]+)", t)
        if h:
            cur = dict(t=h.group(1), frames=int(h.group(2)), paint_p95=float(h.group(4)), layers={})
            out.append(cur); continue
        if cur is None: continue
        l = re.match(r"\s+(\S+)\s+req=(\d+) start=(\d+) pub=(\d+) superseded=(\d+) render ms last=([\d.]+) max=([\d.]+)", t)
        if l:
            cur["layers"][l.group(1)] = dict(req=int(l.group(2)), pub=int(l.group(4)), last=float(l.group(6)), max=float(l.group(7)))
        g = re.search(r"gui gap p50=([\d.]+) p95=([\d.]+) max=([\d.]+) n=(\d+) >50ms=(\d+)", t)
        if g:
            cur.update(gap_p50=float(g.group(1)), gap_p95=float(g.group(2)), gap_max=float(g.group(3)), over=int(g.group(5)))
    return [b for b in out if "gap_p95" in b]
for p in sys.argv[1:]:
    b = parse(p)
    # skip the first 10 s: the startup render storm, the same in both runs
    steady = b[5:]
    p95 = sorted(x["gap_p95"] for x in steady)
    mx = max(x["gap_max"] for x in steady)
    over = steady[-1]["over"] - steady[0]["over"]
    ch = b[-1]["layers"].get("charts")
    print("%s: %d reports; steady %d: gui gap p95 median %.1f worst %.1f ms, max %.0f ms, >50ms ticks %d (from %d to %d); paint p95 worst %.1f ms"
          % (p, len(b), len(steady), p95[len(p95)//2], p95[-1], mx, over, steady[0]["over"], steady[-1]["over"], max(x["paint_p95"] for x in steady)))
    print("   charts layer:", ch)
    print("   per-report gap p95:", " ".join("%.0f" % x["gap_p95"] for x in b))
