"""QUICK6 (AER-9706): every Qt capability pyEfis uses, listed from src/.

    python3 tools/quick6/inventory.py [src dir] > docs/perf/quick6/inventory.md

Each row is a capability the QUICK6 record gives a verdict. Its patterns are
plain substrings; a file counts once per row. The first hit is shown as an
example. A second table lists every Qt class named anywhere in src/, with the
row that covers it, so a class no row covers shows up as "-".
"""

import os
import re
import sys

ROWS = [
    # id, capability, substrings
    ("D1", "Text drawn with QPainter", ["drawText(", "QTextOption", "QStaticText"]),
    ("D2", "Font metrics for layout", ["QFontMetrics", "elidedText(", "horizontalAdvance("]),
    ("D3", "Paths, polygons, arcs, rounded rects", ["drawPath(", "drawPolygon(", "QPainterPath", "drawArc(",
                                                    "drawEllipse(", "drawRoundedRect(", "QPolygonF", "drawPolyline("]),
    ("D4", "Clips (rect, path, region)", ["setClipRect(", "setClipPath(", "setClipRegion(", "setClipping("]),
    ("D5", "Gradients", ["QLinearGradient", "QRadialGradient", "QConicalGradient"]),
    ("D6", "Composition modes", ["CompositionMode_"]),
    ("D7", "Transforms and rotated text", [".rotate(", "setTransform(", "QTransform", "setWorldTransform("]),
    ("D8", "Images and pixmaps drawn", ["drawImage(", "drawPixmap(", "drawTiledPixmap("]),
    ("D9", "Painter and item opacity", ["setOpacity("]),
    ("D10", "QGraphicsView scenes and items", ["QGraphicsView", "QGraphicsScene", "QGraphicsItem",
                                              "QGraphicsSimpleTextItem", "addPixmap(", "addText("]),
    ("D11", "Blur and drop-shadow effects", ["QGraphicsBlurEffect", "QGraphicsDropShadowEffect",
                                            "setGraphicsEffect("]),
    ("D12", "Bundled application fonts", ["QFontDatabase"]),
    ("D13", "Offscreen bakes: QPainter on a QImage", ["QPainter(img", "QPainter(image", "QPainter(out",
                                                      "QPainter(self._img", "QImage.Format.Format_ARGB32"]),
    ("D14", "Pixel access and numpy buffers", ["bits()", "constBits()", "frombuffer(", "pixelColor(", "pixel("]),
    ("S1", "OpenGL surface: QOpenGLWidget", ["QOpenGLWidget"]),
    ("S2", "QtOpenGL classes (program, buffer, VAO)", ["QOpenGLShaderProgram", "QOpenGLBuffer",
                                                      "QOpenGLVertexArrayObject", "QOpenGLShader"]),
    ("S3", "PyOpenGL calls", ["from OpenGL", "import OpenGL"]),
    ("S4", "GL inside a QPainter pass", ["beginNativePainting("]),
    ("S5", "GL context and surface format", ["QSurfaceFormat", "QOpenGLContext"]),
    ("M1", "Touch pinch, pan and rotate", ["grabGesture(", "QPinchGesture", "WA_AcceptTouchEvents"]),
    ("M2", "PDF pages (approach plates)", ["QtPdf", "QPdfDocument"]),
    ("M3", "Partial repaint regions", ["QRegion"]),
    ("I1", "Mouse and touch handlers", ["mousePressEvent", "mouseMoveEvent", "mouseReleaseEvent",
                                        "TouchBegin", "TouchUpdate"]),
    ("I2", "Wheel (the mouse knob)", ["wheelEvent", "QEvent.Type.Wheel"]),
    ("I3", "Key bindings", ["keyPressEvent", "QKeySequence", "QEvent.Type.KeyPress"]),
    ("I4", "Event filters", ["installEventFilter(", "def eventFilter("]),
    ("I5", "One focus for the panel", ["edit_focus", "setFocus("]),
    ("I6", "Input pass-through", ["WA_TransparentForMouseEvents"]),
    ("P1", "Stock widgets (button, label, check box)", ["QPushButton", "QLabel", "QCheckBox"]),
    ("P2", "Tables", ["QTableWidget", "QTableView", "QHeaderView"]),
    ("P3", "Scroll areas", ["QScrollArea"]),
    ("P4", "Tabs and stacked pages", ["QTabBar", "QStackedWidget"]),
    ("P5", "Layouts", ["QVBoxLayout", "QHBoxLayout", "QGridLayout", "addStretch("]),
    ("P6", "Style sheets", ["setStyleSheet("]),
    ("P7", "Overlays over the whole window", ["SystemMenu", ".raise_()"]),
    ("P8", "Custom-painted keypads and modals", ["keypad", "Keypad"]),
    ("W1", "Main window, full screen", ["QMainWindow", "showFullScreen("]),
    ("W2", "Screens (two displays, metrics)", ["QScreen", "screens()", "setScreen("]),
    ("W3", "Platform checks (eglfs, xcb, wayland)", ["platformName("]),
    ("W4", "Native window handle", ["QWindow", "windowHandle("]),
    ("Y1", "Screen builder: place a widget by name", ["instrument_table", "INSTRUMENTS"]),
    ("Y2", "Options set on the instance", ["apply_options"]),
    ("Y3", "Screenshots and widget grabs", [".grab(", "grabWindow("]),
    ("Y4", "Frame monitor (paint events)", ["QEvent.Type.Paint", "UpdateRequest", "frame_monitor"]),
    ("Y5", "Configurator preview render", ["render_instrument", ".render("]),
    ("Y6", "Timers, signals, QObject", ["QTimer", "pyqtSignal", "QObject"]),
    ("Y7", "Child processes", ["QProcess"]),
    ("Y8", "Object lifetime checks", ["sip.isdeleted"]),
    ("Y9", "User-described instruments", ["described"]),
    ("Y11", "Widget lifecycle and geometry", ["resizeEvent", "setGeometry(", "showEvent", "hideEvent",
                                             "setCursor(", "setAutoFillBackground(", "WA_StyledBackground",
                                             "WA_NoSystemBackground"]),
]

