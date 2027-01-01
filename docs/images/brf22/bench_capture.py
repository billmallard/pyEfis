#  SPDX-License-Identifier: GPL-2.0-or-later
"""BRF22 bench capture: the real FPL page on a bench's live fix-gateway.

Builds a hold at present position with an EFC through the widget's own
editor calls, lets the gateway's flight plan engine fly it, and grabs the
page once the engine itself reports FPLPHASE HOLD on the HM slot. Then puts
the route that was loaded back and stops.

The bench has no live position source, so while it runs this feeds a
fixed position (LAT/LONG at the rig, GS 90, GPS_FIX_TYPE 3) to netfix twice
a second. The feed stops before it exits, and those keys go old again.

    QT_QPA_PLATFORM=offscreen PYTHONPATH=<clone>/src \\
        ~/pyEfis/.venv/bin/python bench_capture.py OUTDIR
"""

import copy
import datetime
import os
import socket
import sys
import threading
import time
from types import SimpleNamespace

from PyQt6.QtWidgets import QApplication

LAT, LON = 34.392858, -119.841493
PANE = (649, 993)
BEELINK = SimpleNamespace(screenWidth=1920, screenHeight=1080, screenDiagonalInches=21.5)


def feed(stop):
    s = socket.create_connection(("127.0.0.1", 3490), timeout=5)
    while not stop.is_set():
        s.sendall((f"LAT;{LAT}\nLONG;{LON}\nGS;90.0\nTRACK;34.0\nGPS_FIX_TYPE;3\n").encode())
        stop.wait(0.5)
    s.close()


def pump(app, seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


def bus(keys):
    import pyavtools.fix as fix
    return {k: fix.db.get_item(k).value for k in keys}


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    app = QApplication(sys.argv)
    import pyavtools.fix as fix
    fix.initialize({"main": {"FixServer": "127.0.0.1", "FixPort": "3490"}}, timeout=20)
    from pyefis.instruments import flight_plan

    w = flight_plan.FlightPlan(None, font_percent=0.8)
    w.toast_ms = 10 ** 8
    w.parent = SimpleNamespace(parent=BEELINK)
    w.resize(*PANE)
    pump(app, 2)
    assert w._bridge.available, "route keys missing on this gateway"
    w._sync_plan_from_bridge()
    saved = copy.deepcopy(w._plan)
    keys = ["FPLNAME", "FPLCOUNT", "FPLSEQ", "FPLLDSEQ", "FPLSTATE", "FPLPHASE", "FPLACTLEG"]
    print("before", bus(keys), flush=True)

    stop = threading.Event()
    t = threading.Thread(target=feed, args=(stop,), daemon=True)
    t.start()
    try:
        pump(app, 4)
        w._open_ppos_hold_editor()
        assert w._hold_edit is not None, w._message
        now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=15)
        efc = f"{now.hour:02d}{now.minute:02d}"
        w._hold_edit_efc()
        w._modal["value"] = efc
        w._modal_enter()
        w.grab().save(os.path.join(out, "bench_1_editor_efc.png"))
        w._hold_insert()
        for _ in range(60):
            pump(app, 0.5)
            if w._in_hm_hold():
                break
        print("holding", w._in_hm_hold(), bus(keys), flush=True)
        act = int(fix.db.get_item("FPLACTLEG").value)
        print("active slot", w._plan.waypoints[act - 1], flush=True)
        w._message = ""
        w.grab().save(os.path.join(out, "bench_2_holding.png"))
        print("strip", w._hold_efc_shown(), flush=True)
        pump(app, 5)
        w.grab().save(os.path.join(out, "bench_3_holding_5s_later.png"))
        print("strip", w._hold_efc_shown(), flush=True)
    finally:
        w._hold_edit = None
        w._modal = None
        w._plan = saved
        w._plan_dirty = True
        w._commit()
        pump(app, 3)
        stop.set()
        t.join(2)
        print("after", bus(keys), flush=True)
        fix.stop()


if __name__ == "__main__":
    main()
