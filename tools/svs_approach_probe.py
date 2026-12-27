"""Measure how still the SVS holds a runway on short final.

From 50 ft the runway under the nose is about 30 m away: a third of a metre
of error, in where the runway is drawn or in where the camera is put, is
more than half a degree on the glass. This probe flies a straight 3 degree
approach one 30 Hz frame at a time and turns "the runway jitters" into
pixels, by height above the runway.

    python tools/svs_approach_probe.py runway --icao ASE --rwy 15
    python tools/svs_approach_probe.py feed   [--feeds xp-data-50,gdl90-5]
    python tools/svs_approach_probe.py still  --icao ASE --rwy 15 --agl 60 \\
                                              --out frame.png

``runway`` measures the renderer. The poses are exact (no data feed), each
frame is drawn by the real SVS into an offscreen framebuffer, and on a few
screen rows the drawn runway's edges are compared with the same edges
projected in double precision from the NASR thresholds. A perfect renderer
reads 0; half a pixel is the measurement's own grain (``--ss 2`` halves it).
It needs a GL context, terrain tiles and the NASR ``airports.sqlite``.

``feed`` measures the position path, with no GL. Fixes at a feed's rate and
resolution go through pyEfis's PoseSource the way the AI widget hands them
over and are sampled at the frame clock; the number is how far the lowest
runway point on the glass moves between two frames, against the true pose.

``still`` writes one frame with the true runway edges drawn over it.

``--tree`` points at another checkout's root, to run the same approach
against an older build. ``--stamp arrival`` dates fixes as builds before
FIXCOAL1 (2026-12-26) did.

First used for pyEfis #1049. Aspen 15, 1920x1080, exact poses, 50 to 100 ft:
the drawn edge was a median 14 px from true and up to 150 px, and moved
142 px in one frame; after, 0.1 px and never more than 0.7 px. X-Plane's
float32 position at 50 Hz on a 045 runway, same heights: 16 px between
frames before, 0.4 px after.
"""
import argparse
import inspect
import math
import os
import sqlite3
import sys
import time

M = 111139.0
FT = 0.3048
GLIDEPATH = math.tan(math.radians(3.0))
AIM_M = 300.0       # the aim point, past the threshold
BANDS = [(300, 500), (200, 300), (100, 200), (50, 100), (20, 50), (5, 20)]


def _lattice(step_deg):
    return lambda v: round(v / step_deg) * step_deg


def _f32(v):
    import numpy as np
    return float(np.float32(v))


# name: (rate Hz, quantiser for a latitude or longitude, what it stands for)
FEEDS = {
    "ideal-50": (50.0, None, "double precision, 50 Hz"),
    "ideal-10": (10.0, None, "double precision, 10 Hz"),
    "xp-data-50": (50.0, _f32, "X-Plane DATA rows (float32), 50 Hz"),
    "xp-data-20": (20.0, _f32, "X-Plane DATA rows (float32), 20 Hz"),
    "xp-rref-7.6": (7.6, _f32, "X-Plane RREF (float32), 7.6 Hz"),
    "gdl90-5": (5.0, _lattice(180.0 / 2 ** 23), "GDL 90 ownship, 5 Hz"),
    "gdl90-1": (1.0, _lattice(180.0 / 2 ** 23), "GDL 90 ownship, 1 Hz"),
    "nmea4-5": (5.0, _lattice(1e-4 / 60), "NMEA ddmm.mmmm, 5 Hz"),
}


