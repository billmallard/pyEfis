"""Feed a private fix-gateway (netfix, 127.0.0.1:3700) the state of one
moment of GOMISS1's KTRI RNAV 09 missed, for an offscreen pyEfis grab of the
Beelink's served PFD with the leg line added. Usage: feed.py SCENE; refreshes
air data at 5 Hz until killed."""
import socket, sys, time

PORT = 3700
ROUTE = [("ZUNAK", "IF", 0.0, "", ""), ("VEXOX", "TF", 0.0, "", ""),
         ("RW09", "TF", 0.0, "", ""), ("", "CA", 96.0, "+2000", ""),
         ("BOYVA", "DF", 0.0, "+4600", "R"), ("BOYVA", "HM", 276.0, "", "R")]
SEGS = [(4, "R09", 1, 3), (5, "R09", 4, 6)]   # approach, missed
# scene: engine keys, autopilot keys, altitude, heading
SCENES = {
    "final": (dict(FPLSTATE=1, FPLACTLEG=3, FPLSUSPMAP=0, FPLTURN="", FPLAPR=2,
                   WPNAME="RW09", FPLPHASE="LNAV"),
              dict(APENG=1, APLAT="GPS", APVERT="VS", VSSEL=-700, ALTSEL=2120), 2300, 96, -700),
    "map": (dict(FPLSTATE=3, FPLACTLEG=3, FPLSUSPMAP=1, FPLCRS=96.0, FPLTURN="", FPLAPR=2,
                 WPNAME="RW09", FPLPHASE="LNAV"),
            dict(APENG=1, APLAT="ROL", APVERT="ALT", ALTSEL=2120, APALTREF=2120), 2120, 96, 0),
    "climb": (dict(FPLSTATE=1, FPLACTLEG=4, FPLSUSPMAP=0, FPLTURN="", FPLAPR=3,
                   WPNAME="", FPLPHASE="TERM"),
              dict(APENG=1, APLAT="GPS", APVERT="VS", VSSEL=700, ALTSEL=4600), 1750, 96, 700),
    "turn": (dict(FPLSTATE=1, FPLACTLEG=5, FPLSUSPMAP=0, FPLTURN="R", FPLAPR=3,
                  WPNAME="BOYVA", FPLPHASE="TERM"),
             dict(APENG=1, APLAT="GPS", APVERT="VS", VSSEL=700, ALTSEL=4600), 2400, 130, 700),
    "hold": (dict(FPLSTATE=1, FPLACTLEG=6, FPLSUSPMAP=0, FPLTURN="", FPLAPR=3,
                  WPNAME="BOYVA", FPLPHASE="HOLD"),
             dict(APENG=1, APLAT="GPS", APVERT="ALT", APALTREF=4600, ALTSEL=4600), 4600, 276, 0),
}


def main(scene):
    eng, ap, alt, hdg, vs = SCENES[scene]
    s = socket.create_connection(("127.0.0.1", PORT), timeout=3)

    def w(key, value):
        if isinstance(value, bool):
            value = int(value)
        s.sendall(("%s;%s\n" % (key, value)).encode())

    for n, (ident, pt, crs, a, turn) in enumerate(ROUTE, 1):
        for name, v in (("ID", ident), ("PT", pt), ("CRS", crs), ("ALT", a), ("TURN", turn),
                        ("SGI", 1 if n <= 3 else 2)):
            w("FPL%d%s" % (n, name), v)
    w("FPLCOUNT", len(ROUTE))
    for k, (kind, ident, first, last) in enumerate(SEGS, 1):
        for name, v in (("KIND", kind), ("ID", ident), ("FIRST", first), ("LAST", last)):
            w("FPLS%d%s" % (k, name), v)
    w("FPLSEGCNT", len(SEGS))
    w("FPLNAME", "KTRI RNAV 09")
    w("FPLSEQ", 41)
    w("FPLLDSEQ", 41)
    while True:
        for k, v in eng.items():
            w(k, v)
        full = dict(FDENG=1, YDENG=0, APLATARM="", APVERTARM="ALT", APALTCAP=0,
                    APCAPS="", APMSG="", APDISC=0)
        full.update(ap)
        for k, v in full.items():
            w(k, v)
        for k, v in (("PITCH", 3.0 if vs > 0 else 0.0), ("ROLL", 20.0 if scene == "turn" else 0.0),
                     ("IAS", 100.0), ("TAS", 104.0), ("ALT", alt), ("BARO", 29.92),
                     ("HEAD", hdg), ("TRACK", hdg), ("TRACKM", hdg), ("VS", vs), ("ALAT", 0.0),
                     ("GS", 100.0), ("COURSE", 96.0), ("AGL", alt - 1519)):
            w(k, v)
        time.sleep(0.2)


if __name__ == "__main__":
    main(sys.argv[1])
