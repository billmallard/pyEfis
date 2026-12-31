# SVSMSAA1 (AER-9539): GPUSPLIT1's switches (docs/perf/gpusplit1/switches.py,
# copied unchanged apart from the `fxaa` lever below), for sizing only.
# `GPUSPLIT_LEVER=lowres GPUSPLIT_SCALE=1.0` is the split this item tries: the
# SVS drawn into a single-sample target of the viewport's own size, then laid
# 1:1 into the AI's 4x MSAA surface under the symbology, which keeps its 4x.
#
#   fxaa     with lowres: the lay-in pass runs an edge filter (FXAA, Lottes'
#            simple variant: 5 taps to find an edge, 4 more along it) on the
#            target, so the terrain's silhouettes and coast are smoothed
#            without MSAA. Its output is premultiplied and blended so.
#
# GPUSPLIT1's own header follows.
#
# GPUSPLIT1 (pyEfis#1161): parts switched off and levers tried, for sizing
# only. The probe exec's this file before pyEfis starts (DDB_PATCH); nothing
# in pyEfis changes. Every switch is read from the environment:
#
#   GPUSPLIT_OFF    comma list of parts NOT drawn:
#                     svs      the whole SVS draw (SVSGLRenderer.draw)
#                     terrain  the clipmap terrain mesh (its glDrawElements)
#                     svsover  every SVS overlay (water, roads, obstacles,
#                              runways, flags, PAPI, traffic)
#                     water / roads / runways   one overlay family each
#                     aiover   the AI's symbology: ladder, horizon line and
#                              every paintEvent overlay (AI.terrain_only)
#   GPUSPLIT_MSAA   samples asked for on the AI's GL viewport (default: the
#                   config's, 2; the V3D grants 4 for 2)
#   GPUSPLIT_LEVER  comma list:
#                     lowres   the SVS drawn into an offscreen target at
#                              GPUSPLIT_SCALE (default 0.5) of the viewport's
#                              linear size, then scaled up (bilinear) under
#                              the symbology, which stays at full size
#                     flat     the terrain's fragment shader replaced by one
#                              flat colour (what the shading costs)
#                     occlude  the terrain not drawn behind the tapes and the
#                              HSI (scissor + stencil), as if they were opaque
#                     notex    the terrain's ground texture off (terrain_texture 0:
#                              the shader skips its three noise octaves)
#                     nogrid   the terrain's world grid off (terrain_grid 0)
import os

from OpenGL import GL as gl

from pyefis.instruments.ai import ai_widget, svs_gl

OFF = {s for s in os.environ.get("GPUSPLIT_OFF", "").split(",") if s}
LEVER = {s for s in os.environ.get("GPUSPLIT_LEVER", "").split(",") if s}
SCALE = float(os.environ.get("GPUSPLIT_SCALE", "0.5") or 0.5)
MSAA = os.environ.get("GPUSPLIT_MSAA", "")
R = svs_gl.SVSGLRenderer
print("SVSMSAA1 switches: off=%s lever=%s scale=%s msaa=%s"
      % (sorted(OFF), sorted(LEVER), SCALE, MSAA or "config"), flush=True)

if "svs" in OFF:
    R.draw = lambda self, *a, **k: None

if "terrain" in OFF:
    class _NoElements:
        def __getattr__(self, n):
            return getattr(gl, n)

        @staticmethod
        def glDrawElements(*a):
            return None
    svs_gl.gl = _NoElements()

if "svsover" in OFF:
    R._render_overlays = lambda self, *a, **k: None

_FAMILY = {"water": ("water",), "roads": ("highways",), "runways": ("runway",)}
_skip = tuple(p for f, ps in _FAMILY.items() if f in OFF for p in ps)
if _skip:
    _orig_cached = R._draw_overlay_cached

    def _cached(self, slot, *a, **k):
        if slot.startswith(_skip):
            return None
        return _orig_cached(self, slot, *a, **k)
    R._draw_overlay_cached = _cached

if "aiover" in OFF:
    _orig_pe = ai_widget.AI.paintEvent

    def _pe(self, ev):
        self.terrain_only = True
        return _orig_pe(self, ev)
    ai_widget.AI.paintEvent = _pe

