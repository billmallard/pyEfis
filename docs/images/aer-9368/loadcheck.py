"""DATAPATH1: open every path the Data Status page shows with the loader
its editor field feeds. Prints one line per path."""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pyefis.instruments import data_status as ds
root = ds.data_root()
import json
status = ds.load_status(ds.DEFAULT_STATUS_PATH)
rows = ds.display_rows(status["packs"])

def sqlite_tables(p):
    import sqlite3
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    n = con.execute("select count(*) from sqlite_master where type='table'").fetchone()[0]
    con.close()
    return n

def check(kind, p):
    if kind == "charts":
        from pyefis.instruments.map.chart_tiles import ChartTiles, find_sources
        t = ChartTiles(p)
        return f"ChartTiles.ready={t.ready} sources={len(find_sources(p))}"
    if kind == "terrain":
        import glob
        n = len(glob.glob(os.path.join(p, "*", "*.hgt")))
        return f"hgt tiles={n}"
    if kind == "navdata":
        from pyefis.instruments.ai.airport_db import NASRAirportDB
        return f"NASRAirportDB.ready={NASRAirportDB(p).ready}"
    if kind == "airports":
        from pyefis.instruments.ai.airport_db import make_airport_db
        db = make_airport_db({"airport_provider_dir": p})
        return f"make_airport_db(provider_dir) -> {type(db).__name__ if db else None}"
    if kind == "obstacles":
        from pyefis.instruments.ai.obstacle_db import ObstacleDB
        return f"ObstacleDB.ready={ObstacleDB(p).ready}"
    if kind == "airspace":
        from pyefis.instruments.map.airspace_db import AirspaceDB
        return f"AirspaceDB.ready={AirspaceDB(p).ready}"
    if kind == "procedures":
        from pyefis.flightplan.procedures import ProcedureIndex
        return f"ProcedureIndex.ready={ProcedureIndex(p).ready}"
    if kind == "navaids":
        from pyefis.flightplan.waypoints import WaypointIndex
        wi = WaypointIndex(navaids_db_path=p)
        return f"WaypointIndex(navaids only).wait_ready={wi.wait_ready(120)} VORs/fixes={len(wi._entries)}"
    if kind == "highways":
        from pyefis.instruments.ai.highway_db import HighwayDB
        return f"HighwayDB.ready={HighwayDB(p).ready}"
    if kind == "water":
        from pyefis.instruments.ai.water_db import WaterDB
        return f"WaterDB.ready={WaterDB(p).ready}"
    if kind == "gnss":
        return f"json keys={len(json.load(open(p)))}"
    return "no check"

for r in rows:
    p = ds.pack_path(r.get("kind"), root)
    if not p:
        print(f"{r.get('name')}: no path line"); continue
    try:
        res = check(r.get("kind"), p)
    except Exception as e:
        res = f"ERROR {type(e).__name__}: {e}"
    print(f"{r.get('name')} [{r.get('kind')}] {p} exists={os.path.exists(p)} {res}")
