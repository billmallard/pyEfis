#!/usr/bin/env python3
"""CRSVAR3 (AER-9721): the two needles on the KHKY ILS RWY 24 final, from the
bus log the flight kept (RUN/fix.jsonl, 5 Hz).

    python analyze.py RUN            # RUN/needles.png, RUN/table.md, RUN/summary.json

Both needles are fractions of full scale, on one axis:

- GPS: ``FPLCDI`` (``-FPLXTK / CDISCALE``, fix-gateway doc/flightplan_keys.md).
- Localizer: ``NAV1CDI``, X-Plane's ``nav1_hdef_dot`` times 0.4 (2.5 dots is
  full scale; the bench's connections/xplane.yaml).

The definition of done (pyEfis#1218): from 10 nm in, both centred together
to within a tenth of full scale. The window is 10 nm to the flight's end
(2 nm) from RW24, measured on the bus's own LAT/LONG.
"""
import gzip
import json
import math
import os
import sys

RW24 = (35.74498333, -81.37956111)
TAWBA = (35.786575, -81.305625)
WINDOW_NM = (2.0, 10.0)
TOL = 0.1


def dist_nm(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 3440.065 * math.asin(math.sqrt(h))


def rows(run):
    path = os.path.join(run, "fix.jsonl")
    f = open(path) if os.path.exists(path) else gzip.open(path + ".gz", "rt")
    for line in f:
        try:
            r = json.loads(line)
            out = {"t": r["t"], "lat": float(r["LAT"]), "lon": float(r["LONG"]),
                   "gps": float(r["FPLCDI"]), "loc": float(r["NAV1CDI"]),
                   "xtk": float(r["FPLXTK"]), "scale": float(r.get("CDISCALE") or "nan"),
                   "leg": r.get("FPLACTLEG"), "wp": r.get("WPNAME"), "aplat": r.get("APLAT")}
        except (KeyError, TypeError, ValueError):
            continue
        out["d"] = dist_nm((out["lat"], out["lon"]), RW24)
        yield out


def main():
    run = sys.argv[1]
    rs = list(rows(run))
    win = [r for r in rs if WINDOW_NM[0] <= r["d"] <= WINDOW_NM[1]]
    if not win:
        print("no rows inside %s nm" % (WINDOW_NM,))
        return 1
    worst = {k: max(win, key=lambda r: abs(r[k])) for k in ("gps", "loc")}
    diff = max(win, key=lambda r: abs(r["gps"] - r["loc"]))
    summary = {
        "rows": len(win), "from_nm": round(max(r["d"] for r in win), 2),
        "to_nm": round(min(r["d"] for r in win), 2),
        "gps_worst": round(worst["gps"]["gps"], 3), "gps_worst_at_nm": round(worst["gps"]["d"], 2),
        "loc_worst": round(worst["loc"]["loc"], 3), "loc_worst_at_nm": round(worst["loc"]["d"], 2),
        "worst_difference": round(diff["gps"] - diff["loc"], 3), "difference_at_nm": round(diff["d"], 2),
        "aplat": sorted({str(r["aplat"]) for r in win}),
        "within_a_tenth": abs(worst["gps"]["gps"]) <= TOL and abs(worst["loc"]["loc"]) <= TOL,
    }
    with open(os.path.join(run, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
    lines = ["| nm from RW24 | GPS (FPLCDI) | Localizer (NAV1CDI) | FPLXTK nm | CDISCALE |",
             "|---:|---:|---:|---:|---:|"]
    for mark in (10, 9, 8, 7, 6, 5, 4, 3, 2):
        r = min(win, key=lambda r: abs(r["d"] - mark))
        if abs(r["d"] - mark) < 0.3:
            lines.append("| %.1f | %+.3f | %+.3f | %+.3f | %.2f |" % (r["d"], r["gps"], r["loc"], r["xtk"], r["scale"]))
    with open(os.path.join(run, "table.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print(json.dumps(summary, indent=1))
    print("\n".join(lines))
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return 0
    fig, ax = plt.subplots(figsize=(9, 4.2), dpi=110)
    near = [r for r in rs if r["d"] <= 15.0]
    ax.plot([r["d"] for r in near], [r["gps"] for r in near], color="#c2185b", lw=1.6, label="GPS needle (FPLCDI)")
    ax.plot([r["d"] for r in near], [r["loc"] for r in near], color="#1565c0", lw=1.6, label="Localizer needle (NAV1CDI)")
    ax.axhspan(-TOL, TOL, color="#2e7d32", alpha=0.12, label="a tenth of full scale")
    ax.axvline(WINDOW_NM[1], color="#555", ls="--", lw=0.8)
    ax.axvline(dist_nm(TAWBA, RW24), color="#555", ls=":", lw=0.8)
    ax.text(dist_nm(TAWBA, RW24), 0.9, " TAWBA", fontsize=8, color="#555")
    ax.set_xlim(15.0, 0.0)
    ax.set_ylim(-1.0, 1.0)
    ax.set_xlabel("nm from RW24")
    ax.set_ylabel("fraction of full scale")
    ax.set_title("KHKY ILS RWY 24, GPS course flown coupled, NAV1 on IHKY")
    ax.grid(alpha=0.3)
    ax.legend(loc="lower left", fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(run, "needles.png"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
