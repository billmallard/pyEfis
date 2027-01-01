"""MAPPAINT2 (AER-9374) DDB_PATCH: why the moving map redraws its layer image.

Counts, for every MovingMap, the callers of update() and request_frame()
(file:line:function of the caller, and its caller), and for every layer
image redraw which element of the image key changed since the last redraw
(layer_gen, frame_seq, or a named part of the clock pose). Dumps the counts
as JSON to $MP2_WHY_OUT every 5 s. Diagnostic only; perturbs nothing drawn.
"""
import collections
import json
import os
import sys
import threading
import time

from pyefis.instruments import map as _map

OUT = os.environ.get("MP2_WHY_OUT", "/tmp/mp2_why.json")
POSE = ("lat", "lon", "track", "alt", "orient", "range", "pan_e", "pan_n", "rot",
        "nd", "declutter", "style", "enabled")
c = {"update": collections.Counter(), "request_frame": collections.Counter(),
     "changed": collections.Counter(), "redraws": 0, "reuses": 0, "t0": time.time()}
lock = threading.Lock()


def _who(depth=2):
    f = sys._getframe(depth)
    parts = []
    for _ in range(3):
        if f is None:
            break
        parts.append("%s:%d:%s" % (os.path.basename(f.f_code.co_filename), f.f_lineno, f.f_code.co_name))
        f = f.f_back
    return " < ".join(parts)


_MM = _map.MovingMap
_up, _rf, _pl = _MM.update, _MM.request_frame, _MM._paint_layers


def update(self, *a):
    with lock:
        c["update"][_who()] += 1
    return _up(self, *a)


def request_frame(self):
    with lock:
        c["request_frame"][_who()] += 1
    return _rf(self)


def _paint_layers(self, p):
    r0 = self.perf.layer_reuses
    key = self._layer_image_key()
    prev = getattr(self, "_mp2_prev", None)
    x = _pl(self, p)
    if self.perf.layer_reuses != r0:
        c["reuses"] += 1
        return x
    c["redraws"] += 1
    if prev is not None:
        names = []
        if prev[0] != key[0]:
            names.append("layer_gen")
        if prev[1] != key[1]:
            names.append("frame_seq")
        for n, a, b in zip(POSE, prev[2], key[2]):
            if a != b:
                names.append("pose:" + n)
        for i in range(3, len(key)):
            if prev[i] != key[i]:
                names.append("key[%d]" % i)
        if not names:
            names.append("same key (keep-out moved, or first image)")
        c["changed"][" + ".join(names)] += 1
    self._mp2_prev = key
    return x


_MM.update, _MM.request_frame, _MM._paint_layers = update, request_frame, _paint_layers


def _dump():
    while True:
        time.sleep(5)
        with lock:
            d = {k: (dict(v.most_common(40)) if isinstance(v, collections.Counter) else v)
                 for k, v in c.items()}
        d["secs"] = time.time() - c["t0"]
        tmp = OUT + ".tmp"
        with open(tmp, "w") as f:
            json.dump(d, f, indent=1)
        os.replace(tmp, OUT)


threading.Thread(target=_dump, daemon=True).start()
