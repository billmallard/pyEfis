#!/usr/bin/env python3
"""AER-8477 (XPDR3) bench run: the xpdr instrument on the glass against
X-Plane as the transponder (fix-gateway's XPDR1 xpdr adapter).

Runs on the Beelink inside one sim-bench session (session.sh start, from
sim_follow.py).  pyEfis shows its RADIO screen, which session.sh replaced for
the session with one xpdr instrument, shown through the bench-only TSBTN135
binding.

Input, all real paths into pyEfis:
- the glass: X11 clicks (xdotool) on the screen positions render_screen.py
  computed for 1920x1080;
- the knob: the Knobster's keys on the bus, ENC3 (inner), ENC4 (outer ring),
  BTN3 (push), written over netfix as the knobster plugin writes them;
- the sim: rel_xpndr (the transponder failure) by DREF straight to X-Plane,
  not through the gateway.

Each case is judged on the bus: XPDRCMD as pyEfis wrote it, and the XPDR
keys as the adapter reported X-Plane's state.  Every change of the keys below
goes to bus.jsonl, each step to steps.jsonl, and a frame of the glass to
frames/ at each check.  Stops on <dir>/STOP.  DRY=1: no X-Plane needed;
checks the screen, the click positions and that a glass IDENT writes one
XPDRCMD, then stops.
"""
import json
import os
import socket
import struct
import subprocess
import sys
import threading
import time

D = sys.argv[1]
KEYS = ("XPDRCODE XPDRMODE XPDRREPLY XPDRIDENT XPDRALT XPDRADSB XPDRFLTID "
        "XPDRSPECIAL XPDRCMD ENC3 ENC4 BTN3 TSBTN135").split()
# render_screen.py on radio_screen.yaml, 1920x1080.
CODE = (372, 298)
KEY = {"IDENT": (341, 518), "VFR": (810, 518), "STBY": (224, 622),
       "ON": (458, 622), "ALT": (693, 622), "OFF": (927, 622)}
PAD = {"0": (201, 518), "1": (388, 518), "2": (576, 518), "3": (763, 518),
       "4": (950, 518), "5": (201, 622), "6": (388, 622), "7": (576, 622),
       "CLR": (763, 622), "BKSP": (950, 622)}
XPLANE = ("10.110.10.167", 49000)
DRY = bool(os.environ.get("DRY"))
state, lock = {}, threading.Lock()
os.makedirs(os.path.join(D, "frames"), exist_ok=True)
busf = open(os.path.join(D, "bus.jsonl"), "a")
stepf = open(os.path.join(D, "steps.jsonl"), "a")
cmds = []          # every XPDRCMD value seen on the bus, with its time


def snap():
    with lock:
        return {k: state.get(k, (None,))[0] for k in KEYS}


def step(msg, **kw):
    row = {"t": round(time.time(), 3), "step": msg, **kw, "bus": snap()}
    stepf.write(json.dumps(row) + "\n")
    stepf.flush()
    print(row["t"], msg, kw, flush=True)


def stopped():
    return os.path.exists(os.path.join(D, "STOP"))


def logger():
    while True:
        try:
            _log_once()
        except Exception as exc:
            step("logger error, reconnecting", error=repr(exc))
            time.sleep(1)


def _log_once():
    s = socket.create_connection(("127.0.0.1", 3490), 5)
    s.settimeout(None)
    f = s.makefile("rb")
    for k in KEYS:
        s.sendall(("@r%s\n@s%s\n" % (k, k)).encode())
    while True:
        line = f.readline().decode(errors="replace")
        if not line:
            raise ConnectionError("netfix closed the connection")
        line = line.strip()
        body = line[2:] if line.startswith("@r") else line
        if not line or (line.startswith("@") and not line.startswith("@r")):
            continue
        parts = body.split(";")
        if len(parts) < 2 or parts[0] not in KEYS:
            continue
        t = time.time()
        with lock:
            prev = state.get(parts[0])
            state[parts[0]] = (parts[1], parts[2] if len(parts) > 2 else "", t)
            # A command is a new value; the @r reply at connect is not one.
            if parts[0] == "XPDRCMD" and not line.startswith("@r") \
                    and (prev is None or prev[0] != parts[1]):
                cmds.append((t, parts[1]))
        busf.write(json.dumps({"t": round(t, 3), "k": parts[0], "v": parts[1],
                               "f": parts[2] if len(parts) > 2 else ""}) + "\n")
        busf.flush()


