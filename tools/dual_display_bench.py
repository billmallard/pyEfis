#!/usr/bin/env python3
"""DSP3j (AER-8845, pyEfis#984): measure pyEfis on one or two displays against
one pass line, the same way on every bench.

Subcommands
-----------
probe      Run pyEfis in this process exactly as ``pyEfis.py`` does, and
           optionally move an already-built screen into a SECOND top-level
           window. Writes one JSON record every ``DDB_PERIOD_S`` seconds.
           Nothing in pyEfis changes; configuration is by environment (below).
feed       A moving attitude, position, air-data and engine feed onto the bench
           bus over netfix (``--hz``, default 20), with a hard deadline.
sample     A 1 Hz system sampler: CPU and GPU clocks, throttling, temperature,
           system CPU, and the CPU and GPU time of named processes. Run it as
           root to read another user's DRM fdinfo (the X server's).
touch      Virtual direct-touch taps over /dev/uinput (root), each logged with
           its wall-clock time so ``summarize`` can measure touch to frame.
membw      A memory-bandwidth load: N threads copying large buffers, printing
           GB/s. Used to see whether frame rate is sensitive to memory traffic.
summarize  Turn run directories into a table and a pass-line verdict.

Probe environment
-----------------
DDB_OUT               JSONL output path (required)
DDB_CONFIG            pyEfis --config-file (default: pyEfis's own search)
DDB_PERIOD_S          record period, default 10
DDB_MAIN_OUTPUT       QScreen name for the main window (default Qt's primary)
DDB_SECOND            built screen to show in the second window ('' = none)
DDB_SECOND_OUTPUT     QScreen name for the second window
DDB_SECOND_GEOM       WxH: a sized (not full-screen) second window
DDB_SECOND_CAP_FPS    cap the second window's repaints (experiment)
DDB_SECOND_VIEW       quick: QUICK1 (pyEfis#1180). The second screen's HSI and
                      airspeed dial shown as Qt Quick items in a QQuickView
                      (tools/quick1); the screen's instruments stay the
                      controllers, hidden. Its frames count under the window
                      "SECOND", each moved instrument's state changes under
                      its class, as paints do for a widget window.
DDB_SECOND_ONLY       comma-separated widget classes to keep in the widget
                      second window; every other instrument of the screen is
                      hidden (QUICK1's control: the same instruments drawn
                      by widgets)
DDB_MAIN_VIEW         QUICK2 (pyEfis#1181): the main screen's instruments of
                      the classes in DDB_MAIN_MOVE (default HSI) drawn by
                      Qt Quick inside the main window (tools/quick2):
                      quickwidget, quickwidget-top (WA_AlwaysStackOnTop),
                      container (a QQuickView in a window container), or
                      hide (the control: hidden, nothing in its place). The
                      controller stays in its place, hidden; each view change
                      counts as a paint of its class in the main window
DDB_GRAB              QUICK2: N seconds after start, save the main window as
                      save_screenshot does (grab-widget.png, beside DDB_OUT)
                      and the main window's screen pixels (grab-screen.png)
DDB_MAIN_CAP_FPS      cap the main window's repaints (experiment: every
                      widget change waits for, and shares, one flush)
DDB_MAIN_SYNC_SVS     1: the main window flushes only after the SVS frame
                      clock has applied a new pose (experiment: one redraw
                      per SVS frame; a parked aircraft would never repaint)
DDB_SWAP_INTERVAL     QSurfaceFormat swap interval (0 = no vsync)
DDB_MAIN_TITLE        the main window's title (default DDB-MAIN; the second
                      window is DDB-SECOND). A Wayland client cannot place
                      its own windows, so a compositor window rule matching
                      the title puts each on its output.
DDB_TIMING            0 disables the per-event timing (overhead control)
DDB_PATCH             a Python file exec'd before pyEfis starts (throwaway
                      experiments live there, never in pyEfis)
DDB_ATTRIB            1: FRAME1 (pyEfis#1077) attribution, off by default.
                      Every GUI-thread event and a few named sections (the
                      SVS draw, the FIX drain, the AI frame step, GL
                      compose+swap) get exclusive wall AND thread-CPU time
                      under one key each, so the keys partition the busy
                      time and wall minus CPU is the blocked time per key.
                      Paints are keyed by widget class (a viewport by its
                      view's class). Counts paints that no new FIX data
                      could have caused. With V3D_DEBUG=perf (Mesa V3D) or
                      INTEL_DEBUG=perf (Mesa iris) in the probe's environment, stderr goes through a pipe: each
                      driver message is logged with the GUI thread's open
                      keys and Python stack at that moment, and passed on.
DDB_WAITS             1 (with DDB_ATTRIB=1): sample the GUI thread's state and
                      kernel wait function (/proc/self/task/<tid>/wchan) every
                      2 ms, and charge each sleeping sample to the open key.
                      Off by default; the sampler takes the GIL 500 times a
                      second, so read rates from runs without it.
DDB_MAP_LAYERS        1 (with DDB_ATTRIB=1): MAPPAINT2 (pyEfis#1094). Split
                      the moving map's paint into named sections, each
                      'map:...': every layer's paint and overlay (by layer
                      id), the ND, the zoom rail, the layer panel, the
                      pointer, the perf chip, and the layer image's fill and
                      blit (kept apart for a redraw and a reuse). What is
                      left in 'paint: MovingMap' is ownship, the status chip
                      and the painter's own setup.

What a probe record holds
-------------------------
Per top-level window: frames/s (UpdateRequest events, one per repaint+flush),
the mean wall time of a frame split into widget painting, GL compose+swap
(QOpenGLWidget aboutToCompose -> frameSwapped) and the rest of the flush.
Per window, paints/s by widget class. The SVS's own frames/s
(``SVSRenderer.paint_frame``) and the AI's paintEvent/s; the moving map's
paintEvent/s. GUI-thread time inside queued FIX updates (MetaCall events) and
timers. GUI-thread busy fraction (time inside top-level event dispatch). CPU
per thread (/proc/self/task). The process's DRM engine time
(/proc/self/fdinfo). A 10 ms GUI timer's gaps (the moving map's probe
interval), every gap kept so the run-level p95 is exact.
"""
import argparse
import collections
import glob
import json
import math
import os
import socket
import statistics
import sys
import threading
import time

# --------------------------------------------------------------------------
# Pass line (pyEfis#984, approved by Bill in session, 2026-12-24).
# --------------------------------------------------------------------------
PASS_LINE = {
    # Attitude, heading and air data, on either display (AC 23-1311-1C 19.0 b).
    "attitude": {"floor": 15.0, "target": 25.0, "unit": "updates/s", "higher_is_better": True},
    # Moving map on the second display (Claude's 5/10; AC 23-1311-1C allows 1 Hz).
    "map": {"floor": 5.0, "target": 10.0, "unit": "updates/s", "higher_is_better": True},
    # GUI timer gap p95 (AC 25-11B: 250 ms to the first response to a soft control).
    "gap_p95": {"floor": 250.0, "target": 100.0, "unit": "ms", "higher_is_better": False},
}

# What each second-window content is judged as. The engine page is judged
# under the attitude line: an engine page used to set power falls under the
# 15 Hz class (AC 25-11B), so this is the conservative reading.
CONTENT_CLASS = {"SIXPACK": "attitude", "ENGINE": "attitude", "MOVING_MAP": "map"}

# The instruments whose repaint rate is "the update rate" of a display: the
# slowest of them is what the pilot sees. A window's own frame count is not
# it -- FIX keys arrive one at a time, so a window flushes several partial
# repaints per feed tick. The main display's attitude is the SVS (it is
# interpolated on its own 30 Hz clock); its air data and heading are the
# tapes and the HSI, which repaint only when a FIX value changes, so they can
# never exceed the feed rate.
MAIN_AIR_CLASSES = ("Airspeed_Tape", "Altimeter_Tape", "HSI")
SECOND_CLASSES = {
    "SIXPACK": ("AI", "Airspeed", "Altimeter", "HSI", "HeadingDisplay", "VSI_Dial", "TurnCoordinator"),
    "ENGINE": ("ArcGauge", "VerticalBar"),
    "MOVING_MAP": ("MovingMap",),
}
# Which of those repaint only on a FIX change (ceiling = feed rate).
FEED_DRIVEN = {"main_air": True, "SIXPACK": True, "ENGINE": True, "MOVING_MAP": False,
               "main_attitude": False}


def verdict(value, metric, ceiling=None):
    """'target', 'floor' or 'fail' for *value* against PASS_LINE[metric], and
    the margin over the floor as a ratio (>1 passes). None -> 'no data'.

    *ceiling* is the most the measurement can show (the feed rate, for a
    gauge that repaints only when a FIX value changes). When it is below the
    target, the target cannot be shown on this run, so a value over the floor
    is 'floor (target not testable)', never 'target' and never a fail."""
    line = PASS_LINE[metric]
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return {"level": "no data", "margin": None}
    if line["higher_is_better"]:
        margin = value / line["floor"]
        level = "target" if value >= line["target"] else "floor" if value >= line["floor"] else "fail"
        if level != "fail" and ceiling is not None and ceiling < line["target"]:
            level = "floor (target not testable)"
    else:
        margin = line["floor"] / value if value > 0 else float("inf")
        level = "target" if value <= line["target"] else "floor" if value <= line["floor"] else "fail"
    return {"level": level, "margin": round(margin, 2)}


def percentile(values, q):
    """Linear-interpolated percentile, q in [0, 100]; None when empty."""
    v = sorted(values)
    if not v:
        return None
    if len(v) == 1:
        return v[0]
    k = (len(v) - 1) * q / 100.0
    f = math.floor(k)
    c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)


# --------------------------------------------------------------------------
# summarize: pure functions over the probe's JSONL (tested without Qt).
# --------------------------------------------------------------------------
def load_jsonl(path):
    out = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    return out


def steady_records(records, skip=1):
    """The 'rate' records of the steady state: drop the first *skip* (they
    carry start-up), keep those while the feed ran (feed_live true, when the
    probe knows), and drop a short trailing record (the probe stopping)."""
    rates = [r for r in records if r.get("ev") == "rate"]
    rates = rates[skip:]
    if any("feed_live" in r for r in rates):
        rates = [r for r in rates if r.get("feed_live")]
    if rates and rates[-1].get("s", 0) < 0.5 * statistics.median([r.get("s", 0) for r in rates]):
        rates = rates[:-1]
    return rates


def _weighted(rates, getter):
    """Time-weighted mean of getter(record) over *rates* (records missing the
    value are skipped)."""
    num = den = 0.0
    for r in rates:
        v = getter(r)
        if v is None:
            continue
        num += v * r["s"]
        den += r["s"]
    return num / den if den else None


def _paints(rates, window):
    """Time-weighted paints/s by widget class in *window*."""
    acc = collections.defaultdict(float)
    tot = 0.0
    for r in rates:
        w = r.get("windows", {}).get(window)
        tot += r["s"]
        if w:
            for k, v in w.get("paints_per_s", {}).items():
                acc[k] += v * r["s"]
    return {k: round(v / tot, 2) for k, v in acc.items()} if tot else {}


def _inst_min(rates, window):
    """Time-weighted slowest-instance paints/s by class in *window*."""
    acc = collections.defaultdict(float)
    tot = collections.defaultdict(float)
    for r in rates:
        w = r.get("windows", {}).get(window) or {}
        for k, v in w.get("inst_rates", {}).items():
            acc[k] += v[1] * r["s"]
            tot[k] += r["s"]
    return {k: round(acc[k] / tot[k], 2) for k in acc if tot[k]}


def slowest(paints, classes):
    """(rate, class) of the slowest of *classes* that painted in *paints*;
    (None, None) when none of them did."""
    got = [(paints[c], c) for c in classes if c in paints]
    return min(got) if got else (None, None)


