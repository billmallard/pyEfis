"""Offscreen render of the Direct-To NRST APT tab (NRSTRWY1, AER-7814).

Usage (from the repo root, PYTHONPATH=src):
    QT_QPA_PLATFORM=offscreen python3 docs/images/aer-7814/render.py <out.png> <min_runway_ft|none> [select_ident]
Runs the real FlightPlan widget's paint against a stub nearest index holding
the airports around Santa Ynez with their real longest-runway lengths.
"""
import sys
from types import SimpleNamespace

sys.path.insert(0, ".")
import tests.mock_db.client as mc, tests.mock_db.scheduler as ms
sys.modules["pyavtools.fix.client"] = mc     # as conftest.py: in-memory FIX db
sys.modules["pyavtools.scheduler"] = ms
from PyQt6.QtWidgets import QApplication

app = QApplication(sys.argv[:1])
from pyavtools import fix
fix.initialize({"main": {"FixServer": "localhost", "FixPort": "3490"}})

from pyefis.flightplan import fixbridge, geo, model as fp_model
from tests.instruments.flight_plan import test_bearings_magnetic as tb

# The flight-plan bridge's keys, as the page test defines them, so the page
# opens as it does against a gateway (else it shows GATEWAY KEYS MISSING).
for key, dtype, blank in fixbridge.route_key_specs():
    tb._define(fix, key, dtype, blank)
for key, dtype in tb._ENGINE.items():
    tb._define(fix, key, dtype, tb._BLANK[dtype])
tb._define(fix, "MAGVAR", "float", -12.0)
from pyefis.instruments import flight_plan

out, mn = sys.argv[1], sys.argv[2]
sel = sys.argv[3] if len(sys.argv) > 3 else None
AC = (34.64, -120.15)   # 4 NM northwest of KIZA, Santa Ynez
APTS = [("KIZA", 34.6068, -120.0756, 2804), ("KLPC", 34.6656, -120.4676, 4600),
        ("KSBA", 34.4262, -119.8404, 6052), ("KSMX", 34.8989, -120.4576, 6304),
        ("L52", 35.1016, -120.6222, 2325), ("KVBG", 34.7373, -120.5843, 15000),
        ("KSZP", 34.3475, -119.0610, 2702), ("KOXR", 34.2008, -119.2072, 5953)]
rows = []
for ident, lat, lon, rwy in APTS:
    wp = fp_model.Waypoint(id=ident, type="airport", lat=lat, lon=lon)
    rows.append((wp, geo.distance_nm(*AC, lat, lon), geo.initial_bearing(*AC, lat, lon), rwy))
rows.sort(key=lambda r: r[1])
prefs = {} if mn == "none" else {"nearest": {"min_runway_ft": int(mn)}}
w = flight_plan.FlightPlan(None)
w.parent = SimpleNamespace(parent=SimpleNamespace(
    screenWidth=1920, screenHeight=1080, screenDiagonalInches=21.5, preferences=prefs))
w.resize(960, 1080)
w._ensure_waypoint_index = lambda: SimpleNamespace(
    nearest=lambda lat, lon, types=None: rows, recent=SimpleNamespace(list=lambda: []))
w._aircraft_position = lambda: AC
w._open_dto_page()
w._select_dto_tab("NRST APT")
if sel:
    w._dto_select_nearest(next(r[0] for r in rows if r[0].id == sel))
w.show()
app.processEvents()
assert w.grab().save(out), out
print(out)
