#!/usr/bin/env python3
"""AER-8362 (APTGT2): does X-Plane's autopilot follow a VSSEL set on the trend
tape's box?  Runs on the Beelink inside our sim-bench session, against the
LIVE gateway (netfix 127.0.0.1:3490) and the live pyEfis staged on
aer-8362/vsi-vssel-box.

Steps: wait until the driver has the autopilot engaged; raise ALTSEL 3000 ft
so VS does not capture; press VS (one APCMD line "<seq> VS", AFC9, as the
panel does since pyEfis#912); check X-Plane reports VS active; then
drive the box as a pilot would: Tessera VS SEL (TSBTN142) for the knob, push
(BTN3) to sync, inner +5 (ENC3, +500 fpm), hold; outer -2 (ENC4, -1000 fpm),
hold; inner +5 back to 0; restore ALTSEL and press ALT.  Logs VS, VSSEL and
the autopilot state at 2 Hz to bus.jsonl, steps to steps.jsonl, and grabs
the glass at each step.

    python3 vsfollow.py <outdir>
"""
import json
import os
import socket
import subprocess
import sys
import threading
import time

D = sys.argv[1]
os.makedirs(D, exist_ok=True)
STOP = os.path.join(D, "STOP")
FIXGWC = os.path.expanduser("~/pyefis-venv/bin/fixgwc")
KEYS = ["VS", "VSSEL", "APENG", "APVERT", "APVERTARM", "APLAT", "ALT",
        "ALTSEL", "IAS", "APCMD", "APMSG"]


def utc():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def read_all(keys):
    s = socket.create_connection(("127.0.0.1", 3490), timeout=3)
    try:
        s.sendall("".join("@r%s\n" % k for k in keys).encode())
        buf = b""
        t0 = time.time()
        while buf.count(b"\n") < len(keys) and time.time() - t0 < 2:
            try:
                buf += s.recv(65536)
            except socket.timeout:
                break
    finally:
        s.close()
    out = {}
    for line in buf.decode(errors="replace").splitlines():
        if line.startswith("@r") and ";" in line:
            k, v, f = (line[2:].split(";") + ["", ""])[:3]
            out[k] = v
            out[k + "_f"] = f
    return out


def write(key, value):
    subprocess.run([FIXGWC, "--execute", "write %s %s" % (key, value)],
                   capture_output=True, timeout=15)


def grab(name):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab",
                    "-video_size", "1920x1080", "-i", ":0", "-frames:v", "1",
                    os.path.join(D, name + ".png")],
                   env=dict(os.environ, DISPLAY=":0"), timeout=20)


def log_step(name, **extra):
    rec = dict(t=time.time(), utc=utc(), step=name, **read_all(KEYS), **extra)
    with open(os.path.join(D, "steps.jsonl"), "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(utc(), name, rec.get("VSSEL"), rec.get("VS"), rec.get("APVERT"),
          flush=True)


def logger():
    with open(os.path.join(D, "bus.jsonl"), "a") as f:
        while not os.path.exists(STOP):
            try:
                rec = dict(t=time.time(), **read_all(KEYS))
                f.write(json.dumps(rec) + "\n")
                f.flush()
            except OSError:
                pass
            time.sleep(0.5)


def press(verb):
    """One request line, the seq one past the line on APCMD now (AFC9,
    fix-gateway doc/autopilot_keys.md "Requests")."""
    cur = read_all(["APCMD"]).get("APCMD", "")
    try:
        seq = int(cur.split()[0])
    except (IndexError, ValueError):
        seq = 0
    nxt = seq + 1 if seq < 2147483647 else 1
    # A netfix data sentence, as pyEfis's client sends it: fixgwc would keep
    # the quotes a space needs on its command line.
    s = socket.create_connection(("127.0.0.1", 3490), timeout=3)
    try:
        s.sendall(("APCMD;%d %s;00000\n" % (nxt, verb)).encode())
        time.sleep(0.3)
    finally:
        s.close()


def pulse(key):
    write(key, "true")
    time.sleep(0.3)
    write(key, "false")
    time.sleep(1.0)


def detents(key, n):
    write(key, n)
    time.sleep(0.3)
    write(key, 0)
    time.sleep(0.7)


def wait_for(pred, timeout):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if os.path.exists(STOP):
            return False
        r = read_all(KEYS)
        if pred(r):
            return True
        time.sleep(1)
    return False


FAST = os.environ.get("VSF_FAST") == "1"     # rehearsal: short holds


def hold(seconds, name):
    if FAST:
        seconds = 16
    t0 = time.time()
    n = 0
    while time.time() - t0 < seconds and not os.path.exists(STOP):
        time.sleep(1)
        if int(time.time() - t0) >= 15 * (n + 1):
            n += 1
            grab("%s_%02ds" % (name, 15 * n))
            log_step("%s +%ds" % (name, 15 * n))


def main():
    threading.Thread(target=logger, daemon=True).start()
    log_step("start")
    # The driver places the airplane, gets it up to speed and couples its
    # autopilot about 60 s in (session 1c116d89a31f); APENG reads True before
    # that.  Wait well past it, then for a coupled lateral mode.
    time.sleep(2 if FAST else 150)
    if not wait_for(lambda r: r.get("APENG") == "True" and r.get("APVERT")
                    and r.get("APLAT"), 300):
        log_step("no coupled autopilot in 300 s; nothing driven")
        return
    time.sleep(2 if FAST else 20)
    r = read_all(KEYS)
    alt = float(r.get("ALT") or 7000)
    altsel0 = r.get("ALTSEL")
    log_step("engaged", altsel0=altsel0)
    write("ALTSEL", int(round(alt / 100.0)) * 100 + 3000)
    time.sleep(2)
    press("VS")
    ok = wait_for(lambda r: r.get("APVERT") == "VS", 15)
    log_step("vs pressed", vs_active=ok)
    grab("s0_vs_mode")
    if not ok:
        # Nothing to prove without VS active: hand back and stop.
        if altsel0:
            write("ALTSEL", altsel0)
        log_step("VS not active; box not driven")
        return
    # The box, as the pilot: VS SEL key, push to sync, then the knob.
    pulse("TSBTN142")
    grab("s1_tessera_focus")
    pulse("BTN3")
    log_step("synced")
    grab("s2_synced")
    pulse("TSBTN142")
    detents("ENC3", 5)
    log_step("inner +5")
    grab("s3_inner_plus5")
    hold(60, "s3")
    pulse("TSBTN142")
    detents("ENC4", -2)
    log_step("outer -2")
    grab("s4_outer_minus2")
    hold(60, "s4")
    pulse("TSBTN142")
    detents("ENC3", 5)
    log_step("inner +5 back")
    grab("s5_back")
    hold(30, "s5")
    # Hand back: the old ALT SEL, then ALT hold.
    if altsel0:
        write("ALTSEL", altsel0)
    time.sleep(2)
    press("ALT")
    ok = wait_for(lambda r: r.get("APVERT") == "ALT", 15)
    log_step("alt pressed", alt_active=ok)
    grab("s6_alt")
    log_step("done")


if __name__ == "__main__":
    try:
        main()
    finally:
        print(utc(), "vsfollow exit", flush=True)
