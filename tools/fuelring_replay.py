#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Replay fuel-over-destination estimators against a recorded flight
(FUELRING1, pyEfis#977, AER-8789; docs/fuel_range_rings.md section 1).

Each estimator turns the fuel on board, the fuel flow, the groundspeed and the
distance still to fly into "fuel over destination" (FOD) at every sample. The
truth is the fuel on board when the aircraft actually reached the destination.
The error at time t is FOD(t) minus that truth: negative reads low (cries
wolf), positive reads high (the unsafe direction).

The fuel on board used here is the recording's own (X-Plane's tank total, or
the model's), not the fuel plugin's integral. The integrator is checked on its
own (FUELC3: 3.584 gal against X-Plane's 3.569 gal, fix-gateway
doc/evidence/aer-8045-fuelc3-xplane/), so what is measured here is the
projection, not the totalizer.

Estimators (section 1 of the design document says why each exists):

  live       FUELDEST as shipped: FOB - FF * DIST / GS, this instant's flow
             and groundspeed.
  avg5       the same, with FF and GS each averaged over the last 5 minutes.
  avg10      over the last 10 minutes.
  planned    before the flight first settles, the pilot's planned cruise flow
             and true airspeed, with this instant's wind component
             (GS - TAS); after it, live.
  blank      nothing until the flight first settles; live after.
  settled    fuel per nm from the last settled stretch (level, steady flow,
             2 minutes), held while climbing, descending or manoeuvring;
             before the first settle, the planned figure if there is one,
             else nothing.

"Settled": over the last 120 s every |VS| < 300 fpm and the flow stayed within
10 % of its mean.

    python3 tools/fuelring_replay.py --xplane fuel.jsonl --out DIR [--skip-s S] [--plan-ff G --plan-tas K]
    python3 tools/fuelring_replay.py --model --out DIR

Writes DIR/<name>_series.csv (every estimator at every sample),
DIR/<name>_errors.md (the error table) and DIR/<name>_errors.png.
"""

import argparse
import csv
import gzip
import json
import math
import os

KG_PER_GAL = 6.0 * 0.45359237      # avgas at 6.0 lb/gal, as X-Plane's fuel load
SETTLE_S = 120.0
SETTLE_VS = 300.0
SETTLE_FF = 0.10
ESTIMATORS = ("live", "avg5", "avg10", "planned", "blank", "settled")

# The xplane-bench route the FUELRING1 session flew (kit/fuelclimb.py).
HYP = (37.21943255, -120.40021836)
DEST = (36.96344135, -120.20460410)
HYP_DEST_NM = 18.0


def nm_between(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = (math.sin((la2 - la1) / 2) ** 2
         + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2)
    return 2 * 3440.065 * math.asin(math.sqrt(h))


# ----------------------------------------------------------------------------
# Inputs: rows of t (s), alt_ft, vs_fpm, gs_kt, tas_kt, ff_gph, fob_gal, dist_nm
# ----------------------------------------------------------------------------
def load_xplane(path, skip_s=0.0):
    """The FUELRING1 hook's fuel.jsonl.  Distance to go is along the route,
    via HYP until past it, as the hook flew it.  The recording ends at the
    destination: rows after the closest approach to DEST are dropped."""
    rows = []
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt") as fh:
        for line in fh:
            r = json.loads(line)
            if not all(k in r for k in ("lat", "lon", "elev_m", "gs_ms", "tas_ms", "ff_kgs",
                                        "fuel_kg", "vs_fpm")):
                continue
            if r.get("paused", 0) > 0.5:
                continue
            p = (r["lat"], r["lon"])
            dist = nm_between(p, HYP) + HYP_DEST_NM if p[0] > HYP[0] else nm_between(p, DEST)
            rows.append({"t": r["t"], "alt_ft": r["elev_m"] * 3.28084, "vs_fpm": r["vs_fpm"],
                         "gs_kt": r["gs_ms"] * 1.943844, "tas_kt": r["tas_ms"] * 1.943844,
                         "ff_gph": r["ff_kgs"] * 3600.0 / KG_PER_GAL,
                         "fob_gal": r["fuel_kg"] / KG_PER_GAL, "dist_nm": dist,
                         "past_hyp": p[0] <= HYP[0]})
    t0 = rows[0]["t"] + skip_s
    rows = [r for r in rows if r["t"] >= t0]
    for r in rows:
        r["t"] -= t0
    # Arrival: the closest approach to DEST once past HYP.
    past = [i for i, r in enumerate(rows) if r["past_hyp"]]
    if past:
        arr = min(past, key=lambda i: rows[i]["dist_nm"])
        rows = rows[:arr + 1]
        for r in rows:
            r["dist_nm"] = max(0.0, r["dist_nm"] - rows[-1]["dist_nm"])
    return rows


def model_flight(dist_nm=150.0, cruise_ft=8500.0, field_ft=0.0, wind_kt=-20.0, dt=1.0):
    """A model SR22-class trip, not a measurement: full-rich climb at 100
    KIAS, a leaned 75 % cruise, a 500 fpm cruise descent.  ``wind_kt`` is the
    along-track component (negative = headwind).  The numbers are typical
    POH-class figures, rounded, so the shape of each estimator's error can be
    seen on a longer trip than the bench flies."""
    rows, t, alt, flown, fob = [], 0.0, field_ft + 50.0, 0.0, 80.0
    phase = "climb"
    while flown < dist_nm:
        sigma = (1 - 6.8756e-6 * alt) ** 4.2559
        if phase == "climb":
            ias, vs = 100.0, 900.0 - 400.0 * alt / 8500.0
            ff = 26.0 * (0.75 + 0.25 * sigma)
            if alt >= cruise_ft:
                phase, alt = "cruise", cruise_ft
        if phase == "cruise":
            ias, vs, ff = 145.0, 0.0, 16.0
            tas = ias / math.sqrt(sigma)
            descent_nm = (cruise_ft - field_ft - 1000.0) / 500.0 / 60.0 * (tas + 10 + wind_kt)
            if dist_nm - flown <= descent_nm:
                phase = "descent"
        if phase == "descent":
            ias, vs, ff = 150.0, -500.0, 11.0
            if alt <= field_ft + 1000.0:
                ias, vs, ff = 110.0, 0.0, 10.0
        tas = ias / math.sqrt(sigma)
        gs = tas + wind_kt
        rows.append({"t": t, "alt_ft": alt, "vs_fpm": vs, "gs_kt": gs, "tas_kt": tas,
                     "ff_gph": ff, "fob_gal": fob, "dist_nm": dist_nm - flown})
        alt += vs / 60.0 * dt
        flown += gs * dt / 3600.0
        fob -= ff * dt / 3600.0
        t += dt
    rows.append({**rows[-1], "t": t, "fob_gal": fob, "dist_nm": 0.0})
    return rows


# ----------------------------------------------------------------------------
# Estimators
# ----------------------------------------------------------------------------
class Window:
    """Samples over the last ``span`` seconds."""

    def __init__(self, span):
        self.span, self.rows = span, []

    def add(self, r):
        self.rows.append(r)
        while self.rows and r["t"] - self.rows[0]["t"] > self.span:
            self.rows.pop(0)

    def full(self):
        return len(self.rows) > 1 and self.rows[-1]["t"] - self.rows[0]["t"] >= 0.95 * self.span

    def mean(self, k):
        return sum(r[k] for r in self.rows) / len(self.rows)


def settled(win):
    if not win.full():
        return False
    ffm = win.mean("ff_gph")
    return (all(abs(r["vs_fpm"]) < SETTLE_VS for r in win.rows) and ffm > 0
            and max(abs(r["ff_gph"] - ffm) for r in win.rows) <= SETTLE_FF * ffm)


def replay(rows, plan_ff=None, plan_tas=None):
    """Each row gains fod_<est> (gal, None = blank) and basis_<est> (gal/nm)."""
    w5, w10, ws = Window(300.0), Window(600.0), Window(SETTLE_S)
    first_settle, held = None, None
    for r in rows:
        for w in (w5, w10, ws):
            w.add(r)
        gs = max(1.0, r["gs_kt"])
        live = r["ff_gph"] / gs
        b = {"live": live,
             "avg5": w5.mean("ff_gph") / max(1.0, w5.mean("gs_kt")),
             "avg10": w10.mean("ff_gph") / max(1.0, w10.mean("gs_kt"))}
        now_settled = settled(ws)
        r["settled"] = now_settled
        if now_settled:
            first_settle = first_settle if first_settle is not None else r["t"]
            held = ws.mean("ff_gph") / max(1.0, ws.mean("gs_kt"))
        planned = None
        if plan_ff and plan_tas:
            planned = plan_ff / max(1.0, plan_tas + (r["gs_kt"] - r["tas_kt"]))
        before = first_settle is None
        b["planned"] = (planned if before else live)
        b["blank"] = None if before else live
        b["settled"] = held if held is not None else planned
        for k in ESTIMATORS:
            r["basis_" + k] = b[k]
            r["fod_" + k] = None if b[k] is None else r["fob_gal"] - b[k] * r["dist_nm"]
    return rows


def phases(rows):
    """(name, t_start, t_end): climb until the first level-off, descent from
    the last sustained descent, cruise between."""
    toc = next((r["t"] for r in rows if r["t"] > 60 and abs(r["vs_fpm"]) < 150), rows[-1]["t"])
    tod = rows[-1]["t"]
    for r in reversed(rows):
        if r["vs_fpm"] < -300:
            tod = r["t"]
    # the start of the last descent stretch
    later = [r for r in rows if r["t"] > toc + 60 and r["vs_fpm"] < -300]
    tod = later[0]["t"] if later else rows[-1]["t"]
    return toc, tod


def moments(rows, toc, tod):
    end = rows[-1]["t"]
    named = [("1 min after the start", 60.0), ("mid-climb", toc / 2), ("top of climb", toc),
             ("TOC + 2 min", toc + 120), ("TOC + 5 min", toc + 300), ("TOC + 10 min", toc + 600),
             ("mid-cruise", (toc + tod) / 2), ("top of descent", tod),
             ("mid-descent", (tod + end) / 2)]
    out = []
    for name, t in named:
        if t > end or (name.startswith("TOC +") and t > tod):
            continue
        r = min(rows, key=lambda x: abs(x["t"] - t))
        out.append((name, r))
    return out


def write(rows, name, out, title, truth):
    os.makedirs(out, exist_ok=True)
    cols = ["t", "alt_ft", "vs_fpm", "gs_kt", "tas_kt", "ff_gph", "fob_gal", "dist_nm", "settled"] + \
        ["fod_" + k for k in ESTIMATORS]
    with open(os.path.join(out, name + "_series.csv"), "w", newline="") as fh:
        wr = csv.writer(fh)
        wr.writerow(cols)
        for r in rows:
            wr.writerow([("" if r[c] is None else (round(r[c], 3) if isinstance(r[c], float) else r[c]))
                         for c in cols])
    toc, tod = phases(rows)
    lines = ["# %s" % title, "",
             "Fuel actually on board at the destination: **%.1f gal**. Error = the estimate "
             "minus that; negative reads low, positive reads high (unsafe). `-` = no figure shown." % truth,
             "", "Top of climb at %.0f s, top of descent at %.0f s, arrival at %.0f s." % (toc, tod, rows[-1]["t"]),
             "", "| Moment | t (s) | Alt (ft) | FF (gph) | GS (kt) | To go (nm) | " +
             " | ".join(ESTIMATORS) + " |", "|---" * (6 + len(ESTIMATORS)) + "|"]
    for label, r in moments(rows, toc, tod):
        errs = ["-" if r["fod_" + k] is None else "%+.1f" % (r["fod_" + k] - truth) for k in ESTIMATORS]
        lines.append("| %s | %.0f | %.0f | %.1f | %.0f | %.1f | %s |" % (
            label, r["t"], r["alt_ft"], r["ff_gph"], r["gs_kt"], r["dist_nm"], " | ".join(errs)))
    lines += ["", "| Estimator | Worst low in climb | Worst high anywhere | Mean abs, cruise | Shown from (s) |",
              "|---|---|---|---|---|"]
    for k in ESTIMATORS:
        climb = [r["fod_" + k] - truth for r in rows if r["t"] <= toc and r["fod_" + k] is not None]
        allv = [r["fod_" + k] - truth for r in rows if r["fod_" + k] is not None]
        cru = [abs(r["fod_" + k] - truth) for r in rows if toc < r["t"] < tod and r["fod_" + k] is not None]
        shown = next((r["t"] for r in rows if r["fod_" + k] is not None), None)
        lines.append("| %s | %s | %s | %s | %s |" % (
            k, "%+.1f" % min(climb) if climb else "-", "%+.1f" % max(allv) if allv else "-",
            "%.2f" % (sum(cru) / len(cru)) if cru else "-", "%.0f" % shown if shown is not None else "never"))
    with open(os.path.join(out, name + "_errors.md"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    plot(rows, name, out, title, truth, toc, tod)
    print("\n".join(lines))


def plot(rows, name, out, title, truth, toc, tod):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    colors = {"live": "#2a78d6", "avg5": "#eb6834", "avg10": "#1baf7a", "planned": "#eda100",
              "blank": "#e87ba4", "settled": "#4a3aa7"}
    fig, ax = plt.subplots(figsize=(10, 5.2), dpi=120)
    tmin = [r["t"] / 60.0 for r in rows]
    ax.axvspan(0, toc / 60.0, color="#f2f1ec", lw=0)
    ax.axvspan(tod / 60.0, tmin[-1], color="#f2f1ec", lw=0)
    ax.text(toc / 120.0, 0.98, "climb", transform=ax.get_xaxis_transform(), ha="center", va="top",
            color="#5f5e5a", fontsize=9)
    ax.text((tod / 60.0 + tmin[-1]) / 2, 0.98, "descent", transform=ax.get_xaxis_transform(),
            ha="center", va="top", color="#5f5e5a", fontsize=9)
    ax.axhline(0, color="#5f5e5a", lw=1)
    for k in ESTIMATORS:
        ys = [None if r["fod_" + k] is None else r["fod_" + k] - truth for r in rows]
        lw = 2.4 if k in ("live", "settled") else 1.6
        ax.plot(tmin, [float("nan") if y is None else y for y in ys], color=colors[k], lw=lw,
                label=k, ls="--" if k == "blank" else "-")
    ax.set_xlabel("minutes from the start of the recording")
    ax.set_ylabel("estimate minus fuel actually left at the destination (gal)")
    ax.set_title(title, fontsize=11, loc="left")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", color="#e6e5df", lw=0.8)
    ax.legend(frameon=False, ncol=6, loc="lower center", bbox_to_anchor=(0.5, -0.28), fontsize=9)
    fig.tight_layout()
    fig.savefig(os.path.join(out, name + "_errors.png"))
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xplane", help="a FUELRING1 fuel.jsonl")
    ap.add_argument("--model", action="store_true", help="the model trip instead")
    ap.add_argument("--plan-ff", type=float, help="planned cruise fuel flow, gph")
    ap.add_argument("--plan-tas", type=float, help="planned cruise true airspeed, kt")
    ap.add_argument("--skip-s", type=float, default=0.0,
                    help="drop this many seconds from the start of the recording (the air start)")
    ap.add_argument("--name", default=None)
    ap.add_argument("--title", default=None)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.model:
        rows = model_flight()
        name = a.name or "model"
        title = a.title or "Model SR22-class trip, 150 nm, 20 kt headwind (a model, not a measurement)"
    else:
        rows = load_xplane(a.xplane, a.skip_s)
        name = a.name or "xplane"
        title = a.title or "X-Plane 12 SR22, xplane-bench session (replay)"
    truth = rows[-1]["fob_gal"]
    replay(rows, a.plan_ff, a.plan_tas)
    write(rows, name, a.out, title, truth)


if __name__ == "__main__":
    main()
