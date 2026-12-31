#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""FRAME2 (pyEfis#1078): the weekly whole-frame run, its ledger, and the
baseline that records what each change cost.

The measurement is DSP3j's (``tools/dual_display_bench.py``, pass line in
``docs/perf/dsp3j/README.md``): 30 s warm-up, 90 s measured, two repeats,
judged on the worst repeat. This file adds what makes it a weekly record:

* a fixed **scene set** (``SCENES``), each pinned by screen configuration,
  feed, position and data packs, so two weeks compare the same thing;
* one **ledger entry** per scene and bench per run (``entries``);
* a **baseline that records cost, not a ratchet** (``judge``). A worse figure
  that a merged PR declared moves the baseline and names the PR; a worse
  figure nobody declared drafts an issue naming the commit range and holds
  the baseline; a better figure moves the baseline and names who earned it;
* a **detection threshold** per bench and metric, set from the measured
  repeat-to-repeat spread (``threshold``), never assumed;
* a **cost report** for any commit range (``report``).

Subcommands
-----------
matrix    print the scene matrix for one bench (read by frame2_bench.sh)
pins      print the pins of a built config tree, the feed and installed packs
entries   turn run directories into ledger entries (JSON lines)
prs       list the PRs merged into a commit range, with their declarations
judge     compare entries with the ledger's baselines; print the verdict
report    what each scene cost before and after a commit range
spread    the repeat-to-repeat spread and the detection threshold per bench

Declaring a cost
----------------
A PR declares a performance cost with one line per scene in its body::

    Perf-cost: <scene|all> <pi5|beelink|both> <metric> <signed change> -- <why>

for example ``Perf-cost: pfd-map pi5 second -1.5 -- the map now draws
airspace``. The change is in the metric's own unit (updates/s, or ms for
``gap_p95_ms``) and signed as the figure moves: an update rate that falls is
negative, a gap that grows is positive. Metrics: ``main_attitude``,
``main_air``, ``second``, ``gap_p95_ms``.

