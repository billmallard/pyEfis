#!/usr/bin/env python3
"""DSP3j (AER-8845): the report's tables from each bench's summary JSON
(``tools/dual_display_bench.py summarize --json``).

    python3 docs/perf/dsp3j/make_tables.py summary-pi5.json summary-beelink.json > tables.md
"""
import json
import sys

BASE = "2win-six-1920x1080"


def fmt(sp, n=1):
    if not sp:
        return "-"
    if sp["n"] == 1 or sp["min"] == sp["max"]:
        return "%.*f" % (n, sp["mean"])
    return "%.*f-%.*f" % (n, sp["min"], n, sp["max"])


def lv(v):
    return {"target": "target", "floor": "floor", "fail": "**fail**", "no data": "no data",
            "floor (target not testable)": "floor*"}.get(v["level"], v["level"])


def load(paths):
    out = {}
    for p in paths:
        rows = json.load(open(p))
        for r in rows:
            bench, _, label = r["config"].partition("-")
            out.setdefault(bench, {})[label] = r
    return out


def full_table(bench, rows):
    print("\n#### %s: every configuration (min-max over repeats)\n" % bench)
    print("| Config | Runs | SVS /s | Main air data /s (slowest) | 2nd display /s (slowest) "
          "| Gap p95 ms | GUI busy | GUI CPU % | Process CPU % | GPU % | Main window flushes/s "
          "| Main flush ms: paint / swap / other | Verdict (att / air / 2nd / gap) |")
    print("|" + "---|" * 13)
    for label, r in rows.items():
        w = r["windows"].get("EFIS", {})
        v = r["verdict"]
        vs = " / ".join(lv(v[k]) if k in v else "-" for k in ("main_attitude", "main_air", "second", "gap_p95"))
        sec = fmt(r.get("second_metric"))
        if sec != "-" and r.get("second_slowest"):
            sec += " (%s)" % r["second_slowest"]
        print("| %s | %d | %s | %s (%s) | %s | %s | %s | %s | %s | %s | %s | %s / %s / %s | %s |" % (
            label, r["repeats"], fmt(r["main_attitude"]), fmt(r["main_air"]), r.get("main_air_slowest") or "-",
            sec, fmt(r["gap_p95_ms"], 0), fmt(r["gui_busy"], 2), fmt(r["gui_cpu"], 0),
            fmt(r["proc_cpu"], 0), fmt(r["gpu_all"], 0), fmt(w.get("fps")),
            fmt(w.get("paint_ms")), fmt(w.get("compose_swap_ms")), fmt(w.get("flush_other_ms")), vs))


def sweep_table(data):
    print("\n#### Second-display size (main 1920x1200, six-pack on the second display)\n")
    benches = list(data)
    print("| Second display | " + " | ".join("%s SVS /s | %s 2nd /s | %s gap p95" % (b, b, b) for b in benches) + " |")
    print("|---|" + "---|---|---|" * len(benches))
    for size in ("none", "1920x1080", "1280x720", "1024x600", "800x480", "480x480"):
        label = "1win-1920x1200" if size == "none" else "2win-six-" + size
        cells = []
        for b in benches:
            r = data[b].get(label)
            if not r:
                cells += ["-", "-", "-"]
                continue
            cells += [fmt(r["main_attitude"]), fmt(r.get("second_metric")), fmt(r["gap_p95_ms"], 0)]
        print("| %s | %s |" % (size, " | ".join(cells)))


def experiments_table(data):
    print("\n#### Throwaway changes against the two-window baseline (%s)\n" % BASE)
    labels = [("x-capmain30", "main window flushes capped at 30/s"),
              ("y-capmain15", "main window flushes capped at 15/s"),
              ("y-syncsvs", "one main-window flush per SVS frame"),
              ("x-cap2nd15", "second window capped at 15/s"),
              ("x-capboth", "main capped 30 + second capped 15"),
              ("y-syncsvs-cap2nd15", "one flush per SVS frame + second capped 15"),
              ("y-2proc-six-1920x1080", "second display as its own process"),
              ("y-feedatt-six-1920x1080", "DSP3h's 13-key feed (no engine keys)"),
              ("y-feedatt-2proc-six-1920x1080", "13-key feed + second display as its own process"),
              ("x-novsync", "swap interval 0 (no vsync), diagnostic"),
              ("x-membw2", "2 threads of memory-copy load, diagnostic"),
              ("x-timingoff", "probe timing off, overhead control"),
              ("x-feed50", "50 Hz feed instead of 20, capacity")]
    for b, rows in data.items():
        base = rows.get(BASE)
        if not base:
            continue
        print("\n%s (baseline SVS %s, 2nd %s, gap p95 %s ms)\n" % (
            b, fmt(base["main_attitude"]), fmt(base.get("second_metric")), fmt(base["gap_p95_ms"], 0)))
        print("| Change | SVS /s | Δ SVS | 2nd /s | Δ 2nd | Main air /s | Gap p95 ms | GUI busy | Verdict |")
        print("|---|---|---|---|---|---|---|---|---|")
        for label, what in labels:
            r = rows.get(label)
            if not r:
                continue

            def d(k):
                a, c = (base.get(k) or {}).get("mean"), (r.get(k) or {}).get("mean")
                return "-" if a is None or c is None else "%+.1f" % (c - a)
            print("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                what, fmt(r["main_attitude"]), d("main_attitude"), fmt(r.get("second_metric")),
                d("second_metric"), fmt(r["main_air"]), fmt(r["gap_p95_ms"], 0), fmt(r["gui_busy"], 2),
                r["verdict"]["overall"]))


def main():
    data = load(sys.argv[1:])
    sweep_table(data)
    experiments_table(data)
    for b, rows in data.items():
        # x-2proc on the Pi is invalid: both processes' windows carried the
        # same title, so the labwc rule stacked them on one output and the
        # hidden one was throttled. y-2proc is the corrected run.
        if b == "pi5":
            rows = {k: v for k, v in rows.items() if k != "x-2proc-six-1920x1080"}
        full_table(b, rows)


if __name__ == "__main__":
    main()
