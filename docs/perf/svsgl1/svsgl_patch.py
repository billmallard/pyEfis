# SVSGL1 (AER-8918) throwaway probe patch for tools/dual_display_bench.py
# (DDB_PATCH). Never part of pyEfis.
#
# SVSGL_DIAG=1  time the SVS GL renderer's stages and every buffer upload,
#               written to $DDB_OUT.svsgl.jsonl every 10 s.
# SVSGL_FIX=1   orphan the overlay/text VBO instead of overwriting it in place:
#               QOpenGLBuffer.write(0, ...) becomes allocate(...), i.e.
#               glBufferData (a fresh BO) instead of glBufferSubData into a BO
#               that a draw earlier in the same frame still reads.
import collections
import json
import os
import time

from pyefis.instruments.ai import svs_gl as _g

DIAG = os.environ.get("SVSGL_DIAG", "") == "1"
FIX = os.environ.get("SVSGL_FIX", "") == "1"
_pn = time.perf_counter_ns
acc = collections.defaultdict(int)   # name -> ns
cnt = collections.defaultdict(int)   # name -> calls


def _timed(name, fn):
    def w(*a, **k):
        t0 = _pn()
        try:
            return fn(*a, **k)
        finally:
            acc[name] += _pn() - t0
            cnt[name] += 1
    return w


_Base = _g.QOpenGLBuffer


class _Buf(_Base):
    def write(self, offset, data, n):
        if FIX and offset == 0:
            return self.allocate(data, n)
        if not DIAG:
            return _Base.write(self, offset, data, n)
        t0 = _pn()
        try:
            return _Base.write(self, offset, data, n)
        finally:
            acc["buf.write(subdata)"] += _pn() - t0
            cnt["buf.write(subdata)"] += 1

    def allocate(self, *a):
        if not DIAG:
            return _Base.allocate(self, *a)
        t0 = _pn()
        try:
            return _Base.allocate(self, *a)
        finally:
            acc["buf.allocate(data)"] += _pn() - t0
            cnt["buf.allocate(data)"] += 1


_g.QOpenGLBuffer = _Buf

if DIAG:
    R = _g.SVSGLRenderer
    for m in ("draw", "_save_gl_state", "_restore_gl_state", "_ensure_heightmap",
              "_update_camera", "_draw_sky", "_render_frame", "_render_overlays",
              "_draw_overlay_primitive", "_draw_overlay_cached",
              "_draw_text_quads", "_draw_text_quads_cached"):
        if hasattr(R, m):
            raw = R.__dict__[m]
            if isinstance(raw, staticmethod):
                setattr(R, m, staticmethod(_timed(m, raw.__func__)))
            else:
                setattr(R, m, _timed(m, raw))

    class _GL:
        """Proxy for svs_gl's ``gl`` module: times the calls that can
        block on a tiled GPU."""
        _T = ("glDrawElements", "glDrawArrays", "glGetIntegerv", "glGetError",
              "glTexImage2D", "glTexSubImage2D", "glFinish", "glFlush",
              "glReadPixels")

        def __init__(self, mod):
            self._m = mod
            for n in self._T:
                if hasattr(mod, n):
                    setattr(self, n, _timed("gl." + n, getattr(mod, n)))

        def __getattr__(self, n):
            return getattr(self._m, n)

    _g.gl = _GL(_g.gl)

    import threading
    _out = os.environ["DDB_OUT"] + ".svsgl.jsonl"

    def _loop():
        last = time.time()
        while True:
            time.sleep(10)
            now = time.time()
            dt = now - last
            last = now
            a, c = dict(acc), dict(cnt)
            acc.clear()
            cnt.clear()
            rec = {"t": now, "dt": dt, "fix": FIX,
                   "ms_per_s": {k: round(v / 1e6 / dt, 2) for k, v in sorted(a.items())},
                   "calls_per_s": {k: round(v / dt, 1) for k, v in sorted(c.items())}}
            with open(_out, "a") as f:
                f.write(json.dumps(rec) + "\n")

    threading.Thread(target=_loop, daemon=True).start()
