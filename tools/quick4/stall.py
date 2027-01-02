#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""QUICK4 (AER-9718, pyEfis#1183): a stall injected into the display path,
today's widget stack against Qt Quick, under the REAL freeze monitor.

A stand-in for pyEfis: one full-screen window with a frame counter, drawn
either as widgets (a QOpenGLWidget painted on the GUI thread, as the SVS is
today) or as a QQuickView on Qt Quick's threaded render loop.  It runs
frame_monitor.start() exactly as main.py does, so under systemd it spawns the
real supervisor, which kills it 3 s after the last kick; systemd restarts it.

Once armed, if the file $QUICK4_FLAG exists, it deletes it and injects:
  render  block the render path 30 s: paintGL on the GUI thread (widget), the
          render thread's beforeRendering (quick)
  gpu     draw QUICK4_LAYERS translucent full-window layers a frame, so each
          frame costs the GPU seconds (QPainter fillRect on the GL widget;
          a Repeater of Rectangles in the scene)

Every event goes to $QUICK4_LOG as ``<CLOCK_BOOTTIME> <pid> <event>``:
START, FIRST_FRAME, ARMED, INJECT <kind>, FRAMES <n> once a second, and
SWAP for each frame presented under the gpu injection.

  QUICK4_STACK=widget|quick QUICK4_INJECT=render|gpu python stall.py
"""
import os
import sys
import time

from PyQt6.QtCore import Qt, QTimer

from pyefis import frame_monitor

STACK = os.environ.get("QUICK4_STACK", "widget")
INJECT = os.environ.get("QUICK4_INJECT", "render")
FLAG = os.environ.get("QUICK4_FLAG", "")
LOG = os.environ.get("QUICK4_LOG", "/tmp/quick4.log")
LAYERS = int(os.environ.get("QUICK4_LAYERS", "4000"))
GRACE = float(os.environ.get("QUICK4_GRACE", "5"))
STATE = os.environ.get("QUICK4_STATE", "/tmp/quick4-fm.json")
TITLE = "QUICK4 %s %s" % (STACK, INJECT)


def boot():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def say(event):
    with open(LOG, "a") as f:
        f.write("%.3f %d %s\n" % (boot(), os.getpid(), event))


QML = b"""
import QtQuick
Rectangle {
    property int n: 0
    property int layers: 0
    color: Qt.rgba((n % 64) / 64.0, 0.1, 0.2, 1)
    Repeater {
        model: parent.layers
        Rectangle { anchors.fill: parent; color: "#08ffffff" }
    }
    Text {
        anchors.centerIn: parent
        text: "%s  " + parent.n
        color: "white"
        font.pixelSize: 96
    }
}
"""


class State:
    frames = 0
    first = False
    layers = 0
    stall = False


def frame():
    State.frames += 1
    if State.layers:
        say("SWAP")
    if not State.first:
        State.first = True
        say("FIRST_FRAME")


def main():
    say("START %s %s" % (STACK, INJECT))
    if STACK == "quick":
        os.environ.setdefault("QSG_RENDER_LOOP", "threaded")
        from PyQt6.QtGui import QGuiApplication
        from PyQt6.QtQuick import QQuickView
        from PyQt6.QtCore import QUrl
        app = QGuiApplication(sys.argv)
        view = QQuickView()
        view.setTitle(TITLE)
        view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        qml = LOG + ".qml"
        with open(qml, "wb") as f:
            f.write(QML.replace(b"%s", TITLE.encode()))
        view.setSource(QUrl.fromLocalFile(qml))
        root = view.rootObject()
        if root is None:
            say("QML_FAILED %s" % view.errors())
            return 3
        view.frameSwapped.connect(frame)        # queued: GUI thread

        def before_rendering():
            if State.stall:
                State.stall = False
                time.sleep(30)
        view.beforeRendering.connect(before_rendering,
                                     Qt.ConnectionType.DirectConnection)

        def step():
            root.setProperty("n", State.frames)
            root.setProperty("layers", State.layers)
        window = view

        def inject_render():
            State.stall = True
            view.update()
    else:
        from PyQt6.QtGui import QColor, QFont, QPainter
        from PyQt6.QtOpenGLWidgets import QOpenGLWidget
        from PyQt6.QtWidgets import QApplication, QVBoxLayout, QWidget
        app = QApplication(sys.argv)

        class GL(QOpenGLWidget):
            def paintGL(self):
                if State.stall:
                    State.stall = False
                    time.sleep(30)
                qp = QPainter(self)
                qp.fillRect(self.rect(), QColor(4 * (State.frames % 64), 25, 51))
                veil = QColor(255, 255, 255, 8)
                for _ in range(State.layers):
                    qp.fillRect(self.rect(), veil)
                qp.setPen(QColor("white"))
                f = QFont()
                f.setPixelSize(96)
                qp.setFont(f)
                qp.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                            "%s  %d" % (TITLE, State.frames))
                qp.end()
        window = QWidget()
        window.setWindowTitle(TITLE)
        lay = QVBoxLayout(window)
        lay.setContentsMargins(0, 0, 0, 0)
        gl = GL()
        lay.addWidget(gl)
        gl.frameSwapped.connect(frame)

        def step():
            gl.update()

        def inject_render():
            State.stall = True
            gl.update()

    window.showFullScreen()
    mon = frame_monitor.start(window, {"FrameMonitor": "auto"},
                              state_path=STATE, grace=GRACE)
    say("MONITOR %s %s" % (mon.state, mon.off_reason))
    t = QTimer()
    t.timeout.connect(step)
    t.start(33)
    done = [False]

    def watch():
        if mon.state == frame_monitor.ARMED and not done[0]:
            done[0] = True
            say("ARMED")
            if FLAG and os.path.exists(FLAG):
                os.unlink(FLAG)
                QTimer.singleShot(2000, inject)
    last = [0]

    def inject():
        say("INJECT %s" % INJECT)
        if INJECT == "render":
            inject_render()
        else:
            State.layers = LAYERS

    def count():
        say("FRAMES %d" % (State.frames - last[0]))
        last[0] = State.frames
    w = QTimer()
    w.timeout.connect(watch)
    w.start(50)
    c = QTimer()
    c.timeout.connect(count)
    c.start(1000)
    rc = app.exec()
    mon.stop()
    return rc


if __name__ == "__main__":
    sys.exit(main())
