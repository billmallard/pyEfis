#!/usr/bin/env python3
"""DSP3j (AER-8845): build the bench config variants from one base tree (the
Pi 5's live pyEfis config, copied 2026-12-24). Writes <out>/<variant>/... for:
  main-WxH          main display MAP_CTL_TEST in a WxH window (not full screen)
  main-fs           main display full screen
  solo-SCREEN-WxH   a second-display process: SCREEN alone, nodeID 2, no tones
Every variant adds two screens: MOVING_MAP (the main screen's moving map,
alone) and ENGINE (the stock EMS page without its attitude/SVS include, so no
second SVS is drawn)."""
import os, re, shutil, sys
base, out = sys.argv[1], sys.argv[2]
mains = ["1920x1200", "1280x800"]
solos = [(s, g) for s in ("SIXPACK", "MOVING_MAP", "ENGINE") for g in
         ("1920x1080", "1280x720", "1024x600", "800x480", "480x480")]

def variant(name, default_screen, full, w, h, node):
    d = os.path.join(out, name)
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(base, d)
    m = open(os.path.join(d, "main/default.yaml")).read()
    m = re.sub(r"(?m)^(\s*)screenFullSize:.*$", r"\1screenFullSize: %s" % full, m)
    m = re.sub(r"(?m)^(\s*)defaultScreen:.*$", r"\1defaultScreen: %s" % default_screen, m)
    m = re.sub(r"(?m)^(\s*)nodeID:.*$", r"\1nodeID: %d" % node, m)
    if w:
        m = re.sub(r"(?m)^(\s*)screenFullSize:(.*)$",
                   r"\1screenFullSize:\2\n\1screenWidth: %d\n\1screenHeight: %d" % (w, h), m)
    open(os.path.join(d, "main/default.yaml"), "w").write(m)
    mm = open(os.path.join(d, "main/managed.yaml")).read()
    mm = re.sub(r"(?m)^nodeID:.*$", "nodeID: %d" % node, mm)
    assert "AuralEnabled: false" in mm
    open(os.path.join(d, "main/managed.yaml"), "w").write(mm)
    # The two added screens.
    src = open(os.path.join(d, "screens/managed.yaml")).read()
    blk = re.search(r"(?ms)^  - type: moving_map\n.*?(?=^  - type: )", src).group(0)
    blk = re.sub(r"(?m)^    row: .*\n    column: .*\n    span:\n      rows: .*\n      columns: .*\n",
                 "    row: 0\n    column: 0\n    span:\n      rows: 110\n      columns: 200\n", blk, count=1)
    open(os.path.join(d, "screens/ddb_moving_map.yaml"), "w").write(
        "MOVING_MAP:\n  module: pyefis.screens.screenbuilder\n  title: MOVING_MAP\n"
        "  layout:\n    rows: 110\n    columns: 200\n  instruments:\n" + blk)
    ems = open(os.path.join(d, "screens/ems.yaml")).read()
    ems2 = re.sub(r"(?m)^    - type: include,includes/ahrs/virtual_vfr.yaml\n(      .*\n|        .*\n)*", "", ems)
    assert "virtual_vfr" not in ems2
    ems2 = ems2.replace("EMS:\n", "ENGINE:\n", 1).replace("title: Engine Management New", "title: ENGINE")
    open(os.path.join(d, "screens/ddb_engine.yaml"), "w").write(ems2)
    c = open(os.path.join(d, "preferences.yaml.custom")).read()
    c = c.replace("includes:\n", "includes:\n  SCREEN_MOVING_MAP: screens/ddb_moving_map.yaml\n"
                  "  SCREEN_ENGINE: screens/ddb_engine.yaml\n", 1)
    open(os.path.join(d, "preferences.yaml.custom"), "w").write(c)
    l = open(os.path.join(d, "screens/managed_list.yaml")).read()
    if node == 1:
        l = l.replace("- SCREEN_MAP_CTL_TEST", "- SCREEN_MAP_CTL_TEST\n- SCREEN_MOVING_MAP\n- SCREEN_ENGINE")
    else:
        # A dedicated second-display process builds only its own screen
        # (and the boot data-status page), not the SVS panel.
        l = "include:\n- SCREEN_DATA_STATUS\n- SCREEN_%s\n" % default_screen
    open(os.path.join(d, "screens/managed_list.yaml"), "w").write(l)

for g in mains:
    w, h = (int(x) for x in g.split("x"))
    variant("main-" + g, "MAP_CTL_TEST", "False", w, h, 1)
variant("main-fs", "MAP_CTL_TEST", "True", None, None, 1)
for s, g in solos:
    w, h = (int(x) for x in g.split("x"))
    variant("solo-%s-%s" % (s, g), s, "False", w, h, 2)
print("built", len(os.listdir(out)))
