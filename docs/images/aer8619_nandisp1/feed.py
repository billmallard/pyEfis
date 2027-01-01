"""NANDISP1 bench: keep the PFD keys live on the private gateway, with any
key named in ./override written as given (e.g. IAS=nan)."""
import os
import sys
import time

D = os.path.expanduser("~/bench-scratch/aer8619")
sys.path.insert(0, D + "/fgw/src")
import fixgw.netfix as nf  # noqa: E402

VALUES = {"IAS": 110.0, "TAS": 118.0, "GS": 115.0, "ALT": 4500.0,
          "TALT": 4500.0, "VS": 0.0, "BARO": 29.92, "HEAD": 90.0,
          "TRACK": 92.0, "TRACKM": 92.0, "PITCH": 2.0, "ROLL": 0.0,
          "ALAT": 0.0, "ROT": 0.0, "COURSE": 90.0, "CDI": 0.0, "GSI": 0.0,
          "LAT": 39.0, "LONG": -104.7, "OAT": 10.0}

c = nf.Client("127.0.0.1", 3591)
c.connect()
for k in VALUES:
    for f in ("fail", "bad", "old"):
        try:
            c.flag(k, f, False)
        except Exception as e:
            print("flag", k, f, e, flush=True)
n = 0
while True:
    over = {}
    try:
        for line in open(D + "/override"):
            if "=" in line:
                k, v = line.strip().split("=", 1)
                over[k] = v
    except FileNotFoundError:
        pass
    for k, v in VALUES.items():
        val = over.get(k, v)
        try:
            c.writeValue(k, val)
        except Exception as e:
            print("write", k, val, e, flush=True)
    if n % 20 == 0:
        for k in VALUES:
            for f in ("fail", "bad", "old"):
                try:
                    c.flag(k, f, False)
                except Exception:
                    pass
        print("tick", n, over, flush=True)
    n += 1
    time.sleep(0.2)