if MSAA:
    _orig_sbr = ai_widget.AI.set_background_renderer

    def _sbr(self, renderer, z_value=0.5, msaa_samples=2, frame_rate=30.0):
        return _orig_sbr(self, renderer, z_value=z_value, msaa_samples=int(MSAA),
                         frame_rate=frame_rate)
    ai_widget.AI.set_background_renderer = _sbr

if LEVER & {"notex", "nogrid"}:
    # The shader's own switches (u_tex_amp, u_grid_amp = 0 skip the ground
    # texture's noise and the world grid), held at 0 whatever the config says.
    _orig_rf0 = R._render_frame

    def _render_frame_cheap(self, *a, **k):
        if "notex" in LEVER:
            self._parent.terrain_texture = 0.0
        if "nogrid" in LEVER:
            self._parent.terrain_grid = 0.0
        return _orig_rf0(self, *a, **k)
    R._render_frame = _render_frame_cheap

if "flat" in LEVER:
    svs_gl._FRAG_BODY = """
out vec4 outColor;
void main() {
    outColor = vec4(0.30, 0.45, 0.25, 1.0);
}
"""

# --------------------------------------------------------------------------
# lowres: the SVS into a small target, scaled up under the symbology
# --------------------------------------------------------------------------
_UP_VS = """
in vec2 a_pos;
out vec2 v_uv;
void main() { v_uv = a_pos * 0.5 + 0.5; gl_Position = vec4(a_pos, 0.0, 1.0); }
"""
_UP_FS = """
in vec2 v_uv;
uniform sampler2D u_tex;
out vec4 outColor;
void main() { outColor = texture(u_tex, v_uv); }
"""
# The lay-in with an edge filter. The target holds premultiplied colour with
# alpha 0 where the SVS drew nothing (the AI's sky shows there), so the edge
# measure adds alpha to luma: a terrain silhouette against the sky is an edge
# whatever the terrain's own brightness.
_FXAA_FS = """
in vec2 v_uv;
uniform sampler2D u_tex;
out vec4 outColor;
float lum(vec4 c) { return dot(c.rgb, vec3(0.299, 0.587, 0.114)) + 0.5 * c.a; }
void main() {
    vec2 px = 1.0 / vec2(textureSize(u_tex, 0));
    vec4 cM = texture(u_tex, v_uv);
    float lM = lum(cM);
    float lNW = lum(texture(u_tex, v_uv + vec2(-0.5, -0.5) * px));
    float lNE = lum(texture(u_tex, v_uv + vec2( 0.5, -0.5) * px));
    float lSW = lum(texture(u_tex, v_uv + vec2(-0.5,  0.5) * px));
    float lSE = lum(texture(u_tex, v_uv + vec2( 0.5,  0.5) * px));
    float lMin = min(lM, min(min(lNW, lNE), min(lSW, lSE)));
    float lMax = max(lM, max(max(lNW, lNE), max(lSW, lSE)));
    if (lMax - lMin < max(0.0312, lMax * 0.125)) { outColor = cM; return; }
    vec2 dir = vec2(-((lNW + lNE) - (lSW + lSE)), (lNW + lSW) - (lNE + lSE));
    float red = max((lNW + lNE + lSW + lSE) * 0.03125, 1.0 / 128.0);
    float rcpMin = 1.0 / (min(abs(dir.x), abs(dir.y)) + red);
    dir = clamp(dir * rcpMin, vec2(-8.0), vec2(8.0)) * px;
    vec4 a = 0.5 * (texture(u_tex, v_uv + dir * (1.0 / 3.0 - 0.5))
                    + texture(u_tex, v_uv + dir * (2.0 / 3.0 - 0.5)));
    vec4 b = a * 0.5 + 0.25 * (texture(u_tex, v_uv - dir * 0.5)
                               + texture(u_tex, v_uv + dir * 0.5));
    float lB = lum(b);
    outColor = (lB < lMin || lB > lMax) ? a : b;
}
"""
if "fxaa" in LEVER:
    _UP_FS = _FXAA_FS

