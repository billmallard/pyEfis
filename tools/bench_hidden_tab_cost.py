"""Measure what an SVS in an unselected tab_section tab costs (BRF30, AER-7823).

Builds one full-window ``tab_section`` through the real ``Screen`` /
``create_instrument()`` path. Tab 0 is the selected tab; tabs 1..N each hold a
``virtual_vfr`` (the AI widget with GL synthetic vision). The mock FIX db is fed
a slow climbing turn at 10 Hz, so every hidden widget's FIX slots fire as they
would in flight. After a warm-up, the process's own CPU time, RSS, thread count
and DRM fdinfo counters (GPU memory and GPU engine time, per DRM client) are
sampled over a fixed window, and one JSON object is printed.

Modes:

* ``--hidden N``         N SVS tabs that are never selected.
* ``--visit S``          select each SVS tab for S seconds first, then return to
                         tab 0 -- the realistic case: the pilot looked at the
                         tab, then left it, so its GL buffers exist.
* ``--visible-svs``      put an SVS in tab 0 as well: the reference cost of one
                         SVS on screen, to judge the hidden numbers against.

Run one configuration per process, so each starts from a clean GL context::

    python tools/bench_hidden_tab_cost.py --hidden 2 --visit 15 \\
        --svs-config svs.json --out run.json

``--svs-config`` is a JSON object of ``svs_*`` options (the same flat keys a
screen YAML carries), so a bench run can reuse its live screen's data paths.
Without it only terrain is configured, from ``--tiles``.
"""

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

# svs_capture swaps in the mock FIX client at import; it has to come first.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import svs_capture  # noqa: E402

import pyavtools.fix as fix  # noqa: E402
from PyQt6.QtCore import Qt, QTimer  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

import pyefis.hmi as hmi  # noqa: E402
from pyefis.instruments.ai import AI  # noqa: E402
from pyefis.instruments.tab_section import TabSection  # noqa: E402
from pyefis.screens.screenbuilder import Screen  # noqa: E402

_STAT_CLK = os.sysconf("SC_CLK_TCK")
_KIB_PER_UNIT = {"KiB": 1, "MiB": 1024, "GiB": 1024 * 1024}


class _Main(QWidget):
    """The slice of gui.Main a Screen reads (cf. tests/screens/_TestParent)."""

    def __init__(self, config):
        super().__init__()
        self._config = config
        self.config_path = ""
        self.nodeID = 1
        self.preferences = {
            "style": {"basic": True, "dseg": False, "segmented": False,
                      "ghost": False},
            "styles": {}, "gauges": {}, "enabled": {}, "includes": {},
            "buttons": {},
        }

    def get_config_item(self, child, key):
        return self._config.get(key)

    def getRunningScreen(self):
        return "BENCH"


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--hidden", type=int, default=0)
    p.add_argument("--visible-svs", action="store_true")
    p.add_argument("--visit", type=float, default=0.0, metavar="S")
    p.add_argument("--warmup", type=float, default=20.0)
    p.add_argument("--measure", type=float, default=60.0)
    p.add_argument("--svs-config", default=None)
    p.add_argument("--tiles", default=None)
    p.add_argument("--lat", type=float, default=34.4275)
    p.add_argument("--lon", type=float, default=-119.8546)
    p.add_argument("--alt", type=float, default=2500.0)
    p.add_argument("--heading", type=float, default=87.0)
    p.add_argument("--fullscreen", action="store_true")
    p.add_argument("--width", type=int, default=1024)
    p.add_argument("--height", type=int, default=600)
    p.add_argument("--label", default="")
    p.add_argument("--out", default=None)
    return p.parse_args(argv)


def svs_options(args):
    opts = {}
    if args.svs_config:
        with open(args.svs_config) as f:
            opts.update(json.load(f))
    opts["svs_enabled"] = True
    opts.setdefault("svs_renderer", "opengl")
    if args.tiles:
        opts["svs_tile_path"] = args.tiles
    return opts


