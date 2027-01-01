#!/usr/bin/env python3
"""MAPGL1 (AER-9468, pyEfis#1142): the FRAME1 one-display config with the
moving map pinned north up or track up, on both benches alike.

    orient_cfg.py <DSP3j main-1920x1200 dir> <out dir>

Writes one variant per tag in TAGS: an orientation, ``nu`` (north up) or
``tu`` (track up), then any of ``v`` (the VFR chart style, the us-west charts
pack), ``g`` (``gl_layers: true``, the prototype) and ``s`` (``gl_smooth:
true``, the GPU filters every window image) and ``t`` (turn mode,
``gl_turn_deg: 5`` and ``gl_pan_px: 4``: the screen-space layers' image is a
texture too, redrawn every 5 degrees of turn and 4 px of motion). Both maps of the config
(MAP_CTL_TEST's, in screens/managed.yaml, and the MOVING_MAP screen a second
display shows, in screens/ddb_moving_map.yaml) get ``orientation`` set and
lose every gateway key they bind (KEYS): the gateway then cannot change what is measured mid-batch (MAPPAINT2 lost two
Beelink runs that way), and both benches draw the same map: the standard
style, every layer the config turns on, 10 NM, no ND."""
import os, re, shutil, sys
base, out = sys.argv[1], sys.argv[2]
#: every gateway key the map binds: the benches' gateways hold different
#: values (the Beelink's MAPSTYLE 1, nav only, with MAPROADS and MAPAIRSPACE
#: off on 2026-12-30), so each is pinned to the config's own option
KEYS = ("orientation_key", "nd_mode_key", "layer_keys", "map_style_key", "nexrad_key",
        "flight_category_key", "range_key")
CHARTS = "/data/makerplane-data/charts/charts-us-west/current"
TAGS = ("nu", "tu", "nug", "tug", "tugs", "tuv", "tuvg", "tuvgs", "nuv", "nuvg", "tugt", "tuvgst")
for tag in TAGS:
    orient = {"nu": "north_up", "tu": "track_up"}[tag[:2]]
    extra = ""
    if "v" in tag[2:]:
        extra += ("      charts_path: %s\n      layer_charts: true\n      map_style: vfr\n" % CHARTS)
    if "g" in tag[2:]:
        extra += "      gl_layers: true\n"
    if "s" in tag[2:]:
        extra += "      gl_smooth: true\n"
    if "t" in tag[2:]:
        extra += "      gl_turn_deg: 5\n      gl_pan_px: 4\n"
    d = os.path.join(out, tag)
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(base, d)
    n = 0
    for f in ("screens/managed.yaml", "screens/ddb_moving_map.yaml"):
        p = os.path.join(d, f)
        s = open(p).read()
        blk = re.search(r"(?ms)^  - type: moving_map\n.*?(?=^  - type: |\Z)", s).group(0)
        b2 = re.sub(r"(?m)^      (%s): .*\n" % "|".join(KEYS), "", blk)
        b2, k = re.subn(r"(?m)^      orientation: .*$", "      orientation: " + orient, b2)
        assert k == 1 and not any(key in b2 for key in KEYS), f
        if extra:
            b2 = re.sub(r"(?m)^    options:\n", "    options:\n" + extra, b2, count=1)
        open(p, "w").write(s.replace(blk, b2))
        n += 1
    print(tag, orient, n, "maps")
