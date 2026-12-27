"""Measure what the SVS terrain repaints when the aircraft moves.

The clipmap terrain is a stack of square rings fixed to the ground. A ring
re-centres ("snaps") each time the aircraft crosses one of its cell
boundaries. That is meant to be invisible. This probe renders the terrain into
an offscreen framebuffer at exact poses and counts the pixels that change, so
a pop is a number and not an impression from the glass.

    python tools/svs_snap_probe.py snaps  [--tree PATH]
    python tools/svs_snap_probe.py fly    [--tree PATH]
    python tools/svs_snap_probe.py still  [--tree PATH] --out frame.png

``snaps`` moves the aircraft 2 cm across a ring boundary, east and then
north, once per level. Two centimetres of flight changes nothing a pilot can
see, so every pixel that differs is the snap. The first line is the same move
with no snap in it: the floor to read the others against.

``fly`` flies a straight line one 30 Hz frame at a time and reports the
frame-to-frame change for frames with and without a snap in them. They should
be the same.

``--tree`` points at another checkout's root, to run the same poses against
an older build (the probe finds out which frame that build snaps in).

It needs a GL context and terrain tiles (``--tiles``, or SVS_TILE_PATH), and
nothing else: no fix-gateway, no window, no screen. On a bench box run it
with DISPLAY set; it opens no visible window and leaves pyEfis alone.

First used for pyEfis #637: before the fix a snap changed 1.3 to 3.4% of an
832x800 frame, after it 0.000 to 0.010%.
"""

import argparse
import math
import os
import sys

M_PER_DEG = 111139.0


def _args():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("mode", choices=("snaps", "fly", "still"))
    ap.add_argument("--tree", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), ".."))
    ap.add_argument("--tiles", default=os.environ.get("SVS_TILE_PATH", ""))
    ap.add_argument("--lat", type=float, default=35.9045)
    ap.add_argument("--lon", type=float, default=-82.3454)
    ap.add_argument("--alt", type=float, default=7940.0, help="feet MSL")
    ap.add_argument("--heading", type=float, default=92.0)
    ap.add_argument("--size", default="832x800")
    ap.add_argument("--msaa", type=int, default=0)
    ap.add_argument("--frames", type=int, default=400)
    ap.add_argument("--gs", type=float, default=97.0, help="m/s, fly mode")
    ap.add_argument("--plain", action="store_true",
                    help="ground texture and grid off: geometry and light only")
    ap.add_argument("--out", default="")
    ap.add_argument("--save", default="", metavar="DIR",
                    help="snaps mode: write each snap's before frame and its "
                         "difference image (x8) here")
    return ap.parse_args()


