"""Bench frames for FUELC4 (pyEfis#814): the EMS2 page and the fuel-load
panel against a real fix-gateway `fuel` plugin.

Run on the bench, from a pyEfis tree at the branch, with fix-gateway's
source beside it:

    python docs/aer-8179-evidence/bench_frames.py <fixgw_src> <out_dir> [WxH]

It starts a private gateway from <fixgw_src> on its own netfix port (3591),
from a copy of the stock config with only netfix, compute and fuel running,
so the bench's own gateway and display are untouched. A feeder writes
FUELF1 = 9.5 gal/hr, TACH1 = 2400 rpm and 15 gal in each tank twice a second.
The EMS2 screen from this tree's config is built by the screen builder,
offscreen, connected to that gateway through the real pyavtools client; the
panel's touch targets are pressed, so every FUELCMD line goes over netfix to
the plugin and every answer on the frames is the plugin's. Button bars are
stripped, as in tests/screenshots/generate_screenshots.py.
"""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

PORT = 3591


def start_gateway(src, work):
    cfg = os.path.join(work, "config")
    shutil.copytree(os.path.join(src, "fixgw", "config"), cfg)
    with open(os.path.join(cfg, "connections", "netfix.yaml")) as f:
        text = f.read()
    with open(os.path.join(cfg, "connections", "netfix.yaml"), "w") as f:
        f.write(text.replace("port: 3490", "port: %d" % PORT))
    with open(os.path.join(cfg, "preferences.yaml")) as f:
        prefs = f.read()
    keep = {"NETFIX", "COMPUTE", "FUEL", "SYSTEM", "ANNUNCIATE"}
    out, section = [], False
    for line in prefs.splitlines():
        if line.startswith("enabled:"):
            section = True
        elif section and line and not line.startswith(" "):
            section = False
        if section and line.strip() and not line.strip().startswith("#") \
                and line.startswith("  ") and ":" in line:
            name = line.split(":")[0].strip()
            line = "  %s: %s" % (name, "true" if name in keep else "false")
        out.append(line)
    with open(os.path.join(cfg, "preferences.yaml"), "w") as f:
        f.write("\n".join(out) + "\n")
    with open(os.path.join(cfg, "preferences.yaml.custom"), "w") as f:
        f.write("enabled:\n  QUORUM: false\n")
    env = dict(os.environ, PYTHONPATH=src)
    env.pop("INVOCATION_ID", None)
    log = open(os.path.join(work, "gateway.log"), "w")
    proc = subprocess.Popen(
        [sys.executable, "-c",
         "import sys; sys.argv=['fixgw','--config-file',%r]; "
         "from fixgw.server import main; main()" % os.path.join(cfg, "default.yaml")],
        env=env, stdout=log, stderr=subprocess.STDOUT)
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", PORT), 0.2).close()
            return proc
        except OSError:
            time.sleep(0.2)
    proc.kill()
    raise SystemExit("private gateway did not open port %d" % PORT)


def feeder(stop):
    s = socket.create_connection(("127.0.0.1", PORT))
    s.settimeout(0.1)
    while not stop.is_set():
        for key, value in (("FUELF1", 9.5), ("TACH1", 2400), ("FUELQ1", 15.0),
                           ("FUELQ2", 15.0), ("FUELQ3", 15.0)):
            s.sendall(("@w%s;%s\n" % (key, value)).encode())
        try:
            while s.recv(4096):
                pass
        except OSError:
            pass
        time.sleep(0.5)
    s.close()


def main():
    src, out = sys.argv[1], sys.argv[2]
    w, h = (int(v) for v in (sys.argv[3] if len(sys.argv) > 3 else "1920x1080").split("x"))
    os.makedirs(out, exist_ok=True)
    work = tempfile.mkdtemp(prefix="fuelc4-")
    gw = start_gateway(src, work)
    stop = threading.Event()
    threading.Thread(target=feeder, args=(stop,), daemon=True).start()
    try:
        frames(out, w, h)
    finally:
        stop.set()
        gw.terminate()
        gw.wait(10)
        print("gateway log:", os.path.join(work, "gateway.log"))


def frames(out, w, h):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.abspath("src"))
    sys.path.insert(0, os.path.abspath("."))
    from PyQt6.QtWidgets import QApplication
    app = QApplication([])
    import yaml
    import pyavtools.fix as fix
    fix.initialize({"main": {"FixServer": "127.0.0.1", "FixPort": str(PORT)}})
    assert fix.db.wait_for_initialization(30), "no key list from the gateway"
    import pyefis.cfg as cfg
    import pyefis.hmi as hmi
    from pyefis.main import merge_dict
    from tests.screenshots import gui
    hmi.initialize({})
    root = os.path.abspath("src/pyefis/config")
    with open(os.path.join(root, "preferences.yaml")) as f:
        prefs = yaml.safe_load(f)
    custom = os.path.join(root, "preferences.yaml.custom")
    if os.path.exists(custom):
        with open(custom) as f:
            merge_dict(prefs, yaml.safe_load(f))
    prefs.setdefault("enabled", {})["BUTTONS"] = False
    config = cfg.from_yaml(os.path.join(root, "default.yaml"), preferences=prefs)
    screen = dict(config["screens"]["EMS2"])

    def chrome(i):
        t = str(i.get("type", "")) if isinstance(i, dict) else ""
        return t in ("button", "ganged_button") or (
            t.startswith("include,") and "BUTTON" in t.split(",", 1)[1].upper())
    screen["instruments"] = [i for i in screen["instruments"] if not chrome(i)]
    gui.initialize({"main": dict(config["main"], screenWidth=w, screenHeight=h),
                    "screens": {"TEST": screen}}, root, prefs, fullscreen=False)
    win = gui.mainWindow
    win.resize(w, h)
    win.scr.object.resize(w, h)

    def wait(s):
        end = time.monotonic() + s
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.02)

    def save(name):
        wait(0.3)
        path = os.path.join(out, name + ".png")
        assert win.grab().save(path)
        print("wrote", path)

    from pyefis.instruments.fuel_computer import FuelLoad, ACCEPTED, REFUSED

    def press(panel, kind, value=None):
        for k, v, rect in panel.regions():
            if k == kind and (value is None or v == value):
                panel.press_at(rect.center().x(), rect.center().y())
                return
        raise AssertionError((kind, value))

    def answered(tile, s=5):
        end = time.monotonic() + s
        while time.monotonic() < end and tile.command.state not in (ACCEPTED, REFUSED):
            wait(0.1)
        print("answer:", tile.command.state, repr(tile.command.message))

    wait(4)
    save("bench_no_load")
    tile = win.findChildren(FuelLoad)[0]
    tile.press()
    panel = tile.panel
    press(panel, "verb", "SET")
    for k in "48":
        press(panel, "key", k)
    save("bench_panel_set_48")
    press(panel, "send")
    answered(tile)
    save("bench_panel_accepted")
    press(panel, "verb", "ADD")
    for k in "20":
        press(panel, "key", k)
    press(panel, "send")
    answered(tile)
    save("bench_panel_refused")
    wait(4)
    save("bench_gap_before_same")
    # The gateway booted with the engine running, so it set GAP, and SET
    # @START carried the run gap (brief sections 2 and 3). SAME confirms.
    press(panel, "verb", "SAME")
    press(panel, "send")
    answered(tile)
    save("bench_panel_same")
    press(panel, "close")
    wait(6)
    save("bench_load_set")
    win.close()


if __name__ == "__main__":
    main()
