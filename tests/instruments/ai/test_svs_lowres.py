"""SVSLOWRES1 (AER-9540): the SVS terrain at a reduced resolution, scaled up
under full-resolution overlays and symbology.

No GL context in CI, so the GL module and the Qt GL classes are recording
stand-ins and the frame's passes are recorded by name. What a real GL stack
draws is shown by svs_capture frames and the Pi runs (docs/perf/svslowres1).
"""
import pytest

from pyefis.instruments.ai import svs_gl, svs_lowres
from pyefis.instruments.ai.svs import SVSRenderer
from pyefis.instruments.ai.svs_gl import ScaledTarget, SVSGLRenderer
from pyefis.screens.screenbuilder_factory import _build_svs_cfg


# ------------------------------------------------------------ the option

@pytest.mark.parametrize("value,want", [
    (None, 1.0), ("", 1.0), ("abc", 1.0), (float("nan"), 1.0),
    (float("inf"), 1.0), (-float("inf"), 1.0),
    (1.0, 1.0), (1, 1.0), ("0.7", 0.7), (0.7, 0.7), (0.5, 0.5),
    (svs_lowres.RENDER_SCALE_MIN, svs_lowres.RENDER_SCALE_MIN),
    (0.07, svs_lowres.RENDER_SCALE_MIN), (0.0, svs_lowres.RENDER_SCALE_MIN),
    (-1.0, svs_lowres.RENDER_SCALE_MIN), (1.5, 1.0), (100, 1.0)])
def test_render_scale_reads_a_bounded_scale(value, want):
    assert svs_lowres.render_scale(value) == want


def test_default_is_full_resolution():
    assert svs_lowres.DEFAULT_RENDER_SCALE == 1.0
    assert SVSRenderer({"enabled": True}).render_scale == 1.0


def test_screen_option_reaches_the_renderer():
    # A screen's flat svs_render_scale is the render_scale svs.py reads.
    cfg = _build_svs_cfg({"svs_enabled": True, "svs_render_scale": 0.7})
    assert SVSRenderer(cfg).render_scale == 0.7


@pytest.mark.parametrize("w,h,scale,want", [
    (1248, 1200, 0.7, (874, 840)), (1248, 1200, 0.5, (624, 600)),
    (800, 480, 0.85, (680, 408)), (3, 3, 0.25, (1, 1)), (1, 1, 0.25, (1, 1))])
def test_scaled_size(w, h, scale, want):
    assert svs_lowres.scaled_size(w, h, scale) == want


# ------------------------------------------------------- recording GL

class _Name(int):
    """A GL constant: an integer (numpy takes it) that compares equal to
    its own name; bitwise OR joins names."""
    _ids = {}

    def __new__(cls, name):
        v = int.__new__(cls, cls._ids.setdefault(name, 0x1000 + len(cls._ids)))
        v.name = name
        return v

    def __eq__(self, other):
        if isinstance(other, str):
            return self.name == other
        return int.__eq__(self, other)

    def __ne__(self, other):
        return not self == other

    def __hash__(self):
        return hash(self.name)

    def __repr__(self):
        return self.name

    def __or__(self, other):
        return _Name(self.name + "|" + other.name)


class _GL:
    """GL_* names are themselves (strings); every gl* call is recorded.
    Queries answer from ``state``."""

    def __init__(self, **state):
        self.calls = []
        self.state = {"GL_FRAMEBUFFER_BINDING": 5, "GL_TEXTURE_BINDING_2D": 0,
                      "GL_SAMPLES": 4, "GL_MAX_SAMPLES": 4,
                      "GL_BLEND_SRC_RGB": 1, "GL_BLEND_DST_RGB": 2,
                      "GL_BLEND_SRC_ALPHA": 3, "GL_BLEND_DST_ALPHA": 4,
                      "enabled": {"GL_SCISSOR_TEST": True,
                                  "GL_STENCIL_TEST": False,
                                  "GL_BLEND": True},
                      "clear": (0.1, 0.2, 0.3, 0.4),
                      "status": "GL_FRAMEBUFFER_COMPLETE",
                      "invalidate": True}
        self.state.update(state)
        self._next = 100

    def __getattr__(self, name):
        if name.startswith("GL_"):
            return _Name(name)
        if not name.startswith("gl"):
            raise AttributeError(name)

        def call(*a):
            self.calls.append((name, a))
            return self._answer(name, a)
        return call

    def _answer(self, name, a):
        if name == "glGetIntegerv":
            return self.state[a[0]]
        if name == "glIsEnabled":
            return self.state["enabled"].get(a[0], False)
        if name == "glGetFloatv":
            return self.state["clear"]
        if name == "glCheckFramebufferStatus":
            return self.state["status"]
        if name.startswith("glGen"):
            self._next += 1
            return self._next
        if name == "glInvalidateFramebuffer" and not self.state["invalidate"]:
            raise RuntimeError("no glInvalidateFramebuffer")
        return None

    def names(self):
        return [n for n, _ in self.calls]

    def args(self, name):
        return [a for n, a in self.calls if n == name]


