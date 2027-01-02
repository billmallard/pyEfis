"""Feed a private fix-gateway (netfix, 127.0.0.1:PORT) one moment of
MISSHDG1's KHKY ILS RWY 24 missed as the Beelink flew it (fix-gateway
doc/evidence/misshdg1/k1/fix.jsonl.gz, X-Plane session d4bbf27cdb61), for an
offscreen grab of the served PFD and map. Usage:

    feed.py FIX_JSONL_GZ SCENE [PORT]

The route is fix-gateway's encoder's KHKY ILS 24 (CIFP 2613; the same slots
as tests/flightplan/fixtures/heading_legs.json). Every key the bench logged
at that moment is written as logged, with its fail/bad flag; the bench's
route had two slots more before the FAF, so FPLACTLEG is moved onto these
slots. What the log does not hold is written from the engine's contract and
said so below. Refreshes at 5 Hz until killed."""
import gzip, json, math, socket, sys, time

ROUTE = [
    {
        "ID": "MIRTY",
        "LAT": 35.82449166666667,
        "LON": -81.238075,
        "TYPE": 4,
        "PT": "IF",
        "CRS": 0.0,
        "DST": 0.0,
        "ALT": "+3400",
        "SPD": 0,
        "SGI": 1,
        "FLAGS": 32,
        "CTRLAT": 0.0,
        "CTRLON": 0.0,
        "TURN": ""
    },
    {
        "ID": "TAWBA",
        "LAT": 35.786575,
        "LON": -81.30562499999999,
        "TYPE": 4,
        "PT": "CF",
        "CRS": 241.0,
        "DST": 0.0,
        "ALT": "+2700",
        "SPD": 0,
        "SGI": 1,
        "FLAGS": 36,
        "CTRLAT": 0.0,
        "CTRLON": 0.0,
        "TURN": ""
    },
    {
        "ID": "RW24",
        "LAT": 35.74498333333334,
        "LON": -81.3795611111111,
        "TYPE": 4,
        "PT": "CF",
        "CRS": 241.0,
        "DST": 0.0,
        "ALT": "@1243",
        "SPD": 0,
        "SGI": 1,
        "FLAGS": 41,
        "CTRLAT": 0.0,
        "CTRLON": 0.0,
        "TURN": ""
    },
    {
        "ID": "",
        "LAT": 35.72602218779646,
        "LON": -81.41326006851253,
        "TYPE": 4,
        "PT": "CA",
        "CRS": 241.4,
        "DST": 0.0,
        "ALT": "+1700",
        "SPD": 0,
        "SGI": 2,
        "FLAGS": 32,
        "CTRLAT": 0.0,
        "CTRLON": 0.0,
        "TURN": ""
    },
    {
        "ID": "",
        "LAT": 35.75602541752505,
        "LON": -81.43121358643124,
        "TYPE": 4,
        "PT": "VI",
        "CRS": 340.0,
        "DST": 0.0,
        "ALT": "",
        "SPD": 0,
        "SGI": 2,
        "FLAGS": 32,
        "CTRLAT": 0.0,
        "CTRLON": 0.0,
        "TURN": "R"
    },
    {
        "ID": "BZM",
        "LAT": 35.868852777777775,
        "LON": -81.24052777777779,
        "TYPE": 2,
        "PT": "CF",
        "CRS": 94.0,
        "DST": 0.0,
        "ALT": "+4000",
        "SPD": 0,
        "SGI": 2,
        "FLAGS": 49,
        "CTRLAT": 0.0,
        "CTRLON": 0.0,
        "TURN": "R"
    },
    {
        "ID": "BZM",
        "LAT": 35.868852777777775,
        "LON": -81.24052777777779,
        "TYPE": 2,
        "PT": "HM",
        "CRS": 183.0,
        "DST": 1.5,
        "ALT": "+4000",
        "SPD": 0,
        "SGI": 2,
        "FLAGS": 48,
        "CTRLAT": 0.0,
        "CTRLON": 0.0,
        "TURN": "L"
    }
]
SEGS = [
    {
        "KIND": 4,
        "ID": "RNAVI24.",
        "ENT": "MIRTY",
        "EXT": "RW24",
        "FIRST": 1,
        "LAST": 3
    },
    {
        "KIND": 5,
        "ID": "RNAVI24",
        "ENT": "",
        "EXT": "BZM",
        "FIRST": 4,
        "LAST": 7
    }
]
T_HEADING = 1798872475.585      # FPLPHASE rose to HEADING (k1 timeline, 17.6 s)
T_CF = 1798872654.937           # "SEQ HDG 340 -> BZM" (the CF active)
SCENES = {
    "heading": (T_HEADING + 60.0, 5),   # on the 340 leg
    "join": (T_HEADING + 160.0, 5),     # the fly-by turn onto 094, the VI still active
    "course": (T_CF + 15.0, 6),         # on 094 to BZM
}
BZM = (ROUTE[5]["LAT"], ROUTE[5]["LON"])
# The engine's FROM on a CF is its course anchor, 50 nm back along the
# course (fix-gateway engine CF_VIRTUAL_FROM_NM): 094 M, MAGVAR 7.7 W.
def _back(lat, lon, brg, nm):
    # flat-earth, good to well under a pixel over 50 nm for a line's direction
    r = math.radians(brg)
    return (lat + nm * math.cos(r) / 60.0,
            lon + nm * math.sin(r) / (60.0 * math.cos(math.radians(lat))))


