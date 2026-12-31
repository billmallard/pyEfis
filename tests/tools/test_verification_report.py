#  SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for tools/verification_report.py (TV11, testing_visibility_plan.md section 7).

The generator publishes to a public page, so the hygiene and wording rules are pinned
here rather than trusted: the sanitizer, the leak guard that refuses to write a site,
the banned-words rule over the page's own wording, the public-text check (no first
person, no board ids) and the deviation-register states.
Everything runs on a small hand-built JUnit file and test tree; no Qt."""

import importlib.util
import json
import re
import textwrap
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("verification_report", _ROOT / "tools" / "verification_report.py")
vr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vr)

TEST_SRC = textwrap.dedent('''
    import pytest

    def test_bank():
        """XX-TC-101 | XX-BANK-001 | Bank alert past the threshold."""

    def test_untraced():
        """No requirement here (AER-77)."""

    @pytest.mark.xfail(strict=True, reason="XX-LIM-001 data-blocked: no AOA key at 203.0.113.5")
    def test_limit():
        """XX-LIM-001 | pitch limit marker."""

    @pytest.mark.xfail(strict=True, reason="XX-GAP-002 not built yet")
    def test_gap_closed():
        """XX-GAP-002 | lands one day."""

    class TestGroup:
        def test_method(self):
            """XX-BANK-001 | also covers bank."""
''')

SPEC_MD = textwrap.dedent('''
    | ID | Requirement |
    |---|---|
    | **XX-BANK-001** | Excessive-bank annunciation |
    | **XX-LIM-001** | Pitch-limit indication |
    | **XX-NONE-001** | Defined but nothing tests it |
    - **XX-GAP-002:** The gap feature shall exist.
''')

JUNIT = textwrap.dedent('''<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest">
 <testcase classname="tests.test_demo" name="test_bank" file="tests/test_demo.py" line="3" time="0.01"/>
 <testcase classname="tests.test_demo" name="test_untraced" file="tests/test_demo.py" line="6" time="0.01">
  <failure message="bad /home/runner/work/pyEfis/x.py ssh pi@192.0.2.10 C:\\pylib\\foo.py bench.local">trace</failure>
 </testcase>
 <testcase classname="tests.test_demo" name="test_limit" file="tests/test_demo.py" line="10" time="0.01">
  <skipped type="pytest.xfail" message="XX-LIM-001 data-blocked"/>
 </testcase>
 <testcase classname="tests.test_demo" name="test_gap_closed" file="tests/test_demo.py" line="14" time="0.01">
  <failure message="[XPASS(strict)] XX-GAP-002 not built yet"/>
 </testcase>
 <testcase classname="tests.test_demo.TestGroup" name="test_method" file="tests/test_demo.py" line="19" time="0.01"/>
</testsuite></testsuites>
''')


@pytest.fixture
def record(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_demo.py").write_text(TEST_SRC)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "xx_spec.md").write_text(SPEC_MD)
    (tmp_path / "junit.xml").write_text(JUNIT)
    rc = vr.main(["collect", "--junit", "junit.xml", "--tests", "tests", "--docs", "docs",
                  "--repo", "billmallard/demo", "--sha", "abc1234def", "--ref", "dev",
                  "--run-url", "https://github.com/billmallard/demo/actions/runs/9", "--out", "out/rec.json"])
    assert rc == 0
    return json.loads((tmp_path / "out" / "rec.json").read_text())


def _by_name(rec, name):
    return next(t for t in rec["tests"] if t["nodeid"].endswith(name))


# ---------------------------------------------------------------- collect

def test_requirement_ids_come_from_docstrings_and_specs(record):
    assert _by_name(record, "test_bank")["ids"] == ["XX-BANK-001", "XX-TC-101"]
    assert _by_name(record, "test_untraced")["ids"] == []
    assert set(record["requirements"]) == {"XX-BANK-001", "XX-LIM-001", "XX-NONE-001", "XX-GAP-002"}
    assert record["requirements"]["XX-GAP-002"]["title"] == "The gap feature shall exist."


def test_class_methods_map_to_their_source_line(record):
    t = _by_name(record, "TestGroup::test_method")
    assert t["ids"] == ["XX-BANK-001"]
    assert t["line"] == 19


def test_outcomes_include_strict_xfail_states(record):
    assert _by_name(record, "test_limit")["outcome"] == "xfailed"
    assert _by_name(record, "test_limit")["strict_xfail"] is True
    assert _by_name(record, "test_gap_closed")["outcome"] == "xpassed_strict"
    assert record["counts"] == {"passed": 2, "failed": 1, "xfailed": 1, "xpassed_strict": 1}


def test_run_text_is_sanitized_at_collect(record):
    msg = _by_name(record, "test_untraced")["message"]
    reason = _by_name(record, "test_limit")["xfail_reason"]
    for leaked in ("/home/runner", "192.0.2.10", "pi@", "C:\\pylib", "bench.local", "203.0.113.5"):
        assert leaked not in msg + reason
    assert "<user-at-host>" in msg and "<ip>" in reason


# ---------------------------------------------------------------- analysis

def test_requirement_rows_roll_up_results(record):
    rows = {r["id"]: r for r in vr.requirement_rows(record)}
    assert rows["XX-BANK-001"]["result"] == "pass"
    assert len(rows["XX-BANK-001"]["tests"]) == 2
    assert rows["XX-LIM-001"]["result"] == "open deviation"
    assert rows["XX-GAP-002"]["result"] == "fail"
    assert rows["XX-NONE-001"]["result"] == "no test cites it"
    assert "XX-TC-101" not in rows, "test-case IDs are not requirements"


def test_deviation_register_states(record):
    devs = {d["test"]["nodeid"].split("::")[-1]: d for d in vr.deviation_rows(record)}
    assert set(devs) == {"test_limit", "test_gap_closed"}
    assert devs["test_limit"]["state"].startswith("open")
    assert "remove the tracker" in devs["test_gap_closed"]["state"]


def test_blob_url_pins_the_commit(record):
    url = vr.blob_url(record, _by_name(record, "test_bank"))
    assert url == "https://github.com/billmallard/demo/blob/abc1234def/tests/test_demo.py#L4"


# ---------------------------------------------------------------- summary

def test_summary_lists_requirement_tests_and_trackers(record, tmp_path, capsys):
    assert vr.main(["summary", str(tmp_path / "out" / "rec.json")]) == 0
    md = capsys.readouterr().out
    assert "| `XX-BANK-001` | pass |" in md
    assert "Strict-xfail gap trackers" in md
    assert "test_limit" in md and "test_gap_closed" in md
    assert "not a warranty and not a certification" in md


def test_summary_empty_states(tmp_path, capsys):
    rec = {"name": "fix-gateway", "repo": "billmallard/fix-gateway", "ref": "dev", "sha": "0" * 40,
           "counts": {"passed": 1}, "total": 1, "requirements": {},
           "tests": [{"nodeid": "tests/t.py::test_a", "file": "tests/t.py", "line": 1, "summary": "",
                      "ids": [], "outcome": "passed", "message": "", "strict_xfail": False,
                      "xfail_reason": "", "time": 0}]}
    p = tmp_path / "r.json"
    p.write_text(json.dumps(rec))
    vr.main(["summary", str(p)])
    md = capsys.readouterr().out
    assert "No requirement IDs are cited" in md
    assert "No strict-xfail gap trackers" in md


# ---------------------------------------------------------------- page

def _page_text(record, tmp_path, **kw):
    rec = tmp_path / "out" / "rec.json"
    assert vr.main(["page", str(rec), "--expect", "demo", "fix-gateway", "--out", str(tmp_path / "site")]) == 0
    return (tmp_path / "site" / "index.html").read_text()


def _strip_notice(page):
    """The page minus its one standing-text plate (an aside on the front page, a div on
    the table pages)."""
    return re.sub(r'<(div|aside) class="?notice[^>]*id=standing-text[^>]*>.*?</\1>', "", page,
                  count=1, flags=re.S)


def test_page_carries_standing_text_and_empty_states(record, tmp_path):
    page = _page_text(record, tmp_path)
    site = tmp_path / "site"
    for name in ("index.html", "requirements.html", "tests-demo.html", "simulated-flights.html",
                 "tested-where.html"):
        text = (site / name).read_text()
        assert vr.STANDING_TEXT.replace("'", "&#x27;") in text, name
    assert "any use of it is at your own risk" in page
    assert "No hardware reports are published yet" in (site / "tested-where.html").read_text()
    assert "No simulator results are published yet" in (site / "simulated-flights.html").read_text()
    assert "<b>fix-gateway</b>: no published result yet" in page
    assert (tmp_path / "site" / "demo.json").is_file()


def test_notice_is_the_box_alone_with_no_reliance_clause(record, tmp_path):
    # Bill, 2026-11-01 (AER-4531): no h2 over the notice box, and no "primary
    # flight or navigation reference" clause -- own-risk wording only.
    page = _page_text(record, tmp_path)
    assert "<h2 id=notice>" not in page
    assert "What this page is and is not" not in page
    assert "primary" not in vr.STANDING_TEXT.lower()


def test_page_never_uses_banned_words_outside_the_standing_text(record, tmp_path):
    _page_text(record, tmp_path)
    for page in (tmp_path / "site").glob("*.html"):
        text = re.sub(r"<[^>]+>", " ", _strip_notice(page.read_text())).lower()
        for word in vr.BANNED_WORDS:
            assert not re.search(rf"\b{word}\b", text), (page.name, word)
    # The same check with the safety pages on, so the index's added section is covered.
    rc = vr.main(["page", str(tmp_path / "out" / "rec.json"), "--safety", str(_ROOT / "docs" / "safety"),
                  "--out", str(tmp_path / "site2")])
    assert rc == 0
    body = _strip_notice((tmp_path / "site2" / "index.html").read_text())
    text = re.sub(r"<[^>]+>", " ", body).lower()
    for word in vr.BANNED_WORDS:
        assert not re.search(rf"\b{word}\b", text), word


def test_page_refuses_to_publish_a_leak(record, tmp_path):
    rec_path = tmp_path / "out" / "rec.json"
    rec = json.loads(rec_path.read_text())
    rec["tests"][0]["summary"] = "ran on 192.0.2.20"   # bypasses collect's sanitizer
    rec_path.write_text(json.dumps(rec))
    assert vr.main(["page", str(rec_path), "--out", str(tmp_path / "site")]) == 2
    assert not (tmp_path / "site" / "index.html").exists()


@pytest.mark.parametrize("raw, gone", [
    ("see /home/someuser/x/y.py", "/home/someuser"),
    ("D:\\Users\\someuser\\Documents\\x.py", "someuser"),
    ("ssh someuser@benchbox", "someuser@"),
    ("http://198.51.100.7:8080/bench", "198.51.100.7"),
    ("http://tracker.internal/issues/AER-1", "tracker.internal"),
], ids=["posix-path", "windows-path", "user-at-host", "ip-url", "private-host"])
def test_sanitize_strips_paths_addresses_and_hosts(raw, gone):
    out = vr.sanitize(raw)
    assert gone not in out
    assert not vr.find_leaks(out)


# ---------------------------------------------------------------- safety pages (CERT18b)

FHA_MD = textwrap.dedent('''
    # Demo hazard assessment

    **Nothing here is certified, approved or compliant.** An opening statement.

    ## 1. Rows

    | ID | Function | Mitigating requirements | Open |
    |---|---|---|---|
    | HZ-1 | Bank | XX-BANK-001 (alert), XX-ZZZ-001 | XX-NONE-001 is open, not a mitigation |
    | HZ-2 | Limit | XX-LIM-001, XX-BANK-001 | |

    Also named in the text: XX-PROSE-001, and `XX-CODE-001` in a code span.
''')

TOOLS_MD = textwrap.dedent('''
    # Demo tool inventory

    **Nothing here is certified, approved or compliant.** It qualifies no tool.

    | # | Tool | Relied on unchecked |
    |---|---|---|
    | A1 | Builder | **Yes** |
''')

TRACE_MD = textwrap.dedent('''
    # Demo requirements trace

    **Nothing here is certified, approved or compliant.** An engineering trace.

    | ID | Source | Copy |
    |---|---|---|
    | S1 | 14 CFR 23.1329 | `sources/14CFR_2016_23.1329.pdf` |
    | S2 | AC 90-89C para 2.13.3.2 | not copied; cited |

    | ID | Requirement | State |
    |---|---|---|
    | RA-1 | Disconnect | Not shown |
''')

REAL_SAFETY = _ROOT / "docs" / "safety"


def _safety_dir(tmp_path, fha=FHA_MD, tools=TOOLS_MD, trace=TRACE_MD):
    d = tmp_path / "safety"
    d.mkdir(exist_ok=True)
    (d / "fha_avionics_stack.md").write_text(fha)
    (d / "tool_inventory.md").write_text(tools)
    (d / "autopilot_trim_trace.md").write_text(trace)
    return d


def _site(tmp_path, safety, records=None):
    records = records or [str(tmp_path / "out" / "rec.json")]
    rc = vr.main(["page", *records, "--safety", str(safety), "--out", str(tmp_path / "site")])
    return rc, {p.name: p.read_text() for p in (tmp_path / "site").glob("*.html")}


def _outside_notice(page):
    """The page's visible text, minus the one notice box at its top."""
    return re.sub(r"<[^>]+>", " ", _strip_notice(page)).lower()