def _args():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("mode", choices=("runway", "feed", "still"))
    ap.add_argument("--tree", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), ".."))
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--gs-kt", type=float, default=65.0)
    ap.add_argument("--agl-top", type=float, default=450.0)
    g = ap.add_argument_group("runway and still")
    g.add_argument("--tiles", default=os.environ.get("SVS_TILE_PATH", ""))
    g.add_argument("--nasr", default="nasr/airports.sqlite")
    g.add_argument("--icao", default="ASE", help="as NASR has it (ASE, GPM)")
    g.add_argument("--rwy", default="15", help="the landing end")
    g.add_argument("--ss", type=int, default=1, help="supersample factor")
    g.add_argument("--agl", type=float, default=60.0, help="still: height, ft")
    g.add_argument("--out", default="", help="still: the PNG to write")
    g.add_argument("--csv", default="", help="runway: per-frame errors")
    g.add_argument("--save", default="", metavar="DIR",
                   help="runway: write a frame, true edges in magenta, at "
                        "300, 200, 100, 60 and 30 ft")
    g = ap.add_argument_group("feed")
    g.add_argument("--feeds", default=",".join(FEEDS))
    g.add_argument("--bearings", default="2,45,87",
                   help="runway true bearings to fly")
    g.add_argument("--stamp", choices=("tick", "arrival"), default="tick",
                   help="an older tree: when a fix is dated (default: at "
                        "the frame tick, as since FIXCOAL1)")
    g.add_argument("--wander-m", type=float, default=1.0,
                   help="hand-flown sideways wander, metres each side")
    g.add_argument("--wander-s", type=float, default=8.0)
    return ap.parse_args()


def _use_tree(tree):
    tree = os.path.abspath(tree)
    sys.path[:0] = [os.path.join(tree, "src"), os.path.join(tree, "tests")]
    import mock_db.client
    import mock_db.scheduler
    sys.modules["pyavtools.fix.client"] = mock_db.client
    sys.modules["pyavtools.scheduler"] = mock_db.scheduler


# ---------------------------------------------------------------------------
# feed: the position path
# ---------------------------------------------------------------------------

