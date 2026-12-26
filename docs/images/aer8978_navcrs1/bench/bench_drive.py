#!/usr/bin/env python3
"""AER-8978 bench helper: netfix read/write, xdotool tap/wheel, SIGUSR1 grab."""
import os, socket, subprocess, sys, time, shutil
ENV = dict(os.environ, DISPLAY=":0")
def nf(cmds):
    s = socket.create_connection(("127.0.0.1", 3490), 3); f = s.makefile("rw"); out = []
    for c in cmds:
        f.write(c + "\n"); f.flush(); out.append(f.readline().strip())
    s.close(); return out
def xdo(*a): subprocess.run(["xdotool", *a], env=ENV, check=True)
def grab(name):
    # The unit's MainPID is xinit; pyEfis is the python child (bench-deploy.sh's lookup).
    pids = subprocess.check_output(["pgrep", "-f", "^/home/pyefis/pyefis-venv/bin/python /home/pyefis/pyefis-venv/bin/pyefis$"]).decode().split()
    assert len(pids) == 1, pids
    pid = pids[0]
    args = open("/proc/%s/cmdline" % pid).read().replace("\0", " ")
    assert args.strip().endswith("pyefis-venv/bin/pyefis"), args
    p = "/tmp/pyefis_screenshot.png"
    m0 = os.path.getmtime(p) if os.path.exists(p) else 0
    os.kill(int(pid), 10)
    for _ in range(50):
        time.sleep(0.2)
        if os.path.exists(p) and os.path.getmtime(p) > m0: break
    time.sleep(0.5); shutil.copy(p, os.path.expanduser("~/aer8978/%s.png" % name))
os.makedirs(os.path.expanduser("~/aer8978"), exist_ok=True)
for step in sys.argv[1:]:
    k, _, v = step.partition("=")
    if k == "r": print(nf(["@r" + x for x in v.split(",")]))
    elif k == "w": print(nf(["@w" + x for x in v.split(",")]))
    elif k == "tap": x, y = v.split(","); xdo("mousemove", x, y); time.sleep(0.15); xdo("click", "1")
    elif k == "up": [xdo("click", "4") or time.sleep(0.25) for _ in range(int(v))]
    elif k == "down": [xdo("click", "5") or time.sleep(0.25) for _ in range(int(v))]
    elif k == "outer": [xdo("keydown", "shift", "click", "4", "keyup", "shift") or time.sleep(0.25) for _ in range(int(v))]
    elif k == "hright": [xdo("click", "7") or time.sleep(0.25) for _ in range(int(v))]
    elif k == "hleft": [xdo("click", "6") or time.sleep(0.25) for _ in range(int(v))]
    elif k == "push": xdo("click", "2")
    elif k == "sleep": time.sleep(float(v))
    elif k == "grab": grab(v)
    print(step, "ok", flush=True)
