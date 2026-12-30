#!/usr/bin/env python3
"""MAPGL1 (AER-9468, pyEfis#1142): the FRAME1 one-display config with the
moving map pinned north up or track up, on both benches alike.

    orient_cfg.py <DSP3j main-1920x1200 dir> <out dir>

Writes <out>/nu and <out>/tu. Both maps of the config (MAP_CTL_TEST's, in
screens/managed.yaml, and the MOVING_MAP screen a second display shows, in
screens/ddb_moving_map.yaml) lose their ``orientation_key`` and
``nd_mode_key`` and get ``orientation`` set: the gateway's MAPORIENT and
MAPNDMODE then cannot change what is measured mid-batch (MAPPAINT2 lost two
Beelink runs that way), and the ND is off on both benches (the Pi's gateway
held MAPNDMODE 0 for MAPPAINT2, the Beelink's 1)."""
import os, re, shutil, sys
base, out = sys.argv[1], sys.argv[2]
for tag, orient in (("nu", "north_up"), ("tu", "track_up")):
    d = os.path.join(out, tag)
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(base, d)
    n = 0
    for f in ("screens/managed.yaml", "screens/ddb_moving_map.yaml"):
        p = os.path.join(d, f)
        s = open(p).read()
        blk = re.search(r"(?ms)^  - type: moving_map\n.*?(?=^  - type: |\Z)", s).group(0)
        b2 = re.sub(r"(?m)^      (orientation_key|nd_mode_key): .*\n", "", blk)
        b2, k = re.subn(r"(?m)^      orientation: .*$", "      orientation: " + orient, b2)
        assert k == 1 and "orientation_key" not in b2 and "nd_mode_key" not in b2, f
        open(p, "w").write(s.replace(blk, b2))
        n += 1
    print(tag, orient, n, "maps")
