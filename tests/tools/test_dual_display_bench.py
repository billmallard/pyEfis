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


MAIN_P = {"AI": 30.0, "QOpenGLWidget": 30.0, "Airspeed_Tape": 19.0, "Altimeter_Tape": 18.0,
          "HSI": 17.5, "NumericalDisplay": 55.0}
SIX_P = {"AI": 12.0, "Airspeed": 13.0, "Altimeter": 11.5, "HSI": 14.0, "VSI_Dial": 12.5,
         "Screen": 40.0, "QWidget": 80.0}


def _rate(s, live=True, svs=20.0, second_fps=None, map_second=None, gaps=(10.0,),
          main_p=None, second_p=None, **kw):
    wins = {"EFIS": {"fps": 30.0, "frame_ms": 12.0, "paint_ms": 6.0, "compose_swap_ms": 4.0,
                     "flush_other_ms": 2.0, "rhi_frames": 30.0, "paints_per_s": dict(main_p or MAIN_P)}}
    if second_fps is not None:
        wins["SECOND"] = {"fps": second_fps, "frame_ms": 8.0, "paint_ms": 7.0,
                          "compose_swap_ms": 0.0, "flush_other_ms": 1.0, "rhi_frames": 0.0,
                          "paints_per_s": dict(second_p or SIX_P)}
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


def test_main_air_data_is_the_slowest_tape_or_hsi():
    s = ddb.summarize_run([{"ev": "start"}, _rate(10), _rate(10), _rate(10)])
    # Not the window's frames (30) and not a readout that repaints per key.
    assert (s["main_air"], s["main_air_slowest"]) == (17.5, "HSI")


def test_second_display_rate_is_its_slowest_instrument_not_its_frames():
    recs = [{"ev": "start"}, _rate(10, second_fps=56.0, map_second=4.0),
            _rate(10, second_fps=56.0, map_second=4.0)]
    six = ddb.summarize_run(recs, "SIXPACK")
    # 56 window flushes a second, each a partial repaint; the altimeter, the
    # slowest attitude/air-data instrument, repaints 11.5 times.
    assert (six["second_metric"], six["second_slowest"]) == (11.5, "Altimeter")
    assert six["second_class"] == "attitude"
    mp = ddb.summarize_run(recs, "MOVING_MAP")
    # The map's own repaints in the second window, not the main window's map.
    assert mp["second_metric"] == 4.0 and mp["second_class"] == "map"


def test_engine_page_rate_is_its_slowest_changing_gauge_instance():
    eng = {"VerticalBar": 190.0, "ArcGauge": 103.0, "Screen": 15.5}
    recs = [{"ev": "start"}] + [_rate(10, second_fps=15.5, second_p=eng) for _ in range(3)]
    for r in recs[1:]:
        r["windows"]["SECOND"]["inst_rates"] = {"VerticalBar": [12, 14.5, 16.0], "ArcGauge": [8, 15.2, 15.5]}
    e = ddb.summarize_run(recs, "ENGINE")
    # 190 bar paints a second is twelve bars at about 15, not one at 190.
    assert (e["second_metric"], e["second_slowest"]) == (14.5, "VerticalBar")


def test_inst_rates_ignore_gauges_that_did_not_change():
    c = {("VerticalBar", 1): 150, ("VerticalBar", 2): 160, ("VerticalBar", 3): 5, ("ArcGauge", 4): 100}
    assert ddb._inst_rates(c, 10.0) == {"VerticalBar": [2, 15.0, 16.0], "ArcGauge": [1, 10.0, 10.0]}


def test_feed_driven_target_is_not_testable_below_the_target_rate():
    v = ddb.verdict(19.8, "attitude", ceiling=20.0)
    assert v["level"] == "floor (target not testable)"
    assert ddb.verdict(14.0, "attitude", ceiling=20.0)["level"] == "fail"
    assert ddb.verdict(26.0, "attitude", ceiling=50.0)["level"] == "target"


