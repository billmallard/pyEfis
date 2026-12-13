#!/usr/bin/env python3
"""AER-7591 (NAVR3) bench run: two nav_radio instruments on the glass
against X-Plane as the NAV radios (fix-gateway's NAVR1 adapter).

Runs on the Beelink inside one sim-bench session (session.sh start, from
sim_follow.py).  pyEfis shows its RADIO screen, which session.sh replaced for
the session with two nav_radio instruments (NAV1, NAV2), shown through the
bench-only TSBTN135 binding.  The route passes Gaviota VORTAC (GVO, 113.80),
which X-Plane received in the NAVR1 run on the same profile.

Input, all real paths into pyEfis:
- the glass: X11 clicks (xdotool) on the screen positions render_screen.py
  computed for 1920x1080 (NAV1 standby 429,382, NAV1 flip-flop 853,274,
  NAV2 flip-flop 853,804);
- the knob: the Knobster's keys on the bus, ENC3 (inner), ENC4 (outer ring),
  BTN3 (push), written over netfix as the knobster plugin writes them;
- the sim: an X-Plane cockpit command (CMND) sent straight to X-Plane, not
  through the gateway; a DREF of the same dataref the adapter reads if the
  command does not exist on this sim.

Every change of the keys below goes to bus.jsonl, each step to steps.jsonl,
and a frame of the glass to frames/ at each check.  Stops on <dir>/STOP.
DRY=1: no X-Plane needed; checks the screen, the click positions and that a
glass flip-flop writes NAVCMD1, then stops.
"""
import json, os, socket, struct, subprocess, sys, threading, time

D = sys.argv[1]
KEYS = ("NAV1FREQ NAV1STDFREQ NAV1ID NAV1TYPE NAV1STDFREQSET NAVCMD1 "
        "NAV2FREQ NAV2STDFREQ NAV2ID NAV2TYPE NAV2STDFREQSET NAVCMD2 "
        "ENC3 ENC4 BTN3 TSBTN135").split()
STANDBY1 = (429, 382)
SWAP1 = (853, 274)
SWAP2 = (853, 804)
GVO = 113800        # Gaviota VORTAC, on the route
RZS = 114900        # San Marcos VORTAC, the sim-side tune
XPLANE = ("10.110.10.167", 49000)
DRY = bool(os.environ.get("DRY"))
state, lock = {}, threading.Lock()
os.makedirs(os.path.join(D, "frames"), exist_ok=True)
busf = open(os.path.join(D, "bus.jsonl"), "a")
stepf = open(os.path.join(D, "steps.jsonl"), "a")


def snap():
    with lock:
        return {k: state.get(k, (None,))[0] for k in KEYS}


def step(msg, **kw):
    row = {"t": round(time.time(), 3), "step": msg, **kw, "bus": snap()}
    stepf.write(json.dumps(row) + "\n"); stepf.flush()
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
            state[parts[0]] = (parts[1], parts[2] if len(parts) > 2 else "", t)
        busf.write(json.dumps({"t": round(t, 3), "k": parts[0], "v": parts[1],
                               "f": parts[2] if len(parts) > 2 else ""}) + "\n")
        busf.flush()


w = socket.create_connection(("127.0.0.1", 3490), 5)


def write(key, value):
    w.sendall(("@w%s;%s\n" % (key, value)).encode())


def pulse(key):
    write(key, "True"); time.sleep(0.02); write(key, "False")


def v(key, cast=str):
    with lock:
        x = state.get(key)
    if x is None:
        return None
    try:
        return cast(x[0])
    except ValueError:
        return None


def fresh(key):
    with lock:
        x = state.get(key)
    return x is not None and x[1][1:2] != "1" and x[1][3:4] != "1"


def wait(cond, timeout, every=0.05):
    end = time.time() + timeout
    while time.time() < end and not stopped():
        if cond():
            return True
        time.sleep(every)
    return cond()


def khz(key):
    x = v(key, float)
    return None if x is None else int(round(x * 1000))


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


def detents(key, n, gap):
    for _ in range(abs(n)):
        write(key, 1 if n > 0 else -1)
        time.sleep(gap)


def inner_step(khz_value, n, spacing=50):
    mhz, off = divmod(khz_value, 1000)
    return mhz * 1000 + (off + n * spacing) % 1000


def outer_step(khz_value, n):
    mhz, off = divmod(khz_value, 1000)
    return (108 + (mhz - 108 + n) % 10) * 1000 + off


def sim_command(path):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.sendto(b"CMND\x00" + path.encode("ascii"), XPLANE)
    s.close()
    step("sim command", command=path)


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


def swap_case(name, radio, press, other=None):
    """`press` swaps NAV<radio>; the radio's report shows it, and the other
    radio, when given, is unchanged."""
    a, s = khz("NAV%dFREQ" % radio), khz("NAV%dSTDFREQ" % radio)
    if other:
        oa, os_ = khz("NAV%dFREQ" % other), khz("NAV%dSTDFREQ" % other)
    press()
    ok = wait(lambda: khz("NAV%dFREQ" % radio) == s
              and khz("NAV%dSTDFREQ" % radio) == a, 4)
    kw = {}
    if other:
        ok = ok and khz("NAV%dFREQ" % other) == oa and khz("NAV%dSTDFREQ" % other) == os_
        kw["other"] = {"act": khz("NAV%dFREQ" % other), "std": khz("NAV%dSTDFREQ" % other)}
    time.sleep(0.5)
    return check(name, ok, before={"act": a, "std": s},
                 after={"act": khz("NAV%dFREQ" % radio),
                        "std": khz("NAV%dSTDFREQ" % radio)},
                 command=v("NAVCMD%d" % radio), **kw)


