"""FAFIF1 bench, step 1: an offscreen Flight Plan page from this branch, on the
live bus, loads KABQ RNAV H03-Z via TNTOE through its own PROC page and goes
Direct-To TNTOE. Writes RUN/loaded.json and RUN/page_*.png, then exits.
    python load.py RUN PYEFIS_TREE"""
import json, os, sys, time
from types import SimpleNamespace
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
RUN, TREE = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(TREE, "src"))
DATA = "/data/makerplane-data"
APT, IDENT, TRANS, IAF = "KABQ", "H03-Z", "TNTOE", "TNTOE"
import pyavtools.fix as pfix
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication
app = QApplication(sys.argv)
from pyefis import fix_watchdog
fix_watchdog.use_spec_flag_order()
pfix.initialize({"main": {"FixServer": "127.0.0.1", "FixPort": 3490}}, timeout=60)
from pyefis.instruments import flight_plan
from pyefis.flightplan import model as fp_model
import pyefis
w = flight_plan.FlightPlan(None)
w.parent = SimpleNamespace(parent=SimpleNamespace(screenWidth=1920, screenHeight=1080, screenDiagonalInches=21.5))
w.procedures_db_path = os.path.join(DATA, "procedures/current/procedures.sqlite")
w.navaid_db_path = os.path.join(DATA, "navaids/current/navaids.sqlite")
w.nasr_db_path = os.path.join(DATA, "navdata/current/airports.sqlite")
w.resize(649, 993)
st = {"step": "wait", "t": time.time()}
out = {"pyefis": pyefis.__file__}
def grab(name):
    w.grab().save(os.path.join(RUN, f"page_{name}.png"))
def finish(ok, why=""):
    out.update(ok=ok, why=why)
    json.dump(out, open(os.path.join(RUN, "loaded.json"), "w"), indent=1)
    print(json.dumps(out)); sys.stdout.flush()
    os._exit(0 if ok else 1)
def tick():
    now = time.time()
    try:
        if now - st["t"] > 90:
            finish(False, f"timeout in {st['step']}")
        if st["step"] == "wait":
            if w._bridge.available:
                w._plan = fp_model.FlightPlan(name=APT)
                w._open_proc_page("approach")
                w._proc_set_airport(APT)
                procs = [p for _l, p in w._proc_choices("proc") if p.ident == IDENT]
                if not procs:
                    finish(False, "no procedure")
                w._proc_pick("proc", procs[0])
                w._proc_pick("transition", TRANS)
                grab("proc")
                w._proc_load()
                out["slots"] = [(x.id, x.pt, x.role, x.alt) for x in w._plan.waypoints]
                out["message"] = w._message
                grab("loaded")
                st.update(step="dto", t=now)
        elif st["step"] == "dto":
            seq, ld = pfix.db.get_item("FPLSEQ").value, pfix.db.get_item("FPLLDSEQ").value
            if seq is not None and seq == ld and now - st["t"] > 2:
                ids = [x.id for x in w._plan.waypoints]
                w._open_dto_page(); w._select_dto_tab("FPL"); w._dto_select_fpl(ids.index(IAF))
                w._dto_activate()
                st.update(step="active", t=now)
        elif st["step"] == "active":
            if str(w._engine_value("WPNAME", "") or "") == IAF:
                grab("dto_active")
                finish(True)
    except SystemExit:
        raise
    except Exception as e:
        finish(False, f"{type(e).__name__}: {e}")
t = QTimer(); t.timeout.connect(tick); t.start(250)
app.exec()
