"""Which build this device runs (BRF15).

Guards, one per identity source: a git checkout reports its baseline tag (the
latest of several), else its commit, and "(modified)" when a tracked file
differs; a file git does not track is not a checkout. An installed package
reports the PEP 610 commit or baseline tag pip recorded, and nothing for an
index or plain-directory install. The gateway's two FIX keys and the
updater's ``status.json`` block are read as published, never reconstructed.
Anything unreadable is "unknown", and nothing raises. The startup log writes
the same three lines."""

import json
import logging
import subprocess
import types
from unittest import mock

import pytest

import pyefis
from pyefis import build_identity as bi


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t",
                    "-c", "user.email=t@example.invalid", *args],
                   check=True, capture_output=True)


def _sha(repo):
    return subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                          check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def checkout(tmp_path):
    """A checkout with one tracked module, as a deployed pyEfis tree is."""
    repo = tmp_path / "repo"
    (repo / "pkg").mkdir(parents=True)
    mod = repo / "pkg" / "__init__.py"
    mod.write_text("x = 1\n")
    _git(repo, "init", "-q")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "one")
    return repo, mod


# --- source 1: git checkout ---

def test_checkout_without_a_baseline_tag_reports_its_commit(checkout):
    repo, mod = checkout
    assert bi.git_build(mod) == f"commit {_sha(repo)[:12]}"


def test_checkout_at_a_baseline_tag_reports_the_tag(checkout):
    repo, mod = checkout
    _git(repo, "tag", "baseline-2026-12-03")
    _git(repo, "tag", "not-a-baseline")
    assert bi.git_build(mod) == "baseline-2026-12-03"


def test_two_baseline_cuts_at_one_commit_report_the_later(checkout):
    repo, mod = checkout
    for t in ("baseline-2026-11-30-2", "baseline-2026-11-30", "baseline-2026-11-29"):
        _git(repo, "tag", t)
    assert bi.git_build(mod) == "baseline-2026-11-30-2"


def test_a_tag_on_an_older_commit_is_not_this_build(checkout):
    repo, mod = checkout
    _git(repo, "tag", "baseline-2026-12-03")
    mod.write_text("x = 2\n")
    _git(repo, "commit", "-q", "-am", "two")
    assert bi.git_build(mod) == f"commit {_sha(repo)[:12]}"


def test_a_changed_tracked_file_marks_the_build_modified(checkout):
    repo, mod = checkout
    _git(repo, "tag", "baseline-2026-12-03")
    mod.write_text("x = 99\n")          # a patch-deployed tree
    assert bi.git_build(mod) == "baseline-2026-12-03 (modified)"


def test_untracked_files_do_not_mark_the_build_modified(checkout):
    repo, mod = checkout
    (repo / "pkg" / "build_output.pyc").write_text("")
    assert "(modified)" not in bi.git_build(mod)


def test_a_file_git_does_not_track_is_not_a_checkout(checkout, tmp_path):
    repo, _ = checkout
    stray = repo / "venv" / "site-packages" / "pyefis" / "__init__.py"
    stray.parent.mkdir(parents=True)
    stray.write_text("")                 # an install inside someone's checkout
    assert bi.git_build(stray) is None
    outside = tmp_path / "plain" / "__init__.py"
    outside.parent.mkdir()
    outside.write_text("")
    assert bi.git_build(outside) is None


def test_no_git_binary_is_not_a_checkout(checkout, monkeypatch):
    _, mod = checkout
    monkeypatch.setenv("PATH", "")
    assert bi.git_build(mod) is None


# --- source 2: installed package (PEP 610 direct_url.json) ---

def _dist(monkeypatch, direct_url):
    raw = None if direct_url is None else json.dumps(direct_url)
    fake = types.SimpleNamespace(read_text=lambda name: raw if name == "direct_url.json" else None)
    from importlib import metadata
    monkeypatch.setattr(metadata, "distribution", lambda name: fake)


SHA = "0123456789abcdef0123456789abcdef01234567"


def test_install_from_a_git_url_reports_the_commit(monkeypatch):
    _dist(monkeypatch, {"url": "https://github.com/x/y.git",
                        "vcs_info": {"vcs": "git", "commit_id": SHA,
                                     "requested_revision": "dev"}})
    assert bi.installed_build("pyEfis") == "commit 0123456789ab"


