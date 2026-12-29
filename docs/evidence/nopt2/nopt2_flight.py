#!/usr/bin/env python3
"""NOPT2 (pyEfis#1092, AER-9423): the course reversal answer changed before
the fix, flown in X-Plane, on the Beelink, by the bench's own gateway.
Adapted from docs/evidence/nopt1/nopt1_flight.py (NOPT1, AER-9190).

    python nopt2_flight.py --mode straight-fly|fly-straight --out DIR --pyefis PYEFIS_TREE --fgw FGW_TREE

Two halves in one process:

- The page (Qt main thread, offscreen): this branch's FlightPlan widget on the
  live bus, as a second display beside the kiosk. It loads the KTYS RNAV (GPS)
  RWY 23L via GOODL through its own PROC page, goes Direct-To GOODL through its
  own Direct-To page, waits for the banner, answers it about 6 nm before
  GOODL, then changes the answer with the strip's one button about 4 nm
  before GOODL (straight-fly: Cleared Straight In, then Fly the Course
  Reversal; fly-straight: the other way round), and grabs the page to PNG
  every 10 s and at each event.
- The flight (a thread): fix-gateway's attx1/attexit1 kit (doc/evidence) flies
  the SR22 through the bench's guidance computer, commanded only as the panel
  commands it (APCMD over netfix): LVL, ALT, then NAV on the GPS source. It
  watches the engine's FPLACTLEG and FPLPHASE until GOODL is behind and RKYTP
  is the active fix, then disconnects.

It writes READY once X-Plane answers and the bus has the flight plan keys,
waits for DIR/GO (the session released), and writes DONE at the end. DIR/STOP
ends it. The answer is given by calling the banner's own handlers
(_cleared_straight_in_active / _fly_course_reversal): the touch and encoder
paths to them are pinned by tests/instruments/flight_plan/test_hold_editor.py.
"""
import argparse
import json
import os
import sys
import threading
import time
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ANSWER_NM = 6.0        # answer this far from GOODL, in flight
CHANGE_NM = 4.0        # and change the answer this far
GRAB_S = 10.0
LIMIT_S = 1380.0       # the flight's own limit, inside the profile's max_s 1500
NAV = "GPS"            # NAV on the GPS source annunciates GPS (attexit1)


