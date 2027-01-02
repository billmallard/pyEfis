"""Feed a private fix-gateway (netfix, 127.0.0.1:PORT) one moment of the
PTURN2 flight from moments.json (replay.py): the route block, the engine's
keys as its own engine computed them there, the position, and the map's
range. Refreshes at 5 Hz until killed. Usage: feed.py MOMENTS SCENE [PORT]"""
import json
import socket
import sys
import time


def main(path, scene, port=3700):
    d = json.load(open(path))
    m, route = d[scene], d["route"]
    s = socket.create_connection(("127.0.0.1", port), timeout=3)

    def w(key, value):
        if isinstance(value, bool):
            value = int(value)
        s.sendall(("%s;%s\n" % (key, value)).encode())

    for n, r in enumerate(route, 1):
        for name, v in (("ID", r["id"]), ("LAT", r["lat"]), ("LON", r["lon"]), ("TYPE", 4),
                        ("PT", r["pt"]), ("CRS", r["crs"]), ("DST", r["dst"]), ("ALT", r["alt"]),
                        ("SPD", 0), ("SGI", 1 if n == 1 else 2), ("FLAGS", r["flags"]),
                        ("CTRLAT", 0.0), ("CTRLON", 0.0), ("TURN", r["turn"]), ("TA", m["TA"][n - 1])):
            w("FPL%d%s" % (n, name), v)
    # BZM is the transition's start, the rest the approach (the page's PROC load).
    for k, (kind, ident, first, last) in enumerate([(0, "BZM", 1, 1), (4, "I24", 2, len(route))], 1):
        for name, v in (("KIND", kind), ("ID", ident), ("ENT", ""), ("EXT", ""),
                        ("FIRST", first), ("LAST", last)):
            w("FPLS%d%s" % (k, name), v)
    w("FPLSEGCNT", 2)
    w("FPLCOUNT", len(route))
    w("FPLNAME", "KHKY I24")
    w("FPLSEQ", 46)
    w("FPLLDSEQ", 46)
    w("MAPRANGE", 10)
    while True:
        for k in ("FPLSTATE", "FPLACTLEG", "FPLPHASE", "FPLFRLAT", "FPLFRLON", "WPLAT", "WPLON",
                  "WPNAME", "FPLCRS", "FPLXTK", "WPDIS", "LAT", "LONG", "TRACK", "GS", "MAGVAR", "ALT"):
            w(k, m[k])
        w("FPLAPR", 1)
        w("HEAD", (m["TRACK"] + 0.0) % 360.0)
        w("TAS", m["GS"])
        w("IAS", m["GS"] - 8.0)
        time.sleep(0.2)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 3700)