def test_safety_pages_are_rendered_and_linked_from_the_index(record, tmp_path):
    rc, site = _site(tmp_path, _safety_dir(tmp_path))
    assert rc == 0
    assert {"index.html", "hazard_assessment.html", "tool_inventory.html"} <= set(site)
    for page in site.values():
        assert 'href="hazard_assessment.html"' in page and 'href="tool_inventory.html"' in page
    assert "<h1>Demo hazard assessment</h1>" in site["hazard_assessment.html"]
    assert '<tr id="A1">' in site["tool_inventory.html"]


SAFETY_HTML = ("hazard_assessment.html", "tool_inventory.html", "autopilot_trim_trace.html")


def test_the_autopilot_and_trim_trace_is_a_page_of_the_site(record, tmp_path):
    """APTRACE2: docs/safety/autopilot_trim_trace.md, as committed, is rendered and linked
    from every page; it is not the hazard page."""
    entry = next(e for e in vr.SAFETY_PAGES if e[0] == "autopilot_trim_trace.md")
    assert entry[1] == "autopilot_trim_trace.html" and entry[3] is False
    rc, site = _site(tmp_path, REAL_SAFETY)
    assert rc == 0
    for page in site.values():
        assert 'href="autopilot_trim_trace.html"' in page
    trace = site["autopilot_trim_trace.html"]
    assert "<h1>Autopilot and trim: requirements traced from FAA sources to design and test</h1>" in trace
    assert '<tr id="RA-1">' in trace and '<tr id="RT-1">' in trace and '<tr id="S1">' in trace
    assert "id=unlisted" not in trace