def main():
    threading.Thread(target=logger, daemon=True).start()
    step("start")
    if DRY:
        time.sleep(5)
    else:
        ok = wait(lambda: all(fresh(k) for k in (
            "NAV1FREQ", "NAV1STDFREQ", "NAV2FREQ", "NAV2STDFREQ")), 900, 1.0)
        if not ok:
            return step("abort: X-Plane never reported NAV1 and NAV2")
        step("X-Plane reports NAV1 and NAV2; settling 20 s")
        time.sleep(20)
    pulse("TSBTN135")                  # pyEfis's RADIO screen
    time.sleep(3)
    frame("00_start")
    if DRY:
        n0 = v("NAVCMD1")
        click(SWAP1, "NAV1 flip-flop")
        check("DRY glass flip-flop writes NAVCMD1",
              wait(lambda: v("NAVCMD1") not in (None, n0)
                   and str(v("NAVCMD1")).endswith("SWAP"), 3),
              before=n0, after=v("NAVCMD1"))
        return step("dry run done")
    step("start frequencies", act1=khz("NAV1FREQ"), std1=khz("NAV1STDFREQ"),
         act2=khz("NAV2FREQ"), std2=khz("NAV2STDFREQ"),
         id1=v("NAV1ID"), type1=v("NAV1TYPE"))

    # A: a touch on NAV1's standby frequency gives it the knob.
    click(STANDBY1, "NAV1 standby")
    time.sleep(1)
    frame("A")
    # B1: one inner detent tunes standby live, one 50 kHz channel.
    want = inner_step(khz("NAV1STDFREQ"), 1)
    detents("ENC3", 1, 0.0)
    check("B1 inner detent", wait(lambda: khz("NAV1STDFREQ") == want, 3),
          want=want, got=khz("NAV1STDFREQ"))
    time.sleep(1.5)
    # B2: one outer detent steps a MHz, wrapping 117 to 108.
    want = outer_step(want, 1)
    detents("ENC4", 1, 0.0)
    check("B2 outer detent", wait(lambda: khz("NAV1STDFREQ") == want, 3),
          want=want, got=khz("NAV1STDFREQ"))
    time.sleep(1.5)
    # C: a fast spin, 30 detents in 0.3 s, lands exactly 30 channels on,
    # wrapped inside the MHz.
    base = khz("NAV1STDFREQ")
    want = inner_step(base, 30)
    t0 = time.time()
    detents("ENC3", 30, 0.01)
    spin_s = time.time() - t0
    landed = wait(lambda: khz("NAV1STDFREQ") == want, 4)
    sets = [json.loads(l) for l in open(os.path.join(D, "bus.jsonl"))
            if '"NAV1STDFREQSET"' in l]
    sets = [s for s in sets if s["t"] >= t0]
    check("C fast spin", landed, base=base, want=want, got=khz("NAV1STDFREQ"),
          spin_s=round(spin_s, 3), requests=len(sets),
          last_request=sets[-1]["v"] if sets else None)
    time.sleep(1.5)
    # D: the knob dials GVO into standby, outer ring then inner knob.
    std = khz("NAV1STDFREQ")
    outer = GVO // 1000 - std // 1000
    detents("ENC4", outer, 0.15)
    time.sleep(0.3)
    inner = (GVO % 1000 - std % 1000) // 50
    detents("ENC3", inner, 0.15)
    check("D knob dials 113.80", wait(lambda: khz("NAV1STDFREQ") == GVO, 4),
          start=std, outer=outer, inner=inner, got=khz("NAV1STDFREQ"))
    time.sleep(1.5)
    # E: the flip-flop on the glass puts GVO on NAV1's active side.
    swap_case("E glass flip-flop NAV1", 1, lambda: click(SWAP1, "NAV1 flip-flop"),
              other=2)
    # F: the station ident and the VOR tag, as the receiver reports them.
    ok = wait(lambda: v("NAV1ID") == "GVO" and fresh("NAV1ID")
              and v("NAV1TYPE", float) == 1.0 and fresh("NAV1TYPE"), 6)
    time.sleep(1.0)
    check("F ident GVO and VOR", ok, ident=v("NAV1ID"), type=v("NAV1TYPE"),
          flags=state.get("NAV1ID", (None, None))[1])
    time.sleep(1.5)
    # G: the knob's push swaps back (the knob is still on NAV1 standby).
    swap_case("G knob push swaps NAV1", 1, lambda: pulse("BTN3"))
    time.sleep(1.0)
    # H: NAV2's own flip-flop swaps NAV2 and leaves NAV1 alone.
    swap_case("H glass flip-flop NAV2 only", 2,
              lambda: click(SWAP2, "NAV2 flip-flop"), other=1)
    time.sleep(1.0)
    # I: a tune made in the sim (NAV1 active to RZS, a DREF straight to
    # X-Plane, not through the gateway) reaches the glass.
    act = khz("NAV1FREQ")
    sim_dref("sim/cockpit2/radios/actuators/nav1_frequency_hz", RZS // 10)
    moved = wait(lambda: khz("NAV1FREQ") == RZS, 4)
    time.sleep(2.0)
    check("I sim tune follows", moved, before=act, after=khz("NAV1FREQ"),
          ident=v("NAV1ID"), type=v("NAV1TYPE"))
    step("done")


try:
    main()
except Exception as exc:
    step("error", error=repr(exc))
finally:
    open(os.path.join(D, "SEQ_DONE"), "w").close()
    while not stopped():
        time.sleep(1)
