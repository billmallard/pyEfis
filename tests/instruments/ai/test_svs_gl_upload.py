"""SVSGL2 (pyEfis#993, AER-8983): the SVS overlay uploads must orphan their
vertex buffer, never write into it in place.

SVSGL1 (docs/perf/svsgl1/) traced the Pi 5's SVS wait to
``QOpenGLBuffer.write(0, data, n)`` -- a glBufferSubData of a prefix -- into a
VBO that a draw earlier in the same frame still reads. Mesa's V3D driver then
submits the frame so far and blocks until the GPU finishes it: 9.2 ms per
write, 83% of the SVS draw. ``allocate(data, n)`` (glBufferData) gives the
driver a fresh store and never waits.

No GL context in CI, so the buffer, VAO, program and ``gl`` module are
recording stand-ins. The upload paths run as written. Each path uploads a
large array and then a smaller one, the case where dev overwrote a prefix.
"""
import types

import numpy as np
import pytest

from pyefis.instruments.ai import svs_gl
from pyefis.instruments.ai.svs_gl import SVSGLRenderer

_PROGRAM_ID = 7


class _Buffer:
    """Records every upload made through it."""
    instances = []

    class Type:
        VertexBuffer = 0

    class UsagePattern:
        DynamicDraw = 0

    def __init__(self, *a):
        self.uploads = []
        _Buffer.instances.append(self)

    def create(self):
        return True

    def setUsagePattern(self, p):
        pass

    def bind(self):
        return True

    def release(self):
        pass

    def allocate(self, data, n):
        self.uploads.append(("allocate", bytes(data[:n]), n))

    def write(self, offset, data, n):
        self.uploads.append(("write", bytes(data[:n]), n))


class _Vao:
    def create(self):
        return True

    def bind(self):
        pass

    def release(self):
        pass


class _Program:
    def programId(self):
        return _PROGRAM_ID

    def bind(self):
        return True

    def release(self):
        pass

    def setUniformValue(self, *a):
        pass

    def enableAttributeArray(self, *a):
        pass

    def setAttributeBuffer(self, *a):
        pass


@pytest.fixture
def renderer(monkeypatch):
    _Buffer.instances = []
    draws = []
    fake_gl = types.SimpleNamespace(
        GL_CURRENT_PROGRAM=0x8B8D, GL_FLOAT=0x1406, GL_TRIANGLES=0x0004,
        GL_LINES=0x0001,
        glGetError=lambda: 0,
        glGetIntegerv=lambda pname: _PROGRAM_ID,
        glDrawArrays=lambda mode, first, count: draws.append(count))
    monkeypatch.setattr(svs_gl, "gl", fake_gl)
    monkeypatch.setattr(svs_gl, "QOpenGLBuffer", _Buffer)
    monkeypatch.setattr(svs_gl, "QOpenGLVertexArrayObject", _Vao)

    r = object.__new__(SVSGLRenderer)
    r._patch_origin = (34.0, -120.0)
    r._frame_lat_cos = 0.8
    r._overlay_program = _Program()
    r._overlay_vao = _Vao()
    r._overlay_vbo = _Buffer()
    r._overlay_u = {"u_color": 0, "u_fog_strength": 1}
    r._overlay_a_world_pos = 0
    r._text_program = _Program()
    r._text_vao = _Vao()
    r._text_vbo = _Buffer()
    r._text_u = {"u_color": 0}
    r._text_a_world_pos = 0
    r._text_a_uv = 1
    r._layer_buffers = {}
    r._text_layer_buffers = {}
    # Constructor state that dev keeps and the fix may drop; set it so the
    # test exercises the upload, not a missing attribute.
    r._overlay_vbo_capacity = 0
    r._text_vbo_capacity = 0
    r.draws = draws
    return r


def _verts(n, cols):
    rng = np.random.default_rng(n * 10 + cols)
    v = np.empty((n, cols), dtype=np.float32)
    v[:, 0] = 34.4 + rng.random(n) * 0.01
    v[:, 1] = -119.85 + rng.random(n) * 0.01
    v[:, 2] = rng.random(n) * 1000.0
    if cols > 3:
        v[:, 3:] = rng.random((n, cols - 3))
    return v


def _draw(renderer, path, verts):
    color = (1.0, 0.0, 1.0, 1.0)
    if path == "_draw_overlay_primitive":
        renderer._draw_overlay_primitive(verts, color, svs_gl.gl.GL_LINES)
    elif path == "_draw_overlay_cached":
        renderer._draw_overlay_cached("water", verts, color,
                                      svs_gl.gl.GL_TRIANGLES)
    elif path == "_draw_text_quads":
        renderer._draw_text_quads(verts, color)
    else:
        renderer._draw_text_quads_cached("obstacles", verts, color)


_PATHS = [("_draw_overlay_primitive", 3), ("_draw_overlay_cached", 3),
          ("_draw_text_quads", 5), ("_draw_text_quads_cached", 5)]


@pytest.mark.parametrize("path,cols", _PATHS)
def test_overlay_upload_orphans_never_writes_in_place(renderer, path, cols):
    big, small = _verts(60, cols), _verts(12, cols)
    _draw(renderer, path, big)
    _draw(renderer, path, small)    # smaller: dev wrote a prefix here
    _draw(renderer, path, big)

    uploads = [u for b in _Buffer.instances for u in b.uploads]
    assert [kind for kind, _, _ in uploads] == ["allocate"] * 3
    # What the GPU receives is unchanged: the exact ENU bytes, full length.
    for (_, data, n), src in zip(uploads, (big, small, big)):
        enu = renderer._to_enu(src)
        assert n == enu.nbytes
        assert data == enu.tobytes()
    assert renderer.draws == [60, 12, 60]


@pytest.mark.parametrize("path,cols", [p for p in _PATHS if "cached" in p[0]])
def test_cached_layer_still_skips_unchanged_upload(renderer, path, cols):
    verts = _verts(40, cols)
    for _ in range(3):
        _draw(renderer, path, verts)
    uploads = [u for b in _Buffer.instances for u in b.uploads]
    assert len(uploads) == 1
    assert renderer.draws == [40, 40, 40]
