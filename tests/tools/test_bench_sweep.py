"""tools/bench_sweep.sh, section [2] (bench lock), against a real flock.

AER-2901: bench-deploy.sh opens the lock in its own shell (`exec 9>>`) and
takes it with a flock(1) child that exits at once. /proc/locks then names a
dead pid (or, inside a container's pid namespace, nobody), while the shell
that claimed the bench is alive and holds the fd. The sweep read that as the
AER-2663 orphan and failed every `bench-deploy.sh --check`.

Each case reproduces that lock shape for real and runs the sweep from inside
it, exactly as bench_sweep_check does (`9>&-`, so the sweep is not a holder).
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

SWEEP = Path(__file__).resolve().parents[2] / "tools" / "bench_sweep.sh"

pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux")
    or shutil.which("flock") is None
    or shutil.which("bash") is None,
    reason="bench_sweep.sh reads /proc and needs flock(1)",
)


def _run_locked(tmp_path, owner_pid_expr):
    """Take the lock bench-deploy's way, write a holder record whose pid= is
    `owner_pid_expr` (shell), then run the sweep. Returns (rc, output)."""
    lock = tmp_path / "bench.lock"
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    script = f"""
        exec 9>>"{lock}"
        flock 9 || exit 99
        sh -c 'exit 0' & dead=$!; wait "$dead"
        printf 'owner=TEST issue=AER-2901 pid=%s since=now\\n' {owner_pid_expr} > "{lock}.owner"
        "{SWEEP}" --lock "{lock}" --scratch "{scratch}" --fix-port 1 9>&-
    """
    p = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=60)
    assert p.returncode != 99, p.stderr
    return p.returncode, p.stdout + p.stderr


def _lock_section(out):
    return out.split("[2] bench lock", 1)[1].split("[3]", 1)[0]


def test_live_claimant_with_exited_flock_child_is_clean(tmp_path):
    rc, out = _run_locked(tmp_path, "$$")
    assert "FINDING" not in _lock_section(out), out
    assert rc == 0, out
    assert "bench-sweep: clean." in out


def test_dead_claimant_is_still_a_finding(tmp_path):
    # The AER-2663 shape: the lock is held, but the pid that claimed the bench
    # is gone. The fix must not hide this.
    rc, out = _run_locked(tmp_path, '"$dead"')
    assert rc == 1, out
    assert "FINDING" in _lock_section(out), out


def test_sweep_is_executable():
    assert os.access(SWEEP, os.X_OK)


def _run_without_home(*args):
    # A root system unit with no User= line: systemd sets no HOME (AER-3036).
    env = {k: v for k, v in os.environ.items() if k != "HOME"}
    return subprocess.run(
        [str(SWEEP), "--fix-port", "1", *args],
        capture_output=True, text=True, timeout=60, env=env,
    )


def test_runs_with_home_unset_when_scratch_given(tmp_path):
    # The shipped unit passes --scratch. It must not trip `set -u` on HOME.
    p = _run_without_home("--lock", str(tmp_path / "bench.lock"),
                          "--scratch", str(tmp_path))
    assert "unbound variable" not in p.stderr, p.stderr
    assert p.returncode == 0, p.stdout + p.stderr
    assert "bench-sweep: clean." in p.stdout


def test_home_unset_without_scratch_is_a_usage_error(tmp_path):
    # Defaulting to "/bench-scratch" would report a clean [3] forever.
    p = _run_without_home("--lock", str(tmp_path / "bench.lock"))
    assert p.returncode == 2, p.stdout + p.stderr
    assert "HOME is unset" in p.stderr


def _fix_allow():
    for line in SWEEP.read_text().splitlines():
        if line.startswith("FIX_ALLOW="):
            return line.split("=", 1)[1].strip("'")
    raise AssertionError("FIX_ALLOW not found")


@pytest.mark.parametrize(
    "desc, expected",
    [
        # The Beelink's standing SITLBENCH1 service, as the sweep describes it (AER-8893).
        ("pid 2423294 (up 6h02m35s) /home/pyefis/pyefis-venv/bin/python "
         "/home/pyefis/sitlbench/bin/sitlbench.py run ", True),
        ("pid 2476747 (up 1h01m26s) /home/pyefis/pyefis-venv/bin/python "
         "/home/pyefis/pyefis-venv/bin/pyefis ", True),
        # Any other script from the same venv is still an unexpected client.
        ("pid 1 (up 1s) /home/pyefis/pyefis-venv/bin/python /home/pyefis/inject.py ", False),
        ("pid 1 (up 1s) /home/pyefis/pyefis-venv/bin/python "
         "/home/pyefis/sitlbench/bin/sitlbench.py replay ", False),
    ],
)
def test_fix_allow_names_the_standing_sitl_service_only(desc, expected):
    p = subprocess.run(["grep", "-Eq", _fix_allow()], input=desc, text=True)
    assert (p.returncode == 0) is expected


def _age(path, days):
    t = time.time() - days * 86400
    os.utime(path, (t, t))


def test_scratch_disk_use_lists_stale_entries_and_is_never_a_finding(tmp_path):
    # Check [4] (AER-9387). An entry's age is the newest mtime inside it, not
    # its own: `fresh` has an old top-level mtime but a file edited today.
    scratch = tmp_path / "scratch"
    (scratch / "stale" / "sub").mkdir(parents=True)
    (scratch / "stale" / "sub" / "f").write_bytes(os.urandom(2 << 20))
    (scratch / "fresh").mkdir()
    (scratch / "fresh" / "f").write_text("x")
    (scratch / "old.png").write_text("x")
    for p in (scratch / "stale" / "sub" / "f", scratch / "stale" / "sub",
              scratch / "stale", scratch / "old.png"):
        _age(p, 30)
    _age(scratch / "fresh", 30)
    p = _run_without_home("--lock", str(tmp_path / "bench.lock"),
                          "--scratch", str(scratch),
                          "--measure", str(tmp_path / "absent"))
    out = p.stdout
    assert p.returncode == 0, out + p.stderr
    section = out.split("[4] disk used under scratch", 1)[1]
    assert "in 3 entries; 2 untouched for > 14d" in section
    listed = [ln.split()[-1] for ln in section.splitlines() if ln.startswith("      ")]
    assert listed == ["stale", "old.png"]  # largest first; `fresh` not listed
    assert f"{tmp_path / 'absent'}: does not exist" in section


def test_stale_days_must_be_an_integer(tmp_path):
    p = _run_without_home("--scratch", str(tmp_path), "--stale-days", "two")
    assert p.returncode == 2
    assert "--stale-days needs a non-negative integer" in p.stderr
