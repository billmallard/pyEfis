#!/usr/bin/env python3
"""PTURN2 (AER-9686): the coupled flight's ground track and turns, from the
bus log the flight kept (RUN/fix.jsonl, 5 Hz).

    python analyze.py RUN            # RUN/track.png, RUN/turns.png, RUN/table.md

- The ground track in nm from TAWBA, with BZM, TAWBA, MIRTY, RW24, the
  localizer course (241 M through RW24 and TAWBA), the 10 nm ring round
  TAWBA (the coded PI distance), the farthest point from TAWBA, and where the
  track joined 241.
- The turns, found on the magnetic track (TRACK + MAGVAR: on this bench the
  bus's MAGVAR is west-positive, +7.8 at KHKY, and HEAD - TRACK equals it in
  the calm air of the flight): the turn at TAWBA onto the outbound course, the first
  45-degree corner, the 180, and the second 45-degree corner. For each: when
  it started and ended, the largest bank, the largest engine cross-track
  (FPLXTK), and how far the track went past the course it was turning to.
- The slots are the plan as the page loaded it (page.jsonl), so FPLACTLEG 3
  is the PI and 4 the CF to TAWBA.
"""
import json
import math
import os
import sys

FIX = {
    "BZM": (35.86885278, -81.24052778),
    "TAWBA": (35.786575, -81.305625),
    "MIRTY": (35.82449166, -81.238075),
    "RW24": (35.74498333, -81.37956111),
}
LOC_CRS = 241.0
PI_OUT = 106.4              # the coded outbound procedure turn course
PI_LIMIT_NM = 10.0
SLOT_PI, SLOT_CF = 3, 4


def xy(lat, lon, ref=FIX["TAWBA"]):
    return ((lon - ref[1]) * 60.0 * math.cos(math.radians(ref[0])), (lat - ref[0]) * 60.0)


def angdiff(a, b):
    return (a - b + 180.0) % 360.0 - 180.0


def num(r, k):
    try:
        return float(r.get(k))
    except (TypeError, ValueError):
        return None


def load(run):
    rows = []
    for line in open(os.path.join(run, "fix.jsonl")):
        r = json.loads(line)
        lat, lon, trk = num(r, "LAT"), num(r, "LONG"), num(r, "TRACK")
        if lat is None or lon is None or trk is None:
            continue
        mv = num(r, "MAGVAR") or 0.0
        r["_x"], r["_y"] = xy(lat, lon)
        r["_trk"] = (trk + mv) % 360.0
        r["_leg"] = int(num(r, "FPLACTLEG") or 0)
        r["_roll"] = num(r, "ROLL") or 0.0
        r["_xtk"] = num(r, "FPLXTK")
        r["_dtaw"] = math.hypot(r["_x"], r["_y"])
        rows.append(r)
    return rows


def first(rows, i0, cond):
    for i in range(i0, len(rows)):
        if cond(rows[i]):
            return i
    return None


def turns_by_bank(rows, i0, i1, t0, targets):
    """The turns between rows i0 and i1: each a run of |bank| >= 3 deg
    (gaps under 3 s merged), named by the course it ends nearest to. "Past
    the course" is the largest excursion beyond that course, the turn's way,
    from the turn's end to the next turn's start (30 s at most)."""
    runs, cur = [], None
    for i in range(i0, i1):
        if abs(rows[i]["_roll"]) >= 3.0:
            if cur and rows[i]["t"] - rows[cur[1]]["t"] < 3.0:
                cur[1] = i
            else:
                cur = [i, i]
                runs.append(cur)
    runs = [r for r in runs if abs(angdiff(rows[r[1]]["_trk"], rows[r[0]]["_trk"])) >= 10.0]
    out = []
    for k, (a, z) in enumerate(runs):
        nxt = runs[k + 1][0] if k + 1 < len(runs) else i1
        tgt_name, tgt = min(targets, key=lambda nt: abs(angdiff(rows[z]["_trk"], nt[1])))
        dturn = angdiff(rows[z]["_trk"], rows[a]["_trk"])
        side = 1.0 if dturn > 0 else -1.0
        # the turned angle, unwrapped through the turn
        tot, prev = 0.0, rows[a]["_trk"]
        for r in rows[a:z + 1]:
            tot += angdiff(r["_trk"], prev)
            prev = r["_trk"]
        side = 1.0 if tot > 0 else -1.0
        after = [r for r in rows[z:nxt] if r["t"] - rows[z]["t"] <= 30.0]
        past = max((angdiff(r["_trk"], tgt) * side for r in after), default=0.0)
        xtks = [abs(r["_xtk"]) for r in rows[a:z + 1] if r["_xtk"] is not None]
        out.append({
            "turn": tgt_name,
            "from_trk": round(rows[a]["_trk"]), "to_trk": round(rows[z]["_trk"]), "target": tgt,
            "turned_deg": round(abs(tot)), "direction": "right" if side > 0 else "left",
            "start_s": round(rows[a]["t"] - t0, 1), "end_s": round(rows[z]["t"] - t0, 1),
            "max_bank_deg": round(max((r["_roll"] for r in rows[a:z + 1]), key=abs), 1),
            "max_xtk_nm": round(max(xtks), 3) if xtks else None,
            "xtk_at_end_nm": rows[z]["_xtk"] if rows[z]["_xtk"] is None else round(rows[z]["_xtk"], 3),
            "past_course_deg": round(max(past, 0.0), 1),
            "dist_taw_start_nm": round(rows[a]["_dtaw"], 2),
            "leg_at_start": rows[a]["_leg"], "phase_at_start": rows[a].get("FPLPHASE"),
        })
    for k in range(1, len(out)):
        if out[k]["turn"] == out[k - 1]["turn"].replace("rejoining: ", ""):
            out[k]["turn"] = "rejoining: " + out[k]["turn"]
    return out


