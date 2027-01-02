"""QUICK6 (AER-9706, pyEfis#1235): does Qt Quick have each capability pyEfis
uses in Qt? Small running probes, one case per capability that is missing or
done another way and that a flight display cannot do without.

    python3 tools/quick6/probe.py <case> [<out dir>]

Cases:
  gl-node      our own OpenGL (PyOpenGL and QtOpenGL's shader, buffer and VAO
               classes, a texture, the depth test) inline in the scene graph
               through a QSGRenderNode, with an item under it, a translucent
               item over it and an opaque item over it
  gl-underlay  the same GL drawn under every item from the window's
               beforeRenderPassRecording signal
  gl-fbo       the same GL drawn into a QQuickFramebufferObject's texture
  effects      MultiEffect blur, drop shadow and mask (normal and inverted),
               an even-odd Shape with a hole, linear and radial gradients,
               a rectangular clip, rotated text
  input        an application event filter, wheel, mouse, a two-finger
               touch pinch (PinchHandler: scale, rotation, pan), keys
               (Keys, Shortcut, QKeySequence), one active focus
  text         QFontMetricsF against Qt Quick's Text layout, both text
               render types, a QFont with stretch set from Python
  builder      instruments created by name from Python with options set as
               properties and geometry set after creation, an item built at
               run time from a description, QtPdf to an image, an image
               painted on a worker thread, item grab and a live magnifier,
               and the Qt Quick Controls pyEfis's pages would need
  windows      one full-screen QQuickWindow per QScreen, frames counted on
               each

Each check prints one JSON line: {"case", "check", "ok", "detail"}. The last
line is a summary with the platform, the scene-graph backend, the render loop
and the Qt and PyQt versions. With <out dir>, each case saves its window grab
there as <case>.png. Nothing in src/ is imported or changed.
"""

import json
import os
import sys
import threading
import time

import OpenGL
# svs_gl.py's PyOpenGL settings
OpenGL.STORE_POINTERS = False
OpenGL.ERROR_ON_COPY = True

from PyQt6.QtCore import (QByteArray, QEvent, QObject, QPointF, QRectF, QSize,
                          Qt, QUrl, PYQT_VERSION_STR, QT_VERSION_STR)
from PyQt6.QtGui import (QColor, QFont, QFontMetricsF, QGuiApplication, QImage,
                         QKeyEvent, QKeySequence, QMouseEvent, QPainter,
                         QWheelEvent)
from PyQt6.QtQml import QQmlComponent
from PyQt6.QtQuick import (QQuickFramebufferObject, QQuickImageProvider,
                           QQuickItem, QQuickView, QQuickWindow,
                           QSGRendererInterface, QSGRenderNode)

CASE = sys.argv[1] if len(sys.argv) > 1 else ""
OUT = sys.argv[2] if len(sys.argv) > 2 else None
RESULTS = []


def check(name, ok, detail=""):
    rec = {"case": CASE, "check": name, "ok": bool(ok), "detail": detail}
    RESULTS.append(rec)
    print(json.dumps(rec), flush=True)


def px(img, x, y):
    c = img.pixelColor(int(x), int(y))
    return (c.red(), c.green(), c.blue())


def near(a, b, tol=40):
    return all(abs(p - q) <= tol for p, q in zip(a, b))


def spin(ms):
    end = time.monotonic() + ms / 1000.0
    while time.monotonic() < end:
        QGuiApplication.processEvents()
        time.sleep(0.005)


def wait_frames(win, n, limit_ms=8000):
    count = [0]
    win.frameSwapped.connect(lambda: count.__setitem__(0, count[0] + 1))
    end = time.monotonic() + limit_ms / 1000.0
    while count[0] < n and time.monotonic() < end:
        win.update()
        QGuiApplication.processEvents()
        time.sleep(0.005)
    return count[0]


def grab(win, name):
    img = win.grabWindow()
    # grabWindow is in device pixels; the probes read logical coordinates.
    dpr = win.effectiveDevicePixelRatio()
    if dpr != 1.0 and not img.isNull():
        img = img.scaled(int(img.width() / dpr), int(img.height() / dpr))
    if OUT and not img.isNull():
        os.makedirs(OUT, exist_ok=True)
        img.save(os.path.join(OUT, name + ".png"))
    return img


def view_from_qml(qml, w=400, h=300):
    v = QQuickView()
    v.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
    comp_dir = os.path.join(os.environ.get("QUICK6_TMP", "/tmp"), "quick6")
    os.makedirs(comp_dir, exist_ok=True)
    path = os.path.join(comp_dir, CASE + ".qml")
    with open(path, "w") as f:
        f.write(qml)
    v.setSource(QUrl.fromLocalFile(path))
    if v.status() != QQuickView.Status.Ready:
        errs = "; ".join(e.toString() for e in v.errors())
        check("qml loads", False, errs)
        return None
    v.resize(w, h)
    v.setTitle("QUICK6-" + CASE)
    v.show()
    return v


# --- our own OpenGL --------------------------------------------------------

VS = b"""
attribute highp vec2 pos;
attribute highp vec2 uv;
uniform highp mat4 mvp;
uniform highp float z;
varying highp vec2 v_uv;
void main() {
    gl_Position = mvp * vec4(pos, 0.0, 1.0);
    gl_Position.z = z * gl_Position.w;
    v_uv = uv;
}
"""
FS = b"""
#ifdef GL_ES
precision mediump float;
#endif
uniform lowp vec4 col;
uniform sampler2D tex;
uniform lowp float use_tex;
varying highp vec2 v_uv;
void main() {
    gl_FragColor = mix(col, texture2D(tex, v_uv), use_tex);
}
"""


