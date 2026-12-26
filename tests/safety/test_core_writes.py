#  SPDX-License-Identifier: GPL-2.0-or-later
"""Rule R5, the write audit through the fake database, as a ratchet.

tests/safety/boot_probe.py boots the shipped default config (every shipped screen in the
default list) in a child process against the fake FIX database, then drives it: every
button clicked, the knob walked through every instrument, and a grid of taps over every
instrument each followed by knob turns and a push. Every write to the database from
pyefis code is recorded at the database item, with the module that made it and every
pyefis module on its call stack. The rule, from docs/safety/core_modules.yaml:

  - no pyefis code writes a sensed or computed primary key (PITCH, IAS, CDI, the engine
    values, ...);
  - a pilot-set key (BARO, ALTSEL, HEADBUG, NAVSRC) is written only from its listed core
    write paths, with no non-core module on the call stack.

A breach not under ratchet: writes fails, and so does a listed one that no longer occurs.

What the drive reaches is what a click, a knob step and a tap reach. A write behind a
long press, a drag, a timer or a gateway reply is not exercised; nor is a screen the
shipped default list does not load. The planted test shows the audit failing on a write
to PITCH and to BARO from a non-core module, and on a NAVSRC write passed through the
core HMI layer from non-core code. The config plant shows it failing on a VS write from
the gauge base class, which any gauge given an encoder_order makes an editor of the value
it displays."""

import collections

import pytest

from tests.safety import core_rules

# Appended to a non-core module that every boot imports (through E4), so the writes run
# during the boot itself: no drive needed.
PLANT = '''
import pyavtools.fix as _planted_fix
from pyefis.hmi import functions as _planted_hmi


def _planted():
    _planted_fix.db.get_item("PITCH").value = 1.0   # sensed, from a non-core module
    baro = _planted_fix.db.get_item("BARO")         # pilot-set, from a non-core module
    baro.value = 29.5
    baro.output_value()
    _planted_hmi.setValue("NAVSRC,1")               # pilot-set, a core path, non-core caller


_planted()
'''


@pytest.fixture(scope="module")
def doc():
    return core_rules.load()