def analyze(run):
    rows = load(run)
    t0 = rows[0]["t"]
    i_pi = first(rows, 0, lambda r: r["_leg"] == SLOT_PI)
    if i_pi is None:
        raise SystemExit("the PI never went active")
    i_cf = first(rows, i_pi, lambda r: r["_leg"] == SLOT_CF)
    # fly-over at TAWBA: the closest point to TAWBA around the PI's start
    near = min(range(max(0, i_pi - 150), min(len(rows), i_pi + 150)), key=lambda i: rows[i]["_dtaw"])
    out_crs = (LOC_CRS + 180.0) % 360.0
    rev = (PI_OUT + 180.0) % 360.0
    targets = [("at TAWBA, onto the outbound %.0f" % out_crs, out_crs),
               ("first 45 deg corner, onto %.0f" % PI_OUT, PI_OUT),
               ("the 180, onto %.0f" % rev, rev),
               ("second 45 deg corner, onto %.0f" % LOC_CRS, LOC_CRS)]
    i_end = first(rows, (i_cf or i_pi), lambda r: r["_dtaw"] < 1.0 and r["_leg"] >= SLOT_CF) or len(rows)
    turns = turns_by_bank(rows, max(0, near - 100), i_end, t0, targets)
    pt_rows = rows[i_pi:(i_cf if i_cf is not None else len(rows))]
    far = max(range(i_pi, i_pi + len(pt_rows)), key=lambda i: rows[i]["_dtaw"])
    i_join = None
    if i_cf is not None:
        i_join = first(rows, i_cf, lambda r: r["_xtk"] is not None and abs(r["_xtk"]) < 0.1
                       and abs(angdiff(r["_trk"], LOC_CRS)) < 5.0)
    back_to_mirty = any(r["_leg"] > 0 and str(r.get("WPNAME")) == "MIRTY" for r in rows)
    res = {
        "t0": t0,
        "closest_to_tawba_nm": round(rows[near]["_dtaw"], 2), "closest_s": round(rows[near]["t"] - t0, 1),
        "pi_active_s": round(rows[i_pi]["t"] - t0, 1),
        "cf_active_s": None if i_cf is None else round(rows[i_cf]["t"] - t0, 1),
        "cf_active_dist_nm": None if i_cf is None else round(rows[i_cf]["_dtaw"], 2),
        "farthest_nm": round(rows[far]["_dtaw"], 2), "farthest_s": round(rows[far]["t"] - t0, 1),
        "joined_s": None if i_join is None else round(rows[i_join]["t"] - t0, 1),
        "joined_dist_nm": None if i_join is None else round(rows[i_join]["_dtaw"], 2),
        "joined_alt": None if i_join is None else num(rows[i_join], "ALT"),
        "wp_mirty_seen": back_to_mirty,
        "ap_engaged_all": all(str(r.get("APENG")) == "True" for r in rows[i_pi:(i_join or len(rows))]),
        "aplat_values": sorted({str(r.get("APLAT")) for r in rows[i_pi:(i_join or len(rows))]}),
        "navsrc_values": sorted({str(r.get("NAVSRC")) for r in rows}),
        "gs_kt_median": sorted(num(r, "GS") or 0 for r in rows[i_pi:])[len(rows[i_pi:]) // 2],
        "turns": turns,
    }
    return rows, res, (near, far, i_join, i_pi, i_cf)


def plot(run, rows, res, idx):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    near, far, i_join, i_pi, i_cf = idx
    fig, ax = plt.subplots(figsize=(9, 9), dpi=110)
    th = [i * math.pi / 90 for i in range(181)]
    ax.plot([PI_LIMIT_NM * math.sin(t) for t in th], [PI_LIMIT_NM * math.cos(t) for t in th],
            color="#888", lw=1, ls="--", label="10 nm from TAWBA (PI limit)")
    rw = xy(*FIX["RW24"])
    k = 12.0 / math.hypot(*rw)       # RW24 through TAWBA, on to 12 nm beyond it
    ax.plot([rw[0], -rw[0] * k], [rw[1], -rw[1] * k], color="#2a9d8f", lw=1,
            label="the final course, 241 M (RW24 through TAWBA)")
    seg = {"before the PI": (0, i_pi), "PI (procedure turn)": (i_pi, i_cf or len(rows)),
           "CF TAWBA and on": (i_cf or len(rows), len(rows))}
    colors = {"before the PI": "#555", "PI (procedure turn)": "#d6336c", "CF TAWBA and on": "#1971c2"}
    for name, (a, z) in seg.items():
        if z > a:
            ax.plot([r["_x"] for r in rows[a:z + 1]], [r["_y"] for r in rows[a:z + 1]], color=colors[name],
                    lw=2, label="track: " + name)
    for n, p in FIX.items():
        x, y = xy(*p)
        ax.plot(x, y, marker="^" if n != "RW24" else "s", color="k", ms=7)
        ax.annotate(n, (x, y), textcoords="offset points", xytext=(6, 6), fontsize=10)
    r = rows[far]
    ax.plot(r["_x"], r["_y"], "o", color="#e8590c", ms=8)
    ax.annotate("farthest %.2f nm" % res["farthest_nm"], (r["_x"], r["_y"]), textcoords="offset points",
                xytext=(8, -14), color="#e8590c")
    if i_join is not None:
        r = rows[i_join]
        ax.plot(r["_x"], r["_y"], "o", color="#1971c2", ms=8)
        ax.annotate("joined 241, %.2f nm from TAWBA" % res["joined_dist_nm"], (r["_x"], r["_y"]),
                    textcoords="offset points", xytext=(8, 8), color="#1971c2")
    ax.set_aspect("equal")
    ax.set_xlabel("nm east of TAWBA")
    ax.set_ylabel("nm north of TAWBA")
    ax.grid(alpha=0.3)
    ax.legend(loc="lower right", fontsize=8)
    ax.set_title("KHKY ILS RWY 24 via BZM, coupled in X-Plane (AVIONICS flight, AER-9686)")
    fig.tight_layout()
    fig.savefig(os.path.join(run, "track.png"))

    fig, (a1, a2) = plt.subplots(2, 1, figsize=(11, 6), dpi=110, sharex=True)
    t = [r["t"] - res["t0"] for r in rows]
    a1.plot(t, [r["_roll"] for r in rows], color="k", lw=1)
    a1.set_ylabel("bank, deg (+ right)")
    a2.plot(t, [r["_xtk"] if r["_xtk"] is not None else float("nan") for r in rows], color="#1971c2", lw=1)
    a2.set_ylabel("FPLXTK, nm")
    a2.set_xlabel("s from the log's start")
    for tr in res["turns"]:
        for a in (a1, a2):
            a.axvspan(tr["start_s"], tr["end_s"], color="#ffd8a8", alpha=0.6)
    for n, tr in enumerate(res["turns"]):
        a1.annotate(str(n + 1), ((tr["start_s"] + tr["end_s"]) / 2, a1.get_ylim()[1] * 0.8), fontsize=9,
                    ha="center")
    for a in (a1, a2):
        a.grid(alpha=0.3)
    fig.suptitle("Bank and cross-track through the procedure turn (shaded and numbered: the turns in table.md)")
    fig.tight_layout()
    fig.savefig(os.path.join(run, "turns.png"))


def table(res):
    out = ["| # | Turn | Track from -> to (M) | Turned | Start / end (s) | Max bank | Max FPLXTK | Past the course |",
           "|---|---|---|---|---|---|---|---|"]
    for n, tr in enumerate(res["turns"]):
        out.append("| %d | %s | %d -> %d | %d deg %s | %.0f / %.0f | %.1f deg | %s nm | %.1f deg |" % (
            n + 1, tr["turn"], tr["from_trk"], tr["to_trk"], tr["turned_deg"], tr["direction"], tr["start_s"],
            tr["end_s"], tr["max_bank_deg"], tr["max_xtk_nm"], tr["past_course_deg"]))
    return "\n".join(out)


if __name__ == "__main__":
    run = sys.argv[1]
    rows, res, idx = analyze(run)
    plot(run, rows, res, idx)
    md = table(res)
    with open(os.path.join(run, "table.md"), "w") as f:
        f.write(md + "\n")
    summary = {k: v for k, v in res.items() if k != "turns"}
    with open(os.path.join(run, "summary.json"), "w") as f:
        json.dump({**summary, "turns": [{k: v for k, v in t.items() if k != "_i"} for t in res["turns"]]}, f,
                  indent=1)
    print(json.dumps(summary, indent=1))
    print(md)