class _Program:
    def addShaderFromSourceCode(self, *a):
        return True

    def link(self):
        return True

    def log(self):
        return ""

    def attributeLocation(self, n):
        return 0

    def uniformLocation(self, n):
        return 1

    def bind(self):
        return True

    def release(self):
        pass

    def enableAttributeArray(self, *a):
        pass

    def setAttributeBuffer(self, *a):
        pass

    def setUniformValue(self, *a):
        pass


class _Obj:
    """Stand-in for QOpenGLVertexArrayObject / QOpenGLBuffer."""
    class Type:
        VertexBuffer = 0

    def __init__(self, *a):
        pass

    def create(self):
        return True

    def bind(self):
        return True

    def release(self):
        pass

    def allocate(self, *a):
        pass


@pytest.fixture
def fake_gl(monkeypatch):
    g = _GL()
    monkeypatch.setattr(svs_gl, "gl", g)
    monkeypatch.setattr(svs_gl, "QOpenGLShaderProgram", _Program)
    monkeypatch.setattr(svs_gl, "QOpenGLVertexArrayObject", _Obj)
    monkeypatch.setattr(svs_gl, "QOpenGLBuffer", _Obj)
    g.monkeypatch = monkeypatch
    return g


# ------------------------------------------------------ the target

def test_target_builds_once_per_size(fake_gl):
    t = ScaledTarget()
    assert t.ensure("H", (874, 840))
    assert fake_gl.args("glRenderbufferStorage") == [
        ("GL_RENDERBUFFER", "GL_DEPTH24_STENCIL8", 874, 840)]
    assert t.ensure("H", (874, 840))
    assert len(fake_gl.args("glRenderbufferStorage")) == 1
    assert t.ensure("H", (624, 600))  # a new size: storage again
    assert fake_gl.args("glRenderbufferStorage")[-1] == (
        "GL_RENDERBUFFER", "GL_DEPTH24_STENCIL8", 624, 600)
    assert [a[3:5] for a in fake_gl.args("glTexImage2D")] == [
        (874, 840), (624, 600)]
    # ... into the same objects: one texture, one framebuffer.
    assert fake_gl.names().count("glGenTextures") == 1
    assert fake_gl.names().count("glGenFramebuffers") == 1
    # The AI surface's framebuffer and texture binding are put back.
    assert fake_gl.args("glBindFramebuffer")[-1] == ("GL_FRAMEBUFFER", 5)
    assert fake_gl.args("glBindTexture")[-1] == ("GL_TEXTURE_2D", 0)


def test_target_is_single_sample_whatever_the_surface(fake_gl):
    # A 4x target cost 5 of the 8.4 ms 0.7 saves on the Pi 5: no
    # multisample storage, no resolve, even on a 4x AI surface.
    fake_gl.state["GL_SAMPLES"] = 4
    t = ScaledTarget()
    assert t.ensure("H", (874, 840))
    t.begin()
    t.end((1248, 1200))
    names = fake_gl.names()
    assert "glRenderbufferStorageMultisample" not in names
    assert "glBlitFramebuffer" not in names
    assert ("GL_SAMPLES",) not in fake_gl.args("glGetIntegerv")


def test_incomplete_target_falls_back_to_full_resolution(fake_gl, caplog):
    fake_gl.state["status"] = "GL_FRAMEBUFFER_UNSUPPORTED"
    t = ScaledTarget()
    assert t.ensure("H", (874, 840)) is False
    assert t.failed
    assert "drawing at full resolution" in caplog.text
    # Never retried: one warning, no more GL work.
    n = len(fake_gl.calls)
    assert t.ensure("H", (874, 840)) is False
    assert len(fake_gl.calls) == n


def test_begin_end_restore_the_ai_surface(fake_gl):
    t = ScaledTarget()
    t.ensure("H", (874, 840))
    fake_gl.calls.clear()
    t.begin()
    assert fake_gl.args("glBindFramebuffer") == [("GL_FRAMEBUFFER", t._fbo)]
    assert fake_gl.args("glViewport") == [(0, 0, 874, 840)]
    assert ("GL_SCISSOR_TEST",) in fake_gl.args("glDisable")
    assert fake_gl.args("glClearColor") == [(0.0, 0.0, 0.0, 0.0)]
    fake_gl.calls.clear()
    t.end((1248, 1200))
    # Depth dropped before the AI surface is bound again.
    inv = fake_gl.args("glInvalidateFramebuffer")
    assert [(a[0], a[1], list(a[2])) for a in inv] == [
        ("GL_FRAMEBUFFER", 1, [_Name("GL_DEPTH_STENCIL_ATTACHMENT")])]
    names = fake_gl.names()
    assert names.index("glInvalidateFramebuffer") < names.index(
        "glBindFramebuffer")
    assert fake_gl.args("glBindFramebuffer") == [("GL_FRAMEBUFFER", 5)]
    assert fake_gl.args("glViewport") == [(0, 0, 1248, 1200)]
    assert fake_gl.args("glClearColor") == [(0.1, 0.2, 0.3, 0.4)]
    assert fake_gl.args("glEnable") == [("GL_SCISSOR_TEST",)]


