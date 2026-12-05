"""AER-7013 (ADF2): the gateway half of the bench run.

fix-gateway dev's database, its xplane plugin (ADF adapter on, HEAD, LAT and
LONG rows, on a spare udp_in) and its compute plugin (ADF1BRG = HEAD + ADF1RB,
and the BRG2 select), with a netfix server on a private loopback port, in one
process. Read-only toward the sim: no send:, no dataref_writes:, no autopilot,
and nothing on this bus writes ADF1FREQ, so the ADF adapter never tunes the
sim (it writes only a frequency changed on its own bus). The bench's own fixgw,
config, checkouts and pyEfis are not touched.

Usage: gateway.py <fixgw-tree> <outdir> [--xp HOST] [--xp-port N]
                  [--udp-in N] [--netfix-port N] [--max-s S]
Stops on <outdir>/STOP or after --max-s. Logs out/bus.csv at 2 Hz.
"""
import argparse
import csv
import os
import sys
import time

ap = argparse.ArgumentParser()
ap.add_argument("src")
ap.add_argument("out")
ap.add_argument("--xp", default="10.110.10.167")
ap.add_argument("--xp-port", type=int, default=49000)
ap.add_argument("--udp-in", type=int, default=49033)      # bench 49001, ADF3 49032
ap.add_argument("--netfix-port", type=int, default=3492)  # bench 3490, ADF3 3491
ap.add_argument("--max-s", type=float, default=2700)
a = ap.parse_args()
a.out = os.path.abspath(a.out)
os.makedirs(a.out, exist_ok=True)
STOP = os.path.join(a.out, "STOP")
ev = open(os.path.join(a.out, "gateway.log"), "a", buffering=1)


def log(*x):
    line = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + " ".join(map(str, x))
    ev.write(line + "\n")
    print(line, flush=True)


os.chdir(a.src)
sys.path.insert(0, os.path.join(a.src, "src"))
import fixgw.database as fixdb  # noqa: E402
import fixgw.quorum as quorum  # noqa: E402
from fixgw import cfg  # noqa: E402
import fixgw.plugins.compute as compute  # noqa: E402
import fixgw.plugins.netfix as netfix  # noqa: E402
import fixgw.plugins.xplane as xplane  # noqa: E402

quorum.nodeid = 1
quorum.vote_key = "QVOTE1"
fixdb.init("src/fixgw/config/database.yaml")
while True:
    try:
        fixdb.get_raw_item("ZZLOADER")
        break
    except Exception:
        time.sleep(0.01)
with open("src/fixgw/config/connections/compute.yaml") as f:
    cc, meta = cfg.from_yaml(f.read(), metadata=True)
comp = compute.Plugin("compute", cc["compute"], meta)
xcfg = {"ipaddress": a.xp, "udp_in": a.udp_in, "udp_out": a.xp_port,
        "dataref_hz": 10,
        "datarefs": {"LAT": "sim/flightmodel/position/latitude",
                     "LONG": "sim/flightmodel/position/longitude",
                     "HEAD": "sim/flightmodel/position/mag_psi"},
        "adf": {"enabled": True, "frequency_scale": 1.0}}
xpl = xplane.Plugin("xplane", xcfg, {})
nfx = netfix.Plugin("netfix", {"type": "server", "host": "127.0.0.1",
                               "port": a.netfix_port, "buffer_size": 1024,
                               "timeout": 1.0}, {})
comp.start()
xpl.start()
nfx.start()
head = open(os.path.join(a.src, "HEAD_SHA")).read().strip() \
    if os.path.exists(os.path.join(a.src, "HEAD_SHA")) else "?"
log("gateway: fix-gateway", head, "netfix 127.0.0.1:%d, xplane udp_in %d -> %s:%d"
    % (a.netfix_port, a.udp_in, a.xp, a.xp_port))

KEYS = ("HEAD", "LAT", "LONG", "ADF1FREQ", "ADF1MODE", "ADF1RB", "ADF1BRG",
        "BRG2SRC", "BRG2")


def flags(r):
    return "".join(c for c, on in zip("obfs", r[2:6]) if on)


t0 = time.time()
with open(os.path.join(a.out, "bus.csv"), "a", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["utc"] + [x for k in KEYS for x in (k, k + "_flags")])
    try:
        while not os.path.exists(STOP) and time.time() - t0 < a.max_s:
            row = [time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())]
            for k in KEYS:
                r = fixdb.read(k)
                row += [r[0], flags(r)]
            w.writerow(row)
            fh.flush()
            time.sleep(0.5)
    finally:
        nfx.shutdown()
        xpl.shutdown()
        comp.shutdown()
        log("gateway: stopped")