def summarize_run(records, second_content=None, second_window="SECOND"):
    """One run's numbers: means over the steady records and the exact gap
    p95 over every gap the probe kept. *second_window* names the window that
    is the second display ("SECOND" in one process; a second process's own
    main window is "EFIS")."""
    rates = steady_records(records)
    start = next((r for r in records if r.get("ev") == "start"), {})
    s = {"records": len(rates), "seconds": round(sum(r["s"] for r in rates), 1),
         "platform": start.get("platform"), "rev": start.get("rev")}
    windows = sorted({w for r in rates for w in r.get("windows", {})})
    s["windows"] = {}
    for w in windows:
        g = lambda key: (lambda r: r.get("windows", {}).get(w, {}).get(key))
        s["windows"][w] = {k: _round(_weighted(rates, g(k))) for k in
                           ("fps", "frame_ms", "paint_ms", "compose_swap_ms", "flush_other_ms",
                            "rhi_frames")}
        s["windows"][w]["paints_per_s"] = _paints(rates, w)
        s["windows"][w]["inst_min_per_s"] = _inst_min(rates, w)
    s["svs_fps"] = _round(_weighted(rates, lambda r: r.get("svs_fps")))
    s["ai_paint_fps"] = _round(_weighted(rates, lambda r: r.get("ai_paint_fps")))
    s["map_paint_fps"] = {}
    for w in sorted({w for r in rates for w in r.get("map_paint_fps", {})}):
        s["map_paint_fps"][w] = _round(_weighted(rates, lambda r: r.get("map_paint_fps", {}).get(w)))
    for k in ("gui_busy", "metacall_ms_per_s", "timer_ms_per_s", "gui_cpu", "proc_cpu",
              "gpu_render", "gpu_all"):
        s[k] = _round(_weighted(rates, lambda r, k=k: r.get(k)))
    excl = collections.defaultdict(float)
    for r in rates:
        for k, v in r.get("excl_ms_per_s", {}).items():
            excl[k] += v * r["s"]
    tot_s = sum(r["s"] for r in rates) or 1
    s["excl_ms_per_s"] = {k: round(v / tot_s, 1) for k, v in
                          sorted(excl.items(), key=lambda kv: -kv[1])[:12]}
    gaps = [g for r in rates for g in r.get("gaps_ms", [])]
    s["gap_p50_ms"] = _round(percentile(gaps, 50))
    s["gap_p95_ms"] = _round(percentile(gaps, 95))
    s["gap_max_ms"] = _round(max(gaps) if gaps else None)
    threads = collections.defaultdict(float)
    for r in rates:
        for name, pct in r.get("threads", {}).items():
            threads[name] += pct * r["s"]
    s["threads"] = {k: round(v / tot_s, 1) for k, v in sorted(threads.items(), key=lambda kv: -kv[1])[:8]}
    # The pass-line metrics.
    s["main_attitude"] = s["svs_fps"]
    main_p = s["windows"].get("EFIS", {}).get("paints_per_s", {})
    s["main_air"], s["main_air_slowest"] = slowest(main_p, MAIN_AIR_CLASSES)
    s["second_metric"] = s["second_slowest"] = None
    if second_content and second_window in s["windows"]:
        s["second_class"] = CONTENT_CLASS.get(second_content, "attitude")
        if second_content == "MOVING_MAP":
            s["second_metric"] = s["map_paint_fps"].get(second_window)
            s["second_slowest"] = "MovingMap"
        else:
            # The slowest instance of each class (an engine page has a dozen
            # bars); the class total where the probe kept no instance rates.
            p = dict(s["windows"][second_window]["paints_per_s"])
            p.update(s["windows"][second_window]["inst_min_per_s"])
            s["second_metric"], s["second_slowest"] = slowest(p, SECOND_CLASSES.get(second_content, ()))
    touches = [r for r in records if r.get("ev") == "touch_frame"]
    if touches:
        s["touch_press_to_frame_ms"] = _round(statistics.median([t["press_to_frame_ms"] for t in touches]))
    s.update(flag_latency(records))
    return s


def flag_latency(records):
    """FIXCOAL1: each fail-flag change, from the FIX client receiving it to
    the first frame showing an airspeed instrument repainted.
    ``flag_frames_late`` counts the changes that first frame did not show
    (a frame flushed in between without repainting the airspeed). Changes
    made outside the measured window (``live`` False) are left out."""
    frames = [r for r in records if r.get("ev") == "flag_frame" and r.get("live") is not False]
    missed = sum(1 for r in records
                 if r.get("ev") == "flag_timeout" and r.get("live") is not False)
    if not frames and not missed:
        return {}
    ms = [r["recv_to_frame_ms"] for r in frames]
    return {"flag_changes": len(frames) + missed, "flag_missed": missed,
            "flag_to_frame_ms": _round(statistics.median(ms)) if ms else None,
            "flag_to_frame_p95_ms": _round(percentile(ms, 95)) if ms else None,
            "flag_to_frame_max_ms": _round(max(ms)) if ms else None,
            "flag_frames_late": sum(1 for r in frames if r.get("frames_before", 0) > 0)}


def _round(v, n=2):
    return None if v is None else round(v, n)


# --------------------------------------------------------------------------
# FRAME1 attribution (DDB_ATTRIB=1): pure helpers, tested without Qt.
# --------------------------------------------------------------------------
# Who owns each key's cost: our code, Qt, or the GPU driver. A paint key is
# our widget's paintEvent (Qt's own painting inside it is counted with it);
# a flush is Qt's backing store and composition; compose+swap is Qt's GL
# composition and the driver's swap. Blocked time is split separately.
OWNER_PREFIX = (("paint:", "ours"), ("svs_draw", "ours"), ("fix_drain", "ours"),
                ("ai_frame_step", "ours"), ("map:", "ours"), ("metacall:", "ours"),
                ("timer:", "ours"),
                ("compose_swap:", "Qt + driver"), ("flush:", "Qt"), ("probe", "probe"),
                ("event:", "Qt"))


def owner_of(key):
    for p, o in OWNER_PREFIX:
        if key.startswith(p):
            return o
    return "?"


def paint_label(cls_name, view_cls_name=None, frame=False):
    """The widget class a paint is charged to: a scroll-area viewport (a
    bare QWidget or QOpenGLWidget inside a QGraphicsView) is charged to the
    view that owns it, so the AI's GL viewport reads as AI. The view gets a
    paint of its own for its frame, kept apart as '<class>/frame' so the
    class's paints/s counts each repaint once."""
    if view_cls_name:
        return view_cls_name
    return cls_name + "/frame" if frame else cls_name


def driver_kind(line):
    """A short class for one Mesa V3D_DEBUG=perf line, or None when it is
    not a driver message (anything else on stderr)."""
    s = line.strip()
    if s.startswith("Blocking on"):
        return "block:" + s.split(" for ", 1)[-1] if " for " in s else "block"
    for k in ("Flushing", "Flush", "Stalling", "Resolving", "Disabling", "Falling back"):
        if s.startswith(k):
            return k.lower()
    return None


def summarize_attrib(records):
    """Time-weighted ms/s, CPU ms/s, blocked ms/s and calls/s per attribution
    key over the steady records, plus the partition check: the keys must sum
    to the busy time (the remainder is reported, never hidden)."""
    rates = [r for r in steady_records(records) if r.get("attrib")]
    tot = sum(r["s"] for r in rates)
    if not tot:
        return {}
    wall = collections.defaultdict(float)
    cpu = collections.defaultdict(float)
    n = collections.defaultdict(float)
    nodata = collections.defaultdict(float)
    busy = gui_cpu = svs = drains = off = 0.0
    leaks = 0
    for r in rates:
        a = r["attrib"]
        s = r["s"]
        for k, v in a["wall"].items():
            wall[k] += v * s
        for k, v in a["cpu"].items():
            cpu[k] += v * s
        for k, v in a["n"].items():
            n[k] += v * s
        for k, v in a.get("nodata", {}).items():
            nodata[k] += v * s
        busy += a["busy"] * s
        gui_cpu += a["gui_cpu"] * s
        drains += a.get("drains", 0) * s
        off += a.get("offthread_events", 0) * s
        if a.get("stack_at_flush", ["probe"]) != ["probe"]:
            leaks += 1
        svs += (r.get("svs_fps") or 0) * s
    keys = {}
    for k in wall:
        w, c = wall[k] / tot, cpu[k] / tot
        keys[k] = {"ms_per_s": round(w, 2), "cpu_ms_per_s": round(c, 2),
                   "blocked_ms_per_s": round(w - c, 2), "per_s": round(n[k] / tot, 2),
                   "ms_per_call": round(w / (n[k] / tot), 3) if n[k] else None,
                   "owner": owner_of(k)}
    in_keys = sum(v["ms_per_s"] for v in keys.values())
    in_keys_cpu = sum(v["cpu_ms_per_s"] for v in keys.values())
    out = {"seconds": round(tot, 1), "keys": keys, "busy_ms_per_s": round(busy / tot, 1),
           "keys_ms_per_s": round(in_keys, 1),
           "unexplained_busy_ms_per_s": round(busy / tot - in_keys, 1),
           "gui_cpu_ms_per_s": round(gui_cpu / tot, 1),
           "cpu_outside_events_ms_per_s": round(gui_cpu / tot - in_keys_cpu, 1),
           "idle_ms_per_s": round(1000.0 - busy / tot, 1),
           "svs_fps": round(svs / tot, 2), "drains_per_s": round(drains / tot, 2),
           "offthread_events_per_s": round(off / tot, 1),
           "records_with_stack_leak": leaks,
           "nodata_paints_per_s": {k: round(v / tot, 2) for k, v in nodata.items()},
           # compose+swap that did not run inside its window's flush: not in
           # the partition (counted, so a non-zero value is visible)
           "unnested_per_s": {k: round(n[k] / tot, 2) for k in n if k not in wall}}
    return out


def summarize_driver(records):
    """Driver messages over the whole run, counted by kind and by the call
    site that was open on the GUI thread: the innermost attribution key and
    the innermost Python frame outside the harness."""
    msgs = [r for r in records if r.get("ev") == "driver_msg"]
    by = collections.Counter()
    sites = collections.Counter()
    for m in msgs:
        key = (m.get("ctx") or ["(no event open)"])[-1]
        by[(m["kind"], key)] += 1
        sites[(m["kind"], key, (m.get("py") or ["(no Python frame)"])[0])] += 1
    live = [m for m in msgs if m.get("live")]
    return {"messages": len(msgs), "measured_window": len(live),
            "by_kind": dict(collections.Counter(m["kind"] for m in msgs)),
            "by_key": [[k, key, c] for (k, key), c in by.most_common()],
            "by_site": [[k, key, py, c] for (k, key, py), c in sites.most_common(40)]}


def judge(run, feed_hz=20.0, second_content=None):
    """Pass-line verdicts for one summarized (or worst-case) run."""
    v = {"main_attitude": verdict(run.get("main_attitude"), "attitude"),
         "main_air": verdict(run.get("main_air"), "attitude", ceiling=feed_hz),
         "gap_p95": verdict(run.get("gap_p95_ms"), "gap_p95")}
    if second_content:
        ceiling = feed_hz if FEED_DRIVEN.get(second_content, True) else None
        v["second"] = verdict(run.get("second_metric"), CONTENT_CLASS.get(second_content, "attitude"),
                              ceiling=ceiling)
    levels = [x["level"] for x in v.values()]
    v["overall"] = ("fail" if "fail" in levels or "no data" in levels
                    else "target" if all(lv == "target" for lv in levels) else "floor")
    return v


def touch_latency(injects, probe):
    """Median touch latency, from each injected tap (wall clock, written by
    the touch subcommand) to the GUI thread receiving it, and on to the end
    of the first flush that repainted the touched widget (the probe's
    touch_frame record). Taps the probe never saw are counted, not guessed."""
    inj = [r for r in injects if r.get("ev") == "inject"]
    presses = [r for r in probe if r.get("ev") == "press" and r.get("kind") == "TouchBegin"]
    frames = [r for r in probe if r.get("ev") == "touch_frame"]
    to_press, to_frame, missed = [], [], 0
    for r in inj:
        p = next((x for x in presses if x["t"] >= r["t"] - 0.005), None)
        if p is None or p["t"] - r["t"] > 1.0:
            missed += 1
            continue
        to_press.append((p["t"] - r["t"]) * 1000.0)
        f = next((x for x in frames if abs(x["press_t"] - p["t"]) < 0.005), None)
        if f is not None:
            to_frame.append((f["frame_end_t"] - r["t"]) * 1000.0)
    med = lambda v: _round(statistics.median(v), 1) if v else None
    return {"touch_inject_to_press_ms": med(to_press), "touch_inject_to_frame_ms": med(to_frame),
            "touch_inject_to_frame_max_ms": _round(max(to_frame), 1) if to_frame else None,
            "touch_taps": len(inj), "touch_missed": missed}


def spread(values):
    vals = [x for x in values if x is not None]
    if not vals:
        return None
    return {"min": round(min(vals), 2), "max": round(max(vals), 2),
            "mean": round(sum(vals) / len(vals), 2), "n": len(vals)}


