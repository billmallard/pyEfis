#!/usr/bin/env python3
#  Copyright (c) 2026 MakerPlane
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.

"""GLFIN1 (pyEfis#1093): does Qt's compose ever show a QOpenGLWidget frame
the GPU has not finished?

``run`` opens one full-screen window, split in two.  The left half is a
QOpenGLWidget (in the window's share group, as the AI's viewport is); the
right half is a plain raster QWidget.  Every frame both show the same frame
number n, carried in green and blue in steps of 8 (n mod 1024): the GL half
clears to (0, g, b) and then draws ``--quads`` full-size quads that each add
1 to red only, so a finished GL frame is (quads, g, b) everywhere; the raster
half is filled with (quads, g, b) by QPainter.  Both are repainted in the same
event-loop pass, so Qt composes them into one window buffer.  Steps of 8
survive a 16-bit (RGB565) capture, which is what grim returns on the Pi 5:
there 60 reads back as 57 in both halves, and adjacent 8-bit values merge.

``check`` grabs that output with ``grim`` again and again and, for every
grab, reads a grid of pixels from each half:

- torn: the GL half is not one colour (some tiles of the GPU's frame landed,
  others did not, or a tile has fewer quads than the rest);
- stale: the GL half is one colour but its frame number is not the raster
  half's (the compose read the texture before the GPU wrote this frame);
- partial: the GL half's red is not the raster half's (the quads did not all
  land).  Both halves pass through the same output transform, so each is
  judged against the other, never against an absolute value.  The frame
  gaps a stale grab records are within one frame on a 16-bit capture (the
  green channel can round a step down); the verdict itself compares colours.

A grab where both halves agree is good.  ``--lag 1`` (a control) paints the
raster half one frame ahead, which must read stale on every grab, and
``--drop N`` leaves the quads out of every Nth GL frame, which must read
partial on some: both prove the checker sees the fault on real grabs.

    # in the display session, with pyEfis stopped
    python3 tools/gl_compose_sync_check.py run --secs 120 &
    python3 tools/gl_compose_sync_check.py check --grabs 300 --output HDMI-A-2
"""

import argparse
import json
import subprocess
import sys
import time


def run(args):
    from PyQt6.QtCore import Qt, QTimer
    from PyQt6.QtGui import QColor, QPainter, QSurfaceFormat
    from PyQt6.QtOpenGL import QOpenGLShaderProgram, QOpenGLShader
    from PyQt6.QtOpenGLWidgets import QOpenGLWidget
    from PyQt6.QtWidgets import QApplication, QHBoxLayout, QWidget
    from OpenGL import GL

    if args.vendor_sync:
        # Same switch pyEfis's main() makes, before the app exists.
        import os
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
        from pyefis.main import v3d_flush_sync
        print("vendor sync:", v3d_flush_sync(), flush=True)
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv[:1])
    state = {"n": 0, "swaps": 0, "t0": time.monotonic()}
    quads = args.quads

    def colour(n):
        return (quads, (n & 31) << 3, ((n >> 5) & 31) << 3)

    class GLHalf(QOpenGLWidget):
        def initializeGL(self):
            self.prog = QOpenGLShaderProgram(self)
            self.prog.addShaderFromSourceCode(
                QOpenGLShader.ShaderTypeBit.Vertex,
                "attribute highp vec2 p; void main() { gl_Position = vec4(p, 0.0, 1.0); }")
            self.prog.addShaderFromSourceCode(
                QOpenGLShader.ShaderTypeBit.Fragment,
                "void main() { gl_FragColor = vec4(1.0 / 255.0, 0.0, 0.0, 0.0); }")
            self.prog.bindAttributeLocation("p", 0)
            if not self.prog.link():
                raise SystemExit("shader link failed: %s" % self.prog.log())
            import numpy as np
            self.vbo = GL.glGenBuffers(1)
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.vbo)
            quad = np.array([-1, -1, 1, -1, -1, 1, 1, 1], dtype=np.float32)
            GL.glBufferData(GL.GL_ARRAY_BUFFER, quad.nbytes, quad, GL.GL_STATIC_DRAW)
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)
            print("GL_VENDOR %s GL_RENDERER %s" % (
                GL.glGetString(GL.GL_VENDOR).decode(),
                GL.glGetString(GL.GL_RENDERER).decode()), flush=True)

        def paintGL(self):
            n = state["n"]
            _, g, b = colour(n)
            GL.glDisable(GL.GL_SCISSOR_TEST)
            GL.glDisable(GL.GL_DEPTH_TEST)
            GL.glColorMask(True, True, True, True)
            GL.glClearColor(0.0, g / 255.0, b / 255.0, 1.0)
            GL.glClear(GL.GL_COLOR_BUFFER_BIT)
            if args.drop and n % args.drop == 0:
                return
            self.prog.bind()
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.vbo)
            GL.glEnableVertexAttribArray(0)
            GL.glVertexAttribPointer(0, 2, GL.GL_FLOAT, False, 0, None)
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_ONE, GL.GL_ONE)
            GL.glColorMask(True, False, False, False)
            for _ in range(quads):
                GL.glDrawArrays(GL.GL_TRIANGLE_STRIP, 0, 4)
            GL.glColorMask(True, True, True, True)
            GL.glDisable(GL.GL_BLEND)
            GL.glDisableVertexAttribArray(0)
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)
            self.prog.release()

    class RasterHalf(QWidget):
        def paintEvent(self, _event):
            p = QPainter(self)
            p.fillRect(self.rect(), QColor(*colour(state["n"] + args.lag)))
            p.end()

    win = QWidget()
    win.setWindowTitle(args.title)
    lay = QHBoxLayout(win)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    gl, raster = GLHalf(), RasterHalf()
    lay.addWidget(gl, 1)
    lay.addWidget(raster, 1)

    def on_swap():
        state["swaps"] += 1

    gl.frameSwapped.connect(on_swap)

    def step():
        state["n"] += 1
        gl.update()
        raster.update()
        if time.monotonic() - state["t0"] > args.secs:
            dt = time.monotonic() - state["t0"]
            print(json.dumps({"frames": state["n"], "swaps": state["swaps"],
                              "secs": round(dt, 1),
                              "swaps_per_s": round(state["swaps"] / dt, 1)}), flush=True)
            app.quit()

    timer = QTimer()
    timer.timeout.connect(step)
    timer.start(0)
    win.showFullScreen()
    app.exec()