def test_the_trace_names_its_source_copies_and_links_them_at_the_commit(record, tmp_path):
    _, site = _site(tmp_path, _safety_dir(tmp_path))
    # The demo record is not pyEfis, so there is no commit to link: the copy is named.
    assert "<td><code>sources/14CFR_2016_23.1329.pdf</code></td>" in site["autopilot_trim_trace.html"]
    rec = json.loads((tmp_path / "out" / "rec.json").read_text())
    rec.update(name="pyEfis", repo="billmallard/pyEfis", sha="a" * 40)
    p = tmp_path / "pyEfis.json"
    p.write_text(json.dumps(rec))
    _, site = _site(tmp_path, _safety_dir(tmp_path), [str(p)])
    url = f"https://github.com/billmallard/pyEfis/blob/{'a' * 40}/docs/safety/sources/14CFR_2016_23.1329.pdf"
    assert f'<a href="{url}"><code>sources/14CFR_2016_23.1329.pdf</code></a>' in site["autopilot_trim_trace.html"]


def test_every_source_copy_the_trace_names_is_in_the_repository():
    text = (REAL_SAFETY / "autopilot_trim_trace.md").read_text()
    named = set(re.findall(r"`(sources/[\w.-]+)`", text))
    assert len(named) >= 10
    for rel in named:
        assert (REAL_SAFETY / rel).is_file(), rel


@pytest.mark.parametrize("text", ["para 2.13.3.2", "paragraph 8.2.1.3", "§ 6.2.1.7"])
def test_a_cited_paragraph_number_is_not_an_address(text):
    assert vr.sanitize(text) == text and not vr.find_leaks(text)
    assert vr.find_leaks(f"bench at {text.split()[-1]}")


def test_a_section_sign_marks_a_paragraph_not_an_address():
    assert vr.sanitize("Table 4-1 p.27; §6.2.1.7 p.51") == "Table 4-1 p.27; §6.2.1.7 p.51"
    assert not vr.find_leaks("§6.2.1.7")


def test_hazard_ids_link_to_requirement_rows_and_back(record, tmp_path):
    _, site = _site(tmp_path, _safety_dir(tmp_path))
    hz, index = site["hazard_assessment.html"], site["requirements.html"]
    assert '<tr id="HZ-1">' in hz and '<tr id="HZ-2">' in hz
    assert '<a href="requirements.html#demo-XX-BANK-001">XX-BANK-001</a>' in hz
    assert '<a href="requirements.html#demo-XX-LIM-001">XX-LIM-001</a>' in hz
    row = re.search(r'<tr id="demo-XX-BANK-001"[^>]*>.*?</tr>', index, re.S).group(0)
    assert ('cited in hazard rows <a href="hazard_assessment.html#HZ-1">HZ-1</a>, '
            '<a href="hazard_assessment.html#HZ-2">HZ-2</a>') in row
    # An ID in the "Open" column is cited, but it does not mitigate the row.
    none_row = re.search(r'<tr id="demo-XX-NONE-001"[^>]*>.*?</tr>', index, re.S).group(0)
    assert "cited in hazard rows" not in none_row


def test_a_cited_requirement_the_page_does_not_know_is_listed(record, tmp_path):
    _, site = _site(tmp_path, _safety_dir(tmp_path))
    hz = site["hazard_assessment.html"]
    unlisted = hz[hz.index("id=unlisted"):]
    assert '<span class=unlisted title="Not in the Requirements table on this site">XX-ZZZ-001</span>' in hz
    assert '<code>XX-ZZZ-001</code></td><td><a href="#HZ-1">HZ-1</a>' in unlisted
    assert "<code>XX-PROSE-001</code></td><td>named in the text only" in unlisted
    for known in ("XX-BANK-001", "XX-LIM-001", "XX-NONE-001"):
        assert known not in unlisted


def test_every_id_the_real_assessment_cites_is_linked_or_listed(tmp_path):
    """Against docs/safety as committed, with a pyEfis record built from docs/: no ID is
    dropped. CFX- IDs (canfix-spec) have no row on this site and must be listed."""
    rec = {"name": "pyEfis", "repo": "billmallard/pyEfis", "ref": "dev", "sha": "f" * 40,
           "run_url": "", "generated_utc": "", "counts": {}, "total": 0,
           "requirements": vr.parse_requirements(_ROOT / "docs"), "tests": []}
    p = tmp_path / "pyEfis.json"
    p.write_text(json.dumps(rec))
    rc, site = _site(tmp_path, REAL_SAFETY, [str(p)])
    assert rc == 0
    hz = site["hazard_assessment.html"]
    unlisted = hz[hz.index("id=unlisted"):]
    fha = (REAL_SAFETY / "fha_avionics_stack.md").read_text()
    cited = {i for i in vr.RID.findall(fha) if "-TC-" not in i}
    linked = set(re.findall(r'<a href="requirements.html#pyEfis-([A-Z0-9-]+)">', hz))
    listed = set(re.findall(r"<tr><td><code>([A-Z0-9-]+)</code></td>", unlisted))
    assert linked | listed == cited and not linked & listed
    assert {i for i in cited if i.startswith("CFX-")} <= listed
    assert "AI-ANN-001" in linked


