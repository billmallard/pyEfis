#  SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for tools/dual_display_bench.py (DSP3j, pyEfis#984).

The probe itself needs a display and runs on the benches; what is pinned here
is everything that turns its records into a verdict: the pass line Bill
approved on 2026-12-24, which repeat a configuration is judged on, the exact
gap percentile, which window or widget counts as the second display's update
rate, and the feed (every value must move every tick, or a feed-driven gauge
would repaint less often than the feed rate)."""

import json
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "tools"))

import dual_display_bench as ddb  # noqa: E402


def test_pass_line_is_the_approved_one():
    assert ddb.PASS_LINE["attitude"]["floor"] == 15.0
    assert ddb.PASS_LINE["attitude"]["target"] == 25.0
    assert ddb.PASS_LINE["map"]["floor"] == 5.0
    assert ddb.PASS_LINE["map"]["target"] == 10.0
    assert ddb.PASS_LINE["gap_p95"]["floor"] == 250.0
    assert ddb.PASS_LINE["gap_p95"]["target"] == 100.0


@pytest.mark.parametrize("value,level", [(14.99, "fail"), (15.0, "floor"), (24.9, "floor"),
                                         (25.0, "target"), (40.0, "target")])
def test_verdict_attitude_levels(value, level):
    assert ddb.verdict(value, "attitude")["level"] == level


@pytest.mark.parametrize("value,level", [(251.0, "fail"), (250.0, "floor"), (100.1, "floor"),
                                         (100.0, "target"), (12.0, "target")])
def test_verdict_gap_is_lower_is_better(value, level):
    assert ddb.verdict(value, "gap_p95")["level"] == level


def test_verdict_margin_is_over_the_floor():
    assert ddb.verdict(30.0, "attitude")["margin"] == 2.0
    assert ddb.verdict(125.0, "gap_p95")["margin"] == 2.0
    assert ddb.verdict(None, "map") == {"level": "no data", "margin": None}


def test_engine_page_is_judged_under_the_attitude_line():
    # An engine page used to set power falls under the 15 Hz class.
    assert ddb.CONTENT_CLASS["ENGINE"] == "attitude"
    assert ddb.CONTENT_CLASS["MOVING_MAP"] == "map"


def test_percentile_matches_linear_interpolation():
    vals = list(range(1, 101))
    assert ddb.percentile(vals, 95) == pytest.approx(95.05)
    assert ddb.percentile([7.0], 95) == 7.0
    assert ddb.percentile([], 95) is None


def _rate(s, live=True, svs=20.0, second_fps=None, map_second=None, gaps=(10.0,), **kw):
    wins = {"EFIS": {"fps": 30.0, "frame_ms": 12.0, "paint_ms": 6.0, "compose_swap_ms": 4.0,
                     "flush_other_ms": 2.0, "rhi_frames": 30.0}}
    if second_fps is not None:
        wins["SECOND"] = {"fps": second_fps, "frame_ms": 8.0, "paint_ms": 7.0,
                          "compose_swap_ms": 0.0, "flush_other_ms": 1.0, "rhi_frames": 0.0}
    r = {"ev": "rate", "s": s, "feed_live": live, "windows": wins, "svs_fps": svs,
         "ai_paint_fps": svs, "map_paint_fps": {}, "gaps_ms": list(gaps), "gui_busy": 0.5,
         "gui_cpu": 50.0, "proc_cpu": 80.0, "gpu_render": 30.0, "gpu_all": 31.0,
         "metacall_ms_per_s": 100.0, "timer_ms_per_s": 50.0, "threads": {"GUI": 50.0}}
    if map_second is not None:
        r["map_paint_fps"] = {"SECOND": map_second, "EFIS": 9.0}
    r.update(kw)
    return r


def test_steady_records_drop_startup_feed_off_and_short_tail():
    recs = [{"ev": "start", "platform": "xcb", "rev": "abc"},
            _rate(10, svs=1.0),                    # start-up: always dropped
            _rate(10, live=False, svs=2.0),        # feed not yet live
            _rate(10, svs=20.0), _rate(10, svs=22.0),
            _rate(2, svs=3.0)]                     # the probe stopping
    got = ddb.steady_records(recs)
    assert [r["svs_fps"] for r in got] == [20.0, 22.0]


def test_summarize_run_time_weights_and_keeps_every_gap():
    recs = [{"ev": "start", "platform": "wayland", "rev": "abc"}, _rate(10),
            _rate(10, svs=10.0, gaps=[10.0] * 91 + [300.0] * 9),
            _rate(30, svs=30.0, gaps=[10.0] * 100)]
    s = ddb.summarize_run(recs)
    assert s["svs_fps"] == 25.0                  # (10*10 + 30*30) / 40
    assert s["main_attitude"] == 25.0
    assert s["gap_p95_ms"] == pytest.approx(10.0)  # 9 of 200 gaps are long: p95 is short
    assert s["gap_max_ms"] == 300.0
    assert s["platform"] == "wayland"


def test_second_display_metric_follows_its_content():
    recs = [{"ev": "start"}, _rate(10, second_fps=7.0, map_second=4.0),
            _rate(10, second_fps=7.0, map_second=4.0)]
    six = ddb.summarize_run(recs, "SIXPACK")
    assert six["second_metric"] == 7.0 and six["second_class"] == "attitude"
    mp = ddb.summarize_run(recs, "MOVING_MAP")
    # The map's own repaints, not the window's frames, and not the main
    # window's map.
    assert mp["second_metric"] == 4.0 and mp["second_class"] == "map"


def test_judge_takes_the_worst_metric():
    run = {"main_attitude": 30.0, "gap_p95_ms": 90.0, "second_metric": 12.0,
           "second_class": "attitude", "windows": {"SECOND": {}}}
    v = ddb.judge(run)
    assert v["main_attitude"]["level"] == "target"
    assert v["second"]["level"] == "fail"
    assert v["overall"] == "fail"
    run["second_metric"] = 16.0
    assert ddb.judge(run)["overall"] == "floor"


def _write_run(tmp_path, name, config, probes, content=None, processes=1):
    d = tmp_path / name
    d.mkdir()
    (d / "meta.json").write_text(json.dumps({"config": config, "second_content": content,
                                             "processes": processes}))
    for i, recs in enumerate(probes, 1):
        (d / ("probe%d.jsonl" % i)).write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    return str(d)


def test_summarize_dirs_judges_on_the_worst_repeat(tmp_path):
    a = _write_run(tmp_path, "a", "pi5-2win", [[{"ev": "start"}, _rate(10), _rate(10, svs=26.0, second_fps=26.0),
                                                _rate(10, svs=26.0, second_fps=26.0)]], "SIXPACK")
    b = _write_run(tmp_path, "b", "pi5-2win", [[{"ev": "start"}, _rate(10), _rate(10, svs=14.0, second_fps=26.0),
                                                _rate(10, svs=14.0, second_fps=26.0)]], "SIXPACK")
    rows = ddb.summarize_dirs([a, b])
    assert len(rows) == 1 and rows[0]["repeats"] == 2
    assert rows[0]["main_attitude"] == {"min": 14.0, "max": 26.0, "mean": 20.0, "n": 2}
    assert rows[0]["verdict"]["overall"] == "fail"
    assert "pi5-2win" in ddb.markdown_table(rows)


def test_summarize_dirs_two_processes_reads_the_second_process(tmp_path):
    main = [{"ev": "start"}, _rate(10), _rate(10, svs=24.0), _rate(10, svs=24.0)]
    second = [{"ev": "start"}, _rate(10, svs=0.0), _rate(10, svs=0.0, gaps=[120.0]),
              _rate(10, svs=0.0, gaps=[120.0])]
    for r in second[1:]:
        r["windows"]["EFIS"]["fps"] = 18.0
    d = _write_run(tmp_path, "p2", "pi5-2proc", [main, second], "SIXPACK", processes=2)
    row = ddb.summarize_dirs([d])[0]
    assert row["second"]["mean"] == 18.0
    # The gap that counts is the worse of the two processes' GUI threads.
    assert row["gap_p95_ms"]["max"] == 120.0
    assert row["verdict"]["overall"] == "floor"


def test_feed_moves_every_value_every_tick():
    a = ddb.feed_values(10.0)
    b = ddb.feed_values(10.05)
    fixed = {"TALT", "GS", "GPS_FIX_TYPE", "FUELQ3"}
    for k in a:
        if k not in fixed:
            assert a[k] != b[k], k
    for k in ("PITCH", "ROLL", "HEAD", "IAS", "ALT", "TACH1", "EGT11", "CHT14"):
        assert k in a


def test_feed_lines_are_netfix_writes():
    lines = ddb.feed_lines({"PITCH": 1.5, "GPS_FIX_TYPE": 3}).splitlines()
    assert lines == ["@wPITCH;1.500000", "@wGPS_FIX_TYPE;3"]


def test_drm_engine_ns_dedupes_clients(tmp_path, monkeypatch):
    fd = {"/p/fdinfo/5": "drm-client-id:\t7\ndrm-engine-render:\t1000 ns\ndrm-engine-bin:\t500 ns\n",
          "/p/fdinfo/6": "drm-client-id:\t7\ndrm-engine-render:\t1000 ns\n",   # same client
          "/p/fdinfo/9": "drm-client-id:\t8\ndrm-engine-render:\t250 ns\n",
          "/p/fdinfo/3": "pos:\t0\nflags:\t02\n"}                               # not DRM
    monkeypatch.setattr(ddb.glob, "glob", lambda pat: list(fd))
    monkeypatch.setattr(ddb, "_read", lambda p, default=None: fd.get(p, default))
    assert ddb.drm_engine_ns(1) == {"render": 1250, "all": 1750}
