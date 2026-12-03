"""AER-7014 (ADF3): the pyEfis half of the bench run.

Connects to gateway.py's private netfix port and drives this branch's own
widgets, offscreen, the way a pilot would:

  probe   X-Plane's ADF read directly (RREF on its own socket): the truth
  mode    the RADIO screen's mode button (buttons/adf1-mode.yaml), clicked
          until the bus reads ADF; then BFO, ANT and ADF again. X-Plane's
          adf1_power must follow each press.
  detune  the RADIO screen's frequency (includes/radio/adf1.yaml) entered
          digit by digit to 0400.0: no NDB there, X-Plane's ident goes empty
  map     the moving map at the aircraft's position on the bench's navaid
          pack: tap Hunter Liggett NDB (HGT, 209 kHz), press TUNE ADF on its
          banner. X-Plane's ADF must read 209 kHz and identify HGT.
  hold    log 60 s more
The sim's ADF frequency and power are put back at the end.

Writes out/drive.log, out/xplane.csv (5 Hz) and out/*.png (the map banner,
the toast after TUNE ADF, and the RADIO control head).

Usage: drive.py <pyefis-tree> <outdir> --navaids PATH [--xp HOST]
                [--xp-port N] [--netfix-port N] [--max-s S]
"""
import argparse
import csv
import os
import socket
import struct
import sys
import threading
import time

ap = argparse.ArgumentParser()
ap.add_argument("src")
ap.add_argument("out")
ap.add_argument("--navaids", required=True)
ap.add_argument("--xp", default="10.110.10.167")
ap.add_argument("--xp-port", type=int, default=49000)
ap.add_argument("--netfix-port", type=int, default=3491)
ap.add_argument("--max-s", type=float, default=2700)
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
STOP = os.path.join(a.out, "STOP")
XP = (a.xp, a.xp_port)