def summarize_dirs(dirs):
    """Group run directories by configuration (the run's meta.json 'config'
    key, repeats share it) and report each metric's spread across repeats.
    Single process: probe1 holds both windows. Two processes: probe1 is the
    main display and probe2 the second (its own main window)."""
    groups = collections.OrderedDict()
    for d in dirs:
        with open(os.path.join(d, "meta.json")) as fh:
            meta = json.load(fh)
        content = meta.get("second_content")
        paths = sorted(glob.glob(os.path.join(d, "probe*.jsonl")))
        probes = []
        for i, p in enumerate(paths):
            recs = load_jsonl(p)
            if i == 0:
                probes.append(summarize_run(recs, content if len(paths) == 1 else None))
            else:
                probes.append(summarize_run(recs, content, second_window="EFIS"))
        if not probes:
            continue
        run = dict(probes[0])
        if len(probes) > 1:
            for k in ("second_metric", "second_slowest", "second_class"):
                run[k] = probes[1].get(k)
            run["gap_p95_ms"] = max(x for x in (p["gap_p95_ms"] for p in probes) if x is not None) \
                if any(p["gap_p95_ms"] is not None for p in probes) else None
            run["second_process"] = probes[1]
        tp = os.path.join(d, "touch.jsonl")
        if os.path.exists(tp) and paths:
            run.update(touch_latency(load_jsonl(tp), load_jsonl(paths[0])))
        groups.setdefault(meta["config"], {"meta": meta, "runs": []})["runs"].append(
            {"dir": d, "run": run, "sys": _sys_summary(d)})
    out = []
    for cfg, g in groups.items():
        meta = g["meta"]
        content = meta.get("second_content")
        feed_hz = float(meta.get("feed_hz", 20.0))
        runs = [r["run"] for r in g["runs"]]
        row = {"config": cfg, "meta": meta, "repeats": len(runs), "second_content": content}
        for k in ("main_attitude", "main_air", "second_metric", "gap_p95_ms", "gui_busy", "gui_cpu",
                  "proc_cpu", "gpu_render", "gpu_all", "metacall_ms_per_s", "timer_ms_per_s",
                  "svs_fps", "touch_press_to_frame_ms", "gap_max_ms", "touch_inject_to_press_ms",
                  "touch_inject_to_frame_ms", "touch_inject_to_frame_max_ms", "touch_missed",
                  "flag_changes", "flag_missed", "flag_to_frame_ms", "flag_to_frame_p95_ms",
                  "flag_to_frame_max_ms", "flag_frames_late"):
            row[k] = spread([r.get(k) for r in runs])
        row["main_air_slowest"] = runs[0].get("main_air_slowest")
        row["second_slowest"] = runs[0].get("second_slowest")
        if len(runs[0].get("second_process", {}) or {}) and runs[0]["second_process"]:
            sp = [r["second_process"] for r in runs]
            row["second_process"] = {k: spread([p.get(k) for p in sp]) for k in
                                     ("gui_busy", "gui_cpu", "proc_cpu", "gpu_all", "gap_p95_ms")}
        row["windows"] = {}
        for w in sorted({w for r in runs for w in r["windows"]}):
            row["windows"][w] = {k: spread([r["windows"].get(w, {}).get(k) for r in runs])
                                 for k in ("fps", "frame_ms", "paint_ms", "compose_swap_ms", "flush_other_ms")}
        row["sys"] = {k: spread([r["sys"].get(k) for r in g["runs"]]) for k in
                      ("cpu_mhz", "gpu_mhz", "temp_c", "system_cpu", "server_cpu", "server_gpu", "throttled_any")}
        row["threads"] = runs[0]["threads"]
        row["excl_ms_per_s"] = runs[0]["excl_ms_per_s"]
        # Judge on the worst repeat: the floor must hold on every run.
        worst = {"main_attitude": (row["main_attitude"] or {}).get("min"),
                 "main_air": (row["main_air"] or {}).get("min"),
                 "second_metric": (row["second_metric"] or {}).get("min"),
                 "gap_p95_ms": (row["gap_p95_ms"] or {}).get("max")}
        row["verdict"] = judge(worst, feed_hz=feed_hz, second_content=content)
        out.append(row)
    return out


def _sys_summary(d):
    p = os.path.join(d, "sample.jsonl")
    if not os.path.exists(p):
        return {}
    recs = [r for r in load_jsonl(p) if r.get("feed_live", True)]
    if not recs:
        return {}

    def mean(key):
        vals = [r[key] for r in recs if r.get(key) is not None]
        return sum(vals) / len(vals) if vals else None
    return {"cpu_mhz": _round(mean("cpu_mhz"), 0), "gpu_mhz": _round(mean("gpu_mhz"), 0),
            "temp_c": _round(mean("temp_c"), 1), "system_cpu": _round(mean("system_cpu"), 1),
            "server_cpu": _round(mean("server_cpu"), 1), "server_gpu": _round(mean("server_gpu"), 1),
            "throttled_any": 1.0 if any(r.get("throttled", 0) for r in recs) else 0.0}


def _fmt(sp, n=1):
    if not sp:
        return "-"
    if sp["n"] == 1 or sp["min"] == sp["max"]:
        return "%.*f" % (n, sp["mean"])
    return "%.*f-%.*f" % (n, sp["min"], n, sp["max"])


def markdown_table(rows):
    head = ("| Config | Runs | Main SVS /s | Main air data /s | 2nd display /s | Gap p95 ms | GUI busy "
            "| GUI CPU % | GPU % | Main frame ms (paint / swap / other) | Verdict |")
    lines = [head, "|" + "---|" * 11]
    for r in rows:
        mw = r["windows"].get("EFIS", {})
        split = "%s (%s / %s / %s)" % (_fmt(mw.get("frame_ms")), _fmt(mw.get("paint_ms")),
                                       _fmt(mw.get("compose_swap_ms")), _fmt(mw.get("flush_other_ms")))
        sec = _fmt(r.get("second_metric"))
        if r.get("second_slowest") and sec != "-":
            sec += " (%s)" % r["second_slowest"]
        lines.append("| %s | %d | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            r["config"], r["repeats"], _fmt(r["main_attitude"]), _fmt(r["main_air"]), sec,
            _fmt(r["gap_p95_ms"], 0), _fmt(r["gui_busy"], 2), _fmt(r["gui_cpu"], 0),
            _fmt(r["gpu_all"], 0), split, r["verdict"]["overall"]))
    return "\n".join(lines)


# --------------------------------------------------------------------------
# feed
# --------------------------------------------------------------------------
ENGINE_KEYS = ("TACH1", "MAP1", "OILP1", "OILT1", "H2OT1", "VOLT", "CURRNT", "OAT", "CAT",
               "FUELP1", "FUELF1", "FUELQ1", "FUELQ2", "FUELQ3", "FUELQT")
CYL = ("CHT11", "CHT12", "CHT13", "CHT14", "EGT11", "EGT12", "EGT13", "EGT14")


# Where the feed starts: KSBA's area at 4500 ft (DSP3j's route). FRAME2
# (pyEfis#1078) moves it with ``feed --origin`` to put the same flight
# somewhere else, for example where no airport is in view.
FEED_ORIGIN = (34.392858, -119.841493, 4500.0)


def parse_origin(text):
    """'LAT,LON[,ALT]' -> (lat, lon, alt); ALT defaults to FEED_ORIGIN's."""
    parts = [float(x) for x in text.split(",")]
    if len(parts) not in (2, 3):
        raise ValueError("origin is LAT,LON[,ALT]: %r" % text)
    return (parts[0], parts[1], parts[2] if len(parts) == 3 else FEED_ORIGIN[2])


def feed_values(t, origin=FEED_ORIGIN):
    """The moving state at t seconds: every value changes every tick."""
    lat0, lon0, alt0 = origin
    v = {"LAT": lat0 + 0.0004 * t, "LONG": lon0 - 0.0004 * t,
         "ALT": alt0 + 200 * math.sin(t / 7), "TALT": alt0,
         "PITCH": 3 * math.sin(t / 3), "ROLL": 20 * math.sin(t / 4),
         "HEAD": (270 + 10 * t) % 360, "TRACK": (270 + 10 * t) % 360,
         "IAS": 110 + 5 * math.sin(t / 5), "TAS": 118 + 5 * math.sin(t / 5), "GS": 120,
         "VS": 600 * math.cos(t / 7), "ALAT": 0.05 * math.sin(t / 2), "GPS_FIX_TYPE": 3}
    w = math.sin(t / 3)
    v.update({"TACH1": 2400 + 50 * w, "MAP1": 24 + w, "OILP1": 60 + 3 * w, "OILT1": 190 + 5 * w,
              "H2OT1": 180 + 5 * w, "VOLT": 13.8 + 0.2 * w, "CURRNT": 12 + 2 * w, "OAT": 10 + w,
              "CAT": 20 + w, "FUELP1": 30 + w, "FUELF1": 9 + 0.5 * w, "FUELQ1": 20 - t / 600,
              "FUELQ2": 20 - t / 600, "FUELQ3": 5, "FUELQT": 45 - t / 300})
    for i, k in enumerate(CYL):
        base = 350 if k.startswith("CHT") else 1350
        v[k] = base + 20 * math.sin(t / 3 + i)
    return v


# DSP3h's feed (AER-8754): attitude, position and air data only.
ATTITUDE_KEYS = ("LAT", "LONG", "ALT", "TALT", "PITCH", "ROLL", "HEAD", "TRACK", "IAS", "GS",
                 "VS", "ALAT", "GPS_FIX_TYPE")


# FLUSH1 (pyEfis#992): a parked aircraft. Everything the attitude indicator
# draws from holds still, so its frame clock finds no new pose; air data and
# the engine keep moving, so the readouts must still repaint.
PARKED_KEYS = ("LAT", "LONG", "ALT", "TALT", "PITCH", "ROLL", "HEAD", "TRACK", "TAS",
               "GS", "VS", "ALAT")


def parked_values(t, origin=FEED_ORIGIN):
    v = feed_values(t, origin)
    v.update({k: feed_values(0.0, origin)[k] for k in PARKED_KEYS})
    return v


def flag_line(key, on):
    """FIXCOAL1: the netfix sentence that sets or clears *key*'s fail flag
    and leaves its value alone."""
    return "@f%s;f;%d\n" % (key, 1 if on else 0)


def feed_lines(vals):
    return "".join(("@w%s;%d\n" % (k, v)) if k == "GPS_FIX_TYPE" else ("@w%s;%.6f\n" % (k, v))
                   for k, v in vals.items())


def cmd_feed(a):
    secs = min(a.seconds, 900)
    s = socket.create_connection((a.host, a.port), timeout=5)
    s.setblocking(False)
    t0 = time.time()
    last = -10
    n = 0
    period = 1.0 / a.hz
    flag_n = 0
    origin = parse_origin(a.origin) if a.origin else FEED_ORIGIN
    while True:
        t = time.time() - t0
        if t > secs:
            break
        vals = parked_values(t, origin) if a.keys == "parked" else feed_values(t, origin)
        if a.keys == "attitude":
            vals = {k: vals[k] for k in ATTITUDE_KEYS}
        out = feed_lines(vals)
        if a.flag_key and a.flag_every > 0 and t >= (flag_n + 1) * a.flag_every:
            flag_n += 1
            out += flag_line(a.flag_key, flag_n % 2 == 1)
        s.sendall(out.encode())
        try:
            while s.recv(65536):
                pass
        except (BlockingIOError, InterruptedError):
            pass
        n += 1
        if t - last >= 5:
            print("feed heartbeat t=%.0f ticks=%d" % (t, n), flush=True)
            last = t
        nxt = t0 + n * period
        time.sleep(max(0.0, nxt - time.time()))
    if a.flag_key and flag_n % 2:
        s.sendall(flag_line(a.flag_key, False).encode())
    print("feed done ticks=%d rate=%.2f flag toggles=%d" % (n, n / (time.time() - t0), flag_n),
          flush=True)


# --------------------------------------------------------------------------
# sample
# --------------------------------------------------------------------------
def _read(path, default=None):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


def _proc_cpu_ticks(pid):
    st = _read("/proc/%d/stat" % pid)
    if not st:
        return None
    f = st.rsplit(")", 1)[1].split()
    return int(f[11]) + int(f[12])


def drm_engine_ns(pid):
    """{'render': ns, 'all': ns} summed over the process's DRM clients
    (deduplicated by drm-client-id; several fds can share a client)."""
    clients = {}
    for fd in glob.glob("/proc/%d/fdinfo/*" % pid):
        txt = _read(fd)
        if not txt or "drm-client-id" not in txt:
            continue
        cid = None
        eng = {}
        for line in txt.splitlines():
            k, _, v = line.partition(":")
            v = v.strip()
            if k == "drm-client-id":
                cid = v
            elif k.startswith("drm-engine-") and v.endswith("ns"):
                eng[k[len("drm-engine-"):]] = int(v.split()[0])
        if cid is not None and cid not in clients:
            clients[cid] = eng
    render = sum(e.get("render", 0) for e in clients.values())
    allns = sum(sum(e.values()) for e in clients.values())
    return {"render": render, "all": allns}


def _sys_cpu():
    with open("/proc/stat") as f:
        p = f.readline().split()[1:]
    vals = [int(x) for x in p[:8]]
    idle = vals[3] + vals[4]
    return sum(vals) - idle, sum(vals)


def _vcgencmd(*args):
    import subprocess
    try:
        return subprocess.run(["vcgencmd"] + list(args), capture_output=True, text=True,
                              timeout=2).stdout.strip()
    except Exception:
        return None


