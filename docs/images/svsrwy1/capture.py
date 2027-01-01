"""SVSRWY1 evidence: Aspen 15 drawn by the real SVS into an offscreen
framebuffer, and the terrain pass timed, for whichever pyEfis tree is on
PYTHONPATH. Run it once per tree (dev, the branch); see README.md.

    python capture.py --out DIR --tag dev --tiles T --nasr N [--frames 300]
"""
import argparse
import math
import os
import sqlite3
import statistics
import sys
import time

M, FT = 111139.0, 0.3048
POSES = {
    # 1 NM final runway 15 on a 3 degree path; on runway 15 a quarter of the
    # way along, the camera 5 ft over the drawn runway.
    "final_1nm": dict(along_m=-1852.0, agl_ft=1852.0 * math.tan(
        math.radians(3.0)) / FT, pitch=-3.0),
    "on_runway_25pct": dict(along_frac=0.25, agl_ft=5.0, pitch=0.0),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--tiles", required=True)
    ap.add_argument("--nasr", required=True)
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--frames", type=int, default=300)
    a = ap.parse_args()

    import numpy as np  # noqa: F401
    from OpenGL import GL as gl
    from PyQt6.QtCore import QSize
    from PyQt6.QtGui import (QOffscreenSurface, QOpenGLContext, QPainter,
                             QSurfaceFormat)
    from PyQt6.QtOpenGL import (QOpenGLFramebufferObject,
                                QOpenGLFramebufferObjectFormat,
                                QOpenGLPaintDevice)
    from PyQt6.QtWidgets import QApplication
    import pyefis
    from pyefis.instruments.ai.svs import SVSRenderer
    from pyefis.instruments.ai import svs_gl

    w, h = (int(v) for v in a.size.split("x"))
    app = QApplication(sys.argv[:1])   # noqa: F841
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
    print("%s: %s | %s | %s" % (a.tag, os.path.dirname(pyefis.__file__),
                                gl.glGetString(gl.GL_RENDERER).decode(),
                                gl.glGetString(gl.GL_VERSION).decode()))

    lat0, lon0 = sqlite3.connect(a.nasr).execute(
        "select lat, lon from airports where icao in ('ASE','KASE')"
    ).fetchone()
    svs = SVSRenderer({"enabled": True, "tile_path": a.tiles,
                       "range_nm": 30, "nasr_db_path": a.nasr})
    svs.auto_range = False
    rwy = None
    for label, _la, _lo, _el, runways in svs._airports_in_range(lat0, lon0):
        if label in ("ASE", "KASE"):
            rwy = [r for r in runways if r["thr1_designator"] == "15"][0]
    near = (rwy["thr1_lat"], rwy["thr1_lon"], rwy["thr1_elev_ft"])
    far = (rwy["thr2_lat"], rwy["thr2_lon"], rwy["thr2_elev_ft"])
    cmid = math.cos(math.radians(0.5 * (near[0] + far[0])))
    dn, de = (far[0] - near[0]) * M, (far[1] - near[1]) * M * cmid
    length = math.hypot(dn, de)
    brg = math.degrees(math.atan2(de, dn)) % 360.0
    ppd = h / 50.0

    # Time the patch build (the heightmap texture's CPU half) directly.
    stub = svs_gl.SVSGLRenderer.__new__(svs_gl.SVSGLRenderer)
    stub._parent = svs
    o = svs_gl.SVSGLRenderer._patch_origin_for(near[0], near[1])
    stub._build_patch(*o)            # warm the tile cache
    t = []
    for _ in range(5):
        t0 = time.perf_counter()
        stub._build_patch(*o)
        t.append((time.perf_counter() - t0) * 1e3)
    print("%s patch build: median %.1f ms (5 runs, tiles cached)"
          % (a.tag, statistics.median(t)))

    for name, p in POSES.items():
        along = p.get("along_m", p.get("along_frac", 0.0) * length)
        lat = near[0] + along * dn / length / M
        lon = near[1] + along * de / length / (M * cmid)
        f = max(0.0, min(1.0, along / length))
        alt = near[2] + f * (far[2] - near[2]) + p["agl_ft"]

        def frame():
            fbo.bind()
            gl.glViewport(0, 0, w, h)
            gl.glClearColor(0.25, 0.45, 0.85, 1.0)
            gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
            dev = QOpenGLPaintDevice(w, h)
            painter = QPainter(dev)
            svs.draw(painter, w, h, lat, lon, alt, p["pitch"], 0.0, brg, ppd)
            painter.end()
            fbo.release()

        for _ in range(20):           # let the async collectors land
            frame()
            for st in list(svs._async_state.values()):
                wk = st.get("worker")
                if wk is not None and wk.is_alive():
                    wk.join(2.0)
        gl.glFinish()
        times = []
        for _ in range(a.frames):
            t0 = time.perf_counter()
            frame()
            gl.glFinish()
            times.append((time.perf_counter() - t0) * 1e3)
        times.sort()
        print("%s %s: alt %.1f ft, hdg %.2f; frame (draw + glFinish) "
              "median %.2f ms, p95 %.2f ms over %d" % (
                  a.tag, name, alt, brg, statistics.median(times),
                  times[int(0.95 * len(times))], len(times)))
        fbo.toImage().save(os.path.join(a.out, "%s_%s.png" % (name, a.tag)))

        # The terrain pass alone, GPU time from a GL_TIME_ELAPSED query:
        # overlays off, so what is left is the sky and the clipmap.
        # (A GLES context without the timer-query extension has no
        # GL_TIME_ELAPSED: then the wall time with glFinish instead.)
        g = svs._gl_renderer
        saved = g._render_overlays
        g._render_overlays = lambda *args, **kw: None
        gpu, kind = [], "GPU"
        try:
            q = gl.glGenQueries(1)
            q = int(q if not hasattr(q, "__len__") else q[0])
            for _ in range(a.frames):
                gl.glBeginQuery(gl.GL_TIME_ELAPSED, q)
                frame()
                gl.glEndQuery(gl.GL_TIME_ELAPSED)
                gpu.append(gl.glGetQueryObjectui64v(
                    q, gl.GL_QUERY_RESULT) / 1e6)
        except Exception as e:
            print("%s: no timer query (%s)" % (a.tag, type(e).__name__))
            gpu, kind = [], "wall"
            for _ in range(a.frames):
                t0 = time.perf_counter()
                frame()
                gl.glFinish()
                gpu.append((time.perf_counter() - t0) * 1e3)
        g._render_overlays = saved
        gpu.sort()
        print("%s %s: terrain pass %s median %.3f ms, p95 %.3f ms over %d"
              % (a.tag, name, kind, statistics.median(gpu),
                 gpu[int(0.95 * len(gpu))], len(gpu)))


if __name__ == "__main__":
    main()
