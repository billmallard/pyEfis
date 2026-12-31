# SVSLOWRES1 (AER-9540): sets the SVS option render_scale for a bench run
# from SVSLOWRES_SCALE, through the renderer's own config (as a screen's
# svs_render_scale would), and prints each target the renderer builds. The
# probe exec's this file before pyEfis starts (DDB_PATCH). Unset: the
# config is untouched, so the run is the shipped default.
import os

from pyefis.instruments.ai import svs

S = os.environ.get("SVSLOWRES_SCALE", "")
print("SVSLOWRES1 scale=%s" % (S or "config"), flush=True)

if S:
    _orig_init = svs.SVSRenderer.__init__

    def _init(self, config, *a, **k):
        config = dict(config or {})
        config["render_scale"] = float(S)
        _orig_init(self, config, *a, **k)
        print("SVSLOWRES1 render_scale=%s" % self.render_scale, flush=True)
    svs.SVSRenderer.__init__ = _init

    from pyefis.instruments.ai import svs_gl
    _orig_ensure = svs_gl.ScaledTarget.ensure

    def _ensure(self, header, size):
        fresh = self.size != size
        ok = _orig_ensure(self, header, size)
        if fresh:
            print("SVSLOWRES1 target %s ok=%s" % (size, ok), flush=True)
        return ok
    svs_gl.ScaledTarget.ensure = _ensure


# SVSLOWRES_EXP (sizing only, never a design):
#   nocomp  the terrain is drawn into the target but never scaled up, so the
#           AI pass has no job to wait for (what the dependency costs)
#   calls   every GL call of the scaled path except the framebuffer switch,
#           the clear and the scale-up draw: the terrain draws into
#           the AI surface as at full scale (what the calls alone cost)
E = os.environ.get("SVSLOWRES_EXP", "")
if S and E:
    T = svs_gl.ScaledTarget
    if E == "nocomp":
        T.composite = lambda self: None
    elif E == "calls":
        from OpenGL import GL as _gl

        class _NoSwitch:
            def __getattr__(self, n):
                return getattr(_gl, n)

            @staticmethod
            def glBindFramebuffer(*a):
                return None

            @staticmethod
            def glViewport(*a):
                return None

            @staticmethod
            def glClear(*a):
                return None

            @staticmethod
            def glInvalidateFramebuffer(*a):
                return None

            @staticmethod
            def glDrawArrays(*a):
                return None
        _ns = _NoSwitch()
        for _m in ("begin", "end", "composite"):
            _f = getattr(T, _m)

            def _wrap(self, *a, _f=_f, **k):
                svs_gl.gl = _ns
                try:
                    return _f(self, *a, **k)
                finally:
                    svs_gl.gl = _gl
            setattr(T, _m, _wrap)
    print("SVSLOWRES1 experiment %s" % E, flush=True)

# SVSLOWRES_TIME=1 (sizing only): GUI-thread wall time of the SVS draw and
# each of its parts, printed every 300 frames as mean ms per frame.
if os.environ.get("SVSLOWRES_TIME"):
    import time as _time
    from pyefis.instruments.ai import svs_gl as _sg
    _acc = {}
    _n = [0]

    def _timed(owner, name):
        if not hasattr(owner, name):  # dev has no _draw_terrain
            return
        static = isinstance(owner.__dict__.get(name), staticmethod)
        f = getattr(owner, name)

        def w(*a, **k):
            t0 = _time.perf_counter()
            try:
                return f(*a, **k)
            finally:
                _acc[name] = _acc.get(name, 0.0) + _time.perf_counter() - t0
        setattr(owner, name, staticmethod(w) if static else w)
    R = _sg.SVSGLRenderer
    for _m in ("_draw_sky", "_draw_terrain", "_render_overlays", "_save_gl_state",
               "_restore_gl_state", "_ensure_heightmap", "_update_camera"):
        _timed(R, _m)
    if hasattr(_sg, "ScaledTarget"):
        for _m in ("ensure", "begin", "end", "composite"):
            _timed(_sg.ScaledTarget, _m)
    _orig_draw = R.draw

    def _draw(self, *a, **k):
        t0 = _time.perf_counter()
        try:
            return _orig_draw(self, *a, **k)
        finally:
            _acc["draw"] = _acc.get("draw", 0.0) + _time.perf_counter() - t0
            _n[0] += 1
            if _n[0] % 300 == 0:
                print("SVSLOWRES1 time n=%d %s" % (_n[0], " ".join(
                    "%s=%.3f" % (k, v * 1000.0 / 300) for k, v in sorted(_acc.items()))),
                    flush=True)
                _acc.clear()
    R.draw = _draw