def _feed_run(feed, brg_deg, a, w, h):
    """One approach. Rows of (agl ft, frame-to-frame jump px, error px) for
    the lowest runway point on the glass."""
    import numpy as np
    from pyefis.instruments.ai.pose import PoseSource
    from pyefis.instruments.ai.camera import view_projection

    rate, quant, _ = FEEDS[feed]
    rng = np.random.default_rng(1)
    ppd, ppd_h = h / 50.0, h / 30.0
    lat0, lon0, elev_ft = 32.70, -97.05, 580.0
    c0 = math.cos(math.radians(lat0))
    br = math.radians(brg_deg)
    un, ue = math.cos(br), math.sin(br)

    def ll(along, across):
        return (lat0 + (along * un - across * ue) / M,
                lon0 + (along * ue + across * un) / (M * c0))

    pts = np.array([ll(s, x) for s in np.arange(0.0, 1800.0, 10.0)
                    for x in (-15.0, 0.0, 15.0)])
    gs = a.gs_kt * 0.514444
    s0 = AIM_M - a.agl_top * FT / GLIDEPATH
    t_end = (a.agl_top * FT - 1.5) / (gs * GLIDEPATH)

    def truth(t):
        x = a.wander_m * math.sin(2 * math.pi * t / a.wander_s)
        vx = (a.wander_m * 2 * math.pi / a.wander_s
              * math.cos(2 * math.pi * t / a.wander_s))
        s = s0 + gs * t
        lat, lon = ll(s, x)
        return (lat, lon, elev_ft + (AIM_M - s) * GLIDEPATH / FT,
                (brg_deg + math.degrees(math.atan2(vx, gs))) % 360.0,
                math.hypot(gs, vx) / 0.514444)

    clock = [0.0]
    pose = PoseSource(time_fn=lambda: clock[0])
    carries_time = "at" in inspect.signature(pose.set_position).parameters

    fixes, t = [], rng.uniform(0, 1.0 / rate)
    while t < t_end:                # sampled at t, on the bus 2-4 ms later
        fixes.append((t + rng.uniform(0.002, 0.004), t))
        t += 1.0 / rate
    state = {"raw": None, "lat": None, "lon": None}

    def deliver(arrived, sampled):
        """One fix reaches AI._positionValueChanged: LAT, then LONG, each
        only if its value changed."""
        la, lo, _alt, trk, g = truth(sampled)
        if quant:
            la, lo = quant(la), quant(lo)
        pose.set_dynamics(gs_kt=g, track_deg=trk)
        raw = state["raw"]
        if carries_time:
            # the raw pair, dated by its arrival
            if raw is None or la != raw[0]:
                pose.set_position(la, lo if raw is None else raw[1],
                                  at=arrived)
            if raw is not None and lo != raw[1]:
                pose.set_position(la, lo, at=arrived)
        else:
            # each new value paired with the other's last SAMPLE
            if raw is None:
                state["lat"], state["lon"] = la, lo
                pose.set_position(la, lo)
            else:
                if la != raw[0]:
                    state["lat"] = la
                    pose.set_position(la, state["lon"])
                if lo != raw[1]:
                    state["lon"] = lo
                    pose.set_position(state["lat"], lo)
        state["raw"] = (la, lo)

    def screen(cam_lat, cam_lon, alt_ft):
        cc = math.cos(math.radians(cam_lat))
        e = (pts[:, 1] - cam_lon) * M * cc
        n = (pts[:, 0] - cam_lat) * M
        vp = view_projection(0.0, 0.0, alt_ft * FT, brg_deg, 0.0, 0.0,
                             ppd, w, h, pixels_per_deg_h=ppd_h)
        clip = vp @ np.stack([e, n, np.full_like(e, elev_ft * FT),
                              np.ones_like(e)])
        ok = clip[3] > 2.0
        den = np.where(ok, clip[3], 1.0)
        return (np.where(ok, clip[0] / den * w / 2, np.nan),
                np.where(ok, clip[1] / den * h / 2, np.nan))

    rows, fi, t, prev = [], 0, 0.5, None
    while t < t_end:
        if carries_time or a.stamp == "tick":
            # FIXCOAL1: the frame tick delivers the latest of each key
            clock[0] = t
            latest = None
            while fi < len(fixes) and fixes[fi][0] <= t:
                latest = fixes[fi]
                fi += 1
            if latest is not None:
                deliver(*latest)
        else:
            while fi < len(fixes) and fixes[fi][0] <= t:
                clock[0] = fixes[fi][0]
                deliver(*fixes[fi])
                fi += 1
            clock[0] = t
        s = pose.sample()
        if s is not None:
            state["lat"], state["lon"] = s[0], s[1]
            tla, tlo, talt, _trk, _g = truth(t)
            xr, _ = screen(s[0], s[1], talt)
            xt, yt = screen(tla, tlo, talt)
            vis = (np.abs(xt) < w / 2) & (np.abs(yt) < h / 2)
            err = np.where(vis, xr - xt, np.nan)
            if prev is not None:
                d = np.abs(err - prev)
                both = np.isfinite(d)
                if both.any():
                    low = np.nanargmin(np.where(both, yt, np.nan))
                    rows.append((talt - elev_ft, d[low], abs(err[low])))
            prev = err
        t += 0.033
    return np.array(rows), carries_time


def _feed(a):
    import numpy as np
    w, h = (int(v) for v in a.size.split("x"))
    lines, carries = [], None
    for feed in a.feeds.split(","):
        for brg in (float(b) for b in a.bearings.split(",")):
            rows, carries = _feed_run(feed, brg, a, w, h)
            cells = []
            for lo, hi in BANDS:
                r = rows[(rows[:, 0] >= lo) & (rows[:, 0] < hi)]
                cells.append("-" if not len(r) else "%.1f (%.0f)" % (
                    np.percentile(r[:, 1], 95), r[:, 1].max()))
            lines.append("%-12s %3.0f " % (feed, brg) + "".join(
                "%13s" % c for c in cells))
    print("%dx%d, %.1f px per degree across, %g kt, wander +/-%g m over %g s"
          % (w, h, h / 30.0, a.gs_kt, a.wander_m, a.wander_s))
    print("this tree " + ("closes on each fix and dates it by its arrival"
                          if carries else
                          "jumps to each fix, dated at %s" % a.stamp))
    print("the lowest runway point on the glass: frame-to-frame jump, px, "
          "95th percentile (max)")
    print("%-12s brg " % "feed" + "".join(
        "%13s" % ("%d-%d ft" % b) for b in BANDS))
    print("\n".join(lines))