def test_judge_takes_the_worst_metric():
    run = {"main_attitude": 30.0, "main_air": 19.5, "gap_p95_ms": 90.0, "second_metric": 12.0}
    v = ddb.judge(run, feed_hz=20.0, second_content="SIXPACK")
    assert v["main_attitude"]["level"] == "target"
    assert v["main_air"]["level"] == "floor (target not testable)"
    assert v["second"]["level"] == "fail"
    assert v["overall"] == "fail"
    run["second_metric"] = 16.0
    assert ddb.judge(run, feed_hz=20.0, second_content="SIXPACK")["overall"] == "floor"
    # A map is not feed-driven: its target is testable at any feed rate.
    run["second_metric"] = 12.0
    assert ddb.judge(run, 20.0, "MOVING_MAP")["second"]["level"] == "target"


def _write_run(tmp_path, name, config, probes, content=None, feed_hz=20.0):
    d = tmp_path / name
    d.mkdir()
    (d / "meta.json").write_text(json.dumps({"config": config, "second_content": content,
                                             "processes": len(probes), "feed_hz": feed_hz}))
    for i, recs in enumerate(probes, 1):
        (d / ("probe%d.jsonl" % i)).write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    return str(d)


def test_summarize_dirs_judges_on_the_worst_repeat(tmp_path):
    good = dict(SIX_P, Altimeter=19.0, AI=19.0, VSI_Dial=19.0)
    a = _write_run(tmp_path, "a", "pi5-2win", [[{"ev": "start"}, _rate(10),
                                                _rate(10, svs=26.0, second_fps=40.0, second_p=good),
                                                _rate(10, svs=26.0, second_fps=40.0, second_p=good)]], "SIXPACK")
    b = _write_run(tmp_path, "b", "pi5-2win", [[{"ev": "start"}, _rate(10),
                                                _rate(10, svs=14.0, second_fps=40.0, second_p=good),
                                                _rate(10, svs=14.0, second_fps=40.0, second_p=good)]], "SIXPACK")
    rows = ddb.summarize_dirs([a, b])
    assert len(rows) == 1 and rows[0]["repeats"] == 2
    assert rows[0]["main_attitude"] == {"min": 14.0, "max": 26.0, "mean": 20.0, "n": 2}
    assert rows[0]["verdict"]["main_attitude"]["level"] == "fail"
    assert rows[0]["verdict"]["overall"] == "fail"
    assert "pi5-2win" in ddb.markdown_table(rows)


def test_summarize_dirs_two_processes_reads_the_second_process(tmp_path):
    main = [{"ev": "start"}, _rate(10), _rate(10, svs=24.0), _rate(10, svs=24.0)]
    six = dict(SIX_P, Altimeter=18.0, AI=18.5, VSI_Dial=19.0, Airspeed=19.0, HSI=19.0)
    # The second process's own main window ("EFIS") is the second display.
    second = [{"ev": "start"}, _rate(10, svs=0.0, main_p=six),
              _rate(10, svs=0.0, gaps=[120.0], main_p=six), _rate(10, svs=0.0, gaps=[120.0], main_p=six)]
    d = _write_run(tmp_path, "p2", "pi5-2proc", [main, second], "SIXPACK")
    row = ddb.summarize_dirs([d])[0]
    assert row["second_metric"]["mean"] == 18.0 and row["second_slowest"] == "Altimeter"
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


def test_parked_feed_holds_the_attitude_and_moves_the_readouts():
    a = ddb.parked_values(10.0)
    b = ddb.parked_values(10.05)
    assert set(a) == set(ddb.feed_values(10.0))
    for k in ddb.PARKED_KEYS:
        assert a[k] == b[k], k
    for k in ("IAS", "TACH1", "EGT11"):
        assert a[k] != b[k], k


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


