#!/bin/sh
# INS9 (AER-6958): private stack on the Beelink. The INS9 branch of pyEfis on its own
# fix-gateway (127.0.0.1:3493) and its own X display (:93), configs copied from the live
# bench. Writes nothing outside this directory; the kiosk, fixgw.service and the staged
# review are untouched.
set -e
S=$HOME/bench-scratch/aer6958; mkdir -p $S; cd $S
[ -d pyEfis ] || git clone -q --shared ~/src/pyEfis pyEfis
git -C pyEfis fetch -q https://github.com/billmallard/pyEfis.git aer-6958/ins9-instrument-interpreter
git -C pyEfis checkout -q --detach FETCH_HEAD
rm -rf fcfg pcfg; cp -a ~/makerplane/fixgw/config fcfg; cp -a ~/makerplane/pyefis/config pcfg
mkdir -p pcfg/instruments
cp pyEfis/conformance/instrument_description/valid/oil_pressure_dial.yaml pcfg/instruments/
cp pyEfis/conformance/instrument_description/valid/horizontal_bar.yaml pcfg/instruments/
cat > pcfg/screens/ins9.yaml <<'SCR'
PFD:
  module: pyefis.screens.screenbuilder
  title: INS9
  layout:
    rows: 110
    columns: 200
  instruments:
  - type: user.oil_press_dial
    row: 2
    column: 2
    span: {rows: 70, columns: 70}
    options: {dbkey: OILP1}
  - type: horizontal_bar_gauge
    row: 8
    column: 80
    span: {rows: 30, columns: 110}
    options: {dbkey: OILP1, name: OIL PRESS}
  - type: user.fuel_bar
    row: 50
    column: 80
    span: {rows: 25, columns: 110}
    options: {dbkey: FUELQ1}
SCR
~/pyefis-venv/bin/python - <<PY
import yaml
S = "$S"
p = S + "/fcfg/preferences.yaml.custom"
c = yaml.safe_load(open(p)) or {}
c["enabled"] = {"QUORUM": False, "DEMO": False, "XPLANE": False, "KNOBSTER": False,
                "FLIGHTPLAN": False, "NETFIX": True, "SYSTEM": True, "ANNUNCIATE": True,
                "COMPUTE": True, "STATE_PERSIST": False, "DATA_RECORDER": False, "CANFIX": False}
yaml.safe_dump(c, open(p, "w"))
n = S + "/fcfg/connections/netfix.yaml"; s = open(n).read()
assert "port: 3490" in s
open(n, "w").write(s.replace("host: 0.0.0.0", "host: 127.0.0.1").replace("port: 3490", "port: 3493"))
m = S + "/pcfg/main/default.yaml"; s = open(m).read()
assert "FixPort: 3490" in s; open(m, "w").write(s.replace("FixPort: 3490", "FixPort: 3493"))
q = S + "/pcfg/preferences.yaml.custom"; c = yaml.safe_load(open(q))
c["includes"]["SCREEN_PFD"] = "screens/ins9.yaml"
c.setdefault("enabled", {})["AUTO_START"] = True
yaml.safe_dump(c, open(q, "w"))
PY
grep -rln "3490" fcfg pcfg | grep -v "\.bak\|\.dist" || true
git -C pyEfis log --oneline -1