# ---------------------------------------------------------------------------
# runway, still: the renderer
# ---------------------------------------------------------------------------

def _render_modes(a):
    if not a.tiles:
        sys.exit("no terrain tiles: pass --tiles or set SVS_TILE_PATH")
    import numpy as np
    from OpenGL import GL as gl
    from PyQt6.QtCore import QSize
    from PyQt6.QtGui import (QImage, QOffscreenSurface, QOpenGLContext,
                             QPainter, QSurfaceFormat)
    from PyQt6.QtOpenGL import (QOpenGLFramebufferObject,
                                QOpenGLFramebufferObjectFormat,
                                QOpenGLPaintDevice)
    from PyQt6.QtWidgets import QApplication
    from pyefis.instruments.ai.svs import SVSRenderer
    from pyefis.instruments.ai.camera import view_projection, EARTH_CURVATURE

    w0, h0 = (int(v) for v in a.size.split("x"))
    S = a.ss
    w, h = w0 * S, h0 * S
    app = QApplication(sys.argv[:1])   # noqa: F841 -- must outlive the context
    fmt = QSurfaceFormat()
    fmt.setDepthBufferSize(24)
    surf = QOffscreenSurface()
    surf.setFormat(fmt)
    surf.create()
    ctx = QOpenGLContext()
    ctx.setFormat(fmt)
    if not (ctx.create() and ctx.makeCurrent(surf)):
        sys.exit("no GL context")
    ff = QOpenGLFramebufferObjectFormat()
    ff.setAttachment(QOpenGLFramebufferObject.Attachment.CombinedDepthStencil)
    fbo = QOpenGLFramebufferObject(QSize(w, h), ff)
    print("GL: %s | %s" % (gl.glGetString(gl.GL_RENDERER).decode(),
                           gl.glGetString(gl.GL_VERSION).decode()))

    row = sqlite3.connect(a.nasr).execute(
        "select lat, lon from airports where icao=?", (a.icao,)).fetchone()
    if row is None:
        sys.exit("no airport %s in %s" % (a.icao, a.nasr))
    # Plain ground, no PAPI, no airport flag: nothing but runway is grey
    # or white, so a row's runway is its run of neutral pixels.
    svs = SVSRenderer({"enabled": True, "tile_path": a.tiles, "range_nm": 30,
                       "nasr_db_path": a.nasr, "terrain_grid": 0.0,
                       "terrain_texture": 0.0, "papi": False})
    svs.auto_range = False
    svs._collect_airport_flags = lambda *args, **kw: None
    ppd, ppd_h = h / 50.0, h / 30.0

    rwy = None
    for label, _la, _lo, _el, runways in svs._airports_in_range(*row):
        if label not in (a.icao, a.icao[1:]):
            continue
        for r in runways:
            if a.rwy in ((r["thr1_designator"] or "").strip(),
                         (r["thr2_designator"] or "").strip()):
                rwy = r
    if rwy is None:
        sys.exit("no runway %s at %s" % (a.rwy, a.icao))
    ends = [(rwy["thr%d_lat" % i], rwy["thr%d_lon" % i],
             rwy["thr%d_elev_ft" % i]) for i in (1, 2)]
    if (rwy["thr1_designator"] or "").strip() != a.rwy:
        ends.reverse()
    near, far = ends
    cmid = math.cos(math.radians(0.5 * (near[0] + far[0])))
    dn, de = (far[0] - near[0]) * M, (far[1] - near[1]) * M * cmid
    length = math.hypot(dn, de)
    un, ue = dn / length, de / length
    brg = math.degrees(math.atan2(ue, un)) % 360.0
    width_m = rwy["width_ft"] * FT
    print("%s runway %s: true bearing %.2f, %.0f m by %.1f m"
          % (a.icao, a.rwy, brg, length, width_m))

    def on_centreline(along_m):
        return (near[0] + along_m * un / M, near[1] + along_m * ue / (M * cmid))

    aim_elev = near[2] + AIM_M / length * (far[2] - near[2])

    def render(lat, lon, alt):
        fbo.bind()
        gl.glViewport(0, 0, w, h)
        gl.glClearColor(0.25, 0.45, 0.85, 1.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        dev = QOpenGLPaintDevice(w, h)   # must outlive the painter
        p = QPainter(dev)
        svs.draw(p, w, h, lat, lon, alt, 0.0, 0.0, brg, ppd)
        p.end()
        fbo.release()
        # An airports rebuild finishes within a real frame or two; the
        # probe draws far faster than 30 Hz, so wait for it.
        for st in list(svs._async_state.values()):
            wk = st.get("worker")
            if wk is not None and wk.is_alive():
                wk.join(2.0)

    def grab():
        img = fbo.toImage().convertToFormat(QImage.Format.Format_RGB888)
        bits = img.constBits()
        bits.setsize(img.sizeInBytes())
        rows = np.frombuffer(bits, np.uint8).reshape(h, img.bytesPerLine())
        return rows[:, :w * 3].reshape(h, w, 3).copy()   # img dies here

    def write(px, path):
        px = np.ascontiguousarray(px.astype(np.uint8))
        QImage(px.data, px.shape[1], px.shape[0], px.shape[1] * 3,
               QImage.Format.Format_RGB888).save(path)

    # The runway's edges and centreline, every 25 cm, in double precision.
    along = np.arange(0.0, length + 0.25, 0.25)
    lines = {}
    for name, x in (("L", -width_m / 2), ("R", width_m / 2), ("C", 0.0)):
        lines[name] = (near[0] + (along * un - x * ue) / M,
                       near[1] + (along * ue + x * un) / (M * cmid),
                       near[2] + along / length * (far[2] - near[2]))

    def true_edges(lat, lon, alt):
        """Each line as screen (x, y from the top), through the camera the
        renderer uses."""
        lc = math.cos(math.radians(lat))
        vp = view_projection(0.0, 0.0, alt * FT, brg, 0.0, 0.0, ppd, w, h,
                             pixels_per_deg_h=ppd_h)
        out = {}
        for name, (la, lo, el) in lines.items():
            e, n = (lo - lon) * M * lc, (la - lat) * M
            u = el * FT - EARTH_CURVATURE * (e * e + n * n)
            clip = vp @ np.stack([e, n, u, np.ones_like(e)])
            ok = clip[3] > 2.0
            out[name] = ((clip[0][ok] / clip[3][ok] + 1.0) * w / 2.0,
                         h - (clip[1][ok] / clip[3][ok] + 1.0) * h / 2.0)
        return out

    def x_at(curve, y):
        xs, ys = curve
        if len(ys) < 2:
            return None
        order = np.argsort(ys)
        ys, xs = ys[order], xs[order]
        if y < ys[0] or y > ys[-1]:
            return None
        return float(np.interp(y, ys, xs))

    def measure(img, true, r):
        """Drawn minus true, left and right edge, on pixel row r."""
        xl, xr, xc = (x_at(true[k], r + 0.5) for k in ("L", "R", "C"))
        if xl is None or xr is None or xc is None:
            return None
        line = img[r].astype(np.int16)
        neutral = ((np.abs(line[:, 0] - line[:, 1]) < 14)
                   & (np.abs(line[:, 1] - line[:, 2]) < 14))
        c = int(round(0.5 * (xl + xr) - 0.5))
        if not (0 <= c < w) or not neutral[c]:
            # The true centre is not on runway at all: off by over half
            # its width. Look for the run nearest to it instead.
            idx = np.flatnonzero(neutral)
            if not len(idx):
                return None
            c = int(idx[np.argmin(np.abs(idx - c))])
        lo = hi = c
        while lo > 0 and neutral[lo - 1]:
            lo -= 1
        while hi < w - 1 and neutral[hi + 1]:
            hi += 1
        if lo == 0 or hi == w - 1:
            return None             # the edge is off the glass
        return (lo - xl) / S, (hi + 1 - xr) / S

    def overlay(img, true):
        for name in ("L", "R"):
            xs, ys = true[name]
            xi, yi = np.round(xs).astype(int), np.round(ys).astype(int)
            ok = (xi >= 0) & (xi < w) & (yi >= 0) & (yi < h)
            img[yi[ok], xi[ok]] = (255, 0, 255)
        return img

    def pose_at(agl_ft):
        lat, lon = on_centreline(AIM_M - agl_ft * FT / GLIDEPATH)
        return lat, lon, aim_elev + agl_ft

    start = pose_at(a.agl_top if a.mode == "runway" else a.agl)
    for _ in range(40):                 # the airports list arrives async
        render(*start)
        if svs._keyed_state.get("runway_polygons", (0, 0, None))[2] is not None:
            break
        time.sleep(0.05)
    render(*start)

    if a.mode == "still":
        out = a.out or "svs_approach.png"
        write(overlay(grab(), true_edges(*start)), out)
        print("wrote", out)
        return

    rows_px = [int(f * h) for f in (0.53, 0.56, 0.60, 0.66, 0.74, 0.84, 0.94)]
    step = a.gs_kt * 0.514444 / 30.0
    s0 = AIM_M - a.agl_top * FT / GLIDEPATH
    n_frames = int((AIM_M - 6.0 * FT / GLIDEPATH - s0) / step)
    g = svs._gl_renderer
    recs, last_buf = [], None
    shots = [300, 200, 100, 60, 30] if a.save else []
    t0 = time.time()
    for i in range(n_frames):
        s = s0 + i * step
        agl = (AIM_M - s) * GLIDEPATH / FT
        lat, lon = on_centreline(s)
        render(lat, lon, aim_elev + agl)
        st = g._layer_buffers.get("runway_poly")
        buf = (id(st["ref"]()) if st and st["ref"] is not None else None,
               st["frame"] if st else None)
        uploaded, last_buf = buf != last_buf, buf
        img = grab()
        true = true_edges(lat, lon, aim_elev + agl)
        recs.append((i, agl, uploaded, [measure(img, true, r) for r in rows_px]))
        if shots and agl <= shots[0]:
            os.makedirs(a.save, exist_ok=True)
            write(overlay(img, true),
                  os.path.join(a.save, "%03dft.png" % shots.pop(0)))
    print("%d frames in %.0f s" % (n_frames, time.time() - t0))

    print("runway edge, drawn against true, in pixels at %dx%d"
          % (w0, h0))
    print("  %-9s %6s   %-22s %-22s %s" % (
        "AGL ft", "rows", "off true: p50/p95/max",
        "frame to frame: p95/max", "re-uploads"))
    for lo, hi in BANDS:
        errs, jumps, ups, prev = [], [], 0, None
        for _i, agl, uploaded, m in recs:
            if not lo <= agl < hi:
                prev = None
                continue
            ups += bool(uploaded)
            for k, v in enumerate(m):
                if v is None:
                    continue
                errs += [abs(v[0]), abs(v[1])]
                if prev is not None and prev[k] is not None:
                    jumps += [abs(v[0] - prev[k][0]), abs(v[1] - prev[k][1])]
            prev = m
        if not errs:
            continue
        e = np.array(errs)
        j = np.array(jumps) if jumps else np.zeros(1)
        print("  %3d-%-5d %6d   %5.1f /%5.1f /%6.1f     %5.1f /%6.1f %14d" % (
            lo, hi, len(e) // 2, np.percentile(e, 50), np.percentile(e, 95),
            e.max(), np.percentile(j, 95), j.max(), ups))
    if a.csv:
        with open(a.csv, "w") as f:
            f.write("frame,agl_ft,uploaded," + ",".join(
                "L%d,R%d" % (r // S, r // S) for r in rows_px) + "\n")
            for i, agl, uploaded, m in recs:
                f.write("%d,%.2f,%d," % (i, agl, uploaded) + ",".join(
                    "," if v is None else "%.2f,%.2f" % v for v in m) + "\n")
        print("wrote", a.csv)


def main():
    a = _args()
    _use_tree(a.tree)
    if a.mode == "feed":
        _feed(a)
    else:
        _render_modes(a)


if __name__ == "__main__":
    main()
