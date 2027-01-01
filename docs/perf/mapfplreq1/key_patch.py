"""MAPFPLREQ1 (AER-9471) DDB_PATCH: which part of the flight-plan layer's
draw signature changed on each frame it asked for.

Runs MAPPAINT2's why_patch.py (the map's update()/request_frame() callers
and its layer redraws, to $MP2_WHY_OUT) and adds, for every signature
change in FlightPlanLayer._on_bridge_change, which element changed: the
snapshot (route key, loaded, turn key), each of _DRAW_KEYS (value or
flags), or the staged direct-to. For a float value it keeps the size of
the step. Dumps to $MP2_KEYS_OUT every 5 s. Diagnostic only.
"""
import collections
import json
import os
import threading
import time

# exec()d by dual_display_bench.py with no __file__: found from $DDB_PATCH.
_why = os.path.join(os.path.dirname(os.environ["DDB_PATCH"]), "..", "mappaint2", "why_patch.py")
exec(compile(open(_why).read(), _why, "exec"), {"__name__": "why_patch"})

from pyefis.instruments.map.layers import flight_plan as _fp

KOUT = os.environ.get("MP2_KEYS_OUT", "/tmp/mp2_keys.json")
k = {"changed": collections.Counter(), "parts": collections.Counter(), "steps": {},
     "samples": collections.defaultdict(list), "calls": 0, "sig_changes": 0, "t0": time.time()}
klock = threading.Lock()
_orig = _fp.FlightPlanLayer._on_bridge_change


def _parts(prev, sig):
    names = []
    if prev is None:
        return ["first"]
    ps, ss = prev[0], sig[0]
    if ps != ss:
        for n, a, b in zip(("route_key", "loaded", "turn_key"), ps or (None,) * 3, ss or (None,) * 3):
            if a != b:
                names.append("snap:" + n)
    for key, a, b in zip(_fp._DRAW_KEYS, prev[1], sig[1]):
        if a != b:
            if a is None or b is None or a[1:] != b[1:]:
                names.append(key + ":flags")
            else:
                names.append(key)
                try:
                    d = abs(float(b[0]) - float(a[0]))
                except (TypeError, ValueError):
                    d = None
                if d is not None:
                    st = k["steps"].setdefault(key, [])
                    if len(st) < 2000:
                        st.append(d)
                s = k["samples"][key]
                if len(s) < 30:
                    s.append([a[0], b[0]])
    if prev[2] != sig[2]:
        names.append("dto")
    return names or ["?"]


def _on_bridge_change(self, key=""):
    prev = self._drawn_sig
    r = _orig(self, key)
    with klock:
        k["calls"] += 1
        if self._drawn_sig is not prev:
            k["sig_changes"] += 1
            names = _parts(prev, self._drawn_sig)
            k["changed"][" + ".join(names)] += 1
            for n in names:
                k["parts"][n] += 1
    return r


_fp.FlightPlanLayer._on_bridge_change = _on_bridge_change


def _kdump():
    while True:
        time.sleep(5)
        with klock:
            d = {"changed": dict(k["changed"].most_common(60)), "parts": dict(k["parts"]),
                 "calls": k["calls"], "sig_changes": k["sig_changes"],
                 "samples": dict(k["samples"]), "secs": time.time() - k["t0"],
                 "steps": {n: sorted(v) for n, v in k["steps"].items()}}
        tmp = KOUT + ".tmp"
        with open(tmp, "w") as f:
            json.dump(d, f)
        os.replace(tmp, KOUT)


threading.Thread(target=_kdump, daemon=True).start()