def test_safety_documents_pass_sanitize_unchanged():
    for src, *_ in vr.SAFETY_PAGES:
        text = (REAL_SAFETY / src).read_text()
        assert vr.sanitize(text) == text, src
        assert not vr.find_leaks(text), src


def test_safety_text_is_sanitized_and_the_leak_guard_backs_it(record, tmp_path, monkeypatch):
    safety = _safety_dir(tmp_path, tools=TOOLS_MD + "\nrun on 192.0.2.40 from /home/someuser/x\n")
    rc, site = _site(tmp_path, safety)
    assert rc == 0
    assert "192.0.2.40" not in site["tool_inventory.html"]
    assert "/home/someuser" not in site["tool_inventory.html"]
    # With sanitize() bypassed, the guard refuses to write the site at all.
    monkeypatch.setattr(vr, "sanitize", lambda text, roots=(): text)
    out = tmp_path / "site-raw"
    assert vr.main(["page", str(tmp_path / "out" / "rec.json"), "--safety", str(safety),
                    "--out", str(out)]) == 2
    assert not (out / "tool_inventory.html").exists()


def test_a_missing_safety_document_refuses_to_publish(record, tmp_path):
    d = _safety_dir(tmp_path)
    (d / "tool_inventory.md").unlink()
    assert vr.main(["page", str(tmp_path / "out" / "rec.json"), "--safety", str(d),
                    "--out", str(tmp_path / "site")]) == 2
    assert not (tmp_path / "site" / "index.html").exists()


def test_safety_pages_use_the_banned_words_only_in_their_opening_statement(record, tmp_path):
    """The wording rule of the index holds on the safety pages, with one exemption: each
    document's opening statement, that nothing in the stack is certified, approved or
    compliant. It is rendered as the page's notice box and is the one place those words
    appear. Nothing on any page mentions a certification effort (D8)."""
    rc, site = _site(tmp_path, REAL_SAFETY)
    assert rc == 0
    for name in SAFETY_HTML:
        page = site[name]
        notice = re.search(r"id=standing-text>.*?<p>(.*?)</p></div>", page, re.S).group(1)
        assert re.match(r"<b>Nothing in this stack is certified, approved", notice), name
        text = _outside_notice(page)
        for word in vr.BANNED_WORDS:
            assert not re.search(rf"\b{word}\b", text), (name, word)
        assert "certif" not in text, name
    assert "certif" not in _outside_notice(site["index.html"])


def test_sanitize_keeps_public_links_and_bare_ids():
    text = "see https://github.com/billmallard/pyEfis/issues/84 and AER-1149, AC 25-11B p.47"
    assert vr.sanitize(text) == text


# ---------------------------------------------------------------- public text (CERT18c)

SAFETY_DOCS = sorted((_ROOT / "docs" / "safety").glob("*.md"))


def test_safety_documents_pass_the_public_text_check():
    """docs/safety as committed (identical to pyEfis#447 as merged) speaks in no first person
    and cites no board id. Its one capital I is the "Class I" airplane class."""
    assert len(SAFETY_DOCS) >= 2
    for doc in SAFETY_DOCS:
        assert vr.find_public_text_faults(doc.read_text(encoding="utf-8")) == [], doc.name
    assert vr.main(["check-text", *map(str, SAFETY_DOCS)]) == 0


# Test ids are neutral: a parametrize id reaches the published page as part of the test name.
PLANTED = vr.FIRST_PERSON + ("We", "OUR", "Me")


@pytest.mark.parametrize("word", PLANTED, ids=[f"word{i}" for i in range(len(PLANTED))])
def test_first_person_on_a_planted_line_fails(word):
    lines = SAFETY_DOCS[0].read_text(encoding="utf-8").splitlines()
    lines.insert(10, f"The check {word} added here is planted.")
    assert vr.find_public_text_faults("\n".join(lines)) == [(11, "first person", word)]


def test_a_board_id_on_a_planted_line_fails():
    lines = SAFETY_DOCS[-1].read_text(encoding="utf-8").splitlines()
    lines.append("Mitigated per AER-5323.")
    assert vr.find_public_text_faults("\n".join(lines)) == [(len(lines), "board id", "AER-5323")]


@pytest.mark.parametrize("text", [
    "an IFR, Class I airplane", "Appendix I lists", "a CAT I approach", "the I/O expander",
    "the US primary", "issue us-east", "the user's own", "a me-too feature", "MYR, OURS-X", "aer-807",
    "umami", "Ours-to-be", "AERO-12",
], ids=["class-numeral", "appendix-numeral", "cat-numeral", "io", "country", "hyphen-1", "possessive",
        "hyphen-2", "caps-compound", "path", "inside-a-word", "hyphen-3", "longer-prefix"])
def test_numerals_names_and_parts_of_words_are_not_faults(text):
    assert vr.find_public_text_faults(text) == []


def test_lowercase_i_and_contractions_are_whole_words():
    assert vr.find_public_text_faults("Then I ran it; I'd say we're done") == [
        (1, "first person", "I"), (1, "first person", "I"), (1, "first person", "we're")]


def test_quoted_text_is_allowed_only_on_a_marked_line_and_only_in_the_quote():
    quote = 'Bill wrote "we ship it" in AER-1.'
    assert [f[2] for f in vr.find_public_text_faults(quote)] == ["we", "AER-1"]
    marked = 'Bill wrote "we ship it, AER-1" here. ' + vr.QUOTE_MARKER
    assert vr.find_public_text_faults(marked) == []
    outside = 'We wrote "ship it" here. ' + vr.QUOTE_MARKER
    assert vr.find_public_text_faults(outside) == [(1, "first person", "We")]
    assert vr.find_public_text_faults("> we said so " + vr.QUOTE_MARKER) == []
    assert vr.find_public_text_faults("> we said so") == [(1, "first person", "we")]