CLASS_ROW = {
    "QPainter": "D1-D9", "QColor": "D1-D9", "QPen": "D3", "QBrush": "D3", "QFont": "D1",
    "QFontInfo": "D2", "QRectF": "Y6", "QRect": "Y6", "QPointF": "Y6", "QPoint": "Y6",
    "QLineF": "D3", "QSize": "Y6", "QPolygon": "D3", "QGradient": "D5", "QRgb": "D14",
    "QImage": "D8, D13", "QPixmap": "D8", "QByteArray": "Y6", "QBuffer": "Y6", "QIODevice": "Y6",
    "QDataStream": "Y6", "QMatrix4x4": "S2", "QOpenGLExtensions": "S5", "QWidget": "Y1",
    "QApplication": "W1", "QGuiApplication": "W1", "QCoreApplication": "Y6", "QEvent": "I1-I4",
    "QMouseEvent": "I1", "QWheelEvent": "I2", "QGesture": "M1", "QSignalBlocker": "Y6",
    "QFrame": "P1", "QPalette": "P6", "QAbstractItemView": "P2", "QTableWidgetItem": "P2",
    "QProcessEnvironment": "Y7", "QTextOption": "D1", "QPainterPathStroker": "D3",
    "QFontMetricsF": "D2", "QGraphicsEffect": "D11",
    # SHOTSTALL1: the screenshot delivers pending geometry before its grab.
    "QMoveEvent": "Y3, Y11", "QResizeEvent": "Y3, Y11",
}


def scan(src):
    files = {}
    for root, _, fs in os.walk(src):
        for f in fs:
            if f.endswith(".py"):
                p = os.path.join(root, f)
                files[p] = open(p, encoding="utf-8", errors="replace").read().splitlines()
    return files


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "src"
    files = scan(src)
    print("# QUICK6 inventory: the Qt capabilities in `%s`\n" % src)
    print("Built by `tools/quick6/inventory.py`. A file counts once per row; the example is its first hit.\n")
    print("| Row | Capability | Files | Example |")
    print("|---|---|---|---|")
    covered = set()
    for rid, name, pats in ROWS:
        hits = []
        for p, lines in sorted(files.items()):
            for n, line in enumerate(lines, 1):
                if line.lstrip().startswith("#"):
                    continue
                if any(s in line for s in pats):
                    hits.append("%s:%d" % (os.path.relpath(p, os.path.dirname(src) or "."), n))
                    break
        print("| %s | %s | %d | `%s` |" % (rid, name, len(hits), hits[0] if hits else "-"))
        covered.update(pats)
    classes = {}
    for p, lines in files.items():
        for c in set(re.findall(r"\b(Q[A-Z][A-Za-z0-9]+)\b", "\n".join(lines))):
            classes.setdefault(c, set()).add(p)
    print("\n## Every Qt class named in `%s`\n" % src)
    print("| Class | Files | Row |")
    print("|---|---|---|")
    for c, ps in sorted(classes.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        if not re.match(r"Q[A-Z][a-z]", c):
            continue   # constants such as QUIET_KEYS
        if c.endswith("s") and c[:-1] in classes:
            continue   # a plural in prose, "QPainterPaths"
        row = CLASS_ROW.get(c)
        if row is None:
            row = ", ".join(rid for rid, _, pats in ROWS if any(c in s for s in pats)) or "-"
        print("| `%s` | %d | %s |" % (c, len(ps), row))


if __name__ == "__main__":
    main()
