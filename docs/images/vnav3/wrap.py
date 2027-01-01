"""Run pyefis.main and grab its main window after DELAY s to OUT, then quit
(a private grab path: no shared /tmp file, no signal)."""
import runpy, sys
from PyQt6 import QtCore, QtWidgets

out, delay = sys.argv[1], float(sys.argv[2])
_exec = QtWidgets.QApplication.exec


def exec_(self, *a):
    def grab():
        from pyefis import gui
        ok = gui.mainWindow.grab().save(out)
        print("GRAB", out, ok, flush=True)
        QtWidgets.QApplication.quit()
    QtCore.QTimer.singleShot(int(delay * 1000), grab)
    return _exec()


QtWidgets.QApplication.exec = exec_

# Offscreen Qt has no OpenGL, and a QOpenGLWidget viewport paints white
# there. For this grab only, the AI's viewport is a raster widget, so Qt's
# raster engine paints the attitude (sky, ground, ladder) as QPainter items.
from PyQt6 import QtOpenGLWidgets


class _RasterViewport(QtWidgets.QWidget):
    def setFormat(self, *a):
        pass


QtOpenGLWidgets.QOpenGLWidget = _RasterViewport
sys.argv = ["pyefis.main"] + sys.argv[3:]
runpy.run_module("pyefis.main", run_name="__main__")