if "lowres" in LEVER:
    import numpy as np
    from PyQt6.QtOpenGL import QOpenGLShader, QOpenGLShaderProgram

    _orig_rf = R._render_frame

    def _ensure_low(self, w, h):
        lw, lh = max(1, int(round(w * SCALE))), max(1, int(round(h * SCALE)))
        lo = getattr(self, "_gs_low", None)
        if lo is not None and lo["size"] == (lw, lh):
            return lo
        if lo is None:
            header = self._shader_header()
            prog = QOpenGLShaderProgram()
            prog.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, header + _UP_VS)
            prog.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, header + _UP_FS)
            prog.bindAttributeLocation("a_pos", 0)
            if not prog.link():
                raise RuntimeError("lowres upscale program: " + prog.log())
            vbo = gl.glGenBuffers(1)
            gl.glBindBuffer(gl.GL_ARRAY_BUFFER, vbo)
            quad = np.array([-1, -1, 1, -1, -1, 1, 1, 1], dtype=np.float32)
            gl.glBufferData(gl.GL_ARRAY_BUFFER, quad.nbytes, quad, gl.GL_STATIC_DRAW)
            gl.glBindBuffer(gl.GL_ARRAY_BUFFER, 0)
            vao = gl.glGenVertexArrays(1)
            lo = {"prog": prog, "vbo": vbo, "vao": vao,
                  "fbo": gl.glGenFramebuffers(1), "tex": gl.glGenTextures(1),
                  "depth": gl.glGenRenderbuffers(1)}
            gl.glBindVertexArray(vao)
            gl.glBindBuffer(gl.GL_ARRAY_BUFFER, vbo)
            gl.glEnableVertexAttribArray(0)
            gl.glVertexAttribPointer(0, 2, gl.GL_FLOAT, gl.GL_FALSE, 0, None)
            gl.glBindVertexArray(0)
            gl.glBindBuffer(gl.GL_ARRAY_BUFFER, 0)
            self._gs_low = lo
        lo["size"] = (lw, lh)
        gl.glBindTexture(gl.GL_TEXTURE_2D, lo["tex"])
        gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA8, lw, lh, 0, gl.GL_RGBA,
                        gl.GL_UNSIGNED_BYTE, None)
        for p, v in ((gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR), (gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR),
                     (gl.GL_TEXTURE_WRAP_S, gl.GL_CLAMP_TO_EDGE), (gl.GL_TEXTURE_WRAP_T, gl.GL_CLAMP_TO_EDGE)):
            gl.glTexParameteri(gl.GL_TEXTURE_2D, p, v)
        gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
        gl.glBindRenderbuffer(gl.GL_RENDERBUFFER, lo["depth"])
        gl.glRenderbufferStorage(gl.GL_RENDERBUFFER, gl.GL_DEPTH24_STENCIL8, lw, lh)
        gl.glBindRenderbuffer(gl.GL_RENDERBUFFER, 0)
        prev = int(gl.glGetIntegerv(gl.GL_FRAMEBUFFER_BINDING))
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, lo["fbo"])
        gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_COLOR_ATTACHMENT0, gl.GL_TEXTURE_2D,
                                  lo["tex"], 0)
        gl.glFramebufferRenderbuffer(gl.GL_FRAMEBUFFER, gl.GL_DEPTH_STENCIL_ATTACHMENT,
                                     gl.GL_RENDERBUFFER, lo["depth"])
        st = gl.glCheckFramebufferStatus(gl.GL_FRAMEBUFFER)
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, prev)
        if st != gl.GL_FRAMEBUFFER_COMPLETE:
            raise RuntimeError("lowres target incomplete: 0x%x" % st)
        print("GPUSPLIT1 lowres target %dx%d for %dx%d" % (lw, lh, w, h), flush=True)
        return lo

    def _render_frame_low(self, w, h, *a, **k):
        vpx = [int(x) for x in gl.glGetIntegerv(gl.GL_VIEWPORT)]
        lo = _ensure_low(self, vpx[2], vpx[3])
        prev = int(gl.glGetIntegerv(gl.GL_FRAMEBUFFER_BINDING))
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, lo["fbo"])
        gl.glViewport(0, 0, lo["size"][0], lo["size"][1])
        was_scissor = bool(gl.glIsEnabled(gl.GL_SCISSOR_TEST))
        gl.glDisable(gl.GL_SCISSOR_TEST)
        gl.glClearColor(0.0, 0.0, 0.0, 0.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT | gl.GL_STENCIL_BUFFER_BIT)
        try:
            _orig_rf(self, w, h, *a, **k)
        finally:
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, prev)
            gl.glViewport(*vpx)
            if was_scissor:
                gl.glEnable(gl.GL_SCISSOR_TEST)
        # Scale up: alpha 1 where the SVS drew, 0 where the AI's own
        # background shows through.
        was_blend = bool(gl.glIsEnabled(gl.GL_BLEND))
        gl.glEnable(gl.GL_BLEND)
        if "fxaa" in LEVER:
            gl.glBlendFunc(gl.GL_ONE, gl.GL_ONE_MINUS_SRC_ALPHA)
        else:
            gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        lo["prog"].bind()
        lo["prog"].setUniformValue("u_tex", 0)
        gl.glActiveTexture(gl.GL_TEXTURE0)
        gl.glBindTexture(gl.GL_TEXTURE_2D, lo["tex"])
        gl.glBindVertexArray(lo["vao"])
        gl.glDrawArrays(gl.GL_TRIANGLE_STRIP, 0, 4)
        gl.glBindVertexArray(0)
        gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
        lo["prog"].release()
        if not was_blend:
            gl.glDisable(gl.GL_BLEND)
    R._render_frame = _render_frame_low