w = socket.create_connection(("127.0.0.1", 3490), 5)


def write(key, value):
    w.sendall(("@w%s;%s\n" % (key, value)).encode())


def pulse(key):
    write(key, "True")
    time.sleep(0.02)
    write(key, "False")


def v(key, cast=str):
    with lock:
        x = state.get(key)
    if x is None:
        return None
    try:
        return cast(float(x[0])) if cast is int else cast(x[0])
    except ValueError:
        return None


def flags(key):
    with lock:
        x = state.get(key)
    return x[1] if x else ""


def fresh(key):
    f = flags(key)
    return bool(f) and f[1:2] != "1" and f[2:3] != "1" and f[3:4] != "1"


def failed(key):
    return flags(key)[3:4] == "1"


def wait(cond, timeout, every=0.05):
    end = time.time() + timeout
    while time.time() < end and not stopped():
        if cond():
            return True
        time.sleep(every)
    return cond()


def frame(name):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab",
                    "-video_size", "1920x1080", "-i", ":0", "-frames:v", "1",
                    os.path.join(D, "frames", name + ".png")],
                   env=dict(os.environ, DISPLAY=":0"), timeout=20)


def click(xy, what):
    subprocess.run(["xdotool", "mousemove", str(xy[0]), str(xy[1]),
                    "click", "1"], env=dict(os.environ, DISPLAY=":0"),
                   timeout=10)
    step("click", target=what, x=xy[0], y=xy[1])


def detents(key, n, gap=0.15):
    for _ in range(abs(n)):
        write(key, 1 if n > 0 else -1)
        time.sleep(gap)


def sim_dref(path, value):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.sendto(struct.pack("<4sxf500s", b"DREF", float(value),
                         path.encode("ascii")), XPLANE)
    s.close()
    step("sim dref", dataref=path, value=value)


def check(name, ok, **kw):
    step(("PASS " if ok else "FAIL ") + name, ok=bool(ok), **kw)
    frame(name.split()[0])
    return ok


def since(t0):
    with lock:
        return [c for t, c in cmds if t >= t0]


def verbs(t0):
    return [" ".join(c.split()[1:]) for c in since(t0)]


def code_is(code):
    return lambda: v("XPDRCODE", int) == code and fresh("XPDRCODE")


def mode_is(mode):
    return lambda: v("XPDRMODE", int) == mode and fresh("XPDRMODE")


def keypad_code(digits, before_last=None):
    """Touch the code, type `digits` on the keypad. Frames the pending code
    before the last digit when `before_last` names it. Returns the time just
    before the last digit was pressed."""
    click(CODE, "code")
    time.sleep(0.8)
    last = None
    for i, d in enumerate(digits):
        if i == len(digits) - 1:
            if before_last:
                time.sleep(0.5)
                frame(before_last)
            last = time.time()
        click(PAD[d], "keypad " + d)
        time.sleep(0.3)
    return last


