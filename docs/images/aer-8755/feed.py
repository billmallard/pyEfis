"""GLIDE5 bench kit: feed the private gateway the glide plugin's inputs at
2 Hz, in the state named in ./mode (valid, held, invalid), and log the bus
(AER-8755). Every write is to the private gateway on port 3496 only."""
import json, pathlib, socket, sys, time

D = pathlib.Path(sys.argv[1])
POS = dict(LAT=35.56, LONG=-82.78, TRACK=90.0, TALT=7500.0, DALT=8200.0,
           MAGVAR=-7.0, WINDSPD=20.0, WINDDIR=270.0, GS=118.0,
           TRACKM=97.0, HEAD=90.0)
s = socket.create_connection(("127.0.0.1", 3496))
s.settimeout(1.0)


def send(line):
    s.sendall((line + "\n").encode())


def read(keys):
    out = {}
    buf = b""
    for k in keys:
        send("@r" + k)
    end = time.time() + 2.0
    while len(out) < len(keys) and time.time() < end:
        try:
            buf += s.recv(65536)
        except socket.timeout:
            break
        *lines, buf = buf.split(b"\n")
        for ln in lines:
            t = ln.decode().strip()
            if t.startswith("@r"):
                parts = t[2:].split(";")
                out[parts[0]] = parts[1:]
    return out


pulsed = False
t0 = time.time()
while True:
    mode = (D / "mode").read_text().strip()
    if mode == "stop":
        break
    for k, v in POS.items():
        flags = "0000"
        if mode == "held" and k in ("WINDSPD", "WINDDIR"):
            flags = "0100"                  # bad: WIND2's gate closed
        if mode == "invalid" and k == "TALT":
            flags = "0010"                  # failed: below a 3-D fix
        send("%s;%s;%s" % (k, v, flags))
    send("WINDHELD;%s;0000" % ("1" if mode == "held" else "0"))
    if not pulsed and (D / "pulse").exists():
        # the GLIDE button's slot, as a control head pulses it: pyEfis's
        # stock binding toggles MAPGLIDE (it writes the key, not the feeder)
        send("TSBTN168;1;0000")
        send("TSBTN168;0;0000")
        pulsed = True
    if (D / "snap").exists():
        keys = (["GLDSTAT", "GLDAPTCNT", "MAPGLIDE"]
                + ["GLDRNG%d" % i for i in range(1, 37)]
                + ["GLDAPT%d" % j for j in range(1, 6)])
        with open(D / "bus.jsonl", "a") as f:
            f.write(json.dumps({"t": time.time(), "mode": mode,
                                "label": (D / "snap").read_text().strip(),
                                "bus": read(keys)}) + "\n")
        (D / "snap").unlink()
    time.sleep(0.5)