# --------------------------------------------------------------------------
# occlude: no terrain behind the instruments that overlap the AI
# --------------------------------------------------------------------------
_OCCLUDERS = ("Airspeed_Tape", "Altimeter_Tape", "HSI", "Alt_Trend_Tape")

if "occlude" in LEVER:
    from PyQt6.QtCore import QPoint
    from PyQt6.QtWidgets import QWidget

    def _rects(self):
        """The instruments over the AI, in its viewport's GL pixels
        (origin bottom left)."""
        ai = getattr(self, "_gs_ai", None)
        if ai is None:
            return []
        vp = ai.viewport()
        dpr = vp.devicePixelRatioF()
        vh = vp.height()
        out = []
        top = ai.window()
        for wdg in top.findChildren(QWidget):
            if not wdg.isVisible() or not type(wdg).__name__.startswith(_OCCLUDERS):
                continue
            tl = vp.mapFrom(top, wdg.mapTo(top, QPoint(0, 0)))
            x, y, ww, hh = tl.x(), tl.y(), wdg.width(), wdg.height()
            x0, y0 = max(0, x), max(0, y)
            x1, y1 = min(vp.width(), x + ww), min(vh, y + hh)
            if x1 > x0 and y1 > y0:
                out.append((int(x0 * dpr), int((vh - y1) * dpr), int((x1 - x0) * dpr),
                            int((y1 - y0) * dpr)))
        return out

    _orig_pf = svs_gl.SVSGLRenderer.draw

    def _draw(self, painter, *a, **k):
        self._gs_ai = painter.device().parent() if painter.device() is not None else None
        return _orig_pf(self, painter, *a, **k)
    R.draw = _draw

    _orig_rf2 = R._render_frame

    def _render_frame_occ(self, *a, **k):
        rects = getattr(self, "_gs_rects", None)
        n = getattr(self, "_gs_rects_n", 0)
        if rects is None or n % 30 == 0:
            try:
                ai = self._gs_ai
                while ai is not None and not isinstance(ai, ai_widget.AI):
                    ai = ai.parent()
                self._gs_ai = ai
                rects = _rects(self)
            except Exception as e:  # sizing only: never break the frame
                print("GPUSPLIT1 occlude rects failed: %r" % e, flush=True)
                rects = []
            if rects != getattr(self, "_gs_rects", None):
                print("GPUSPLIT1 occlude rects %s" % rects, flush=True)
            self._gs_rects = rects
        self._gs_rects_n = n + 1
        if rects:
            gl.glEnable(gl.GL_SCISSOR_TEST)
            gl.glClearStencil(1)
            for r in rects:
                gl.glScissor(*r)
                gl.glClear(gl.GL_STENCIL_BUFFER_BIT)
            gl.glDisable(gl.GL_SCISSOR_TEST)
            gl.glClearStencil(0)
            gl.glEnable(gl.GL_STENCIL_TEST)
            gl.glStencilFunc(gl.GL_EQUAL, 0, 0xFF)
            gl.glStencilOp(gl.GL_KEEP, gl.GL_KEEP, gl.GL_KEEP)
        try:
            return _orig_rf2(self, *a, **k)
        finally:
            if rects:
                gl.glDisable(gl.GL_STENCIL_TEST)
                gl.glEnable(gl.GL_SCISSOR_TEST)
                for r in rects:
                    gl.glScissor(*r)
                    gl.glClear(gl.GL_STENCIL_BUFFER_BIT)
                gl.glDisable(gl.GL_SCISSOR_TEST)
    R._render_frame = _render_frame_occ
