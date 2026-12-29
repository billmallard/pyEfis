#!/usr/bin/env python3
"""GOMISS1 (AER-9376): one flight's timeline from its run directory.

    python analyze.py RUN_DIR [RUN_DIR ...]

For each run: the pilot's actions with their time from the decision, the
engine's leg changes and the autopilot's modes, the climb (lowest IAS, height
at each event) and how long until NAV flew the missed and until the hold.
Writes RUN_DIR/timeline.md and RUN_DIR/timeline.png. Reads actions.jsonl,
legs.jsonl, fix.jsonl(.gz) and truth.jsonl(.gz) as gomiss1_flight.py writes
them.
"""
import gzip
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def rows(d, name):
    for fn, op in ((name, open), (name + ".gz", gzip.open)):
        p = os.path.join(d, fn)
        if os.path.exists(p):
            with op(p, "rt") as f:
                return [json.loads(x) for x in f if x.strip()]
    return []


def num(x, default=None):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def analyze(d):
    acts = rows(d, "actions.jsonl")
    legs = rows(d, "legs.jsonl")
    bus = rows(d, "fix.jsonl")
    truth = rows(d, "truth.jsonl")
    dec = next((a for a in acts if a["action"] == "decision"), None)
    if dec is None:
        return "no decision in %s" % d
    t0 = dec["t"]
    pilot = [a for a in acts if a["action"] != "decision" and not a["action"].startswith(
        ("NAV has not", "in the hold", "busy", "the MAP's suspend", "Fly the missed: not offered"))]
    out = ["# %s: timeline from the decision" % os.path.basename(os.path.abspath(d)), "",
           "Decision: %s, at %d ft." % (dec.get("why"), dec.get("alt", 0)), "",
           "| t (s) | Event | Alt (ft) | Lateral | Vertical | Plan | Message |", "|---|---|---|---|---|---|---|"]

    def lat_text(s):
        a, arm = s.get("APLAT") or "", s.get("APLATARM") or ""
        return a + (" (%s armed)" % arm if arm else "")

    def vert_text(s):
        a, arm = s.get("APVERT") or "", s.get("APVERTARM") or ""
        return a + (" (%s armed)" % arm if arm else "")

    events = []
    for a in acts:
        s = a.get("state", {})
        kind = "pilot" if a in pilot else "note"
        events.append((a["t"] - t0, ("**%s**" % a["action"]) if kind == "pilot" else a["action"],
                       a.get("alt", ""), lat_text(s), vert_text(s),
                       "leg %s, state %s" % (s.get("FPLACTLEG"), s.get("FPLSTATE")), s.get("APMSG") or ""))
    for g in legs:
        events.append((g["t"] - t0, "engine: leg %s %s %s" % (g["leg"], g["wp"] or "(no fix)", g["phase"]),
                       g.get("alt", ""), g["lat"] + (" (%s armed)" % g["latarm"] if g["latarm"] else ""),
                       g["vert"], "state %s; %s" % (g["state"], g.get("fplmsg") or ""), g.get("msg") or ""))
    # mode changes on the bus after the decision
    last = None
    for b in bus:
        if b["t"] < t0 - 1:
            continue
        key = (b.get("APLAT"), b.get("APLATARM"), b.get("APVERT"), b.get("APMSG"))
        if key != last and last is not None:
            events.append((b["t"] - t0, "modes", round(num(b.get("ALT"), 0)),
                           (b.get("APLAT") or "") + (" (%s armed)" % b["APLATARM"] if b.get("APLATARM") else ""),
                           b.get("APVERT") or "", "leg %s" % b.get("FPLACTLEG"), b.get("APMSG") or ""))
        last = key
    events.sort(key=lambda e: e[0])
    seen = set()
    for e in events:
        if e[0] > 900:
            break
        k = (round(e[0], 1), e[1])
        if k in seen:
            continue
        seen.add(k)
        out.append("| %.1f | %s | %s | %s | %s | %s | %s |" % e)

    after = [r for r in truth if r["t"] >= t0]
    ias_min = min((r["ias"] for r in after[: 20 * 120]), default=None)
    nav_take = next((b["t"] - t0 for b in bus if b["t"] > t0 + 1 and b.get("APLAT") == "GPS"
                     and num(b.get("FPLACTLEG"), 0) > 3), None)
    hold = next((g["t"] - t0 for g in legs if g["phase"] == "HOLD"), None)
    out += ["", "- Pilot actions after the decision: %d, the last at %.1f s." % (
        len(pilot), (pilot[-1]["t"] - t0) if pilot else 0),
        "- Lowest IAS in the first 120 s: %s kt." % (round(ias_min) if ias_min else "n/a"),
        "- NAV flying a missed leg from: %s." % ("%.1f s" % nav_take if nav_take is not None else "never"),
        "- The engine in its hold phase (FPLPHASE HOLD) from: %s." % ("%.0f s" % hold if hold is not None else "never")]
    with open(os.path.join(d, "timeline.md"), "w") as f:
        f.write("\n".join(out) + "\n")

    # the picture: height, IAS and track from the decision, the actions marked
    tt = [(r["t"] - t0) for r in after if r["t"] - t0 <= 300]
    fig, ax = plt.subplots(3, 1, figsize=(10, 7.5), sharex=True)
    ax[0].plot(tt, [r["alt"] for r in after[: len(tt)]], color="#1f6fb2")
    ax[0].set_ylabel("altitude, ft")
    ax[1].plot(tt, [r["ias"] for r in after[: len(tt)]], color="#2a8a3a")
    ax[1].set_ylabel("IAS, kt")
    ax[2].plot(tt, [r["hdg_mag"] for r in after[: len(tt)]], color="#8a3a8a")
    ax[2].set_ylabel("heading, deg M")
    ax[2].set_xlabel("seconds from the decision")
    for a in pilot:
        x = a["t"] - t0
        if x > 300:
            continue
        for axis in ax:
            axis.axvline(x, color="#999999", lw=0.8, ls="--")
        ax[0].annotate(a["action"].split(" (")[0], (x, ax[0].get_ylim()[1]), rotation=90, fontsize=7,
                       va="top", ha="right", color="#444444")
    for g in legs:
        x = g["t"] - t0
        if 0 <= x <= 300:
            ax[2].annotate("leg %s %s" % (g["leg"], g["wp"] or "CA"), (x, ax[2].get_ylim()[0]), rotation=90,
                           fontsize=7, va="bottom", ha="left", color="#8a3a8a")
    fig.suptitle("%s: the first 300 s after the decision" % os.path.basename(os.path.abspath(d)))
    fig.tight_layout()
    fig.savefig(os.path.join(d, "timeline.png"), dpi=90)
    return "\n".join(out)


if __name__ == "__main__":
    for d in sys.argv[1:]:
        print(analyze(d))