def main():
    threading.Thread(target=logger, daemon=True).start()
    step("start")
    if DRY:
        time.sleep(5)
    else:
        ok = wait(lambda: fresh("XPDRCODE") and fresh("XPDRMODE"), 900, 1.0)
        if not ok:
            return step("abort: X-Plane never reported the transponder")
        step("X-Plane reports the transponder; settling 10 s")
        time.sleep(10)
    pulse("TSBTN135")                  # pyEfis's RADIO screen
    time.sleep(3)
    frame("00_start")
    if DRY:
        t0 = time.time()
        click(KEY["IDENT"], "IDENT")
        check("DRY glass IDENT writes one XPDRCMD",
              wait(lambda: verbs(t0) == ["IDENT"], 3) and
              (time.sleep(1) or verbs(t0) == ["IDENT"]),
              commands=since(t0))
        return step("dry run done")
    step("start state", code=v("XPDRCODE"), mode=v("XPDRMODE"),
         reply=v("XPDRREPLY"), alt=v("XPDRALT"), alt_flags=flags("XPDRALT"),
         adsb_flags=flags("XPDRADSB"))

    # A: the keypad. Nothing is sent before the fourth digit; then exactly
    # one CODE, and the code shown is X-Plane's report.
    t0 = time.time()
    fourth = keypad_code("4521", before_last="A_pending")
    early = [c for t, c in cmds if t0 <= t < fourth]
    took = wait(code_is(4521), 4)
    time.sleep(1.0)
    check("A keypad sends one CODE 4521", took and not early
          and verbs(t0) == ["CODE 4521"], commands=since(t0),
          before_fourth=early, code=v("XPDRCODE"))

    # B: IDENT, one write per press, lit from XPDRIDENT.
    t0 = time.time()
    click(KEY["IDENT"], "IDENT")
    lit = wait(lambda: v("XPDRIDENT") == "True" and fresh("XPDRIDENT"), 3)
    time.sleep(0.5)
    check("B IDENT one write, lit from XPDRIDENT",
          lit and verbs(t0) == ["IDENT"], commands=since(t0))
    t1 = time.time()
    click(KEY["IDENT"], "IDENT again")
    time.sleep(1.0)
    step("B2 a second press is a second IDENT", ok=verbs(t1) == ["IDENT"],
         commands=since(t1))

    # C: the mode keys ask; the lit key is X-Plane's report.
    t0 = time.time()
    click(KEY["STBY"], "STBY")
    ok = wait(mode_is(1), 3)
    time.sleep(1.0)
    check("C STBY", ok and verbs(t0) == ["MODE STBY"], commands=since(t0),
          mode=v("XPDRMODE"), reply=v("XPDRREPLY"))
    t0 = time.time()
    click(KEY["ALT"], "ALT")
    ok = wait(mode_is(3), 3)
    time.sleep(1.0)
    check("C2 ALT", ok and verbs(t0) == ["MODE ALT"], commands=since(t0),
          mode=v("XPDRMODE"))

    # D: 7700 entered like any other code; XPDRSPECIAL annunciated.
    t0 = time.time()
    keypad_code("7700")
    ok = wait(lambda: code_is(7700)() and v("XPDRSPECIAL", int) == 3
              and fresh("XPDRSPECIAL"), 4)
    time.sleep(1.0)
    check("D 7700 EMERG", ok and verbs(t0) == ["CODE 7700"],
          commands=since(t0), special=v("XPDRSPECIAL"))

    # E: VFR asks for the configured code (vfr_code 1200).
    t0 = time.time()
    click(KEY["VFR"], "VFR")
    ok = wait(code_is(1200), 4)
    time.sleep(1.0)
    check("E VFR", ok and verbs(t0) == ["VFR"], commands=since(t0),
          code=v("XPDRCODE"), special=v("XPDRSPECIAL"))

    # F: the knob. A touch gives the code the knob; from 1200 the inner knob
    # and the outer ring dial 2345; nothing is sent until the push.
    t0 = time.time()
    click(CODE, "code (knob)")
    time.sleep(0.8)
    detents("ENC3", 1)
    for n in (1, 4, 5):
        detents("ENC4", 1)
        detents("ENC3", n)
    time.sleep(0.8)
    frame("F_knob_edit")
    quiet = since(t0) == []
    pulse("BTN3")
    ok = wait(code_is(2345), 4)
    time.sleep(1.0)
    check("F knob dials 2345, push sends", ok and quiet
          and verbs(t0) == ["CODE 2345"], commands=since(t0),
          code=v("XPDRCODE"))

    # G: the transponder fails in the sim; the glass shows the fail look.
    sim_dref("sim/operation/failures/rel_xpndr", 6)
    ok = wait(lambda: failed("XPDRCODE") and failed("XPDRMODE"), 4)
    time.sleep(1.0)
    check("G failed transponder", ok, code_flags=flags("XPDRCODE"),
          special_flags=flags("XPDRSPECIAL"))
    sim_dref("sim/operation/failures/rel_xpndr", 0)
    ok = wait(lambda: fresh("XPDRCODE") and fresh("XPDRMODE"), 4)
    step("G2 fault cleared", ok=ok, code_flags=flags("XPDRCODE"))

    # R: put the transponder back as a pilot would: VFR, ALT.
    click(KEY["VFR"], "VFR (restore)")
    time.sleep(1.0)
    click(KEY["ALT"], "ALT (restore)")
    time.sleep(1.0)
    frame("R_end")
    step("done", code=v("XPDRCODE"), mode=v("XPDRMODE"))


try:
    main()
except Exception as exc:
    step("error", error=repr(exc))
finally:
    open(os.path.join(D, "SEQ_DONE"), "w").close()
    while not stopped():
        time.sleep(1)
