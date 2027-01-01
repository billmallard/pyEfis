#!/usr/bin/env python3
"""DSP3b (AER-8906): the Pi configs for pyEfis's own two windows (main.displays).
Builds DSP3j's main-fs variant from its base tree, then:
  one            main-fs unchanged: one display, no displays: list (control)
  two-SIXPACK    displays PFD on HDMI-A-2 (MAP_CTL_TEST), MFD on HDMI-A-1 (SIXPACK)
  two-MOVING_MAP the same, MFD showing MOVING_MAP
build_dsp3b.py <repo> <base-config-dir> <out>"""
import os, re, shutil, subprocess, sys
repo, base, out = sys.argv[1:]
tmp = out + ".dsp3j"
shutil.rmtree(tmp, ignore_errors=True)
subprocess.run([sys.executable, os.path.join(repo, "docs/perf/dsp3j/build_config.py"), base, tmp], check=True)
os.makedirs(out, exist_ok=True)
SCREEN_FILE = {"SIXPACK": "screens/sixpack.yaml", "MOVING_MAP": "screens/ddb_moving_map.yaml"}
for name, second in (("one", None), ("two-SIXPACK", "SIXPACK"), ("two-MOVING_MAP", "MOVING_MAP")):
    d = os.path.join(out, name)
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(os.path.join(tmp, "main-fs"), d)
    if second is None:
        continue
    p = os.path.join(d, "main/default.yaml")
    m = open(p).read()
    m, n = re.subn(r"(?m)^(\s*)screenFullSize:(.*)$",
                   r"\1screenFullSize:\2\n\1displays:\n"
                   r"\1  - {name: PFD, output: HDMI-A-2, defaultScreen: MAP_CTL_TEST}\n"
                   r"\1  - {name: MFD, output: HDMI-A-1, defaultScreen: %s}" % second, m)
    assert n == 1
    open(p, "w").write(m)
    p = os.path.join(d, SCREEN_FILE[second])
    s = open(p).read()
    s, n = re.subn(r"(?m)^%s:\n" % second, "%s:\n  display: MFD\n" % second, s)
    assert n == 1, p
    open(p, "w").write(s)
shutil.rmtree(tmp)
print("built", sorted(os.listdir(out)))
