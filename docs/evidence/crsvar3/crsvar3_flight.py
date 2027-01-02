#!/usr/bin/env python3
"""CRSVAR3 (pyEfis#1218, AER-9721): the KHKY ILS RWY 24 final flown in
X-Plane on the GPS course, coupled (NAV on GPS), with NAV1 tuned to the
localizer IHKY (108.70), on the Beelink, by the bench's own gateway and
guidance computer in the attitude position. PTURN2's kit
(docs/evidence/pturn2/coupled), with the approach half changed.

    python crsvar3_flight.py --out DIR --pyefis PYEFIS_TREE --fgw FGW_TREE \
        --procedures PACK

Two halves in one process:

- The page (Qt main thread, offscreen): the FlightPlan widget on the live
  bus, reading *PACK*, a procedures pack built with the charted variation
  (makerplane-data CRSVAR1). It loads the approach through its own PROC
  page (VECTORS: MIRTY, CF TAWBA 241, CF RW24 241, the missed), checks that
  the coded slots carry 6.0, and activates the CF to TAWBA through its own
  leg activation. It grabs a frame every 10 s and at each event.
- The flight (a thread): fix-gateway's attx1/attexit1 kit flies the SR22
  through the bench's guidance computer, commanded only as the panel commands
  it (APCMD, ALTSEL, VSSEL, HEADBUG over netfix); the throttle is the
  pilot's, written to X-Plane, trimmed slowly for about 125 kt groundspeed.
  NAV1 is tuned in X-Plane (nav1_freq_hz 10870, OBS 241).

Altitudes: 3,400 to TAWBA, 2,700 once the CF to RW24 is active. The flight
ends 2.0 nm from RW24, or at the limit.

fix.jsonl is the bus at 5 Hz (the logger: position, GS, TRACK, the engine's
leg, course, cross-track and FPLCDI, NAV1CDI, GPSCDI, NAVSRC, the
autopilot's modes). truth.jsonl is this script's own X-Plane RREF at 20 Hz,
with nav1_hdef_dot and gps_hdef_dot added.
"""
import argparse
import json
import os
import queue
import sys
import threading
import time
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

