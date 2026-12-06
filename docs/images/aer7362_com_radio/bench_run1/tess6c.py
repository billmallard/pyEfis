#!/usr/bin/env python3
"""AER-7362 (TESS6c) bench run: two com_radio instruments on the glass
against X-Plane as the radios.

Runs on the Beelink inside one sim-bench session (session.sh start, from
sim_follow.py).  pyEfis shows its RADIO screen, which session.sh replaced for
the session with two com_radio instruments (COM1 with the volume row, COM2
without), shown through the bench-only TSBTN135 binding.

Input, all real paths into pyEfis:
- the glass: X11 clicks (xdotool) on the screen positions render_screen.py
  computed for 1920x1080 (COM1 standby 429,326, COM1 flip-flop 853,236,
  COM2 flip-flop 853,804);
- the knob: the Knobster's keys on the bus, ENC3 (inner), ENC4 (outer ring),
  BTN3 (push), written over netfix as the knobster plugin writes them;
- the sim: an X-Plane cockpit command (CMND) sent straight to X-Plane, not
  through the gateway; a DREF of the same dataref the adapter reads if the
  command does not exist on this sim.

Every change of the keys below goes to bus.jsonl, each step to steps.jsonl,
and a frame of the glass to frames/ at each check.  Stops on <dir>/STOP.
DRY=1: no X-Plane needed; checks the screen, the click positions and that a
glass flip-flop writes COMCMD1, then stops.
"""
import json, os, socket, struct, subprocess, sys, threading, time

D = sys.argv[1]
KEYS = ("COMACTFREQ1 COMSTDFREQ1 COMACTNAME1 COMSTDNAME1 COMSTDFREQSET1 "
        "COMCMD1 COMACTFREQ2 COMSTDFREQ2 COMSTDFREQSET2 COMCMD2 "
        "ENC3 ENC4 BTN3 TSBTN135").split()
STANDBY1 = (429, 326)
SWAP1 = (853, 236)
SWAP2 = (853, 804)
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


def inner_step(khz_value, n, spacing=25):
    mhz, off = divmod(khz_value, 1000)
    return mhz * 1000 + (off + n * spacing) % 1000


def outer_step(khz_value, n):
    mhz, off = divmod(khz_value, 1000)
    return (118 + (mhz - 118 + n) % 19) * 1000 + off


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


