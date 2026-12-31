#  SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for tools/frame2.py (FRAME2, pyEfis#1078).

What is pinned here is the rule Bill set for the baseline on 2026-12-28: it
records cost and is not a ratchet. A worse figure that a merged PR declared
moves it and names the PR; a worse figure nobody declared holds it and drafts
an issue naming the commit range; a better figure moves it and names who
earned it. Also: the threshold comes from the measured repeat spread, a pin
change is never judged as a code change, and the scene set is what the
README says it is."""

import json
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "tools"))

import dual_display_bench as ddb  # noqa: E402
import frame2  # noqa: E402

PINS = {"config_sha256": "c" * 64, "packs": {"terrain-us-west": "t" * 64}, "src_tree": "s" * 40,
        "feed_sha256": "f" * 64}


def entry(rev, svs=(15.0, 15.2), air=(15.0, 15.2), gap=(95.0, 94.0), scene="pfd-apt", bench="pi5",
          accepted=None, pins=None, second=(None, None)):
    reps = [{"dir": "r%d" % i, "main_attitude": svs[i], "main_air": air[i], "second": second[i],
             "gap_p95_ms": gap[i], "gui_busy": 0.98, "gui_cpu": 67.0, "on_cpu_share": 0.68,
             "driver_blocks": 190, "temp_c_max": 76.0, "throttled_any": 0.0} for i in range(2)]
    e = {"kind": "frame2-entry", "schema": 1, "scene": scene, "bench": bench, "rev": rev,
         "date": "2026-12-29", "runs_ok": True, "repeats": reps, "worst": frame2.worst(reps),
         "pins": dict(pins or PINS)}
    if accepted is not None:
        e["accepted"] = accepted
    return e


def pr(number, body="", title="a change"):
    return {"number": number, "title": title, "body": body}


# -- the scene set ----------------------------------------------------------
def test_scene_set_is_the_six_frame1_chose():
    assert list(frame2.SCENES) == ["pfd-apt", "pfd-noapt", "pfd-six", "pfd-map", "pfd-engine", "pfd-50hz"]
    assert frame2.SCENES["pfd-50hz"]["feed_hz"] == 50
    assert {s["second"][0] for s in frame2.SCENES.values() if s["second"]} == {"SIXPACK", "MOVING_MAP", "ENGINE"}


def test_no_airport_origin_parses_and_moves_the_feed():
    lat, lon, alt = ddb.parse_origin(frame2.NO_AIRPORT_ORIGIN)
    v = ddb.feed_values(0.0, (lat, lon, alt))
    assert (v["LAT"], v["LONG"], v["TALT"]) == (lat, lon, alt)
    # The default route is unchanged, so earlier records reproduce.
    assert ddb.feed_values(0.0)["LAT"] == pytest.approx(34.392858)
    assert ddb.feed_values(0.0)["TALT"] == 4500


def test_matrix_interleaves_repeats_and_sets_each_scene():
    lines = frame2.matrix_lines("pi5", "/cfg", repeats=2)
    assert len(lines) == 12
    assert [ln.split("|")[0] for ln in lines[:2]] == ["pfd-apt-r1", "pfd-noapt-r1"]
    assert lines[6].startswith("pfd-apt-r2|")
    six = next(ln for ln in lines if ln.startswith("pfd-six-r1"))
    assert "CONTENT=SIXPACK" in six and "DDB_SECOND=SIXPACK" in six and "DDB_SECOND_GEOM=1920x1080" in six
    assert "V3D_DEBUG=perf" in six and "DDB_MAIN_OUTPUT=HDMI-A-2" in six
    assert "FEED_ORIGIN=%s" % frame2.NO_AIRPORT_ORIGIN in next(ln for ln in lines if ln.startswith("pfd-noapt"))
    assert "FEED_HZ=50" in next(ln for ln in lines if ln.startswith("pfd-50hz"))
    bl = frame2.matrix_lines("beelink", "/cfg")
    assert all("INTEL_DEBUG=perf" in ln and "DDB_MAIN_OUTPUT=HDMI-2" in ln for ln in bl)


# -- pins -------------------------------------------------------------------
def test_feed_fingerprint_changes_with_origin_and_rate_only():
    a = frame2.feed_sha256(20, seconds=2)
    assert a == frame2.feed_sha256(20, seconds=2)
    assert a != frame2.feed_sha256(50, seconds=2)
    assert a != frame2.feed_sha256(20, origin=frame2.NO_AIRPORT_ORIGIN, seconds=2)


def test_pack_pins_leave_out_the_nightly_gnss_pack():
    inst = {"packs": {"gnss-global": {"sha256": "g"}, "terrain-us-west": {"sha256": "t"}}}
    assert frame2.pack_pins(inst) == {"terrain-us-west": "t"}


def test_tree_hash_sees_content_and_names(tmp_path):
    (tmp_path / "a").write_text("x")
    h1 = frame2.tree_sha256(tmp_path)
    (tmp_path / "a").write_text("y")
    h2 = frame2.tree_sha256(tmp_path)
    (tmp_path / "a").rename(tmp_path / "b")
    assert len({h1, h2, frame2.tree_sha256(tmp_path)}) == 3


# -- worst repeat -----------------------------------------------------------
def test_worst_is_the_min_rate_and_the_max_gap():
    w = entry("a", svs=(15.6, 15.3), gap=(94.0, 97.0))["worst"]
    assert w["main_attitude"] == 15.3 and w["gap_p95_ms"] == 97.0
    assert w["second"] is None


# -- threshold --------------------------------------------------------------
def test_threshold_is_twice_the_largest_measured_relative_spread():
    led = [entry("a", svs=(15.0, 15.3)), entry("b", svs=(10.0, 10.0), scene="pfd-six")]
    thr, sp, n = frame2.threshold(led, "pi5", "main_attitude")
    assert n == 2
    assert sp == pytest.approx(0.3 / 15.15)
    assert thr == pytest.approx(2 * 0.3 / 15.15)
    assert frame2.threshold(led, "beelink", "main_attitude") == (None, None, 0)


def test_threshold_has_a_resolution_floor():
    thr, sp, _ = frame2.threshold([entry("a", svs=(15.0, 15.0))], "pi5", "main_attitude")
    assert sp == 0 and thr == frame2.THRESHOLD_MIN_REL


# -- declarations -----------------------------------------------------------
def test_declaration_lines_parse():
    body = ("Fixes #9\n\nPerf-cost: pfd-map pi5 second -1.5 -- the map draws airspace\n"
            "perf-cost: all both gap +12 -- one more timer\nPerf-cost: nonsense\n")
    d = frame2.parse_declarations(body, 42)
    assert d == [{"pr": 42, "scene": "pfd-map", "bench": "pi5", "metric": "second", "change": -1.5,
                  "why": "the map draws airspace"},
                 {"pr": 42, "scene": "all", "bench": "both", "metric": "gap_p95_ms", "change": 12.0,
                  "why": "one more timer"}]


def test_declared_change_sums_matching_scene_and_bench():
    d = (frame2.parse_declarations("Perf-cost: pfd-apt pi5 main_attitude -0.5", 1)
         + frame2.parse_declarations("Perf-cost: all both main_attitude -0.4", 2)
         + frame2.parse_declarations("Perf-cost: pfd-six pi5 main_attitude -9", 3))
    total, prs = frame2.declared_change(d, "pfd-apt", "pi5", "main_attitude")
    assert total == pytest.approx(-0.9) and prs == [1, 2]


def test_merge_subjects_name_their_prs():
    assert frame2.MERGE_RE.search("Merge pull request #1104 from billmallard/x").group(1) == "1104"
    assert frame2.MERGE_RE.search("svs: faster labels (#1110)").group(2) == "1110"


# -- the judge: Bill's three cases, and the edges ---------------------------
def _judge(base, new, prs=()):
    led = [base]
    return frame2.judge_entry(new, frame2.baselines(led).get((new["scene"], new["bench"])), led, list(prs))


def test_first_entry_is_the_baseline():
    v, e = frame2.judge_entry(entry("a"), None, [], [])
    assert v["status"] == "first baseline" and e["accepted"] is True


def test_within_threshold_is_unchanged_and_accepted():
    v, e = _judge(entry("a", accepted=True), entry("b", svs=(15.1, 15.25)))
    assert v["status"] == "unchanged" and e["accepted"]
    assert v["metrics"]["main_attitude"]["call"] == "unchanged"


def test_worse_and_declared_moves_the_baseline_and_names_the_pr():
    base = entry("a", accepted=True)                 # SVS worst 15.0, spread 0.2
    new = entry("b", svs=(13.6, 13.7), air=(13.6, 13.7))
    body = ("Perf-cost: pfd-apt pi5 main_attitude -1.5 -- terrain shading costs a pass\n"
            "Perf-cost: pfd-apt pi5 main_air -1.5 -- the same pass")
    v, e = _judge(base, new, [pr(1200, body)])
    assert v["metrics"]["main_attitude"]["call"] == "worse, declared"
    assert v["metrics"]["main_attitude"]["declared"]["prs"] == [1200]
    assert v["status"].startswith("baseline moved") and e["accepted"] and not v["issues"]
    assert "1200" in e["basis"]
    # The next week compares with the moved baseline.
    assert frame2.baselines([base, e])[("pfd-apt", "pi5")]["rev"] == "b"


def test_worse_and_undeclared_holds_the_baseline_and_drafts_an_issue():
    base = entry("a" * 40, accepted=True)
    new = entry("b" * 40, svs=(13.6, 13.7))
    v, e = _judge(base, new, [pr(1201, "no declaration here", "hsi: new rose")])
    assert v["metrics"]["main_attitude"]["call"] == "worse, undeclared"
    assert v["status"].startswith("held") and e["accepted"] is False
    (issue,) = v["issues"]
    assert "aaaaaaaa..bbbbbbbb" in issue["title"]
    assert "`aaaaaaaaaa..bbbbbbbbbb`" in issue["body"] and "#1201 hsi: new rose" in issue["body"]
    # The baseline stays where it was.
    assert frame2.baselines([base, e])[("pfd-apt", "pi5")]["rev"] == "a" * 40


def test_a_declaration_too_small_for_the_drop_is_still_undeclared():
    base = entry("a", accepted=True)
    new = entry("b", svs=(12.0, 12.1))
    v, _ = _judge(base, new, [pr(7, "Perf-cost: pfd-apt pi5 main_attitude -0.5 -- small")])
    assert v["metrics"]["main_attitude"]["call"] == "worse, undeclared"
    assert v["metrics"]["main_attitude"]["declared"]["prs"] == [7]


def test_a_declaration_in_the_wrong_direction_does_not_cover_a_drop():
    base = entry("a", accepted=True)
    new = entry("b", svs=(13.0, 13.1))
    v, _ = _judge(base, new, [pr(8, "Perf-cost: pfd-apt pi5 main_attitude +2 -- faster")])
    assert v["metrics"]["main_attitude"]["call"] == "worse, undeclared"


def test_a_declaration_for_another_bench_does_not_cover():
    v, _ = _judge(entry("a", accepted=True), entry("b", svs=(13.6, 13.7)),
                  [pr(9, "Perf-cost: pfd-apt beelink main_attitude -2 -- x")])
    assert v["metrics"]["main_attitude"]["call"] == "worse, undeclared"


def test_better_moves_the_baseline_and_names_who_earned_it():
    base = entry("a", accepted=True)
    v, e = _judge(base, entry("b", svs=(18.0, 18.2), air=(18.0, 18.2)),
                  [pr(1210, "Perf-cost: pfd-apt pi5 main_attitude +3 -- glFlush on V3D"), pr(1211)])
    assert v["metrics"]["main_attitude"]["call"] == "better"
    assert v["metrics"]["main_attitude"]["earned_by"] == [1210]
    assert v["metrics"]["main_air"]["earned_by"] == ["undetermined: #1210, #1211"]
    assert e["accepted"] and v["status"].startswith("baseline moved")


def test_gap_is_lower_is_better():
    base = entry("a", accepted=True, gap=(95.0, 94.0))
    v, _ = _judge(base, entry("b", gap=(130.0, 128.0)))
    assert v["metrics"]["gap_p95_ms"]["call"] == "worse, undeclared"
    v, _ = _judge(base, entry("c", gap=(60.0, 61.0)))
    assert v["metrics"]["gap_p95_ms"]["call"] == "better"


def test_a_pin_change_rebaselines_and_judges_nothing():
    base = entry("a", accepted=True)
    p = dict(PINS, packs={"terrain-us-west": "u" * 64})
    v, e = _judge(base, entry("b", svs=(9.0, 9.0), pins=p))
    assert v["status"] == "rebaseline: pins changed (packs.terrain-us-west)"
    assert e["accepted"] and not v["issues"] and not v["metrics"]


def test_a_new_src_tree_is_the_change_under_judgement_not_a_pin_change():
    # Every weekly run measures new code, so a src/ tree that differs from
    # the baseline's must be judged, not rebaselined.
    base = entry("a", accepted=True)
    p = dict(PINS, src_tree="t" * 40)
    v, e = _judge(base, entry("b", svs=(9.0, 9.0), pins=p))
    assert not v["status"].startswith("rebaseline")
    assert v["metrics"]["main_attitude"]["call"] == "worse, undeclared"
    assert frame2.comparable(base, entry("b", pins=p)) == []


def test_a_dead_probe_is_not_judged_and_not_accepted():
    new = entry("b")
    new["runs_ok"] = False
    v, e = _judge(entry("a", accepted=True), new)
    assert v["status"].startswith("not judged") and e["accepted"] is False


def test_an_accept_record_releases_a_held_entry():
    base = entry("a", accepted=True)
    held = entry("b", svs=(13.6, 13.7), accepted=False)
    rel = {"kind": "frame2-accept", "scene": "pfd-apt", "bench": "pi5", "rev": "b",
           "reason": "explained by #1205"}
    assert frame2.baselines([base, held])[("pfd-apt", "pi5")]["rev"] == "a"
    assert frame2.baselines([base, held, rel])[("pfd-apt", "pi5")]["rev"] == "b"


# -- the ledger store -------------------------------------------------------
def test_ledger_reads_fenced_blocks_and_json_lines(tmp_path):
    a, b = entry("a", accepted=True), entry("b", accepted=True)
    (tmp_path / "plain.jsonl").write_text(json.dumps(a) + "\n")
    dump = [{"body": "FRAME2 weekly run\n\n" + frame2.fence([b])}, {"body": "a chat comment"}]
    (tmp_path / "comments.json").write_text(json.dumps(dump))
    led = frame2.load_ledger([str(tmp_path / "plain.jsonl"), str(tmp_path / "comments.json")])
    assert [r["rev"] for r in led] == ["a", "b"]


def test_cost_report_reads_a_feature_price_off_the_ledger():
    led = [entry("aaaa", accepted=True), entry("bbbb", svs=(13.6, 13.7), accepted=True)]
    led[1]["basis"] = "main_attitude worse, declared by 1200"
    rep = frame2.cost_report(led, "aaaa", "bbbb")
    assert "| pfd-apt | pi5 | 15.0 -> 13.6 (-1.4) |" in rep
    assert "declared by 1200" in rep


# -- entries from real run directories --------------------------------------
def _run_dir(tmp_path, name, bench, scene, rep, rev="r" * 40, svs=15.0, blocks=3):
    d = tmp_path / name
    d.mkdir()
    (d / "meta.json").write_text(json.dumps({"config": "%s-%s-r%d" % (bench, scene, rep), "bench": bench,
                                             "rev": rev, "second_content": None, "feed_hz": 20.0}))
    (d / "run.log").write_text("RESULT ok\n")
    recs = [{"ev": "start", "rev": rev}]
    for i in range(4):
        recs.append({"ev": "rate", "s": 10.0, "feed_live": True, "svs_fps": svs, "gaps_ms": [10.0, 20.0],
                     "gui_busy": 0.9, "gui_cpu": 60.0,
                     "windows": {"EFIS": {"fps": 30.0, "paints_per_s": {"Airspeed_Tape": 19.0,
                                                                        "Altimeter_Tape": 18.0, "HSI": 17.0}}}})
    (d / "probe1.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
    (d / "journal1.txt").write_text("x\n" + "Blocking on resource BO for bo map\n" * blocks)
    (d / "sample.jsonl").write_text(json.dumps({"temp_c": 70.0, "feed_live": True}) + "\n"
                                    + json.dumps({"temp_c": 72.5, "feed_live": True, "throttled": 0}) + "\n")
    return str(d)


def test_entries_from_run_dirs(tmp_path):
    dirs = [_run_dir(tmp_path, "a", "pi5", "pfd-apt", 1, svs=15.5, blocks=3),
            _run_dir(tmp_path, "b", "pi5", "pfd-apt", 2, svs=15.2, blocks=5)]
    (e,) = frame2.make_entries(dirs, {"config_sha256": "c", "packs": {}}, "2026-12-29", rev="d" * 40)
    assert e["scene"] == "pfd-apt" and e["bench"] == "pi5" and e["rev"] == "d" * 40
    assert e["run_rev"] == "r" * 40
    assert e["worst"]["main_attitude"] == 15.2 and e["worst"]["main_air"] == 17.0
    assert e["worst"]["driver_blocks"] == 5 and e["worst"]["temp_c_max"] == 72.5
    assert e["worst"]["on_cpu_share"] == pytest.approx(0.667, abs=1e-3)
    assert e["pins"]["feed_sha256"] == frame2.feed_sha256(20)


def test_entries_refuse_repeats_at_different_revisions(tmp_path):
    dirs = [_run_dir(tmp_path, "a", "pi5", "pfd-apt", 1, rev="1" * 40),
            _run_dir(tmp_path, "b", "pi5", "pfd-apt", 2, rev="2" * 40)]
    with pytest.raises(ValueError):
        frame2.make_entries(dirs, {"packs": {}}, "2026-12-29")


def test_store_reads_only_its_authors_comments_in_time_order(tmp_path):
    mine, theirs = entry("a", accepted=True), entry("z", accepted=True)
    later = entry("b", accepted=True)
    dump = [{"authorAgentId": "qa", "createdAt": "2026-12-30", "body": frame2.fence([later])},
            {"authorAgentId": "someone", "createdAt": "2026-12-31", "body": "e.g.\n" + frame2.fence([theirs])},
            {"authorAgentId": "qa", "createdAt": "2026-12-29", "body": frame2.fence([mine])}]
    (tmp_path / "c.json").write_text(json.dumps(dump))
    assert [r["rev"] for r in frame2.load_ledger([str(tmp_path / "c.json")], "qa")] == ["a", "b"]
    assert len(frame2.load_ledger([str(tmp_path / "c.json")])) == 3