def test_end_without_invalidate_still_rebinds(fake_gl):
    # A stack without glInvalidateFramebuffer (desktop GL below 4.3).
    fake_gl.state["invalidate"] = False
    t = ScaledTarget()
    t.ensure("H", (874, 840))
    for _ in range(2):
        t.begin()
        t.end((1248, 1200))
    assert fake_gl.args("glBindFramebuffer")[-1] == ("GL_FRAMEBUFFER", 5)
    # Tried once, then left alone.
    assert fake_gl.names().count("glInvalidateFramebuffer") == 1


def test_composite_is_premultiplied_and_restores_blend(fake_gl):
    fake_gl.state["enabled"]["GL_BLEND"] = False
    t = ScaledTarget()
    t.ensure("H", (874, 840))
    fake_gl.calls.clear()
    t.composite()
    assert fake_gl.args("glBlendFunc") == [("GL_ONE",
                                             "GL_ONE_MINUS_SRC_ALPHA")]
    assert fake_gl.args("glBindTexture") == [("GL_TEXTURE_2D", t._tex)]
    assert fake_gl.args("glDrawArrays") == [("GL_TRIANGLE_STRIP", 0, 4)]
    assert fake_gl.args("glBlendFuncSeparate") == [(1, 2, 3, 4)]
    assert fake_gl.args("glDisable") == [("GL_BLEND",)]


# ------------------------------------------------------- the frame

class _Parent:
    def __init__(self, scale):
        self.render_scale = scale


class _Recorder:
    """A ScaledTarget stand-in that records into the frame's log."""
    def __init__(self, log, ok=True):
        self.log, self.ok, self.failed = log, ok, False
        self.ensured = []

    def ensure(self, header, size):
        self.ensured.append(size)
        if not self.ok:
            self.failed = True
        return self.ok

    def begin(self):
        self.log.append("begin")

    def end(self, vp):
        self.log.append(("end", vp))

    def composite(self):
        self.log.append("composite")


def _frame(fake_gl, scale, target_ok=True):
    log = []
    r = object.__new__(SVSGLRenderer)
    r._parent = _Parent(scale)
    r._scaled = None
    r._frame_viewport_px = (1248, 1200)
    r._surface_samples = None
    r._shader_header = lambda: "H"

    r._draw_terrain = lambda *a: log.append("terrain")
    r._render_overlays = lambda *a: log.append("overlays")
    made = []

    def make():
        made.append(_Recorder(log, target_ok))
        return made[-1]
    fake_gl.monkeypatch.setattr(svs_gl, "ScaledTarget", make)
    r._render_frame(624, 600, 34.4, -119.8, 4500.0, 0.0, 0.0, 87.0, 20.0)
    return log, made, r


def test_full_scale_draws_as_before(fake_gl):
    log, made, _ = _frame(fake_gl, 1.0)
    assert log == ["terrain", "overlays"]
    assert made == []                      # no target is ever built
    assert "glGetIntegerv" not in fake_gl.names()


def test_scaled_frame_draws_terrain_offscreen_then_overlays(fake_gl):
    log, made, r = _frame(fake_gl, 0.7)
    assert log == ["begin", "terrain", ("end", (1248, 1200)), "composite",
                   "overlays"]
    assert made[0].ensured == [(874, 840)]


def test_target_unavailable_draws_full_resolution(fake_gl):
    log, _, _ = _frame(fake_gl, 0.7, target_ok=False)
    assert log == ["terrain", "overlays"]


def test_terrain_failure_still_rebinds_the_ai_surface(fake_gl):
    # The draw-failure path (SVS UNAVAIL after three) sees the exception,
    # with the AI's framebuffer bound again and nothing composited.
    log = []
    r = object.__new__(SVSGLRenderer)
    r._parent = _Parent(0.7)
    r._scaled = _Recorder(log)
    r._frame_viewport_px = (1248, 1200)
    r._shader_header = lambda: "H"

    def terrain(*a):
        log.append("terrain")
        raise RuntimeError("terrain")
    r._draw_terrain = terrain
    with pytest.raises(RuntimeError):
        r._draw_terrain_scaled(34.4, -119.8, 4500.0)
    assert log == ["begin", "terrain", ("end", (1248, 1200))]


def test_scale_read_each_frame(fake_gl):
    # A scale set back to 1 draws full resolution on the next frame.
    log, made, r = _frame(fake_gl, 0.7)
    r._parent.render_scale = 1.0
    del log[:]
    r._draw_terrain = lambda *a: log.append("terrain")
    r._render_overlays = lambda *a: log.append("overlays")
    r._render_frame(624, 600, 34.4, -119.8, 4500.0, 0.0, 0.0, 87.0, 20.0)
    assert log == ["terrain", "overlays"]