GRAB_S = 10.0
LIMIT_S = 900.0        # from GO to the end, inside the profile's max_s 1200
NAV = "GPS"
GS_WANT = 125.0
APR = dict(airport="KHKY", ident="I24", trans="VECTORS", faf="TAWBA", rwy="RW24")
ALT_START, ALT_FINAL = 3400, 2700
END_NM = 2.0
LOC_FREQ_HZ10 = 10870   # IHKY 108.70 (CIFP 2613 PI record)
LOC_CRS = 241.0
CHARTED = "6.0"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--pyefis", required=True)
    ap.add_argument("--fgw", required=True, help="fix-gateway tree with doc/evidence/attx1 and attexit1")
    ap.add_argument("--procedures", required=True, help="a procedures pack with airport_variation")
    ap.add_argument("--xp", default="10.110.10.167")
    ap.add_argument("--xp-port", type=int, default=49000)
    ap.add_argument("--netfix-port", type=int, default=3490)
    ap.add_argument("--data", default="/data/makerplane-data")
    ap.add_argument("--dry", action="store_true", help="no bus writes, no X-Plane: load the approach, grab once")
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    shots = os.path.join(out, "shots")
    os.makedirs(shots, exist_ok=True)

    sys.path.insert(0, os.path.join(os.path.abspath(a.pyefis), "src"))
    for sub in ("doc/evidence/attx1", "doc/evidence/attexit1", "src"):
        sys.path.insert(1, os.path.join(os.path.abspath(a.fgw), sub))

    def mark(name, text=""):
        with open(os.path.join(out, name), "w") as f:
            f.write(text + "\n")

    def present(name):
        return os.path.exists(os.path.join(out, name))

    import pyavtools.fix as pfix                           # noqa: E402
    from PyQt6.QtCore import QTimer                        # noqa: E402
    from PyQt6.QtWidgets import QApplication               # noqa: E402

    def make_page(app):
        from pyefis import fix_watchdog
        fix_watchdog.use_spec_flag_order()
        pfix.initialize({"main": {"FixServer": "127.0.0.1", "FixPort": a.netfix_port}}, timeout=60)
        from pyefis.instruments import flight_plan
        w = flight_plan.FlightPlan(None)
        w.parent = SimpleNamespace(parent=SimpleNamespace(screenWidth=1920, screenHeight=1080,
                                                          screenDiagonalInches=21.5))
        w.procedures_db_path = os.path.abspath(a.procedures)
        w.navaid_db_path = os.path.join(a.data, "navaids/current/navaids.sqlite")
        w.nasr_db_path = os.path.join(a.data, "navdata/current/airports.sqlite")
        w.font_family = "B612"
        w.resize(649, 993)
        return w

    def pick(w):
        w._open_proc_page("approach")
        w._proc_set_airport(APR["airport"])
        procs = [pr for _lb, pr in w._proc_choices("proc") if pr.ident == APR["ident"]]
        if not procs:
            return "no %s at %s: %s" % (APR["ident"], APR["airport"], [lb for lb, _ in w._proc_choices("proc")])
        w._proc_pick("proc", procs[0])
        w._proc_pick("transition", APR["trans"])
        return None

    def coded(wps):
        return [(x.id, x.pt, x.crs, x.crsvar) for x in wps]

    if a.dry:
        app = QApplication(sys.argv)
        w = make_page(app)
        why = pick(w)
        print("pick", why)
        segs, err = w._proc_preview()
        print("preview error", err)
        for seg in segs or []:
            print(seg.kind, seg.ident, coded(seg.legs))
        w.grab().save(os.path.join(shots, "dry_proc_page.png"))
        sys.stdout.flush()
        ok = bool(segs) and all(x.crsvar == CHARTED for s in segs for x in s.legs if x.pt == "CF")
        os._exit(0 if ok else 1)

    # ---- the flight half ---------------------------------------------------------
    import attprobe                                        # noqa: E402
    for _n, _d in (("nav1_hdef", "sim/cockpit/radios/nav1_hdef_dot"),
                   ("gps_hdef", "sim/cockpit/radios/gps_hdef_dot"),
                   ("nav1_freq", "sim/cockpit/radios/nav1_freq_hz"),
                   ("nav1_obs", "sim/cockpit/radios/nav1_obs_degm"),
                   ("lat", "sim/flightmodel/position/latitude"),
                   ("lon", "sim/flightmodel/position/longitude")):
        attprobe.DREFS.append((_n, _d))   # as attexit1_flight adds its own
        attprobe.NAMES.append(_n)
    import attx1_flight                                    # noqa: E402
    import attexit1_flight                                 # noqa: E402
    from attx1_flight import Abort, Flight                 # noqa: E402
    from fixgw import netfix                               # noqa: E402

    attx1_flight.KEYS = attx1_flight.KEYS + (
        "FPLSTATE", "FPLACTLEG", "FPLCRS", "FPLXTK", "FPLCDI", "CDISCALE", "FPLPHASE", "WPNAME", "WPDIS",
        "FPLMSG", "FPLSEQ", "FPLLDSEQ", "GPSSRC", "NAVSRC", "LAT", "LONG", "GS", "TRACK", "ALT", "ALTSEL",
        "VSSEL", "HEADBUG", "MAGVAR", "GPSTF", "FPLTURN", "FPLAPR", "NAV1CDI", "NAV1TYPE", "NAV1TF",
        "GPSCDI", "GPSCRS", "FPL2CRSVAR", "FPL3CRSVAR")

    stop = threading.Event()
    fix = None
    for _ in range(90):
        try:
            fix = netfix.Client("127.0.0.1", a.netfix_port)
            fix.connect()
            break
        except Exception:
            fix = None
            time.sleep(1.0)
    if fix is None:
        mark("FAILED", "no netfix on 127.0.0.1:%d" % a.netfix_port)
        return 1
    sim = attprobe.Sim(a.xp, a.xp_port, os.path.join(out, "truth.jsonl"))
    threading.Thread(target=sim.run, args=(stop,), daemon=True).start()

    page_act = threading.Event()      # the CF to TAWBA is active
    page_fail = []
    page_q = queue.Queue()            # (name, callable, done Event, result list) for the Qt thread
    plan_pts = []                     # (id, pt) per flat slot, as the page loaded the plan

    def actions_row(what, **kw):
        row = {"t": round(time.time(), 2), "action": what, **kw}
        with open(os.path.join(out, "actions.jsonl"), "a") as f:
            f.write(json.dumps(row) + "\n")
        return row

    class Final(attexit1_flight.Exit):
        reengaged = 0

        def preflight(self):
            Flight.preflight(self)
            self.log("preflight: GPSSRC", self.bus.get("GPSSRC"), "FPLSTATE", self.bus.get("FPLSTATE"),
                     "NAVSRC", self.bus.get("NAVSRC"))

        def tune(self):
            """NAV1 to IHKY, as the pilot sets the radio: X-Plane's own
            frequency and OBS, a few times over a few seconds."""
            for _ in range(5):
                self.sim.dref("sim/cockpit/radios/nav1_freq_hz", LOC_FREQ_HZ10)
                self.sim.dref("sim/cockpit/radios/nav1_obs_degm", LOC_CRS)
                time.sleep(0.4)
            v = self.sim.get() or {}
            actions_row("tune NAV1", freq=v.get("nav1_freq"), obs=v.get("nav1_obs"),
                        nav1type=self.bus.get("NAV1TYPE"))

        def reengage(self, where):
            if self.reengaged >= 3:
                raise Abort("%s: the autopilot disconnected a fourth time: %s" % (where, self.state()))
            self.reengaged += 1
            self.record("disconnected", where=where, apmsg=self.bus.get("APMSG"), n=self.reengaged)
            time.sleep(2.0)
            self.press("LVL")
            if self.wait(lambda: self.bus.get("APENG") == "True", 5.0, "engaged by LVL") is None:
                raise Abort("%s: LVL did not engage again: %s" % (where, self.state()))
            self.wait(lambda: abs(self.vs()) < 300 and abs(self.v().get("roll", 99)) < 5, 60.0, "level")
            self.press("ALT")
            self.wait(lambda: self.bus.get("APVERT") == "ALT", 5.0, "ALT taken")
            if page_act.is_set():
                self.intercept()
                self.wait(lambda: self.bus.get("APLAT") == NAV, 240.0, "NAV captured")

        def intercept(self):
            """NOPT1's: HDG 30 deg toward the course, NAV armed at once."""
            self.tag("intercept")
            crs, xtk = self.fnum("FPLCRS"), self.fnum("FPLXTK")
            if crs is None or xtk is None:
                raise Abort("no FPLCRS/FPLXTK for the intercept")
            cut = 0.0 if abs(xtk) < 0.05 else (-30.0 if xtk > 0 else 30.0)
            bug = round((crs + cut) % 360.0)
            self.set("HEADBUG", bug)
            time.sleep(0.5)
            if self.bus.get("APLAT") not in ("HDG", NAV):
                self.press("HDG")
                self.wait(lambda: self.bus.get("APLAT") == "HDG", 5.0, "HDG taken")
            if self.bus.get("APLAT") != NAV:
                self.press("NAV")
            armed = self.wait(lambda: self.bus.get("APLATARM") == NAV or self.bus.get("APLAT") == NAV,
                              5.0, "NAV armed")
            self.record("intercept", course=crs, xtk_nm=xtk, bug=bug, armed_after_s=armed)

        def flying(self, where):
            if self.bus.get("APENG") != "True":
                self.reengage(where)

        def wp(self):
            return str(self.bus.get("WPNAME") or "")

        def slot_pt(self):
            leg = self.leg()
            if leg is None or not (1 <= leg <= len(plan_pts)):
                return None, None
            return plan_pts[leg - 1]

        def page(self, name, fn, limit=10.0):
            done, res = threading.Event(), []
            page_q.put((name, fn, done, res))
            if not done.wait(limit):
                raise Abort("the page did not do %s" % name)
            return res[0] if res else None

        def to_alt(self, alt, why):
            """ALT SEL to `alt` and VS at 500 fpm toward it; the capture
            levels it."""
            cur = self.v().get("alt", alt)
            self.set("ALTSEL", alt)
            time.sleep(0.5)
            if abs(cur - alt) > 150:
                self.set("VSSEL", -500 if alt < cur else 500)
                time.sleep(0.5)
                if self.bus.get("APVERT") != "VS":
                    self.press("VS")
            self.record("altitude", to_ft=alt, why=why, wp=self.wp())

        def speed(self):
            """A pilot's hand on the throttle: 0.02 toward the wanted
            groundspeed every 15 s, held between 0.35 and 0.75."""
            gs = self.fnum("GS")
            if gs is None:
                return
            thr = attexit1_flight.THROTTLE
            if gs > GS_WANT + 5:
                thr -= 0.02
            elif gs < GS_WANT - 5:
                thr += 0.02
            thr = round(min(0.75, max(0.35, thr)), 3)
            if thr != attexit1_flight.THROTTLE:
                attexit1_flight.THROTTLE = thr
                self.log("throttle", thr, "gs", gs)

        def record_legs(self):
            last = None
            while not self.stop.is_set():
                v = self.sim.get() or {}
                key = (self.bus.get("FPLACTLEG"), self.bus.get("FPLPHASE"), self.wp(), self.bus.get("FPLSTATE"),
                       self.bus.get("APLAT"), self.bus.get("APLATARM"), self.bus.get("APVERT"),
                       self.bus.get("APMSG"), self.bus.get("FPLMSG"))
                if key != last:
                    row = {"t": round(time.time(), 1), "leg": key[0], "phase": key[1], "wp": key[2],
                           "state": key[3], "lat": key[4], "latarm": key[5], "vert": key[6], "msg": key[7],
                           "fplmsg": key[8], "wpdis": self.fnum("WPDIS"), "crs": self.fnum("FPLCRS"),
                           "xtk": self.fnum("FPLXTK"), "alt": round(v.get("alt", 0)),
                           "hdg": round(v.get("hdg_mag", 0)), "roll": round(v.get("roll", 0), 1)}
                    with open(os.path.join(out, "legs.jsonl"), "a") as f:
                        f.write(json.dumps(row) + "\n")
                    self.log("engine", json.dumps(row))
                    last = key
                time.sleep(0.2)

        def approach(self):
            """NAV flies the plan; this sets the altitudes and the power,
            and grabs the page at 10, 6 and 3 nm from the runway."""
            self.tag("approach")
            threading.Thread(target=self.record_legs, daemon=True).start()
            t0, last_thr, stage = time.time(), 0.0, "to_faf"
            marks = [10.0, 6.0, 3.0]
            while time.time() - t0 < LIMIT_S:
                self.v()
                self.flying("approach")
                if time.time() - last_thr > 15:
                    last_thr = time.time()
                    self.speed()
                fid, pt = self.slot_pt()
                d_rwy = self.to_rwy()
                if marks and d_rwy is not None and d_rwy < marks[0]:
                    m = marks.pop(0)
                    self.tag("%g nm" % m)
                    self.page("grab", lambda w, m=m: grab(w, "%gnm" % m))
                if stage == "to_faf" and pt == "CF" and fid == APR["rwy"]:
                    stage = "final"
                    self.tag("final")
                    self.page("grab", lambda w: grab(w, "final_active"))
                    self.to_alt(ALT_FINAL, "%s active" % APR["rwy"])
                if stage == "final":
                    d = self.fnum("WPDIS")
                    if d is not None and d < END_NM:
                        self.page("grab", lambda w: grab(w, "end"))
                        return "%.1f nm from %s" % (d, APR["rwy"])
                elif fid not in (APR["faf"], None):
                    raise Abort("the active slot is %s %s before the FAF" % (fid, pt))
                time.sleep(0.2)
            raise Abort("not %.1f nm from %s within the limit: %s" % (END_NM, APR["rwy"], self.state()))

        def to_rwy(self):
            if rwy_pt is None:
                return None
            lat, lon = self.fnum("LAT"), self.fnum("LONG")
            if lat is None or lon is None:
                return None
            from pyefis.flightplan import geo
            return geo.distance_nm(lat, lon, *rwy_pt)

        def run(self):
            try:
                self.preflight()
                try:
                    self.lvl()
                except Abort:
                    pass
                self.flying("lvl")
                self.tag("alt")
                if self.bus.get("APVERT") != "ALT":
                    self.press("ALT")
                self.wait(lambda: self.bus.get("APVERT") == "ALT", 5.0, "ALT taken")
                self.to_alt(ALT_START, "start")
                self.tune()
                t0 = time.time()
                while not page_act.is_set():
                    self.v()
                    self.flying("alt")
                    if page_fail or time.time() - t0 > 240:
                        raise Abort("the page did not activate the leg to %s: %s" % (
                            APR["faf"], page_fail or "timeout"))
                    time.sleep(0.2)
                self.idle(5.0, "alt")
                if self.bus.get("APLAT") != NAV:
                    self.intercept()
                took = self.wait(lambda: self.bus.get("APLAT") == NAV and self.bus.get("APENG") == "True",
                                 300.0, "NAV captured")
                self.flying("nav")
                if took is None:
                    raise Abort("NAV did not capture: %s" % self.state())
                self.record("nav", captured_after_s=took, xtk=self.bus.get("FPLXTK"))
                why = self.approach()
                self.record("end", result="FINISHED", why=why)
                self.disconnect("disc", "DISC")
            except Abort as e:
                self.record("abort", result="ABORTED", why=str(e))
            except Exception as e:
                self.record("error", result="ERROR", error="%s: %s" % (type(e).__name__, e))
            finally:
                try:
                    if self.bus.get("APENG") == "True":
                        self.press("DISC")
                except Exception:
                    pass

        def idle(self, secs, where):
            end = time.time() + secs
            while time.time() < end:
                self.v()
                self.flying(where)
                time.sleep(0.2)

    rwy_pt = None
    flight = Final(sim, fix, out)
    threading.Thread(target=flight.poll_bus, daemon=True).start()

    # ---- the page half -------------------------------------------------------------
    app = QApplication(sys.argv)
    w = make_page(app)
    st = {"step": "wait_go", "t": time.time(), "last_grab": 0.0}

    def grab(widget, name):
        path = os.path.join(shots, "%s_%s.png" % (time.strftime("%H%M%S", time.gmtime()), name))
        widget.grab().save(path)
        return os.path.basename(path)

    def ev(name, **kw):
        row = {"t": round(time.time(), 1), "event": name, **kw}
        with open(os.path.join(out, "page.jsonl"), "a") as f:
            f.write(json.dumps(row) + "\n")
        flight.log("page", json.dumps(row))

    def fail(why):
        page_fail.append(why)
        ev("fail", why=why, shot=grab(w, "fail"))

    quit_now = threading.Event()

    def tick():
        nonlocal rwy_pt
        if quit_now.is_set():
            app.quit()
            return
        try:
            while True:
                try:
                    name, fn, done, res = page_q.get_nowait()
                except queue.Empty:
                    break
                try:
                    r = fn(w)
                    res.append(r)
                    ev("page action", action=name, result=repr(r)[:200])
                finally:
                    done.set()
            step, now = st["step"], time.time()
            if now - st["last_grab"] >= GRAB_S and step not in ("wait_go",):
                st["last_grab"] = now
                grab(w, "t")
            if step == "wait_go":
                if present("GO"):
                    st.update(step="load", t=now)
            elif step == "load":
                if not w._bridge.available:
                    if now - st["t"] > 60:
                        fail("the flight plan keys are not on the bus")
                    return
                if not w._bridge.crsvar:
                    fail("the bench gateway has no FPLfCRSVAR")
                    return
                from pyefis.flightplan import model as fp_model
                w._plan = fp_model.FlightPlan(name=APR["airport"])
                why = pick(w)
                if why:
                    fail(why)
                    return
                w._proc_load()
                wps = w._plan.waypoints
                plan_pts[:] = [(x.id, x.pt) for x in wps]
                ev("approach loaded", slots=coded(wps), message=w._message, shot=grab(w, "loaded"))
                cf = [x for x in wps if x.pt == "CF" and x.id in (APR["faf"], APR["rwy"])]
                if len(cf) != 2 or any(x.crsvar != CHARTED for x in cf):
                    fail("the final does not carry %s: %s" % (CHARTED, coded(wps)))
                    return
                rwy_pt = next((x.lat, x.lon) for x in cf if x.id == APR["rwy"])
                st.update(step="act", t=now)
            elif step == "act":
                seq, ld = pfix.db.get_item("FPLSEQ").value, pfix.db.get_item("FPLLDSEQ").value
                if w._plan.waypoints and seq is not None and seq == ld and now - st["t"] > 2:
                    bus = [pfix.db.get_item("FPL%dCRSVAR" % i).value for i in range(1, len(plan_pts) + 1)]
                    ev("on the bus", crsvar=bus)
                    slot = 1 + next(i for i, (fid, pt) in enumerate(plan_pts) if fid == APR["faf"] and pt == "CF")
                    w._activate_leg(slot)
                    if w._act_confirm is not None:
                        ev("activate asks", confirm=repr(w._act_confirm))
                        w._act_confirm_yes()
                    ev("activate sent", slot=slot)
                    st.update(step="active", t=now)
                elif now - st["t"] > 60:
                    fail("the engine did not load the plan (FPLSEQ %s, FPLLDSEQ %s)" % (seq, ld))
            elif step == "active":
                if str(w._engine_value("WPNAME", "") or "") == APR["faf"]:
                    page_act.set()
                    ev("leg active", shot=grab(w, "leg_active"))
                    st.update(step="flying", t=now)
                elif now - st["t"] > 60:
                    fail("the leg did not go active: WPNAME %s" % w._engine_value("WPNAME"))
            if present("STOP"):
                page_fail.append("STOP")
        except Exception as e:
            page_fail.append("%s: %s" % (type(e).__name__, e))
            flight.log("page error", repr(e))

    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(250)

    def fly():
        t0 = time.time()
        while time.time() - t0 < 600:
            if present("STOP"):
                mark("FAILED", "stopped before READY")
                quit_now.set()
                return
            v = sim.get()
            if v and sim.age() < 2.0 and "APCAPS" in flight.bus and "PATT" not in (flight.bus.get("ILCAPS") or ""):
                if time.time() - t0 > 60:
                    mark("FAILED", "the inner loop offers no attitude level (ILCAPS %r)" % flight.bus.get("ILCAPS"))
                    quit_now.set()
                    return
            elif v and sim.age() < 2.0 and flight.bus.get("FPLSTATE") is not None:
                mark("READY", json.dumps({"apcaps": flight.bus.get("APCAPS"), "ilcaps": flight.bus.get("ILCAPS"),
                                          "fplstate": flight.bus.get("FPLSTATE"), "gpssrc": flight.bus.get("GPSSRC"),
                                          "navsrc": flight.bus.get("NAVSRC")}))
                break
            time.sleep(0.5)
        else:
            mark("FAILED", "no READY in 600 s")
            quit_now.set()
            return
        while not present("GO"):
            if present("STOP"):
                mark("FAILED", "stopped before GO")
                quit_now.set()
                return
            time.sleep(0.2)
        end = time.time() + 60
        while time.time() < end:
            v = sim.get()
            if v and sim.age() < 1.0 and v.get("paused", 1) < 0.5 and "pitch" in v:
                break
            time.sleep(0.1)
        hand = threading.Event()
        thr = threading.Thread(target=attexit1_flight.hand_on_throttle, args=(sim, hand), daemon=True)
        thr.start()
        flight.log("GO")
        try:
            flight.run()
        finally:
            flight.stop.set()
            hand.set()
            thr.join(3.0)
            time.sleep(2.0)
            stop.set()
            mark("DONE", json.dumps({"page_fail": page_fail,
                                     "result": flight.results[-1] if flight.results else {}}))
            quit_now.set()

    threading.Thread(target=fly, daemon=True).start()
    app.exec()
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    sys.exit(main())
