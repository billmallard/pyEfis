"""GLIDE5 bench kit: write the private gateway's and the scratch pyEfis's
config (AER-8755). Run from ~/bench-scratch/aer8755 after the two clones."""
import pathlib, re, shutil, sys
import yaml

D = pathlib.Path(sys.argv[1])
PORT = 3496
DATA = "/data/makerplane-data"

# --- the private fix-gateway: stock config, NETFIX on its own port, GLIDE on,
# --- every other plugin off.
gw = D / "gw"
shutil.rmtree(gw, ignore_errors=True)
shutil.copytree(D / "fgw/src/fixgw/config", gw)
prefs = yaml.safe_load((gw / "preferences.yaml").read_text())
enabled = {k: False for k in prefs["enabled"]}
enabled.update(NETFIX=True, GLIDE=True)
nf = (gw / "connections/netfix.yaml").read_text()
assert "    port: 3490\n" in nf
(gw / "connections/g5_netfix.yaml").write_text(
    nf.replace("    port: 3490\n", "    port: %d\n" % PORT, 1))
(gw / "connections/g5_glide.yaml").write_text(
    "glide:\n  load: GLIDE\n  module: fixgw.plugins.glide\n"
    "  glide_ratio: 10.0\n  arrival_height_ft: 1000\n  turn_bank_deg: 30\n"
    "  airports_pack: %s/navdata/current/airports.sqlite\n"
    "  terrain_dir: %s/terrain/tiles\n" % (DATA, DATA))
(gw / "preferences.yaml.custom").write_text(yaml.safe_dump({
    "includes": {"NETFIX_CONFIG": "connections/g5_netfix.yaml",
                 "GLIDE_CONFIG": "connections/g5_glide.yaml"},
    "enabled": enabled}))
ini = gw / "init_data/custom.ini"
ini.write_text(ini.read_text() + "\nIAS.Vg = 70\n")

# --- the scratch pyEfis: offscreen 1920x1080 on one map screen with the
# --- GLIDE button beside two other map toggles.
pc = D / "pcfg"
shutil.rmtree(pc, ignore_errors=True)
shutil.copytree(D / "pyEfis/src/pyefis/config", pc)
main = pc / "main/default.yaml"
t = main.read_text()
for a, b in (("  FixPort: 3490", "  FixPort: %d" % PORT),
             ("  defaultScreen: PFD", "  defaultScreen: GLIDE5"),
             ("  #screenWidth: 1920", "  screenWidth: 1920"),
             ("  #screenHeight: 1080", "  screenHeight: 1080"),
             ("  screenFullSize: True", "  screenFullSize: False"),
             ("  #AuralEnabled: true", "  AuralEnabled: false")):
    assert a in t, a
    t = t.replace(a, b, 1)
main.write_text(t)
p = pc / "preferences.yaml"
t = p.read_text()
a = "  SCREEN_FLIGHTPLAN: screens/flightplan.yaml"
assert a in t
p.write_text(t.replace(a, "  SCREEN_GLIDE5: screens/glide5.yaml\n" + a, 1))
p = pc / "screens/default_list.yaml"
p.write_text(p.read_text().rstrip("\n") + "\n  - SCREEN_GLIDE5\n")


def button(row, cfg):
    return {"type": "button", "row": row, "column": 158,
            "span": {"rows": 20, "columns": 40},
            "options": {"config": "buttons/%s" % cfg}}


screen = {"GLIDE5": {
    "module": "pyefis.screens.screenbuilder", "title": "GLIDE5 bench",
    "layout": {"rows": 110, "columns": 200},
    "instruments": [
        {"type": "moving_map", "row": 0, "column": 0,
         "span": {"rows": 110, "columns": 154},
         "options": {"layer_keys": "MAP", "layer_panel": True,
                     "orientation": "north_up", "range_nm": 20.0,
                     "range_ladder": "5,10,20,40,80",
                     "tile_path": "%s/terrain/tiles" % DATA,
                     "nasr_db_path": "%s/navdata/current/airports.sqlite" % DATA,
                     "layer_nexrad": False, "layer_flight_category": False}},
        button(1, "map-glide.yaml"),
        button(23, "map-airports.yaml"),
        button(45, "map-traffic.yaml"),
    ]}}
(pc / "screens/glide5.yaml").write_text(yaml.safe_dump(screen, sort_keys=False))
print("config written")