def main():
    a = _args()
    if not a.tiles:
        sys.exit("no terrain tiles: pass --tiles or set SVS_TILE_PATH")
    tree = os.path.abspath(a.tree)
    sys.path[:0] = [os.path.join(tree, "src"), os.path.join(tree, "tests")]
    import mock_db.client
    import mock_db.scheduler
    sys.modules["pyavtools.fix.client"] = mock_db.client
    sys.modules["pyavtools.scheduler"] = mock_db.scheduler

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

    w, h = (int(v) for v in a.size.split("x"))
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
    ff.setSamples(a.msaa)
    fbo = QOpenGLFramebufferObject(QSize(w, h), ff)
    print("GL: %s | %s" % (gl.glGetString(gl.GL_RENDERER).decode(),
                           gl.glGetString(gl.GL_VERSION).decode()))

    cfg = {"enabled": True, "tile_path": a.tiles, "range_nm": 30}
    if a.plain:
        cfg.update(terrain_grid=0.0, terrain_texture=0.0)
    svs = SVSRenderer(cfg)
    svs.auto_range = False
    ppd = h / 50.0

    def render(lat, lon, head=a.heading):
        fbo.bind()
        gl.glViewport(0, 0, w, h)
        gl.glClearColor(0.25, 0.45, 0.85, 1.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        dev = QOpenGLPaintDevice(w, h)   # must outlive the painter
        p = QPainter(dev)
        svs.draw(p, w, h, lat, lon, a.alt, 0.0, 0.0, head, ppd)
        p.end()
        fbo.release()
        if not svs.drew_terrain:
            sys.exit("the terrain did not draw (tiles for this position?)")
        img = fbo.toImage().convertToFormat(QImage.Format.Format_RGB888)
        bits = img.constBits()
        bits.setsize(img.sizeInBytes())
        rows = np.frombuffer(bits, np.uint8).reshape(h, img.bytesPerLine())
        return rows[:, :w * 3].reshape(h, w, 3).astype(np.int16)

    def changed(x, y):
        d = np.abs(x - y).max(axis=2)
        return (d > 2).mean() * 100, (d > 12).mean() * 100, int(d.max())

    def write(px, path):
        px = np.ascontiguousarray(np.clip(px, 0, 255).astype(np.uint8))
        QImage(px.data, w, h, w * 3, QImage.Format.Format_RGB888).save(path)

    first = render(a.lat, a.lon)
    g = svs._gl_renderer
    base = 2.0 * M_PER_DEG / (g._patch_texels - 1.0)
    o_lat, o_lon = g._patch_origin
    # The frame the build snaps in: east scaled by the patch-centre cosine
    # since #637, by the aircraft's before it.
    cos = getattr(g, "_frame_grid_cos", math.cos(math.radians(a.lat)))
    levels = svs._clip_levels

    def grid(lat, lon):
        return (lon - o_lon) * M_PER_DEG * cos, (lat - o_lat) * M_PER_DEG

    if a.mode == "still":
        out = a.out or "svs_probe.png"
        write(first, out)
        print("wrote", out)
        return

    if a.mode == "snaps":
        e0, n0 = grid(a.lat, a.lon)
        eps = 0.01

        def east(e):
            return render(a.lat, o_lon + e / (M_PER_DEG * cos))

        def north(n):
            return render(o_lat + n / M_PER_DEG, a.lon, head=0.0)

        print("2 cm east, no snap:        >2 levels %6.3f%%   >12 %6.3f%%"
              "   max %d" % changed(east(e0), east(e0 + 2 * eps)))
        for axis, at, move in (("east", e0, east), ("north", n0, north)):
            for k in range(levels - 1):
                sp = base * 2 ** k
                m = math.ceil(at / sp)
                m += 1 if m % 2 == 0 else 0     # odd: levels 0..k, no higher
                before, after = move(m * sp - eps), move(m * sp + eps)
                print("%-5s snap, levels 0..%d:   >2 levels %6.3f%%   >12 "
                      "%6.3f%%   max %d" % ((axis, k) + changed(before, after)))
                if a.save:
                    os.makedirs(a.save, exist_ok=True)
                    stem = os.path.join(a.save, "%s_L%d" % (axis, k))
                    write(before, stem + "_before.png")
                    write(np.abs(before - after).max(axis=2, keepdims=True)
                          .repeat(3, axis=2) * 8, stem + "_diff.png")
        return

    step = a.gs / 30.0
    th = math.radians(a.heading)
    lat, lon, prev, last, rows = a.lat, a.lon, None, None, []
    for _ in range(a.frames):
        lat += step * math.cos(th) / M_PER_DEG
        lon += step * math.sin(th) / (M_PER_DEG * math.cos(math.radians(lat)))
        e, n = grid(lat, lon)
        idx = [(math.floor(e / (base * 2 ** k)), math.floor(n / (base * 2 ** k)))
               for k in range(levels)]
        top = max([k for k in range(levels) if last and idx[k] != last[k]],
                  default=-1)
        last = idx
        frame = render(lat, lon)
        if prev is not None:
            rows.append((top, changed(prev, frame)[1]))
        prev = frame
    print("%d frames, %.2f m apart; pixels changed by more than 12 levels, "
          "frame to frame:" % (a.frames, step))
    for top in range(-1, levels):
        vals = [v for t, v in rows if t == top]
        if vals:
            name = "no snap" if top < 0 else "highest level snapped = %d" % top
            print("  %-26s n=%-4d mean %.3f%%   max %.3f%%" % (
                name, len(vals), float(np.mean(vals)), float(np.max(vals))))


if __name__ == "__main__":
    main()