def check(args):
    import numpy as np
    out = {"grabs": 0, "good": 0, "torn": 0, "stale": 0, "partial": 0,
           "unreadable": 0, "frame_gaps": [], "examples": []}
    t0 = time.monotonic()
    for i in range(args.grabs):
        cmd = ["grim", "-t", "ppm"] + (["-o", args.output] if args.output else []) + ["-"]
        raw = subprocess.run(cmd, capture_output=True, check=False).stdout
        try:
            # P6\n<w> <h>\n255\n<data>
            head, rest = raw.split(b"\n", 1)
            dims, rest = rest.split(b"\n", 1)
            _, data = rest.split(b"\n", 1)
            w, h = (int(v) for v in dims.split())
            img = np.frombuffer(data, dtype=np.uint8).reshape(h, w, 3)
        except Exception:
            out["unreadable"] += 1
            continue
        out["grabs"] += 1
        # A 16x16 grid inside each half, clear of the edges.
        ys = np.linspace(h * 0.05, h * 0.95, 16).astype(int)
        gx = np.linspace(w * 0.02, w * 0.48, 16).astype(int)
        rx = np.linspace(w * 0.52, w * 0.98, 16).astype(int)
        glpx = img[np.ix_(ys, gx)].reshape(-1, 3)
        rpx = img[np.ix_(ys, rx)].reshape(-1, 3)
        gl_colours = {tuple(int(c) for c in p) for p in glpx}
        r_colours = {tuple(int(c) for c in p) for p in rpx}
        if len(r_colours) != 1:
            out["unreadable"] += 1
            continue
        (rc,) = r_colours
        kind = "good"
        if len(gl_colours) != 1:
            kind = "torn"
        else:
            (gc,) = gl_colours
            if gc[0] != rc[0]:
                kind = "partial"
            elif gc[1:] != rc[1:]:
                kind = "stale"
                fg = gc[1] >> 3 | (gc[2] >> 3) << 5
                fr = rc[1] >> 3 | (rc[2] >> 3) << 5
                out["frame_gaps"].append((fr - fg) % 1024)
        out[kind] += 1
        if kind != "good" and len(out["examples"]) < 5:
            out["examples"].append({"grab": i, "kind": kind,
                                    "gl": sorted(gl_colours)[:6], "raster": rc})
        if args.interval:
            time.sleep(args.interval)
    out["secs"] = round(time.monotonic() - t0, 1)
    print(json.dumps(out))
    return 0 if out["grabs"] and out["good"] == out["grabs"] else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--secs", type=float, default=120)
    r.add_argument("--quads", type=int, default=60, help="1-255; GPU work per frame")
    r.add_argument("--lag", type=int, default=0, help="control: raster half N frames ahead")
    r.add_argument("--drop", type=int, default=0, help="control: no quads every Nth frame")
    r.add_argument("--vendor-sync", action="store_true",
                   help="apply pyEfis's GLFIN1 V3D vendor switch first")
    r.add_argument("--title", default="GLFIN1-SYNC")
    c = sub.add_parser("check")
    c.add_argument("--grabs", type=int, default=300)
    c.add_argument("--output", default="")
    c.add_argument("--interval", type=float, default=0.0)
    args = ap.parse_args()
    if not 1 <= getattr(args, "quads", 1) <= 255:
        ap.error("--quads must be 1-255")
    sys.exit(run(args) if args.cmd == "run" else check(args))


if __name__ == "__main__":
    main()
