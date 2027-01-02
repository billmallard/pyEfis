#!/usr/bin/env python3
"""LEGDRAW1 (pyEfis#1229, AER-9726): the engine keys the map draws from, at
the three moments of the PTURN2 bench picture, from the flight itself.

PTURN2's coupled flight (docs/evidence/pturn2/coupled/f1) logged the bus at
5 Hz but not FPLFRLAT/FPLFRLON, the FROM point the map draws the active leg
from. This feeds that flight's logged positions, one row at a time, through
fix-gateway's own flight-plan engine with the plan the page loaded (the
approach through RW24; the missed is not needed for the legs flown), starting
with the same Direct-To BZM. At each moment it checks the engine's leg and
phase against the bus row logged there, then prints the keys.

    python3 replay.py FGW_TREE > moments.json
"""
import gzip
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(sys.argv[1]) / "src"))
import fixgw.plugins.flightplan.engine as engine  # noqa: E402

F1 = pathlib.Path(__file__).resolve().parents[1] / "pturn2" / "coupled" / "f1"
W = engine.Waypoint
BZM = (35.86885278, -81.24052778)
TAWBA = (35.786575, -81.305625)
RW24 = (35.74498333, -81.37956111)
ROUTE = [W("BZM", *BZM, pt="IF"),
         W("TAWBA", *TAWBA, pt="TF", alt="+4200"),
         W("TAWBA", *TAWBA, pt="PI", crs=106.4, dst=10.0, turn="L", alt="+3400", flags=engine.FLAG_IAF),
         W("TAWBA", *TAWBA, pt="CF", crs=241.0, alt="+2700", flags=engine.FLAG_FAF),
         W("RW24", *RW24, pt="CF", crs=241.0, alt="@1243", flags=engine.FLAG_MAP)]
MOMENTS = {"outbound": "map_outbound.json", "in_the_180": "map_in_the_180.json",
           "inbound": "map_inbound.json"}


def main():
    rows = [json.loads(line) for line in gzip.open(F1 / "fix.jsonl.gz", "rt")]
    want = {name: json.loads((F1 / f).read_text())["t"] for name, f in MOMENTS.items()}
    e = engine.Engine()
    e.load_route(ROUTE, "KHKY I24", 1, engine.waypoint_segments(ROUTE))
    page = [json.loads(line) for line in open(F1 / "page.jsonl")]
    t_dto = next(p["t"] for p in page if p["event"] == "direct-to sent")
    started, out, result = False, None, {}
    for r in rows:
        lat, lon = float(r["LAT"]), float(r["LONG"])
        if not started:
            if r["t"] < t_dto:
                continue
            ack, msg = e.handle_command("1 DTO 1", (lat, lon, True, float(r["TRACK"])))
            assert ack == 1, msg
            started = True
        out = e.update(lat, lon, float(r["GS"]), float(r["MAGVAR"]), True, True, 0.01, r["t"],
                       float(r["ALT"]), track_true=float(r["TRACK"]))
        for name, t in want.items():
            if name not in result and r["t"] >= t - 0.1:
                logged = json.loads((F1 / MOMENTS[name]).read_text())
                got = {"FPLSTATE": out["state"], "FPLACTLEG": out["act_leg"], "FPLPHASE": out["phase"],
                       "FPLFRLAT": out["fr_lat"], "FPLFRLON": out["fr_lon"], "WPLAT": out["wp_lat"],
                       "WPLON": out["wp_lon"], "WPNAME": out["wp_name"], "FPLCRS": out["crs"],
                       "FPLXTK": out["xtk"], "WPDIS": out["wp_dis"],
                       "LAT": lat, "LONG": lon, "TRACK": float(r["TRACK"]), "GS": float(r["GS"]),
                       "MAGVAR": float(r["MAGVAR"]), "ALT": float(r["ALT"]), "t": r["t"],
                       "TA": e.turn_anticipations(float(r["GS"]), float(r["MAGVAR"]))}
                for k in ("FPLACTLEG", "FPLPHASE"):
                    assert str(got[k]) == str(logged[k]), (name, k, got[k], logged[k])
                assert abs(got["WPDIS"] - float(logged["WPDIS"])) < 0.2, (name, got["WPDIS"], logged["WPDIS"])
                result[name] = got
    result["route"] = [w.to_dict() for w in ROUTE]
    json.dump(result, sys.stdout, indent=1)
    print()


if __name__ == "__main__":
    main()