def sample_once(state, procs, pids_fixed=None):
    """One sampler record; *state* carries the previous counters."""
    import subprocess
    now = time.monotonic()
    rec = {"t": round(time.time(), 3)}
    freqs = [int(x) for x in (_read(p) for p in glob.glob(
        "/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq")) if x]
    rec["cpu_mhz"] = round(sum(freqs) / len(freqs) / 1000.0) if freqs else None
    gpu = None
    for p in glob.glob("/sys/class/drm/card*/gt_act_freq_mhz") + glob.glob(
            "/sys/class/drm/card*/device/tile0/gt0/freq0/act_freq"):
        v = _read(p)
        if v:
            gpu = int(v)
            break
    if gpu is None:
        out = _vcgencmd("measure_clock", "v3d")
        if out and "=" in out:
            gpu = round(int(out.split("=")[1]) / 1e6)
    rec["gpu_mhz"] = gpu
    thr = _vcgencmd("get_throttled")
    if thr and "=" in thr:
        rec["throttled"] = int(thr.split("=")[1], 16) & 0xF  # current-state bits only
    arm = _vcgencmd("measure_clock", "arm")
    if arm and "=" in arm:
        rec["cpu_mhz"] = round(int(arm.split("=")[1]) / 1e6)
    temps = [int(x) / 1000.0 for x in (_read(p) for p in glob.glob(
        "/sys/class/thermal/thermal_zone*/temp")) if x and x.lstrip("-").isdigit()]
    rec["temp_c"] = round(max(temps), 1) if temps else None
    busy, total = _sys_cpu()
    hz = os.sysconf("SC_CLK_TCK")
    if "sys" in state:
        db, dt = busy - state["sys"][0], total - state["sys"][1]
        rec["system_cpu"] = round(100.0 * db / dt, 1) if dt else None
    state["sys"] = (busy, total)
    for name in procs:
        try:
            pid = int(subprocess.run(["pgrep", "-o", "-x", name], capture_output=True,
                                     text=True, timeout=2).stdout.split()[0])
        except Exception:
            continue
        c = _proc_cpu_ticks(pid)
        g = drm_engine_ns(pid)
        prev = state.get(("p", name))
        if prev and prev[0] == pid and c is not None:
            dt = now - prev[3]
            rec["%s_cpu" % name] = round(100.0 * (c - prev[1]) / hz / dt, 1)
            rec["%s_gpu" % name] = round(100.0 * (g["all"] - prev[2]) / 1e9 / dt, 1)
        state[("p", name)] = (pid, c, g["all"], now)
    srv = state.get("server")
    if srv:
        rec["server_cpu"] = rec.get("%s_cpu" % srv)
        rec["server_gpu"] = rec.get("%s_gpu" % srv)
    rec["mem_avail_mb"] = None
    mi = _read("/proc/meminfo") or ""
    for line in mi.splitlines():
        if line.startswith("MemAvailable:"):
            rec["mem_avail_mb"] = int(line.split()[1]) // 1024
    return rec


def cmd_sample(a):
    procs = [p for p in (a.procs or "").split(",") if p]
    state = {"server": a.server}
    t_end = time.time() + min(a.seconds, 900)
    with open(a.out, "a") as f:
        while time.time() < t_end:
            rec = sample_once(state, procs)
            if a.flag:
                rec["feed_live"] = os.path.exists(a.flag)
            f.write(json.dumps(rec) + "\n")
            f.flush()
            time.sleep(max(0.0, 1.0 - (time.time() % 1.0)))


# --------------------------------------------------------------------------
# touch (after DSP3h's vtouch.py)
# --------------------------------------------------------------------------
# --------------------------------------------------------------------------
# gputrace (GPUSPLIT1, pyEfis#1161): the V3D's own job timeline
# --------------------------------------------------------------------------
# The fdinfo counters (drm_engine_ns) give each queue's busy time, but the
# V3D runs its bin and render queues at the same time (the next job bins
# while this one renders), so their sum can overstate how long the GPU was
# busy. The kernel's v3d tracepoints give every job's start and end on each
# queue: the union of those intervals is the busy time, and each job's
# render-control-list range names the process that submitted it.
_TRACE_LINE = None
V3D_EVENTS = ("v3d_submit_cl_ioctl", "v3d_submit_cl", "v3d_bcl_irq", "v3d_rcl_irq",
              "v3d_submit_tfu_ioctl", "v3d_submit_tfu", "v3d_tfu_irq",
              "v3d_submit_csd_ioctl", "v3d_submit_csd", "v3d_csd_irq",
              "v3d_cache_clean_begin", "v3d_cache_clean_end",
              "v3d_cpu_job_begin", "v3d_cpu_job_end")


def parse_v3d_trace(lines):
    """Jobs from ftrace text lines of the v3d events (``trace_clock=mono``).

    Returns a list of dicts: ``queue`` (bin, render, tfu, csd, cache), ``t0``
    and ``t1`` (seconds, CLOCK_MONOTONIC), ``seqno``, ``pid`` and ``comm`` of
    the submitting task (None where the ioctl was not seen), and for bin and
    render jobs ``rcl`` (the render control list's length in bytes; jobs into
    the same kind of target share it). A job whose start or end is missing
    is dropped."""
    import re
    global _TRACE_LINE
    if _TRACE_LINE is None:
        _TRACE_LINE = re.compile(r"^\s*(.*)-(\d+)\s+\[\d+\]\s+\S+\s+([\d.]+):\s+(\w+):\s*(.*)$")
    rng = re.compile(r"0x([0-9a-f]+)\.\.0x([0-9a-f]+)")
    seq = re.compile(r"seqno=(\d+)")
    pending_cl = collections.defaultdict(list)   # rcl range -> [(pid, comm)]
    pending_q = collections.defaultdict(list)    # tfu/csd -> [(pid, comm)]
    open_ = {}                                    # (queue, seqno) -> job
    owner = {}                                    # seqno -> (pid, comm, rcl) of a CL job
    jobs = []
    cache_open = None
    for line in lines:
        m = _TRACE_LINE.match(line)
        if not m:
            continue
        comm, pid, t, ev, rest = m.group(1).strip(), int(m.group(2)), float(m.group(3)), m.group(4), m.group(5)
        if ev == "v3d_submit_cl_ioctl":
            r = rng.search(rest)
            if r:
                pending_cl[(r.group(1), r.group(2))].append((pid, comm))
        elif ev == "v3d_submit_cl":
            s, r = seq.search(rest), rng.search(rest)
            if not s:
                continue
            n = int(s.group(1))
            if ", RCL," in rest:
                own = (None, None)
                if r and pending_cl.get((r.group(1), r.group(2))):
                    own = pending_cl[(r.group(1), r.group(2))].pop(0)
                rcl = int(r.group(2), 16) - int(r.group(1), 16) if r else None
                owner[n] = own + (rcl,)
                open_[("render", n)] = {"queue": "render", "t0": t, "seqno": n}
            else:
                open_[("bin", n)] = {"queue": "bin", "t0": t, "seqno": n}
        elif ev in ("v3d_bcl_irq", "v3d_rcl_irq", "v3d_tfu_irq", "v3d_csd_irq"):
            s = seq.search(rest)
            q = {"v3d_bcl_irq": "bin", "v3d_rcl_irq": "render", "v3d_tfu_irq": "tfu",
                 "v3d_csd_irq": "csd"}[ev]
            if s and (q, int(s.group(1))) in open_:
                j = open_.pop((q, int(s.group(1))))
                j["t1"] = t
                jobs.append(j)
        elif ev in ("v3d_submit_tfu_ioctl", "v3d_submit_csd_ioctl"):
            pending_q[ev[11:14]].append((pid, comm))
        elif ev in ("v3d_submit_tfu", "v3d_submit_csd"):
            s = seq.search(rest)
            if s:
                q = ev[11:14]
                own = pending_q[q].pop(0) if pending_q[q] else (None, None)
                open_[(q, int(s.group(1)))] = {"queue": q, "t0": t, "seqno": int(s.group(1)),
                                               "pid": own[0], "comm": own[1]}
        elif ev == "v3d_cache_clean_begin":
            cache_open = t
        elif ev == "v3d_cache_clean_end" and cache_open is not None:
            jobs.append({"queue": "cache", "t0": cache_open, "t1": t, "seqno": None,
                         "pid": None, "comm": None})
            cache_open = None
    for j in jobs:
        if j["queue"] in ("bin", "render"):
            pid, comm, rcl = owner.get(j["seqno"], (None, None, None))
            j.update(pid=pid, comm=comm, rcl=rcl)
    jobs.sort(key=lambda j: j["t0"])
    return jobs


def _union_s(intervals):
    """Total length of the union of (t0, t1) intervals."""
    tot, end = 0.0, None
    start = None
    for a, b in sorted(intervals):
        if end is None or a > end:
            if end is not None:
                tot += end - start
            start, end = a, b
        else:
            end = max(end, b)
    if end is not None:
        tot += end - start
    return tot


def summarize_gpu_jobs(jobs, t_start=None, t_end=None):
    """Busy time per process and overall, in ms of GPU time per second of
    wall time, over [t_start, t_end] (default: the first to the last job).
    Jobs are clipped to the window. ``sum`` adds the queues (what fdinfo
    gives); ``union`` counts a moment once however many queues are busy;
    ``overlap`` is the difference. ``kinds`` groups each process's render
    jobs by render-list length: one row per kind of render target."""
    if not jobs:
        return {"seconds": 0.0, "procs": {}, "all": {}}
    t_start = min(j["t0"] for j in jobs) if t_start is None else t_start
    t_end = max(j["t1"] for j in jobs) if t_end is None else t_end
    dur = max(t_end - t_start, 1e-9)
    clipped = []
    for j in jobs:
        a, b = max(j["t0"], t_start), min(j["t1"], t_end)
        if b > a:
            clipped.append(dict(j, t0=a, t1=b))

    def busy(js):
        q = collections.defaultdict(float)
        for j in js:
            q[j["queue"]] += j["t1"] - j["t0"]
        s = sum(q.values())
        u = _union_s([(j["t0"], j["t1"]) for j in js])
        out = {k: round(1000.0 * v / dur, 2) for k, v in sorted(q.items())}
        out.update(sum=round(1000.0 * s / dur, 2), union=round(1000.0 * u / dur, 2),
                   overlap=round(1000.0 * (s - u) / dur, 2))
        return out
    by_pid = collections.defaultdict(list)
    for j in clipped:
        by_pid[(j.get("pid"), j.get("comm"))].append(j)
    procs = {}
    for (pid, comm), js in sorted(by_pid.items(), key=lambda kv: -len(kv[1])):
        name = "%s-%s" % (comm, pid) if pid is not None else "unattributed"
        p = busy(js)
        p["jobs_per_s"] = round(sum(1 for j in js if j["queue"] == "render") / dur, 2)
        kinds = collections.defaultdict(list)
        bins = {j["seqno"]: j for j in js if j["queue"] == "bin"}
        for j in js:
            if j["queue"] == "render":
                b = bins.get(j["seqno"])
                kinds[j.get("rcl")].append((1000.0 * (j["t1"] - j["t0"]),
                                            1000.0 * (b["t1"] - b["t0"]) if b else 0.0))
        p["kinds"] = []
        for rcl, v in sorted(kinds.items(), key=lambda kv: -sum(x[0] for x in kv[1])):
            r = sorted(x[0] for x in v)
            p["kinds"].append({"rcl": rcl, "per_s": round(len(v) / dur, 2),
                               "render_ms": round(statistics.mean(r), 2),
                               "render_p95_ms": round(percentile(r, 95), 2),
                               "bin_ms": round(statistics.mean(x[1] for x in v), 2),
                               "render_ms_per_s": round(sum(r) / dur, 1)})
        procs[name] = p
    return {"seconds": round(dur, 2), "procs": procs, "all": busy(clipped)}


def cmd_gputrace(a):  # pragma: no cover - needs root and the v3d tracepoints
    """Record the v3d events into a private ftrace instance while the feed
    flag exists (or for *seconds*), then write the raw trace and a summary.
    The instance is removed at the end; the global tracer is not touched."""
    base = "/sys/kernel/tracing"
    inst = os.path.join(base, "instances", "gpusplit%d" % os.getpid())
    if not os.path.isdir(os.path.join(base, "events", "v3d")):
        print("no v3d tracepoints here")
        return
    os.mkdir(inst)

    def w(rel, val):
        with open(os.path.join(inst, rel), "w") as fh:
            fh.write(val)
    clk = []
    try:
        w("trace_clock", "mono")
        w("buffer_size_kb", "16384")
        for e in V3D_EVENTS:
            if os.path.exists(os.path.join(inst, "events", "v3d", e)):
                w("events/v3d/%s/enable" % e, "1")
        t_end = time.time() + min(a.seconds, 900)
        if a.flag:
            while not os.path.exists(a.flag) and time.time() < t_end:
                time.sleep(0.05)
        t0 = time.monotonic()
        w("tracing_on", "1")
        out = open(a.out, "w")
        pipe = open(os.path.join(inst, "trace_pipe"))
        os.set_blocking(pipe.fileno(), False)
        while time.time() < t_end and (not a.flag or os.path.exists(a.flag)):
            chunk = pipe.read()
            if chunk:
                out.write(chunk)
            clk.append((round(time.monotonic(), 3), _v3d_clock_mhz()))
            time.sleep(0.25)
        t1 = time.monotonic()
        w("tracing_on", "0")
        chunk = pipe.read()
        if chunk:
            out.write(chunk)
        out.close()
        pipe.close()
    finally:
        try:
            w("events/v3d/enable", "0")
        except OSError:
            pass
        os.rmdir(inst)
    with open(a.out) as fh:
        s = summarize_gpu_jobs(parse_v3d_trace(fh), t0, t1)
    mhz = [m for _, m in clk if m]
    s["gpu_clock_mhz"] = {"min": min(mhz), "max": max(mhz), "mean": round(statistics.mean(mhz))} if mhz else None
    s["window_mono"] = [round(t0, 3), round(t1, 3)]
    with open(a.out + ".json", "w") as fh:
        json.dump(s, fh, indent=1)
    print(json.dumps(s["all"]))