def test_install_of_a_baseline_tag_reports_the_tag(monkeypatch):
    _dist(monkeypatch, {"url": "https://github.com/x/y.git",
                        "vcs_info": {"vcs": "git", "commit_id": SHA,
                                     "requested_revision": "baseline-2026-12-03"}})
    assert bi.installed_build("pyEfis") == "baseline-2026-12-03"


@pytest.mark.parametrize("direct_url", [
    None,                                                     # from an index
    {"url": "file:///src/pyEfis", "dir_info": {"editable": True}},
    {"url": "https://x", "vcs_info": {"vcs": "git", "commit_id": "nothex"}},
    {"url": "https://x", "vcs_info": "garbage"},
])
def test_install_with_no_recorded_commit_reports_nothing(monkeypatch, direct_url):
    _dist(monkeypatch, direct_url)
    assert bi.installed_build("pyEfis") is None


def test_package_not_installed_reports_nothing():
    assert bi.installed_build("no-such-distribution-brf15") is None


def test_checkout_wins_over_the_installed_record(checkout, monkeypatch):
    repo, mod = checkout
    _dist(monkeypatch, {"url": "https://x", "vcs_info": {"vcs": "git", "commit_id": SHA}})
    assert bi.package_build("pyEfis", mod) == f"commit {_sha(repo)[:12]}"
    stray = repo.parent / "loose.py"
    stray.write_text("")
    assert bi.package_build("pyEfis", stray) == "commit 0123456789ab"


# --- fix-gateway: its own FIX keys ---

class _DB:
    def __init__(self, **values):
        self.values = values
        self.waits = []

    def get_item(self, key, wait=True):
        self.waits.append(wait)
        if key not in self.values:
            raise KeyError(key)
        return types.SimpleNamespace(value=self.values[key])


def test_gateway_line_reads_both_keys_without_waiting_for_the_bus():
    db = _DB(GATEWAY_VERSION="2.3.0", GATEWAY_BUILD="baseline-2026-12-03")
    assert bi.line("fix-gateway", *bi.gateway_identity(db)) == \
        "fix-gateway 2.3.0, baseline-2026-12-03"
    assert db.waits == [False, False]


def test_a_gateway_without_the_build_key_says_build_unknown():
    assert bi.line("fix-gateway", *bi.gateway_identity(_DB(GATEWAY_VERSION="2.3.0"))) == \
        "fix-gateway 2.3.0, build unknown"


@pytest.mark.parametrize("db", [None, _DB(), _DB(GATEWAY_VERSION="", GATEWAY_BUILD=None),
                                _DB(GATEWAY_VERSION=0, GATEWAY_BUILD=0)])
def test_no_gateway_identity_is_unknown(db):
    assert bi.line("fix-gateway", *bi.gateway_identity(db)) == "fix-gateway unknown"


# --- pyefis-data: the updater block of status.json ---

def test_data_line_reads_the_updater_block():
    status = {"ok": True, "packs": [],
              "updater": {"version": "0.9.0", "build": "commit abcdef012345"}}
    assert bi.line("pyefis-data", *bi.data_identity(status)) == \
        "pyefis-data 0.9.0, commit abcdef012345"


@pytest.mark.parametrize("status", [None, {}, {"ok": True}, {"updater": "0.9.0"},
                                    {"updater": {"version": 9, "build": ["x"]}}, []])
def test_an_updater_that_predates_the_block_is_unknown(status):
    assert bi.line("pyefis-data", *bi.data_identity(status)) == "pyefis-data unknown"


def test_a_build_with_no_version_still_names_the_build():
    assert bi.line("pyefis-data", None, "commit abc") == \
        "pyefis-data version unknown, commit abc"


# --- the three lines ---

def test_three_lines_pyefis_first_and_nothing_raises(monkeypatch):
    monkeypatch.setattr(bi, "pyefis_build", lambda: "baseline-2026-12-03")
    assert bi.lines(object(), "not a status") == [
        f"pyEfis {pyefis.__version__}, baseline-2026-12-03",
        "fix-gateway unknown",
        "pyefis-data unknown",
    ]


def test_pyefis_reads_its_own_build_once(monkeypatch):
    bi.pyefis_build.cache_clear()
    calls = mock.Mock(return_value="commit 0123456789ab")
    monkeypatch.setattr(bi, "package_build", calls)
    try:
        assert bi.pyefis_build() == bi.pyefis_build() == "commit 0123456789ab"
        calls.assert_called_once_with("pyEfis", pyefis.__file__)
    finally:
        bi.pyefis_build.cache_clear()