The ledger
----------
JSON lines. An entry has ``"kind": "frame2-entry"``; an explanation that
releases a held baseline has ``"kind": "frame2-accept"``. ``load_ledger``
reads plain JSON lines and also fenced ``frame2`` blocks inside any text (a
board comment dump), the way the weekly map run keeps its store.
"""
import argparse
import glob
import hashlib
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dual_display_bench as ddb  # noqa: E402

SCHEMA = 1

# --------------------------------------------------------------------------
# The scene set. FRAME1's ranked table (docs/perf/frame1/README.md) chose it:
# each scene carries a different one of the costs it ranked, so a change to
# any of them moves at least one scene.
# --------------------------------------------------------------------------
# Where the "no airport in view" flight is flown: Wyoming's Red Desert. The
# nearest airport in the NASR pack (airports-conus 2613) is 47 NM away, beyond
# the SVS's airport range (range_nm 30 on MAP_CTL_TEST) in every direction for
# the whole run. Terrain within 30 NM is 6,332-8,671 ft (GLO-30, no voids), so
# 10,500 ft flies 2,000-4,000 ft above it, as the KSBA route does.
NO_AIRPORT_ORIGIN = "41.80,-108.40,10500"

SCENES = {
    # label: what it is, the second display (screen, geometry) or None, the
    # feed rate, the feed origin ('' = KSBA), what FRAME1 cost it isolates.
    "pfd-apt": {"what": "PFD 1920x1200, KSBA route (airports in view)", "second": None,
                "feed_hz": 20, "origin": "",
                "isolates": "the one-display frame FRAME1 ranked: flush, map, AI text, HSI"},
    "pfd-noapt": {"what": "PFD 1920x1200, the same flight with no airport within 30 NM",
                  "second": None, "feed_hz": 20, "origin": NO_AIRPORT_ORIGIN,
                  "isolates": "airport drawing (runways, labels, glyph-cache text) by difference"},
    "pfd-six": {"what": "PFD plus six-pack 1920x1080 on a second display",
                "second": ("SIXPACK", "1920x1080"), "feed_hz": 20, "origin": "",
                "isolates": "the second window's flush and its gauges"},
    "pfd-map": {"what": "PFD plus moving map 1920x1080 on a second display",
                "second": ("MOVING_MAP", "1920x1080"), "feed_hz": 20, "origin": "",
                "isolates": "the moving map's paint, twice (FRAME1's largest own-code cost)"},
    "pfd-engine": {"what": "PFD plus engine page 1920x1080 on a second display",
                   "second": ("ENGINE", "1920x1080"), "feed_hz": 20, "origin": "",
                   "isolates": "bar and arc gauges on the engine keys"},
    "pfd-50hz": {"what": "PFD 1920x1200 on a 50 Hz feed (headroom)", "second": None,
                 "feed_hz": 50, "origin": "",
                 "isolates": "the per-key FIX update path under load"},
}

# Each bench's outputs and display environment (DSP3j's and FRAME1's).
BENCHES = {
    "pi5": {"main_out": "HDMI-A-2", "second_out": "HDMI-A-1", "driver_env": "V3D_DEBUG=perf"},
    "beelink": {"main_out": "HDMI-2", "second_out": "HDMI-1", "driver_env": "INTEL_DEBUG=perf"},
}

# The judged metrics, the direction that is better, and the unit. Recorded but
# not judged: GUI busy and on-CPU share (the Pi's GUI thread is busy 97-98% in
# every scene, so busy cannot rank a change there), driver blocks (counted
# over the whole run, start-up included), temperature and throttling.
METRICS = {
    "main_attitude": {"higher_is_better": True, "unit": "updates/s"},
    "main_air": {"higher_is_better": True, "unit": "updates/s"},
    "second": {"higher_is_better": True, "unit": "updates/s"},
    "gap_p95_ms": {"higher_is_better": False, "unit": "ms"},
}
RECORDED = ("gui_busy", "gui_cpu", "on_cpu_share", "driver_blocks", "temp_c_max", "throttled_any")

# The threshold for "worse" is this many times the largest relative
# repeat-to-repeat difference measured for the metric on the bench. Two: the
# worst of two repeats is compared with the worst of two other repeats, so a
# figure can move by the spread on each side with no change at all.
THRESHOLD_K = 2.0
# Below this the spread is not resolved by the record's two decimals.
THRESHOLD_MIN_REL = 0.01

# Packs a scene does not read; left out of the pins so a nightly refresh of
# them does not break comparability. Every other installed pack is pinned.
UNPINNED_PACK_PREFIXES = ("gnss-",)

DECL_RE = re.compile(r"(?mi)^\s*Perf-cost:\s*(\S+)\s+(\S+)\s+(\S+)\s+([+-]?\d+(?:\.\d+)?)\s*(?:--\s*(.*))?$")


# --------------------------------------------------------------------------
# matrix
# --------------------------------------------------------------------------
def matrix_lines(bench, cfg, repeats=2):
    """``label|runner env|probe env`` lines for frame2_bench.sh, every scene
    once per pass, passes interleaved (so drift does not hide in one
    scene's repeats). *cfg* holds the variants built by
    docs/perf/dsp3j/build_config.py."""
    b = BENCHES[bench]
    out = []
    for p in range(1, repeats + 1):
        for label, sc in SCENES.items():
            probe = "DDB_CONFIG=%s/main-1920x1200/default.yaml DDB_MAIN_OUTPUT=%s %s" % (
                cfg, b["main_out"], b["driver_env"])
            runner = "FEED_HZ=%d" % sc["feed_hz"]
            if sc["origin"]:
                runner += " FEED_ORIGIN=%s" % sc["origin"]
            if sc["second"]:
                screen, geom = sc["second"]
                runner += " CONTENT=%s" % screen
                probe += " DDB_SECOND=%s DDB_SECOND_OUTPUT=%s DDB_SECOND_GEOM=%s" % (
                    screen, b["second_out"], geom)
            out.append("%s-r%d|%s|%s" % (label, p, runner, probe))
    return out


# --------------------------------------------------------------------------
# pins
# --------------------------------------------------------------------------
def tree_sha256(root):
    """One hash over every file's relative path and bytes, in sorted order."""
    h = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for f in sorted(filenames):
            p = os.path.join(dirpath, f)
            h.update(os.path.relpath(p, root).encode() + b"\0")
            with open(p, "rb") as fh:
                h.update(fh.read())
            h.update(b"\0")
    return h.hexdigest()


def feed_sha256(hz, keys="all", origin="", seconds=150.0):
    """The feed's fingerprint: a hash of every line it would send over
    *seconds* at *hz*. Any change to the feed's values, keys or format
    changes it."""
    o = ddb.parse_origin(origin) if origin else ddb.FEED_ORIGIN
    h = hashlib.sha256()
    n = int(seconds * hz)
    for i in range(n):
        t = i / float(hz)
        vals = ddb.parked_values(t, o) if keys == "parked" else ddb.feed_values(t, o)
        if keys == "attitude":
            vals = {k: vals[k] for k in ddb.ATTITUDE_KEYS}
        h.update(ddb.feed_lines(vals).encode())
    return h.hexdigest()


def pack_pins(installed):
    """{pack: sha256} of the installed packs a scene may read."""
    packs = (installed or {}).get("packs", {})
    return {k: v.get("sha256") for k, v in sorted(packs.items())
            if not k.startswith(UNPINNED_PACK_PREFIXES)}


# --------------------------------------------------------------------------
# entries
# --------------------------------------------------------------------------
def _scene_of(config_label, bench):
    s = config_label[len(bench) + 1:] if config_label.startswith(bench + "-") else config_label
    return re.sub(r"-r\d+$", "", s)


def driver_blocks(run_dir):
    """``Blocking on`` lines the driver printed over the run (every probe's
    journal); None when no journal was kept."""
    paths = sorted(glob.glob(os.path.join(run_dir, "journal*.txt")))
    if not paths:
        return None
    n = 0
    for p in paths:
        with open(p, errors="replace") as fh:
            n += sum(1 for line in fh if "Blocking on" in line)
    return n


def repeat_figures(run_dir):
    """One repeat's figures from its run directory."""
    row = ddb.summarize_dirs([run_dir])[0]
    one = lambda k: (row.get(k) or {}).get("mean")
    busy, cpu = one("gui_busy"), one("gui_cpu")
    temps = [r.get("temp_c") for r in ddb.load_jsonl(os.path.join(run_dir, "sample.jsonl"))
             if r.get("temp_c") is not None] if os.path.exists(os.path.join(run_dir, "sample.jsonl")) else []
    return {"dir": os.path.basename(run_dir),
            "main_attitude": one("main_attitude"), "main_air": one("main_air"),
            "second": one("second_metric"), "gap_p95_ms": one("gap_p95_ms"),
            "gui_busy": busy, "gui_cpu": cpu,
            "on_cpu_share": round(cpu / 100.0 / busy, 3) if busy and cpu is not None else None,
            "driver_blocks": driver_blocks(run_dir),
            "temp_c_max": max(temps) if temps else None,
            "throttled_any": (row.get("sys", {}).get("throttled_any") or {}).get("max"),
            "main_air_slowest": row.get("main_air_slowest"),
            "second_slowest": row.get("second_slowest")}


def worst(repeats):
    """Each metric's worst repeat (the floor must hold on every run)."""
    w = {}
    for m, spec in METRICS.items():
        vals = [r[m] for r in repeats if r.get(m) is not None]
        w[m] = (min(vals) if spec["higher_is_better"] else max(vals)) if vals else None
    for m in RECORDED:
        vals = [r[m] for r in repeats if r.get(m) is not None]
        w[m] = None if not vals else (min(vals) if m == "on_cpu_share" else max(vals))
    return w


def make_entries(run_dirs, pins, date, rev=None):
    """One ledger entry per scene from the run directories of one bench run.
    *pins* comes from ``pins``; every repeat must be at the same revision.
    *rev* names the measured commit when the runs came from a checkout whose
    source tree is that commit's (``pins["src_tree"]``, checked by
    frame2_bench.sh): the tools may be newer than the code they measure."""
    groups = {}
    for d in run_dirs:
        with open(os.path.join(d, "meta.json")) as fh:
            meta = json.load(fh)
        bench = meta.get("bench") or meta["config"].split("-")[0]
        scene = _scene_of(meta["config"], bench)
        g = groups.setdefault((bench, scene), {"revs": set(), "repeats": [], "ok": True})
        g["revs"].add(meta.get("rev"))
        with open(os.path.join(d, "run.log"), errors="replace") as fh:
            g["ok"] = g["ok"] and "RESULT ok" in fh.read()
        g["repeats"].append(repeat_figures(d))
    out = []
    for (bench, scene), g in sorted(groups.items(), key=lambda kv: (kv[0][0], list(SCENES).index(kv[0][1])
                                                                     if kv[0][1] in SCENES else 99)):
        if len(g["revs"]) != 1:
            raise ValueError("%s %s: repeats at different revisions %s" % (bench, scene, sorted(g["revs"])))
        sc = SCENES.get(scene, {})
        p = dict(pins)
        p["feed_sha256"] = feed_sha256(sc.get("feed_hz", 20), origin=sc.get("origin", ""))
        p["scene"] = {"second": sc.get("second"), "feed_hz": sc.get("feed_hz"), "origin": sc.get("origin")}
        out.append({"kind": "frame2-entry", "schema": SCHEMA, "scene": scene, "bench": bench,
                    "rev": rev or g["revs"].pop(), "run_rev": g["revs"].pop() if rev else None, "date": date, "runs_ok": g["ok"],
                    "repeats": sorted(g["repeats"], key=lambda r: r["dir"]),
                    "worst": worst(g["repeats"]), "pins": p})
    return out


# --------------------------------------------------------------------------
# The ledger
# --------------------------------------------------------------------------
FENCE_RE = re.compile(r"```frame2\s*\n(.*?)```", re.S)


def parse_ledger_text(text):
    """Records from plain JSON lines and from fenced ``frame2`` blocks."""
    blocks = FENCE_RE.findall(text)
    lines = "\n".join(blocks).splitlines() if blocks else text.splitlines()
    out = []
    for line in lines:
        line = line.strip()
        if line.startswith("{"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("kind") in ("frame2-entry", "frame2-accept"):
                out.append(r)
    return out


def load_ledger(paths, author=None):
    """Records from each path. A ``.json`` path is a board comments dump (a
    JSON list of comments, oldest first); with *author*, only that agent's
    comments are the store, so a record pasted into anyone else's comment (an
    example, a quote) is never read as a baseline."""
    out = []
    for p in paths:
        with open(p) as fh:
            text = fh.read()
        if p.endswith(".json"):
            try:
                items = json.loads(text)
            except ValueError:
                items = None
            if isinstance(items, list):
                items = [c for c in items if isinstance(c, dict)
                         and (author is None or c.get("authorAgentId") == author)]
                items.sort(key=lambda c: c.get("createdAt", ""))
                text = "\n".join(c.get("body", "") for c in items)
        out.extend(parse_ledger_text(text))
    return out


def fence(records):
    return "```frame2\n" + "".join(json.dumps(r, sort_keys=True) + "\n" for r in records) + "```\n"


def comparable(a, b):
    """The pin fields that differ between two entries ([] = comparable).
    ``src_tree`` is provenance, not a pin: the code is what is judged, and
    it differs between every two weekly runs."""
    pa, pb = a.get("pins", {}), b.get("pins", {})
    diff = []
    for k in sorted(set(pa) | set(pb)):
        if k == "src_tree":
            continue
        if k == "packs":
            for pk in sorted(set(pa.get(k, {})) | set(pb.get(k, {}))):
                if pa.get(k, {}).get(pk) != pb.get(k, {}).get(pk):
                    diff.append("packs." + pk)
        elif pa.get(k) != pb.get(k):
            diff.append(k)
    return diff


def baselines(ledger):
    """The last accepted entry per (scene, bench), in ledger order. An entry
    is accepted when the judge accepted it (``accepted`` true) or a later
    ``frame2-accept`` record names it."""
    released = {(r["scene"], r["bench"], r["rev"]) for r in ledger if r.get("kind") == "frame2-accept"}
    base = {}
    for r in ledger:
        if r.get("kind") != "frame2-entry":
            continue
        if r.get("accepted") or (r["scene"], r["bench"], r["rev"]) in released:
            base[(r["scene"], r["bench"])] = r
    return base


# --------------------------------------------------------------------------
# threshold
# --------------------------------------------------------------------------
def rel_spread(repeats, metric):
    vals = [r.get(metric) for r in repeats if r.get(metric) is not None]
    if len(vals) < 2:
        return None
    mean = sum(vals) / len(vals)
    return (max(vals) - min(vals)) / mean if mean else None


def threshold(entries, bench, metric):
    """The relative change on *bench* that *metric* must exceed to count as
    worse or better: THRESHOLD_K times the largest relative repeat-to-repeat
    difference over every entry for the bench. Returns (threshold, spread,
    number of repeat pairs it rests on)."""
    spreads = [s for e in entries if e.get("kind") == "frame2-entry" and e["bench"] == bench
               for s in [rel_spread(e.get("repeats", []), metric)] if s is not None]
    if not spreads:
        return None, None, 0
    sp = max(spreads)
    return max(THRESHOLD_K * sp, THRESHOLD_MIN_REL), sp, len(spreads)


# --------------------------------------------------------------------------
# declarations and PRs
# --------------------------------------------------------------------------
def parse_declarations(body, pr=None):
    out = []
    for m in DECL_RE.finditer(body or ""):
        scene, bench, metric, change, why = m.groups()
        metric = "gap_p95_ms" if metric in ("gap", "gap_p95") else metric
        out.append({"pr": pr, "scene": scene, "bench": bench.lower(), "metric": metric,
                    "change": float(change), "why": (why or "").strip()})
    return out


def declared_change(decls, scene, bench, metric):
    """The summed declared change for one scene, bench and metric, and the
    PRs that declared it."""
    total, prs = 0.0, []
    for d in decls:
        if d["metric"] != metric or d["scene"] not in (scene, "all") or d["bench"] not in (bench, "both"):
            continue
        total += d["change"]
        prs.append(d["pr"])
    return total, prs


MERGE_RE = re.compile(r"Merge pull request #(\d+)|\(#(\d+)\)\s*$")


def prs_in_range(repo, base, head):
    """PR numbers merged into *head* since *base* (first-parent history)."""
    log = subprocess.run(["git", "-C", repo, "log", "--first-parent", "--format=%s", "%s..%s" % (base, head)],
                         capture_output=True, text=True, check=True).stdout
    nums = []
    for line in log.splitlines():
        m = MERGE_RE.search(line)
        if m:
            nums.append(int(m.group(1) or m.group(2)))
    return nums


# --------------------------------------------------------------------------
# judge
# --------------------------------------------------------------------------
def _rel(before, after):
    return (after - before) / before if before else None


def judge_entry(entry, base, ledger, prs):
    """The verdict for one new entry against its baseline. *prs* is a list
    of {"number", "title", "body"} merged between the baseline's rev and the
    entry's. Returns (verdict, updated entry)."""
    e = dict(entry)
    decls = [d for p in prs for d in parse_declarations(p.get("body"), p.get("number"))]
    v = {"scene": e["scene"], "bench": e["bench"], "rev": e["rev"],
         "base_rev": base["rev"] if base else None, "metrics": {}, "issues": []}
    if not e.get("runs_ok", True):
        v["status"] = "not judged: a probe died"
        e["accepted"] = False
        return v, e
    if base is None:
        v["status"] = "first baseline"
        e["accepted"] = True
        e["basis"] = "first entry for this scene and bench"
        return v, e
    pin_diff = comparable(base, e)
    if pin_diff:
        v["status"] = "rebaseline: pins changed (%s)" % ", ".join(pin_diff)
        e["accepted"] = True
        e["basis"] = v["status"]
        return v, e
    worse_undeclared, moved = [], []
    for m, spec in METRICS.items():
        b, a = base["worst"].get(m), e["worst"].get(m)
        if b is None or a is None:
            v["metrics"][m] = {"before": b, "after": a, "call": "no data"}
            continue
        thr, sp, n = threshold(ledger + [e], e["bench"], m)
        rel = _rel(b, a)
        better = (rel > 0) if spec["higher_is_better"] else (rel < 0)
        size = abs(rel) if rel is not None else 0.0
        row = {"before": b, "after": a, "change": round(a - b, 2), "rel": round(rel, 4) if rel is not None else None,
               "threshold_rel": round(thr, 4) if thr else None}
        if thr is None or size <= thr:
            row["call"] = "unchanged"
        elif better:
            dec, dprs = declared_change(decls, e["scene"], e["bench"], m)
            row["call"] = "better"
            row["earned_by"] = dprs or ["undetermined: %s" % (", ".join("#%d" % p["number"] for p in prs) or "no PR in range")]
            moved.append(m)
        else:
            dec, dprs = declared_change(decls, e["scene"], e["bench"], m)
            # The declared change covers the worsening when it is in the same
            # direction and the measured change exceeds it by no more than the
            # threshold.
            excess = abs(a - b) - abs(dec) if (dec != 0 and (dec < 0) == spec["higher_is_better"]) else abs(a - b)
            if dprs and excess / abs(b) <= thr:
                row["call"] = "worse, declared"
                row["declared"] = {"change": dec, "prs": dprs}
                moved.append(m)
            else:
                row["call"] = "worse, undeclared"
                if dprs:
                    row["declared"] = {"change": dec, "prs": dprs}
                worse_undeclared.append(m)
        v["metrics"][m] = row
    if worse_undeclared:
        v["status"] = "held: worse and undeclared (%s)" % ", ".join(worse_undeclared)
        e["accepted"] = False
        v["issues"].append(issue_draft(e, base, v, prs))
    elif moved:
        v["status"] = "baseline moved (%s)" % ", ".join(moved)
        e["accepted"] = True
        e["basis"] = "; ".join("%s %s by %s" % (m, v["metrics"][m]["call"],
                                                 " ".join(str(x) for x in v["metrics"][m].get(
                                                     "earned_by", v["metrics"][m].get("declared", {}).get("prs", []))))
                               for m in moved)
    else:
        v["status"] = "unchanged"
        e["accepted"] = True
        e["basis"] = "within threshold of %s" % base["rev"][:8]
    return v, e


def issue_draft(e, base, v, prs):
    lines = ["**%s on the %s: worse, and no merged PR declared it.**" % (e["scene"], e["bench"]), "",
             "Commit range: `%s..%s` (`dev`). Scene: %s." % (base["rev"][:10], e["rev"][:10],
                                                           SCENES.get(e["scene"], {}).get("what", e["scene"])), "",
             "| Metric | Baseline | Now | Change | Threshold |", "|---|---|---|---|---|"]
    for m, row in v["metrics"].items():
        if row.get("call") == "worse, undeclared":
            lines.append("| %s | %s | %s | %+.2f (%+.1f%%) | %.1f%% |" % (
                m, row["before"], row["after"], row["change"], 100 * row["rel"], 100 * row["threshold_rel"]))
    lines += ["", "PRs merged in the range: %s." % (", ".join("#%d %s" % (p["number"], p.get("title", ""))
                                                             for p in prs) or "none found"),
              "", "The baseline for this scene and bench stays at `%s` until this is explained "
              "(a `frame2-accept` record naming the PR) or fixed." % base["rev"][:10]]
    return {"title": "FRAME2: %s on the %s worse by an undeclared cost (%s..%s)" % (
        e["scene"], e["bench"], base["rev"][:8], e["rev"][:8]), "body": "\n".join(lines)}


# --------------------------------------------------------------------------
# report
# --------------------------------------------------------------------------
def _entry_at(ledger, scene, bench, rev):
    hits = [r for r in ledger if r.get("kind") == "frame2-entry" and r["scene"] == scene
            and r["bench"] == bench and r["rev"].startswith(rev)]
    return hits[-1] if hits else None


def cost_report(ledger, rev_from, rev_to):
    """Markdown: each scene and bench before (*rev_from*) and after (*rev_to*)."""
    keys = []
    for r in ledger:
        if r.get("kind") == "frame2-entry" and (r["scene"], r["bench"]) not in keys:
            keys.append((r["scene"], r["bench"]))
    lines = ["| Scene | Bench | SVS /s | Main air /s | 2nd /s | Gap p95 ms | Busy | Driver blocks | Basis after |",
             "|---|---|---|---|---|---|---|---|---|"]
    fmt = lambda a, b, m: "-" if a is None or b is None or a["worst"].get(m) is None or b["worst"].get(m) is None \
        else "%.1f -> %.1f (%+.1f)" % (a["worst"][m], b["worst"][m], b["worst"][m] - a["worst"][m])
    for scene, bench in keys:
        a, b = _entry_at(ledger, scene, bench, rev_from), _entry_at(ledger, scene, bench, rev_to)
        if a is None or b is None:
            continue
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            scene, bench, fmt(a, b, "main_attitude"), fmt(a, b, "main_air"), fmt(a, b, "second"),
            fmt(a, b, "gap_p95_ms"), fmt(a, b, "gui_busy"), fmt(a, b, "driver_blocks"),
            b.get("basis", "-")))
    return "\n".join(lines)


