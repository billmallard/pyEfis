import json, os, sys, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication
app = QApplication([])
import pyavtools.fix as fix
from pyefis import build_identity
from pyefis.instruments import about

class DB:
    def __init__(s, v): s.v = v
    def get_item(s, k, wait=True):
        return type("I", (), {"value": s.v[k]})()

out, case = sys.argv[1], sys.argv[2]
d = tempfile.mkdtemp()
st = {"ok": True, "packs": [{"id": "navaids-conus", "name": "navaids-conus", "cycle": "2612",
      "notice": "Experimental / Amateur-Built use only. Not certified."}]}
if case == "known":
    fix.db = DB({"GATEWAY_VERSION": "2.3.0", "GATEWAY_BUILD": "baseline-2026-12-03"})
    st["updater"] = {"version": "0.9.0", "build": "commit 3f1c2a9b7e40"}
else:
    fix.db = DB({"GATEWAY_VERSION": "2.3.0", "GATEWAY_BUILD": ""})
p = os.path.join(d, "status.json"); open(p, "w").write(json.dumps(st))
w = about.AboutSystem(status_path=p, ack_path=os.path.join(d, "none.jsonl"))
w.resize(800, 480); w.show(); app.processEvents()
w.grab().save(out)
print([l.text() for l in w.builds])
