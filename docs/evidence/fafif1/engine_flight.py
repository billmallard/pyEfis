#!/usr/bin/env python3
"""FAFIF1 (pyEfis#1217): approaches loaded from the procedures pack by
pyEfis's loader, flown through fix-gateway's engine.

    python engine_flight.py --pyefis PYEFIS_TREE --fgw FGW_TREE --pack procedures.sqlite

The aircraft is fixgw.sim's point mass at 120 kt, no wind, steered only by
the engine's course and cross-track, as a coupled autopilot is (the PTURN1
tests' flyer). It starts 12 nm from the transition's first fix, 60 deg off the
course from it, and flies until it is 0.3 nm from the MAP. Each second it records the
engine's active slot, leg phase, approach state (FPLAPR: 0 none, 1 armed,
2 active) and CDI full scale. Prints one summary line per approach and
writes the log next to this file as <airport>_<ident>_<transition>.jsonl.
"""
import argparse
import json
import os
import sys

APPROACHES = [("KALB", "H01-Z", "MUJIK"), ("KABQ", "H03-Z", "TNTOE"),
              ("C29", "S28", "MSN"), ("0B8", "VOR-A", "FLIBB"), ("KAVX", "VOR-A", "SXC")]
TAS = 120.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pyefis", required=True)
    ap.add_argument("--fgw", required=True)
    ap.add_argument("--pack", required=True)
    ap.add_argument("--out", default=os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(os.path.abspath(a.pyefis), "src"))
    sys.path.insert(1, os.path.join(os.path.abspath(a.fgw), "src"))
    from pyefis.flightplan import proc_load as L
    from pyefis.flightplan import vocab
    from pyefis.flightplan.procedures import ProcedureIndex
    import fixgw.geo as geo
    import fixgw.plugins.flightplan.engine as engine
    from fixgw.sim.aircraft import Aircraft, Performance, State

    idx = ProcedureIndex(a.pack)
    for apt, ident, trans in APPROACHES:
        proc = idx.find(apt, "approach", ident)
        legs = L.assemble(idx, proc, trans)[0].legs
        # The variation the courses were charted in, from the final's last CF/TF.
        mapi = next(n for n, w in enumerate(legs) if w.role == "map")
        p, q = legs[mapi - 1], legs[mapi]
        true = geo.bearing_deg(p.lat, p.lon, q.lat, q.lon)
        mag = q.crs if q.crs is not None else true
        # The bus's MAGVAR is west-positive: true = magnetic - MAGVAR.
        magvar = (mag - true + 180.0) % 360.0 - 180.0
        first = legs[0]
        inbound_true = (legs[1].crs - magvar) if legs[1].crs is not None else geo.bearing_deg(
            first.lat, first.lon, legs[1].lat, legs[1].lon)
        s_lat, s_lon = geo.destination_point(first.lat, first.lon, (inbound_true + 240.0) % 360.0, 12.0)
        route = [engine.Waypoint("START", s_lat, s_lon, pt="IF")]
        for w in legs:
            route.append(engine.Waypoint(
                w.id or "", w.lat, w.lon, pt=w.pt, crs=w.crs or 0.0, dst=w.dst or 0.0, alt=w.alt or "",
                spd=w.spd or 0, turn=w.turn or "", ctrlat=w.ctr_lat or 0.0, ctrlon=w.ctr_lon or 0.0,
                flags=(w.flags & vocab.FLAG_FLYOVER) | vocab.ROLE_TO_FLAG[w.role]))
        e = engine.Engine()
        e.load_route(route, "T", 1, engine.waypoint_segments(route))
        hdg = geo.bearing_deg(s_lat, s_lon, first.lat, first.lon)
        ac = Aircraft(Performance(tas_kt=TAS), State(s_lat, s_lon, 4000.0, hdg))
        e.handle_command("1 ACT 2", (s_lat, s_lon, True))
        faf = next((n for n, w in enumerate(route, start=1) if w.flags & engine.FLAG_FAF), None)
        rev = [n for n, w in enumerate(route, start=1) if w.pt in ("PI", "HF")]
        fafwp = route[faf - 1] if faf else None
        mapwp = route[mapi + 1]
        log = []
        for n in range(6000):
            s = ac.s
            out = e.update(s.lat, s.lon, s.gs_kt, magvar, True, None, None, 1000.0 + n)
            to = route[e.act_leg - 1]
            log.append(dict(t=n, act=e.act_leg, to=to.id, pt=to.pt, phase=e._leg_phase, apr=out["apr"],
                            ann=out["phase"], crs=round(out["crs"], 1), scale=round(out["cdiscale"], 3), xtk=round(out["xtk"], 3),
                            faf_nm=round(geo.distance_nm(fafwp.lat, fafwp.lon, s.lat, s.lon), 2) if fafwp else None,
                            lat=s.lat, lon=s.lon))
            if geo.distance_nm(mapwp.lat, mapwp.lon, s.lat, s.lon) < 0.3 and e.act_leg == mapi + 2:
                break
            ac.step(1.0, geo.wrap360(out["crs"] - magvar), out["xtk"], 4000.0)
        name = f"{apt}_{ident}_{trans}{a.tag}"
        with open(os.path.join(a.out, name + ".jsonl"), "w") as f:
            for r in log:
                f.write(json.dumps(r) + "\n")
        armed = next((r for r in log if r["apr"] == 1), None)
        active = next((r for r in log if r["apr"] == 2), None)
        in_rev = [r for r in log if r["act"] in rev and r["apr"] == 2]
        pat = [r for r in log if r["act"] in rev and r["phase"] is not None]
        summary = dict(
            approach=f"{apt} {ident} via {trans}", slots=[(w.id, w.pt) for w in route[1:]],
            faf=(fafwp.id, fafwp.pt, faf) if fafwp else None, magvar=round(magvar, 1),
            armed_at=(armed["to"], armed["pt"], armed["t"]) if armed else None,
            reversal_s=len(pat), active_in_reversal_s=len(in_rev),
            active_at=(active["to"], active["pt"], active["faf_nm"], active["scale"], active["t"]) if active else None,
            scale_at_map=log[-1]["scale"], apr_at_map=log[-1]["apr"], seconds=len(log),
            max_xtk_after_faf=max((abs(r["xtk"]) for r in log if faf and r["act"] > faf), default=None))
        print(json.dumps(summary))


if __name__ == "__main__":
    main()