def main():
    threading.Thread(target=logger, daemon=True).start()
    step("start")
    if DRY:
        time.sleep(5)
    else:
        ok = wait(lambda: all(fresh(k) for k in (
            "COMACTFREQ1", "COMSTDFREQ1", "COMACTFREQ2", "COMSTDFREQ2")),
            900, 1.0)
        if not ok:
            return step("abort: X-Plane never reported COM1 and COM2")
        step("X-Plane reports COM1 and COM2; settling 20 s")
        time.sleep(20)
    pulse("TSBTN135")                  # pyEfis's RADIO screen
    time.sleep(3)
    frame("00_start")
    if DRY:
        n0 = v("COMCMD1")
        click(SWAP1, "COM1 flip-flop")
        check("DRY glass flip-flop writes COMCMD1",
              wait(lambda: v("COMCMD1") not in (None, n0)
                   and str(v("COMCMD1")).endswith("SWAP"), 3),
              before=n0, after=v("COMCMD1"))
        return step("dry run done")
    act0, std0 = khz("COMACTFREQ1"), khz("COMSTDFREQ1")
    act2, std2 = khz("COMACTFREQ2"), khz("COMSTDFREQ2")
    step("start frequencies", act1=act0, std1=std0, act2=act2, std2=std2)

    # A: a touch on COM1's standby frequency gives it the knob.
    click(STANDBY1, "COM1 standby")
    time.sleep(1)
    frame("A")
    # B1: one inner detent tunes standby live, one channel.
    want = inner_step(std0, 1)
    detents("ENC3", 1, 0.0)
    check("B1 inner detent", wait(lambda: khz("COMSTDFREQ1") == want, 3),
          want=want, got=khz("COMSTDFREQ1"))
    time.sleep(1.5)
    # B2: one outer detent steps a MHz.
    want = outer_step(want, 1)
    detents("ENC4", 1, 0.0)
    check("B2 outer detent", wait(lambda: khz("COMSTDFREQ1") == want, 3),
          want=want, got=khz("COMSTDFREQ1"))
    time.sleep(1.5)
    # C: a fast spin, 30 detents in 0.3 s, lands exactly 30 channels on.
    base = khz("COMSTDFREQ1")
    want = inner_step(base, 30)
    t0 = time.time()
    detents("ENC3", 30, 0.01)
    spin_s = time.time() - t0
    landed = wait(lambda: khz("COMSTDFREQ1") == want, 4)
    sets = [json.loads(l) for l in open(os.path.join(D, "bus.jsonl"))
            if '"COMSTDFREQSET1"' in l]
    sets = [s for s in sets if s["t"] >= t0]
    check("C fast spin", landed, base=base, want=want, got=khz("COMSTDFREQ1"),
          spin_s=round(spin_s, 3), requests=len(sets),
          last_request=sets[-1]["v"] if sets else None)
    time.sleep(1.5)
    # D: the flip-flop on the glass swaps COM1, and the radio reports it.
    act, std = khz("COMACTFREQ1"), khz("COMSTDFREQ1")
    click(SWAP1, "COM1 flip-flop")
    check("D glass flip-flop COM1",
          wait(lambda: khz("COMACTFREQ1") == std and khz("COMSTDFREQ1") == act, 4),
          before={"act": act, "std": std},
          after={"act": khz("COMACTFREQ1"), "std": khz("COMSTDFREQ1")},
          command=v("COMCMD1"))
    time.sleep(1.5)
    # E: the knob's push swaps back (the knob is still on COM1 standby).
    act, std = khz("COMACTFREQ1"), khz("COMSTDFREQ1")
    pulse("BTN3")
    check("E knob push swaps COM1",
          wait(lambda: khz("COMACTFREQ1") == std and khz("COMSTDFREQ1") == act, 4),
          before={"act": act, "std": std},
          after={"act": khz("COMACTFREQ1"), "std": khz("COMSTDFREQ1")},
          command=v("COMCMD1"))
    time.sleep(1.5)
    # F: COM2's own flip-flop swaps COM2 and leaves COM1 alone.
    a1, s1 = khz("COMACTFREQ1"), khz("COMSTDFREQ1")
    a2, s2 = khz("COMACTFREQ2"), khz("COMSTDFREQ2")
    click(SWAP2, "COM2 flip-flop")
    swapped = wait(lambda: khz("COMACTFREQ2") == s2 and khz("COMSTDFREQ2") == a2, 4)
    check("F glass flip-flop COM2 only",
          swapped and khz("COMACTFREQ1") == a1 and khz("COMSTDFREQ1") == s1,
          com2_before={"act": a2, "std": s2},
          com2_after={"act": khz("COMACTFREQ2"), "std": khz("COMSTDFREQ2")},
          com1={"act": khz("COMACTFREQ1"), "std": khz("COMSTDFREQ1")},
          command2=v("COMCMD2"))
    time.sleep(1.5)
    # G: a change made in the sim (COM1 active coarse up, a cockpit command
    # straight to X-Plane) reaches the glass.
    act = khz("COMACTFREQ1")
    sim_command("sim/radios/actv_com1_coarse_up")
    moved = wait(lambda: khz("COMACTFREQ1") not in (None, act), 4)
    how = "command"
    if not moved:
        target = outer_step(act, 1)
        sim_dref("sim/cockpit2/radios/actuators/com1_frequency_hz_833", target)
        moved = wait(lambda: khz("COMACTFREQ1") == target, 4)
        how = "dref"
    time.sleep(1.0)
    check("G sim change follows", moved, how=how, before=act,
          after=khz("COMACTFREQ1"))
    step("done")


try:
    main()
except Exception as exc:
    step("error", error=repr(exc))
finally:
    open(os.path.join(D, "SEQ_DONE"), "w").close()
    while not stopped():
        time.sleep(1)