CF_ANCHOR = _back(BZM[0], BZM[1], (94.0 - 7.7 + 180.0) % 360.0, 50.0)


def main(path, scene, port=3710):
    t, act = SCENES[scene]
    rows = [json.loads(l) for l in gzip.open(path, "rt")]
    row = min(rows, key=lambda r: abs(r["t"] - t))
    s = socket.create_connection(("127.0.0.1", int(port)), timeout=3)

    def w(key, value, flags=""):
        s.sendall(("%s;%s%s\n" % (key, value, ";" + flags if flags else "")).encode())

    for n, slot in enumerate(ROUTE, 1):
        for name, v in slot.items():
            w("FPL%d%s" % (n, name), v)
    w("FPLCOUNT", len(ROUTE))
    for k, seg in enumerate(SEGS, 1):
        for name, v in seg.items():
            w("FPLS%d%s" % (k, name), v)
    w("FPLSEGCNT", len(SEGS))
    w("FPLNAME", "KHKY ILS 24")
    w("FPLSEQ", 61)
    w("FPLLDSEQ", 61)
    trackm = (float(row["TRACK"]) + float(row["MAGVAR"])) % 360.0
    heading_leg = row["FPLPHASE"] == "HEADING" or act == 5
    print("scene", scene, "t+%.1f" % (row["t"] - T_HEADING), row["FPLPHASE"], row["FPLCRS"], flush=True)
    while True:
        for key, value in row.items():
            if key == "t" or key.endswith("_f"):
                continue
            flag = row.get(key + "_f", "")
            w(key, value, "0010" if "f" in flag else "0100" if "b" in flag else "0000")
        w("FPLACTLEG", act)
        # Not in the log. The CDI as the gateway's compute stage routes it on
        # GPS (NAVSRC 2, the internal plan): COURSE is FPLCRS, CDI is FPLCDI
        # with its flag.
        w("NAVSRC", 2)
        w("CDIV", 1.0)
        w("COURSE", row["FPLCRS"])
        w("CDI", row.get("FPLCDI", 0.0), "0010" if "f" in row.get("FPLCDI_f", "") else "0000")
        w("TRACKM", trackm)
        w("ALAT", 0.0)
        # FROM and TO positions: flagged failed on the heading leg (the
        # engine's contract); on the CF its anchor and BZM.
        if heading_leg:
            for key in ("FPLFRLAT", "FPLFRLON", "WPLAT", "WPLON"):
                w(key, 0.0, "0010")
        else:
            w("FPLFRLAT", CF_ANCHOR[0]); w("FPLFRLON", CF_ANCHOR[1])
            w("WPLAT", BZM[0]); w("WPLON", BZM[1])
        time.sleep(0.2)


if __name__ == "__main__":
    main(*sys.argv[1:])