def test_touch_latency_pairs_each_tap_with_its_press_and_frame():
    inj = [{"ev": "inject", "t": 100.0}, {"ev": "inject", "t": 102.0}, {"ev": "inject", "t": 104.0}]
    probe = [{"ev": "press", "kind": "TouchBegin", "t": 100.05},
             {"ev": "press", "kind": "MouseButtonPress", "t": 100.051},
             {"ev": "touch_frame", "press_t": 100.0501, "frame_end_t": 100.08},
             {"ev": "press", "kind": "TouchBegin", "t": 102.01},
             {"ev": "touch_frame", "press_t": 102.0102, "frame_end_t": 102.05}]
    got = ddb.touch_latency(inj, probe)
    assert got["touch_taps"] == 3 and got["touch_missed"] == 1   # the third tap never arrived
    assert got["touch_inject_to_press_ms"] == pytest.approx(30.0)   # median of 50 and 10
    assert got["touch_inject_to_frame_ms"] == pytest.approx(65.0)   # median of 80 and 50
    assert got["touch_inject_to_frame_max_ms"] == pytest.approx(80.0)


def test_flag_line_sets_and_clears_fail_and_leaves_the_value():
    assert ddb.flag_line("IAS", True) == "@fIAS;f;1\n"
    assert ddb.flag_line("IAS", False) == "@fIAS;f;0\n"


def test_flag_latency_reads_the_measured_changes_only():
    recs = [{"ev": "flag_frame", "recv_to_frame_ms": 900.0, "frames_before": 3, "live": False},
            {"ev": "flag_frame", "recv_to_frame_ms": 20.0, "frames_before": 0, "live": True},
            {"ev": "flag_frame", "recv_to_frame_ms": 30.0, "frames_before": 0, "live": True},
            {"ev": "flag_frame", "recv_to_frame_ms": 70.0, "frames_before": 1, "live": True},
            {"ev": "flag_timeout", "live": True}]
    got = ddb.flag_latency(recs)
    assert got["flag_changes"] == 4 and got["flag_missed"] == 1
    assert got["flag_to_frame_ms"] == pytest.approx(30.0)
    assert got["flag_to_frame_max_ms"] == pytest.approx(70.0)
    assert got["flag_frames_late"] == 1
    assert ddb.flag_latency([{"ev": "rate"}]) == {}


# ---- FRAME1 attribution (pyEfis#1077) ------------------------------------
def _attrib_rec(s, wall, cpu, n, busy, gui_cpu, svs=10.0, nodata=None):
    return {"ev": "rate", "s": s, "feed_live": True, "svs_fps": svs,
            "attrib": {"wall": wall, "cpu": cpu, "n": n, "nodata": nodata or {},
                       "busy": busy, "gui_cpu": gui_cpu, "drains": 10.0}}


def test_paint_is_charged_to_the_view_that_owns_the_viewport():
    assert ddb.paint_label("QOpenGLWidget", "AI") == "AI"
    assert ddb.paint_label("MovingMap") == "MovingMap"
    assert ddb.paint_label("HSI", frame=True) == "HSI/frame"


def test_driver_kind_reads_mesa_perf_lines_only():
    assert ddb.driver_kind("Blocking on resource BO for bo map\n") == "block:bo map"
    assert ddb.driver_kind("Flushing job with ... \n") == "flushing"
    assert ddb.driver_kind("qt.qpa.wayland: something") is None


def test_owner_of_each_key_family():
    assert ddb.owner_of("paint:HSI") == "ours"
    assert ddb.owner_of("svs_draw") == "ours"
    assert ddb.owner_of("map:layer fixes") == "ours"
    assert ddb.owner_of("flush:EFIS") == "Qt"
    assert ddb.owner_of("compose_swap:EFIS") == "Qt + driver"
    assert ddb.owner_of("probe") == "probe"