def test_check_text_names_file_line_and_word(tmp_path, capsys):
    md = tmp_path / "doc.md"
    md.write_text("# Title\n\nNothing here.\nSomething we ship (AER-42).\n")
    page = tmp_path / "page.html"
    page.write_text("<html><style>p{}</style>\n<p title=\"we\">fine</p>\n<td>our &amp; code</td>\n")
    assert vr.main(["check-text", str(md), str(page)]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out == [f"{md.as_posix()}:4: first person 'we'", f"{md.as_posix()}:4: board id 'AER-42'",
                   f"{page.as_posix()}:3: first person 'our'"]


@pytest.mark.parametrize("raw, public", [
    ("Bank cue (AER-5149)", "Bank cue"),
    ("AER-1709 regression: a PA3 gateway", "Regression: a PA3 gateway"),
    ("AER-1709: PA3's bits", "PA3's bits"),
    ("AER-5149 | Bank cue | The default", "Bank cue | The default"),
    ("DoD (Elon, AER-1607): the turn side", "DoD (Elon): the turn side"),
    ("The AER-2207 regression pin", "The regression pin"),
    ("pyEfis#147 (AER-473): contrast", "pyEfis#147: contrast"),
    ("AER-1081 -- offscreen capture", "Offscreen capture"),
    ("No board id here", "No board id here"),
], ids=[f"case{i}" for i in range(9)])
def test_strip_board_ids(raw, public):
    assert vr.strip_board_ids(raw) == public
    assert not vr.BOARD_ID.search(vr.strip_board_ids(raw))


def test_published_pages_pass_the_public_text_check(record, tmp_path):
    """The site carries no board id from a test docstring and no first person in its own
    wording; the build job's record keeps the docstring as written."""
    page = _page_text(record, tmp_path)
    assert "AER-77" not in page and "AER-77" not in (tmp_path / "site" / "demo.json").read_text()
    assert _by_name(record, "test_untraced")["summary"] == "No requirement here (AER-77)."
    assert vr.main(["check-text", str(tmp_path / "site" / "index.html")]) == 0


# ---------------------------------------------------------------- simulator runs (BRF31)

def _sim(**kw):
    sim = {
        "schema": "sim-flights/1", "repo": "billmallard/fix-gateway", "name": "fix-gateway",
        "ref": "dev", "sha": "0123456789abcdef", "generated_utc": "2026-12-11T06:00:00Z",
        "run_url": "https://github.com/billmallard/fix-gateway/actions/runs/42", "passed": 1, "total": 2,
        "flights": [
            {"name": "fp8-ksmx-rnav30-missed", "file": "src/fixgw/sim/profiles/fp8-ksmx-rnav30-missed.yaml",
             "via": "engine_replay", "verdict": "PASS", "open_finding": "", "rows": 9000, "duration_s": 900.0,
             "checks": [{"check": "FPLCRS vs REFCRS", "tolerance": "+-0.5 deg", "result": "pass",
                         "compared": 8999, "failed": 0, "max_err": 0.12, "t_max": 10.0, "detail": ""}]},
            {"name": "qa1-hold-x", "file": "src/fixgw/sim/profiles/qa1-hold-x.yaml",
             "via": "engine_replay", "verdict": "FAIL", "open_finding": "", "rows": 500, "duration_s": 50.0,
             "checks": [{"check": "XTK vs REFXTK", "tolerance": "+-0.05", "result": "fail", "compared": 400,
                         "failed": 3, "max_err": 0.2, "t_max": 31.0,
                         "detail": "t=30.1s XTK=0.2 REFXTK=0.0 (AER-7001) on /home/someuser/x"}]},
        ],
    }
    sim.update(kw)
    return sim


def _sim_page(record, tmp_path, sim):
    rec = tmp_path / "out" / "rec.json"
    args = ["page", str(rec), "--out", str(tmp_path / "site")]
    if sim is not None:
        path = tmp_path / "sim.json"
        path.write_text(json.dumps(sim) if isinstance(sim, dict) else sim)
        args[2:2] = ["--sim", str(path)]
    assert vr.main(args) == 0
    page = (tmp_path / "site" / vr.SIM_HTML).read_text()
    return page[page.index("</div>", page.index("id=standing-text")):page.index("<footer>")]


def test_simulator_runs_list_each_profile_with_its_last_result_and_run_link(record, tmp_path):
    sec = _sim_page(record, tmp_path, _sim())
    assert "No simulator results are published yet" not in sec
    run = "https://github.com/billmallard/fix-gateway/actions/runs/42"
    for name, result in (("fp8-ksmx-rnav30-missed", "pass"), ("qa1-hold-x", "fail")):
        row = re.search(rf"<tr [^>]*><td><a [^>]*><code>{name}</code></a></td>.*?</tr>", sec).group(0)
        assert f'<span class="st {result}">{result}</span></td>' in row and f'<a href="{run}">CI run</a>' in row
    assert "1 of 2 flights pass the gate" in sec
    # Each check with its tolerance and result.
    assert ('<td><code>XTK vs REFXTK</code></td><td data-k="Tolerance">+-0.05</td>'
            '<td data-k="Result"><span class="st fail">fail</span></td>') in sec
    assert ('<td><code>FPLCRS vs REFCRS</code></td><td data-k="Tolerance">+-0.5 deg</td>'
            '<td data-k="Result"><span class="st pass">pass</span></td>') in sec
    assert (tmp_path / "site" / vr.SIM_FILE).is_file()


@pytest.mark.parametrize("sim", [None, "not json", {"schema": "something-else/1"}], ids=["absent", "bad", "schema"])
def test_simulator_empty_state_only_without_a_record(record, tmp_path, sim):
    sec = _sim_page(record, tmp_path, sim)
    assert "No simulator results are published yet" in sec
    assert "<table" not in sec
    assert not (tmp_path / "site" / vr.SIM_FILE).exists()


def test_an_open_finding_reads_as_an_expected_fail(record, tmp_path):
    sim = _sim()
    sim["flights"][1].update(verdict="XFAIL", open_finding="Hold entry is a known gap (AER-7002).")
    sec = _sim_page(record, tmp_path, sim)
    assert '<span class="st xfail">expected fail (open finding)</span>' in sec
    assert "Open finding: Hold entry is a known gap." in sec


def test_simulator_record_is_sanitized_and_carries_no_board_id(record, tmp_path):
    sec = _sim_page(record, tmp_path, _sim(run_url="http://10.0.0.5/run"))
    site = tmp_path / "site"
    for text in (sec, (site / vr.SIM_FILE).read_text()):
        assert "AER-7001" not in text and "someuser" not in text and "10.0.0.5" not in text
    assert "CI run" not in sec   # a run link off an allowed host is dropped, not published
    assert vr.main(["check-text", str(site / vr.SIM_HTML)]) == 0
    body = re.sub(r"<[^>]+>", " ", sec).lower()
    for word in vr.BANNED_WORDS:
        assert not re.search(rf"\b{word}\b", body), word


# ---------------------------------------------------------------- front page facts (EVIDSITE1)

def test_front_page_facts_match_the_record_by_hand(record):
    # The fixture, counted by hand: four IDs defined, XX-BANK-001 passes (two tests),
    # XX-LIM-001 is an open deviation, XX-GAP-002 fails (strict xpass), XX-NONE-001 is cited
    # by nothing; five tests; two strict trackers in the deviation register.
    record["name"] = "demo"
    (repo,) = vr.front_page_facts([record])["repos"]
    assert repo["record"] is True
    assert repo["total"] == 5
    assert repo["counts"] == {"passed": 2, "failed": 1, "xfailed": 1, "xpassed_strict": 1}
    assert repo["defined"] == 4
    assert repo["cited"] == 3
    assert repo["uncited"] == 1
    assert repo["cited_undefined"] == 0
    assert repo["results"] == {"pass": 1, "open deviation": 1, "fail": 1}
    assert repo["deviations"] == 2, "both strict trackers: the open one and the closing one"
    assert repo["sha"] == "abc1234def"
    assert repo["run_url"].endswith("/actions/runs/9")


def test_a_missing_record_is_none_not_zero(record):
    record["name"] = "demo"
    facts = vr.front_page_facts([record], missing=[("fix-gateway", "not published")])
    gw = next(r for r in facts["repos"] if r["name"] == "fix-gateway")
    assert gw == {"name": "fix-gateway", "record": None}
    assert facts["trace"] is None, "no safety documents read means no trace counts, not zero"


def test_trace_states_count_the_first_sentence_of_each_state_cell():
    md = textwrap.dedent('''
        | ID | Source | Copy |
        |---|---|---|
        | S1 | 14 CFR 23.1329 | copy |

        | ID | Requirement | State | Item |
        |---|---|---|---|
        | RA-1 | a | Shown | |
        | RA-2 | b | Partly shown. The relay half is not built | X |
        | RA-3 | c | **Not shown** | |
        | RT-1 | d | Shown, in software | |
        | RT-2 | e | Not shown (see RA-3) | |
        | RT-3 | f | Partly shown | |
    ''')
    assert vr.trace_states(md) == {"Shown": 1, "Partly shown": 2, "Not shown": 2,
                                   "Shown, in software": 1}


def test_trace_counts_reach_the_facts_through_the_safety_site(record, tmp_path):
    record["name"] = "demo"
    _, safety = vr.safety_site(_safety_dir(tmp_path), [record])
    assert vr.front_page_facts([record], safety=safety)["trace"] == {
        "rows": 1, "by_state": {"Not shown": 1}}


def test_every_row_of_the_real_trace_is_counted_once():
    text = (REAL_SAFETY / "autopilot_trim_trace.md").read_text(encoding="utf-8")
    ids = re.findall(r"^\|\s*\**(R[AT]-\d+)\**\s*\|", text, re.M)
    states = vr.trace_states(text)
    assert sum(states.values()) == len(ids) == len(set(ids))
    assert len(states) <= 8, f"a State cell's wording leaked into the state name: {states}"


# ---------------------------------------------------------------- the front page (EVIDSITE1)

def _tile_value(page, href):
    """The number slot of the front-page tile that links to ``href``."""
    m = re.search(rf'<a class="tile[^"]*" href="{re.escape(href)}"><span class=[^>]*>([^<]*)</span>', page)
    return m.group(1) if m else None


def test_every_front_page_number_is_its_record_and_links_to_its_rows(record, tmp_path):
    # The fixture by hand (see test_front_page_facts_match_the_record_by_hand): 4 IDs,
    # 3 cited, 1 open; results pass 1, open deviation 1, fail 1; runs 2 pass, 2 fail
    # (one failure, one strict xpass), 0 skipped, 1 expected fail; 2 register entries;
    # the demo trace has one row, Not shown.
    rc, site = _site(tmp_path, _safety_dir(tmp_path))
    assert rc == 0
    page = site["index.html"]
    expect = {
        "requirements.html#demo-all": "4", "requirements.html#demo-cited": "3", "requirements.html#demo-open": "1",
        "requirements.html#demo-pass": "1", "requirements.html#demo-open-deviation": "1",
        "requirements.html#demo-fail": "1",
        "tests-demo.html#files": "2", "tests-demo.html#fail": "2", "tests-demo.html#skipped": "0",
        "tests-demo.html#xfail": "1",
        "requirements.html#deviations": "2",
        "autopilot_trim_trace.html#state-not-shown": "1",
    }
    for href, value in expect.items():
        assert _tile_value(page, href) == value, href


def test_every_link_into_the_site_lands_on_an_anchor_that_exists(record, tmp_path):
    rc, site = _site(tmp_path, REAL_SAFETY)
    assert rc == 0
    for name, page in site.items():
        for target, anchor in re.findall(r'href="([\w.-]*\.html)?#([^"]+)"', page):
            target = target or name
            assert target in site, (name, target)
            assert re.search(rf'id="?{re.escape(anchor)}[" >]', site[target]), (name, target, anchor)


def test_a_missing_record_reads_no_record_on_the_front_page_never_zero(record, tmp_path):
    page = _page_text(record, tmp_path)   # --expect demo fix-gateway; no safety, no sim
    runs = page[page.index("<h3>fix-gateway</h3>"):]
    runs = runs[:runs.index("</div></div>")]
    assert runs.count("no record") == 5, "the line and each of the four count slots"
    assert "<span class=n>" not in runs
    flights = re.findall(r'<a class="tile[^"]*" href="simulated-flights.html"><span class=[^>]*>([^<]*)</span>', page)
    assert flights == ["no record"] * 3, "pass, fail and open findings, each linking to the empty state"
    trace = page[page.index("Autopilot and trim"):]
    assert _tile_value(trace, "#sources") == "no record"


def test_the_standing_text_sits_beside_the_numbers_and_no_score_is_shown(record, tmp_path):
    rc, site = _site(tmp_path, _safety_dir(tmp_path))
    page = site["index.html"]
    top = page[page.index("<div class=top>"):]
    aside = re.search(r"<aside class=notice id=standing-text[^>]*>(.*?)</aside>", top, re.S)
    assert aside and vr.STANDING_TEXT.replace("'", "&#x27;") in aside.group(1)
    assert top.index("<aside") > top.index("<span class=n>"), "beside the counts, after them in the source"
    text = vr.visible_text(page)
    assert "%" not in text and "score" not in text.lower() and "grade" not in text.lower()
    assert "<table" not in page, "the front page carries no table rows"


def test_the_front_page_stays_small_however_many_tests_run(record, tmp_path):
    big = json.loads((tmp_path / "out" / "rec.json").read_text())
    tmpl = big["tests"][0]
    big["tests"] = [dict(tmpl, nodeid=f"tests/test_{i // 50}.py::test_{i}", file=f"tests/test_{i // 50}.py",
                         ids=[f"XX-GEN-{i % 900:03d}"]) for i in range(20000)]
    big["requirements"] = {f"XX-GEN-{i:03d}": {"title": "generated", "doc": "x.md"} for i in range(1000)}
    big["total"] = len(big["tests"])
    big["counts"] = {"passed": big["total"]}
    p = tmp_path / "big.json"
    p.write_text(json.dumps(big))
    rc, site = _site(tmp_path, REAL_SAFETY, [str(p)])
    assert rc == 0
    assert len(site["index.html"].encode()) < 200_000
    assert len(site["tests-demo.html"].encode()) > 1_000_000, "the rows went to the table page"


def test_old_links_into_the_single_page_still_land(record, tmp_path):
    rc, site = _site(tmp_path, _safety_dir(tmp_path))
    page = site["index.html"]
    script = re.search(r"<script>(.*?)</script>", page, re.S).group(1)
    for old, new in vr._OLD_ANCHORS.items():
        assert f'"{old}": "{new}"' in script
        assert new.split("#")[0] in site
    assert '"tests": "tests-demo.html"' in script and '["demo-"]' in script
    assert "'requirements.html#'+h" in script and "'simulated-flights.html#'+h" in script
    # The anchors that stay on the front page, and the rows the script forwards to.
    assert "id=sources" in page and "id=safety" in page
    assert '<tr id="demo-XX-BANK-001"' in site["requirements.html"]


def test_the_trace_page_lists_its_rows_by_state_for_the_front_page_links(record, tmp_path):
    rc, site = _site(tmp_path, REAL_SAFETY)
    trace = site["autopilot_trim_trace.html"]
    states = vr.trace_states((REAL_SAFETY / "autopilot_trim_trace.md").read_text())
    for state, n in states.items():
        sec = re.search(rf'<h3 id=state-{vr._slug(state)}>.*?</h3><p>(.*?)</p>', trace)
        assert sec and len(re.findall(r'<a href="#R[AT]-\d+">', sec.group(1))) == n, state


# ---------------------------------------------------------------- review changes (Design AER-9561, Safety AER-9562)

def test_a_repository_without_requirement_ids_names_its_issue_not_a_backlog_code(record, tmp_path):
    gw = dict(record, name="fix-gateway", requirements={})
    p = tmp_path / "fgw.json"
    p.write_text(json.dumps(gw))
    rc, site = _site(tmp_path, _safety_dir(tmp_path), [str(p)])
    assert rc == 0
    page = site["index.html"]
    assert "none defined yet" in page
    assert "; tracked in fix-gateway#303</span>" in page
    assert "CERT9b" not in vr.visible_text(page)


def test_the_provenance_line_claims_only_that_tile_counts_are_links(record, tmp_path):
    page = _page_text(record, tmp_path)
    assert "Every count in a tile links to the rows it counts." in page
    assert "Every number links" not in page


def test_a_long_test_list_shows_three_and_collapses_the_rest(record):
    tests = [dict(_by_name(record, "test_bank"), nodeid=f"tests/test_demo.py::test_{i}") for i in range(5)]
    cell = vr._test_list(record, tests)
    shown, rest = cell.split("<details class=more>")
    assert shown.count("<a ") == 3
    assert "<summary>and 2 more</summary>" in rest and rest.count("<a ") == 2
    assert "<details" not in vr._test_list(record, tests[:3])


def test_the_active_filter_chip_is_marked_and_the_cited_line_is_above_the_strip(record, tmp_path):
    rc, site = _site(tmp_path, _safety_dir(tmp_path))
    req = site["requirements.html"]
    for a in ("all", "demo-all", "demo-cited", "demo-open", "demo-pass", "demo-fail"):
        assert f'#{a}:target~* a[href="#{a}"]{{border-color:var(--accent)}}' in req, a
    assert req.index("requirement IDs are cited by at least one test") < req.index('aria-label="Show demo rows"')


def test_the_global_all_count_says_what_it_adds_up(record, tmp_path):
    other = dict(record, name="other")
    p = tmp_path / "other.json"
    p.write_text(json.dumps(other))
    rc, site = _site(tmp_path, _safety_dir(tmp_path), [str(tmp_path / "out" / "rec.json"), str(p)])
    assert rc == 0
    assert '<a href="#all">All <b>8</b> (4 demo, 4 other)</a>' in site["requirements.html"]


# ---------------------------------------------------------------- one requirement, end to end (EVIDSITE2)

REAL_DOCS = _ROOT / "docs"
WALK = vr.WALK


def test_the_walkthrough_chain_still_holds_in_the_sources():
    """Each link the walkthrough page names is still in its source: the requirement in the
    spec, every source its Cite cell names quoted on the page, the hazard rows naming it as
    a mitigation, the limit PFD-2 states, the named test citing it, and both images with
    sidecars that match them."""
    ident = WALK["id"]
    assert ident in vr.parse_requirements(REAL_DOCS), "the spec no longer defines it"
    header, cells = vr.md_table_row((REAL_DOCS / WALK["spec"]).read_text(), ident)
    cite = dict(zip(header, cells))["Cite"]
    for part in (c.strip() for c in cite.split(";") if c.strip()):
        assert any(w["cite"] in part for w in vr.WALK_SOURCES), f"no quotation for {part!r}"
    for w in vr.WALK_SOURCES:
        assert w["cite"] in cite, f"{w['cite']} is quoted but the spec no longer cites it"
    fha = (REAL_SAFETY / WALK["hazard_src"]).read_text()
    for row in WALK["hazard_rows"]:
        assert row in vr.hazards_by_requirement(fha).get(ident, []), f"{row} no longer names {ident}"
    pfd2 = dict(zip(*vr.md_table_row(fha, "PFD-2")))
    assert WALK["limit_words"] in pfd2["Mitigating requirements"]
    index = vr.index_test_sources(_ROOT / "tests")
    named = [v for (_, _, name), v in index.items() if name == WALK["named_test"]]
    assert named and ident in named[0]["ids"], f"{WALK['named_test']} no longer cites {ident}"
    for key in ("before", "after"):
        path, meta, ok = vr._image_facts(REAL_DOCS, WALK[key])
        assert path is not None, f"{WALK[key]} is missing"
        assert meta and ok, f"{WALK[key]}'s sidecar is missing or does not match it"
        assert all(meta.get(k) for k in ("commit", "run", "device"))


def _walk_record(tmp_path, outcome="passed"):
    """A pyEfis record holding the real tests that cite the requirement."""
    tests = [{"nodeid": f"{rel}::{name}", "file": rel, "line": v["line"], "summary": v["summary"],
              "ids": v["ids"], "outcome": outcome, "message": "", "strict_xfail": False,
              "xfail_reason": "", "time": 0.1}
             for (rel, _, name), v in vr.index_test_sources("tests").items() if WALK["id"] in v["ids"]]
    rec = {"schema": vr.SCHEMA, "repo": "billmallard/pyEfis", "name": "pyEfis", "ref": "dev",
           "sha": "0123456789abcdef", "run_url": "https://github.com/billmallard/pyEfis/actions/runs/7",
           "generated_utc": "2026-12-31T00:00:00Z", "counts": {outcome: len(tests)},
           "total": len(tests), "requirements": vr.parse_requirements("docs"), "tests": tests}
    p = tmp_path / "pyefis.json"
    p.write_text(json.dumps(rec))
    return p


def _walk_site(tmp_path, docs=REAL_DOCS, safety=REAL_SAFETY, outcome="passed", monkeypatch=None):
    rec = _walk_record(tmp_path, outcome)
    site = tmp_path / "site"
    assert vr.main(["page", str(rec), "--docs", str(docs), "--safety", str(safety), "--out", str(site)]) == 0
    return site, {p.name: p.read_text() for p in site.glob("*.html")}


def test_the_walkthrough_page_shows_each_step_from_its_source(tmp_path, monkeypatch):
    monkeypatch.chdir(_ROOT)
    site, pages = _walk_site(tmp_path)
    walk = pages[vr.WALK_HTML]
    assert "missing" not in vr.visible_text(walk), "a link of the chain reads missing"
    for n in range(1, 7):
        assert f"id=step-{n}>" in walk
    for w in vr.WALK_SOURCES:
        assert html_text(w["quote"][0]) in walk and w["url"] in walk
    assert "Attitude-fail annunciation" in walk and "level and centred" in walk
    for row in WALK["hazard_rows"]:
        assert f'<a href="hazard_assessment.html#{row}">{row}</a>' in walk
    names = [n for (_, _, n), v in vr.index_test_sources("tests").items() if WALK["id"] in v["ids"]]
    assert WALK["named_test"] in names and len(names) >= 4
    for name in names:
        assert re.search(rf'blob/0123456789abcdef/tests/[\w/]+\.py#L\d+" title="[^"]*"><code>{name}<', walk), name
    assert "commit/0123456789abcdef" in walk and "actions/runs/7" in walk
    assert '<span class="st pass">pass</span>' in walk
    assert "act only when the flags are set" in walk and 'href="hazard_assessment.html#O2"' in walk
    assert "should be independent of the failure mechanism" in walk, "the 4.6.5 limit"
    assert 'href="hazard_assessment.html#H5"' in walk and 'href="hazard_assessment.html#PFD-1"' in walk
    for key in ("before", "after"):
        assert (site / vr.WALK_ASSETS / WALK[key]).read_bytes() == (REAL_DOCS / WALK["images"] / WALK[key]).read_bytes()
        assert f'<img src="{vr.WALK_ASSETS}/{WALK[key]}"' in walk
    assert "drawn at an earlier commit than the run in step 5" in walk
    assert f'<a href="{vr.WALK_HTML}">' in pages["index.html"], "the front page links to it"
    for name, page in pages.items():
        for target, anchor in re.findall(r'href="([\w.-]*\.html)?#([^"]+)"', page):
            target = target or name
            assert target in pages and re.search(rf'id="?{re.escape(anchor)}[" >]', pages[target]), (name, anchor)
    text = re.sub(r"<[^>]+>", " ", _strip_notice(walk)).lower()
    for word in vr.BANNED_WORDS:
        assert not re.search(rf"\b{word}\b", text), word
    assert vr.main(["check-text", str(site / vr.WALK_HTML)]) == 0


def html_text(text):
    return vr._e(text)


def test_the_last_result_is_the_records(tmp_path, monkeypatch):
    monkeypatch.chdir(_ROOT)
    _, pages = _walk_site(tmp_path, outcome="failed")
    step5 = pages[vr.WALK_HTML].split("id=step-5>")[1].split("</section>")[0]
    assert '<span class="st fail">fail</span>' in step5


def test_a_broken_link_reads_missing_and_the_page_still_builds(tmp_path, monkeypatch):
    monkeypatch.chdir(_ROOT)
    docs = tmp_path / "docs"
    (docs / WALK["images"]).mkdir(parents=True)
    spec = (REAL_DOCS / WALK["spec"]).read_text()
    (docs / WALK["spec"]).write_text("\n".join(ln for ln in spec.splitlines() if WALK["id"] not in ln
                                               or not ln.startswith("|")))
    (docs / WALK["images"] / WALK["before"]).write_bytes(b"not the image the sidecar names")
    (docs / WALK["images"] / (WALK["before"] + ".json")).write_text(
        (REAL_DOCS / WALK["images"] / (WALK["before"] + ".json")).read_text())
    fha = (REAL_SAFETY / WALK["hazard_src"]).read_text()
    safety = _safety_dir(tmp_path, fha="\n".join(ln for ln in fha.splitlines() if not ln.startswith("| PFD-2 ")))
    _, pages = _walk_site(tmp_path, docs=docs, safety=safety)
    text = vr.visible_text(pages[vr.WALK_HTML])
    assert f"The spec no longer gives a source for {WALK['id']}." in text
    assert f"no longer defines {WALK['id']}" in text
    assert f"Hazard row PFD-2 no longer names {WALK['id']}" in text
    assert "no valid sidecar" in text and "Image not found: after.png" in text
    assert "Hazard row PFD-2 no longer says" in text


def test_no_walkthrough_without_its_docs(record, tmp_path):
    rc, site = _site(tmp_path, _safety_dir(tmp_path))
    assert vr.WALK_HTML not in site and vr.WALK_HTML not in site["index.html"]
