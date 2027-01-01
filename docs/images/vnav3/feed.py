"""Feed a private fix-gateway (netfix, 127.0.0.1:3710) one moment of an RNAV
approach's final segment for VNAV3's bench sheet: the engine's vertical keys
(FPLAPRLVL, FPLAPR, FPLVMODE, FPLVFLGC) and GSI/GSV as compute's
GPSSRC/NAVSRC selects would route FPLGSI/FPLGSV with the internal plan
selected. No engine runs: the values are set, as VNAV3's issue allows for LPV
until VNAV2c lands. Usage: feed.py SCENE; refreshes at 5 Hz until killed."""
import socket, sys, time

PORT = 3710
ROUTE = [("ZUNAK", "IF", 0.0, "", ""), ("VEXOX", "TF", 0.0, "", ""),
         ("RW09", "TF", 0.0, "", "")]
SEGS = [(4, "R09", 1, 3)]
# scene: FPLAPR, FPLPHASE, FPLAPRLVL, FPLVMODE, FPLVFLGC, GSI, GSV
SCENES = {
    "lpv_armed":      (1, "TERM", "LPV", "GP", 0, 0.9, 1.0),
    "lpv":            (2, "LNAV", "LPV", "GP", 0, 0.25, 1.0),
    "lnav_vnav":      (2, "LNAV", "LNAV/VNAV", "GP", 0, -0.3, 1.0),
    "lnav_plus_v":    (2, "LNAV", "LNAV+V", "GP", 0, 0.1, 1.0),
    "lpv_flagged":    (2, "LNAV", "LPV", "GP", 4, 0.0, 0.0),
    "lnav_no_vert":   (2, "LNAV", "LNAV", "", 0, 0.0, 0.0),
}


def main(scene):
    apr, phase, level, vmode, vflgc, gsi, gsv = SCENES[scene]
    s = socket.create_connection(("127.0.0.1", PORT), timeout=3)

    def w(key, value):
        if isinstance(value, bool):
            value = int(value)
        s.sendall(("%s;%s\n" % (key, value)).encode())

    for n, (ident, pt, crs, a, turn) in enumerate(ROUTE, 1):
        for name, v in (("ID", ident), ("PT", pt), ("CRS", crs), ("ALT", a),
                        ("TURN", turn), ("SGI", 1)):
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
        eng = dict(FPLSTATE=1, FPLACTLEG=3, FPLSUSPMAP=0, FPLTURN="", FPLAPR=apr,
                   WPNAME="RW09", WPFROM="VEXOX", FPLPHASE=phase, FPLAPRLVL=level,
                   FPLVMODE=vmode, FPLVFLGC=vflgc, FPLINTEG=1,
                   NAVSRC=2, GPSSRC=0, GSI=gsi, GSV=gsv, CDI=0.1, CDIV=1,
                   COURSE=96.0, GPSCRS=96.0, TOFROM=1, WPDIS=3.2)
        for k, v in eng.items():
            w(k, v)
        ap = dict(APENG=1, FDENG=1, YDENG=0, APLAT="GPS", APVERT="VS", VSSEL=-500,
                  ALTSEL=2120, APLATARM="", APVERTARM="ALT", APALTCAP=0,
                  APCAPS="", APMSG="", APDISC=0)
        for k, v in ap.items():
            w(k, v)
        for k, v in (("PITCH", 0.0), ("ROLL", 0.0), ("IAS", 100.0), ("TAS", 104.0),
                     ("ALT", 2600), ("BARO", 29.92), ("HEAD", 96), ("TRACK", 96),
                     ("TRACKM", 96), ("VS", -500), ("ALAT", 0.0), ("GS", 100.0),
                     ("AGL", 1080)):
            w(k, v)
        time.sleep(0.2)


if __name__ == "__main__":
    main(sys.argv[1])