@pytest.fixture(scope="module")
def audit(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("core_writes")
    cfg = core_rules.stage_config(tmp / "config")
    return core_rules.run_probe(cfg, tmp / "audit.json", writes=True, drive=True)


def test_the_drive_reached_the_shipped_screens_and_controls(audit):
    driven = {d["screen"]: d for d in audit["driven"]}
    assert {"PFD", "EMS", "RADIO"} <= set(driven)
    assert sum(d["button_clicks"] for d in driven.values()) > 0
    assert sum(d["knob_stops"] for d in driven.values()) > 0
    # The knob walk reaches every encoder-selectable instrument, not only the first.
    assert all(d["knob_reached"] == d["knob_list"] for d in driven.values()), driven
    assert driven["PFD"]["taps"] > 0


def test_the_drive_reached_the_core_write_paths_of_the_pilot_set_keys(audit):
    """Not vacuous: the shipped PFD's baro box, selected altitude, heading bug and NAV1
    course are written during the drive, each from its owning instrument. NAVSRC is not:
    buttons/cdi-source.yaml ships, but no default screen places it. Nor are NAV2CRS,
    IASSEL, VSSEL and BANKBUG: no default screen edits them. The autopilot targets and
    the nav_radio's course are driven on their own below."""
    writers = collections.defaultdict(set)
    for w in audit["writes"]:
        writers[w["key"]].add(w["writer"])
    assert "src/pyefis/instruments/altimeter/__init__.py" in writers["BARO"]
    assert "src/pyefis/instruments/altimeter/altsel.py" in writers["ALTSEL"]
    assert "src/pyefis/instruments/hsi/__init__.py" in writers["HEADBUG"]
    assert "src/pyefis/instruments/hsi/__init__.py" in writers["NAV1CRS"]


def test_no_write_breaks_rule_r5_but_the_allowlist(doc, audit):
    new, stale = core_rules.write_check(doc, audit["writes"])
    assert not new, "\n".join(new)
    assert not stale, ("allowlisted writes that no longer occur; delete them from ratchet: "
                       "writes: %s" % stale)


# The plant goes in a non-core module that the planted boot is made to load: the core-only
# screen plus one static_text (misc). It used to go in about/, which the factory imported
# for every screen; CERT12c made the factory lazy and AER-6105 made about core.
PLANT_MODULE = "src/pyefis/instruments/misc/__init__.py"
STATIC_TEXT = """      - type: static_text
        row: 100
        column: 140
        span: {rows: 10, columns: 20}
        options:
          text: PLANT
"""


def test_planted_writes_fail_the_audit(doc, tmp_path):
    assert core_rules.core_imports.core_group(PLANT_MODULE, doc) is None
    src = core_rules.stage_source(tmp_path)
    core_rules.plant(src, PLANT_MODULE, PLANT)
    cfg = core_rules.stage_config(tmp_path / "config", core_rules.CORE_ONLY)
    screen = cfg / "default.yaml"
    text = screen.read_text(encoding="utf-8")
    assert text.count("\nhooks:") == 1, "the core-only screen moved; update this plant"
    screen.write_text(text.replace("\nhooks:", "\n" + STATIC_TEXT + "\nhooks:"), encoding="utf-8")
    planted = core_rules.run_probe(cfg, tmp_path / "planted.json", writes=True, src=src)
    assert "pyefis.instruments.misc.StaticText" in planted["screens"]["PFD"]
    found = core_rules.write_violations(doc, planted["writes"])
    assert set(found) == {
        ("PITCH", PLANT_MODULE),
        ("BARO", PLANT_MODULE),
        ("NAVSRC", "src/pyefis/hmi/functions.py"),
    }, found
    assert "non-core code on the call stack" in found[("NAVSRC", "src/pyefis/hmi/functions.py")]
    new, _ = core_rules.write_check(doc, planted["writes"])
    assert len(new) == 3


def _vs_gauge_editable(cfg):
    """Turn the shipped PFD's VS readout into a knob-editable gauge: VSI_BALL on, and an
    encoder_order on the VS numeric_display. No source change: the gauge base class makes
    any gauge with an encoder_order an editor of its own dbkey (gauges/abstract.py)."""
    for name in ("preferences.yaml", "preferences.yaml.custom"):
        path = cfg / name
        text = path.read_text(encoding="utf-8")
        assert "VSI_BALL: false" in text, name
        path.write_text(text.replace("VSI_BALL: false", "VSI_BALL: true"), encoding="utf-8")
    inc = cfg / "includes" / "ahrs" / "virtual_vfr.yaml"
    text = inc.read_text(encoding="utf-8")
    vs = "      decimal_places: 0\n      dbkey: VS\n"
    assert text.count(vs) == 1, "the VS numeric_display moved; update this plant"
    inc.write_text(text.replace(vs, vs + "      encoder_order: 200080\n"), encoding="utf-8")


def test_a_config_plant_on_the_vs_gauge_fails_the_audit(doc, tmp_path):
    """Class 1 holds by config, not by code: put an encoder_order on the shipped VS
    readout and the drive's knob walk commits a VS write from the gauge base class. The
    audit must flag it."""
    cfg = core_rules.stage_config(tmp_path / "config")
    _vs_gauge_editable(cfg)
    planted = core_rules.run_probe(cfg, tmp_path / "vs.json", writes=True, drive=True)
    found = core_rules.write_violations(doc, planted["writes"])
    assert ("VS", "src/pyefis/instruments/gauges/abstract.py") in found, found
    new, _ = core_rules.write_check(doc, planted["writes"])
    assert any(r.startswith("VS is a sensed or computed primary key") for r in new), new


def test_the_same_boot_without_the_plant_passes(doc, tmp_path):
    src = core_rules.stage_source(tmp_path)
    cfg = core_rules.stage_config(tmp_path / "config", core_rules.CORE_ONLY)
    clean = core_rules.run_probe(cfg, tmp_path / "clean.json", writes=True, src=src)
    assert core_rules.write_violations(doc, clean["writes"]) == {}


@pytest.mark.parametrize("key,cls", [
    ("PITCH", "sensed_computed"), ("CDI", "sensed_computed"), ("CHT11", "sensed_computed"),
    ("TACH1", "sensed_computed"), ("EGTBTN2", None), ("BARO", "pilot_set"),
    ("HEADBUG", "pilot_set"), ("FPLCMD", None), ("HIDEBUTTON", None),
    ("GPSCDI", "sensed_computed"), ("APENG", "sensed_computed"),
    ("THR1", "sensed_computed"), ("MIX1", "sensed_computed"), ("NAV1CRS", "pilot_set"),
])
def test_key_classes(doc, key, cls):
    assert core_rules.key_class(key, doc) == cls


# The autopilot targets. No shipped default screen edits IASSEL or VSSEL (the VSSEL boxes,
# APTGT2: the PFD VSI ships behind the VSI_BALL preference, off, and the boot drive
# does not reach the trend tape's), and the IAS box on the
# airspeed tape is editable only while the autopilot reports IAS mode, which the boot
# drive never does. So the drive above cannot reach their writers: drive them here,
# through the same recorder, on the real edit paths.
AP_KEYS = [
    ("IASSEL", "float", 0.0, 999.9, 0, 0.0), ("VSSEL", "int", -30000, 30000, 0, 0),
    ("APCMD", "str", None, None, 0, ""),
    ("APENG", "bool", None, None, 2000, True), ("FDENG", "bool", None, None, 2000, False),
    ("YDENG", "bool", None, None, 2000, False), ("APLAT", "str", None, None, 2000, "HDG"),
    ("APLATARM", "str", None, None, 2000, ""), ("APVERT", "str", None, None, 2000, "IAS"),
    ("APVERTARM", "str", None, None, 2000, ""), ("APALTCAP", "bool", None, None, 2000, False),
    ("APCAPS", "str", None, None, 2000, "AP,HDG,IAS,VS,ALT"),
    ("APMSG", "str", None, None, 2000, ""), ("APDISC", "bool", None, None, 2000, False),
    ("IAS", "float", 0.0, 1000.0, 2000, 112.6), ("VS", "float", -30000, 30000, 2000, 480.0),
]


@pytest.fixture
def target_writes(fix, monkeypatch):
    from tests.safety import boot_probe
    for key, dtype, lo, hi, tol, value in AP_KEYS:
        fix.db.define_item(key, key, dtype, lo, hi, "", tol, "")
        item = fix.db.get_item(key)
        item.value = value
        item.old = item.bad = item.fail = False
    fix.db.get_item("IAS").set_aux_value("Vne", 160)
    # record_writes replaces the class attributes; monkeypatch puts them back.
    monkeypatch.setattr(fix.DB_Item, "value", fix.DB_Item.value)
    monkeypatch.setattr(fix.DB_Item, "output_value", fix.DB_Item.output_value)
    writes = []
    boot_probe.record_writes(fix, writes)
    return writes


def test_the_autopilot_target_writers_are_core_write_paths(doc, target_writes, qtbot):
    """IASSEL from the IAS box on the airspeed tape and from the control head, VSSEL
    from the control head and from the VSSEL boxes on the PFD VSI and the trend tape
    (which edit through the control head's rules, so the same path): each one a listed core write path, so a
    writer dropped from pilot_set fails here."""
    from pyefis.instruments import airspeed, vsi
    from pyefis.instruments import autopilot as ap

    tape = airspeed.Airspeed_Tape()
    qtbot.addWidget(tape)
    assert tape.enc_select()
    assert tape.enc_changed(2)

    pfd_vsi = vsi.VSI_PFD()
    qtbot.addWidget(pfd_vsi)
    assert pfd_vsi.enc_select()
    assert pfd_vsi.enc_changed(1)
    assert not pfd_vsi.enc_clicked()           # push: sync to VS

    trend = vsi.Alt_Trend_Tape()
    qtbot.addWidget(trend)
    assert trend.enc_select()
    assert trend.enc_changed(1)

    panel = ap.AutopilotPanel()
    qtbot.addWidget(panel)
    for box in (ap.BOX_IAS, ap.BOX_VS):
        panel._touch_pending = box     # what a touch on the box sets (_touch_box)
        assert panel.enc_select()
        panel._touch_pending = None
        assert panel.enc_changed(1)
        panel.enc_highlight(False)

    writers = collections.defaultdict(set)
    for w in target_writes:
        writers[w["key"]].add(w["writer"])
    assert writers["IASSEL"] == {"src/pyefis/instruments/airspeed/iassel.py",
                                 "src/pyefis/instruments/autopilot/__init__.py"}, writers
    assert writers["VSSEL"] == {"src/pyefis/instruments/autopilot/__init__.py"}, writers
    # The PFD VSI box's step and sync, the trend tape box's step, then the control
    # head's step: four writes, each recorded at the value set and at output_value().
    assert sum(w["key"] == "VSSEL" for w in target_writes) == 8, target_writes
    assert core_rules.write_violations(doc, target_writes) == {}


# The NAV radio's course (NAVCRS1). No shipped default screen places a nav_radio, so the
# drive above never reaches its CRS box: drive it here, through the same recorder, on the
# real edit path, the knob's steps and its push to the bearing.
NAV_COURSE_KEYS = [
    (pattern % n, dtype, lo, hi, tol, value)
    for n in (1, 2)
    for pattern, dtype, lo, hi, tol, value in (
        ("NAV%dFREQ", "float", 0.0, 117.95, 2000, 114.9),
        ("NAV%dSTDFREQ", "float", 0.0, 117.95, 2000, 110.3),
        ("NAV%dID", "str", None, None, 2000, "RZS"),
        ("NAV%dTYPE", "float", 0.0, 3.0, 2000, 1.0),
        ("NAV%dCRS", "float", 0.0, 359.9, 0, 45.0),
        ("VOR%dBRG", "float", 0.0, 359.9, 2000, 77.0),
        ("NAV%dSTDFREQSET", "int", 0, 300000, 0, 0),
        ("NAVCMD%d", "str", None, None, 0, ""),
    )
]


@pytest.fixture
def course_writes(fix, monkeypatch):
    from tests.safety import boot_probe
    for key, dtype, lo, hi, tol, value in NAV_COURSE_KEYS:
        fix.db.define_item(key, key, dtype, lo, hi, "", tol, "")
        item = fix.db.get_item(key)
        item.value = value
        item.old = item.bad = item.fail = False
    # record_writes replaces the class attributes; monkeypatch puts them back.
    monkeypatch.setattr(fix.DB_Item, "value", fix.DB_Item.value)
    monkeypatch.setattr(fix.DB_Item, "output_value", fix.DB_Item.output_value)
    writes = []
    boot_probe.record_writes(fix, writes)
    return writes


def test_the_nav_radio_course_writer_is_a_core_write_path(doc, course_writes, qtbot):
    """NAV1CRS and NAV2CRS from each nav_radio's CRS box: a listed core write path, so
    dropping the radio from pilot_set fails here."""
    from pyefis.instruments import radio

    for n in (1, 2):
        w = radio.NavRadio()
        qtbot.addWidget(w)
        w.radio_id = n
        w._field_pending = radio.FIELD_CRS    # what a touch on CRS sets (_take)
        assert w.enc_select()
        w._field_pending = None
        assert w.enc_changed(1)
        assert w.enc_outer_changed(1)
        assert w.enc_clicked()
        w.enc_highlight(False)

    writers = collections.defaultdict(set)
    for w in course_writes:
        writers[w["key"]].add(w["writer"])
    for key in ("NAV1CRS", "NAV2CRS"):
        assert writers[key] == {"src/pyefis/instruments/radio/__init__.py"}, writers
    # Three writes a radio, each recorded at the value set and at output_value().
    assert sum(w["key"] == "NAV1CRS" for w in course_writes) == 6, course_writes
    assert core_rules.write_violations(doc, course_writes) == {}
