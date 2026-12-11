"""Tests for tools/svs_capture.py's mock-FIX fixture (AER-708) and its
rendering-identity metadata (AER-1675).

MAGVAR previously had no seat in the capture tool's mock FIX database, so
``head_true = HEAD - MAGVAR`` (src/pyefis/instruments/ai/__init__.py) always
subtracted a constant zero -- a variation-handling defect at any magnitude was
invisible to every capture the tool could produce. These tests exercise
``seed_mock_fix`` directly (pure ``fix.db`` calls, no Qt/GL) to prove:

* ``--magvar`` defaults to 0.0, so an unmodified invocation seeds MAGVAR=0.0
  and every other key exactly as before -- the fixture is byte-for-byte
  unchanged unless the flag is passed.
* A non-zero ``--magvar`` changes only the MAGVAR key.
"""
import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]


def _load_svs_capture():
    spec = importlib.util.spec_from_file_location(
        "svs_capture", _ROOT / "tools" / "svs_capture.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def svs_capture():
    # svs_capture.py inserts its own sys.path entries and swaps in the mock
    # FIX client at import time -- mirrors how it's invoked as a script.
    return _load_svs_capture()


def _args(**overrides):
    base = dict(
        lat=34.4275, lon=-119.8546, alt=500.0,
        heading=87.0, pitch=0.0, roll=0.0, magvar=0.0,
    )
    base.update(overrides)
    return argparse.Namespace(**base)


def test_magvar_flag_defaults_to_zero(svs_capture):
    args = svs_capture.parse_args([
        "--out", "x.png", "--lat", "0", "--lon", "0", "--alt", "0",
    ])
    assert args.magvar == 0.0


def test_magvar_flag_parses_explicit_value(svs_capture):
    args = svs_capture.parse_args([
        "--out", "x.png", "--lat", "0", "--lon", "0", "--alt", "0",
        "--magvar", "12.5",
    ])
    assert args.magvar == 12.5


def test_default_magvar_seeds_zero_and_matches_prior_fixture(svs_capture):
    """At --magvar 0 (the default), MAGVAR seeds to 0.0 and every other key
    matches exactly what the tool wrote before MAGVAR existed."""
    values = svs_capture.seed_mock_fix(_args())

    assert values["MAGVAR"] == 0.0
    assert svs_capture.fix.db.get_item("MAGVAR").value == 0.0

    expected_unchanged = {
        "PITCH": 0.0, "ROLL": 0.0, "ALAT": 0.0, "TAS": 120.0,
        "HEAD": 87.0, "VS": 0.0, "GS": 120.0, "TRACK": 87.0,
        "LAT": 34.4275, "LONG": -119.8546, "ALT": 500.0,
    }
    for key, expected in expected_unchanged.items():
        assert values[key] == expected
        assert svs_capture.fix.db.get_item(key).value == expected


def test_nonzero_magvar_changes_only_magvar(svs_capture):
    """A non-zero --magvar changes MAGVAR and leaves every other seeded key
    identical to the --magvar 0 fixture."""
    baseline = svs_capture.seed_mock_fix(_args())
    shifted = svs_capture.seed_mock_fix(_args(magvar=10.0))

    assert shifted["MAGVAR"] == 10.0
    assert baseline["MAGVAR"] == 0.0
    for key in baseline:
        if key == "MAGVAR":
            continue
        assert shifted[key] == baseline[key]


def test_bank_bug_omitted_leaves_the_key_undefined(svs_capture):
    """No --bank-bug: BANKBUG is not seeded, so an existing capture is
    unchanged (the AI draws no bug and the bank scale is not editable)."""
    args = svs_capture.parse_args([
        "--out", "x.png", "--lat", "0", "--lon", "0", "--alt", "0",
    ])
    assert args.bank_bug is None
    values = svs_capture.seed_mock_fix(_args())
    assert "BANKBUG" not in values


def test_bank_bug_seeds_the_key(svs_capture):
    """AER-5149: --bank-bug 45 defines BANKBUG and writes 45, valid."""
    args = svs_capture.parse_args([
        "--out", "x.png", "--lat", "0", "--lon", "0", "--alt", "0",
        "--bank-bug", "45",
    ])
    assert args.bank_bug == 45.0
    values = svs_capture.seed_mock_fix(_args(bank_bug=45.0))
    item = svs_capture.fix.db.get_item("BANKBUG")
    assert values["BANKBUG"] == 45.0
    assert item.value == 45.0
    assert not (item.bad or item.fail)


def test_fd_omitted_leaves_the_keys_undefined(svs_capture):
    """No --fd: the FD keys are not seeded, so an existing capture is
    unchanged (the AI draws no flight director)."""
    args = svs_capture.parse_args([
        "--out", "x.png", "--lat", "0", "--lon", "0", "--alt", "0",
    ])
    assert args.fd is None
    assert args.fd_style == "single_cue"
    values = svs_capture.seed_mock_fix(_args())
    assert not {"FDENG", "FDPITCH", "FDROLL"} & set(values)


def test_fd_seeds_an_engaged_fresh_command(svs_capture):
    """AFC5: --fd 5 -20 defines FDENG/FDPITCH/FDROLL, FD on, all valid."""
    args = svs_capture.parse_args([
        "--out", "x.png", "--lat", "0", "--lon", "0", "--alt", "0",
        "--fd", "5", "-20", "--fd-style", "cross_pointer",
    ])
    assert args.fd == [5.0, -20.0]
    assert args.fd_style == "cross_pointer"
    values = svs_capture.seed_mock_fix(_args(fd=[5.0, -20.0]))
    assert (values["FDENG"], values["FDPITCH"], values["FDROLL"]) == \
        (True, 5.0, -20.0)
    for key in ("FDENG", "FDPITCH", "FDROLL"):
        item = svs_capture.fix.db.get_item(key)
        assert item.value == values[key]
        assert not (item.old or item.bad or item.fail)


def test_magvar_direction_matches_west_positive_convention(svs_capture):
    """West-positive MAGVAR (FAA "West is best": MAG = TRUE + W_VAR) means
    the AI widget's ``head_true = HEAD - MAGVAR`` must read LOWER than the
    seeded (magnetic) HEAD when MAGVAR is positive."""
    values = svs_capture.seed_mock_fix(_args(heading=87.0, magvar=10.0))
    head_true = values["HEAD"] - values["MAGVAR"]
    assert head_true == pytest.approx(77.0)
    assert head_true < values["HEAD"]


# ---------------------------------------------------------------------------
# --perf-log (AER-1976): svs_config["perf_log"] used to be hardcoded False,
# so svs_perf_log was unobtainable through this tool no matter what a caller
# asked for -- the road-ribbon perf budgets in brief section 5 could never
# be measured through the capture service. These tests pin the CLI parsing
# and the source-level wiring; exercising the forced report end-to-end
# needs a live GL context (see tests/instruments/ai/test_svs.py's
# TestSVSPerfLogForce for the GL-free half of that, on _SVSPerfLog itself).
# ---------------------------------------------------------------------------

def test_perf_log_flag_defaults_to_false(svs_capture):
    args = svs_capture.parse_args([
        "--out", "x.png", "--lat", "0", "--lon", "0", "--alt", "0",
    ])
    assert args.perf_log is False


def test_perf_log_flag_parses(svs_capture):
    args = svs_capture.parse_args([
        "--out", "x.png", "--lat", "0", "--lon", "0", "--alt", "0",
        "--perf-log",
    ])
    assert args.perf_log is True


def test_perf_log_wired_to_args_not_hardcoded(svs_capture):
    """A future edit reverting `svs_config["perf_log"]` to a literal False
    should fail loudly here rather than silently reintroducing AER-1976."""
    source = Path(svs_capture.__file__).read_text()
    assert '"perf_log": args.perf_log' in source
    assert '"perf_log": False' not in source


# ---------------------------------------------------------------------------
# --offscreen (AER-763): svs_capture needs a window today (a QMainWindow it
# shows so its QOpenGLWidget viewport can initialise), which eglfs refuses to
# hand out a second one of while pyEfis already holds the display. Most of
# these tests only cover parse_args' validation -- the actual render path
# (make_offscreen_target / render_offscreen_frame) needs a real GL context
# and is not exercised by this suite; see the module docstring for what is
# and is not verified about it. resize_for_offscreen_capture() is the
# exception: it is pure widget/scene geometry with no GL dependency (see its
# own docstring), so the AER-1692 regression below exercises the actual
# function svs_capture.py's --offscreen path calls, not a hand-derived
# reimplementation of it.
# ---------------------------------------------------------------------------

def test_offscreen_flag_defaults_to_false(svs_capture):
    args = svs_capture.parse_args([
        "--out", "x.png", "--lat", "0", "--lon", "0", "--alt", "0",
    ])
    assert args.offscreen is False


def test_offscreen_flag_parses(svs_capture):
    args = svs_capture.parse_args([
        "--out", "x.png", "--lat", "0", "--lon", "0", "--alt", "0",
        "--offscreen",
    ])
    assert args.offscreen is True


def test_offscreen_accepts_default_msaa(svs_capture):
    """--msaa's default (1) is compatible with --offscreen -- only an
    explicit, non-default sample count is rejected."""
    args = svs_capture.parse_args([
        "--out", "x.png", "--lat", "0", "--lon", "0", "--alt", "0",
        "--offscreen",
    ])
    assert args.msaa == 1


def test_offscreen_rejects_non_default_msaa(svs_capture, capsys):
    """The offscreen FBO is always allocated at 0 samples (glReadPixels on a
    multisample FBO is invalid, same constraint the windowed path has) -- a
    non-default --msaa would silently be ignored rather than failing at
    readback, so parse_args rejects the combination up front."""
    with pytest.raises(SystemExit):
        svs_capture.parse_args([
            "--out", "x.png", "--lat", "0", "--lon", "0", "--alt", "0",
            "--offscreen", "--msaa", "4",
        ])
    assert "--offscreen" in capsys.readouterr().err


def test_offscreen_resize_tracks_requested_size(svs_capture, fix, qtbot):
    """AER-1692 regression: resize_for_offscreen_capture() must leave the
    widget's internal viewport tracking the requested capture size, not
    stuck at whatever size it had when set_svs_config() installed it.

    Before the fix, AI.redraw()'s centerOn() call -- which reads
    viewport().width()/height(), not the outer widget's own (correctly
    resized) size -- always centred the scene on the same fixed point, so
    the AI overlay's centre row never moved with --width/--height.
    """
    from PyQt6.QtCore import QPointF
    from pyefis.instruments.ai import AI

    widget = AI(None, show_fpm=False)
    qtbot.addWidget(widget)
    widget.set_svs_config({"enabled": False})

    for width, height in [(800, 600), (1920, 1200)]:
        svs_capture.resize_for_offscreen_capture(widget, width, height)

        assert widget.viewport().width() == width
        assert widget.viewport().height() == height

        # At rest (zero pitch/roll, horizon_position=50) the scene's centre
        # point is the pitch=0 horizon -- it must land at the viewport's
        # own vertical centre, scaling with height rather than sitting at a
        # fixed absolute row.
        horizon_view_y = widget.mapFromScene(
            QPointF(widget.scene.width() / 2, widget.scene.height() / 2)
        ).y()
        assert horizon_view_y == pytest.approx(height / 2, abs=1)


def test_render_offscreen_frame_flushes_gl_every_call(svs_capture, fix, qtbot,
                                                       monkeypatch):
    """AER-1697 regression: render_offscreen_frame() must end every call
    with a GL flush (``glFinish()``).

    The offscreen FBO is never presented through ``eglSwapBuffers`` -- no
    window, no swap chain -- so without an explicit flush the V3D kernel
    driver never gets a frame boundary to reclaim the per-submission
    scratch/binning BOs each draw allocates. Measured on the Pi 5 (real
    terrain, ``pyefis.service`` holding the display concurrently): without
    this call, ``pump()``'s 16ms tick loop leaked ~100-120 new BOs (~1.9 MB)
    on *every* tick while waiting for ``settled()`` -- unbounded and linear
    in tick count (``/sys/kernel/debug/dri/*/bo_stats`` climbed the whole
    run) -- the mechanism behind the ``Failed to allocate device memory for
    BO`` crashes and one board reboot. With the call, the same counters go
    flat within the first couple of ticks and stay flat for 1000+
    subsequent ones. No real GPU exists in this sandbox (see the module
    docstring above), so ctx/fbo are mocked here and only the flush call
    count is asserted -- this pins "a flush happens every frame", not the
    render's pixel output, which the rest of this suite already can't
    exercise here either.
    """
    from unittest.mock import MagicMock
    from PyQt6.QtGui import QImage
    from pyefis.instruments.ai import AI

    widget = AI(None, show_fpm=False)
    qtbot.addWidget(widget)
    widget.set_svs_config({"enabled": False})
    svs_capture.resize_for_offscreen_capture(widget, 64, 64)

    ctx = MagicMock()
    ctx.makeCurrent.return_value = True
    surface = MagicMock()
    fbo = MagicMock()
    fbo.bind.return_value = True
    paint_device = QImage(64, 64, QImage.Format.Format_RGB32)

    finish = MagicMock()
    monkeypatch.setattr(svs_capture.gl, "glFinish", finish)

    for _ in range(3):
        svs_capture.render_offscreen_frame(
            widget, ctx, surface, fbo, paint_device)

    assert finish.call_count == 3


# ---------------------------------------------------------------------------
# --width/--height on the windowed path (AER-1810): eglfs (no window manager)
# forces a windowed top-level to the screen size regardless of what was
# requested, delivering the requested geometry as a first resizeEvent and the
# forced one as a second (the same two-resize sequence AER-1785 diagnosed).
# check_delivered_size() is the pure geometry check main() refuses a capture
# on; it needs no GL context, so it's exercised directly here the same way
# resize_for_offscreen_capture() is above -- the actual eglfs forcing behavior
# itself is a platform fact, not something this suite can or needs to
# reproduce, only the resulting mismatch this code must catch.
# ---------------------------------------------------------------------------

def test_check_delivered_size_matches_the_requested_geometry(svs_capture, fix, qtbot):
    widget = svs_capture.CapturingAI(None, show_fpm=False)
    qtbot.addWidget(widget)
    widget.set_svs_config({"enabled": False})

    widget.resize(800, 600)
    widget.viewport().resize(800, 600)

    assert svs_capture.check_delivered_size(widget.viewport(), 800, 600) is None


def test_check_delivered_size_flags_eglfs_forced_fullscreen(svs_capture, fix, qtbot):
    """Simulates the AER-1785 two-resize sequence: a first resize at the
    requested --width/--height, then a second (the platform forcing
    fullscreen) that leaves the viewport at a different size. A caller who
    asked for 800x600 must see this as a hard mismatch against 1920x1200,
    not have it silently pass."""
    widget = svs_capture.CapturingAI(None, show_fpm=False)
    qtbot.addWidget(widget)
    widget.set_svs_config({"enabled": False})

    widget.resize(800, 600)
    widget.viewport().resize(800, 600)
    widget.resize(1920, 1200)
    widget.viewport().resize(1920, 1200)

    mismatch = svs_capture.check_delivered_size(widget.viewport(), 800, 600)
    assert mismatch == (1920, 1200)


def test_check_delivered_size_offscreen_target_always_matches_by_construction(
    svs_capture, fix, qtbot
):
    """The offscreen FBO (make_offscreen_target) is allocated at exactly the
    requested size with no window manager involved -- unlike the windowed
    path, resize_for_offscreen_capture cannot be forced to a different
    geometry, so check_delivered_size must report no mismatch after it."""
    from pyefis.instruments.ai import AI

    widget = AI(None, show_fpm=False)
    qtbot.addWidget(widget)
    widget.set_svs_config({"enabled": False})

    svs_capture.resize_for_offscreen_capture(widget, 1920, 1200)

    assert svs_capture.check_delivered_size(widget.viewport(), 1920, 1200) is None


# ---------------------------------------------------------------------------
# pyefis_rev (AER-1675): a cross-renderer differential only localises a
# defect if a disagreement can be attributed to different code vs different
# GPU, which needs the rendering identity read from the live checkout --
# never a constant someone has to remember to bump.
# ---------------------------------------------------------------------------

def _git_repo(tmp_path, dirty=False):
    repo = tmp_path / "repo"
    repo.mkdir()
    run = lambda *cmd: subprocess.run(
        ["git", *cmd], cwd=repo, capture_output=True, text=True, check=True,
    )
    run("init", "-q")
    run("-c", "user.email=test@test", "-c", "user.name=test",
        "commit", "--allow-empty", "-q", "-m", "init")
    if dirty:
        (repo / "untracked.txt").write_text("scratch")
    return repo


def test_resolve_pyefis_rev_reports_clean_checkout(svs_capture, tmp_path):
    repo = _git_repo(tmp_path)
    rev = svs_capture.resolve_pyefis_rev(repo)
    assert rev != "unknown"
    assert not rev.endswith("-dirty")


def test_resolve_pyefis_rev_flags_dirty_checkout(svs_capture, tmp_path):
    repo = _git_repo(tmp_path, dirty=True)
    rev = svs_capture.resolve_pyefis_rev(repo)
    assert rev.endswith("-dirty")


def test_resolve_pyefis_rev_unknown_outside_a_git_checkout(svs_capture, tmp_path):
    not_a_repo = tmp_path / "not-a-repo"
    not_a_repo.mkdir()
    assert svs_capture.resolve_pyefis_rev(not_a_repo) == "unknown"


def test_write_manifest_writes_sidecar_json_beside_the_frame(svs_capture, tmp_path):
    out = tmp_path / "frame.png"
    out.write_bytes(b"not-really-a-png")
    svs_capture._write_manifest(
        out,
        pyefis_rev="abc1234-dirty",
        capture_mode="windowed",
        requested_size=(800, 600),
        actual_size=(800, 600),
    )

    manifest = tmp_path / "frame.png.json"
    assert manifest.is_file()
    written = json.loads(manifest.read_text())
    assert written == {
        "pyefis_rev": "abc1234-dirty",
        "capture_mode": "windowed",
        "requested_size": [800, 600],
        "actual_size": [800, 600],
        "argv": written["argv"],
        "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
        # The TV12 evidence-sidecar keys (docs/evidence.md).
        "schema": "evidence-sidecar/1",
        "commit": "abc1234-dirty",
        "run": written["run"],
        "device": written["device"],
        "created_utc": written["created_utc"],
        # CERT20a: the CPU state the frame was drawn at, optional (absent when
        # nothing is readable).
        **({"platform": written["platform"]} if "platform" in written else {}),
    }
    assert isinstance(written.get("platform", {}), dict)
    assert written["argv"]  # non-empty; exact value is the pytest invocation
    assert written["run"] and written["device"]


def test_write_manifest_sha256_matches_the_frame_bytes(svs_capture, tmp_path):
    out = tmp_path / "frame.png"
    out.write_bytes(b"some png bytes")
    svs_capture._write_manifest(
        out,
        pyefis_rev="abc1234",
        capture_mode="offscreen",
        requested_size=(1920, 1200),
        actual_size=(1920, 1200),
    )

    manifest = json.loads((tmp_path / "frame.png.json").read_text())
    assert manifest["sha256"] == hashlib.sha256(b"some png bytes").hexdigest()
    assert manifest["capture_mode"] == "offscreen"
    assert manifest["requested_size"] == [1920, 1200]
    assert manifest["actual_size"] == [1920, 1200]


# --- AER-2667: the mock FIX swap must not be silently bypassed -------------

def test_mock_fix_guard_accepts_the_mock_client(svs_capture):
    # Loaded the normal way, the tool's own swap took: fix.client is the mock.
    assert svs_capture.check_mock_fix_bound() is None


def test_mock_fix_guard_rejects_the_real_client(svs_capture):
    import types
    real = types.ModuleType("pyavtools.fix.client")
    err = svs_capture.check_mock_fix_bound(types.SimpleNamespace(client=real))
    assert err is not None and "pyavtools.fix.client" in err


def _load_module_as(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_mock_fix_guard_accepts_the_mock_under_another_import_name(svs_capture):
    # The root conftest binds pyavtools.fix.client to tests.mock_db.client --
    # the same file as the tool's mock_db.client, but a distinct module object.
    # In a full-suite run pyavtools.fix keeps that binding, so an identity-only
    # guard refused a perfectly offline mock (pyEfis #284's red build).
    other = _load_module_as(
        "tests.mock_db.client", _ROOT / "tests" / "mock_db" / "client.py"
    )
    assert other is not svs_capture.mock_db.client
    import types
    assert svs_capture.check_mock_fix_bound(types.SimpleNamespace(client=other)) is None


def test_mock_fix_guard_rejects_a_client_from_another_file(svs_capture, tmp_path):
    impostor = tmp_path / "client.py"
    impostor.write_text("# not the mock\n")
    mod = _load_module_as("pyavtools.fix.client", impostor)
    import types
    err = svs_capture.check_mock_fix_bound(types.SimpleNamespace(client=mod))
    assert err is not None and "not the mock FIX client" in err


def test_wrapper_that_imports_fix_first_is_refused():
    # The AER-2667 shape: a wrapper imports pyavtools.fix (via pyefis) before
    # runpy-ing svs_capture, so the sys.modules swap is too late. Without the
    # guard the tool attaches to a live gateway and its non-daemon reconnect
    # thread outlives main() forever; with it, main refuses with exit 6 before
    # fix.initialize ever runs.
    wrapper = (
        "import runpy, sys\n"
        "import pyavtools.fix\n"
        f"sys.argv = [{str(_ROOT / 'tools' / 'svs_capture.py')!r}, "
        "'--out', '/nonexistent/x.png', '--lat', '34.4', '--lon', '-119.8', "
        "'--alt', '3000', '--timeout', '1']\n"
        f"runpy.run_path({str(_ROOT / 'tools' / 'svs_capture.py')!r}, "
        "run_name='__main__')\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", wrapper],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 6, proc.stderr
    assert "not the mock FIX client" in proc.stderr


class _FakeSettleSVS:
    """Just the attributes ``unsettled_reasons`` reads -- no GL."""

    class _ReadyDB:
        ready = True

    def __init__(self):
        self.gl_failed = False
        self.drew_terrain = True
        self._async_state = {
            "airports": {"key": ("k",), "res": None, "worker": None},
            "obstacles": {"key": ("k",), "res": None, "worker": None},
            "water": {"key": ("k",), "res": None, "worker": None},
        }
        self.water_db = self._ReadyDB()
        self.highway_db = None


def test_unsettled_reasons_empty_when_settled(svs_capture):
    svs = _FakeSettleSVS()
    assert svs_capture.unsettled_reasons(svs, {"airports", "obstacles"}) == []
    assert svs_capture.settled(svs, {"airports", "obstacles"})


def test_unsettled_reasons_names_the_stuck_collector(svs_capture):
    """AER-1816: a timeout has to say which predicate never cleared."""
    svs = _FakeSettleSVS()
    svs._async_state["water"]["res"] = (("k",), None)
    svs._async_state["obstacles"]["key"] = None
    reasons = svs_capture.unsettled_reasons(svs, {"airports", "obstacles"})
    assert reasons == ["obstacles: no key recorded",
                       "water: result pending promotion"]
    assert not svs_capture.settled(svs, {"airports", "obstacles"})


def test_unsettled_reasons_expects_every_open_pack(svs_capture):
    """Water and highways are expected whenever their pack opened, whatever
    the caller's set says; a pack that did not open is not waited on."""
    svs = _FakeSettleSVS()
    svs.highway_db = _FakeSettleSVS._ReadyDB()
    assert svs_capture.unsettled_reasons(svs, {"airports"}) == [
        "highways: never requested"]
    svs.highway_db = None
    svs.water_db = None
    del svs._async_state["water"]
    assert svs_capture.unsettled_reasons(svs, {"airports"}) == []


def test_unsettled_reasons_terrain_and_unrequested_layer(svs_capture):
    svs = _FakeSettleSVS()
    svs.drew_terrain = False
    del svs._async_state["airports"]
    reasons = svs_capture.unsettled_reasons(svs, {"airports"})
    assert reasons == ["terrain: drew_terrain is False",
                       "airports: never requested"]
    assert svs_capture.unsettled_reasons(
        svs, {"airports"}, require_terrain=False) == ["airports: never requested"]


def test_traffic_flag_defaults_off(svs_capture):
    args = svs_capture.parse_args([
        "--out", "x.png", "--lat", "0", "--lon", "0", "--alt", "0",
    ])
    assert args.traffic is None and args.traffic_extra == 0


def test_traffic_seeds_the_injector_scenario_on_the_bus(svs_capture):
    """SVSTFC1: --traffic svs --traffic-extra 14 puts the bench injector's
    six states plus 14 plain targets in a TFC block -- 20 targets -- that
    the SVS's reader takes exactly as it takes the gateway writer's."""
    from pyefis.instruments.ai import svs_traffic
    from pyefis.instruments import traffic as tfc

    args = svs_capture.parse_args([
        "--out", "x.png", "--lat", "34.4258", "--lon", "-119.8415",
        "--alt", "4500", "--heading", "34", "--traffic", "svs",
        "--traffic-extra", "14",
    ])
    svs_capture.seed_mock_fix(args)
    written = svs_capture.seed_traffic(args)
    assert len(written) == 20
    tr = svs_traffic.SVSTraffic(svs_capture.fix.db)
    by = {t.callsign: t for t in tr.targets()}
    assert len(by) == 20
    assert tr.palt_ft() == 4500.0
    assert by["N222AL"].alert and by["N222AL"].vs_fpm == 1000
    assert tfc.is_degraded(by["N333DG"])
    assert by["N444ST"].stale and not by["N111NM"].stale
    assert by["N555AI"].alt_ft is None
    assert by["N666NT"].trk_deg is None and by["N666NT"].ttyp == 0
    assert by["N111NM"].alt_ft == 5000.0
    # every one inside the forward fan, so the SVS draws all 20
    cam = svs_traffic.Camera(34.4258, -119.8415, 4500.0, 34.0, 0.0,
                             480 / 50.0, 16.0, 480)
    uvs = {"t" + c: (0, 0, 0.05, 0.1) for c in "0123456789+-"}
    geo = svs_traffic.build(tr.targets(), cam, 4500.0, None,
                            by["N444ST"].t_write, uvs)
    assert len(geo.drawn) == 20
