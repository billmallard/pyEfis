# AER-7614: press the Tessera MAP page's APT key (id 7) with the firmware's own
# synthetic press (AD_PRESS, a second writer on the port, no termios change),
# and record MAPAIRPORTS and TSBTN153 over netfix plus screenshots before and
# after: SIGUSR1 (pyEfis's own grab; GL panels show blank in it) and x11grab
# (the live glass).
import os, select, shutil, socket, subprocess, sys, time
LABEL = sys.argv[1]
OUT = os.path.expanduser("~/bench-scratch/aer7614b")
env = dict(os.environ, DISPLAY=":0")
geom = subprocess.check_output(["xdotool", "getdisplaygeometry"], env=env).decode().split()
pid = subprocess.check_output(["systemctl", "--user", "show", "-p", "MainPID", "--value",
                               "pyefis.service"]).decode().strip()
# xinit is MainPID; pyefis is its descendant python process
kids = subprocess.check_output(["pgrep", "-u", "pyefis", "-f", "bin/pyefis$"]).decode().split()
T0 = time.monotonic()
def stamp(): return "%6.3f" % (time.monotonic() - T0)
def x11(name):
    p = os.path.join(OUT, name + "-x11.png")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-draw_mouse", "0",
                    "-video_size", "%sx%s" % tuple(geom), "-i", ":0", "-frames:v", "1", p],
                   env=env, check=True)
    print(stamp(), "frame", p, flush=True)
def usr1(name):
    src = "/tmp/pyefis_screenshot.png"
    before = os.path.getmtime(src) if os.path.exists(src) else 0
    for k in kids:
        os.kill(int(k), 10)
    for _ in range(50):
        time.sleep(0.1)
        if os.path.exists(src) and os.path.getmtime(src) > before:
            break
    time.sleep(0.5)
    p = os.path.join(OUT, name + "-sigusr1.png")
    shutil.copy(src, p)
    print(stamp(), "sigusr1", p, flush=True)
s = socket.create_connection(("127.0.0.1", 3490), 5)
buf = b""
def readline(timeout):
    global buf
    end = time.monotonic() + timeout
    while b"\n" not in buf:
        left = end - time.monotonic()
        if left <= 0 or not select.select([s], [], [], left)[0]:
            return None
        chunk = s.recv(4096)
        if not chunk: return None
        buf += chunk
    line, buf = buf.split(b"\n", 1)
    return line.decode().strip()
def ask(cmd, prefix):
    s.sendall(cmd.encode() + b"\n")
    while True:
        line = readline(5.0)
        if line is None: raise RuntimeError("no answer to " + cmd)
        if line.startswith(prefix): return line
        print(stamp(), "netfix", line, flush=True)
def drain(seconds):
    end = time.monotonic() + seconds
    while True:
        line = readline(max(0.0, end - time.monotonic()))
        if line is None: return
        print(stamp(), "netfix", line, flush=True)
print("pyefis pids:", kids, "unit MainPID", pid)
st = ask("@xstatus", "@xstatus"); i = st.find("tessera")
print("tessera status:", st[i:i + 500] if i >= 0 else "(none)")
print("before:", ask("@rMAPAIRPORTS", "@rMAPAIRPORTS"), ask("@rMAPFIXES", "@rMAPFIXES"))
ask("@sMAPAIRPORTS", "@sMAPAIRPORTS"); ask("@sMAPFIXES", "@sMAPFIXES"); ask("@sTSBTN153", "@sTSBTN153")
x11(LABEL + "-before"); usr1(LABEL + "-before"); x11(LABEL + "-before-post-grab")
drain(1.0)
port = os.open("/dev/tessera", os.O_WRONLY | os.O_NOCTTY)
print(stamp(), "AD_PRESS 7", flush=True)
os.write(port, b"AD_PRESS 7\n"); os.close(port)
drain(3.0)
print("after:", ask("@rMAPAIRPORTS", "@rMAPAIRPORTS"), ask("@rMAPFIXES", "@rMAPFIXES"))
x11(LABEL + "-after"); usr1(LABEL + "-after")
st = ask("@xstatus", "@xstatus"); i = st.find("tessera")
print("tessera status after:", st[i:i + 500] if i >= 0 else "(none)")
os._exit(0)