def screen_config(args):
    vvfr = {"type": "virtual_vfr", "row": 0, "column": 0,
            "span": {"rows": 1, "columns": 1}, "options": svs_options(args)}
    tabs = [{"label": "Selected", "layout": {"rows": 1, "columns": 1},
             "instruments": [dict(vvfr)] if args.visible_svs else []}]
    for i in range(args.hidden):
        tabs.append({"label": f"SVS {i + 1}", "layout": {"rows": 1, "columns": 1},
                     "instruments": [dict(vvfr)]})
    return {
        "layout": {"rows": 1, "columns": 1},
        "instruments": [{"type": "tab_section", "row": 0, "column": 0,
                         "span": {"rows": 1, "columns": 1},
                         "options": {"default_tab": 0}, "tabs": tabs}],
        "encoder": None, "encoder_button": None, "encoder_timeout": None,
    }


def cpu_seconds():
    with open("/proc/self/stat") as f:
        fields = f.read().rsplit(")", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / _STAT_CLK


def status_fields():
    out = {}
    with open("/proc/self/status") as f:
        for line in f:
            key, _, value = line.partition(":")
            if key in ("VmRSS", "Threads"):
                out[key] = int(value.split()[0])
    return out


def cma_free_kib():
    """System-wide free CMA (the Pi 5's scarce pool, AER-2002); None if absent."""
    with open("/proc/meminfo") as f:
        for line in f:
            if line.startswith("CmaFree:"):
                return int(line.split()[1])
    return None


def parse_fdinfo(text):
    """One DRM fdinfo record -> (client id, driver, memory KiB, engine ns),
    or None for a non-DRM fd. Memory sums every ``drm-total-<region>``;
    engine time sums every ``drm-engine-<engine>`` given in ns (i915's
    ``drm-engine-capacity-*`` is a count and carries no unit)."""
    if "drm-driver" not in text:
        return None
    rec = {}
    for line in text.splitlines():
        key, _, value = line.partition(":")
        rec[key.strip()] = value.strip()
    mem_kib = 0
    engine_ns = 0
    for key, value in rec.items():
        parts = value.split()
        if not parts or not parts[0].isdigit():
            continue
        if key.startswith("drm-total-"):
            if len(parts) == 1:
                mem_kib += int(parts[0]) // 1024  # a bare value is bytes
            else:
                mem_kib += int(parts[0]) * _KIB_PER_UNIT.get(parts[1], 0)
        elif key.startswith("drm-engine-") and parts[-1] == "ns":
            engine_ns += int(parts[0])
    return rec.get("drm-client-id"), rec.get("drm-driver"), mem_kib, engine_ns


def drm_clients():
    """DRM fdinfo per client id: memory (KiB) and engine time (ns).

    Several fds can share one client (the i915 render node is opened more
    than once), so clients are keyed by drm-client-id, never summed per fd.
    """
    clients = {}
    for fd in os.listdir("/proc/self/fdinfo"):
        try:
            with open(f"/proc/self/fdinfo/{fd}") as f:
                parsed = parse_fdinfo(f.read())
        except OSError:
            continue
        if parsed is None or parsed[0] is None or parsed[0] in clients:
            continue
        cid, driver, mem_kib, engine_ns = parsed
        clients[cid] = {"driver": driver, "mem_kib": mem_kib,
                        "engine_ns": engine_ns}
    return clients


def sample():
    clients = drm_clients()
    return {
        "t": time.monotonic(),
        "cpu_s": cpu_seconds(),
        **status_fields(),
        "gpu_mem_kib": sum(c["mem_kib"] for c in clients.values()),
        "gpu_engine_ns": sum(c["engine_ns"] for c in clients.values()),
        "drm_drivers": sorted({c["driver"] for c in clients.values()}),
        "cma_free_kib": cma_free_kib(),
    }


def ai_widgets(section):
    return [w for page in section._pages for w in page.findChildren(AI)]


class Flight:
    """A slow climbing turn on the mock FIX db, written at 10 Hz."""

    def __init__(self, args):
        self.args = args
        self.t0 = time.monotonic()

    def step(self):
        t = time.monotonic() - self.t0
        head = (self.args.heading + 1.5 * t) % 360.0  # half-standard rate
        dist_nm = 120.0 / 3600.0 * t
        lat = self.args.lat + dist_nm / 60.0 * math.cos(math.radians(head))
        lon = self.args.lon + dist_nm / 60.0 * math.sin(math.radians(head)) \
            / math.cos(math.radians(self.args.lat))
        for key, value in (("HEAD", head), ("TRACK", head), ("ROLL", 12.0),
                           ("PITCH", 2.0), ("LAT", lat), ("LONG", lon),
                           ("ALT", self.args.alt + 5.0 * t),
                           ("TALT", self.args.alt + 5.0 * t)):
            fix.db.set_value(key, value)


def main(argv=None):
    args = parse_args(argv)
    error = svs_capture.check_mock_fix_bound()
    if error is not None:
        print(error, file=sys.stderr)
        return 6
    svs_capture.seed_mock_fix(argparse.Namespace(
        lat=args.lat, lon=args.lon, alt=args.alt, heading=args.heading,
        pitch=0.0, roll=0.0, magvar=0.0))

    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication([])
    hmi.initialize({})

    main_win = _Main(screen_config(args))
    screen = Screen(main_win)
    main_win.resize(args.width, args.height)
    screen.resize(args.width, args.height)
    screen.init_screen()
    if args.fullscreen:
        main_win.showFullScreen()
    else:
        main_win.show()
    section = screen.instruments[0]
    assert isinstance(section, TabSection)

    flight = Flight(args)
    feed = QTimer()
    feed.timeout.connect(flight.step)
    feed.start(100)

    widgets = ai_widgets(section)
    ticks = {id(w): 0 for w in widgets}
    for w in widgets:
        w._frame_timer.timeout.connect(
            lambda wid=id(w): ticks.__setitem__(wid, ticks[wid] + 1))

    # Timeline: visit each SVS tab, return to tab 0, warm up, measure.
    plan = []
    t = 0.0
    if args.visit > 0:
        for i in range(1, section.tab_bar.count()):
            plan.append((t, "show", i))
            t += args.visit
        plan.append((t, "show", 0))
    plan.append((t + args.warmup, "begin", None))
    plan.append((t + args.warmup + args.measure, "end", None))

    result = {"label": args.label, "hidden": args.hidden,
              "visible_svs": args.visible_svs, "visit_s": args.visit,
              "warmup_s": args.warmup, "measure_s": args.measure,
              "platform": QApplication.platformName(),
              "size": [screen.width(), screen.height()]}
    state = {}
    t_start = time.monotonic()

    def run_plan():
        now = time.monotonic() - t_start
        while plan and plan[0][0] <= now:
            _, what, arg = plan.pop(0)
            if what == "show":
                section._show_tab(arg)
            elif what == "begin":
                state["a"] = sample()
                state["ticks"] = dict(ticks)
            elif what == "end":
                b = sample()
                a = state["a"]
                wall = b["t"] - a["t"]
                result.update({
                    "wall_s": round(wall, 2),
                    "cpu_pct": round(100.0 * (b["cpu_s"] - a["cpu_s"]) / wall, 2),
                    "gpu_busy_pct": round(
                        100.0 * (b["gpu_engine_ns"] - a["gpu_engine_ns"])
                        / 1e9 / wall, 2),
                    "gpu_mem_kib": b["gpu_mem_kib"],
                    "rss_kib": b["VmRSS"],
                    "threads": b["Threads"],
                    "drm_drivers": b["drm_drivers"],
                    "cma_free_kib": b["cma_free_kib"],
                    "svs_widgets": [{
                        "visible": w.isVisible(),
                        "timer_active": w._frame_timer.isActive(),
                        "timer_ticks_per_s": round(
                            (ticks[id(w)] - state["ticks"][id(w)]) / wall, 1),
                        "drew_terrain": bool(getattr(
                            w._live_svs(), "drew_terrain", False)),
                        "gl_failed": bool(getattr(
                            w._live_svs(), "gl_failed", False)),
                    } for w in widgets],
                })
                line = json.dumps(result)
                print(line, flush=True)
                if args.out:
                    with open(args.out, "a") as f:
                        f.write(line + "\n")
                app.quit()

    clock = QTimer()
    clock.timeout.connect(run_plan)
    clock.start(50)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