def spread_table(ledger):
    lines = ["| Bench | Metric | Largest repeat spread | Pairs | Threshold | Detects a change of |",
             "|---|---|---|---|---|---|"]
    for bench in BENCHES:
        for m in METRICS:
            thr, sp, n = threshold(ledger, bench, m)
            if thr is None:
                continue
            lines.append("| %s | %s | %.1f%% | %d | %.1f%% | more than %.1f%% of the scene's figure |" % (
                bench, m, 100 * sp, n, 100 * thr, 100 * thr))
    return "\n".join(lines)


# --------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("matrix")
    m.add_argument("bench", choices=sorted(BENCHES))
    m.add_argument("cfg")
    m.add_argument("--repeats", type=int, default=2)
    m.add_argument("--filter", default=".")
    p = sub.add_parser("pins")
    p.add_argument("cfg")
    p.add_argument("--installed", default="/data/makerplane-data/installed.json")
    p.add_argument("--base-tgz", default="")
    p.add_argument("--software", default="", help="JSON of versions the bench script collected")
    p.add_argument("--src-tree", default="", help="git tree hash of the measured src/")
    e = sub.add_parser("entries")
    e.add_argument("dirs", nargs="+")
    e.add_argument("--pins", required=True)
    e.add_argument("--date", required=True)
    e.add_argument("--rev", default=None, help="the measured commit, when not the checkout's HEAD")
    pr = sub.add_parser("prs")
    pr.add_argument("base")
    pr.add_argument("head")
    pr.add_argument("--repo", default=".")
    pr.add_argument("--gh-repo", default="billmallard/pyEfis")
    j = sub.add_parser("judge")
    j.add_argument("entries")
    j.add_argument("--ledger", nargs="*", default=[])
    j.add_argument("--store-author", default=None, help="only this agent's comments are the store")
    j.add_argument("--prs", default="", help="JSON from 'prs'; required when a baseline exists")
    j.add_argument("--repo", default="", help="a pyEfis clone: judge each entry only on the PRs "
                                              "merged between its baseline and it")
    j.add_argument("--out", default="", help="write the judged entries (JSON lines) here")
    j.add_argument("--emit-store", default="", help="write a ready-to-POST store comment here")
    r = sub.add_parser("report")
    r.add_argument("rev_from")
    r.add_argument("rev_to")
    r.add_argument("--ledger", nargs="+", required=True)
    r.add_argument("--store-author", default=None)
    s = sub.add_parser("spread")
    s.add_argument("--ledger", nargs="+", required=True)
    s.add_argument("--store-author", default=None)
    a = ap.parse_args(argv)

    if a.cmd == "matrix":
        for line in matrix_lines(a.bench, a.cfg, a.repeats):
            if re.match(a.filter, line):
                print(line)
    elif a.cmd == "pins":
        installed = json.load(open(a.installed)) if os.path.exists(a.installed) else {}
        out = {"config_sha256": tree_sha256(a.cfg), "packs": pack_pins(installed)}
        if a.base_tgz:
            out["config_base_sha256"] = hashlib.sha256(open(a.base_tgz, "rb").read()).hexdigest()
        if a.software:
            out["software"] = json.loads(a.software)
        if a.src_tree:
            out["src_tree"] = a.src_tree
        print(json.dumps(out, sort_keys=True))
    elif a.cmd == "entries":
        pins = json.load(open(a.pins))
        for x in make_entries(a.dirs, pins, a.date, a.rev):
            print(json.dumps(x, sort_keys=True))
    elif a.cmd == "prs":
        out = []
        for n in prs_in_range(a.repo, a.base, a.head):
            res = subprocess.run(["gh", "api", "repos/%s/pulls/%d" % (a.gh_repo, n)],
                                 capture_output=True, text=True)
            j = json.loads(res.stdout) if res.returncode == 0 else {}
            out.append({"number": n, "title": j.get("title", ""), "body": j.get("body") or "",
                        "declarations": parse_declarations(j.get("body"), n)})
        print(json.dumps(out, indent=1))
    elif a.cmd == "judge":
        ledger = load_ledger(a.ledger, a.store_author)
        base = baselines(ledger)
        prs_all = json.load(open(a.prs)) if a.prs else None
        new = parse_ledger_text(open(a.entries).read())
        verdicts, judged = [], []
        for x in new:
            b = base.get((x["scene"], x["bench"]))
            if b is not None and prs_all is None:
                sys.exit("judge: a baseline exists for %s %s; pass --prs (frame2.py prs %s %s)"
                         % (x["scene"], x["bench"], b["rev"][:10], x["rev"][:10]))
            prs = prs_all or []
            if b is not None and a.repo:
                inrange = set(prs_in_range(a.repo, b["rev"], x["rev"]))
                prs = [p for p in prs if p["number"] in inrange]
            v, xe = judge_entry(x, b, ledger, prs)
            verdicts.append(v)
            judged.append(xe)
        print(json.dumps(verdicts, indent=1))
        if a.out:
            with open(a.out, "w") as fh:
                fh.write("".join(json.dumps(x, sort_keys=True) + "\n" for x in judged))
        if a.emit_store:
            head = "FRAME2 ledger: %d entries, %s.\n\n" % (len(judged), ", ".join(
                "%s %s %s" % (v["bench"], v["scene"], v["status"]) for v in verdicts))
            with open(a.emit_store, "w") as fh:
                json.dump({"body": head + fence(judged)}, fh)
        sys.exit(1 if any(v["issues"] for v in verdicts) else 0)
    elif a.cmd == "report":
        print(cost_report(load_ledger(a.ledger, a.store_author), a.rev_from, a.rev_to))
    elif a.cmd == "spread":
        print(spread_table(load_ledger(a.ledger, a.store_author)))


if __name__ == "__main__":
    main()
