#!/usr/bin/env python3
"""MAPGL1 (AER-9468, pyEfis#1142) captures: MAPPAINT2's mapbench map (the
MAP_CTL_TEST panel's moving map, 662x545, 10 NM, DSP3j's layers and packs) on
FRAME1's feed, north up and track up, rendered by whichever tree is on
PYTHONPATH. Run it under the bench's display server, not offscreen: the
prototype's GL child needs a real GL context.

    python3 mapgrab.py --data /data/makerplane-data --out <dir> [--gl] [--smooth]

For each orientation (``nu``, ``tu``) and style (``standard``, and ``vfr``
when a charts pack exists) it writes <dir>/<orient>-<style>/t<secs>.png at
each --at time, each frame a fresh widget with the layer workers waited out,
and then a ``seq`` set: one widget repainted through the same times (the frame
clock's cached-layer path). grabs.json records the revision, the map module
and whether the GL child drew. The perf chip is off: it prints timings.
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--gl", action="store_true", help="gl_layers: true (the prototype)")
ap.add_argument("--charts-pack", default="charts-us-west")
ap.add_argument("--live", action="store_true",
                help="let the radar and METAR layers ask the bench's gateway (they change from minute to minute)")
ap.add_argument("--turn", action="store_true", help="turn mode: gl_turn_deg 5, gl_pan_px 4")
ap.add_argument("--smooth", action="store_true", help="gl_smooth: true (filter every window)")
ap.add_argument("--w", type=int, default=662)
ap.add_argument("--h", type=int, default=545)
ap.add_argument("--range", type=float, default=10.0)
ap.add_argument("--font", default="B612")
ap.add_argument("--at", default="0,5,12.5,20,40")
ap.add_argument("--orients", default="nu,tu")
ap.add_argument("--styles", default="standard,vfr")
a = ap.parse_args()

import bench_map_gestures as bmg  # noqa: E402
import dual_display_bench as ddb  # noqa: E402

v0 = ddb.feed_values(0.0)
fix = bmg._bootstrap_fix_db(v0["LAT"], v0["LONG"], v0["TRACK"], v0["ALT"], v0["GS"])
for k, lo, hi in (("TALT", -2000.0, 60000.0), ("IAS", 0.0, 2000.0)):
    fix.db.define_item(k, k, "float", lo, hi, "", 50000, "")
    it = fix.db.get_item(k)
    it.bad = it.fail = False


def feed(t):
    v = ddb.feed_values(t)
    for k in ("LAT", "LONG", "ALT", "TALT", "PITCH", "ROLL", "HEAD", "TRACK", "IAS", "TAS", "GS",
              "VS", "ALAT"):
        fix.db.set_value(k, v[k])
    fix.db.set_value("TRACKM", v["TRACK"])


from PyQt6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
from pyefis.instruments import map as moving_map  # noqa: E402
if not a.live:
    # Radar and METAR come from the gateway's network feed, which changes
    # from minute to minute (a capture batch saw the radar frame move from
    # 1740Z to 1810Z): a closed port gives both trees the same "no answer"
    # pictures, which still draw through the radar layer's window image.
    from pyefis import weather_client  # noqa: E402
    weather_client.configure("127.0.0.1", 9)


def pack(name, sub=None):
    return os.path.join(a.data, sub or name, "current", name + ".sqlite")


# The us-west charts pack covers FRAME1's feed (Santa Barbara); the first pack
# by name (charts-alaska) does not, and draws no chart there.
charts = os.path.join(a.data, "charts", a.charts_pack, "current")
charts = charts if os.path.isdir(charts) else ""


def build(orient, style):
    w = moving_map.MovingMap(font_family=a.font)
    w.resize(a.w, a.h)
    opts = dict(
        tile_path=os.path.join(a.data, "terrain", "tiles"),
        highway_db_path=pack("highways"), nasr_db_path=pack("airports", "navdata"),
        navaid_db_path=pack("navaids"), water_db_path=pack("water"),
        airspace_db_path=pack("airspace"),
        range_ladder="2,200,500,1500", layer_fixes=True, layer_airways=True,
        map_perf_overlay=False, orientation={"nu": "north_up", "tu": "track_up"}[orient],
        layer_glide=True, layer_nexrad=True, nexrad_control=True, layer_flight_category=True,
        gl_layers=a.gl, gl_smooth=a.smooth,
        gl_turn_deg=5.0 if a.turn else 0.0, gl_pan_px=4.0 if a.turn else 0.5)
    if style == "vfr":
        opts.update(charts_path=charts, layer_charts=True, map_style="vfr")
    for k, v in opts.items():
        setattr(w, k, v)
    w.range_nm = a.range
    return w


def settle(w, secs=25.0):
    t_end = time.time() + secs
    while time.time() < t_end:
        app.processEvents()
        w.grab()
        x = w._transform()
        if all(not w.layer_visible(layer) or layer.is_settled(x) for layer in w._layers):
            for _ in range(5):
                app.processEvents()
                time.sleep(0.05)
            return True
        time.sleep(0.05)
    return False


rev = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
styles = [s for s in a.styles.split(",") if s != "vfr" or charts]
meta = {"rev": rev, "map_module": moving_map.__file__, "gl": a.gl, "smooth": a.smooth, "turn": a.turn, "live": a.live,
        "size": [a.w, a.h], "range_nm": a.range, "font": a.font,
        "platform": app.platformName(), "charts": charts, "sets": {}}
for orient in a.orients.split(","):
    for style in styles:
        for mode in ("fresh", "seq"):
            name = "%s-%s-%s" % (orient, style, mode)
            d = os.path.join(a.out, name)
            os.makedirs(d, exist_ok=True)
            frames = []
            w = None
            for t in [float(v) for v in a.at.split(",")]:
                feed(t)
                if w is None or mode == "fresh":
                    if w is not None:
                        w.close()
                        w.deleteLater()
                    w = build(orient, style)
                    w.show()
                ok = settle(w)
                # A whole repaint before the grab, so the GL child has drawn
                # the windows settle() saw land (its grab is its last frame).
                w.update()
                for _ in range(6):
                    app.processEvents()
                    time.sleep(0.05)
                img = w.grab().toImage()
                png = "t%06.2f.png" % t
                img.save(os.path.join(d, png))
                frames.append({"t": t, "png": png, "settled": ok,
                               "gl_child": getattr(w, "_gl", None) is not None,
                               "style": moving_map.layers.map_style(w),
                               "layer_redraws": w.perf.layer_renders})
            w.close()
            meta["sets"][name] = frames
            print(name, json.dumps(frames))
            sys.stdout.flush()
json.dump(meta, open(os.path.join(a.out, "grabs.json"), "w"), indent=1)
os._exit(0)