def local_addr_for(dest):
    """The local address the kernel routes to `dest` from. X-Plane replies to the
    sender's address, so binding there receives its RREF stream without listening
    on every interface."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(dest)
        return probe.getsockname()[0]
    finally:
        probe.close()


HGT = ("HGT", 209.0)
DETUNE = "0400.0"
ev = open(os.path.join(a.out, "drive.log"), "a", buffering=1)
t0 = time.time()


def log(*x):
    line = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + " ".join(map(str, x))
    ev.write(line + "\n")
    print(line, flush=True)


def stopping():
    return os.path.exists(STOP) or time.time() - t0 > a.max_s


# --- X-Plane, directly: the ADF the sim has ---------------------------------
RAW = ["sim/cockpit2/radios/actuators/adf1_frequency_hz",
       "sim/cockpit2/radios/actuators/adf1_power",
       "sim/cockpit2/radios/indicators/adf1_nav_id[0]",
       "sim/cockpit2/radios/indicators/adf1_nav_id[1]",
       "sim/cockpit2/radios/indicators/adf1_nav_id[2]",
       "sim/cockpit2/radios/indicators/adf1_nav_id[3]",
       "sim/flightmodel/position/latitude",
       "sim/flightmodel/position/longitude"]
SHORT = ["xp_freq", "xp_power", "xp_id0", "xp_id1", "xp_id2", "xp_id3", "xp_lat", "xp_lon"]
xp = {}
quit_ = threading.Event()
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind((local_addr_for(XP), 0))
sock.settimeout(0.5)


def rref(hz):
    for i, p in enumerate(RAW):
        sock.sendto(struct.pack("<4sxii400s", b"RREF", hz, 100 + i, p.encode()), XP)


def dref(path, val):
    sock.sendto(struct.pack("<4sxf500s", b"DREF", float(val), path.encode()), XP)
    log("DREF", path, val)


def xp_rx():
    last = 0
    while not quit_.is_set():
        if time.time() - last > 5:
            rref(10)
            last = time.time()
        try:
            d, _ = sock.recvfrom(4096)
        except socket.timeout:
            continue
        if d[:4] != b"RREF":
            continue
        for k in range(5, len(d) - 7, 8):
            i, v = struct.unpack("<if", d[k:k + 8])
            if 0 <= i - 100 < len(RAW):
                xp[i - 100] = (time.time(), v)
    rref(0)


def xv(i):
    t, v = xp.get(i, (0, None))
    return v if time.time() - t < 2 else None


def xp_ident():
    chars = [xv(i) for i in (2, 3, 4, 5)]
    if any(c is None for c in chars):
        return None
    return "".join(chr(int(c)) for c in chars if int(c) > 0)


phase = ["probe"]


def recorder():
    with open(os.path.join(a.out, "xplane.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["utc", "phase"] + SHORT + ["xp_ident", "bus_ADF1FREQ", "bus_ADF1MODE"])
        while not quit_.is_set():
            vals = [xv(i) for i in range(len(RAW))]
            row = [time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())
                   + ".%dZ" % int(time.time() % 1 * 10), phase[0]]
            row += ["" if v is None else round(v, 5) for v in vals]
            row += [xp_ident() or "", bus("ADF1FREQ"), bus("ADF1MODE")]
            w.writerow(row)
            f.flush()
            time.sleep(0.2)


threading.Thread(target=xp_rx, daemon=True).start()
log("waiting for X-Plane's ADF datarefs")
while not stopping() and any(xv(i) is None for i in range(len(RAW))):
    time.sleep(0.5)
if stopping():
    log("X-Plane never answered; nothing driven")
    quit_.set()
    sys.exit(0)
time.sleep(1)
orig_freq, orig_power = xv(0), xv(1)
log("probe: xp freq", orig_freq, "power", orig_power, "ident", repr(xp_ident()),
    "at", xv(6), xv(7))

# --- this branch's pyEfis, on gateway.py's bus --------------------------------
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(a.src, "src"))
from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication(sys.argv[:1])
import pyavtools.fix as fix  # noqa: E402

fix.initialize({"main": {"FixServer": "127.0.0.1", "FixPort": str(a.netfix_port)}})
import pyefis.hmi as hmi  # noqa: E402
from pyefis.instruments import button  # noqa: E402
from pyefis.instruments import map as moving_map  # noqa: E402
from pyefis.screens.screenbuilder import Screen  # noqa: E402
import yaml  # noqa: E402

hmi.initialize({})
CONFIG = os.path.join(a.src, "src", "pyefis", "config")
head = open(os.path.join(a.src, "HEAD_SHA")).read().strip() \
    if os.path.exists(os.path.join(a.src, "HEAD_SHA")) else "?"
log("drive: pyEfis", head)


def bus(k):
    try:
        i = fix.db.get_item(k)
    except Exception:
        return ""
    return i.value


threading.Thread(target=recorder, daemon=True).start()


def pump(secs):
    end = time.time() + secs
    while time.time() < end:
        app.processEvents()
        time.sleep(0.05)


def wait_for(what, cond, secs):
    end = time.time() + secs
    while time.time() < end and not stopping():
        app.processEvents()
        if cond():
            log("ok:", what, "after %.1f s" % (secs - (end - time.time())))
            return True
        time.sleep(0.1)
    log("FAILED:", what, "within", secs, "s; xp freq", xv(0), "power", xv(1),
        "ident", repr(xp_ident()))
    return False


class _Parent(QWidget):
    """What screenbuilder.Screen and the button read from their parent."""

    def __init__(self, screen_config):
        super().__init__()
        self._screen_config = screen_config
        self.config_path = CONFIG
        self.nodeID = 1
        self.preferences = {
            "style": {"basic": True, "dseg": False, "segmented": False, "ghost": False},
            "styles": {}, "gauges": {}, "enabled": {}, "includes": {}, "buttons": {}}

    def get_config_item(self, child, key):
        return self._screen_config.get(key)

    def getRunningScreen(self):
        return "RADIO"


class _ButtonHost(QWidget):
    """What a button reads from its parent (as tests/instruments/button)."""

    class _Screen:
        nodeID = 1

        @staticmethod
        def getRunningScreen():
            return "RADIO"

    def __init__(self):
        super().__init__()
        self.screenName = "RADIO"
        self.parent = self._Screen()


results = {}
try:
    # --- mode: the RADIO screen's button ------------------------------------
    phase[0] = "mode"
    host = _ButtonHost()
    host.resize(160, 60)
    mode_btn = button.Button(host, config_file=os.path.join(CONFIG, "buttons", "adf1-mode.yaml"))
    mode_btn.resize(160, 60)
    host.show()
    pump(0.5)
    presses = 0
    while bus("ADF1MODE") != 2 and presses < 4:
        QTest.mouseClick(mode_btn._button, Qt.MouseButton.LeftButton)
        presses += 1
        pump(2.5)
    results["mode_adf_first"] = wait_for("X-Plane ADF power 2 (ADF)",
                                         lambda: xv(1) == 2, 5)
    for want, label in ((3, "BFO"), (1, "ANT"), (2, "ADF")):
        QTest.mouseClick(mode_btn._button, Qt.MouseButton.LeftButton)
        results["mode_" + label] = wait_for(
            "button %s -> X-Plane adf1_power %d" % (label, want),
            lambda w=want: xv(1) == w and bus("ADF1MODE") == w, 5)
        log("button text", mode_btn.getTitle())
        pump(1.0)

    # --- detune: the RADIO screen's digit entry -------------------------------
    phase[0] = "detune"
    inst = next(i for i in yaml.safe_load(open(os.path.join(
        CONFIG, "includes", "radio", "adf1.yaml")))["instruments"]
        if i["type"] == "numeric_display")
    screen = Screen(_Parent({
        "layout": {"rows": 8, "columns": 20},
        "instruments": [{"type": "numeric_display", "row": 0, "column": 0,
                         "span": {"rows": 8, "columns": 20},
                         "options": dict(inst["options"])}],
        "encoder": None, "encoder_button": None, "encoder_timeout": None}))
    screen.resize(300, 60)
    screen.init_screen()
    screen.show()
    freq_w = screen.instruments[0]
    pump(0.5)
    freq_w.enc_select()
    for _ in range(len(DETUNE) + 1):
        d = freq_w.encoder_num_digit
        for _turn in range(10):
            if freq_w.encoder_num_string[d] == DETUNE[d]:
                break
            freq_w.enc_changed(1)
        if freq_w.enc_clicked() is False:
            break
    log("digit entry", freq_w.encoder_num_string)
    freq_w.enc_highlight(False)
    results["detune"] = wait_for("X-Plane ADF 400 kHz, no ident",
                                 lambda: xv(0) == 400 and xp_ident() == "", 8)

    # --- map: tap HGT, press TUNE ADF ----------------------------------------
    phase[0] = "map"
    m = moving_map.MovingMap()
    m.navaid_db_path = a.navaids
    m.resize(800, 480)
    m.orientation = "north_up"
    m._range_nm = 40.0
    m._build_layers()
    m.show()

    def at_aircraft():
        m._lat, m._lon = bus("LAT"), bus("LONG")

    navl = next(layer for layer in m._layers if layer.id == "navaids")
    end = time.time() + 20
    rows = []
    while time.time() < end:
        at_aircraft()
        m.grab()
        pump(0.3)
        rows = [r for r in navl._painted_rows(m._transform()) if r[0] == HGT[0]]
        if rows:
            break
    if not rows:
        raise RuntimeError("HGT never painted on the map")
    _id, _t, _f, lat, lon = rows[0]
    pt = m._transform().to_screen(lat, lon)
    log("map: HGT painted at", round(pt.x()), round(pt.y()), "freq", _f,
        "aircraft", bus("LAT"), bus("LONG"))
    QTest.mouseClick(m, Qt.MouseButton.LeftButton, pos=QPoint(round(pt.x()), round(pt.y())))
    pump(0.3)
    tgt = m.pointer_waypoint()
    log("map: banner on", tgt and (tgt.id, tgt.type, tgt.freq), m.pointer_banner_text())
    m.grab().save(os.path.join(a.out, "map_banner.png"))
    rect = next(r for r, cb in m._ui_targets if getattr(cb, "__name__", "") == "banner_tune_adf")
    QTest.mouseClick(m, Qt.MouseButton.LeftButton,
                     pos=QPoint(round(rect.center().x()), round(rect.center().y())))
    pump(0.3)
    m.grab().save(os.path.join(a.out, "map_toast.png"))
    log("map: toast", repr(m._toast), "bus ADF1FREQ", bus("ADF1FREQ"))
    results["map_tune"] = wait_for("X-Plane ADF 209 kHz identifying HGT",
                                   lambda: xv(0) == HGT[1] and xp_ident() == HGT[0], 10)
    pump(1.0)
    head_w = QWidget()
    head_w.resize(300, 60)
    mode_btn.setParent(head_w)
    mode_btn.setGeometry(0, 0, 80, 60)
    freq_w.setParent(head_w)
    freq_w.setGeometry(90, 0, 210, 60)
    head_w.show()
    pump(0.5)
    head_w.grab().save(os.path.join(a.out, "radio_head.png"))

    phase[0] = "hold"
    end = time.time() + 60
    while time.time() < end and not stopping():
        pump(1.0)
    log("hold end: xp freq", xv(0), "power", xv(1), "ident", repr(xp_ident()))
finally:
    phase[0] = "restore"
    log("results", results)
    try:
        f_item = fix.db.get_item("ADF1FREQ")
        f_item.value = orig_freq
        f_item.output_value()
        p_item = fix.db.get_item("ADF1MODE")
        p_item.value = int(orig_power) if int(orig_power) in (0, 1, 2, 3) else 2
        p_item.output_value()
        pump(2.5)
    except Exception as e:
        log("restore via bus failed", e)
    dref("sim/cockpit2/radios/actuators/adf1_frequency_hz", orig_freq)
    dref("sim/cockpit2/radios/actuators/adf1_power", orig_power)
    time.sleep(1)
    log("restored: xp freq", xv(0), "power", xv(1))
    quit_.set()
    log("done", "PASS" if results and all(results.values()) else "FAIL")
    fix.stop()
