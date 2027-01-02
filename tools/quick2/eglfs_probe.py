#  SPDX-License-Identifier: GPL-2.0-or-later
"""QUICK2 (AER-9674): can each way run under eglfs at all?

pyEfis's Pi service runs on labwc (Wayland) today; ``pyefis-eglfs.service``
keeps the eglfs form. Qt's eglfs gives a screen one native OpenGL window, so
this builds the main window's shape in miniature (a full-screen QWidget, a
QOpenGLWidget standing in for the attitude indicator, a Qt Quick rectangle
where the HSI would be) and reports what Qt says and whether the window
showed and rendered.

    QT_QPA_PLATFORM=eglfs python3 tools/quick2/eglfs_probe.py quickwidget|container
"""

import json
import sys
import tempfile

from PyQt6.QtCore import QTimer, QUrl, Qt, qInstallMessageHandler
from PyQt6.QtOpenGLWidgets import QOpenGLWidget
from PyQt6.QtWidgets import QApplication, QWidget

msgs = []


def _handler(mode, ctx, text):
    msgs.append(text)
    sys.stderr.write(text + "\n")


def main(mode):
    qInstallMessageHandler(_handler)
    app = QApplication(sys.argv[:1])
    top = QWidget()
    top.setStyleSheet("background: black")
    gl = QOpenGLWidget(top)
    gl.setGeometry(0, 0, 800, 600)
    qml = tempfile.NamedTemporaryFile("w", suffix=".qml", delete=False)
    qml.write("import QtQuick\nRectangle { width: 200; height: 200; color: '#8000ff00' }\n")
    qml.close()
    res = {"mode": mode, "platform": app.platformName()}
    if mode == "quickwidget":
        from PyQt6.QtQuickWidgets import QQuickWidget
        s = QQuickWidget(top)
        s.setSource(QUrl.fromLocalFile(qml.name))
        s.setGeometry(300, 200, 200, 200)
        res["status"] = s.status().name
    else:
        from PyQt6.QtQuick import QQuickView
        v = QQuickView()
        v.setSource(QUrl.fromLocalFile(qml.name))
        s = QWidget.createWindowContainer(v, top)
        s.setGeometry(300, 200, 200, 200)
        res["status"] = v.status().name
        v.frameSwapped.connect(lambda: res.__setitem__("quick_frames", res.get("quick_frames", 0) + 1))
    gl.frameSwapped.connect(lambda: res.__setitem__("gl_frames", res.get("gl_frames", 0) + 1))
    top.showFullScreen()

    def done():
        res["top_visible"] = top.isVisible()
        res["messages"] = msgs[-12:]
        print("EGLFS_PROBE " + json.dumps(res), flush=True)
        app.quit()
    QTimer.singleShot(8000, done)
    QTimer.singleShot(0, gl.update)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "quickwidget"))