def _v3d_clock_mhz():
    """The V3D's current clock from the clock framework (debugfs, root), or
    None. ``vcgencmd measure_clock v3d`` reads 0 on a Pi 5 while the GPU is idle."""
    txt = _read("/sys/kernel/debug/clk/clk_summary", "") or ""
    for line in txt.splitlines():
        f = line.split()
        if f and f[0] == "fw-clk-v3d" and len(f) > 4:
            return round(int(f[4]) / 1e6)
    return None


def cmd_touch(a):
    import fcntl
    import struct
    EV_SYN, EV_KEY, EV_ABS = 0, 1, 3
    BTN_TOUCH, ABS_X, ABS_Y = 0x14a, 0, 1
    ABS_MT_SLOT, ABS_MT_X, ABS_MT_Y, ABS_MT_TID = 0x2f, 0x35, 0x36, 0x39
    UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_ABSBIT, UI_SET_PROPBIT = (
        0x40045564, 0x40045565, 0x40045567, 0x4004556e)
    UI_DEV_CREATE, UI_DEV_DESTROY = 0x5501, 0x5502
    MAX = 4095
    pts = [tuple(float(v) for v in p.split(",")) for p in a.points]
    fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
    for ev in (EV_SYN, EV_KEY, EV_ABS):
        fcntl.ioctl(fd, UI_SET_EVBIT, ev)
    fcntl.ioctl(fd, UI_SET_KEYBIT, BTN_TOUCH)
    for ax in (ABS_X, ABS_Y, ABS_MT_SLOT, ABS_MT_X, ABS_MT_Y, ABS_MT_TID):
        fcntl.ioctl(fd, UI_SET_ABSBIT, ax)
    fcntl.ioctl(fd, UI_SET_PROPBIT, 1)  # INPUT_PROP_DIRECT
    absmax = [0] * 64
    for ax in (ABS_X, ABS_Y, ABS_MT_X, ABS_MT_Y):
        absmax[ax] = MAX
    absmax[ABS_MT_TID] = 65535
    name = a.name.encode().ljust(80, b"\0")[:80]
    dev = (name + struct.pack("HHHHI", 3, 0x1234, 0x5679, 1, 0) + struct.pack("64i", *absmax)
           + struct.pack("64i", *([0] * 64)) * 3)
    os.write(fd, dev)
    fcntl.ioctl(fd, UI_DEV_CREATE)

    def emit(t, c, v):
        os.write(fd, struct.pack("qqHHi", 0, 0, t, c, v))
    try:
        time.sleep(a.wait)
        for i, (x, y) in enumerate(pts):
            X, Y = round(x * MAX), round(y * MAX)
            emit(EV_ABS, ABS_MT_SLOT, 0)
            emit(EV_ABS, ABS_MT_TID, 100 + i)
            emit(EV_ABS, ABS_MT_X, X)
            emit(EV_ABS, ABS_MT_Y, Y)
            emit(EV_KEY, BTN_TOUCH, 1)
            emit(EV_ABS, ABS_X, X)
            emit(EV_ABS, ABS_Y, Y)
            emit(EV_SYN, 0, 0)
            print(json.dumps({"ev": "inject", "i": i, "x": x, "y": y, "t": time.time()}), flush=True)
            time.sleep(0.12)
            emit(EV_ABS, ABS_MT_TID, -1)
            emit(EV_KEY, BTN_TOUCH, 0)
            emit(EV_SYN, 0, 0)
            time.sleep(a.gap)
    finally:
        fcntl.ioctl(fd, UI_DEV_DESTROY)
        os.close(fd)


