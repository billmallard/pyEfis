#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Turn a pytest run into a test-evidence record, a CI job summary and a static page.

Three steps, one record. ``collect`` reads the JUnit XML pytest wrote plus the test
sources (and, optionally, the spec documents that define requirement IDs) and writes
``verification.json``. ``summary`` renders that JSON as Markdown for
``$GITHUB_STEP_SUMMARY``. ``page`` renders one or more of those JSON files (pyEfis and
fix-gateway) as a self-contained static HTML page for Cloudflare Pages, with
fix-gateway's simulated-flight record (``--sim``, written by its ``profile_gate
--record``) when there is one. JSON is the record; everything else is rendered from it.

Standard library only, so the page job does not need to install the application.

The canonical copy lives in billmallard/pyEfis ``tools/verification_report.py``;
billmallard/fix-gateway carries an identical copy for its own ``collect`` and
``summary`` steps. Change both together.

Hygiene: every string that came from a test run or a source file passes through
``sanitize`` (local paths, IP addresses, user@host and private hostnames removed),
and ``page`` refuses to write a site that still contains any of them.

Usage (CI):
    pytest --junitxml=reports/junit.xml -o junit_family=xunit1
    python tools/verification_report.py collect --junit reports/junit.xml --tests tests \
        --docs docs --repo billmallard/pyEfis --sha "$GITHUB_SHA" --ref dev \
        --run-url "$RUN_URL" --out reports/verification.json
    python tools/verification_report.py summary reports/verification.json >> "$GITHUB_STEP_SUMMARY"
    python tools/verification_report.py page reports/verification.json fgw.json --sim sim.json --out site
    python tools/verification_report.py check-text docs/safety/*.md site/*.html
"""

import argparse
import ast
import datetime
import hashlib
import html
import json
import pathlib
import re
import sys
import xml.etree.ElementTree as ET

SCHEMA = "test-evidence/1"
# fix-gateway's simulated-flight record, tests/sim/profile_gate.py ``record()`` there.
SIM_SCHEMA = "sim-flights/1"

# A requirement or test-case ID: EFIS-TAS-001, AI-BANK-001, HSI-TC-101.
RID = re.compile(r"\b[A-Z]{2,6}(?:-[A-Z]{2,7})?-[A-Z]{2,7}-\d{3}\b")

# Standing text, testing_visibility_plan.md 4.7 (D3), adapted from a data pack to software.
STANDING_TEXT = (
    "These are the automated tests run on this software, what each one exercises, "
    "and its last result. It is evidence, not a warranty and not a certification. "
    "No authority has reviewed or approved this software or these tests. A passing "
    "test does not mean the software is correct, complete or fit for any purpose. "
    "This software is for Experimental / Amateur-Built use. It is provided as-is with "
    "no warranty, and any use of it is at your own risk."
)

# Words the page never uses about a result (plan 3.1, 4.7). Checked over the page's own
# wording by tests/test_verification_report.py; the standing text is exempt.
BANNED_WORDS = ("verified", "certified", "approved", "safe", "compliant", "airworthy")

ALLOWED_URL_HOSTS = ("github.com", "githubusercontent.com", "faa.gov", "pages.dev")

# --------------------------------------------------------------------------- hygiene

_URL = re.compile(r"\bhttps?://[^\s<>\"')\]]+")
_WIN_PATH = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/](?:[^\s:\"'<>|]+[\\/])*([^\s:\"'<>|\\/]*)")
_POSIX_PATH = re.compile(
    r"(?<![\w.])/(?:home|Users|root|tmp|var|opt|srv|mnt|media|data|paperclip|maos-work|usr|etc|run)"
    r"(?:/[^\s:\"'<>(),]+)*"
)
# A dotted number cited as a paragraph ("para 2.13.3.2", AC 90-89C; "§6.2.1.7") is not an address.
_IPV4 = re.compile(r"(?<!para )(?<!paragraph )(?<!§)(?<!§ )\b(?:\d{1,3}\.){3}\d{1,3}\b")
_IPV6 = re.compile(r"\b(?:[0-9a-fA-F]{1,4}:){3,7}[0-9a-fA-F]{1,4}\b")
_USER_AT_HOST = re.compile(r"\b[\w.-]+@[\w-]+(?:\.[\w-]+)*\b")
_PRIVATE_HOST = re.compile(r"\b[\w-]+(?:\.[\w-]+)*\.(?:local|lan|internal|home|corp|localdomain)\b", re.I)

# Patterns the finished site must not contain. A match aborts ``page``.
LEAK_PATTERNS = (_IPV4, _USER_AT_HOST, _PRIVATE_HOST, _WIN_PATH,
                 re.compile(r"(?<![\w.])/(?:home|Users|root|paperclip|maos-work)/"))


def _url_ok(url):
    host = re.sub(r"^https?://", "", url).split("/")[0].split(":")[0].lower()
    return any(host == h or host.endswith("." + h) for h in ALLOWED_URL_HOSTS)


def sanitize(text, repo_roots=()):
    """Strip local paths, addresses and hostnames from text that came from a run."""
    if not text:
        return text
    for root in sorted((r for r in repo_roots if r), key=len, reverse=True):
        text = text.replace(root.rstrip("/") + "/", "")
    text = _URL.sub(lambda m: m.group(0) if _url_ok(m.group(0)) else "<link removed>", text)
    text = _WIN_PATH.sub(lambda m: "<path>/" + m.group(1) if m.group(1) else "<path>", text)
    text = _POSIX_PATH.sub(lambda m: "<path>/" + m.group(0).rstrip("/").rsplit("/", 1)[-1], text)
    text = _USER_AT_HOST.sub("<user-at-host>", text)
    text = _IPV4.sub("<ip>", text)
    text = _IPV6.sub("<ip>", text)
    text = _PRIVATE_HOST.sub("<host>", text)
    return text


def find_leaks(text):
    leaks = []
    for pat in LEAK_PATTERNS:
        leaks += [m.group(0) for m in pat.finditer(text)]
    return leaks


# --------------------------------------------------------------------------- public text

# Public text speaks for the project, not for whoever wrote it, and cites no internal
# board ids (CERT18c; Bill's ruling on the safety documents in pyEfis#447). Checked by
# ``check-text`` over docs/safety/*.md and every page the evidence site publishes.
# Whole words; ``I`` is matched in capitals only, the rest in any case.
FIRST_PERSON = ("I", "I'm", "I've", "me", "my", "we", "we're", "we've", "us", "our", "ours")
_FIRST_PERSON = re.compile(
    r"(?<![\w'’-])(?:I(?:['’](?:m|ve))?(?!/O\b)|(?i:we['’](?:re|ve)|me|my|we|us|ours|our))(?![\w-])")
# "Class I", "Appendix I": a numeral, not a pronoun; nor is the I in "I/O".
_NUMERAL_I = re.compile(r"\b(?:Appendix|Annex|Category|CAT|Chapter|Class|Division|Group|Level|Part|Phase|"
                        r"Schedule|Section|Stage|Table|Tier|Type|Vol\.?|Volume)\s+$", re.I)
BOARD_ID = re.compile(r"\bAER-\d+\b")
# The one allowance: a line carrying this marker may quote first person or a board id,
# and only inside the quotation ("...", a curly-quoted span, or a > blockquote line).
QUOTE_MARKER = "<!-- public-text: quoted -->"
_QUOTED = re.compile(r"\"[^\"]*\"|“[^”]*”")


def _quoted_spans(line):
    if line.lstrip().startswith(">"):
        return [(0, len(line))]
    return [m.span() for m in _QUOTED.finditer(line)]


def find_public_text_faults(text):
    """[(line number, kind, word)] for first-person words and board ids in ``text``."""
    faults = []
    for n, line in enumerate(text.splitlines(), 1):
        hits = [("first person", m) for m in _FIRST_PERSON.finditer(line)
                if not (m.group(0) == "I" and _NUMERAL_I.search(line[:m.start()]))
                and m.group(0) != "US"]   # the country
        hits += [("board id", m) for m in BOARD_ID.finditer(line)]
        spans = _quoted_spans(line) if QUOTE_MARKER in line else []
        faults += [(n, kind, m.group(0)) for kind, m in sorted(hits, key=lambda h: h[1].start())
                   if not any(a <= m.start() and m.end() <= b for a, b in spans)]
    return faults


def visible_text(page_html):
    """The words a reader sees on a generated page, line for line with the HTML (the
    generators write one element per line), so a fault's line number is the file's."""
    page_html = re.sub(r"<(style|script)\b.*?</\1>", lambda m: "\n" * m.group(0).count("\n"),
                       page_html, flags=re.S | re.I)
    keep = "\0quoted\0"   # the marker is an HTML comment, so it would go with the tags
    return "\n".join(html.unescape(re.sub(r"<[^>]*>", " ", line.replace(QUOTE_MARKER, keep)))
                     .replace(keep, QUOTE_MARKER) for line in page_html.split("\n"))


def strip_board_ids(text):
    """Drop board ids from text that came from a test or a source file, for a public page:
    "Bank cue (AER-5149)" -> "Bank cue", "AER-1709: a PA3 gateway" -> "A PA3 gateway",
    "AER-1081 -- offscreen capture" -> "Offscreen capture"."""
    if not text or not BOARD_ID.search(text):
        return text
    out = re.sub(r"\s*\(\s*AER-\d+(?:\s*[,/;]\s*AER-\d+)*\s*\)", "", text)
    out = re.sub(r"(?:,|\s/)\s*AER-\d+\b(?:['’]s)?", "", out)
    out = re.sub(r"\bAER-\d+\b(?:['’]s)?(?:\s*(?:[:|/]|--|\u2014))?\s*", "", out)
    out = re.sub(r"\(\s*\)", "", out)
    out = re.sub(r"[ \t]{2,}", " ", out).strip()
    return out[:1].upper() + out[1:] if BOARD_ID.match(text.lstrip()) else out


# --------------------------------------------------------------------------- collect

def parse_requirements(docs_dir):
    """Requirement IDs defined in spec documents: ``- **ID:** text`` bullets and table rows
    whose first cell is an ID. Test-case IDs (``-TC-``) are catalogue entries, not
    requirements, and are left out."""
    defs = {}
    if not docs_dir:
        return defs
    root = pathlib.Path(docs_dir)
    for path in sorted(root.glob("*.md")):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            ident = title = None
            m = re.match(r"^\s*[-*]\s+\*\*([A-Z][A-Z0-9-]+-\d{3}):?\*\*:?\s*(.*)$", line)
            if m:
                ident, title = m.group(1), m.group(2)
            elif line.lstrip().startswith("|"):
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                first = cells[0].strip("*` ") if cells else ""
                if RID.fullmatch(first) and len(cells) > 1:
                    ident, title = first, cells[1]
            if ident and "-TC-" not in ident and ident not in defs:
                title = re.sub(r"[*`]", "", title or "").strip()
                if len(title) > 160:
                    title = title[:157].rstrip() + "..."
                defs[ident] = {"title": sanitize(title), "doc": f"{root.name}/{path.name}"}
    return defs


def _decorator_xfail(dec):
    """(is_xfail, strict, reason) for a ``@pytest.mark.xfail(...)`` decorator node."""
    target = dec.func if isinstance(dec, ast.Call) else dec
    name = ast.unparse(target)
    if not name.endswith("mark.xfail"):
        return False, False, ""
    strict, reason = False, ""
    if isinstance(dec, ast.Call):
        for kw in dec.keywords:
            if kw.arg == "strict" and isinstance(kw.value, ast.Constant):
                strict = bool(kw.value.value)
            if kw.arg == "reason":
                try:
                    reason = ast.literal_eval(kw.value)
                except ValueError:
                    reason = ast.unparse(kw.value)
        if dec.args and not reason:
            try:
                reason = str(ast.literal_eval(dec.args[0]))
            except ValueError:
                pass
    return True, strict, reason


def index_test_sources(tests_dir):
    """Map (relative file, class or None, function) -> line, summary, cited IDs, xfail info."""
    index = {}
    base = pathlib.Path(tests_dir)
    for path in sorted(base.rglob("test_*.py")):
        rel = path.as_posix()
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue

        def visit(body, cls):
            for node in body:
                if isinstance(node, ast.ClassDef):
                    visit(node.body, node.name)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                    doc = ast.get_docstring(node) or ""
                    text = doc + "\n" + "\n".join(ast.unparse(d) for d in node.decorator_list)
                    xfail, strict, reason = False, False, ""
                    for dec in node.decorator_list:
                        x, s, r = _decorator_xfail(dec)
                        if x:
                            xfail, strict, reason = True, s, r
                    summary = doc.strip().splitlines()[0] if doc.strip() else ""
                    index[(rel, cls, node.name)] = {
                        "line": node.lineno,
                        "summary": summary,
                        "ids": sorted(set(RID.findall(text))),
                        "xfail": xfail,
                        "strict": strict,
                        "reason": reason,
                    }

        visit(tree.body, None)
    return index


def _outcome(case):
    for child in case:
        tag = child.tag
        msg = child.get("message") or (child.text or "")
        if tag == "failure":
            return ("xpassed_strict" if "XPASS(strict)" in msg else "failed"), msg
        if tag == "error":
            return "error", msg
        if tag == "skipped":
            return ("xfailed" if child.get("type") == "pytest.xfail" else "skipped"), msg
    return "passed", ""


def _first_line(text, limit=300):
    line = (text or "").strip().splitlines()[0] if (text or "").strip() else ""
    return line if len(line) <= limit else line[: limit - 3] + "..."


def collect(args):
    tree = ET.parse(args.junit)
    roots = [str(pathlib.Path.cwd()), str(pathlib.Path.cwd().resolve())]
    index = index_test_sources(args.tests)
    requirements = parse_requirements(args.docs)
    tests = []
    for case in tree.iter("testcase"):
        name = case.get("name", "")
        func = name.split("[", 1)[0]
        file_attr = (case.get("file") or "").replace("\\", "/")
        classname = case.get("classname", "")
        parts = classname.split(".")
        cls = parts[-1] if parts and parts[-1][:1].isupper() else None
        if not classname and "." in name:
            # A collection error: pytest reports the module as the name.
            file_attr = file_attr or name.replace(".", "/") + ".py"
            name = func = "(collection)"
        elif not file_attr:
            mod_parts = parts[:-1] if cls else parts
            file_attr = "/".join(mod_parts) + ".py"
        src = index.get((file_attr, cls, func), {})
        outcome, message = _outcome(case)
        line = src.get("line")
        if line is None and case.get("line") is not None:
            line = int(case.get("line")) + 1
        tests.append({
            "nodeid": sanitize(f"{file_attr}::{cls + '::' if cls else ''}{name}", roots),
            "file": file_attr,
            "line": line,
            "summary": sanitize(src.get("summary", ""), roots),
            "ids": src.get("ids", []),
            "outcome": outcome,
            "message": sanitize(_first_line(message), roots) if outcome not in ("passed",) else "",
            "strict_xfail": bool(src.get("strict")),
            "xfail_reason": sanitize(src.get("reason", ""), roots),
            "time": round(float(case.get("time") or 0.0), 3),
        })
    counts = {}
    for t in tests:
        counts[t["outcome"]] = counts.get(t["outcome"], 0) + 1
    record = {
        "schema": SCHEMA,
        "repo": args.repo,
        "name": args.repo.split("/")[-1],
        "ref": args.ref,
        "sha": args.sha,
        "run_url": args.run_url if args.run_url and _url_ok(args.run_url) else "",
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "counts": counts,
        "total": len(tests),
        "requirements": requirements,
        "tests": tests,
    }
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=1, sort_keys=True), encoding="utf-8")
    return 0


# --------------------------------------------------------------------------- analysis

RESULT_WORDS = {
    "passed": "pass",
    "failed": "fail",
    "error": "error",
    "skipped": "skipped",
    "xfailed": "expected fail",
    "xpassed_strict": "unexpected pass",
}


def requirement_rows(record):
    """One row per requirement ID: defined in a spec, cited by a test, or both."""
    by_id = {}
    for t in record["tests"]:
        for ident in t["ids"]:
            if "-TC-" in ident:
                continue
            by_id.setdefault(ident, []).append(t)
    defs = record.get("requirements", {})
    rows = []
    for ident in sorted(set(defs) | set(by_id)):
        tests = by_id.get(ident, [])
        outcomes = {t["outcome"] for t in tests}
        if not tests:
            result = "no test cites it"
        elif outcomes & {"failed", "error", "xpassed_strict"}:
            result = "fail"
        elif outcomes == {"xfailed"} and all(t["strict_xfail"] for t in tests):
            result = "open deviation"
        elif "passed" in outcomes and outcomes <= {"passed", "skipped", "xfailed"}:
            result = "pass" if outcomes == {"passed"} else "pass, with open deviation" \
                if "xfailed" in outcomes else "pass (some skipped)"
        else:
            result = ", ".join(sorted(RESULT_WORDS.get(o, o) for o in outcomes))
        rows.append({
            "id": ident,
            "title": defs.get(ident, {}).get("title", ""),
            "doc": defs.get(ident, {}).get("doc", ""),
            "defined": ident in defs,
            "tests": tests,
            "result": result,
        })
    return rows


def deviation_rows(record):
    """The strict-xfail gap trackers: each is a documented, self-closing deviation."""
    rows = []
    for t in record["tests"]:
        if not t["strict_xfail"]:
            continue
        if t["outcome"] == "xfailed":
            state = "open (fails as expected)"
        elif t["outcome"] == "xpassed_strict":
            state = "closing: the feature now passes; remove the tracker"
        elif t["outcome"] == "skipped":
            state = "not run in this CI (skipped)"
        else:
            state = RESULT_WORDS.get(t["outcome"], t["outcome"])
        rows.append({"test": t, "state": state,
                     "ids": [i for i in t["ids"] if "-TC-" not in i]})
    return rows


def front_page_facts(records, missing=(), safety=None):
    """Every number the front page shows (EVIDSITE1), read from the same records as the
    tables. A repository with no record, or no trace document, is None: the page reads it
    as no record, never as zero."""
    repos = []
    for r in records:
        rows = requirement_rows(r)
        defined = [x for x in rows if x["defined"]]
        results = {}
        for x in rows:
            if x["tests"]:
                results[x["result"]] = results.get(x["result"], 0) + 1
        repos.append({
            "name": r["name"],
            "record": True,
            "sha": r.get("sha", ""),
            "run_url": r.get("run_url", ""),
            "total": r["total"],
            "counts": dict(r["counts"]),
            "defined": len(defined),
            "cited": sum(1 for x in rows if x["tests"]),
            "uncited": sum(1 for x in rows if not x["tests"]),
            "cited_undefined": sum(1 for x in rows if x["tests"] and not x["defined"]),
            "results": results,
            "deviations": len(deviation_rows(r)),
        })
    repos += [{"name": name, "record": None} for name, _ in missing]
    trace = (safety or {}).get("trace_states")
    return {"repos": repos,
            "trace": {"rows": sum(trace.values()), "by_state": trace} if trace is not None else None}


def blob_url(record, test):
    if not (record.get("repo") and record.get("sha")):
        return ""
    anchor = f"#L{test['line']}" if test.get("line") else ""
    return f"https://github.com/{record['repo']}/blob/{record['sha']}/{test['file']}{anchor}"


def _counts_line(record):
    c = record["counts"]
    order = ("passed", "failed", "error", "xfailed", "xpassed_strict", "skipped")
    parts = [f"{c[k]} {RESULT_WORDS[k]}" for k in order if c.get(k)]
    return f"{record['total']} tests: " + ", ".join(parts) if parts else "no tests"


# --------------------------------------------------------------------------- summary

def _md(text):
    return (text or "").replace("|", "\\|").replace("\n", " ")


def summary(args):
    record = json.loads(pathlib.Path(args.record).read_text(encoding="utf-8"))
    out = [f"## Test evidence: {record['name']}", "",
           f"`{record['ref']}` @ `{record['sha'][:10]}`. {_counts_line(record)}.", ""]
    rows = requirement_rows(record)
    cited = [r for r in rows if r["tests"]]
    out += ["### Requirement-ID tests", ""]
    if cited:
        out += [f"{len(cited)} requirement IDs are cited by tests "
                f"({sum(1 for r in rows if not r['tests'])} defined in a spec but cited by none).", "",
                "| Requirement | Result | Tests |", "|---|---|---|"]
        for r in cited:
            links = ", ".join(f"[`{_md(t['nodeid'].split('::')[-1])}`]({blob_url(record, t)})"
                              for t in r["tests"])
            out.append(f"| `{r['id']}` | {r['result']} | {links} |")
    else:
        out.append("No requirement IDs are cited in this suite's tests yet.")
    out += ["", "### Strict-xfail gap trackers (deviation register)", ""]
    devs = deviation_rows(record)
    if devs:
        out += ["| Test | Requirement | State | Reason |", "|---|---|---|---|"]
        for d in devs:
            t = d["test"]
            out.append(f"| [`{_md(t['nodeid'].split('::')[-1])}`]({blob_url(record, t)}) | "
                       f"{', '.join(f'`{i}`' for i in d['ids']) or '-'} | {d['state']} | "
                       f"{_md(t['xfail_reason'])} |")
    else:
        out.append("No strict-xfail gap trackers in this suite.")
    failing = [t for t in record["tests"] if t["outcome"] in ("failed", "error", "xpassed_strict")]
    if failing:
        out += ["", f"### Failing ({len(failing)})", ""]
        for t in failing[:50]:
            out.append(f"- [`{_md(t['nodeid'])}`]({blob_url(record, t)}): {_md(t['message'])}")
    out += ["", "_" + STANDING_TEXT + "_", ""]
    sys.stdout.write("\n".join(out))
    return 0


# --------------------------------------------------------------------------- page

# EVIDSITE1: the house look (Design's board, 2026-12-31, in the Slate direction). The :root
# block is the token set; no colour literal appears outside it.
CSS = """
:root{--surface-base:#101823;--surface-panel:#16202c;--surface-raised:#1d2836;--line:#2c3a4b;
--ink:#f3ead2;--ink-2:#c9bea3;--muted:#8a8170;--accent:#8db7ff;
--radius-control:4px;--radius-card:6px;--line-w:2px;--state-valid:#00ff00;--state-warning:#ff0000;
--font-text:"B612",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
--font-data:"B612 Mono",ui-monospace,"SF Mono",Menlo,Consolas,monospace;
--s1:4px;--s2:8px;--s3:12px;--s4:16px;--s5:24px;--s6:32px;--s7:48px}
*{box-sizing:border-box}
body{margin:0;background:var(--surface-base);color:var(--ink);font:15px/1.5 var(--font-text)}
a{color:var(--ink);text-decoration-color:var(--muted);text-underline-offset:3px}
a:hover,a:focus-visible{text-decoration-color:var(--accent)}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.label{font-size:12px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--ink-2)}
.muted{color:var(--ink-2)}
code,.data{font-family:var(--font-data)}
header{background:var(--surface-panel);border-bottom:var(--line-w) solid var(--line)}
.bar{max-width:1180px;margin:0 auto;padding:var(--s3) var(--s5);display:flex;flex-wrap:wrap;align-items:baseline;gap:var(--s2) var(--s6)}
.site{font-weight:700;text-decoration:none;font-size:16px;white-space:nowrap}
.site .label{display:block;font-size:11px}
nav ul{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:var(--s1) var(--s4)}
nav a{display:inline-block;padding:var(--s1) 0;text-decoration:none;color:var(--ink-2);font-size:14px;border-bottom:var(--line-w) solid transparent}
nav a[aria-current]{color:var(--ink);border-bottom-color:var(--accent)}
main{max-width:1180px;margin:0 auto;padding:var(--s5)}
h1{font-size:26px;line-height:1.25;margin:var(--s2) 0 var(--s2);letter-spacing:.01em}
h2{margin:0 0 var(--s3)}
.prov{color:var(--ink-2);font-size:13px;margin:0 0 var(--s5)}
.prov code{color:var(--ink)}
.back{display:inline-block;font-size:14px;color:var(--ink-2);margin:0 0 var(--s2)}
.notice{background:var(--surface-raised);border:var(--line-w) solid var(--line);border-radius:var(--radius-card);padding:var(--s4);color:var(--ink);font-size:14px}
.notice p{margin:0}
.notice .label{display:block;margin-bottom:var(--s2)}
.notice.slim{font-size:13px;padding:var(--s3) var(--s4);margin:0 0 var(--s5);color:var(--ink-2)}
.notice.slim .label{display:inline;margin-right:var(--s2)}
.notice.slim p{display:inline}
.st{font-family:var(--font-data);font-weight:700;font-size:12px;letter-spacing:.04em;text-transform:uppercase;white-space:nowrap}
.st::before{content:"";display:inline-block;width:.75em;height:.75em;margin-right:.45em;border-radius:2px;vertical-align:-1px;box-sizing:border-box}
.st.pass::before{background:var(--state-valid)}
.st.fail::before{background:var(--state-warning)}
.st.open::before{border:2px solid var(--ink)}
.st.part::before{background:linear-gradient(135deg,var(--state-valid) 50%,transparent 50%);border:2px solid var(--state-valid)}
.st.skip::before{border:2px solid var(--muted)}
.st.xfail::before{border:2px solid var(--ink-2);background:linear-gradient(135deg,transparent 40%,var(--ink-2) 40%,var(--ink-2) 60%,transparent 60%)}
.st.none::before{border:2px dashed var(--muted)}
.st.none{color:var(--ink-2)}
footer{border-top:var(--line-w) solid var(--line);margin-top:var(--s7);padding-top:var(--s4);color:var(--ink-2);font-size:13px}
.top{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:var(--s5);align-items:start}
.top aside{position:sticky;top:var(--s4)}
section.block{background:var(--surface-panel);border:var(--line-w) solid var(--line);border-radius:var(--radius-card);padding:var(--s4);margin-bottom:var(--s4)}
.block h2{display:flex;justify-content:space-between;gap:var(--s3);align-items:baseline;flex-wrap:wrap}
.block h2 a{font-size:13px;font-weight:400;letter-spacing:0;text-transform:none;color:var(--ink-2)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:var(--s2)}
.tile{display:flex;flex-direction:column;gap:var(--s1);background:var(--surface-raised);border:var(--line-w) solid var(--line);border-radius:var(--radius-control);padding:var(--s3);text-decoration:none;min-height:96px}
.tile:hover,.tile:focus-visible{border-color:var(--accent)}
.tile.wide{grid-column:1/-1}
.n{font-family:var(--font-data);font-weight:700;font-size:30px;line-height:1.1;color:var(--ink)}
.n.word{font-size:18px;line-height:1.35;color:var(--ink-2)}
.tile .what{font-size:13px;color:var(--ink-2);line-height:1.35}
.tile .st{white-space:normal}
.repo+.repo{margin-top:var(--s4)}
.repo h3{margin:0 0 var(--s1);font-size:16px}
.repo .at{font-size:12px;color:var(--ink-2);margin:0 0 var(--s2)}
.repo .tiles{grid-template-columns:repeat(4,minmax(0,1fr))}
.repo .tile{min-height:80px;padding:var(--s2) var(--s3)}
.repo .n{font-size:24px}
.chain{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:var(--s5)}
.chain li{position:relative;background:var(--surface-raised);border:var(--line-w) solid var(--line);border-radius:var(--radius-control);padding:var(--s3)}
.chain li+li::before{content:"\\2192";position:absolute;left:calc(-1 * var(--s5));width:var(--s5);text-align:center;top:50%;transform:translateY(-50%);color:var(--ink-2);font-size:18px}
.chain .k{display:block;margin-bottom:var(--s1)}
.chain .eg{display:block;font-size:12px;color:var(--ink-2);margin-top:var(--s1)}
.walk{margin:var(--s4) 0 0;font-size:14px}
.docs{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(3,1fr);gap:var(--s2)}
.docs li{background:var(--surface-raised);border:var(--line-w) solid var(--line);border-radius:var(--radius-control);padding:var(--s3);font-size:13px;color:var(--ink-2)}
.docs a{display:block;font-size:15px;font-weight:700;color:var(--ink);margin-bottom:var(--s1)}
.intro{color:var(--ink-2);font-size:14px;max-width:72ch;margin:0 0 var(--s4)}
.jump{display:flex;flex-wrap:wrap;gap:var(--s2);margin:0 0 var(--s4);padding:0;list-style:none}
.jump a{display:inline-flex;gap:var(--s2);align-items:baseline;background:var(--surface-raised);border:var(--line-w) solid var(--line);border-radius:var(--radius-control);padding:var(--s1) var(--s3);text-decoration:none;font-size:13px}
.jump b{font-family:var(--font-data)}
main h2{font-size:12px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--ink-2);border-bottom:var(--line-w) solid var(--line);padding-bottom:var(--s1);margin:var(--s6) 0 var(--s3)}
main .block h2{border:0;padding:0;margin:0 0 var(--s3)}
main h3{font-size:16px;margin:var(--s5) 0 var(--s2)}
table{width:100%;border-collapse:separate;border-spacing:0;background:var(--surface-panel);border:var(--line-w) solid var(--line);border-radius:var(--radius-card);overflow:hidden;font-size:14px;margin-bottom:var(--s4)}
th,td{padding:var(--s2) var(--s3);text-align:left;vertical-align:top;border-bottom:1px solid var(--line)}
tr:last-child td{border-bottom:0}
th{background:var(--surface-raised);font-size:12px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--ink-2)}
td code{font-size:13px;overflow-wrap:anywhere}
.sub{display:block;font-size:12px;color:var(--ink-2)}
tr:target td{background:var(--surface-raised)}
.empty{background:var(--surface-panel);border:var(--line-w) dashed var(--line);padding:var(--s3) var(--s4);border-radius:var(--radius-card);color:var(--ink-2)}
details{margin:var(--s2) 0}
summary{cursor:pointer}
.unlisted{border-bottom:1px dotted var(--ink-2)}
details.more{margin:var(--s1) 0 0}
details.more summary{font-size:12px;color:var(--ink-2)}
.tgt{display:block}
@media (max-width:760px){
 main{padding:var(--s4)} .bar{padding:var(--s3) var(--s4)} h1{font-size:21px}
 .top{grid-template-columns:1fr}.top aside{position:static;order:-1}
 .tiles{grid-template-columns:repeat(2,minmax(0,1fr))}
 .tiles.three{grid-template-columns:repeat(3,minmax(0,1fr))}
 .tile{min-height:84px;padding:var(--s2)}
 .n{font-size:24px}
 .repo .tiles{grid-template-columns:repeat(2,minmax(0,1fr))}
 .chain{grid-template-columns:1fr;gap:var(--s4)}
 .chain li+li::before{content:"\\2193";left:0;right:0;width:auto;top:calc(-1 * var(--s4));transform:translateY(-12%)}
 .docs{grid-template-columns:1fr}
 table.cards,table.cards tbody,table.cards tr,table.cards td{display:block}
 table.cards{border:0;background:none}
 table.cards tr.head{display:none}
 table.cards tr{background:var(--surface-panel);border:var(--line-w) solid var(--line);border-radius:var(--radius-card);margin-bottom:var(--s2);padding:var(--s2) 0}
 table.cards td{border:0;padding:var(--s1) var(--s3)}
 table.cards td[data-k]::before{content:attr(data-k);display:block;font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--ink-2)}
}
"""


def _e(text):
    return html.escape(text or "", quote=True)


def _n(value):
    """A count as the page prints it; None (no record) never prints as a number."""
    return f"{value:,}" if isinstance(value, int) else ""


def _result_kind(result):
    """The marker a requirement result carries: pass, part, fail, open, xfail or skip."""
    if result == "pass":
        return "pass"
    if result.startswith("pass"):
        return "part"
    if result == "open deviation":
        return "xfail"
    if result == "no test cites it":
        return "open"
    if result == "skipped":
        return "skip"
    return "fail"


def _result_word(result):
    return "open" if result == "no test cites it" else result


def _result_anchor(result):
    """The requirements page's filter anchor for a result: #pass, #fail, #open, ..."""
    return "open" if result == "no test cites it" else _slug(result)


def _state_kind(state):
    if state.startswith("open"):
        return "xfail"
    return "skip" if state.startswith("not run") else "fail"


def _st(kind, word):
    return f'<span class="st {kind}">{_e(word)}</span>'


def _test_link(record, test):
    label = test["nodeid"].split("::")[-1]
    url = blob_url(record, test)
    title = _e(test["nodeid"])
    return f'<a href="{_e(url)}" title="{title}"><code>{_e(label)}</code></a>' if url else f"<code>{_e(label)}</code>"


def _commit(record):
    sha = record.get("sha", "")
    if not sha:
        return "unknown commit"
    if not record.get("repo"):
        return f"<code>{_e(sha[:10])}</code>"
    return f'<a href="https://github.com/{_e(record["repo"])}/commit/{_e(sha)}"><code>{_e(sha[:10])}</code></a>'


def _run_link(record, text="CI run"):
    return f'<a href="{_e(record["run_url"])}">{_e(text)}</a>' if record.get("run_url") else ""


def tests_href(name):
    return f"tests-{name}.html"


REQUIREMENTS_HTML = "requirements.html"
SIM_HTML = "simulated-flights.html"
TESTED_WHERE_HTML = "tested-where.html"

# The nav label and the front page's one-line description of each safety page.
SAFETY_SHORT = {
    "hazard_assessment.html": ("Hazards", "each function, how it can fail, the worst credible effect, "
                               "and what is still open"),
    "autopilot_trim_trace.html": ("Autopilot trace", "requirements for an autopilot and trim system "
                                  "traced from FAA sources to design and test"),
    "tool_inventory.html": ("Tools", "each tool that produces or checks what ships, and what would "
                            "catch its errors"),
}

# Where a repository's own requirement IDs are tracked while it has none (CERT9b).
REQ_ID_ISSUES = {"fix-gateway": ("CERT9b", "https://github.com/billmallard/fix-gateway/issues/303",
                                 "fix-gateway#303")}


def _site_order(pages):
    """The safety pages in the order the nav and the front page show them."""
    order = list(SAFETY_SHORT)
    return sorted(pages, key=lambda p: order.index(p["href"]) if p["href"] in order else len(order))


def nav_items(records, pages):
    """(href, label) for the link bar every page of the site carries."""
    items = [("index.html", "Overview"), (REQUIREMENTS_HTML, "Requirements")]
    items += [(tests_href(r["name"]), f"Tests: {r['name']}") for r in records]
    items.append((SIM_HTML, "Simulated flights"))
    items += [(p["href"], SAFETY_SHORT.get(p["href"], (p["title"],))[0]) for p in _site_order(pages)]
    return items


def _provenance(records, missing):
    parts = [f"{_e(r['name'])} <code>{_e(r.get('sha', '')[:7] or 'unknown commit')}</code>"
             + (f" on <code>{_e(r['ref'])}</code>" if r.get("ref") else "") for r in records]
    parts += [f"{_e(name)} (no record)" for name, _ in missing]
    return ", ".join(parts) or "no CI run"


def _shell(title, current, nav, records, missing, body, *, notice, sim=None, generated="", style="",
           prov=""):
    """One page of the site: header and nav, the heading, the provenance line, the notice
    plate, the body, and the footer naming the source records."""
    gen = generated or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    front = current == "index.html"
    h = ["<!doctype html><html lang=en><head><meta charset=utf-8>",
         '<meta name=viewport content="width=device-width,initial-scale=1">',
         f"<title>{_e(title)}</title>",
         f"<style>{CSS}{style}</style></head><body>",
         '<header><div class=bar><a class=site href="index.html"><span class=label>Test evidence</span>'
         "pyEfis and FIX-Gateway</a>",
         '<nav aria-label="Pages"><ul>'
         + "".join(f'<li><a href="{_e(href)}"{" aria-current=page" if href == current else ""}>{_e(label)}</a></li>'
                   for href, label in nav)
         + "</ul></nav></div></header>",
         "<main>"]
    if not front:
        h.append('<a class=back href="index.html">&larr; Overview</a>')
    h.append(f"<h1>{_e(title)}</h1>")
    h.append(f"<p class=prov>{prov}</p>" if prov else
             f"<p class=prov>Generated <span class=data>{_e(gen)}</span> from the CI runs of "
             f"{_provenance(records, missing)}. Nothing here is written by hand."
             + (" Every count in a tile links to the rows it counts." if front else "") + "</p>")
    if not front:
        h.append(f'<div class="notice slim" id=standing-text><span class=label>Read this first</span>'
                 f"<p>{notice}</p></div>")
    h += body
    links = [f'<a href="{_e(r["name"])}.json">{_e(r["name"])}.json</a>' for r in records]
    if sim:
        links.append(f'<a href="{SIM_FILE}">{SIM_FILE}</a>')
    runs = [f"{_e(r['name'])} {_commit(r)}" + (f" ({_run_link(r, 'run')})" if r.get("run_url") else "")
            for r in records]
    h.append(f"<footer>Generated <span class=data>{_e(gen)}</span> from these CI runs: "
             f"{', '.join(runs) or 'none'}. Nothing here is written by hand. Source records: "
             f"{', '.join(links) or 'none'}. Generator: <code>tools/verification_report.py</code> in "
             "billmallard/pyEfis.</footer>")
    h.append("</main></body></html>")
    return "\n".join(h)


def _tile(href, count, kind, word, what="", wide=False):
    """One count: the number (or "no record"), its marker and word, and what it counts.
    Every tile is the same size and weight, whatever it counts."""
    num = (f"<span class=n>{_n(count)}</span>" if isinstance(count, int)
           else f"<span class='n word'>{_e(count or 'no record')}</span>")
    if count is None:
        kind = "none"
        href = href if href.startswith("#") else href.split("#")[0]   # the page's empty state
    what = f"<span class=what>{_e(what)}</span>" if what else ""
    mark = _st(kind, word) if kind else f"<span class=what>{_e(word)}</span>"
    cls = "tile wide" if wide else "tile"
    return f'<a class="{cls}" href="{_e(href)}">{num}{mark}{what}</a>'


def _block(label, link, tiles, cls="tiles"):
    head = f'<a href="{_e(link[0])}">{_e(link[1])}</a>' if link else ""
    return (f"<section class=block><h2><span class=label>{_e(label)}</span>{head}</h2>"
            f'<div class="{cls}">' + "".join(tiles) + "</div></section>")


def _fail_count(counts):
    return sum(counts.get(k, 0) for k in ("failed", "error", "xpassed_strict"))


# A flight's verdict from fix-gateway's gate, in the page's words, and its marker.
SIM_VERDICT_WORDS = {
    "PASS": "pass",
    "FAIL": "fail",
    "XFAIL": "expected fail (open finding)",
    "XPASS": "unexpected pass (open finding to close)",
}


def _sim_kind(verdict):
    return {"PASS": "pass", "XFAIL": "xfail"}.get(verdict, "fail")


def _sim_anchor(verdict):
    return {"PASS": "pass", "FAIL": "fail"}.get(verdict, "open")


def _filter_css(anchors, scope):
    """CSS :target filtering, no script: a jump link to #a hides every row of ``scope``
    that is not of kind a. The targets are empty elements placed before ``scope``."""
    return "".join(f"#{a}:target~{scope} tr.row:not(.k-{a}){{display:none}}" for a in anchors)


def _active_chip_css(anchors):
    """The jump-strip chip of the filter that is on gets the accent outline."""
    return "".join(f'#{a}:target~* a[href="#{a}"]{{border-color:var(--accent)}}' for a in anchors)


def _targets(anchors):
    return "".join(f"<i class=tgt id={a}></i>" for a in anchors)


# Links into the single page the site used to be (index.html#...), and where each now lives.
_OLD_ANCHORS = {"requirements": REQUIREMENTS_HTML, "deviations": REQUIREMENTS_HTML + "#deviations",
                "sim": SIM_HTML, "tested-where": TESTED_WHERE_HTML}


def _redirect_script(records):
    """index.html#<old anchor> -> its new page; a requirement row (#<repo>-<ID>) and a
    flight (#sim-<name>) keep their anchor on the page that now holds them."""
    table = dict(_OLD_ANCHORS)
    if records:
        table["tests"] = tests_href(records[0]["name"])
    repos = [r["name"] + "-" for r in records]
    return ("<script>(function(){var h=decodeURIComponent(location.hash.slice(1));"
            "if(!h||document.getElementById(h))return;"
            f"var m={json.dumps(table)},p={json.dumps(repos)},t=m[h];"
            "if(!t&&h.indexOf('sim-')===0)t='" + SIM_HTML + "#'+h;"
            "if(!t)for(var i=0;i<p.length;i++)if(h.indexOf(p[i])===0)t='" + REQUIREMENTS_HTML + "#'+h;"
            "if(t)location.replace(t)})()</script>")


def render_page(records, missing=(), safety=None, sim=None, generated="", walk=False):
    """The front page: what is required, what is tested, what is open, and how the pieces
    connect. Every number is from front_page_facts() and links to its rows; a missing
    record reads "no record". No table rows: those live on the table pages."""
    safety = safety or {"pages": [], "hazards_by_id": {}}
    facts = front_page_facts(records, missing, safety)
    nav = nav_items(records, safety["pages"])
    by_name = {r["name"]: r for r in records}
    body = ['<div class=top><div id=sources>']

    for repo in facts["repos"]:
        name = repo["name"]
        if repo["record"] is None:
            body.append(_block(f"Requirements in the {name} specs", None, [
                _tile("#sources", None, "none", "requirements",
                      "its CI has not published a record on the branch this page tracks", wide=True)]))
            continue
        if not repo["defined"]:
            issue = REQ_ID_ISSUES.get(name)
            what = (f"its tests cite {repo['cited']} requirement ID{'s' if repo['cited'] != 1 else ''} "
                    "that no spec in this repository defines" if repo["cited"]
                    else "its tests cite no requirement of their own")
            if issue:
                what += f"; tracked in {issue[2]}"
            href = issue[1] if issue else tests_href(name)
            body.append(_block(f"Requirements in the {name} specs",
                               (href, issue[2]) if issue else None,
                               [_tile(href, "none defined yet", "open", "open", what, wide=True)]))
            continue
        ids = repo["defined"] + repo["cited_undefined"]
        what = (f"{_n(repo['defined'])} defined in a spec, {_n(repo['cited_undefined'])} cited by a test only"
                if repo["cited_undefined"] else "defined in the specs")
        body.append(_block(f"Requirements in the {name} specs", (REQUIREMENTS_HTML, "All requirements"), [
            _tile(f"{REQUIREMENTS_HTML}#{name}-all", ids, "", "requirement IDs", what),
            _tile(f"{REQUIREMENTS_HTML}#{name}-cited", repo["cited"], "pass", "tested", "cited by at least one test"),
            _tile(f"{REQUIREMENTS_HTML}#{name}-open", repo["uncited"], "open", "open", "cited by no test"),
        ], "tiles three"))
        results = dict(repo["results"])
        tiles = [_tile(f"{REQUIREMENTS_HTML}#{name}-{_result_anchor(res)}", results.pop(res, 0),
                       _result_kind(res), res) for res in ("pass", "fail")]
        tiles[1:1] = [_tile(f"{REQUIREMENTS_HTML}#{name}-{_result_anchor(res)}", n, _result_kind(res), res)
                      for res, n in sorted(results.items())]
        body.append(_block(f"Last result of the {_n(repo['cited'])} tested {name} requirements",
                           (f"{REQUIREMENTS_HTML}#{name}-cited", "Rows by result"), tiles,
                           "tiles three" if len(tiles) == 3 else "tiles"))

    runs = ["<section class=block><h2><span class=label>Test runs</span></h2>"]
    for repo in facts["repos"]:
        name = repo["name"]
        if repo["record"] is None:
            runs.append(f"<div class=repo><h3>{_e(name)}</h3><p class=at>no record: its CI has not "
                        "published a result on the branch this page tracks</p><div class=tiles>"
                        + "".join(_tile("#sources", None, "none", w) for w in
                                  ("pass", "fail", "skipped", "expected fail")) + "</div></div>")
            continue
        r, c, t = by_name[name], repo["counts"], tests_href(name)
        run = _run_link(r)
        runs.append(f'<div class=repo><h3><a href="{t}">{_e(name)}</a></h3><p class=at>{_n(repo["total"])} '
                    f"tests at {_commit(r)}{', ' + run if run else ''}</p><div class=tiles>"
                    + _tile(f"{t}#files", c.get("passed", 0), "pass", "pass")
                    + _tile(f"{t}#fail", _fail_count(c), "fail", "fail")
                    + _tile(f"{t}#skipped", c.get("skipped", 0), "skip", "skipped")
                    + _tile(f"{t}#xfail", c.get("xfailed", 0), "xfail", "expected fail")
                    + "</div></div>")
    body.append("".join(runs) + "</section>")

    trace = facts["trace"]
    trace_href = next((p["href"] for p in safety["pages"] if p["src"] == TRACE_SRC), "")
    if trace is not None:
        body.append(_block(f"Autopilot and trim: {_n(trace['rows'])} requirements traced from FAA sources",
                           (trace_href, "The trace"),
                           [_tile(f"{trace_href}#state-{_slug(s)}", n, _trace_kind(s), s)
                            for s, n in trace["by_state"].items()]))
    else:
        body.append(_block("Autopilot and trim: requirements traced from FAA sources", None,
                           [_tile("#sources", None, "none", "trace rows",
                                  "the trace document was not supplied to this build", wide=True)]))

    flights = (sim or {}).get("flights", [])
    verdicts = [f.get("verdict", "") for f in flights]
    devs = sum(repo.get("deviations", 0) for repo in facts["repos"] if repo["record"])
    body.append(_block("Also on record", None, [
        _tile(f"{SIM_HTML}#pass", verdicts.count("PASS") if sim else None, "pass", "flights pass",
              "flown in simulation through fix-gateway"),
        _tile(f"{SIM_HTML}#fail", verdicts.count("FAIL") if sim else None, "fail", "flights fail",
              "a check outside its tolerance"),
        _tile(f"{SIM_HTML}#open", sum(v not in ("PASS", "FAIL") for v in verdicts) if sim else None,
              "xfail", "open findings", "flights with a known gap not yet closed"),
        _tile(f"{REQUIREMENTS_HTML}#deviations", devs, "xfail", "known gaps",
              "the deviation register: strict expected-fail tests"),
        _tile(TESTED_WHERE_HTML, "no reports", "none", "tested where",
              "an empty table means no reports, not no problems"),
    ]))

    example = _chain_example(records, safety)
    hazard_href = next((p["href"] for p in safety["pages"] if p["hazards"]), "")
    total = sum(repo["total"] for repo in facts["repos"] if repo["record"])
    first_tests = tests_href(records[0]["name"]) if records else "#sources"
    chain = [("FAA source", trace_href or "#sources", "An advisory circular or rule",
              "the autopilot and trim trace cites each one" if trace_href else ""),
             ("Requirement", REQUIREMENTS_HTML, "What the software shall do",
              f"e.g. {example[0]}" if example else ""),
             ("Hazard row", hazard_href or "#sources", "How it can fail, how bad",
              f"e.g. {example[1]}" if example else ""),
             ("Test", first_tests, "Code that checks it", f"{_n(total)} tests"),
             ("Last result", REQUIREMENTS_HTML, "Pass, fail or open", "at the commit above")]
    body.append("<section class=block><h2><span class=label>How the pieces connect</span></h2><ol class=chain>"
                + "".join(f'<li><span class="label k">{_e(k)}</span><a href="{_e(href)}">{_e(text)}</a>'
                          + (f"<span class=eg>{_e(eg)}</span>" if eg else "") + "</li>"
                          for k, href, text, eg in chain) + "</ol>"
                + (f'<p class=walk><a href="{WALK_HTML}">Follow one requirement through every step: '
                   f"{WALK['id']}, the attitude-fail annunciation, from its FAA source to the display "
                   "before and after the failure</a></p>" if walk else "") + "</section>")

    if safety["pages"]:
        body.append("<section class=block id=safety><h2><span class=label>Documents</span></h2><ul class=docs>"
                    + "".join(f'<li><a href="{_e(p["href"])}">{_e(p["title"])}</a>'
                              f'{_e(SAFETY_SHORT.get(p["href"], ("", p["blurb"]))[1])}</li>'
                              for p in _site_order(safety["pages"])) + "</ul></section>")
    for name, why in missing:
        body.append(f"<p class=muted><b>{_e(name)}</b>: no published result yet. {_e(why)}</p>")
    body.append("</div>")
    body.append(f'<aside class=notice id=standing-text aria-label="Read this first"><span class=label>'
                f"Read this first</span><p>{_e(STANDING_TEXT)}</p></aside></div>")
    body.append(_redirect_script(records))
    return _shell("What this software is required to do, what has been tested, and what is still open",
                  "index.html", nav, records, missing, body, notice="", sim=sim, generated=generated)


def _trace_kind(state):
    s = state.lower()
    if s.startswith("shown"):
        return "pass"
    if s.startswith("partly"):
        return "part"
    if s.startswith("not shown"):
        return "open"
    return "skip"


def _chain_example(records, safety):
    """A real requirement that a hazard row cites and a passing test covers, for the
    chain's examples; None when there is none."""
    for r in records:
        for x in requirement_rows(r):
            rows = safety["hazards_by_id"].get(x["id"])
            if rows and x["result"] == "pass":
                return x["id"], rows[0]
    return None


def render_requirements(records, missing=(), safety=None, generated=""):
    """Requirements -> tests -> last result, then the deviation register. Each row keeps
    its id, <repo>-<ID>; the jump strip filters rows with CSS :target."""
    safety = safety or {"pages": [], "hazards_by_id": {}}
    hazards_by_id = safety["hazards_by_id"]
    hazard_href = next((p["href"] for p in safety["pages"] if p["hazards"]), "")
    all_rows = [(r, requirement_rows(r)) for r in records]
    n_rows = sum(len(rows) for _, rows in all_rows)
    devs = [(r, deviation_rows(r)) for r in records]
    n_devs = sum(len(d) for _, d in devs)
    targets = ["all"]
    # "All 354 (353 pyEfis, 1 fix-gateway)": the front page counts per repository.
    per_repo = (" (" + ", ".join(f"{_n(len(rows))} {_e(r['name'])}" for r, rows in all_rows) + ")"
                if len(all_rows) > 1 else "")
    body = ["<p class=intro>Each requirement links to the tests that cite it, at the exact commit that "
            "was run. A requirement defined in a spec that no test cites is listed too, as open.</p>"]
    strip = ('<ul class=jump aria-label="Show rows">'
             f'<li><a href="#all">All <b>{_n(n_rows)}</b>{per_repo}</a></li>'
             f'<li><a href="#deviations">{_st("xfail", "known gaps")}<b>{_n(n_devs)}</b></a></li></ul>')
    sections = []
    for r, rows in all_rows:
        name = r["name"]
        sections.append(f"<h2 id={_e(name)}>{_e(name)}: {_n(len(rows))} requirement IDs</h2>")
        if not rows:
            sections.append("<p class=empty>No requirement IDs are cited in this suite's tests yet, "
                            "and no spec defining them was supplied.</p>")
            continue
        counts = {}
        for x in rows:
            counts[x["result"]] = counts.get(x["result"], 0) + 1
        cited = sum(1 for x in rows if x["tests"])
        # The filter anchors are per repository (#pyEfis-open), so a count on the front page
        # and the rows it opens here are the same rows.
        jump = [f'<li><a href="#{name}-all">All <b>{_n(len(rows))}</b></a></li>',
                f'<li><a href="#{name}-cited">{_st("pass", "tested")}<b>{_n(cited)}</b></a></li>']
        shown = ["pass"] + sorted(k for k in counts if k not in ("pass", "fail", "no test cites it")) \
            + ["fail", "no test cites it"]
        for res in shown:
            jump.append(f'<li><a href="#{name}-{_result_anchor(res)}">{_st(_result_kind(res), _result_word(res))}'
                        f"<b>{_n(counts.get(res, 0))}</b></a></li>")
        targets += [f"{name}-all", f"{name}-cited"] + [f"{name}-{_result_anchor(res)}" for res in shown]
        # A page fact, above the strip, so it does not read as a caption for filtered rows.
        sections.append(f"<p class=muted>{_n(cited)} of {_n(len(rows))} requirement IDs are cited by at "
                        "least one test.</p>")
        sections.append(f'<ul class=jump aria-label="Show {_e(name)} rows">' + "".join(jump) + "</ul>")
        sections.append("<table class=cards><tr class=head><th>Requirement</th><th>Title (from the spec)</th>"
                         "<th>Tests</th><th>Last result</th></tr>")
        for x in rows:
            tests = _test_list(r, x["tests"])
            doc = (f'<span class=sub>{_e(x["doc"])}' if x["doc"]
                   else "<span class=sub>no spec definition found")
            hz = hazards_by_id.get(x["id"], [])
            if hz and hazard_href:
                doc += (" &middot; cited in hazard rows "
                        + ", ".join(f'<a href="{_e(hazard_href)}#{_e(z)}">{_e(z)}</a>' for z in hz))
            doc += "</span>"
            kinds = " ".join(f"k-{name}-{k}" for k in
                             ("all", _result_anchor(x["result"])) + (("cited",) if x["tests"] else ()))
            sections.append(f'<tr id="{_e(name)}-{_e(x["id"])}" class="row k-all {kinds}">'
                             f'<td><code>{_e(x["id"])}</code></td>'
                             f'<td data-k="Title">{_e(x["title"])}{doc}</td><td data-k="Tests">{tests}</td>'
                             f'<td data-k="Last result">{_st(_result_kind(x["result"]), _result_word(x["result"]))}</td></tr>')
        sections.append("</table>")
    body += [_targets(targets), strip, "<div class=reqs>"] + sections + ["</div>"]
    for name, why in missing:
        body.append(f"<h2>{_e(name)}</h2><p class=empty>{_st('none', 'no record')} {_e(why)}</p>")

    body.append(f"<h2 id=deviations>Deviation register: {_n(n_devs)} known "
                f"gap{'s' if n_devs != 1 else ''}</h2>")
    body.append("<p class=intro>Each entry is a known gap carried as a strict expected-failure test. It is "
                "expected to fail today; the day the feature lands the test passes, the CI run goes "
                "red, and the entry has to be closed on purpose. A test marked expected to fail, but not "
                "strict, is counted with its run, not here.</p>")
    for r, ds in devs:
        if not ds:
            continue
        body.append(f"<h3>{_e(r['name'])}</h3><table class=cards><tr class=head><th>Requirement</th>"
                    "<th>Test</th><th>Why it is open</th><th>State</th></tr>")
        for d in ds:
            body.append(f"<tr><td data-k=\"Requirement\">{'<br>'.join(f'<code>{_e(i)}</code>' for i in d['ids']) or '-'}</td>"
                        f'<td data-k="Test">{_test_link(r, d["test"])}</td>'
                        f'<td data-k="Why it is open">{_e(d["test"]["xfail_reason"])}</td>'
                        f'<td data-k="State">{_st(_state_kind(d["state"]), d["state"])}</td></tr>')
        body.append("</table>")
    if not n_devs:
        body.append("<p class=empty>No strict expected-failure gap trackers in the published runs.</p>")
    style = _filter_css(targets, ".reqs") + _active_chip_css(targets)
    return _shell("Requirements, their tests, and the last result", REQUIREMENTS_HTML,
                  nav_items(records, safety["pages"]), records, missing, body,
                  notice=_e(STANDING_TEXT), generated=generated, style=style)


TESTS_SHOWN = 3


def _test_list(record, tests):
    """A requirement's tests: the first TESTS_SHOWN, then the rest collapsed, so a row
    citing 88 tests stays one row (Design review, AER-9561)."""
    if not tests:
        return "<span class=muted>no test cites it</span>"
    links = [_test_link(record, t) for t in tests]
    shown = "<br>".join(links[:TESTS_SHOWN])
    if len(links) <= TESTS_SHOWN:
        return shown
    return (f"{shown}<details class=more><summary>and {len(links) - TESTS_SHOWN} more</summary>"
            + "<br>".join(links[TESTS_SHOWN:]) + "</details>")


def render_tests(record, records, missing=(), pages=(), generated=""):
    """Every test one repository's CI ran: the failing, expected-fail and skipped ones
    listed, then every test by file, collapsed."""
    r = record
    c = r["counts"]
    tests = r["tests"]

    def listing(anchor, title, outcomes, empty, with_message):
        rows = [t for t in tests if t["outcome"] in outcomes]
        h = [f"<h2 id={anchor}>{_e(title)}: {_n(len(rows))}</h2>"]
        if not rows:
            h.append(f"<p class=empty>{_e(empty)}</p>")
            return h
        h.append("<table class=cards><tr class=head><th>Test</th><th>Result</th><th>"
                 + ("Message" if with_message else "What it checks") + "</th></tr>")
        for t in rows:
            res = RESULT_WORDS.get(t["outcome"], t["outcome"])
            text = (t["message"] or t.get("xfail_reason", "")) if with_message else t["summary"]
            h.append(f'<tr><td>{_test_link(r, t)}</td><td data-k="Result">{_st(_outcome_kind(t["outcome"]), res)}</td>'
                     f'<td data-k="{"Message" if with_message else "What it checks"}">{_e(text)}</td></tr>')
        h.append("</table>")
        return h

    run = _run_link(r)
    jump = [f'<li><a href="#files">{_st("pass", "pass")}<b>{_n(c.get("passed", 0))}</b></a></li>',
            f'<li><a href="#fail">{_st("fail", "fail")}<b>{_n(_fail_count(c))}</b></a></li>',
            f'<li><a href="#skipped">{_st("skip", "skipped")}<b>{_n(c.get("skipped", 0))}</b></a></li>',
            f'<li><a href="#xfail">{_st("xfail", "expected fail")}<b>{_n(c.get("xfailed", 0))}</b></a></li>']
    body = [f"<p class=intro>{_n(r['total'])} tests, run at {_commit(r)}{' (' + run + ')' if run else ''} "
            f"on branch <code>{_e(r.get('ref', ''))}</code>, {_e(r.get('generated_utc', ''))}. "
            f"{_e(_counts_line(r))}.</p>",
            '<ul class=jump aria-label="Jump to">' + "".join(jump) + "</ul>"]
    body += listing("fail", "Failing", ("failed", "error", "xpassed_strict"), "No test failed in this run.", True)
    body += listing("xfail", "Expected to fail", ("xfailed",), "No test is expected to fail.", True)
    body += listing("skipped", "Skipped", ("skipped",), "No test was skipped.", True)
    body.append("<h2 id=files>Every test, by file</h2>")
    by_file = {}
    for t in tests:
        by_file.setdefault(t["file"], []).append(t)
    for f in sorted(by_file):
        ts = by_file[f]
        n_pass = sum(1 for t in ts if t["outcome"] == "passed")
        body.append(f"<details><summary><code>{_e(f)}</code> &middot; {n_pass} of {len(ts)} pass"
                    "</summary><table class=cards><tr class=head><th>Test</th><th>Result</th><th>What it checks</th></tr>")
        for t in ts:
            res = RESULT_WORDS.get(t["outcome"], t["outcome"])
            body.append(f'<tr><td>{_test_link(r, t)}</td><td data-k="Result">{_st(_outcome_kind(t["outcome"]), res)}</td>'
                        f'<td data-k="What it checks">{_e(t["summary"])}</td></tr>')
        body.append("</table></details>")
    return _shell(f"Every test: {r['name']}", tests_href(r["name"]), nav_items(records, pages),
                  records, missing, body, notice=_e(STANDING_TEXT), generated=generated)


def _outcome_kind(outcome):
    return {"passed": "pass", "skipped": "skip", "xfailed": "xfail"}.get(outcome, "fail")


def render_sim(sim):
    """The simulated flights: each flight fix-gateway's gate flew, its last result and the
    CI run, then every check with its tolerance. The empty state only with no record."""
    h = []
    if not sim:
        h.append("<div class=empty><p><b>No simulator results are published yet.</b> The "
                 "simulated-flight gate in fix-gateway's CI has not published a record on the "
                 "branch this page tracks.</p></div>")
        return h
    sha = sim.get("sha", "")
    repo = sim.get("repo", "")
    commit = (f'<a href="https://github.com/{_e(repo)}/commit/{_e(sha)}"><code>{_e(sha[:10])}</code></a>'
              if sha and repo else "unknown commit")
    run_url = sim.get("run_url", "")
    run = f'<a href="{_e(run_url)}">CI run</a>' if run_url else ""
    flights = sim.get("flights", [])
    h.append("<p class=intro>Each scripted flight profile, and each recorded X-Plane flight, is flown "
             "headless through the fix-gateway navigation engine in CI, and its checks compare the "
             "engine's output with a reference navigator inside a stated tolerance. A flight listed as "
             "an open finding is a known gap: it is expected to fail until the gap is closed.</p>")
    h.append(f'<p class=muted><b>{_e(sim.get("name") or repo)}</b>, branch <code>{_e(sim.get("ref", ""))}'
             f"</code>, commit {commit}{' &middot; ' + run if run else ''}, flown "
             f'{_e(sim.get("generated_utc", ""))}. {sim.get("passed", 0)} of {len(flights)} flights '
             "pass the gate.</p>")
    h.append(_targets(["pass", "fail", "open"]) + "<div class=flights>")
    h.append("<table class=cards><tr class=head><th>Profile</th><th>Last result</th><th>Checks</th><th>Run</th></tr>")
    for f in flights:
        checks = f.get("checks", [])
        n_ok = sum(1 for c in checks if c.get("result") == "pass")
        v = f.get("verdict", "")
        link = f'<a href="{_e(run_url)}">CI run</a>' if run_url else "-"
        h.append(f'<tr class="row k-{_sim_anchor(v)}"><td><a href="#sim-{_e(_slug(f.get("name", "")))}">'
                 f'<code>{_e(f.get("name"))}</code></a></td>'
                 f'<td data-k="Last result">{_st(_sim_kind(v), SIM_VERDICT_WORDS.get(v, v))}</td>'
                 f'<td data-k="Checks">{n_ok} of {len(checks)} pass</td><td data-k="Run">{link}</td></tr>')
    h.append("</table></div>")
    for f in flights:
        src = (f'<a href="https://github.com/{_e(repo)}/blob/{_e(sha)}/{_e(f.get("file", ""))}">'
               f'<code>{_e(f.get("file", ""))}</code></a>' if sha and repo else f'<code>{_e(f.get("file", ""))}</code>')
        v = f.get("verdict", "")
        h.append(f'<details id="sim-{_e(_slug(f.get("name", "")))}"><summary><code>{_e(f.get("name"))}</code> '
                 f"&middot; {_e(SIM_VERDICT_WORDS.get(v, v))}</summary>")
        h.append(f"<p class=muted>{src}: {_e(str(f.get('rows', '')))} rows, "
                 f"{_e(str(f.get('duration_s', '')))} s of flight.</p>")
        if f.get("open_finding"):
            h.append(f"<p>Open finding: {_e(f['open_finding'])}</p>")
        h.append("<table class=cards><tr class=head><th>Check</th><th>Tolerance</th><th>Result</th>"
                 "<th>Rows compared</th><th>Rows outside</th><th>Largest error</th><th>First failure</th></tr>")
        for c in f.get("checks", []):
            res = c.get("result", "")
            me = "" if c.get("max_err") is None else f"{c['max_err']:.4f}"
            h.append(f"<tr><td><code>{_e(c.get('check'))}</code></td><td data-k=\"Tolerance\">{_e(c.get('tolerance'))}</td>"
                     f'<td data-k="Result">{_st("pass" if res == "pass" else "fail", res)}</td>'
                     f'<td data-k="Rows compared">{_e(str(c.get("compared", "")))}</td>'
                     f'<td data-k="Rows outside">{_e(str(c.get("failed", "")))}</td>'
                     f'<td data-k="Largest error">{_e(me)}</td><td data-k="First failure">{_e(c.get("detail"))}</td></tr>')
        h.append("</table></details>")
    return h


def render_sim_page(records, missing=(), pages=(), sim=None, generated=""):
    return _shell("Simulated flights", SIM_HTML, nav_items(records, pages), records, missing,
                  render_sim(sim), notice=_e(STANDING_TEXT), sim=sim, generated=generated,
                  style=_filter_css(["pass", "fail", "open"], ".flights"))


def render_tested_where(records, missing=(), pages=(), generated=""):
    """CAP-806: honest empty state until the issue form exists."""
    body = ['<div class=empty><p><b>No hardware reports are published yet.</b></p>'
            "<p>This table is meant to list which builds have been run on which displays and "
            "computers, as reported by the people running them. It will fill from a "
            "&ldquo;Tested on my hardware&rdquo; issue form on the repositories, which does not "
            "exist yet. Until it does, this page has nothing to show here, and an empty table "
            "means exactly that: no reports, not no problems.</p></div>" + QUOTE_MARKER]
    return _shell("Tested where", TESTED_WHERE_HTML, nav_items(records, pages), records, missing,
                  body, notice=_e(STANDING_TEXT), generated=generated)


def render_site(records, missing=(), safety=None, sim=None, docs=None):
    """{file name: html} for the front page and every table page; with ``docs`` and the
    safety documents, the one-requirement walkthrough too (EVIDSITE2)."""
    gen = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    pages = (safety or {}).get("pages", [])
    walk = bool(docs and safety)
    files = {"index.html": render_page(records, missing, safety, sim, gen, walk=walk),
             REQUIREMENTS_HTML: render_requirements(records, missing, safety, gen),
             SIM_HTML: render_sim_page(records, missing, pages, sim, gen),
             TESTED_WHERE_HTML: render_tested_where(records, missing, pages, gen)}
    for r in records:
        files[tests_href(r["name"])] = render_tests(r, records, missing, pages, gen)
    if walk:
        files[WALK_HTML] = render_walk(records, docs, safety, missing, gen)
    return files


def public_record(record):
    """The record as the site publishes it: board ids dropped from every string that came
    from a test or a spec. The artifact the build job keeps is untouched."""
    for t in record.get("tests", []):
        for key in ("summary", "xfail_reason", "message"):
            t[key] = strip_board_ids(t.get(key, ""))
    for d in record.get("requirements", {}).values():
        d["title"] = strip_board_ids(d.get("title", ""))
    return record


# --------------------------------------------------------------------------- safety pages

# CERT18b: the hazard assessment and the tool inventory in docs/safety/, as pages of the
# site. (source file, page, one-line description for the index, hazard page?)
SAFETY_PAGES = (
    ("fha_avionics_stack.md", "hazard_assessment.html",
     "each function, how it can fail, the worst credible effect, the requirements cited against "
     "each failure, and what is still open. Each requirement ID the Requirements table lists "
     "links to its row there; the others are marked and listed at the end of the page.", True),
    ("tool_inventory.md", "tool_inventory.html",
     "each tool that produces or checks something the project ships to an aircraft, and whether "
     "anything independent of the tool would catch an error in its output.", False),
    ("autopilot_trim_trace.md", "autopilot_trim_trace.html",
     "each requirement the FAA's published material states for an autopilot or a trim system, "
     "the design feature that answers it, the test or bench evidence, and its state. Each source "
     "copy it names in sources/ links to that file in the repository.", False),
)

# A hazard-table row ID: PFD-2, GW-3, CAN-1, H1, O3.
_ROW_ID = re.compile(r"^[A-Z]{1,4}-?\d{1,3}$")


def _cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _row_id(cells):
    first = re.sub(r"[*`]", "", cells[0]) if cells else ""
    return first if _ROW_ID.match(first) else ""


def hazards_by_requirement(md_text):
    """Requirement ID -> the hazard rows that name it in a mitigation column ("Mitigating
    requirements", "Mitigation today"), in document order. An ID in another column, such
    as "Open", is not a mitigation of that row."""
    out = {}
    header = None
    for line in md_text.splitlines():
        if not line.lstrip().startswith("|"):
            header = None
            continue
        cells = _cells(line)
        if header is None:
            header = [i for i, c in enumerate(cells) if "mitigat" in c.lower()]
            continue
        row = _row_id(cells)
        if not row:
            continue
        for ident in RID.findall(" | ".join(cells[i] for i in header if i < len(cells))):
            if "-TC-" not in ident and row not in out.setdefault(ident, []):
                out[ident].append(row)
    return out


TRACE_SRC = "autopilot_trim_trace.md"


def trace_rows(md_text):
    """(row ID, state) for each trace row (RA-n, RT-n) in document order. The state is the
    State cell's first sentence: "Partly shown. The relay half is not built" is
    "Partly shown"."""
    out = []
    col = None
    for line in md_text.splitlines():
        if not line.lstrip().startswith("|"):
            col = None
            continue
        cells = _cells(line)
        if col is None:
            col = cells.index("State") if "State" in cells else -1
            continue
        if col < 0 or col >= len(cells) or not _row_id(cells):
            continue
        state = re.split(r"\.(?:\s|$)|\s\(", cells[col].replace("*", ""), maxsplit=1)[0].strip()
        if state:
            out.append((_row_id(cells), state))
    return out


def trace_states(md_text):
    """State -> how many trace rows carry it, in first-seen order."""
    out = {}
    for _, state in trace_rows(md_text):
        out[state] = out.get(state, 0) + 1
    return out


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _inline(text, link=None):
    """Markdown inline -> HTML: `code`, **bold**; with ``link``, each requirement ID
    outside a code span becomes ``link(ident)``."""
    spans = []

    def keep(m):
        spans.append(f"<code>{_e(m.group(1))}</code>")
        return f"\x00{len(spans) - 1}\x00"

    text = _e(re.sub(r"`([^`]+)`", keep, text))
    if link:
        text = RID.sub(lambda m: link(m.group(0)), text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    return re.sub("\x00(\\d+)\x00", lambda m: spans[int(m.group(1))], text)


def render_markdown(md_text, link=None):
    """The subset of Markdown the safety documents use, as HTML: headings, paragraphs,
    bullet and numbered lists, tables (a row whose first cell is a row ID gets that ID
    as its anchor) and rules. Returns (title, opening paragraph, body)."""
    lines = md_text.splitlines()
    title, opening, body = "", "", []
    i = 0
    para = []

    def flush():
        nonlocal opening
        if para:
            text = _inline(" ".join(para), link)
            if not opening and not body:
                opening = text
            else:
                body.append(f"<p>{text}</p>")
            para.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        m = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if not stripped:
            flush()
        elif m:
            flush()
            level, text = len(m.group(1)), m.group(2)
            if level == 1 and not title:
                title = re.sub(r"[*`]", "", text)
            else:
                body.append(f'<h{level} id="{_slug(text)}">{_inline(text, link)}</h{level}>')
        elif stripped == "---":
            flush()
            body.append("<hr>")
        elif stripped.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(_cells(lines[i]))
                i += 1
            body.append("<table><tr>" + "".join(f"<th>{_inline(c, link)}</th>" for c in rows[0]) + "</tr>")
            for cells in rows[1:]:
                if all(re.fullmatch(r":?-+:?", c) for c in cells):
                    continue
                row = _row_id(cells)
                anchor = f' id="{_e(row)}"' if row else ""
                body.append(f"<tr{anchor}>" + "".join(f"<td>{_inline(c, link)}</td>" for c in cells) + "</tr>")
            body.append("</table>")
            continue
        elif re.match(r"^([-*]|\d+\.)\s+", stripped):
            flush()
            tag = "ol" if stripped[0].isdigit() else "ul"
            items = []
            while i < len(lines):
                cur = lines[i]
                if re.match(r"^([-*]|\d+\.)\s+", cur.strip()) and not cur.startswith("  "):
                    items.append(re.sub(r"^([-*]|\d+\.)\s+", "", cur.strip()))
                elif cur.startswith("  ") and cur.strip() and items:
                    items[-1] += " " + cur.strip()
                else:
                    break
                i += 1
            body.append(f"<{tag}>" + "".join(f"<li>{_inline(t, link)}</li>" for t in items) + f"</{tag}>")
            continue
        else:
            para.append(stripped)
        i += 1
    flush()
    return title, opening, "\n".join(body)


def requirement_anchors(records):
    """Requirement ID -> its row on the index page (the first record that lists it)."""
    anchors = {}
    for r in records:
        for x in requirement_rows(r):
            anchors.setdefault(x["id"], f"{REQUIREMENTS_HTML}#{r['name']}-{x['id']}")
    return anchors


def _doc_source(records, rel, bare=False):
    """``rel`` in pyEfis, linked at the record's commit; ``bare`` drops the commit note and
    shows the name as written (relative to its document)."""
    rec = next((r for r in records if r.get("name") == "pyEfis" and r.get("sha")), None)
    shown = rel.split("/", 2)[-1] if bare else rel
    if not rec:
        return f"<code>{_e(shown)}</code>"
    url = f"https://github.com/{rec['repo']}/blob/{rec['sha']}/{rel}"
    if bare:
        return f'<a href="{_e(url)}"><code>{_e(shown)}</code></a>'
    return f'<a href="{_e(url)}"><code>{_e(rel)}</code></a> at commit <code>{_e(rec["sha"][:10])}</code>'


def render_safety_page(md_text, rel, records, pages, hazard=False, href=""):
    """One document from docs/safety/ as a page of the site. On the hazard page each
    requirement ID links to its row in the Requirements table on the index; an ID the
    index does not list is marked, and collected in a closing section."""
    anchors = requirement_anchors(records)
    cited = {}
    link = None
    if hazard:
        def link(ident):
            if "-TC-" in ident:
                return ident
            cited.setdefault(ident, None)
            if ident in anchors:
                return f'<a href="{_e(anchors[ident])}">{ident}</a>'
            return f'<span class=unlisted title="Not in the Requirements table on this site">{ident}</span>'

    title, opening, body = render_markdown(md_text, link)
    body = re.sub(r"<code>(sources/[\w.-]+)</code>",
                  lambda m: _doc_source(records, f"{pathlib.PurePosixPath(rel).parent}/{m.group(1)}", bare=True),
                  body)
    h = [body]
    if hazard:
        rows = hazards_by_requirement(md_text)
        unlisted = [i for i in cited if i not in anchors]
        h.append("<h2 id=unlisted>Requirements cited here that the Requirements table does not list</h2>")
        if unlisted:
            h.append("<p>The Requirements table on the test evidence page lists the requirement "
                     "IDs it can read from the pyEfis specs, and the IDs a test cites. The IDs "
                     "below are cited in this assessment but are not in that table, so they have "
                     "no row to link to. The <code>CFX-</code> IDs are defined in the CAN-FIX "
                     "specification, not in a pyEfis spec.</p>")
            h.append("<table><tr><th>Requirement</th><th>Hazard rows that cite it</th></tr>")
            for ident in sorted(unlisted):
                where = ", ".join(f'<a href="#{_e(z)}">{_e(z)}</a>' for z in rows.get(ident, [])) \
                    or "named in the text only"
                h.append(f"<tr><td><code>{_e(ident)}</code></td><td>{where}</td></tr>")
            h.append("</table>")
        else:
            h.append("<p class=empty>Every requirement cited above has a row in the Requirements "
                     "table.</p>")
    rows_by_state = {}
    for row, state in trace_rows(md_text) if rel.endswith(TRACE_SRC) else ():
        rows_by_state.setdefault(state, []).append(row)
    if rows_by_state:
        h.append("<h2 id=by-state>Rows by state</h2>")
        for state, rows in rows_by_state.items():
            h.append(f"<h3 id=state-{_slug(state)}>{_st(_trace_kind(state), state)} {len(rows)}</h3><p>"
                     + ", ".join(f'<a href="#{_e(z)}">{_e(z)}</a>' for z in rows) + "</p>")
    prov = (f"Rendered from {_doc_source(records, rel)}. The document in the repository is the "
            "source; CI regenerates this page from it.")
    return title, _shell(title, href, nav_items(records, pages), records, (), h, notice=opening, prov=prov)


def safety_site(safety_dir, records):
    """{file name: html} for the safety pages, plus the index's view of them. Raises
    FileNotFoundError when a document is missing: a site that silently lost its hazard
    page is worse than a failed deploy."""
    root = pathlib.Path(safety_dir)
    texts = {src: sanitize((root / src).read_text(encoding="utf-8")) for src, *_ in SAFETY_PAGES}
    pages = []
    for src, href, blurb, hazard in SAFETY_PAGES:
        title = next((ln[2:].strip() for ln in texts[src].splitlines() if ln.startswith("# ")), src)
        pages.append({"src": src, "href": href, "title": re.sub(r"[*`]", "", title),
                      "blurb": blurb, "hazards": hazard})
    files = {}
    hazards_by_id = {}
    for p in pages:
        _, files[p["href"]] = render_safety_page(texts[p["src"]], f"docs/safety/{p['src']}",
                                                 records, pages, p["hazards"], p["href"])
        if p["hazards"]:
            hazards_by_id = hazards_by_requirement(texts[p["src"]])
    return files, {"pages": pages, "hazards_by_id": hazards_by_id,
                   "trace_states": trace_states(texts[TRACE_SRC]), "texts": texts}


# --------------------------------------------------------------------------- one requirement, end to end

# EVIDSITE2: one requirement followed from its FAA source to a picture. The requirement, the
# hazard rows, the tests, the result and the commit are read from docs/ and the CI record at
# render time; the FAA quotations and the sentences that join the steps are fixed here.
# tests/tools/test_verification_report.py fails if a link named here disappears.
WALK_HTML = "ai-ann-001.html"
WALK = {
    "id": "AI-ANN-001",
    "spec": "ai_widget_spec.md",
    "hazard_src": "fha_avionics_stack.md",
    "hazard_rows": ("PFD-1", "PFD-2"),
    "named_test": "test_ai_cat_attitude_fail_shows_fail_scene",
    # PFD-2's mitigation cell, the words the "not covered" step rests on.
    "limit_words": "act only when the flags are set",
    "images": "images/aer9581_evidsite2",
    "before": "before.png",
    "after": "after.png",
}
WALK_ASSETS = "ai-ann-001"

AC_25_11B = "https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC_25-11B.pdf"
# One entry per source the spec's Cite cell names for the requirement, matched by ``cite``.
WALK_SOURCES = (
    {"cite": "4.6.4",
     "doc": "AC 25-11B, Electronic Flight Displays (10/07/14)",
     "where": "paragraph 4.6.4: page 4-5, page 25 of the PDF",
     "url": AC_25_11B,
     "quote": ("There should be a means to detect the loss or erroneous primary flight information, "
               "either as a result of a display system failure or the failure of an associated sensor. "
               "When loss or malfunction of primary flight information is detected, the means used to "
               "indicate the lost or erroneous information should ensure that the erroneous information "
               "will not be used by the flightcrew (for example, removal of the information from the "
               "display or placement of an \u201cX\u201d through the failed display).",),
     "says": "What the display does once a failure is detected: take the attitude away or mark it, so "
             "it is not flown. This is the paragraph the requirement carries out. Its first sentence, "
             "detecting the failure, is not this requirement's: see the last section."},
    {"cite": "Table 4-1",
     "doc": "AC 25-11B, Electronic Flight Displays (10/07/14)",
     "where": "Table 4-1, Example Safety Objectives for Attitude Failure Conditions: page 4-7, "
              "page 27 of the PDF",
     "url": AC_25_11B,
     "quote": ("Loss of all attitude displays, including standby display: Catastrophic",
               "Loss of all primary attitude displays: Major – Hazardous",
               "Display of misleading attitude information on one primary display: Hazardous"),
     "says": "How bad a failure of attitude is, on a transport airplane with two primary displays and "
             "a standby. It does not say how a failure is shown."},
    {"cite": "6.2.1.7",
     "doc": "AC 25-11B, Electronic Flight Displays (10/07/14)",
     "where": "paragraph 6.2.1.7: page 6-2, page 51 of the PDF",
     "url": AC_25_11B,
     "quote": ("Failure flags should be presented in the location of the information they reference "
               "or replace.",),
     "says": "Where the failure is shown: in place of the attitude it removes."},
)


def md_table_row(md_text, row_id):
    """(header cells, row cells) for the first Markdown table row whose first cell is
    ``row_id`` (bold and code marks ignored); None when no row has it."""
    header = None
    for line in md_text.splitlines():
        if not line.lstrip().startswith("|"):
            header = None
            continue
        cells = _cells(line)
        if header is None:
            header = cells
            continue
        if re.sub(r"[*`]", "", cells[0]) == row_id:
            return header, cells
    return None


def _image_facts(docs_dir, name):
    """(path, sidecar dict or None, sha256 matches?) for one walkthrough image."""
    path = pathlib.Path(docs_dir) / WALK["images"] / name
    if not path.is_file():
        return None, None, False
    side = path.with_name(path.name + ".json")
    try:
        meta = json.loads(side.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return path, None, False
    return path, meta, meta.get("sha256") == hashlib.sha256(path.read_bytes()).hexdigest()


def _without_ids(summary):
    """A catalogue docstring's first line without its leading "AI-TC-001 | AI-ANN-001 |"."""
    return re.sub(r"^(?:\s*[A-Z][A-Z0-9-]+-\d{3}\s*\|)+\s*", "", summary or "")


def _missing(text):
    return f"<p class=empty>{_st('fail', 'missing')} {_e(text)}</p>"


def _step(n, label, title, body):
    return (f'<section class="block step" id=step-{n}><h2><span class=label>Step {n}: {_e(label)}</span></h2>'
            f"<h3>{title}</h3>" + "".join(body) + "</section>")


def _row_table(header, cells, keep, link=None):
    """The named columns of one Markdown table row, one per line, label then text."""
    out = ["<dl class=cells>"]
    for i, h in enumerate(header):
        if h in keep and i < len(cells):
            out.append(f"<dt>{_e(h)}</dt><dd>{_inline(cells[i], link)}</dd>")
    return out + ["</dl>"]


def walk_facts(records, docs_dir, safety):
    """What the walkthrough shows, read from the sources; each link of the chain is None
    when its source no longer has it."""
    spec_path = pathlib.Path(docs_dir) / WALK["spec"]
    spec = spec_path.read_text(encoding="utf-8") if spec_path.is_file() else ""
    req = md_table_row(spec, WALK["id"])
    fha = (safety or {}).get("texts", {}).get(WALK["hazard_src"], "")
    rows = {z: md_table_row(fha, z) for z in WALK["hazard_rows"]}
    named = hazards_by_requirement(fha).get(WALK["id"], [])
    rec = next((r for r in records if any(WALK["id"] in t["ids"] for t in r["tests"])),
               next((r for r in records if r.get("name") == "pyEfis"), None))
    result = next((x for x in requirement_rows(rec) if x["id"] == WALK["id"]), None) if rec else None
    cite = ""
    if req:
        cite = next((c for h, c in zip(*req) if h == "Cite"), "")
    return {"req": req, "cite": cite, "rows": rows, "named_rows": named, "record": rec,
            "result": result,
            "images": {k: _image_facts(docs_dir, WALK[k]) for k in ("before", "after")}}


def render_walk(records, docs_dir, safety, missing=(), generated=""):
    """The page that follows WALK["id"] from its FAA source to a picture (EVIDSITE2)."""
    f = walk_facts(records, docs_dir, safety)
    pages = (safety or {}).get("pages", [])
    hazard_href = next((p["href"] for p in pages if p["hazards"]), "")
    anchors = requirement_anchors(records)
    ident = WALK["id"]
    body = [f"<p class=intro>The front page counts several hundred requirements. This page follows "
            f"one of them, <code>{ident}</code>, the attitude-fail annunciation, through every step: "
            "the FAA source the spec cites, the requirement, the hazard rows that name it, the tests "
            "that cite it, their last result, and the attitude display before and after the "
            "failure. Each step links to its source.</p>"]

    # 1. FAA source
    s = []
    cited = [w for w in WALK_SOURCES if w["cite"] in f["cite"]]
    if not f["cite"]:
        s.append(_missing(f"The spec no longer gives a source for {ident}."))
    else:
        s.append(f"<p>The spec's Cite cell for {ident} reads <code>{_e(f['cite'])}</code>. "
                 "Each source it names, and the words it is cited for:</p>")
    for w in cited:
        s.append(f'<div class=src><p class=label><a href="{_e(w["url"])}">{_e(w["doc"])}</a></p>'
                 f"<p class=muted>{_e(w['where'])}</p><blockquote>"
                 + "".join(f"<p>{_e(q)}</p>" for q in w["quote"]) + "</blockquote>"
                 f"<p><b>What it settles here:</b> {_e(w['says'])}</p></div>")
    unquoted = [c.strip() for c in f["cite"].split(";") if c.strip()
                and not any(w["cite"] in c for w in WALK_SOURCES)]
    if unquoted:
        s.append(_missing("Cited by the spec, with no quotation on this page yet: " + ", ".join(unquoted) + "."))
    s.append("<p class=muted>The spec's sources are written for transport airplanes (14 CFR Part 25). "
             "The hazard assessment in step 3 grades severity by AC 23.1309-1E Appendix 1 instead, "
             "for a small airplane. Its grades need not match Table 4-1: they are for a single-pilot small "
             "airplane, worst case.</p>")
    body.append(_step(1, "FAA source", "What the FAA material says", s))

    # 2. Requirement
    s = []
    if f["req"]:
        header, cells = f["req"]
        s.append(f"<p>From <code>docs/{WALK['spec']}</code>, section 4, the row as written:</p>")
        s += _row_table(header, cells, ("ID", "Requirement", "Trigger", "Required response", "Status"))
        if ident in anchors:
            s.append(f'<p><a href="{_e(anchors[ident])}">Its row in the Requirements table</a></p>')
    else:
        s.append(_missing(f"docs/{WALK['spec']} no longer defines {ident}."))
    body.append(_step(2, "Requirement", "What the software shall do", s))

    # 3. Hazard rows
    s = [f"<p>The hazard assessment names {ident} in the mitigation column of these rows. "
         "Mode L is a total loss of the function, annunciated or obvious; mode M is a wrong value "
         "shown as valid.</p>"]
    for z in WALK["hazard_rows"]:
        row = f["rows"].get(z)
        if not row or z not in f["named_rows"]:
            s.append(_missing(f"Hazard row {z} no longer names {ident} as a mitigation."))
            continue
        link = f'<a href="{_e(hazard_href)}#{_e(z)}">{_e(z)}</a>' if hazard_href else _e(z)
        s.append(f"<h4>{link}</h4>")
        s += _row_table(*row, ("Function", "Mode", "Sev.", "Mechanism (where in the stack)",
                               "Mitigating requirements"))
    body.append(_step(3, "Hazard rows", "How it can fail, and how bad that is", s))

    # 4 and 5. Tests and last result, from the record
    rec, res = f["record"], f["result"]
    s = []
    if rec is None:
        s.append(_missing("No pyEfis record was published for this build."))
    elif not res or not res["tests"]:
        s.append(_missing(f"No test in the pyEfis record cites {ident}."))
    else:
        names = [t["nodeid"].split("::")[-1].split("[")[0] for t in res["tests"]]
        s.append(f"<p>{len(res['tests'])} test{'s' if len(res['tests']) != 1 else ''} in the pyEfis "
                 f"suite cite {ident} in their description. Each links to its source at the commit that "
                 "was run.</p><table class=cards><tr class=head><th>Test</th><th>What it checks</th>"
                 "<th>Last result</th></tr>")
        for t in res["tests"]:
            s.append(f"<tr><td>{_test_link(rec, t)}</td><td data-k=\"What it checks\">{_e(_without_ids(t['summary']))}</td>"
                     f'<td data-k="Last result">{_st(_outcome_kind(t["outcome"]), RESULT_WORDS.get(t["outcome"], t["outcome"]))}</td></tr>')
        s.append("</table>")
        if WALK["named_test"] not in names:
            s.append(_missing(f"{WALK['named_test']} no longer cites {ident}."))
    body.append(_step(4, "Tests", "The code that checks it", s))
    s = []
    if res and res["tests"]:
        run = _run_link(rec)
        s.append(f"<p class=big>{_st(_result_kind(res['result']), _result_word(res['result']))}</p>"
                 f"<p>Every test above, run by CI at commit {_commit(rec)} on branch "
                 f"<code>{_e(rec.get('ref', ''))}</code>, {_e(rec.get('generated_utc', ''))}"
                 f"{' (' + run + ')' if run else ''}. This page is rebuilt from that run's record.</p>")
    else:
        s.append(_missing("There is no result to show without a test that cites the requirement."))
    body.append(_step(5, "Last result", "What the last run found", s))

    # 6. The picture
    s = ["<p>The attitude indicator drawn by the real widget, offscreen. Before: the attitude "
         "valid. After: <code>PITCH</code> alone marked failed, with every other input left valid. "
         "The attitude is removed and a red XXX takes its place, level and centred.</p><div class=pics>"]
    for key, caption in (("before", "Before: attitude valid"), ("after", "After: PITCH marked failed")):
        path, meta, ok = f["images"][key]
        if path is None:
            s.append(f"<figure>{_missing('Image not found: ' + WALK[key])}</figure>")
            continue
        src = f"{WALK_ASSETS}/{path.name}"
        if meta and ok:
            commit = _e(str(meta.get("commit", ""))[:10])
            repo = (rec or {}).get("repo") or "billmallard/pyEfis"
            prov = (f'Drawn at commit <a href="https://github.com/{_e(repo)}/commit/{_e(meta.get("commit", ""))}">'
                    f"<code>{commit}</code></a> by <code>{_e(sanitize(str(meta.get('run', ''))))}</code>, "
                    f"{_e(sanitize(str(meta.get('device', ''))))}.")
        else:
            prov = f"{_st('fail', 'no valid sidecar')} The image's record of how it was made is missing or does not match it."
        s.append(f'<figure><img src="{_e(src)}" alt="{_e(caption)}" width=320 height=320>'
                 f"<figcaption><b>{_e(caption)}</b><br>{prov}</figcaption></figure>")
    s.append("</div>")
    metas = [f["images"][k][1] for k in ("before", "after")]
    if rec and all(m and m.get("commit") for m in metas) and rec.get("sha") and \
            not all(str(rec["sha"]).startswith(str(m["commit"]).replace("-dirty", "")) for m in metas):
        s.append("<p class=muted>The pictures are committed renders and were drawn at an earlier commit "
                 f"than the run in step 5. The test named above, <code>{_e(WALK['named_test'])}</code>, "
                 "checks the same switch to the fail display at every run.</p>")
    body.append(_step(6, "Picture", "The attitude display before and after the failure", s))

    # What it does not cover
    s = []
    row = f["rows"].get("PFD-2")
    mit = dict(zip(*row)).get("Mitigating requirements", "") if row else ""
    if WALK["limit_words"] in mit:
        cells = dict(zip(*row))
        s.append(f"<p>{ident} acts only when the attitude data is marked failed. An attitude that is "
                 "wrong but marked valid does not trigger it: the display keeps drawing the wrong "
                 "attitude, with no flag. The hazard rows say so themselves:</p>")
        s += [f"<dl class=cells><dt>PFD-2, Mitigating requirements</dt><dd>{_inline(mit)}</dd>"
              f"<dt>PFD-2, Open</dt><dd>{_inline(cells.get('Open', ''))}</dd></dl>"]
        o2 = f'<a href="{_e(hazard_href)}#O2">O2</a>' if hazard_href else "O2"
        s.append(f"<p>Nothing in the software compares the attitude with the standby instrument; "
                 f"finding a wrong attitude marked valid is left to the pilot's scan ({o2}).</p>")
        pfd1 = f'<a href="{_e(hazard_href)}#PFD-1">PFD-1</a>' if hazard_href else "PFD-1"
        h5 = f'<a href="{_e(hazard_href)}#H5">H5</a>' if hazard_href else "H5"
        s.append("<p>The XXX is drawn by the same program, on the same computer, as the attitude it "
                 "replaces. If that program or its computer stops, no XXX appears: the screen goes blank, "
                 "or, if the program hangs, keeps the last attitude. AC 25-11B 4.6.5 asks that the "
                 "indication be independent of the failure:</p><blockquote><p>The means used to indicate "
                 "the lost or erroneous information, when it is detected, should be independent of the "
                 "failure mechanism.</p></blockquote>"
                 f"<p>Here that role falls to the independent standby ({pfd1}) and, for a hang, the freeze "
                 f"monitor ({h5}) within the limits PFD-2 states.</p>")
    else:
        s.append(_missing("Hazard row PFD-2 no longer says the requirement acts only on flagged data; "
                          "this section cannot be read from it."))
    body.append(f"<section class=block id=not-covered><h2><span class=label>What {ident} does not cover"
                "</span></h2>" + "".join(s) + "</section>")

    prov = (f"Generated <span class=data>{_e(generated)}</span>. The requirement, the hazard rows, the tests, "
            f"the result and the commit are read from <code>docs/{WALK['spec']}</code>, "
            f"<code>docs/safety/{WALK['hazard_src']}</code> and the CI run of {_provenance(records, missing)}. "
            "The FAA quotations and the sentences between the steps are fixed text in the generator.")
    style = (".step h3{margin:0 0 var(--s3)}.step h4{margin:var(--s4) 0 var(--s1)}"
             "dl.cells{display:grid;grid-template-columns:200px minmax(0,1fr);gap:var(--s1) var(--s3);margin:0}"
             "dl.cells dt{color:var(--ink-2);font-size:13px}dl.cells dd{margin:0}"
             "blockquote{margin:var(--s2) 0;padding:var(--s2) var(--s4);border-left:var(--line-w) solid var(--accent);"
             "background:var(--surface-raised)}blockquote p{margin:var(--s1) 0}"
             ".src+.src{margin-top:var(--s4)}.src .label{margin:0}.src .muted{margin:0;font-size:13px}"
             ".big{font-size:18px}.pics{display:flex;flex-wrap:wrap;gap:var(--s4)}"
             "figure{margin:0;max-width:320px}figure img{display:block;width:100%;height:auto;"
             "border:var(--line-w) solid var(--line);border-radius:var(--radius-control)}"
             "figcaption{font-size:13px;color:var(--ink-2);margin-top:var(--s2)}"
             "@media (max-width:760px){dl.cells{grid-template-columns:1fr}dl.cells dd{margin-bottom:var(--s2)}"
             "figure{max-width:none;flex:1 1 140px}}")
    return _shell(f"One requirement, end to end: {ident}", WALK_HTML, nav_items(records, pages), records,
                  missing, body, notice=_e(STANDING_TEXT), generated=generated, style=style, prov=prov)


def walk_assets(docs_dir):
    """{site path: bytes} for the walkthrough's images."""
    out = {}
    for key in ("before", "after"):
        path = pathlib.Path(docs_dir) / WALK["images"] / WALK[key]
        if path.is_file():
            out[f"{WALK_ASSETS}/{path.name}"] = path.read_bytes()
    return out


SIM_FILE = "fix-gateway-sim.json"


def public_sim(sim):
    """fix-gateway's simulated-flight record as the site publishes it: every string from the
    run sanitized and stripped of board ids, the run link kept only on an allowed host."""
    def clean(text):
        return strip_board_ids(sanitize(text if isinstance(text, str) else ""))
    for key in ("repo", "name", "ref", "sha", "generated_utc"):
        sim[key] = clean(sim.get(key))
    if not _url_ok(sim.get("run_url") or ""):
        sim["run_url"] = ""
    for f in sim.get("flights", []):
        for key in ("name", "file", "via", "verdict", "open_finding"):
            f[key] = clean(f.get(key))
        for c in f.get("checks", []):
            for key in ("check", "tolerance", "result", "detail"):
                c[key] = clean(c.get(key))
    return sim


def load_sim(path):
    """The simulated-flight record at ``path``, for the page; None when there is none, or
    when it is not a record this generator reads (the page shows the empty state)."""
    p = pathlib.Path(path) if path else None
    if not (p and p.is_file()):
        return None
    try:
        sim = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        sys.stderr.write(f"ignoring {p.name}: not JSON\n")
        return None
    if not isinstance(sim, dict) or sim.get("schema") != SIM_SCHEMA:
        sys.stderr.write(f"ignoring {p.name}: schema is not {SIM_SCHEMA}\n")
        return None
    return public_sim(sim)


def page(args):
    records = []
    for p in args.records:
        path = pathlib.Path(p)
        if path.is_file():
            records.append(public_record(json.loads(path.read_text(encoding="utf-8"))))
    have = {r["name"] for r in records}
    missing = [(m, "Its CI has not published a record on the branch this page tracks.")
               for m in (args.expect or []) if m not in have]
    safety_files, safety = {}, None
    if args.safety:
        try:
            safety_files, safety = safety_site(args.safety, records)
        except FileNotFoundError as exc:
            sys.stderr.write(f"refusing to publish: a safety document is missing ({exc.filename})\n")
            return 2
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    sim = load_sim(args.sim)
    files = {**render_site(records, missing, safety, sim, args.docs), **safety_files}
    for r in records:
        files[f"{r['name']}.json"] = json.dumps(r, indent=1, sort_keys=True)
    if sim:
        files[SIM_FILE] = json.dumps(sim, indent=1, sort_keys=True)
    for name, text in files.items():
        leaks = find_leaks(text)
        if leaks:
            sys.stderr.write(f"refusing to publish {name}: it still contains {sorted(set(leaks))[:5]}\n")
            return 2
    for name, text in files.items():
        (out / name).write_text(text, encoding="utf-8")
    if args.docs and safety:
        for name, data in walk_assets(args.docs).items():
            (out / name).parent.mkdir(parents=True, exist_ok=True)
            (out / name).write_bytes(data)
    return 0


def check_text(args):
    """Fail on first person or a board id in public text, naming file, line and word."""
    faults = 0
    for p in args.files:
        path = pathlib.Path(p)
        text = path.read_text(encoding="utf-8", errors="replace")
        if path.suffix.lower() in (".html", ".htm"):
            text = visible_text(text)
        for n, kind, word in find_public_text_faults(text):
            print(f"{path.as_posix()}:{n}: {kind} '{word}'")
            faults += 1
    if faults:
        sys.stderr.write(f"{faults} public-text fault(s): no first person and no board ids in public "
                         f"text. Quote it on a line marked {QUOTE_MARKER} if it is a quotation.\n")
    return 1 if faults else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect", help="JUnit XML + test sources -> verification.json")
    c.add_argument("--junit", required=True)
    c.add_argument("--tests", required=True)
    c.add_argument("--docs", default=None, help="directory of spec .md files defining requirement IDs")
    c.add_argument("--repo", required=True)
    c.add_argument("--sha", default="")
    c.add_argument("--ref", default="")
    c.add_argument("--run-url", default="")
    c.add_argument("--out", required=True)
    s = sub.add_parser("summary", help="verification.json -> Markdown job summary")
    s.add_argument("record")
    p = sub.add_parser("page", help="verification.json files -> static site")
    p.add_argument("records", nargs="*")
    p.add_argument("--expect", nargs="*", help="record names to show as missing if absent")
    p.add_argument("--safety", default=None,
                   help="docs/safety directory: render the hazard assessment and tool inventory too")
    p.add_argument("--docs", default=None,
                   help="docs directory: with --safety, render the one-requirement walkthrough "
                        "(EVIDSITE2) from its spec and evidence images")
    p.add_argument("--sim", default=None,
                   help="fix-gateway's simulated-flight record (profile_gate --record); the page "
                        "shows the empty state when the file is absent")
    p.add_argument("--out", required=True)
    t = sub.add_parser("check-text", help="fail on first person or board ids in public .md/.html files")
    t.add_argument("files", nargs="+")
    args = ap.parse_args(argv)
    return {"collect": collect, "summary": summary, "page": page, "check-text": check_text}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