class GLScene:
    """The SVS's GL stack in miniature: QOpenGLShaderProgram, QOpenGLBuffer,
    QOpenGLVertexArrayObject, a texture uploaded through PyOpenGL, and the
    depth test. Draws, in a w x h item: a green field; a magenta square
    placed BEHIND the field in depth, so the depth test must hide it; a
    yellow textured square in front."""

    def __init__(self):
        self.ready = False
        self.threads = set()
        self.calls = 0
        self.error = ""
        self.gl_info = ""
        self.gl_errors = []

    def init(self):
        from OpenGL import GL as gl
        from PyQt6.QtOpenGL import (QOpenGLBuffer, QOpenGLShader,
                                    QOpenGLShaderProgram,
                                    QOpenGLVertexArrayObject)
        from PyQt6.QtGui import QOpenGLContext
        ctx = QOpenGLContext.currentContext()
        self.gl_info = "%s | %s | ES=%s" % (
            gl.glGetString(gl.GL_RENDERER).decode(),
            gl.glGetString(gl.GL_VERSION).decode(),
            ctx.isOpenGLES() if ctx else "?")
        p = QOpenGLShaderProgram()
        if not p.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, VS):
            raise RuntimeError("vs: " + p.log())
        if not p.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, FS):
            raise RuntimeError("fs: " + p.log())
        p.bindAttributeLocation("pos", 0)
        p.bindAttributeLocation("uv", 1)
        if not p.link():
            raise RuntimeError("link: " + p.log())
        self.p = p
        self.vao = QOpenGLVertexArrayObject()
        self.vao.create()
        self.vbo = QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
        self.vbo.create()
        self.tex = gl.glGenTextures(1)
        gl.glBindTexture(gl.GL_TEXTURE_2D, self.tex)
        yellow = bytes([255, 255, 0, 255] * 4)
        gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA, 2, 2, 0, gl.GL_RGBA,
                        gl.GL_UNSIGNED_BYTE, yellow)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MIN_FILTER, gl.GL_NEAREST)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MAG_FILTER, gl.GL_NEAREST)
        gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
        self.ready = True

    def draw(self, mvp, w, h, clear_depth=True):
        from OpenGL import GL as gl
        import numpy as np
        self.threads.add(threading.get_native_id())
        self.calls += 1
        try:
            if not self.ready:
                self.init()
            def quad(x0, y0, x1, y1):
                return [x0, y0, 0, 0, x1, y0, 1, 0, x0, y1, 0, 1,
                        x1, y0, 1, 0, x1, y1, 1, 1, x0, y1, 0, 1]
            verts = np.array(quad(0, 0, w, h)
                             + quad(w * 0.375, h * 0.333, w * 0.625, h * 0.667)
                             + quad(w * 0.75, h * 0.667, w * 0.95, h * 0.933)
                             + quad(w * 0.05, h * 0.45, w * 0.15, h * 0.55),
                             dtype=np.float32)
            self.vao.bind()
            self.vbo.bind()
            self.vbo.allocate(verts.tobytes(), verts.nbytes)
            self.p.bind()
            self.p.enableAttributeArray(0)
            self.p.enableAttributeArray(1)
            # Qt's setAttributeBuffer, as svs_gl.py does: PyOpenGL's
            # glVertexAttribPointer stores its pointer per context and finds
            # no context under eglfs
            self.p.setAttributeBuffer(0, gl.GL_FLOAT, 0, 2, 16)
            self.p.setAttributeBuffer(1, gl.GL_FLOAT, 8, 2, 16)
            self.p.setUniformValue("mvp", mvp)
            gl.glActiveTexture(gl.GL_TEXTURE0)
            gl.glBindTexture(gl.GL_TEXTURE_2D, self.tex)
            self.p.setUniformValue(self.p.uniformLocation("tex"), 0)
            gl.glDisable(gl.GL_BLEND)
            gl.glEnable(gl.GL_DEPTH_TEST)
            gl.glDepthFunc(gl.GL_LESS)
            gl.glDepthMask(gl.GL_TRUE)
            if clear_depth:
                # the default clear depth (1.0), as svs_gl.py relies on;
                # PyOpenGL does not resolve glClearDepthf under eglfs
                gl.glClear(gl.GL_DEPTH_BUFFER_BIT)
            # uniforms through Qt's program object, as svs_gl.py sets them
            zl = self.p.uniformLocation("z")
            cl = self.p.uniformLocation("col")
            ul = self.p.uniformLocation("use_tex")
            # the field, then the magenta square behind it, then the
            # textured square in front
            # the same magenta in front, elsewhere: the control that shows
            # the hidden square's draw call ran
            for first, z, col, use in ((0, 0.0, (0, 1, 0, 1), 0.0),
                                       (6, 0.5, (1, 0, 1, 1), 0.0),
                                       (12, -0.5, (0, 0, 0, 1), 1.0),
                                       (18, -0.5, (1, 0, 1, 1), 0.0)):
                self.p.setUniformValue(zl, float(z))
                self.p.setUniformValue(cl, QColor.fromRgbF(*col))
                self.p.setUniformValue(ul, float(use))
                gl.glDrawArrays(gl.GL_TRIANGLES, first, 6)
                err = gl.glGetError()
                if err and len(self.gl_errors) < 8:
                    self.gl_errors.append("draw %d: 0x%x" % (first // 6, err))
            gl.glDisable(gl.GL_DEPTH_TEST)
            gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
            self.p.release()
            self.vbo.release()
            self.vao.release()
        except Exception:  # noqa: BLE001 -- reported, never raised into Qt
            import traceback
            self.error = traceback.format_exc()[-600:]


SCENE = GLScene()


class SvsNode(QSGRenderNode):
    def __init__(self, item):
        super().__init__()
        self.item = item

    def render(self, state):
        mvp = state.projectionMatrix() * self.matrix()
        SCENE.draw(mvp, self.item.width(), self.item.height())

    def changedStates(self):
        S = QSGRenderNode.StateFlag
        return (S.DepthState | S.BlendState | S.ScissorState | S.ColorState
                | S.CullState | S.ViewportState | S.RenderTargetState)

    def flags(self):
        return QSGRenderNode.RenderingFlag.BoundedRectRendering

    def rect(self):
        return QRectF(0, 0, self.item.width(), self.item.height())

    def releaseResources(self):
        pass


class SvsItem(QQuickItem):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFlag(QQuickItem.Flag.ItemHasContents, True)
        self._nodes = []

    def updatePaintNode(self, node, data):
        if node is None:
            node = SvsNode(self)
            self._nodes.append(node)   # Python keeps the wrapper alive
        node.markDirty(node.DirtyStateBit.DirtyMaterial)
        return node


class FboRenderer(QQuickFramebufferObject.Renderer):
    def __init__(self):
        super().__init__()
        self.size = QSize(1, 1)

    def createFramebufferObject(self, size):
        from PyQt6.QtOpenGL import (QOpenGLFramebufferObject,
                                    QOpenGLFramebufferObjectFormat)
        self.size = size
        fmt = QOpenGLFramebufferObjectFormat()
        fmt.setAttachment(QOpenGLFramebufferObject.Attachment.CombinedDepthStencil)
        self.fbo = QOpenGLFramebufferObject(size, fmt)
        return self.fbo

    def render(self):
        from OpenGL import GL as gl
        from PyQt6.QtGui import QMatrix4x4
        gl.glViewport(0, 0, self.size.width(), self.size.height())
        gl.glClearColor(0, 0, 0, 1)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT)
        m = QMatrix4x4()
        m.ortho(0, self.size.width(), self.size.height(), 0, -1, 1)
        SCENE.draw(m, self.size.width(), self.size.height())
        self.update()


class SvsFbo(QQuickFramebufferObject):
    _renderers = []

    def createRenderer(self):
        r = FboRenderer()
        SvsFbo._renderers.append(r)
        return r


GL_QML = """
import QtQuick
import Probe 1.0
Item {
    width: 400; height: 300
    Rectangle { width: 400; height: 300; color: "blue" }
    %s
    Rectangle { x: 20; y: 20; width: 100; height: 100; color: "red"; opacity: 0.5 }
    Rectangle { x: 20; y: 180; width: 100; height: 100; color: "white" }
    Text { x: 150; y: 10; text: "ALT 4500"; color: "white"; font.pixelSize: 20 }
}
"""


def case_gl(mode):
    from PyQt6.QtQml import qmlRegisterType
    qmlRegisterType(SvsItem, "Probe", 1, 0, "SvsItem")
    qmlRegisterType(SvsFbo, "Probe", 1, 0, "SvsFbo")
    inner = {"gl-node": "SvsItem { width: 400; height: 300 }",
             "gl-fbo": "SvsFbo { width: 400; height: 300; mirrorVertically: true }",
             "gl-underlay": ""}[mode]
    qml = GL_QML % inner
    if mode == "gl-underlay":
        # no blue field: the underlay is below everything, the window's
        # clear colour included
        qml = qml.replace('Rectangle { width: 400; height: 300; color: "blue" }', "")
    v = view_from_qml(qml) if mode != "gl-underlay" else None
    if mode == "gl-underlay":
        v = QQuickView()
        v.setColor(QColor(0, 0, 0, 0))   # the window's clear must not hide it
        from PyQt6.QtGui import QMatrix4x4

        def under():
            v.beginExternalCommands()
            from OpenGL import GL as gl
            dpr = v.effectiveDevicePixelRatio()
            gl.glViewport(0, 0, int(v.width() * dpr), int(v.height() * dpr))
            m = QMatrix4x4()
            m.ortho(0, v.width(), v.height(), 0, -1, 1)
            # 400x300 at the top left: eglfs makes the window full screen,
            # and the checks read the probe's own 400x300 layout
            SCENE.draw(m, 400, 300)
            # the scene graph's own items depth-test against this buffer
            gl.glClear(gl.GL_DEPTH_BUFFER_BIT)
            v.endExternalCommands()
        v.beforeRenderPassRecording.connect(
            under, Qt.ConnectionType.DirectConnection)
        path = os.path.join(os.environ.get("QUICK6_TMP", "/tmp"), "quick6",
                            "gl-underlay.qml")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(qml)
        v.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        v.setSource(QUrl.fromLocalFile(path))
        v.resize(400, 300)
        v.setTitle("QUICK6-" + CASE)
        v.show()
    if v is None:
        return
    n = wait_frames(v, 5)
    check("frames presented", n >= 5, "%d frames" % n)
    img = grab(v, mode)
    check("grab", not img.isNull(), "%dx%d" % (img.width(), img.height()))
    check("GL context", SCENE.ready, "%s; PyOpenGL platform %s" % (
        SCENE.gl_info or SCENE.error, os.environ.get("PYOPENGL_PLATFORM", "(its default)")))
    check("no GL errors after the draws", not SCENE.gl_errors, "; ".join(SCENE.gl_errors))
    if SCENE.error:
        check("GL draw raised nothing", False, SCENE.error)
    main = threading.main_thread().native_id
    where = ("the GUI thread" if SCENE.threads == {main} else
             "thread(s) other than the GUI thread" if main not in SCENE.threads
             else "the GUI thread and others")
    # basic loop: the draw must run on the GUI thread; threaded (the default
    # on the benches' GL): never on it
    basic = os.environ.get("QSG_RENDER_LOOP") == "basic"
    check("GL draw thread is the %s" % ("GUI thread (basic loop)" if basic
                                       else "render thread, not the GUI thread"),
          SCENE.threads == {main} if basic else (bool(SCENE.threads) and main not in SCENE.threads),
          "%s, %d calls" % (where, SCENE.calls))
    if img.isNull():
        return
    pts = {
        "field green (GL over the item under it)": ((390, 150), (0, 255, 0)),
        "depth test hides the square behind": ((200, 150), (0, 255, 0)),
        "control: the same square in front shows": ((40, 150), (255, 0, 255)),
        "texture sampled": ((340, 240), (255, 255, 0)),
        "translucent item over GL blends": ((70, 70), (128, 128, 0)),
        "opaque item over GL covers it": ((70, 230), (255, 255, 255)),
    }
    for name, ((x, y), want) in pts.items():
        got = px(img, x, y)
        check(name, near(got, want), "at (%d,%d) got %s want %s" % (x, y, got, want))


# --- effects, shapes, gradients, clips --------------------------------------

EFFECTS_QML = """
import QtQuick
import QtQuick.Effects
import QtQuick.Shapes
Rectangle {
    width: 600; height: 300; color: "#000000"
    // blur: a white square, blurred (QGraphicsBlurEffect's job today)
    Rectangle { id: bsrc; x: 40; y: 40; width: 40; height: 40; color: "white"; visible: false }
    MultiEffect { source: bsrc; anchors.fill: bsrc; autoPaddingEnabled: true
                  blurEnabled: true; blur: 1.0; blurMax: 32 }
    // drop shadow on grey
    Rectangle { x: 120; y: 20; width: 100; height: 100; color: "#808080" }
    Rectangle { id: ssrc; x: 140; y: 40; width: 40; height: 40; color: "white"; visible: false }
    MultiEffect { source: ssrc; anchors.fill: ssrc; autoPaddingEnabled: true
                  shadowEnabled: true; shadowColor: "black"; shadowOpacity: 1.0
                  shadowBlur: 0.0; shadowHorizontalOffset: 8; shadowVerticalOffset: 8 }
    // mask (DestinationIn) and inverted mask (DestinationOut)
    Rectangle { id: msk; width: 80; height: 80; radius: 40; color: "white"
                visible: false; layer.enabled: true }
    Rectangle { id: msrc; x: 240; y: 40; width: 80; height: 80; color: "lime"; visible: false }
    MultiEffect { source: msrc; anchors.fill: msrc; maskEnabled: true; maskSource: msk }
    Rectangle { id: msrc2; x: 240; y: 160; width: 80; height: 80; color: "lime"; visible: false }
    MultiEffect { source: msrc2; anchors.fill: msrc2; maskEnabled: true
                  maskInverted: true; maskSource: msk }
    // even-odd shape with a hole, filled with a linear gradient
    Shape { x: 340; y: 40; preferredRendererType: Shape.CurveRenderer
        ShapePath { fillRule: ShapePath.OddEvenFill; strokeColor: "transparent"
            fillGradient: LinearGradient { x1: 0; y1: 0; x2: 80; y2: 0
                GradientStop { position: 0; color: "orange" }
                GradientStop { position: 1; color: "blue" } }
            PathSvg { path: "M0 0 L80 0 L80 80 L0 80 Z M20 20 L60 20 L60 60 L20 60 Z" } } }
    // radial gradient
    Shape { x: 340; y: 160
        ShapePath { strokeColor: "transparent"
            fillGradient: RadialGradient { centerX: 40; centerY: 40; centerRadius: 40
                focalX: 40; focalY: 40
                GradientStop { position: 0; color: "white" }
                GradientStop { position: 1; color: "black" } }
            PathSvg { path: "M0 0 L80 0 L80 80 L0 80 Z" } } }
    // rectangular clip
    Item { x: 440; y: 40; width: 40; height: 40; clip: true
        Rectangle { width: 80; height: 80; color: "red" } }
    // text rotated on a compass rose
    Repeater { model: 12
        Text { x: 520 + 40 * Math.sin(index * Math.PI / 6) - width / 2
               y: 150 - 40 * Math.cos(index * Math.PI / 6) - height / 2
               rotation: index * 30; text: index * 3; color: "white"; font.pixelSize: 14 } }
}
"""


def case_effects():
    v = view_from_qml(EFFECTS_QML, 600, 300)
    if v is None:
        return
    n = wait_frames(v, 5)
    check("frames presented", n >= 5, "%d frames" % n)
    img = grab(v, "effects")
    if img.isNull():
        check("grab", False)
        return
    g = lambda x, y: px(img, x, y)  # noqa: E731
    out = g(34, 60)
    check("blur spreads past the shape", out[0] > 15, "5 px outside: %s" % (out,))
    check("shadow darkens below-right", g(184, 84)[0] < 60 and g(110 + 100, 30)[0] > 100,
          "shadow %s, grey %s" % (g(184, 84), g(210, 30)))
    check("mask cuts the corner", g(243, 43)[1] < 60 and g(280, 80)[1] > 200,
          "corner %s centre %s" % (g(243, 43), g(280, 80)))
    check("inverted mask punches the centre", g(280, 200)[1] < 60 and g(243, 163)[1] > 200,
          "centre %s corner %s" % (g(280, 200), g(243, 163)))
    check("even-odd hole", g(380, 80) == (0, 0, 0) and g(345, 45) != (0, 0, 0),
          "hole %s ring %s" % (g(380, 80), g(345, 45)))
    lg0, lg1 = g(343, 45), g(417, 45)
    check("linear gradient", lg0[0] > lg1[0] + 80 and lg1[2] > lg0[2] + 80,
          "left %s right %s" % (lg0, lg1))
    rc, re_ = g(380, 200), g(343, 163)
    check("radial gradient", rc[0] > re_[0] + 100, "centre %s corner %s" % (rc, re_))
    check("rectangular clip", g(470, 70)[0] > 200 and g(490, 70) == (0, 0, 0),
          "inside %s outside %s" % (g(470, 70), g(490, 70)))


# --- input -----------------------------------------------------------------

INPUT_QML = """
import QtQuick
import Probe 1.0
Item {
    id: root; width: 400; height: 300
    property real pinchMax: 1.0
    property real pinchRotMax: 0.0
    property real pinchPanMax: 0.0
    property int shortcutHits: 0
    property string keysSeen: ""
    Rectangle { id: map; objectName: "map"; x: root.width / 2; y: 0; width: root.width / 2; height: root.height; color: "#204020"
        PinchHandler { id: ph; target: null
            onActiveScaleChanged: if (active) root.pinchMax = Math.max(root.pinchMax, activeScale)
            onActiveRotationChanged: if (active && Math.abs(activeRotation) > Math.abs(root.pinchRotMax)) root.pinchRotMax = activeRotation
            onActiveTranslationChanged: if (active && Math.abs(activeTranslation.x) > Math.abs(root.pinchPanMax)) root.pinchPanMax = activeTranslation.x } }
    KnobItem { id: knob; objectName: "knob"; x: 20; y: 20; width: root.width / 2 - 40; height: root.height - 40
        focus: true
        Keys.onPressed: (e) => { root.keysSeen += e.text } }
    Shortcut { sequence: "B"; onActivated: root.shortcutHits += 1 }
}
"""


class KnobItem(QQuickItem):
    """Stands in for an instrument's value: takes the wheel as the knob,
    presses as touch, and key presses in Python."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptedMouseButtons(Qt.MouseButton.AllButtons)
        self.setAcceptTouchEvents(True)
        self.wheel = 0
        self.presses = 0
        self.keys = []

    def wheelEvent(self, e):
        self.wheel += e.angleDelta().y()
        e.accept()

    def mousePressEvent(self, e):
        self.presses += 1
        e.accept()

    def mouseReleaseEvent(self, e):
        e.accept()

    def keyPressEvent(self, e):
        self.keys.append(e.key())
        if e.matches(QKeySequence.StandardKey.Paste):
            self.keys.append("paste")
        e.ignore()   # let Keys.onPressed see it too


class AppFilter(QObject):
    def __init__(self):
        super().__init__()
        self.seen = []

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t in (QEvent.Type.Wheel, QEvent.Type.MouseButtonPress,
                 QEvent.Type.TouchBegin, QEvent.Type.KeyPress):
            self.seen.append((t.name, type(obj).__name__))
        return False


def case_input():
    from PyQt6.QtQml import qmlRegisterType
    qmlRegisterType(KnobItem, "Probe", 1, 0, "KnobItem")
    filt = AppFilter()
    QGuiApplication.instance().installEventFilter(filt)
    v = view_from_qml(INPUT_QML)
    if v is None:
        return
    wait_frames(v, 3)
    root = v.rootObject()
    knob = root.findChild(QQuickItem, "knob")
    spin(100)
    pos = QPointF(100, 70)
    gpos = QPointF(v.mapToGlobal(pos.toPoint()))
    we = QWheelEvent(pos, gpos, QPoint0(), QPoint120(), Qt.MouseButton.NoButton,
                     Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    QGuiApplication.sendEvent(v, we)
    check("wheel reaches the item under the pointer (the knob)", knob.wheel == 120,
          "angle %d" % knob.wheel)
    for t in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
        me = QMouseEvent(t, pos, gpos, Qt.MouseButton.LeftButton,
                         Qt.MouseButton.LeftButton if t == QEvent.Type.MouseButtonPress
                         else Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        QGuiApplication.sendEvent(v, me)
    check("press reaches the item", knob.presses == 1, "%d presses" % knob.presses)
    # keys: to the focused item, Python keyPressEvent then Keys.onPressed
    knob.forceActiveFocus()
    for key, txt, mod in ((Qt.Key.Key_A, "a", Qt.KeyboardModifier.NoModifier),
                          (Qt.Key.Key_V, "v", Qt.KeyboardModifier.ControlModifier)):
        QGuiApplication.sendEvent(v, QKeyEvent(QEvent.Type.KeyPress, key, mod, txt))
        QGuiApplication.sendEvent(v, QKeyEvent(QEvent.Type.KeyRelease, key, mod, txt))
    check("one active focus item", v.activeFocusItem() is knob,
          type(v.activeFocusItem()).__name__)
    check("keys reach the focused item in Python", Qt.Key.Key_A in knob.keys,
          str(knob.keys))
    check("QKeySequence.matches in a Python key handler", "paste" in knob.keys,
          str(knob.keys))
    check("QML Keys.onPressed", "a" in root.property("keysSeen"),
          repr(root.property("keysSeen")))
    # A QML Shortcut fires from the platform's key path (the shortcut map),
    # which a sendEvent bypasses: it is checked live (B) below.
    # Touch: a QTouchEvent built in Python does not reach a PinchHandler (its
    # QPointingDevice is not registered with the platform), so the pinch is
    # measured live: with QUICK6_LIVE_SECS the window goes full screen and
    # waits while tools/quick6/inject.py drives the real touchscreen, wheel
    # and keyboard nodes.
    live = float(os.environ.get("QUICK6_LIVE_SECS", "0"))
    expect = os.environ.get("QUICK6_LIVE_EXPECT", "pinch,wheel,key").split(",")
    if live > 0:
        map_ = root.findChild(QQuickItem, "map")
        # full screen on the screen at the layout's top-left corner, where
        # inject.py parks the pointer
        first = min(QGuiApplication.screens(),
                    key=lambda sc: (sc.geometry().y(), sc.geometry().x()))
        v.setScreen(first)
        v.showFullScreen()
        spin(500)
        g = map_.mapToGlobal(QPointF(map_.width() / 2, map_.height() / 2))
        with open(os.environ.get("QUICK6_READY", "/tmp/quick6.ready"), "w") as f:
            f.write("%d %d %d %d\n" % (g.x(), g.y(), v.width(), v.height()))
        w0, k0 = knob.wheel, len(knob.keys)
        filt.seen.clear()
        spin(live * 1000)
        sc, rot, pan = (root.property("pinchMax"), root.property("pinchRotMax"),
                        root.property("pinchPanMax"))
        check("live window", True, "on %s, %dx%d" % (v.screen().name(), v.width(), v.height()))
        if "pinch" in expect:
            # inject.py spreads 2x, twists 30 deg and moves 40 px; the
            # handler's drag threshold takes the first few px of each
            check("live pinch scale (PinchHandler, real touchscreen)", sc > 1.3,
                  "max scale %.2f (sent 2.0)" % sc)
            check("live pinch rotation", abs(rot) > 10, "max rotation %.1f deg (sent 30)" % rot)
            check("live pinch pan", abs(pan) > 10, "max pan %.1f px (sent 40)" % pan)
        if "wheel" in expect:
            check("live wheel reaches the knob item", knob.wheel != w0,
                  "angle %d (sent 3 notches)" % (knob.wheel - w0))
        if "key" in expect:
            check("live key reaches the focused item", Qt.Key.Key_A in knob.keys[k0:],
                  str(knob.keys[k0:]))
            check("live QML Shortcut (B)", root.property("shortcutHits") >= 1,
                  "%d hits" % root.property("shortcutHits"))
        check("live events the application filter saw", True, str(sorted(set(filt.seen))))
        return
    kinds = sorted(set(filt.seen))
    check("application event filter sees window and item events",
          any(o == "QQuickView" for _, o in kinds) and any(o == "KnobItem" for _, o in kinds),
          str(kinds))


def QPoint0():
    from PyQt6.QtCore import QPoint
    return QPoint(0, 0)


def QPoint120():
    from PyQt6.QtCore import QPoint
    return QPoint(0, 120)


# --- text layout -------------------------------------------------------------

def case_text():
    from PyQt6.QtGui import QFontDatabase, QFontInfo, QTextLayout
    here = os.path.dirname(os.path.abspath(__file__))
    fdir = os.environ.get("QUICK6_FONT_DIR",
                          os.path.join(here, "..", "..", "src", "pyefis", "fonts"))
    for f in sorted(os.listdir(fdir)) if os.path.isdir(fdir) else []:
        if f.lower().endswith((".ttf", ".otf")):
            QFontDatabase.addApplicationFont(os.path.join(fdir, f))
    fams = []
    for fam in ("B612", "B612 Mono", "DejaVu Sans Condensed", "DejaVu Sans"):
        real = QFontInfo(QFont(fam)).family().split(" [")[0]
        # information: which of pyEfis's families this bench has
        check("font %s present" % fam, True, "resolves to %s" % real)
        if real == fam:
            fams.append(fam)
    strings = ["ALT 12500", "GS 142 KT", "KSBA RWY 07 ILS", "-0.5 NM XTK",
               "W", "33", "BARO 29.92", "Mmmmiiii"]
    qml = ("import QtQuick\nItem { width: 600; height: 300\n"
           "Column { id: col; objectName: 'col' } }\n")
    v = view_from_qml(qml, 600, 300)
    if v is None:
        return
    eng = v.engine()
    col = v.rootObject().findChild(QQuickItem, "col")
    comp = QQmlComponent(eng)
    comp.setData(QByteArray(b"import QtQuick\nText { }"), QUrl())
    worst = {"qt": 0.0, "native": 0.0, "curve": 0.0}
    worst_layout = dict(worst)
    where = {}
    rt = {"qt": 0, "native": 1, "curve": 2}
    for fam, size in [(a, b) for a in fams for b in (12, 16, 20, 28, 40)]:
        f = QFont(fam)
        f.setPixelSize(size)
        fm = QFontMetricsF(f)
        for s in strings:
            for name, r in rt.items():
                t = comp.create()
                if t is None:
                    worst[name] = float("nan")
                    continue
                t.setParentItem(col)
                t.setProperty("font", f)
                t.setProperty("renderType", r)
                t.setProperty("text", s)
                cw = float(t.property("contentWidth"))
                lay = QTextLayout(s, f)
                lay.beginLayout()
                ln = lay.createLine()
                lay.endLayout()
                dl = abs(cw - ln.naturalTextWidth())
                worst_layout[name] = max(worst_layout[name], dl)
                d = abs(cw - fm.horizontalAdvance(s))
                if d >= worst[name]:
                    worst[name] = d
                    where[name] = "%s %dpx %r: Text %.2f, QFontMetricsF %.2f" % (
                        fam, size, s, cw, fm.horizontalAdvance(s))
    for name, d in worst_layout.items():
        check("Text width equals QTextLayout's natural width (%s rendering)" % name,
              d <= 0.5, "worst difference %.2f px" % d)
    for name, d in worst.items():
        # information, not a pass/fail: horizontalAdvance leaves out the last
        # glyph's overhang, which a laid-out line (widgets' too) includes
        check("Text width against QFontMetricsF.horizontalAdvance (%s rendering)" % name,
              True, "worst difference %.2f px (%s)" % (d, where.get(name)))
    f = QFont(fams[0] if fams else "")
    f.setPixelSize(20)
    f.setStretch(QFont.Stretch.Condensed)
    t = comp.create()
    t.setParentItem(col)
    t.setProperty("font", f)
    t.setProperty("text", "ALT 12500")
    back = t.property("font")
    check("a QFont set from Python keeps its stretch", back.stretch() == f.stretch(),
          "set %s got %s" % (f.stretch(), back.stretch()))
    check("a QFont set from Python keeps its pixel size", back.pixelSize() == 20,
          "got %s" % back.pixelSize())
    wait_frames(v, 3)
    grab(v, "text")


# --- the rest of the system ---------------------------------------------------

REGISTRY = {
    "readout": """import QtQuick
Rectangle { property string label: "ALT"; property real value: 0
    property color textColor: "white"; color: "#202830"
    Text { anchors.centerIn: parent; color: parent.textColor
           text: parent.label + " " + Math.round(parent.value); font.pixelSize: 18 } }""",
    "bar": """import QtQuick
Rectangle { property real fraction: 0.5; color: "#333333"
    Rectangle { width: parent.width * parent.fraction; height: parent.height; color: "lime" } }""",
}

CONTROLS_QML = """
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
Item {
    width: 400; height: 300
    ColumnLayout { anchors.fill: parent
        TabBar { id: tabs; TabButton { text: "FPL" } TabButton { text: "NRST" } }
        StackLayout { currentIndex: tabs.currentIndex; Layout.fillHeight: true; Layout.fillWidth: true
            ScrollView { clip: true
                TableView { columnSpacing: 2; rowSpacing: 2
                    model: 30
                    delegate: Rectangle { implicitWidth: 100; implicitHeight: 20; color: "#202830"
                        Text { text: index; color: "white" } } } }
            Column { CheckBox { text: "Charts" } Button { text: "Back"
                background: Rectangle { color: parent.down ? "#38444F" : "#202830"; radius: 6 } } } } }
}
"""


class ImgProvider(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)
        self.images = {}

    def requestImage(self, id_, size):
        img = self.images.get(id_.split("?")[0], QImage())
        return img, img.size()


def case_builder():
    prov = ImgProvider()
    qml = """import QtQuick
Rectangle { width: 600; height: 300; color: "black"
    Item { id: screen; objectName: "screen"; anchors.fill: parent }
    Image { objectName: "worker"; x: 250; y: 10; width: 100; height: 100; cache: false }
    Image { objectName: "plate"; x: 360; y: 10; width: 100; height: 130; cache: false }
    ShaderEffectSource { objectName: "mag"; x: 470; y: 10; width: 120; height: 120
        sourceItem: screen; sourceRect: Qt.rect(0, 0, 60, 60); live: true }
}"""
    v = QQuickView()
    v.engine().addImageProvider("probe", prov)
    comp_dir = os.path.join(os.environ.get("QUICK6_TMP", "/tmp"), "quick6")
    os.makedirs(comp_dir, exist_ok=True)
    p = os.path.join(comp_dir, "builder.qml")
    open(p, "w").write(qml)
    v.setSource(QUrl.fromLocalFile(p))
    v.resize(600, 300)
    v.setTitle("QUICK6-builder")
    v.show()
    root = v.rootObject()
    screen = root.findChild(QQuickItem, "screen")
    eng = v.engine()
    # the screen builder: a name -> a component; options -> properties;
    # geometry after creation (move_resize_inst)
    placed = []
    yaml_like = [("readout", dict(label="IAS", value=142.4, textColor="yellow"), (10, 10, 200, 40)),
                 ("bar", dict(fraction=0.25), (10, 60, 200, 20))]
    ok = True
    why = []
    for name, opts, (x, y, w, h) in yaml_like:
        c = QQmlComponent(eng)
        c.setData(QByteArray(REGISTRY[name].encode()), QUrl())
        obj = c.create()
        if obj is None:
            ok = False
            why.append("%s: %s" % (name, [e.toString() for e in c.errors()]))
            continue
        obj.setParentItem(screen)
        for k, val in opts.items():
            if not obj.setProperty(k, val):
                ok = False
                why.append("%s.%s refused" % (name, k))
        obj.setX(x); obj.setY(y); obj.setWidth(w); obj.setHeight(h)
        placed.append(obj)
    check("instrument built by name, options set as properties", ok, "; ".join(why) or
          "%d placed" % len(placed))
    bad = placed[0].setProperty("no_such_option", 1)
    check("an unknown option is detectable", True,
          "setProperty on an undeclared name returns %s (QObject adds a dynamic "
          "property; the builder must check metaObject().indexOfProperty)" % bad)
    # a user-described instrument: items built at run time from a description
    desc = {"shapes": [{"kind": "circle", "r": 30, "fill": "#3060ff"},
                       {"kind": "text", "text": "OIL", "size": 14}]}
    parts = []
    for s in desc["shapes"]:
        if s["kind"] == "circle":
            parts.append('Rectangle { x: 10; y: 100; width: %d; height: %d; radius: %d; color: "%s" }'
                         % (2 * s["r"], 2 * s["r"], s["r"], s["fill"]))
        else:
            parts.append('Text { x: 25; y: 120; text: "%s"; color: "white"; font.pixelSize: %d }'
                         % (s["text"], s["size"]))
    c = QQmlComponent(eng)
    c.setData(QByteArray(("import QtQuick\nItem {\n%s\n}" % "\n".join(parts)).encode()), QUrl())
    d = c.create()
    if d is not None:
        d.setParentItem(screen)
    check("a described instrument built at run time", d is not None,
          str([e.toString() for e in c.errors()]))
    # an image painted on a worker thread (the map layers' bake), then shown
    done = threading.Event()

    def bake():
        img = QImage(100, 100, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(QColor("darkblue"))
        p_ = QPainter(img)
        p_.setRenderHint(QPainter.RenderHint.Antialiasing)
        p_.setBrush(QColor("orange"))
        p_.drawEllipse(10, 10, 80, 80)
        p_.end()
        prov.images["worker"] = img
        done.set()
    threading.Thread(target=bake, name="bake").start()
    done.wait(5)
    root.findChild(QObject, "worker").setProperty("source", "image://probe/worker?1")
    # QtPdf: a one-page PDF written with QPdfWriter, rendered to an image
    try:
        from PyQt6.QtGui import QPdfWriter, QPageSize
        from PyQt6.QtPdf import QPdfDocument
        pdf = os.path.join(comp_dir, "plate.pdf")
        wtr = QPdfWriter(pdf)
        wtr.setPageSize(QPageSize(QPageSize.PageSizeId.A5))
        pp = QPainter(wtr)
        pp.setPen(QColor("black"))
        f = QFont("DejaVu Sans")
        f.setPointSize(40)
        pp.setFont(f)
        pp.drawText(200, 800, "ILS 07")
        pp.fillRect(200, 1200, 1500, 600, QColor("red"))
        pp.end()
        doc = QPdfDocument(None)
        doc.load(pdf)
        pimg = doc.render(0, QSize(100, 130))
        prov.images["plate"] = pimg
        root.findChild(QObject, "plate").setProperty("source", "image://probe/plate?1")
        check("QtPdf renders a page to an image", not pimg.isNull() and doc.pageCount() == 1,
              "status %s, %d pages, %dx%d" % (doc.status().name, doc.pageCount(),
                                              pimg.width(), pimg.height()))
    except Exception as e:  # noqa: BLE001
        check("QtPdf renders a page to an image", False, repr(e))
    n = wait_frames(v, 5)
    img = grab(v, "builder")
    check("frames presented", n >= 5, "%d frames" % n)
    if not img.isNull():
        g = lambda x, y: px(img, x, y)  # noqa: E731
        check("worker-thread image shown", near(g(300, 60), (255, 165, 0)),
              "centre %s" % (g(300, 60),))
        check("placed instrument drawn at its geometry", near(g(15, 70), (0, 255, 0)),
              "bar at (15,70) %s" % (g(15, 70),))
        check("live magnifier (ShaderEffectSource) shows the readout",
              near(g(500, 40), (32, 40, 48), 20), "2x of the readout's corner, at (500,40): %s"
              % (g(500, 40),))
        pl = [g(360 + x, 10 + y) for x in range(0, 100, 5) for y in range(0, 130, 5)]
        check("the PDF page drawn", any(c[0] > 200 and c[1] < 80 for c in pl),
              "red ink found" if any(c[0] > 200 and c[1] < 80 for c in pl) else "no red ink")
    # an item grab (touch_adjust's magnifier grabs an instrument today)
    res = placed[0].grabToImage()
    got = {}
    if res is not None:
        res.ready.connect(lambda: got.setdefault("img", res.image()))
        end = time.monotonic() + 3
        while "img" not in got and time.monotonic() < end:
            v.update()
            QGuiApplication.processEvents()
            time.sleep(0.01)
    gi = got.get("img")
    check("item grab (asynchronous)", gi is not None and not gi.isNull(),
          "%s" % ("%dx%d" % (gi.width(), gi.height()) if gi is not None else "none"))
    # Qt Quick Controls: the modules pyEfis's pages would need
    c = QQmlComponent(eng)
    c.setData(QByteArray(CONTROLS_QML.encode()), QUrl.fromLocalFile(p))
    ctl = c.create()
    check("Controls: TabBar, StackLayout, ScrollView, TableView, CheckBox, Button",
          ctl is not None, "; ".join(e.toString() for e in c.errors())[:400])


# --- windows: one per screen ----------------------------------------------------

def case_windows():
    screens = QGuiApplication.screens()
    check("screens", len(screens) >= 1, "; ".join(
        "%s %dx%d" % (s.name(), s.geometry().width(), s.geometry().height()) for s in screens))
    wins = []
    counts = []
    for i, s in enumerate(screens):
        w = QQuickWindow()
        w.setColor(QColor(["#003060", "#603000", "#006030"][i % 3]))
        w.setScreen(s)
        w.setGeometry(s.geometry())
        w.setTitle("QUICK6-win%d" % i)
        c = [0]
        w.frameSwapped.connect(lambda c=c: c.__setitem__(0, c[0] + 1))
        w.showFullScreen()
        wins.append(w)
        counts.append(c)
    end = time.monotonic() + float(os.environ.get("QUICK6_SECS", "3"))
    while time.monotonic() < end:
        for w in wins:
            w.update()
        QGuiApplication.processEvents()
        time.sleep(0.01)
    for s, w, c in zip(screens, wins, counts):
        check("window on %s presents" % s.name(), c[0] > 10,
              "%d frames, on %s" % (c[0], w.screen().name()))


def main():
    if os.environ.get("QUICK6_GRAPHICS_API", "opengl") == "opengl" and CASE != "windows":
        # our own GL needs the OpenGL back end; on Windows the default is D3D11
        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.OpenGL)
    app = QGuiApplication(sys.argv[:1])
    start = time.monotonic()
    try:
        {"gl-node": lambda: case_gl("gl-node"),
         "gl-underlay": lambda: case_gl("gl-underlay"),
         "gl-fbo": lambda: case_gl("gl-fbo"),
         "effects": case_effects, "input": case_input, "text": case_text,
         "builder": case_builder, "windows": case_windows}[CASE]()
    except Exception:  # noqa: BLE001
        import traceback
        check("case ran", False, traceback.format_exc()[-800:])
    api = QQuickWindow.graphicsApi()
    print(json.dumps({
        "case": CASE, "summary": True,
        "pass": sum(r["ok"] for r in RESULTS), "fail": sum(not r["ok"] for r in RESULTS),
        "platform": app.platformName(), "graphics_api": api.name,
        "backend": QQuickWindow.sceneGraphBackend() or "(default)",
        "render_loop": os.environ.get("QSG_RENDER_LOOP", "(default)"),
        "qt": QT_VERSION_STR, "pyqt": PYQT_VERSION_STR,
        "secs": round(time.monotonic() - start, 2)}), flush=True)
    os._exit(0)


if __name__ == "__main__":
    main()