# --------------------------------------------------------------------------
# membw
# --------------------------------------------------------------------------
def cmd_membw(a):
    import numpy as np
    n = int(a.mb * 1024 * 1024 // 8)
    stop = time.time() + min(a.seconds, 900)
    moved = [0] * a.threads

    def work(i):
        src = np.ones(n)
        dst = np.empty(n)
        while time.time() < stop:
            np.copyto(dst, src)
            moved[i] += 2 * src.nbytes
    ths = [threading.Thread(target=work, args=(i,), daemon=True) for i in range(a.threads)]
    t0 = time.time()
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    print(json.dumps({"ev": "membw", "threads": a.threads,
                      "gb_per_s": round(sum(moved) / (time.time() - t0) / 1e9, 2)}), flush=True)


def _inst_rates(counter, dt):
    """{class: [instances, slowest, fastest]} paints/s over widget instances
    that painted at least once a second (a gauge whose value did not change
    in the period is not a measure of the display's rate)."""
    by = collections.defaultdict(list)
    for (cls, _), n in counter.items():
        r = n / dt
        if r >= 1.0:
            by[cls].append(r)
    return {c: [len(v), round(min(v), 2), round(max(v), 2)] for c, v in by.items()}


def parse_traceback(text, thread_ident, skip_file="dual_display_bench.py", depth=8):
    """Innermost-first 'file:line:function' frames of one thread from a
    ``faulthandler.dump_traceback(all_threads=True)`` dump, leaving out the
    harness's own wrappers."""
    want = "0x%016x" % thread_ident
    out = []
    mine = False
    for line in text.splitlines():
        if line.startswith(("Thread 0x", "Current thread 0x")):
            mine = want in line
            continue
        if not mine:
            continue
        s = line.strip()
        if not s.startswith("File "):
            if not s:
                mine = False
            continue
        try:
            path = s.split('"', 2)[1]
            rest = s.split('"', 2)[2]
            lineno = rest.split("line ", 1)[1].split()[0]
            func = rest.rsplit(" in ", 1)[1]
        except IndexError:
            continue
        if path.endswith(skip_file):
            continue
        out.append("%s:%s:%s" % (os.path.basename(path), lineno, func))
        if len(out) >= depth:
            break
    return out


def _start_driver_reader(emit, gui_ident, ctx, feed_flag):  # pragma: no cover - needs Mesa
    """FRAME1: route fd 2 through a pipe. Each driver message is logged with
    the GUI thread's open attribution keys and Python stack, then passed on
    to the real stderr (the journal still gets every line).

    PyQt releases the GIL inside every Qt call, so while Mesa blocks the GUI
    thread in the driver this thread runs and sees the exact call site. The
    stack comes from faulthandler, which reads another thread's frames
    safely; walking sys._current_frames() from here crashed the process.
    """
    import faulthandler
    import tempfile
    saved = os.dup(2)
    tb = tempfile.TemporaryFile()
    r, w = os.pipe()
    os.dup2(w, 2)
    os.close(w)

    def reader():
        buf = b""
        while True:
            try:
                d = os.read(r, 65536)
            except OSError:
                return
            if not d:
                return
            os.write(saved, d)
            buf += d
            lines = buf.split(b"\n")
            buf = lines.pop()
            for i, raw in enumerate(lines):
                s = raw.decode(errors="replace")
                kind = driver_kind(s)
                if kind is None:
                    continue
                try:
                    keys = ctx()
                except NameError:
                    keys = []
                tb.seek(0)
                tb.truncate()
                faulthandler.dump_traceback(tb, all_threads=True)
                tb.seek(0)
                stack = parse_traceback(tb.read().decode(errors="replace"), gui_ident)
                emit({"ev": "driver_msg", "kind": kind, "msg": s.strip()[:160], "ctx": keys,
                      "py": stack, "batch": i,
                      "live": os.path.exists(feed_flag) if feed_flag else None})
    threading.Thread(target=reader, name="ddb-stderr", daemon=True).start()


def _start_wait_sampler(tid, waits, key, period=0.002):  # pragma: no cover - needs /proc
    """FRAME1: every *period* s, read thread *tid*'s state; when it sleeps,
    count (open key, kernel wait function). A count over the samples taken
    is that wait's share of the wall clock. Each sample also charges the
    scheduler's own deltas since the last one (schedstat: time on CPU, time
    runnable but waiting for a CPU) to the open key, so a key's off-CPU time
    splits into sleeping and waiting for a CPU."""
    fs = os.open("/proc/self/task/%d/stat" % tid, os.O_RDONLY)
    fw = os.open("/proc/self/task/%d/wchan" % tid, os.O_RDONLY)
    try:
        fq = os.open("/proc/self/task/%d/schedstat" % tid, os.O_RDONLY)
    except OSError:
        fq = None
    last = [None]

    def loop():
        while True:
            time.sleep(period)
            try:
                state = os.pread(fs, 512, 0).decode().rsplit(")", 1)[1].split()[0]
                q = None
                if fq is not None:
                    ex, rd = (int(x) for x in os.pread(fq, 128, 0).split()[:2])
                    now = time.perf_counter_ns()
                    if last[0] is not None:
                        q = (now - last[0][0], ex - last[0][1], rd - last[0][2])
                    last[0] = (now, ex, rd)
                k = key()
                waits["n"] += 1
                if state in ("S", "D"):
                    w = os.pread(fw, 128, 0).decode().strip() or "?"
                    waits["c"]["%s|%s" % (k, w)] += 1
                if q is not None:
                    sq = waits.setdefault("sched", collections.defaultdict(lambda: [0, 0, 0]))[k]
                    sq[0] += q[0]
                    sq[1] += q[1]
                    sq[2] += q[2]
            except (OSError, IndexError, ValueError):
                pass
    threading.Thread(target=loop, name="ddb-waits", daemon=True).start()


def summarize_waits(records):
    """Time-weighted ms/s the GUI thread slept, by open key and kernel wait
    function, over the steady records of a DDB_WAITS run."""
    rates = [r for r in steady_records(records) if (r.get("attrib") or {}).get("waits") is not None]
    tot = sum(r["s"] for r in rates)
    acc = collections.defaultdict(float)
    for r in rates:
        for k, v in r["attrib"]["waits"].items():
            acc[k] += v * r["s"]
    out = []
    for k, v in sorted(acc.items(), key=lambda kv: -kv[1]):
        key, _, wchan = k.rpartition("|")
        out.append([key, wchan, round(v / tot, 1)])
    return out if tot else []


# --------------------------------------------------------------------------
# probe
# --------------------------------------------------------------------------
def cmd_probe(_a):  # pragma: no cover - needs a display; exercised on the benches
    import subprocess
    from PyQt6.QtCore import QEvent, QObject, QTimer, Qt
    from PyQt6.QtGui import QColor, QPalette, QSurfaceFormat, QWindow
    from PyQt6.QtWidgets import QApplication, QWidget

    env = os.environ.get
    OUT = os.environ["DDB_OUT"]
    PERIOD = float(env("DDB_PERIOD_S", "10"))
    MAIN_OUT = env("DDB_MAIN_OUTPUT", "")
    SECOND = env("DDB_SECOND", "")
    SECOND_OUT = env("DDB_SECOND_OUTPUT", "")
    SECOND_GEOM = env("DDB_SECOND_GEOM", "")
    CAP = float(env("DDB_SECOND_CAP_FPS", "0") or 0)
    SECOND_VIEW = env("DDB_SECOND_VIEW", "")
    SECOND_ONLY = [c for c in env("DDB_SECOND_ONLY", "").split(",") if c]
    MAIN_VIEW = env("DDB_MAIN_VIEW", "")
    MAIN_MOVE = tuple(c for c in env("DDB_MAIN_MOVE", "HSI").split(",") if c)
    GRAB_S = float(env("DDB_GRAB", "0") or 0)
    MAIN_CAP = float(env("DDB_MAIN_CAP_FPS", "0") or 0)
    SYNC_SVS = env("DDB_MAIN_SYNC_SVS", "") == "1"
    TIMING = env("DDB_TIMING", "1") != "0"
    FEED_FLAG = env("DDB_FEED_FLAG", "")
    FLAG_KEY = env("DDB_FLAG_KEY", "")
    MAIN_TITLE = env("DDB_MAIN_TITLE", "DDB-MAIN")
    ATTRIB = TIMING and env("DDB_ATTRIB", "") == "1"
    WAITS = ATTRIB and env("DDB_WAITS", "") == "1"

    if env("DDB_SWAP_INTERVAL", "") != "":
        fmt = QSurfaceFormat.defaultFormat()
        fmt.setSwapInterval(int(env("DDB_SWAP_INTERVAL")))
        QSurfaceFormat.setDefaultFormat(fmt)

    from pyefis import gui, main

    def emit(rec):
        rec["t"] = round(time.time(), 3)
        with open(OUT, "a") as f:
            f.write(json.dumps(rec) + "\n")

    if ATTRIB and ("perf" in env("V3D_DEBUG", "") or "perf" in env("INTEL_DEBUG", "")):
        _start_driver_reader(emit, threading.get_ident(), lambda: list(kstack), FEED_FLAG)

    def find_screen(name):
        for s in QApplication.screens():
            if s.name() == name:
                return s
        return None

    class _QA:
        """gui.Main sizes itself from primaryScreen(); point it at the main
        window's output without touching pyEfis."""
        def __getattr__(self, n):
            return getattr(QApplication, n)

        @staticmethod
        def primaryScreen():
            return find_screen(MAIN_OUT) or QApplication.primaryScreen()
    gui.QApplication = _QA()

    def place(w, name, geom=""):
        s = find_screen(name) if name else None
        if s is not None:
            w.setScreen(s)
        g = (s or QApplication.primaryScreen()).geometry()
        if geom:
            gw, gh = (int(x) for x in geom.lower().split("x"))
            w.setGeometry(g.x(), g.y(), gw, gh)
        else:
            w.setGeometry(g)
        return s.name() if s is not None else None

    _orig_sfs = gui.Main.showFullScreen
    _orig_show = gui.Main.show

    def _sfs(self):
        self.setWindowTitle(MAIN_TITLE)
        placed = place(self, MAIN_OUT) if MAIN_OUT else None
        g = self.geometry()
        emit({"ev": "main_placed", "output": placed or "primary", "fullscreen": True,
              "geom": [g.x(), g.y(), g.width(), g.height()]})
        _orig_sfs(self)

    def _show(self):
        self.setWindowTitle(MAIN_TITLE)
        if MAIN_OUT:
            s = find_screen(MAIN_OUT)
            if s is not None:
                self.setScreen(s)
                self.move(s.geometry().x(), s.geometry().y())
        # gui.initialize has just overwritten self.width/self.height with
        # ints on this path, so read the geometry instead.
        g = self.geometry()
        emit({"ev": "main_placed", "output": MAIN_OUT or "primary", "fullscreen": False,
              "geom": [g.x(), g.y(), g.width(), g.height()]})
        _orig_show(self)
    gui.Main.showFullScreen = _sfs
    gui.Main.show = _show

    # ---- per-object counters -------------------------------------------
    st = {"svs": 0, "ai_paint": 0, "map_paint": collections.Counter(),
          "frames": collections.Counter(), "frame_ns": collections.Counter(),
          "paint_ns": collections.Counter(), "swap_ns": collections.Counter(),
          "rhi": collections.Counter(),
          "paints": collections.defaultdict(collections.Counter),
          "metacall_ns": 0, "timer_ns": 0, "busy_ns": 0, "gaps": [],
          "excl": collections.Counter(),
          "inst": collections.defaultdict(collections.Counter),
          "paint_cls_ns": collections.defaultdict(collections.Counter), "svs_ns": 0,
          "first": {}, "touch": None, "flag": None}

    def win_name(obj):
        try:
            return obj.window().objectName() or type(obj.window()).__name__
        except Exception:
            return "?"

    from pyefis.instruments.ai import svs as _svs
    _orig_pf = _svs.SVSRenderer.paint_frame

    def _pf(self, painter, pose):
        st["svs"] += 1
        t0 = time.perf_counter_ns()
        try:
            return _orig_pf(self, painter, pose)
        finally:
            st["svs_ns"] += time.perf_counter_ns() - t0
    _svs.SVSRenderer.paint_frame = _pf

    from pyefis.instruments.ai import ai_widget as _aiw
    _orig_aipe = _aiw.AI.paintEvent

    def _aipe(self, ev):
        st["ai_paint"] += 1
        return _orig_aipe(self, ev)
    _aiw.AI.paintEvent = _aipe

    from pyefis.instruments import map as _map
    _orig_mpe = _map.MovingMap.paintEvent

    def _mpe(self, ev):
        st["map_paint"][win_name(self)] += 1
        return _orig_mpe(self, ev)
    _map.MovingMap.paintEvent = _mpe

    # ---- FRAME1 attribution state (DDB_ATTRIB=1) -------------------------
    # child/ccpu: nested wall/CPU inside each open event or section (the
    # bottom element is the "nothing open" base); kstack: the open keys,
    # innermost last, read by the driver-message reader thread.
    tt = time.thread_time_ns
    child = [0]
    ccpu = [0]
    kstack = []
    at = {"wall": collections.Counter(), "cpu": collections.Counter(),
          "n": collections.Counter(), "nodata": collections.Counter(),
          "data_seq": 0, "drains": 0, "inst_seq": {}, "probe_objs": set(),
          "compose": {}}

    def _section(name, fn, pre=None):
        """Charge *fn*'s exclusive time to *name*, and take it out of the
        event (or section) it runs inside. With *pre*, *name* is a function
        of what ``pre(*args)`` returned before the call, read after it."""
        def w(*a, **k):
            if not ATTRIB:
                return fn(*a, **k)
            child.append(0)
            ccpu.append(0)
            tok = pre(*a) if pre else None
            kstack.append(name if not pre else "map")
            c0 = tt()
            t0 = pn()
            try:
                return fn(*a, **k)
            finally:
                dt = pn() - t0
                dc = tt() - c0
                key = name(tok, *a) if pre else name
                at["wall"][key] += dt - child.pop()
                at["cpu"][key] += dc - ccpu.pop()
                at["n"][key] += 1
                kstack.pop()
                child[-1] += dt
                ccpu[-1] += dc
        return w

    if ATTRIB:
        _svs.SVSRenderer.paint_frame = _section("svs_draw", _svs.SVSRenderer.paint_frame)
        _orig_step = _aiw.AI._frame_step
        _aiw.AI._frame_step = _section("ai_frame_step", _orig_step)
        from pyefis import fix_coalesce as _fc
        _orig_drain = _fc.Coalescer.drain

        def _drain(self, clock=False):
            if self._pending:
                at["data_seq"] += 1
                at["drains"] += 1
            return _orig_drain(self, clock)
        _fc.Coalescer.drain = _section("fix_drain", _drain)

    if ATTRIB and env("DDB_MAP_LAYERS", "") == "1":
        # MAPPAINT2: the map's paint split by layer. Layers are built on the
        # first paint, so each instance is wrapped the first time the layer
        # image is asked for.
        from pyefis.instruments.map import nd as _mnd
        _MM = _map.MovingMap

        def _wrap_map_layers(m):
            for layer in m._layers:
                if getattr(layer, "_ddb_wrapped", False):
                    continue
                layer._ddb_wrapped = True
                layer.paint = _section("map:layer " + layer.id, layer.paint)
                layer.paint_off = _section("map:layer off " + layer.id, layer.paint_off)
                layer.paint_overlay = _section("map:overlay " + layer.id, layer.paint_overlay)

        _orig_pl = _MM._paint_layers

        def _pre_pl(self, p):
            _wrap_map_layers(self)
            return self.perf.layer_reuses

        _MM._paint_layers = _section(
            lambda reuses, self, p: "map:image " + (
                "reuse (blit)" if self.perf.layer_reuses != reuses else "redraw (fill, blit)"),
            _orig_pl, pre=_pre_pl)
        _mnd.paint = _section("map:nd", _mnd.paint)
        for _meth, _nm in (("_paint_zoom_rail", "rail"), ("_paint_layer_panel", "layer panel"),
                           ("_paint_pointer", "pointer"), ("_paint_perf_overlay", "perf chip")):
            setattr(_MM, _meth, _section("map:" + _nm, getattr(_MM, _meth)))

    patch = env("DDB_PATCH", "")
    if patch:
        exec(compile(open(patch).read(), patch, "exec"), {"__name__": "ddb_patch", "st": st})

    UR = QEvent.Type.UpdateRequest
    PAINT = QEvent.Type.Paint
    META = QEvent.Type.MetaCall
    TIMER = QEvent.Type.Timer
    cur_frame = [None]      # window name of the UpdateRequest in progress
    painted_in_frame = []   # widgets painted in the frame in progress
    pn = time.perf_counter_ns
    from PyQt6.QtWidgets import QAbstractScrollArea

    def _akey(obj, t):
        """FRAME1: the attribution key of one event (see DDB_ATTRIB)."""
        if t == PAINT and isinstance(obj, QWidget):
            par = QObject.parent(obj)  # gui.Main shadows parent()
            view = None
            if isinstance(par, QAbstractScrollArea) and par.viewport() is obj:
                view = type(par).__name__
            label = paint_label(type(obj).__name__, view, isinstance(obj, QAbstractScrollArea))
            seq = at["data_seq"]
            if at["inst_seq"].get(id(obj)) == seq:
                at["nodata"][label] += 1
            at["inst_seq"][id(obj)] = seq
            return "paint:" + label
        if t == UR and isinstance(obj, QWidget) and obj.isWindow():
            return "flush:" + (obj.objectName() or type(obj).__name__)
        if t == META:
            return "metacall:" + type(obj).__name__
        if t == TIMER:
            if id(obj) in at["probe_objs"]:
                return "probe"
            name = type(obj).__name__
            if name == "QTimer":
                name += "<" + type(QObject.parent(obj)).__name__
            return "timer:" + name
        return "event:" + t.name

    gui_ident = threading.get_ident()
    get_ident = threading.get_ident
    offthread = collections.Counter()

    class TimedApp(QApplication):
        def notify(self, obj, ev):
            if not TIMING:
                return super().notify(obj, ev)
            # notify() runs for events in every thread with an event loop
            # (Qt's Wayland and D-Bus threads among them). Only the GUI
            # thread's events are timed: the nesting stacks below are the GUI
            # thread's, and another thread's push or pop would land in them
            # (FRAME1 found a key stuck at the stack's bottom that way).
            if get_ident() != gui_ident:
                offthread[get_ident()] += 1
                return super().notify(obj, ev)
            t = ev.type()
            child.append(0)
            if ATTRIB:
                key = _akey(obj, t)
                ccpu.append(0)
                kstack.append(key)
                c0 = tt()
            t0 = pn()
            is_frame = t == UR and isinstance(obj, QWidget) and obj.isWindow()
            if is_frame:
                frame_ns = t0
                n = obj.objectName() or type(obj).__name__
                prev = cur_frame[0]
                cur_frame[0] = n
                del painted_in_frame[:]
            try:
                return super().notify(obj, ev)
            finally:
                dt = pn() - t0
                excl = dt - child.pop()
                if len(child) > 1:
                    child[-1] += dt
                else:
                    st["busy_ns"] += dt
                if ATTRIB:
                    dc = tt() - c0
                    at["wall"][key] += excl
                    at["cpu"][key] += dc - ccpu.pop()
                    at["n"][key] += 1
                    kstack.pop()
                    if len(ccpu) > 1:
                        ccpu[-1] += dc
                # Exclusive time (nested events subtracted) by event type,
                # and by receiver class for queued calls and timers, so the
                # categories add up to the busy time.
                if t == META or t == TIMER:
                    key = "%s:%s" % (t.name, type(obj).__name__)
                    if t == META:
                        st["metacall_ns"] += excl
                    else:
                        st["timer_ns"] += excl
                else:
                    key = t.name
                st["excl"][key] += excl
                if is_frame:
                    st["frames"][n] += 1
                    st["frame_ns"][n] += dt
                    cur_frame[0] = prev
                    tc = st["touch"]
                    if tc and tc["window"] == n and tc.get("done") is None:
                        if _touched(tc["widget"]):
                            tc["done"] = True
                            emit({"ev": "touch_frame", "window": n,
                                  "press_t": tc["t"], "frame_end_t": time.time(),
                                  "press_to_frame_ms": round((pn() - tc["ns"]) / 1e6, 1)})
                        elif (pn() - tc["ns"]) > 3e9:
                            tc["done"] = False
                            emit({"ev": "touch_timeout", "window": n})
                    fl = st["flag"]
                    if fl and fl.get("done") is None and painted_in_frame and frame_ns > fl["ns"]:
                        if _shows_airspeed():
                            fl["done"] = True
                            emit({"ev": "flag_frame", "window": n, "state": fl["state"],
                                  "recv_to_frame_ms": round((pn() - fl["ns"]) / 1e6, 1),
                                  "frames_before": fl["frames_before"], "live": fl["live"]})
                        elif (pn() - fl["ns"]) > 3e9:
                            fl["done"] = False
                            emit({"ev": "flag_timeout", "window": n, "state": fl["state"],
                                  "live": fl["live"]})
                        else:
                            fl["frames_before"] += 1
                elif t == PAINT and isinstance(obj, QWidget):
                    wn = cur_frame[0] or win_name(obj)
                    st["paint_ns"][wn] += dt
                    st["paints"][wn][type(obj).__name__] += 1
                    st["paint_cls_ns"][wn][type(obj).__name__] += dt
                    st["inst"][wn][(type(obj).__name__, id(obj))] += 1
                    painted_in_frame.append(obj)
                    if wn not in st["first"]:
                        st["first"][wn] = time.time()
                        emit({"ev": "first_paint", "window": wn})

    def _shows_airspeed():
        """Did the frame just flushed paint an airspeed instrument (or the
        viewport of one)?  QObject.parent: gui.Main shadows parent()."""
        for w in painted_in_frame:
            try:
                if (type(w).__name__.startswith("Airspeed")
                        or type(QObject.parent(w)).__name__.startswith("Airspeed")):
                    return True
            except Exception:  # a widget deleted mid-frame
                pass
        return False

    def _touched(target):
        """Did the frame just flushed paint the touched widget, a child of
        it or a parent of it?"""
        if target is None:
            return bool(painted_in_frame)
        try:
            return any(w is target or target.isAncestorOf(w) or w.isAncestorOf(target)
                       for w in painted_in_frame)
        except RuntimeError:  # a widget deleted mid-frame
            return False

    main.QApplication = TimedApp

    # ---- the GUI timer-gap probe (map/perf.py's 10 ms interval) --------
    from pyefis.instruments.map.perf import PROBE_INTERVAL_MS

    def tasks():
        out = {}
        for d in glob.glob("/proc/self/task/*"):
            try:
                tid = int(os.path.basename(d))
                comm = _read(d + "/comm") or "?"
                ticks = _proc_cpu_ticks_path(d + "/stat")
            except Exception:
                continue
            out[tid] = (comm, ticks)
        return out

    def _proc_cpu_ticks_path(p):
        f = _read(p).rsplit(")", 1)[1].split()
        return int(f[11]) + int(f[12])

    try:
        rev = subprocess.run(["git", "-C", os.path.dirname(os.path.abspath(main.__file__)),
                              "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                             timeout=5).stdout.strip()
    except Exception:
        rev = None

    _initialize = gui.initialize

    def _probed_initialize(*args, **kwargs):
        app = QApplication.instance()
        emit({"ev": "start", "platform": app.platformName(), "rev": rev,
              "pyefis_file": main.__file__, "qt": __import__("PyQt6.QtCore").QtCore.QT_VERSION_STR,
              "screens": [[s.name(), s.geometry().x(), s.geometry().y(), s.geometry().width(),
                           s.geometry().height(), round(s.refreshRate(), 2)] for s in app.screens()],
              "primary": app.primaryScreen().name() if app.primaryScreen() else None,
              "env": {k: v for k, v in os.environ.items() if k.startswith("DDB_")}})
        _initialize(*args, **kwargs)
        w2 = None
        if SECOND and SECOND_VIEW == "quick":
            s = next(x for x in gui.screens if x.name == SECOND)
            repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            if repo not in sys.path:
                sys.path.insert(0, repo)
            from tools.quick1 import second as _q1
            so = find_screen(SECOND_OUT) if SECOND_OUT else None
            g = (so or QApplication.primaryScreen()).geometry()
            if SECOND_GEOM:
                gw, gh = (int(x) for x in SECOND_GEOM.lower().split("x"))
            else:
                gw, gh = g.width(), g.height()
            qs = _q1.build(s.object, (gw, gh), title="DDB-SECOND", st=st,
                           section=_section if ATTRIB else None)
            v = qs.view
            if so is not None:
                v.setScreen(so)
            v.setGeometry(g.x(), g.y(), gw, gh)
            v.setFlag(Qt.WindowType.FramelessWindowHint, True)
            v.show() if SECOND_GEOM else v.showFullScreen()
            gui._ddb_second = qs
            gui._ddb_quick = qs
            try:
                api = v.rendererInterface().graphicsApi().name
            except Exception as e:
                api = repr(e)
            emit({"ev": "second_placed", "screen": SECOND, "output": so.name() if so else None,
                  "view": "quick", "graphics_api": api, "moved": [vw.name for vw in qs.views],
                  "missing": qs.missing, "render_loop": os.environ.get("QSG_RENDER_LOOP"),
                  "trigger": _q1.TRIGGER,
                  "geom": [v.x(), v.y(), v.width(), v.height()]})
        elif SECOND:
            s = next(x for x in gui.screens if x.name == SECOND)
            w2 = QWidget()
            w2.setObjectName("SECOND")
            w2.setWindowTitle("DDB-SECOND")
            pal = w2.palette()
            pal.setColor(QPalette.ColorRole.Window, QColor("black"))
            w2.setPalette(pal)
            w2.setAutoFillBackground(True)
            placed = place(w2, SECOND_OUT, SECOND_GEOM)
            s.object.setParent(w2)
            s.object.move(0, 0)
            s.object.resize(w2.width(), w2.height())
            s.object.show()
            if SECOND_ONLY:
                insts = list(getattr(s.object, "instruments", {}).values())
                for inst in insts:
                    if type(inst).__name__ not in SECOND_ONLY:
                        inst.hide()
                emit({"ev": "second_only", "kept": sorted({type(i).__name__ for i in insts
                                                           if i.isVisibleTo(s.object)})})
            if SECOND_GEOM:
                w2.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
                w2.show()
            else:
                w2.showFullScreen()
            gui._ddb_second = w2
            emit({"ev": "second_placed", "screen": SECOND, "output": placed,
                  "geom": [w2.x(), w2.y(), w2.width(), w2.height()]})
            if CAP > 0:
                _install_cap(w2, CAP)

        if FLAG_KEY:
            # FIXCOAL1: time each change of FLAG_KEY's fail flag from the FIX
            # client thread receiving it (a direct connection runs there) to
            # the first frame that repaints an airspeed instrument.
            import pyavtools.fix as _fix

            def _flag_changed(state):
                st["flag"] = {"ns": pn(), "state": bool(state), "done": None,
                              "frames_before": 0,
                              "live": os.path.exists(FEED_FLAG) if FEED_FLAG else None}
            _fix.db.get_item(FLAG_KEY).failChanged.connect(
                _flag_changed, Qt.ConnectionType.DirectConnection)
            emit({"ev": "flag_hooked", "key": FLAG_KEY})

        if MAIN_CAP > 0:
            mw = next(w for w in app.topLevelWidgets() if isinstance(w, gui.Main))
            _install_cap(mw, MAIN_CAP)
            emit({"ev": "main_capped", "fps": MAIN_CAP})
        if SYNC_SVS:
            mw = next(w for w in app.topLevelWidgets() if isinstance(w, gui.Main))
            _install_svs_sync(mw)
            emit({"ev": "main_synced_to_svs"})

        if MAIN_VIEW:
            # QUICK2: after the main window has been shown and laid out (the
            # HSI builds its scene on its first resize), before hook_gl.
            repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            if repo not in sys.path:
                sys.path.insert(0, repo)
            from tools.quick2 import main_view as _q2

            def _build_main_view():
                mw = next(w for w in app.topLevelWidgets() if isinstance(w, gui.Main))
                moved = _q2.build(mw, MAIN_VIEW, MAIN_MOVE, st=st,
                                  section=_section if ATTRIB else None)
                gui._ddb_main_quick = moved
                api = None
                for m in moved:
                    try:
                        if m.window is not None:
                            api = m.window.rendererInterface().graphicsApi().name
                        elif m.surface is not None:
                            api = m.surface.quickWindow().rendererInterface().graphicsApi().name
                    except Exception as e:
                        api = repr(e)
                emit({"ev": "main_view", "mode": MAIN_VIEW, "classes": list(MAIN_MOVE),
                      "moved": [[m.name, m.win, list(m.geom)] for m in moved],
                      "graphics_api": api, "render_loop": os.environ.get("QSG_RENDER_LOOP")})

                def _hook():
                    if not _q2.hook_all(moved):
                        QTimer.singleShot(100, _hook)
                _hook()
            QTimer.singleShot(4000, _build_main_view)

        if GRAB_S > 0:
            def _grab():
                mw = next(w for w in app.topLevelWidgets() if isinstance(w, gui.Main))
                d = os.path.dirname(os.path.abspath(OUT))
                ok_w = main.save_screenshot(mw, os.path.join(d, "grab-widget.png"))
                scr = mw.screen()
                g = mw.geometry()
                pix = scr.grabWindow(0, g.x() - scr.geometry().x(), g.y() - scr.geometry().y(),
                                     g.width(), g.height())
                ok_s = pix.save(os.path.join(d, "grab-screen.png"), "PNG")
                emit({"ev": "grab", "widget_ok": bool(ok_w), "screen_ok": bool(ok_s),
                      "screen_size": [pix.width(), pix.height()]})
            QTimer.singleShot(int(GRAB_S * 1000), _grab)

        # GL compose+swap timing per window, from every QOpenGLWidget.
        from PyQt6.QtOpenGLWidgets import QOpenGLWidget
        hooked = []
        compose_t = {}

        def hook_gl():
            for top in app.topLevelWidgets():
                for glw in top.findChildren(QOpenGLWidget):
                    if glw in hooked:
                        continue
                    hooked.append(glw)

                    # Every QOpenGLWidget in a window signals the same
                    # composition, so the first aboutToCompose opens it and
                    # the first frameSwapped closes it, once per window.
                    def about(glw=glw):
                        wn = win_name(glw)
                        if compose_t.get(wn) is None:
                            compose_t[wn] = pn()
                            if ATTRIB:
                                at["compose"][wn] = (tt(), child[-1], ccpu[-1], len(kstack))

                    def swapped(glw=glw):
                        wn = win_name(glw)
                        t0 = compose_t.get(wn)
                        if t0 is not None:
                            dw = pn() - t0
                            st["swap_ns"][wn] += dw
                            st["rhi"][wn] += 1
                            compose_t[wn] = None
                            a = at["compose"].pop(wn, None) if ATTRIB else None
                            if a is not None:
                                # Charge compose+swap to its own key and take
                                # it out of the flush it ran inside (less any
                                # events nested in it, already taken out).
                                dc = tt() - a[0]
                                key = "compose_swap:" + wn
                                if len(kstack) == a[3]:
                                    w_ex = dw - (child[-1] - a[1])
                                    c_ex = dc - (ccpu[-1] - a[2])
                                    at["wall"][key] += w_ex
                                    at["cpu"][key] += c_ex
                                    at["n"][key] += 1
                                    child[-1] += w_ex
                                    ccpu[-1] += c_ex
                                else:
                                    at["n"]["compose_unnested:" + wn] += 1
                    glw.aboutToCompose.connect(about)
                    glw.frameSwapped.connect(swapped)
            emit({"ev": "gl_hooked", "n": len(hooked),
                  "windows": sorted({win_name(g) for g in hooked})})

        QTimer.singleShot(8000, hook_gl)

        gap_state = {"last": None}

        def gap_tick():
            now = pn()
            if gap_state["last"] is not None:
                st["gaps"].append(round((now - gap_state["last"]) / 1e6, 2))
            gap_state["last"] = now
        gt = QTimer(app)
        gt.setTimerType(Qt.TimerType.PreciseTimer)
        gt.timeout.connect(gap_tick)
        gt.start(PROBE_INTERVAL_MS)

        hz = os.sysconf("SC_CLK_TCK")
        gui_tid = os.getpid()
        waits = {"c": collections.Counter(), "n": 0}
        if WAITS:
            _start_wait_sampler(gui_tid, waits, lambda: kstack[-1] if kstack else "(no event open)")
        snap = {"t": time.monotonic(), "tasks": tasks(), "gpu": drm_engine_ns(os.getpid()),
                "svs": 0, "ai": 0, "cpu": tt()}
        at["probe_objs"].add(id(gt))

        def flush():
            now = time.monotonic()
            dt = now - snap["t"]
            tk = tasks()
            gpu = drm_engine_ns(os.getpid())
            threads = collections.Counter()
            gui_cpu = 0.0
            proc = 0.0
            for tid, (comm, ticks) in tk.items():
                prev = snap["tasks"].get(tid)
                d = ticks - (prev[1] if prev else 0)
                pct = 100.0 * d / hz / dt
                proc += pct
                if tid == gui_tid:
                    gui_cpu = pct
                    threads["GUI"] += pct
                else:
                    threads[comm] += pct
            wins = {}
            for wn in set(st["frames"]) | set(st["paints"]):
                fr = st["frames"][wn]
                fms = st["frame_ns"][wn] / 1e6
                pms = st["paint_ns"][wn] / 1e6
                sms = st["swap_ns"][wn] / 1e6
                wins[wn] = {"fps": round(fr / dt, 2),
                            "frame_ms": round(fms / fr, 2) if fr else None,
                            "paint_ms": round(pms / fr, 2) if fr else None,
                            "compose_swap_ms": round(sms / fr, 2) if fr else None,
                            "flush_other_ms": round((fms - pms - sms) / fr, 2) if fr else None,
                            "rhi_frames": round(st["rhi"][wn] / dt, 2),
                            "paints_per_s": {k: round(v / dt, 2) for k, v in
                                             st["paints"][wn].most_common(30)},
                            # per widget instance: [instances, slowest, fastest]
                            # paints/s, for classes with several instances
                            "inst_rates": _inst_rates(st["inst"][wn], dt),
                            # wall ms per second inside each class's Paint
                            "paint_ms_per_s": {k: round(v / 1e6 / dt, 1) for k, v in
                                               st["paint_cls_ns"][wn].most_common(12)}}
            rec = {"ev": "rate", "s": round(dt, 2), "windows": wins,
                   "svs_fps": round(st["svs"] / dt, 2),
                   "svs_draw_ms_per_s": round(st["svs_ns"] / 1e6 / dt, 1), "ai_paint_fps": round(st["ai_paint"] / dt, 2),
                   "map_paint_fps": {k: round(v / dt, 2) for k, v in st["map_paint"].items()},
                   "gui_busy": round(st["busy_ns"] / 1e9 / dt, 3) if TIMING else None,
                   "metacall_ms_per_s": round(st["metacall_ns"] / 1e6 / dt, 1),
                   "timer_ms_per_s": round(st["timer_ns"] / 1e6 / dt, 1),
                   "excl_ms_per_s": {k: round(v / 1e6 / dt, 1) for k, v in st["excl"].most_common(14)},
                   "gui_cpu": round(gui_cpu, 1), "proc_cpu": round(proc, 1),
                   "threads": {k: round(v, 1) for k, v in threads.most_common(8)},
                   "gpu_render": round(100.0 * (gpu["render"] - snap["gpu"]["render"]) / 1e9 / dt, 1),
                   "gpu_all": round(100.0 * (gpu["all"] - snap["gpu"]["all"]) / 1e9 / dt, 1),
                   "gaps_ms": st["gaps"]}
            if FEED_FLAG:
                rec["feed_live"] = os.path.exists(FEED_FLAG)
            qs = getattr(gui, "_ddb_quick", None)
            if qs is not None:
                prev = snap.get("quick", (0, 0, 0, 0, 0))
                cur = (qs.swaps, qs.frames, qs.wakes, qs.started, qs.skipped)
                rec["quick"] = {"swaps_per_s": round((cur[0] - prev[0]) / dt, 2),
                                "fresh_frames_per_s": round((cur[1] - prev[1]) / dt, 2),
                                "wakes_per_s": round((cur[2] - prev[2]) / dt, 2),
                                "started_per_s": round((cur[3] - prev[3]) / dt, 2),
                                "skipped_per_s": round((cur[4] - prev[4]) / dt, 2)}
                for name in ("latency_ms", "wake_ms"):
                    xs = sorted(getattr(qs, name))
                    setattr(qs, name, [])
                    if xs:
                        rec["quick"][name] = [round(xs[len(xs) // 2], 1),
                                              round(xs[min(len(xs) - 1, int(len(xs) * 0.95))], 1),
                                              round(xs[-1], 1)]
                snap["quick"] = cur
            mq = getattr(gui, "_ddb_main_quick", None)
            if mq:
                prev = snap.get("main_quick", {})
                out = {}
                for m in mq:
                    cur = (m.syncs, m.changes, m.frames,
                           getattr(getattr(m, "forwarder", None), "forwarded", 0))
                    p = prev.get(id(m), (0, 0, 0, 0))
                    out[m.name] = {"syncs_per_s": round((cur[0] - p[0]) / dt, 2),
                                   "changes_per_s": round((cur[1] - p[1]) / dt, 2),
                                   "frames_per_s": round((cur[2] - p[2]) / dt, 2),
                                   "forwarded": cur[3]}
                    prev[id(m)] = cur
                rec["main_quick"] = out
                snap["main_quick"] = prev
            if ATTRIB:
                cpu_now = tt()
                per = lambda c, scale: {k: round(v / scale / dt, 3) for k, v in c.items()}
                rec["attrib"] = {"offthread_events": round(sum(offthread.values()) / dt, 1),
                                 # self-check: from the probe's own timer this
                                 # reads ["probe"]; anything else is a stack leak
                                 "stack_at_flush": list(kstack),
                                 "wall": per(at["wall"], 1e6), "cpu": per(at["cpu"], 1e6),
                                 "n": per(at["n"], 1.0), "nodata": per(at["nodata"], 1.0),
                                 "busy": round(st["busy_ns"] / 1e6 / dt, 2),
                                 "gui_cpu": round((cpu_now - snap["cpu"]) / 1e6 / dt, 2),
                                 "drains": round(at["drains"] / dt, 2)}
                for k in ("wall", "cpu", "n", "nodata"):
                    at[k] = collections.Counter()
                at["drains"] = 0
                offthread.clear()
                snap["cpu"] = cpu_now
                if WAITS:
                    c, n = waits["c"], waits["n"]
                    sq = waits.pop("sched", {})
                    waits["c"], waits["n"] = collections.Counter(), 0
                    rec["attrib"]["waits"] = {k: round(1000.0 * v / n, 2) for k, v in c.items()} if n else {}
                    rec["attrib"]["wait_samples"] = n
                    # per key: [wall, on CPU, waiting for a CPU] ms/s (schedstat)
                    rec["attrib"]["sched"] = {k: [round(x / 1e6 / dt, 2) for x in v] for k, v in sq.items()}
            emit(rec)
            for k in ("frames", "frame_ns", "paint_ns", "swap_ns", "rhi", "map_paint", "excl"):
                st[k] = collections.Counter()
            st["paints"] = collections.defaultdict(collections.Counter)
            st["inst"] = collections.defaultdict(collections.Counter)
            st["paint_cls_ns"] = collections.defaultdict(collections.Counter)
            st["svs_ns"] = 0
            st["svs"] = st["ai_paint"] = 0
            st["metacall_ns"] = st["timer_ns"] = st["busy_ns"] = 0
            st["gaps"] = []
            snap.update(t=now, tasks=tk, gpu=gpu)

        timer = QTimer(app)
        timer.timeout.connect(flush)
        timer.start(int(PERIOD * 1000))
        at["probe_objs"].add(id(timer))

        class _Press(QObject):
            def eventFilter(self, obj, ev):
                t = ev.type()
                if t in (QEvent.Type.TouchBegin, QEvent.Type.MouseButtonPress) and isinstance(obj, QWindow):
                    p = ev.points()[0] if ev.points() else None
                    pos = p.position() if p is not None else ev.position()
                    wname = obj.objectName().replace("Window", "") if obj.objectName() else "?"
                    top = next((w for w in app.topLevelWidgets() if w.windowHandle() is obj), None)
                    target = None
                    if top is not None:
                        target = top.childAt(int(pos.x()), int(pos.y())) or top
                        wname = top.objectName() or type(top).__name__
                    st["touch"] = {"t": time.time(), "ns": pn(), "window": wname, "widget": target}
                    emit({"ev": "press", "kind": t.name, "window": wname,
                          "target": type(target).__name__ if target is not None else None,
                          "local": [round(pos.x()), round(pos.y())]})
                return False
        pf = _Press(app)
        app.installEventFilter(pf)
        gui._ddb_probe = (timer, gt, pf)

    def _install_svs_sync(w):
        """Experiment: hold every main-window flush until the AI frame clock
        has redrawn the attitude (AI.redraw), then let one flush carry it
        and every other widget change made since."""
        from PyQt6.QtCore import QCoreApplication
        box = {"ready": False, "held": False}
        orig = _aiw.AI.redraw

        def redraw(self):
            r = orig(self)
            if self.window() is w:
                box["ready"] = True
                if box["held"]:
                    box["held"] = False
                    QCoreApplication.postEvent(w, QEvent(QEvent.Type.UpdateRequest))
            return r
        _aiw.AI.redraw = redraw

        class _Sync(QObject):
            def eventFilter(self, obj, ev):
                if obj is w and ev.type() == QEvent.Type.UpdateRequest:
                    if not box["ready"]:
                        box["held"] = True
                        return True
                    box["ready"] = False
                return False
        f = _Sync(w)
        w.installEventFilter(f)
        w._ddb_sync = f

    def _install_cap(w, fps):
        """Experiment: hold the window's repaints to *fps*. A swallowed
        UpdateRequest is re-posted when the interval has passed."""
        from PyQt6.QtCore import QCoreApplication
        min_ns = int(1e9 / fps)
        box = {"last": 0, "pending": False}

        class _Cap(QObject):
            def eventFilter(self, obj, ev):
                if obj is w and ev.type() == QEvent.Type.UpdateRequest:
                    now = pn()
                    wait = box["last"] + min_ns - now
                    if wait > 0:
                        if not box["pending"]:
                            box["pending"] = True

                            def fire():
                                box["pending"] = False
                                QCoreApplication.postEvent(w, QEvent(QEvent.Type.UpdateRequest))
                            QTimer.singleShot(max(1, wait // 1000000), fire)
                        return True
                    box["last"] = now
                return False
        c = _Cap(w)
        w.installEventFilter(c)
        w._ddb_cap = c

    gui.initialize = _probed_initialize
    argv = ["pyefis"]
    if env("DDB_CONFIG"):
        argv += ["--config-file", env("DDB_CONFIG")]
    sys.argv = argv
    main.main()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("probe")
    f = sub.add_parser("feed")
    f.add_argument("seconds", type=float)
    f.add_argument("--hz", type=float, default=20.0)
    f.add_argument("--host", default="127.0.0.1")
    f.add_argument("--port", type=int, default=3490)
    f.add_argument("--keys", choices=("all", "attitude", "parked"), default="all",
                   help="all: attitude, air data and engine; attitude: DSP3h's 13 keys; "
                        "parked: all, with attitude and position held still")
    f.add_argument("--origin", default="",
                   help="FRAME2: LAT,LON[,ALT] where the feed starts (default KSBA at 4500 ft)")
    f.add_argument("--flag-key", default="",
                   help="FIXCOAL1: toggle this key's fail flag every --flag-every seconds")
    f.add_argument("--flag-every", type=float, default=0.0)
    s = sub.add_parser("sample")
    s.add_argument("out")
    s.add_argument("seconds", type=float)
    s.add_argument("--procs", default="")
    s.add_argument("--server", default=None)
    s.add_argument("--flag", default=None)
    t = sub.add_parser("touch")
    t.add_argument("points", nargs="+")
    t.add_argument("--wait", type=float, default=4.0)
    t.add_argument("--gap", type=float, default=1.5)
    t.add_argument("--name", default="DDB virtual touch")
    m = sub.add_parser("membw")
    m.add_argument("seconds", type=float)
    m.add_argument("--threads", type=int, default=2)
    m.add_argument("--mb", type=float, default=64)
    za = sub.add_parser("attrib", help="FRAME1: per-key attribution and driver messages of runs")
    za.add_argument("dirs", nargs="+")
    za.add_argument("--json", default=None)
    g = sub.add_parser("gputrace", help="GPUSPLIT1: the V3D job timeline (root)")
    g.add_argument("out")
    g.add_argument("seconds", type=float)
    g.add_argument("--flag", default=None)
    gs = sub.add_parser("gpujobs", help="GPUSPLIT1: summarize a gputrace file")
    gs.add_argument("trace")
    z = sub.add_parser("summarize")
    z.add_argument("dirs", nargs="+")
    z.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    if a.cmd == "probe":
        cmd_probe(a)
    elif a.cmd == "feed":
        cmd_feed(a)
    elif a.cmd == "sample":
        cmd_sample(a)
    elif a.cmd == "touch":
        cmd_touch(a)
    elif a.cmd == "membw":
        cmd_membw(a)
    elif a.cmd == "gputrace":
        cmd_gputrace(a)
    elif a.cmd == "gpujobs":
        # The run's own summary (<trace>.json) records the measured window;
        # without it, the whole file is summarized.
        win = (None, None)
        if os.path.exists(a.trace + ".json"):
            with open(a.trace + ".json") as fh:
                win = tuple(json.load(fh).get("window_mono") or (None, None))
        with open(a.trace) as fh:
            print(json.dumps(summarize_gpu_jobs(parse_v3d_trace(fh), *win), indent=1))
    elif a.cmd == "attrib":
        out = {}
        for d in a.dirs:
            out[d] = {}
            for p in sorted(glob.glob(os.path.join(d, "probe*.jsonl"))):
                recs = load_jsonl(p)
                out[d][os.path.basename(p)] = {"attrib": summarize_attrib(recs),
                                               "driver": summarize_driver(recs),
                                               "waits": summarize_waits(recs)}
        txt = json.dumps(out, indent=1)
        if a.json:
            with open(a.json, "w") as fh:
                fh.write(txt)
        print(txt)
    elif a.cmd == "summarize":
        rows = summarize_dirs(a.dirs)
        if a.json:
            with open(a.json, "w") as fh:
                json.dump(rows, fh, indent=1)
        print(markdown_table(rows))


if __name__ == "__main__":
    main()