def dry(a, out, shots):
    """The page half without the bus writes: construct the widget on the live
    bus, assemble the approach as the PROC page would (no commit), grab."""
    import pyavtools.fix as pfix
    from PyQt6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    from pyefis import fix_watchdog
    fix_watchdog.use_spec_flag_order()
    pfix.initialize({"main": {"FixServer": "127.0.0.1", "FixPort": a.netfix_port}}, timeout=60)
    from pyefis.instruments import flight_plan
    w = flight_plan.FlightPlan(None)
    w.parent = SimpleNamespace(parent=SimpleNamespace(screenWidth=1920, screenHeight=1080,
                                                      screenDiagonalInches=21.5))
    w.procedures_db_path = os.path.join(a.data, "procedures/current/procedures.sqlite")
    w.navaid_db_path = os.path.join(a.data, "navaids/current/navaids.sqlite")
    w.nasr_db_path = os.path.join(a.data, "navdata/current/airports.sqlite")
    w.font_family = "B612"
    w.resize(649, 993)
    print("bridge available", w._bridge.available)
    w._open_proc_page("approach")
    w._proc_set_airport("KTYS")
    labels = [(lb, pr.ident) for lb, pr in w._proc_choices("proc")]
    print("approaches", labels)
    procs = [pr for _lb, pr in w._proc_choices("proc") if pr.ident == "R23L"]
    w._proc_pick("proc", procs[0])
    w._proc_pick("transition", "GOODL")
    segs, err = w._proc_preview()
    print("preview error", err)
    for seg in segs or []:
        print(seg.kind, seg.ident, [(x.id, x.pt, x.crs, x.turn, x.dst, x.role, x.flags) for x in seg.legs])
    w.grab().save(os.path.join(shots, "dry_proc_page.png"))
    w._close_proc()
    w.grab().save(os.path.join(shots, "dry_fpl_page.png"))
    sys.stdout.flush()
    os._exit(0 if segs and segs[0].legs[0].pt == "HF" else 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("straight-fly", "fly-straight"), required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pyefis", required=True, help="pyEfis tree (this branch)")
    ap.add_argument("--fgw", required=True, help="fix-gateway tree with doc/evidence/attx1 and attexit1")
    ap.add_argument("--xp", default="10.110.10.167")
    ap.add_argument("--xp-port", type=int, default=49000)
    ap.add_argument("--netfix-port", type=int, default=3490)
    ap.add_argument("--data", default="/data/makerplane-data")
    ap.add_argument("--dry", action="store_true",
                    help="no bus writes, no X-Plane: import both halves, assemble the approach, grab once")
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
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

    # ---- the flight half ---------------------------------------------------------
    import attprobe                                        # noqa: E402
    import attx1_flight                                    # noqa: E402
    import attexit1_flight                                 # noqa: E402
    from attx1_flight import Abort, Flight                 # noqa: E402
    from fixgw import netfix                               # noqa: E402

    if a.dry:
        return dry(a, out, shots)

    attx1_flight.KEYS = attx1_flight.KEYS + (
        "FPLSTATE", "FPLACTLEG", "FPLCRS", "FPLXTK", "FPLPHASE", "WPNAME", "WPDIS", "FPLMSG",
        "FPLSEQ", "FPLLDSEQ", "GPSSRC", "LAT", "LONG", "GS")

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

    page_dto = threading.Event()      # the page has the Direct-To to GOODL active
    page_done = threading.Event()     # RKYTP is active (and the circuit flown, for fly)
    page_fail = []

    class Nopt1(attexit1_flight.Exit):
        def preflight(self):
            Flight.preflight(self)
            self.log("preflight: GPSSRC", self.bus.get("GPSSRC"), "FPLSTATE", self.bus.get("FPLSTATE"))

        reengaged = 0

        def reengage(self, where):
            """An automatic disconnect (s2: "Air data lost" in LVL's recovery
            from the air start's descent) is recorded and the autopilot
            engaged again, as a pilot would: LVL, ALT, then NAV. At most 3."""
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
            if page_dto.is_set():
                self.intercept()
                self.wait(lambda: self.bus.get("APLAT") == NAV, 240.0, "NAV captured")

        def intercept(self):
            """HDG 30 deg toward the course (on it when within 0.05 nm), and
            NAV armed at once, so it captures as the course is crossed. HDG is
            pressed only when not already in HDG: a second press toggles it
            to ROL (f2). FPLXTK positive is right of the course (f2: turning
            left from +0.07 took it negative)."""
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

        def watch(self):
            self.tag("legs")
            t0, last = time.time(), None
            seen = []
            while time.time() - t0 < LIMIT_S:
                v = self.v()
                self.flying("legs")
                if self.bus.get("APLAT") != NAV:
                    raise Abort("NAV dropped to %s: %s" % (self.bus.get("APLAT"), self.state()))
                key = (self.bus.get("FPLACTLEG"), self.bus.get("FPLPHASE"), self.bus.get("WPNAME"))
                if key != last:
                    seen.append({"t": round(time.time() - t0, 1), "leg": key[0], "phase": key[1],
                                 "wp": key[2], "msg": self.bus.get("FPLMSG"),
                                 "alt": round(v.get("alt", 0)), "roll": round(v.get("roll", 0), 1)})
                    self.log("engine", key, self.bus.get("FPLMSG"))
                    last = key
                if page_done.is_set() or page_fail:
                    break
                time.sleep(0.2)
            self.record("legs", seen=seen, page_done=page_done.is_set(), page_fail=page_fail)

        def run(self):
            try:
                self.preflight()
                # The released airplane is hands-off: level it first (s1 rolled
                # past the 60 deg guard waiting for the page).
                try:
                    self.lvl()
                except Abort:
                    pass
                self.flying("lvl")
                self.tag("alt")
                self.press("ALT")
                self.wait(lambda: self.bus.get("APVERT") == "ALT", 5.0, "ALT taken")
                t0 = time.time()
                while not page_dto.is_set():
                    self.v()
                    self.flying("alt")
                    if page_fail or time.time() - t0 > 240:
                        raise Abort("the page did not go Direct-To GOODL: %s" % (page_fail or "timeout"))
                    time.sleep(0.2)
                self.tag("nav")
                end = time.time() + 30.0
                while time.time() < end:          # settled in ALT before NAV
                    self.v()
                    self.flying("alt")
                    time.sleep(0.5)
                # NAV captures from an intercept, not from LVL (s3 never
                # captured): HDG 45 deg onto the course first, as attexit1 does.
                if self.bus.get("APLAT") != NAV:
                    self.intercept()
                took = self.wait(lambda: self.bus.get("APLAT") == NAV and self.bus.get("APENG") == "True",
                                 420.0, "NAV captured")
                self.flying("nav")
                if took is None:
                    raise Abort("NAV did not capture: %s" % self.state())
                self.record("nav", captured_after_s=took, xtk=self.bus.get("FPLXTK"))
                self.watch()
                self.disconnect("disc", "DISC")
                self.record("end", result="FINISHED" if page_done.is_set() else "INCOMPLETE")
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

    flight = Nopt1(sim, fix, out)
    threading.Thread(target=flight.poll_bus, daemon=True).start()

    # ---- the page half -------------------------------------------------------------
    import pyavtools.fix as pfix                           # noqa: E402
    from PyQt6.QtCore import QTimer                        # noqa: E402
    from PyQt6.QtWidgets import QApplication               # noqa: E402

    app = QApplication(sys.argv)
    from pyefis import fix_watchdog                        # noqa: E402
    fix_watchdog.use_spec_flag_order()
    pfix.initialize({"main": {"FixServer": "127.0.0.1", "FixPort": a.netfix_port}}, timeout=60)
    from pyefis.instruments import flight_plan              # noqa: E402

    w = flight_plan.FlightPlan(None)
    w.parent = SimpleNamespace(parent=SimpleNamespace(screenWidth=1920, screenHeight=1080,
                                                      screenDiagonalInches=21.5))
    w.procedures_db_path = os.path.join(a.data, "procedures/current/procedures.sqlite")
    w.navaid_db_path = os.path.join(a.data, "navaids/current/navaids.sqlite")
    w.nasr_db_path = os.path.join(a.data, "navdata/current/airports.sqlite")
    w.font_family = "B612"
    w.resize(649, 993)

    st = {"step": "wait_go", "t": time.time(), "last_grab": 0.0, "answered": None,
          "hold_seen": False, "events": []}

    def grab(name):
        path = os.path.join(shots, "%s_%s.png" % (time.strftime("%H%M%S", time.gmtime()), name))
        w.grab().save(path)
        return os.path.basename(path)

    def ev(name, **kw):
        row = {"t": round(time.time(), 1), "event": name, **kw}
        st["events"].append(row)
        with open(os.path.join(out, "page.jsonl"), "a") as f:
            f.write(json.dumps(row) + "\n")
        flight.log("page", json.dumps(row))

    def num(key, default=None):
        try:
            return float(w._engine_value(key, default))
        except (TypeError, ValueError):
            return default

    def fail(why):
        page_fail.append(why)
        ev("fail", why=why, shot=grab("fail"))

    quit_now = threading.Event()

    def tick():
        if quit_now.is_set():
            app.quit()
            return
        try:
            step, now = st["step"], time.time()
            if now - st["last_grab"] >= GRAB_S and step not in ("wait_go", "done"):
                st["last_grab"] = now
                grab(step)
            if step == "wait_go":
                if present("GO"):
                    st.update(step="load", t=now)
            elif step == "load":
                if not w._bridge.available:
                    if now - st["t"] > 60:
                        fail("the flight plan keys are not on the bus")
                    return
                from pyefis.flightplan import model as fp_model
                w._plan = fp_model.FlightPlan(name="KTYS")
                w._open_proc_page("approach")
                w._proc_set_airport("KTYS")
                procs = [pr for _label, pr in w._proc_choices("proc") if pr.ident == "R23L"]
                if not procs:
                    fail("no R23L at KTYS: %s" % [lb for lb, _ in w._proc_choices("proc")])
                    return
                w._proc_pick("proc", procs[0])
                w._proc_pick("transition", "GOODL")
                w._proc_load()
                ev("approach loaded", slots=[(x.id, x.pt) for x in w._plan.waypoints],
                   message=w._message, shot=grab("loaded"))
                st.update(step="dto", t=now)
            elif step == "dto":
                # Route keys, not engine outputs: read them off the FIX db.
                seq, ld = pfix.db.get_item("FPLSEQ").value, pfix.db.get_item("FPLLDSEQ").value
                if w._plan.waypoints and w._plan.waypoints[0].pt == "HF" and seq is not None \
                        and seq == ld and now - st["t"] > 2:
                    w._open_dto_page()
                    w._select_dto_tab("FPL")
                    w._dto_select_fpl(0)
                    grab("dto_page")
                    w._dto_activate()
                    ev("direct-to GOODL sent")
                    st.update(step="asked", t=now)
                elif now - st["t"] > 60:
                    fail("the engine did not load the plan (FPLSEQ %s, FPLLDSEQ %s)" % (seq, ld))
            elif step == "asked":
                if w._course_reversal_prompt() == 0:
                    page_dto.set()
                    ev("asked", state=num("FPLSTATE"), leg=num("FPLACTLEG"), wpdis=num("WPDIS"),
                       shot=grab("asked"))
                    st.update(step="answer", t=now)
                elif now - st["t"] > 60:
                    fail("no banner: FPLSTATE %s FPLACTLEG %s" % (num("FPLSTATE"), num("FPLACTLEG")))
            elif step == "answer":
                d = num("WPDIS")
                if w._course_reversal_prompt() != 0:
                    fail("the banner went before the answer: leg %s phase %s"
                         % (num("FPLACTLEG"), w._engine_value("FPLPHASE")))
                    return
                if d is not None and d <= ANSWER_NM:
                    before = grab("before_answer")
                    if a.mode == "straight-fly":
                        w._cleared_straight_in_active()
                    else:
                        w._fly_course_reversal()
                    st["answered"] = now
                    ev("answered", mode=a.mode, wpdis=d, before=before,
                       slot0=(w._plan.waypoints[0].id, w._plan.waypoints[0].pt,
                              w._plan.waypoints[0].crs, w._plan.waypoints[0].dst,
                              w._plan.waypoints[0].turn))
                    st.update(step="change", t=now)
            elif step == "change":
                # The strip stays up with the other answer (NOPT2) until it
                # is pressed about 4 nm out.
                d = num("WPDIS")
                want = "straight" if a.mode == "straight-fly" else "fly"
                strip = w._reversal_strip()
                if now - st["t"] > 3 and "answered_shot" not in st:
                    st["answered_shot"] = grab("answered")
                    ev("strip after the answer", strip=strip, state=num("FPLSTATE"),
                       leg=num("FPLACTLEG"), shot=st["answered_shot"])
                if strip != (0, want):
                    # A commit's round trip may show the page between plans
                    # for a tick; fail only when it lasts.
                    st.setdefault("strip_off", now)
                    if now - st["strip_off"] < 5:
                        return
                    fail("the strip is not (0, %r) before the change: %r, leg %s phase %s"
                         % (want, strip, num("FPLACTLEG"), w._engine_value("FPLPHASE")))
                    return
                st.pop("strip_off", None)
                if d is not None and d <= CHANGE_NM and "answered_shot" in st:
                    before = grab("before_change")
                    if a.mode == "straight-fly":
                        w._fly_course_reversal()
                    else:
                        w._cleared_straight_in_active()
                    wp0 = w._plan.waypoints[0]
                    ev("changed", mode=a.mode, wpdis=d, before=before,
                       slot0=(wp0.id, wp0.pt, wp0.crs, wp0.dst, wp0.turn))
                    st.update(step="after", t=now)
            elif step == "after":
                if now - st["t"] > 3 and "after_shot" not in st:
                    st["after_shot"] = grab("after_change")
                    wp0 = w._plan.waypoints[0]
                    ev("after the change", state=num("FPLSTATE"), leg=num("FPLACTLEG"),
                       slot0=(wp0.id, wp0.pt, wp0.crs, wp0.dst, wp0.turn),
                       strip=w._reversal_strip(), shot=st["after_shot"])
                phase = str(w._engine_value("FPLPHASE", "") or "")
                leg = num("FPLACTLEG")
                if phase == "HOLD" and not st["hold_seen"]:
                    st["hold_seen"] = True
                    ev("circuit begun", leg=leg, shot=grab("circuit"))
                if leg is not None and leg >= 2:
                    ev("sequenced", leg=leg, wp=w._engine_value("WPNAME"), hold_seen=st["hold_seen"],
                       shot=grab("sequenced"))
                    st.update(step="done", t=now)
                    page_done.set()
                elif num("FPLSTATE") == 0:
                    fail("the engine dropped the activation: %s" % w._engine_value("FPLMSG"))
            if present("STOP"):
                page_fail.append("STOP")
        except Exception as e:                    # keep the flight half alive
            page_fail.append("%s: %s" % (type(e).__name__, e))
            flight.log("page error", repr(e))

    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(500)

    # ---- READY / GO, then the flight ------------------------------------------------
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
                    mark("FAILED", "the inner loop offers no attitude level (ILCAPS %r): the bench is not in attitude"
                         % flight.bus.get("ILCAPS"))
                    quit_now.set()
                    return
            elif v and sim.age() < 2.0 and flight.bus.get("FPLSTATE") is not None:
                mark("READY", json.dumps({"apcaps": flight.bus.get("APCAPS"), "ilcaps": flight.bus.get("ILCAPS"),
                                          "fplstate": flight.bus.get("FPLSTATE"), "gpssrc": flight.bus.get("GPSSRC"),
                                          "mode": a.mode}))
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
        thr0 = sim.get().get("thr") or 0.0
        hold = thr0 < 0.3 or thr0 > 0.8
        hand = threading.Event()
        thr = threading.Thread(target=attexit1_flight.hand_on_throttle, args=(sim, hand), daemon=True)
        if hold:
            thr.start()
        flight.log("GO", "mode", a.mode, "thr %.3f" % thr0, "throttle held" if hold else "hardware throttle")
        try:
            flight.run()
        finally:
            flight.stop.set()
            hand.set()
            if hold:
                thr.join(3.0)
            time.sleep(2.0)
            stop.set()
            mark("DONE", json.dumps({"mode": a.mode, "page_done": page_done.is_set(), "page_fail": page_fail,
                                     "events": [e["event"] for e in st["events"]],
                                     "result": flight.results[-1] if flight.results else {}}))
            quit_now.set()

    threading.Thread(target=fly, daemon=True).start()
    app.exec()
    # pyavtools' client threads are not daemons and outlive app.exec(): the
    # first flights' processes stayed up holding a bus connection until they
    # were killed by hand. Leave at once, as pyEfis's main.py does.
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    sys.exit(main())
