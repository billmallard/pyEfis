"""CERT12d SVS margin (AER-7495) flight feed: CERT20b's soak_feed.py, plus TALT,
plus a low approach. Written to fix-gateway over netfix, so the SVS has a valid
position and height. Bench tool; run it only where nothing else writes these
keys (the Pi 5 bench with no position or attitude source enabled).

The SVS needs TALT since SVSALT1 (no fallback to ALT), so a feed without it
leaves the AI at SVS UNAVAIL. That is why the #765 margin run had no SVS.

  svs_feed.py --mode orbit    --until <unix-s> [--alt FT]
  svs_feed.py --mode approach --until <unix-s>

orbit:    CERT20b's 3 NM left orbit about KSBA at 120 kt, at --alt (default
          1000 ft) as ALT and TALT.
approach: KSBA RWY 07 (threshold 34.427499 -119.854642, 089 true, 11 ft,
          navdata airports.sqlite). Starts 6 NM out on the extended centreline,
          descends a 3 deg path at 90 kt to 50 ft over the threshold, then
          holds 200 ft over the runway and on east over Goleta for 3 NM.
          About 6 min. #74's conditions: under 500 ft AGL near a populated
          airport for the last 1.6 NM of the final and the whole low pass.

ROLL and PITCH at 25 Hz, the rest at 5 Hz. HEAD and TRACK are magnetic
(true minus 14 deg east variation; the gateway's MAGVAR is -14, west-positive).
"""
import argparse
import math
import socket
import time

NM_DEG = 1.0 / 60.0
THR_LAT, THR_LON, THR_ELEV, CRS_TRUE, VAR_E = 34.427499, -119.854642, 11.0, 89.0, 14.0


def orbit(t, alt):
    radius_nm, gs = 3.0, 120.0
    omega = gs / (2 * math.pi * radius_nm) * 2 * math.pi / 3600.0
    ang = omega * t
    lat = 34.4275 + radius_nm * NM_DEG * math.sin(ang)
    lon = -119.8546 + radius_nm * NM_DEG * math.cos(ang) / math.cos(math.radians(34.4275))
    trk = math.degrees(-ang) % 360.0
    roll = 15.0 * math.sin(2 * math.pi * t / 7.0)
    pitch = 4.0 * math.sin(2 * math.pi * t / 11.0)
    return lat, lon, alt, trk, gs, 0.0, roll, pitch


def approach(t):
    gs = 90.0
    d_nm = 6.0 - gs * t / 3600.0             # distance to the threshold (neg = past it)
    if d_nm > 0:
        alt = THR_ELEV + 50.0 + d_nm * 6076.1 * math.tan(math.radians(3.0))
        vs = -gs * 101.27 * math.tan(math.radians(3.0))
        pitch = -1.0
    else:
        alt, vs, pitch = THR_ELEV + 200.0, 0.0, 2.0
    along = -d_nm                              # NM east of the threshold
    lat = THR_LAT + along * NM_DEG * math.cos(math.radians(CRS_TRUE))
    lon = THR_LON + along * NM_DEG * math.sin(math.radians(CRS_TRUE)) / math.cos(math.radians(THR_LAT))
    roll = 3.0 * math.sin(2 * math.pi * t / 7.0)
    pitch += 1.0 * math.sin(2 * math.pi * t / 11.0)
    return lat, lon, alt, CRS_TRUE, gs, vs, roll, pitch


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("orbit", "approach"), default="orbit")
    ap.add_argument("--until", type=float, required=True)
    ap.add_argument("--alt", type=float, default=1000.0)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=3490)
    a = ap.parse_args()

    s = socket.create_connection((a.host, a.port), timeout=5)
    s.setblocking(False)
    t_start = time.monotonic()
    n = 0
    while time.time() < a.until:
        t = time.monotonic() - t_start
        if a.mode == "orbit":
            lat, lon, alt, trk, gs, vs, roll, pitch = orbit(t, a.alt)
        else:
            lat, lon, alt, trk, gs, vs, roll, pitch = approach(t)
            if t > 6.0 * 3600.0 / gs + 120.0:
                break
        lines = ["ROLL;%.4f\n" % roll, "PITCH;%.4f\n" % pitch]
        if n % 5 == 0:
            mag = (trk - VAR_E) % 360.0
            lines += ["LAT;%.7f\n" % lat, "LONG;%.7f\n" % lon, "ALT;%.1f\n" % alt,
                      "TALT;%.1f\n" % alt, "HEAD;%.2f\n" % mag, "TRACK;%.2f\n" % mag,
                      "GS;%.1f\n" % gs, "IAS;%.1f\n" % (gs - 10.0), "TAS;%.1f\n" % gs,
                      "VS;%.0f\n" % vs]
        s.sendall("".join(lines).encode())
        try:
            while s.recv(4096):
                pass
        except (BlockingIOError, InterruptedError):
            pass
        n += 1
        time.sleep(0.04)


if __name__ == "__main__":
    main()