def test_summarize_attrib_partitions_busy_and_reports_the_remainder():
    recs = [{"ev": "rate", "s": 10.0}]  # start-up record, dropped
    for _ in range(3):
        recs.append(_attrib_rec(10.0, {"paint:HSI": 100.0, "flush:EFIS": 50.0},
                                {"paint:HSI": 80.0, "flush:EFIS": 10.0},
                                {"paint:HSI": 20.0, "flush:EFIS": 20.0, "compose_unnested:EFIS": 1.0},
                                busy=160.0, gui_cpu=100.0, nodata={"HSI": 4.0}))
    a = ddb.summarize_attrib(recs)
    assert a["seconds"] == 30.0
    k = a["keys"]["paint:HSI"]
    assert k["ms_per_s"] == 100.0 and k["blocked_ms_per_s"] == 20.0
    assert k["ms_per_call"] == 5.0 and k["owner"] == "ours"
    assert a["keys_ms_per_s"] == 150.0
    assert a["unexplained_busy_ms_per_s"] == 10.0     # never hidden
    assert a["cpu_outside_events_ms_per_s"] == 10.0   # 100 - (80 + 10)
    assert a["idle_ms_per_s"] == 840.0
    assert a["nodata_paints_per_s"] == {"HSI": 4.0}
    assert a["unnested_per_s"] == {"compose_unnested:EFIS": 1.0}
    assert a["records_with_stack_leak"] == 0


def test_summarize_attrib_counts_records_whose_stack_leaked():
    recs = [{"ev": "rate", "s": 10.0}]
    for stack in (["probe"], ["metacall:QGraphicsScene", "probe"]):
        recs.append(_attrib_rec(10.0, {"probe": 1.0}, {"probe": 1.0}, {"probe": 1.0}, busy=1.0, gui_cpu=1.0))
        recs[-1]["attrib"]["stack_at_flush"] = stack
    assert ddb.summarize_attrib(recs)["records_with_stack_leak"] == 1


def test_summarize_attrib_without_attribution_is_empty():
    assert ddb.summarize_attrib([{"ev": "rate", "s": 10.0}, {"ev": "rate", "s": 10.0}]) == {}


def test_summarize_driver_counts_by_innermost_key_and_frame():
    recs = [{"ev": "driver_msg", "kind": "block:bo map", "ctx": ["flush:EFIS", "paint:AI"],
             "py": ["hsi.py:10:paintEvent", "x.py:1:f"], "live": True}] * 3
    recs += [{"ev": "driver_msg", "kind": "block:bo map", "ctx": [], "py": [], "live": False}]
    d = ddb.summarize_driver(recs)
    assert d["messages"] == 4 and d["measured_window"] == 3
    assert d["by_key"][0] == ["block:bo map", "paint:AI", 3]
    assert d["by_site"][0] == ["block:bo map", "paint:AI", "hsi.py:10:paintEvent", 3]
    assert d["by_key"][1] == ["block:bo map", "(no event open)", 1]


def test_parse_traceback_reads_one_thread_innermost_first():
    dump = ("Thread 0x00007f0000000002 (most recent call first):\n"
            '  File "/x/other.py", line 5 in run\n\n'
            "Current thread 0x00007f0000000001 (most recent call first):\n"
            '  File "/t/dual_display_bench.py", line 900 in w\n'
            '  File "/s/hsi/__init__.py", line 1211 in paintEvent\n'
            '  File "/s/main.py", line 519 in main\n\n')
    assert ddb.parse_traceback(dump, 0x7f0000000001) == ["__init__.py:1211:paintEvent", "main.py:519:main"]
    assert ddb.parse_traceback(dump, 0x7f0000000002) == ["other.py:5:run"]
    assert ddb.parse_traceback(dump, 0x7f0000000003) == []


def test_faulthandler_dump_parses_for_this_thread(tmp_path):
    import faulthandler
    import threading
    with open(tmp_path / "tb", "w+") as f:
        faulthandler.dump_traceback(f, all_threads=True)
        f.seek(0)
        out = ddb.parse_traceback(f.read(), threading.get_ident(), skip_file="nothing-matches.py")
    assert out and out[0].endswith(":test_faulthandler_dump_parses_for_this_thread")


