"""DRM fdinfo parsing for tools/bench_hidden_tab_cost.py (AER-7823)."""

import importlib.util
import sys
from pathlib import Path

import pytest

_TOOLS = Path(__file__).resolve().parents[2] / "tools"


@pytest.fixture(scope="module")
def harness():
    # The tool swaps in the mock FIX client at import, the same as
    # svs_capture; nothing here talks to a gateway.
    sys.path.insert(0, str(_TOOLS))
    spec = importlib.util.spec_from_file_location(
        "bench_hidden_tab_cost", _TOOLS / "bench_hidden_tab_cost.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Captured from the Beelink (i915, kernel 7.0) and the Pi 5 (v3d, 6.18).
I915 = """pos:\t0
flags:\t02400002
drm-driver:\ti915
drm-client-id:\t7498
drm-pdev:\t0000:00:02.0
drm-total-system0:\t85148 KiB
drm-shared-system0:\t16468 KiB
drm-resident-system0:\t85148 KiB
drm-total-stolen-system0:\t0
drm-engine-render:\t90322960 ns
drm-engine-copy:\t0 ns
drm-engine-capacity-render:\t1
"""

V3D = """pos:\t0
drm-driver:\tv3d
drm-client-id:\t538
drm-engine-bin: \t1087430168 ns
v3d-jobs-bin: \t0 jobs
drm-engine-render: \t18090639552 ns
drm-total-memory:\t97312 KiB
drm-shared-memory:\t27024 KiB
drm-resident-memory:\t70288 KiB
"""


def test_i915_counts_total_memory_and_engine_time(harness):
    assert harness.parse_fdinfo(I915) == ("7498", "i915", 85148, 90322960)


def test_v3d_counts_total_memory_and_engine_time(harness):
    assert harness.parse_fdinfo(V3D) == (
        "538", "v3d", 97312, 1087430168 + 18090639552)


def test_units_and_bare_bytes(harness):
    text = ("drm-driver:\tx\ndrm-client-id:\t1\n"
            "drm-total-vram0:\t2 MiB\ndrm-total-gtt:\t4096\n")
    assert harness.parse_fdinfo(text)[2] == 2 * 1024 + 4


def test_non_drm_fd_is_ignored(harness):
    assert harness.parse_fdinfo("pos:\t0\nflags:\t02\n") is None