def test_summarize_waits_ranks_sleep_by_key_and_wait_function():
    recs = [{"ev": "rate", "s": 10.0}]
    for _ in range(2):
        recs.append(_attrib_rec(10.0, {}, {}, {}, busy=0.0, gui_cpu=0.0))
        recs[-1]["attrib"]["waits"] = {"flush:EFIS|futex_wait_queue": 120.0, "paint:AI|v3d_wait_bo_ioctl": 30.0}
    assert ddb.summarize_waits(recs) == [["flush:EFIS", "futex_wait_queue", 120.0],
                                         ["paint:AI", "v3d_wait_bo_ioctl", 30.0]]
    assert ddb.summarize_waits([{"ev": "rate", "s": 10.0}]) == []


# GPUSPLIT1 (pyEfis#1161): the V3D job timeline. Lines in the kernel's own
# ftrace format, as the Pi 5 prints them.
_V3D_TRACE = """\
# tracer: nop
          python-100  [000] ..... 10.000000: v3d_submit_cl_ioctl: dev=0, RCL 0x01221000..0x01221258
   kworker/u16:3-9  [003] ..... 10.001000: v3d_submit_cl: dev=0, BCL, seqno=7, 0x04de5000..0x04de53a8
          <idle>-0  [000] d.h1. 10.002000: v3d_bcl_irq: dev=0, seqno=7
   kworker/u16:3-9  [003] ..... 10.002000: v3d_submit_cl: dev=0, RCL, seqno=7, 0x01221000..0x01221258
           labwc-200  [001] ..... 10.003000: v3d_submit_cl_ioctl: dev=0, RCL 0x02000000..0x0200021f
   kworker/u16:0-8  [002] ..... 10.003500: v3d_submit_cl: dev=0, BCL, seqno=8, 0x05000000..0x0500009d
          <idle>-0  [000] d.h1. 10.004500: v3d_bcl_irq: dev=0, seqno=8
          <idle>-0  [000] d.h1. 10.012000: v3d_rcl_irq: dev=0, seqno=7
   kworker/u16:0-8  [002] ..... 10.012000: v3d_submit_cl: dev=0, RCL, seqno=8, 0x02000000..0x0200021f
          <idle>-0  [000] d.h1. 10.015000: v3d_rcl_irq: dev=0, seqno=8
"""


def test_v3d_trace_jobs_are_owned_by_their_submitter():
    jobs = ddb.parse_v3d_trace(_V3D_TRACE.splitlines())
    assert [(j["queue"], j["seqno"], j["comm"]) for j in jobs] == [
        ("bin", 7, "python"), ("render", 7, "python"), ("bin", 8, "labwc"), ("render", 8, "labwc")]
    r7 = jobs[1]
    assert r7["pid"] == 100 and r7["rcl"] == 0x258
    assert r7["t1"] - r7["t0"] == pytest.approx(0.010)


def test_v3d_busy_counts_overlapping_queues_once():
    # labwc's bin (10.0035-10.0045) runs while python's render (10.002-10.012)
    # does: the queues sum to 1+10+1+3 = 15 ms, the GPU is busy 13 ms.
    s = ddb.summarize_gpu_jobs(ddb.parse_v3d_trace(_V3D_TRACE.splitlines()), 10.0, 10.1)
    assert s["all"]["sum"] == pytest.approx(150.0)      # ms per s over 0.1 s
    assert s["all"]["union"] == pytest.approx(140.0)
    assert s["all"]["overlap"] == pytest.approx(10.0)
    py = s["procs"]["python-100"]
    assert py["render"] == pytest.approx(100.0) and py["bin"] == pytest.approx(10.0)
    assert py["kinds"] == [{"rcl": 0x258, "per_s": 10.0, "render_ms": 10.0, "render_p95_ms": 10.0,
                            "bin_ms": 1.0, "render_ms_per_s": 100.0}]


def test_v3d_busy_clips_jobs_to_the_window():
    s = ddb.summarize_gpu_jobs(ddb.parse_v3d_trace(_V3D_TRACE.splitlines()), 10.0, 10.007)
    # python's render is cut at 10.007 (5 of its 10 ms); labwc's render is outside.
    assert s["procs"]["python-100"]["render"] == pytest.approx(5.0 / 0.007, rel=1e-3)
    assert "render" not in s["procs"]["labwc-200"]
