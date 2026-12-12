#  SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for the `flight_plan` instrument (FP5a/b, billmallard/pyEfis#185,
#187).

Uses the repo's ``fix`` pytest fixture (``conftest.py``) and defines the
Appendix A flight-plan keys on it directly, the same pattern
``tests/flightplan/test_fixbridge.py`` uses (FP1 is a separate repo, its
``database/flightplan.yaml`` is not part of the shared fixture).
"""

import json
import os
import sqlite3
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PyQt6.QtCore import QEvent, QPoint, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtTest import QTest

import pyefis.hmi as hmi
from pyefis.flightplan import catalog as fp_catalog
from pyefis.flightplan import fixbridge
from pyefis.flightplan import geo as fp_geo
from pyefis.flightplan import model as fp_model
from pyefis.flightplan import procedures as fp_procedures
from pyefis.flightplan import waypoints as fp_waypoints
from pyefis.instruments import flight_plan
from pyefis.screens import screenbuilder_factory as factory

_WIDE_BOUNDS = {"float": (-1e9, 1e9), "int": (-1_000_000, 1_000_000),
                "bool": (None, None), "str": (None, None)}

_ENGINE_DTYPES = {
    "FPLSTATE": "int", "FPLACTLEG": "int", "FPLPHASE": "str", "FPLAPR": "int",
    "FPLINTEG": "bool", "CDISCALE": "float", "FPLCRS": "float", "FPLXTK": "float",
    "FPLCDI": "float", "FPLTF": "int", "FPLFRLAT": "float", "FPLFRLON": "float",
    "WPNAME": "str", "WPLAT": "float", "WPLON": "float", "WPFROM": "str",
    "WPNEXT": "str", "WPDIS": "float", "WPETE": "int", "FPLREMDIS": "float",
    "FPLREMETE": "int", "FPLALERT": "bool", "GPSSRC": "int",
    "FPLACTSEG": "int", "FPLSEGREM": "float",
}
_ENGINE_DEFAULTS = {"int": 0, "float": 0.0, "bool": False, "str": ""}


def _define(fix, key, dtype, value):
    mn, mx = _WIDE_BOUNDS[dtype]
    fix.db.define_item(key, key, dtype, mn, mx, "", 0, "")
    fix.db.set_value(key, value)
    fix.db.get_item(key).bad = False
    fix.db.get_item(key).fail = False


def _define_all_fp1_keys(fix):
    for key, dtype, blank in fixbridge.route_key_specs():
        _define(fix, key, dtype, blank)
    for key, dtype in _ENGINE_DTYPES.items():
        _define(fix, key, dtype, _ENGINE_DEFAULTS[dtype])


AIRPORTS = [
    ("1", "KSBA", "Santa Barbara Muni", 34.42621, -119.84037, 10, 6000),
    ("2", "KSMX", "Santa Maria Pub", 34.89892, -120.45758, 257, 6304),
]
NAVAIDS = [("GVO", "VOR/DME", "Gaviota", "113.90", 2125, 34.53142, -120.09106)]


def _build_fixture_index(tmp_path):
    airports_path = tmp_path / "airports.sqlite"
    con = sqlite3.connect(str(airports_path))
    con.executescript(
        "CREATE TABLE airports (site_no TEXT PRIMARY KEY, icao TEXT, name TEXT, "
        "  lat REAL, lon REAL, elev_ft REAL);"
        "CREATE TABLE runways (site_no TEXT, rwy_id TEXT, length_ft REAL);")
    for site_no, icao, name, lat, lon, elev_ft, rwy_len in AIRPORTS:
        con.execute("INSERT INTO airports VALUES (?,?,?,?,?,?)",
                    (site_no, icao, name, lat, lon, elev_ft))
        con.execute("INSERT INTO runways VALUES (?,?,?)", (site_no, "1", rwy_len))
    con.commit()
    con.close()

    navaids_path = tmp_path / "navaids.sqlite"
    con = sqlite3.connect(str(navaids_path))
    con.executescript(
        "CREATE TABLE navaids (id TEXT, type TEXT, name TEXT, freq TEXT, "
        "  elev_ft REAL, lat REAL, lon REAL);"
        "CREATE TABLE fixes (id TEXT, use_code TEXT, lat REAL, lon REAL);")
    con.executemany("INSERT INTO navaids VALUES (?,?,?,?,?,?,?)", NAVAIDS)
    con.commit()
    con.close()

    idx = fp_waypoints.WaypointIndex(airports_db_path=airports_path,
                                      navaids_db_path=navaids_path)
    idx.wait_ready(5.0)
    return idx


def _install_index(w, idx):
    """Inject a fixture ``WaypointIndex``, also marking it "current" for the
    key check in ``_ensure_waypoint_index`` -- otherwise the next call (blank
    nasr/navaid/flightplan_dir Props) sees a key mismatch and silently
    rebuilds an empty index over the injected one."""
    w._waypoint_index = idx
    w._waypoint_index_key = (w.nasr_db_path, w.navaid_db_path, w.flightplan_dir)


def _install_catalog(w, cat):
    w._catalog = cat
    w._catalog_dir_used = w.flightplan_dir


def _plan(n):
    return fp_model.FlightPlan(name="TEST", waypoints=[
        fp_model.Waypoint(id=f"WP{i:02d}", type="fix", lat=float(i), lon=float(i))
        for i in range(n)
    ])


# ---------------------------------------------------------------------------
# construction / paint-never-raises
# ---------------------------------------------------------------------------
def test_construct_and_paint_with_no_gateway_keys(fix, qtbot):
    # `fix` initialises pyavtools.fix but defines none of the FP1 keys --
    # the "gateway keys missing" scenario FixBridge's own tests use.
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.resize(480, 320)
    assert w._bridge.available is False
    w.grab()  # forces paintEvent -- must not raise
    assert w._page == "fpl"


def test_construct_and_paint_empty_plan(fix, qtbot):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.resize(480, 320)
    assert w._bridge.available is True
    assert w._plan.count == 0
    w.grab()


def test_paint_fifty_slots_generous_perf_ceiling(fix, qtbot):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.resize(480, 320)
    w._plan = _plan(50)
    w._commit()
    assert w._plan.count == 50

    start = time.monotonic()
    for _ in range(5):
        w.grab()
    elapsed = (time.monotonic() - start) / 5
    assert elapsed < 0.5, f"paint took {elapsed * 1000:.1f} ms (generous CI ceiling)"


def test_build_via_factory(qtbot):
    w = factory.create_instrument(
        None, {"type": "flight_plan", "options": {}}, font_family="DejaVu Sans Condensed")
    qtbot.addWidget(w)
    assert isinstance(w, flight_plan.FlightPlan)


# ---------------------------------------------------------------------------
# procedures_db_path injector (PA5, AER-1604) -- mirrors the
# nasr_db_path/navaid_db_path -> _ensure_waypoint_index wiring.
# ---------------------------------------------------------------------------
def test_procedures_db_path_prop_reaches_widget(qtbot, tmp_path):
    # procedures_db_path is a plain (non-"special") Prop, so -- like
    # nasr_db_path/navaid_db_path and font_percent above -- it is not applied
    # by create_instrument itself; it reaches the widget through
    # screenbuilder_options.apply_options, the second half of the real
    # Screen.setup_instruments sequence (see
    # test_yaml_font_percent_reaches_the_widget_through_the_screen_path).
    from pyefis.screens import screenbuilder_options
    config = {"type": "flight_plan",
              "options": {"procedures_db_path": str(tmp_path / "procedures.pack")}}
    w = factory.create_instrument(None, config, font_family="DejaVu Sans Condensed")
    qtbot.addWidget(w)
    screen = SimpleNamespace(instruments={0: w}, encoder_list=[])
    screenbuilder_options.apply_options(screen, 0, config)
    assert w.procedures_db_path == str(tmp_path / "procedures.pack")


def test_ensure_procedure_index_builds_and_caches_by_path(qtbot, tmp_path):
    pack_path = tmp_path / "procedures.pack"
    con = sqlite3.connect(str(pack_path))
    con.executescript(
        "CREATE TABLE procedures (id INTEGER PRIMARY KEY, airport TEXT, "
        " kind TEXT, ident TEXT, runway TEXT, approach_type TEXT, rnp REAL, "
        " cycle TEXT);")
    con.execute("INSERT INTO procedures (airport, kind, ident, cycle) "
                "VALUES ('KSBA', 'approach', 'I07', '2609')")
    con.commit()
    con.close()

    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    assert w._ensure_procedure_index().ready is False   # blank path -> no pack

    w.procedures_db_path = str(pack_path)
    idx = w._ensure_procedure_index()
    assert isinstance(idx, fp_procedures.ProcedureIndex)
    assert idx.ready is True

    # Same path -> same (cached) instance, not rebuilt every paint.
    assert w._ensure_procedure_index() is idx


# ---------------------------------------------------------------------------
# font sizing: the common font_percent option + the portrait-pane fit
# (Beelink bench: text far too large in a ~657x1003 tab, font_percent ignored)
# ---------------------------------------------------------------------------
def _header_font_px(w):
    """Pixel size the real _paint_header sets, captured off a mock painter."""
    p = MagicMock()
    w._paint_header(p, w.width(), int(w.height() * 0.16), True)
    return p.setFont.call_args_list[0].args[0].pixelSize()


def _footer_font_px(w):
    p = MagicMock()
    footer_h = int(w.height() * 0.10)
    w._paint_footer(p, w.width(), w.height() - footer_h, footer_h, True)
    return p.setFont.call_args_list[0].args[0].pixelSize()


def test_builder_passes_font_percent_to_widget(fix, qtbot):
    w = factory.create_instrument(
        None, {"type": "flight_plan", "options": {}}, font_percent=0.8,
        font_family="DejaVu Sans Condensed")
    qtbot.addWidget(w)
    assert w.font_percent == 0.8

    unset = factory.create_instrument(
        None, {"type": "flight_plan", "options": {}},
        font_family="DejaVu Sans Condensed")
    qtbot.addWidget(unset)
    assert unset.font_percent is None


def test_yaml_font_percent_reaches_the_widget_through_the_screen_path(fix, qtbot):
    # The real Screen.setup_instruments sequence: apply_preferences ->
    # create_instrument -> apply_options, with a whole-number percent as the
    # configurator writes it.
    from pyefis.screens import screenbuilder_options, screenbuilder_preferences
    config = {"type": "flight_plan", "options": {"font_percent": 80}}
    font_percent, font_family = screenbuilder_preferences.apply_preferences(config, {})
    w = factory.create_instrument(None, config, font_percent=font_percent,
                                  font_family=font_family)
    qtbot.addWidget(w)
    screen = SimpleNamespace(instruments={0: w}, encoder_list=[])
    screenbuilder_options.apply_options(screen, 0, config)
    w.resize(1000, 600)
    assert w.font_percent == pytest.approx(0.8)
    assert w._font_scale() == pytest.approx(0.8)


@pytest.mark.parametrize("value", [150, "150"], ids=["int", "str"])
def test_font_percent_over_100_is_normalised_once_end_to_end(fix, qtbot, value):
    # G55 / pyEfis #355: a hand-written font_percent: 150 used to be
    # normalised by the screen path (150 -> 1.5) and again by _font_scale
    # (1.5 -> 0.015). Both screen paths -- the builder argument from
    # apply_preferences and apply_options' setattr -- must land 1.5.
    from pyefis.screens import screenbuilder_options, screenbuilder_preferences
    config = {"type": "flight_plan", "options": {"font_percent": value}}
    font_percent, font_family = screenbuilder_preferences.apply_preferences(config, {})
    built = factory.create_instrument(None, config, font_percent=font_percent,
                                      font_family=font_family)
    qtbot.addWidget(built)
    built.resize(1000, 600)
    assert built._font_scale() == pytest.approx(1.5)   # builder path alone

    screen = SimpleNamespace(instruments={0: built}, encoder_list=[])
    screenbuilder_options.apply_options(screen, 0, config)
    assert built.font_percent == pytest.approx(1.5)
    assert built._font_scale() == pytest.approx(1.5)   # after the setattr path


@pytest.mark.parametrize("value,expected", [
    (None, 1.0), (0.8, 0.8), ("0.8", 0.8), (1.5, 1.5),
    (1.0, 1.0), (0, 1.0), (-5, 1.0), ("bogus", 1.0), (float("nan"), 1.0),
])
def test_font_percent_is_a_fraction_with_guards(fix, qtbot, value, expected):
    # The widget takes the already-normalised fraction (the screen paths run
    # normalize_font_percent; see the end-to-end test above), plus
    # unset/zero/negative/garbage = 100%. A landscape pane has fit 1.0, so the
    # scale is the user factor alone.
    w = flight_plan.FlightPlan(None, font_percent=value)
    qtbot.addWidget(w)
    w.resize(1000, 600)
    assert w._font_scale() == pytest.approx(expected)


def test_font_percent_half_halves_the_header_font(fix, qtbot):
    _define_all_fp1_keys(fix)
    default = flight_plan.FlightPlan(None)
    half = flight_plan.FlightPlan(None, font_percent=0.5)
    for w in (default, half):
        qtbot.addWidget(w)
        w.resize(1000, 600)
    assert _header_font_px(default) == int(int(600 * 0.16) * 0.32)  # 30, as before
    assert _header_font_px(half) == pytest.approx(_header_font_px(default) / 2, abs=1)
    # the legibility floors still hold at a tiny user scale
    tiny = flight_plan.FlightPlan(None, font_percent=0.01)
    qtbot.addWidget(tiny)
    tiny.resize(1000, 600)
    assert _header_font_px(tiny) == 10
    assert _footer_font_px(tiny) == 9


def test_portrait_pane_shrinks_fonts_landscape_is_unchanged(fix, qtbot):
    _define_all_fp1_keys(fix)
    beelink = flight_plan.FlightPlan(None)   # Beelink Flight Plan tab
    landscape = flight_plan.FlightPlan(None)
    for w, size in ((beelink, (657, 1003)), (landscape, (1000, 600))):
        qtbot.addWidget(w)
        w.resize(*size)
    assert landscape._font_scale() == 1.0
    assert beelink._font_scale() < landscape._font_scale()
    assert beelink._font_scale() == pytest.approx((657 / 1003) / flight_plan._FONT_FIT_ASPECT)
    # landscape sizes are exactly the pre-fix formulas
    assert _header_font_px(landscape) == max(10, int(int(600 * 0.16) * 0.32))
    assert _footer_font_px(landscape) == max(9, int(int(600 * 0.10) * 0.34))
    # the portrait pane's header/footer text is scaled down from those formulas
    assert _header_font_px(beelink) < max(10, int(int(1003 * 0.16) * 0.32))
    assert _footer_font_px(beelink) < max(9, int(int(1003 * 0.10) * 0.34))


def test_font_scale_guards_a_zero_height_widget(fix, qtbot):
    w = flight_plan.FlightPlan(None, font_percent=0.5)
    qtbot.addWidget(w)
    w.resize(0, 0)
    assert w._font_scale() == pytest.approx(0.5)


def test_font_scaling_never_moves_tap_targets(fix, qtbot):
    # Only fonts shrink -- layout and hit-test rects are identical.
    _define_all_fp1_keys(fix)
    rects = []
    for fp in (None, 0.5):
        w = flight_plan.FlightPlan(None, font_percent=fp)
        qtbot.addWidget(w)
        w.resize(657, 1003)
        w._plan = _plan(4)
        w._commit()
        w.grab()
        rects.append([t[:4] for t in w._tap_targets])
    assert rects[0] and rects[0] == rects[1]


# ---------------------------------------------------------------------------
# keypad + FastFind + commit
# ---------------------------------------------------------------------------
def test_keypad_fastfind_and_commit_writes_seq_last(fix, qtbot, tmp_path):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_index(w, _build_fixture_index(tmp_path))

    w._footer_add()
    assert w._page == "entry"
    for ch in "KS":
        w._entry_key(ch)
    assert w._entry_field == "KS"
    assert w._entry_suffix() == "BA"  # nearest match from the aircraft (0,0)

    fix.db.clientthread.sendqueue.reset_mock()
    w._entry_enter()
    # What went to the gateway, in order (each put() is a KEY;value;flags line).
    order = [c.args[0].decode().split(";")[0]
             for c in fix.db.clientthread.sendqueue.put.call_args_list]

    assert w._page == "fpl"
    assert w._plan.count == 1
    assert w._plan.waypoints[0].id == "KSBA"
    assert order[-1] == "FPLSEQ"
    assert order.index("FPL1ID") < order.index("FPLCOUNT") < order.index("FPLSEQ")


def test_fastfind_no_matches_and_duplicate(fix, qtbot, tmp_path):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_index(w, _build_fixture_index(tmp_path))

    w._footer_add()
    for ch in "ZZ":
        w._entry_key(ch)
    w._entry_enter()
    assert w._entry_message == "NO MATCHES"

    w._waypoint_index.user.add(lat=34.531, lon=-120.091, id="GVO")
    w._entry_clear()
    for ch in "GVO":
        w._entry_key(ch)
    w._entry_enter()
    assert w._entry_message == "DUPLICATE FOUND"
    assert len(w._entry_dupe_choices) == 2


# ---------------------------------------------------------------------------
# insert / remove
# ---------------------------------------------------------------------------
def test_insert_before_after_remove_reorder(fix, qtbot, tmp_path):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_index(w, _build_fixture_index(tmp_path))

    for ident in ("KSBA", "KSMX"):
        w._open_entry({"kind": "append", "index": None})
        for ch in ident:
            w._entry_key(ch)
        w._entry_enter()
    assert [wp.id for wp in w._plan.waypoints] == ["KSBA", "KSMX"]

    w._row_menu_index = 1
    w._row_menu_insert_before()
    for ch in "GVO":
        w._entry_key(ch)
    w._entry_enter()
    assert [wp.id for wp in w._plan.waypoints] == ["KSBA", "GVO", "KSMX"]

    w._row_menu_index = 0
    w._row_menu_remove()
    assert [wp.id for wp in w._plan.waypoints] == ["GVO", "KSMX"]


def test_header_name_tracks_keypad_appends_until_named(fix, qtbot, tmp_path):
    """pyEfis #327, the bench repro: KSBA GVO KSMX entered on the keypad
    stayed "KSBA-KSBA" in the header and on FPLNAME."""
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_index(w, _build_fixture_index(tmp_path))

    seen = []
    for ident in ("KSBA", "GVO", "KSMX"):
        w._open_entry({"kind": "append", "index": None})
        for ch in ident:
            w._entry_key(ch)
        w._entry_enter()
        seen.append((w._plan.name or w._plan.default_name(),
                     fix.db.get_item("FPLNAME").value))
    assert seen == [("KSBA-KSBA", "KSBA-KSBA"), ("KSBA-GVO", "KSBA-GVO"),
                    ("KSBA-KSMX", "KSBA-KSMX")]


# ---------------------------------------------------------------------------
# set role + refusals
# ---------------------------------------------------------------------------
def test_set_role_writes_fplfflags_and_label(fix, qtbot):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w._plan = _plan(3)
    w._commit()

    w._row_menu_index = 1
    w._row_menu_set_role("faf")
    assert w._plan.waypoints[1].role == "faf"
    assert int(fix.db.get_item("FPL2FLAGS").value) == fixbridge.ROLE_TO_FLAG["faf"]
    assert flight_plan.ROLE_ABBREV["faf"] == "FAF"


def test_set_role_refuses_second_faf(fix, qtbot):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w._plan = _plan(3)
    w._plan.set_role(0, "faf")
    w._commit()

    w._row_menu_index = 1
    w._row_menu_set_role("faf")
    assert "FAF" in w._message
    assert w._plan.waypoints[1].role == "none"


def test_set_role_refuses_map_before_faf(fix, qtbot):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w._plan = _plan(3)
    w._plan.set_role(2, "faf")
    w._commit()

    w._row_menu_index = 0
    w._row_menu_set_role("map")
    assert "MAP" in w._message or "FAF" in w._message
    assert w._plan.waypoints[0].role == "none"


# ---------------------------------------------------------------------------
# header: LNAV / LOI, activate leg, row colours, state badge
# ---------------------------------------------------------------------------
def test_header_shows_lnav_and_loi(fix, qtbot):
    _define_all_fp1_keys(fix)
    fix.db.set_value("FPLAPR", 2)
    fix.db.set_value("FPLINTEG", False)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.resize(480, 320)

    assert w._approach_text() == "LNAV"
    assert w._engine_value("FPLINTEG") is False
    w.grab()


def test_activate_leg_issues_act_command(fix, qtbot):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w._plan = _plan(3)
    w._commit()

    w._row_menu_index = 1
    w._row_menu_activate_leg()
    assert fix.db.get_item("FPLCMD").value == "1 ACT 2"



# ---------------------------------------------------------------------------
# Suspended at the MAP (G49, pyEfis #330): alert + "Fly the missed"
# ---------------------------------------------------------------------------
def _approach_plan():
    roles = ("none", "iaf", "faf", "map", "mahp")
    return fp_model.FlightPlan(name="APR", waypoints=[
        fp_model.Waypoint(id=f"AP{i}", type="fix", lat=34.0 + 0.1 * i, lon=-119.0,
                          role=role)
        for i, role in enumerate(roles)
    ])


def _suspended_widget(fix, qtbot, act_leg, tf, susp_map=1):
    """Suspended on the approach. susp_map is the engine's FPLSUSPMAP;
    None leaves the key undefined, as on a gateway older than G49."""
    _define_all_fp1_keys(fix)
    if susp_map is not None:
        _define(fix, "FPLSUSPMAP", "int", susp_map)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.resize(480, 320)
    w._plan = _approach_plan()
    w._commit()
    fix.db.set_value("FPLSTATE", 3)
    fix.db.set_value("FPLACTLEG", act_leg)
    fix.db.set_value("FPLTF", tf)
    w._sync_engine_from_bridge()
    return w


def _menu_labels(w, monkeypatch):
    seen = []
    monkeypatch.setattr(w, "_paint_menu_list",
                        lambda p, w_, h, items, *a, **k: seen.extend(lb for lb, _cb in items))
    w._menu_open = True
    w.grab()
    w._menu_open = False
    return seen


def _banner_target(w):
    w.grab()
    hits = [t for t in w._tap_targets if t[4] == w._menu_suspend_resume]
    return hits[0] if hits else None


def test_map_auto_suspend_reads_fly_the_missed(fix, qtbot, monkeypatch):
    # The engine says suspended at the MAP (FPLSUSPMAP = 1).
    w = _suspended_widget(fix, qtbot, act_leg=4, tf=2, susp_map=1)
    assert w._suspended_at_map() is True
    assert "Fly the missed" in _menu_labels(w, monkeypatch)
    assert "Resume" not in _menu_labels(w, monkeypatch)


@pytest.mark.parametrize("act_leg,tf", [
    (2, 2),   # pilot SUSP past an IAF
    (3, 1),   # pilot SUSP on the leg to the FAF
    (4, 1),   # pilot SUSP on final, short of the MAP
    # A pilot SUSP past the MAP: held from before it, or after a missed with
    # no MAHP. Active leg on the MAP and FROM, the very state the old
    # inference called "at the MAP"; the engine says 0, so it is a plain
    # suspend and RESUME only un-suspends.
    (4, 2),
])
def test_suspend_elsewhere_keeps_resume(fix, qtbot, monkeypatch, act_leg, tf):
    w = _suspended_widget(fix, qtbot, act_leg=act_leg, tf=tf, susp_map=0)
    assert w._suspended_at_map() is False
    labels = _menu_labels(w, monkeypatch)
    assert "Resume" in labels and "Fly the missed" not in labels
    assert _banner_target(w) is None


def test_older_gateway_without_fplsuspmap_keeps_resume(fix, qtbot, monkeypatch):
    # The MAP auto-suspend's own state on the other keys, but no FPLSUSPMAP:
    # pre-G49 behaviour, nothing inferred.
    w = _suspended_widget(fix, qtbot, act_leg=4, tf=2, susp_map=None)
    assert w._bridge.available is True
    assert w._suspended_at_map() is False
    labels = _menu_labels(w, monkeypatch)
    assert "Resume" in labels and "Fly the missed" not in labels
    assert _banner_target(w) is None


def test_fplsuspmap_change_alone_brings_up_the_banner(fix, qtbot):
    w = _suspended_widget(fix, qtbot, act_leg=4, tf=2, susp_map=0)
    assert _banner_target(w) is None
    fix.db.set_value("FPLSUSPMAP", 1)   # no explicit sync: the bridge listener
    assert w._suspended_at_map() is True
    assert _banner_target(w) is not None


def test_not_suspended_reads_suspend_and_shows_no_banner(fix, qtbot, monkeypatch):
    w = _suspended_widget(fix, qtbot, act_leg=4, tf=2)
    # FPLSTATE lands before FPLSUSPMAP clears (one key at a time on the bus):
    # no banner in between, and the menu already reads "Suspend".
    fix.db.set_value("FPLSTATE", 1)
    w._sync_engine_from_bridge()
    assert "Suspend" in _menu_labels(w, monkeypatch)
    assert _banner_target(w) is None


def test_map_suspend_banner_sends_resume(fix, qtbot):
    w = _suspended_widget(fix, qtbot, act_leg=4, tf=2)
    target = _banner_target(w)
    assert target is not None, "no continue action on the FPL page at the MAP"
    x, y, bw, bh, _cb = target
    footer_top = w.height() - int(w._chrome_h(w.height(), 1.3, 0.18))
    assert y + bh <= footer_top, "the banner must not cover the soft keys"
    rows = [t for t, k in zip(w._tap_targets, w._tap_kinds) if k == "row"]
    # Rows scrolled out of the list keep their rects (PA15: the encoder walks
    # them) but are clipped to, and only tappable inside, the list viewport.
    assert rows and w._list_view["bottom"] <= y, \
        "the list must lay out above the banner, not under it"
    QTest.mouseClick(w, Qt.MouseButton.LeftButton,
                     pos=QPoint(int(x + bw / 2), int(y + bh / 2)))
    assert fix.db.get_item("FPLCMD").value == "1 RESUME"


def test_map_suspend_banner_yields_to_an_open_overlay(fix, qtbot):
    w = _suspended_widget(fix, qtbot, act_leg=4, tf=2)
    w._menu_open = True
    # The menu carries the action itself; the banner's tap must not sit
    # under the dimmed backdrop as a second, hidden target.
    assert _banner_target(w) is None

def test_row_colors_active_past_future(fix, qtbot):
    _define_all_fp1_keys(fix)
    fix.db.set_value("FPLACTLEG", 2)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    active_idx = int(w._engine_value("FPLACTLEG")) - 1
    assert active_idx == 1
    assert w._row_color(0, active_idx) == w.past_color
    assert w._row_color(1, active_idx) == w.active_color
    assert w._row_color(2, active_idx) == w.future_color


def test_single_waypoint_row_height_is_capped_not_full_list_height(fix, qtbot):
    # Bench regression (AER-805): a 1-waypoint plan's row stretched to fill
    # the whole list area, rendering a screen-filling icon and font.
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.resize(960, 1080)
    w._plan = _plan(1)
    w._commit()
    # The cap is now physical (`_row_h_cap`, millimetres) rather than
    # `header_h` = 0.16 * pane height. This used to recompute the old formula
    # locally and assert it against itself, which stayed green while saying
    # nothing about the widget -- ask the widget instead.
    header_h = int(w._chrome_h(w.height(), 2.0, 0.26))
    footer_h = int(w._chrome_h(w.height(), 1.3, 0.18))
    list_h = w.height() - header_h - footer_h
    row_h = max(14, min(list_h / 1, w._row_h_cap()))
    assert row_h == pytest.approx(w._row_h_cap())
    assert row_h < list_h / 2, "a single waypoint must not stretch to the list area"
    w.grab()


@pytest.mark.parametrize("state,badge", [(0, ""), (1, "LEG"), (2, "DIRECT"), (3, "SUSP")])
def test_state_badge_follows_fplstate(fix, qtbot, state, badge):
    _define_all_fp1_keys(fix)
    fix.db.set_value("FPLSTATE", state)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    assert w._state_badge() == badge


@pytest.mark.parametrize("columns", ["DTK,DIS,CUM", "ETE,ETA", "DIS", "cum,dtk,ete,eta,dis"])
def test_columns_variants_render(fix, qtbot, columns):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.resize(480, 320)
    w.columns = columns
    w._plan = _plan(4)
    w._commit()
    w.grab()


# ---------------------------------------------------------------------------
# Menu: Store
# ---------------------------------------------------------------------------
def test_menu_store_writes_a_catalog_file(qtbot, tmp_path):
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_catalog(w, fp_catalog.Catalog(tmp_path))
    w._plan = fp_model.FlightPlan(name="KSBA-KSMX", waypoints=[
        fp_model.Waypoint(id="KSBA", type="airport", lat=34.4, lon=-119.8),
        fp_model.Waypoint(id="KSMX", type="airport", lat=34.9, lon=-120.5),
    ])
    w._menu_store()
    assert w._message == "STORED"
    saved = list(tmp_path.glob("*.json"))
    assert len(saved) == 1


# ---------------------------------------------------------------------------
# Toast expiry (pyEfis #323)
# ---------------------------------------------------------------------------
def test_store_toast_clears_after_timeout(fix, qtbot, tmp_path):
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.toast_ms = 50
    _install_catalog(w, fp_catalog.Catalog(tmp_path))
    w._plan = fp_model.FlightPlan(name="KSBA-KSMX", waypoints=[
        fp_model.Waypoint(id="KSBA", type="airport", lat=34.4, lon=-119.8),
        fp_model.Waypoint(id="KSMX", type="airport", lat=34.9, lon=-120.5),
    ])
    w._menu_store()
    assert w._message == "STORED"
    qtbot.waitUntil(lambda: w._message == "", timeout=2000)
    assert not w._toast_timer.isActive()


def test_new_toast_restarts_the_timer(fix, qtbot):
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.toast_ms = 300
    w._message = "STORED"
    qtbot.wait(200)
    w._message = "ROUTE FULL"
    # Past the first message's deadline, inside the second's.
    qtbot.wait(200)
    assert w._message == "ROUTE FULL"
    qtbot.waitUntil(lambda: w._message == "", timeout=2000)


def test_toast_default_timeout_is_finite():
    assert 0 < flight_plan.TOAST_MS <= 10000


def test_tap_clears_toast(fix, qtbot):
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.resize(400, 400)
    w._message = "STORED"
    # A tap on empty space (no target there) still dismisses it.
    w._tap_targets = []
    w._tap_kinds = []
    QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=w.rect().center())
    assert w._message == ""
    assert not w._toast_timer.isActive()


def test_tap_whose_callback_raises_a_toast_keeps_it(fix, qtbot):
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.resize(400, 400)
    w._message = "STORED"

    def raise_toast():
        w._message = "NO AIRWAYS AT KSBA"

    w._tap_targets = [(0, 0, 400, 400, raise_toast)]
    w._tap_kinds = [None]
    QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=w.rect().center())
    assert w._message == "NO AIRWAYS AT KSBA"
    assert w._toast_timer.isActive()


# ---------------------------------------------------------------------------
# HMI verbs (lockstep coverage is tests/editor; this covers wiring + dispatch)
# ---------------------------------------------------------------------------
def test_all_hmi_verbs_registered():
    hmi.initialize({})
    for verb in ("flightplan page", "flightplan direct to"):
        assert verb in hmi.actions.signalMap


def test_flightplan_page_verb_returns_to_fpl(fix, qtbot):
    _define_all_fp1_keys(fix)
    hmi.initialize({})
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w._page = "entry"
    hmi.actions.trigger("flightplan page", "fpl")
    assert w._page == "fpl"


def test_flightplan_page_verb_respects_hmi_group(fix, qtbot):
    _define_all_fp1_keys(fix)
    hmi.initialize({})
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.hmi_group = "left"
    w._page = "entry"
    hmi.actions.trigger("flightplan page", "fpl right")
    assert w._page == "entry"
    hmi.actions.trigger("flightplan page", "fpl left")
    assert w._page == "fpl"


def _verb_widget(fix, qtbot):
    _define_all_fp1_keys(fix)
    hmi.initialize({})
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    return w


def test_flightplan_page_entry_opens_the_append_entry_page(fix, qtbot):
    """TESS7: the Tessera head's ADD WPT key, as the footer's ADD."""
    w = _verb_widget(fix, qtbot)
    w._open_row_menu(0)
    hmi.actions.trigger("flightplan page", "entry")
    assert w._page == "entry"
    assert w._entry_mode == {"kind": "append", "index": None}
    assert w._row_menu_index is None


def test_flightplan_page_menu_opens_the_fpl_menu_and_a_repeat_keeps_it(fix, qtbot):
    """TESS7: the head's MENU key opens the FPL page's menu from any page,
    and a second press does not toggle it shut."""
    w = _verb_widget(fix, qtbot)
    w._open_dto_page()
    hmi.actions.trigger("flightplan page", "menu")
    assert w._page == "fpl" and w._menu_open
    hmi.actions.trigger("flightplan page", "menu")
    assert w._page == "fpl" and w._menu_open


@pytest.mark.parametrize("page", ["entry", "menu"])
def test_flightplan_page_entry_and_menu_are_refused_on_a_locked_kiosk(
        fix, qtbot, monkeypatch, page):
    w = _verb_widget(fix, qtbot)
    w._page = "fpl"
    monkeypatch.setattr(flight_plan.kiosk, "locked", lambda: True)
    hmi.actions.trigger("flightplan page", page)
    assert w._page == "fpl" and not w._menu_open


# ---------------------------------------------------------------------------
# Direct To (DTO) page (FP5b)
# ---------------------------------------------------------------------------
def test_dto_page_tabs_render_from_fixture_and_plan(fix, qtbot, tmp_path):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.resize(480, 320)
    _install_index(w, _build_fixture_index(tmp_path))
    w._plan = _plan(2)
    w._commit()

    w._open_dto_page()
    assert w._page == "dto"
    for tab in flight_plan.DTO_TABS:
        w._select_dto_tab(tab)
        w.grab()  # must not raise on any tab


def test_dto_activate_from_fpl_tab_issues_dto_k(fix, qtbot):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w._plan = _plan(3)
    w._commit()

    w._open_dto_page()
    w._select_dto_tab("FPL")
    w._dto_select_fpl(1)
    w._dto_activate()

    assert fix.db.get_item("DTOID").value == "WP01"
    assert fix.db.get_item("FPLCMD").value == "1 DTO 2"
    assert w._page == "fpl"


def test_dto_activate_from_nearest_stages_and_issues_plain_dto(fix, qtbot, tmp_path):
    _define_all_fp1_keys(fix)
    fix.db.set_value("LAT", 34.4)
    fix.db.set_value("LONG", -119.8)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_index(w, _build_fixture_index(tmp_path))

    w._open_dto_page()
    w._select_dto_tab("NRST APT")
    results = w._ensure_waypoint_index().nearest(
        *w._aircraft_position(), types=frozenset({"airport"}))
    assert results
    wp = results[0][0]
    w._dto_select_nearest(wp)
    w._dto_activate()

    assert fix.db.get_item("DTOID").value == wp.id
    assert fix.db.get_item("FPLCMD").value == "1 DTO"
    assert w._page == "fpl"


def test_dto_activate_from_waypoint_tab_via_entry(fix, qtbot, tmp_path):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_index(w, _build_fixture_index(tmp_path))

    w._open_dto_page()
    for ch in "KSBA":
        w._entry_key(ch)
    w._entry_enter()

    assert fix.db.get_item("DTOID").value == "KSBA"
    assert fix.db.get_item("FPLCMD").value == "1 DTO"
    assert w._page == "fpl"


def test_dto_button_reads_remove_and_issues_dtox_when_active(fix, qtbot):
    _define_all_fp1_keys(fix)
    fix.db.set_value("FPLSTATE", 2)  # DIRECT
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)

    w._open_dto_page()
    w._dto_activate()

    assert fix.db.get_item("FPLCMD").value == "1 DTOX"
    assert w._page == "fpl"


def test_dto_activate_without_a_target_shows_message(fix, qtbot):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)

    w._open_dto_page()
    w._select_dto_tab("FPL")
    w._dto_activate()

    assert w._message == "SELECT A WAYPOINT"
    assert w._page == "dto"


def _dto_prompted(fix, qtbot, tab):
    """A DTO page showing the SELECT A WAYPOINT prompt on `tab` (#326)."""
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w._plan = _plan(3)
    w._commit()
    w._open_dto_page()
    w._select_dto_tab(tab)
    w._dto_activate()
    assert w._message == "SELECT A WAYPOINT"
    return w


def test_dto_prompt_clears_on_fpl_selection_and_activation(fix, qtbot):
    w = _dto_prompted(fix, qtbot, "FPL")
    w._dto_select_fpl(1)
    assert w._message == ""
    w._dto_activate()
    assert fix.db.get_item("FPLCMD").value == "1 DTO 2"
    assert w._page == "fpl"
    assert w._message == ""


def test_dto_prompt_clears_on_nearest_selection(fix, qtbot, tmp_path):
    w = _dto_prompted(fix, qtbot, "NRST APT")
    _install_index(w, _build_fixture_index(tmp_path))
    wp = w._ensure_waypoint_index().lookup("KSBA")[0]
    w._dto_select_nearest(wp)
    assert w._message == ""


def test_dto_prompt_clears_on_waypoint_tab_activation(fix, qtbot, tmp_path):
    # The FP8 bench repro: ACTIVATE with nothing typed, then type and enter.
    w = _dto_prompted(fix, qtbot, "Waypoint")
    _install_index(w, _build_fixture_index(tmp_path))
    for ch in "KSBA":
        w._entry_key(ch)
    w._entry_enter()
    assert fix.db.get_item("FPLCMD").value == "1 DTO"
    assert w._page == "fpl"
    assert w._message == ""


def test_dto_prompt_clears_when_the_page_is_cancelled(fix, qtbot):
    w = _dto_prompted(fix, qtbot, "FPL")
    w._close_dto()
    assert w._page == "fpl"
    assert w._message == ""


# ---------------------------------------------------------------------------
# Catalog page (FP5b)
# ---------------------------------------------------------------------------
def test_catalog_list_sorted_nearest_modified_first(qtbot, tmp_path):
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_catalog(w, fp_catalog.Catalog(tmp_path))
    cat = w._ensure_catalog()
    older = cat.save(fp_model.FlightPlan(
        name="OLDER", waypoints=[fp_model.Waypoint(id="A", type="fix", lat=0, lon=0)]))
    newer = cat.save(fp_model.FlightPlan(
        name="NEWER", waypoints=[fp_model.Waypoint(id="B", type="fix", lat=0, lon=0)]))
    now = time.time()
    os.utime(tmp_path / f"{older}.json", (now - 100, now - 100))
    os.utime(tmp_path / f"{newer}.json", (now, now))

    entries = w._catalog_entries()
    assert [e.name for e in entries] == ["NEWER", "OLDER"]


def test_catalog_activate_replaces_plan(fix, qtbot, tmp_path):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_catalog(w, fp_catalog.Catalog(tmp_path))
    slug = w._ensure_catalog().save(fp_model.FlightPlan(
        name="KSBA-KSMX",
        waypoints=[fp_model.Waypoint(id="KSBA", type="airport", lat=34.4, lon=-119.8),
                   fp_model.Waypoint(id="KSMX", type="airport", lat=34.9, lon=-120.5)]))

    w._catalog_activate(slug)

    assert [wp.id for wp in w._plan.waypoints] == ["KSBA", "KSMX"]
    assert w._plan_dirty is False
    assert w._page == "fpl"
    assert fix.db.get_item("FPL1ID").value == "KSBA"


def test_catalog_activate_confirms_when_plan_unsaved(fix, qtbot, tmp_path):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_catalog(w, fp_catalog.Catalog(tmp_path))
    w._plan = _plan(2)
    w._plan_dirty = True
    w._commit()
    slug = w._ensure_catalog().save(fp_model.FlightPlan(
        name="OTHER", waypoints=[fp_model.Waypoint(id="X", type="fix", lat=1, lon=1)]))

    w._catalog_activate(slug)
    assert w._catalog_confirm == {"kind": "activate", "slug": slug}
    assert [wp.id for wp in w._plan.waypoints] == ["WP00", "WP01"]  # not yet replaced

    w._catalog_confirm_yes()
    assert [wp.id for wp in w._plan.waypoints] == ["X"]


def test_catalog_invert_activate_does_not_persist(fix, qtbot, tmp_path):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_catalog(w, fp_catalog.Catalog(tmp_path))
    slug = w._ensure_catalog().save(fp_model.FlightPlan(
        name="AB", waypoints=[fp_model.Waypoint(id="A", type="fix", lat=0, lon=0),
                               fp_model.Waypoint(id="B", type="fix", lat=1, lon=1)]))

    w._catalog_invert_activate(slug)

    assert [wp.id for wp in w._plan.waypoints] == ["B", "A"]
    stored = w._ensure_catalog().load(slug)
    assert [wp.id for wp in stored.waypoints] == ["A", "B"]  # unchanged on disk


def test_catalog_edit_loads_without_publishing(fix, qtbot, tmp_path):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_catalog(w, fp_catalog.Catalog(tmp_path))
    slug = w._ensure_catalog().save(fp_model.FlightPlan(
        name="AB", waypoints=[fp_model.Waypoint(id="A", type="fix", lat=0, lon=0)]))

    w._catalog_edit(slug)

    assert [wp.id for wp in w._plan.waypoints] == ["A"]
    assert w._plan_dirty is False
    assert w._page == "fpl"
    assert int(fix.db.get_item("FPLCOUNT").value) == 0  # bus untouched


def test_catalog_copy_writes_a_new_slug(qtbot, tmp_path):
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_catalog(w, fp_catalog.Catalog(tmp_path))
    slug = w._ensure_catalog().save(fp_model.FlightPlan(
        name="AB", waypoints=[fp_model.Waypoint(id="A", type="fix", lat=0, lon=0)]))

    w._catalog_copy_prompt(slug)
    assert w._modal is not None
    w._modal["value"] = "AB COPY"
    w._modal_enter()

    assert w._catalog_message == "COPIED"
    assert len(w._ensure_catalog().list()) == 2


def test_catalog_delete_removes_entry(qtbot, tmp_path):
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_catalog(w, fp_catalog.Catalog(tmp_path))
    slug = w._ensure_catalog().save(fp_model.FlightPlan(
        name="AB", waypoints=[fp_model.Waypoint(id="A", type="fix", lat=0, lon=0)]))

    w._catalog_delete_request(slug)
    assert w._catalog_confirm == {"kind": "delete", "slug": slug}
    w._catalog_confirm_yes()

    assert w._ensure_catalog().list() == []


def test_catalog_managed_route_hides_edit_and_delete(qtbot, tmp_path):
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_catalog(w, fp_catalog.Catalog(tmp_path))
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "managed_foo.json").write_text(json.dumps(fp_model.FlightPlan(
        name="MANAGED", waypoints=[fp_model.Waypoint(id="A", type="fix", lat=0, lon=0)]
    ).to_json()))

    labels = [label for label, _ in w._catalog_row_menu_items("managed_foo")]
    assert "Edit" not in labels
    assert "Delete" not in labels
    assert "Activate" in labels
    assert "Invert & Activate" in labels
    assert "Copy" in labels  # copying a managed route to a new slug is fine


def test_catalog_new_confirms_when_unsaved_then_clears(fix, qtbot, tmp_path):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_catalog(w, fp_catalog.Catalog(tmp_path))
    w._plan = _plan(2)
    w._plan_dirty = True
    w._commit()

    w._catalog_new()
    assert w._catalog_confirm == {"kind": "new"}
    w._catalog_confirm_yes()

    assert w._plan.count == 0
    assert w._page == "fpl"


def test_catalog_delete_all_skips_managed_routes_and_reports(qtbot, tmp_path):
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    cat = fp_catalog.Catalog(tmp_path)
    _install_catalog(w, cat)
    cat.save(fp_model.FlightPlan(
        name="A", waypoints=[fp_model.Waypoint(id="A", type="fix", lat=0, lon=0)]))
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "managed_locked.json").write_text(json.dumps(fp_model.FlightPlan(
        name="LOCKED", waypoints=[fp_model.Waypoint(id="B", type="fix", lat=0, lon=0)]
    ).to_json()))

    w._catalog_delete_all_request()
    w._catalog_confirm_yes()

    assert {e.slug for e in cat.list()} == {"managed_locked"}
    assert "SKIPPED 1 MANAGED" in w._catalog_message


@pytest.mark.parametrize("kind", ["activate", "invert_activate", "delete", "delete_all", "new"])
def test_catalog_confirm_no_by_touch_clears_the_question(fix, qtbot, tmp_path, kind):
    # FPCONF1 (AER-5821): the painted No button once called _close_menu,
    # which clears the FPL-page _confirm only, so on the Catalog page a tap
    # on No left the question up. The encoder back path was never affected.
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.resize(800, 480)
    cat = fp_catalog.Catalog(tmp_path)
    _install_catalog(w, cat)
    w._plan = _plan(2)
    w._plan_dirty = True
    w._commit()
    slug = cat.save(fp_model.FlightPlan(
        name="AB", waypoints=[fp_model.Waypoint(id="A", type="fix", lat=0, lon=0),
                               fp_model.Waypoint(id="B", type="fix", lat=1, lon=1)]))
    stored = {e.slug: cat.load(e.slug).to_json() for e in cat.list()}
    w._open_catalog_page()
    {
        "activate": lambda: w._catalog_activate(slug),
        "invert_activate": lambda: w._catalog_invert_activate(slug),
        "delete": lambda: w._catalog_delete_request(slug),
        "delete_all": w._catalog_delete_all_request,
        "new": w._catalog_new,
    }[kind]()
    assert w._catalog_confirm["kind"] == kind

    w.grab()
    (x, y, tw, th, _), = [t for t, k in zip(w._tap_targets, w._tap_kinds) if k == "no"]
    QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=QPoint(int(x + tw / 2), int(y + th / 2)))

    assert w._catalog_confirm is None
    assert w._page == "catalog"
    assert {e.slug: cat.load(e.slug).to_json() for e in cat.list()} == stored
    assert [wp.id for wp in w._plan.waypoints] == ["WP00", "WP01"]
    assert w._plan_dirty is True


# ---------------------------------------------------------------------------
# WPT Info page (FP5b)
# ---------------------------------------------------------------------------
def test_wpt_info_bearing_distance_from_lat_long(fix, qtbot):
    _define_all_fp1_keys(fix)
    fix.db.set_value("LAT", 34.0)
    fix.db.set_value("LONG", -120.0)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w._plan = fp_model.FlightPlan(waypoints=[
        fp_model.Waypoint(id="KSBA", type="airport", lat=34.4262, lon=-119.8404)])
    w._commit()

    w._row_menu_index = 0
    w._row_menu_wpt_info()

    ref_lat, ref_lon = w._aircraft_position()
    assert (ref_lat, ref_lon) == (34.0, -120.0)
    expected_brg = fp_geo.initial_bearing(ref_lat, ref_lon, 34.4262, -119.8404)
    expected_dist = fp_geo.distance_nm(ref_lat, ref_lon, 34.4262, -119.8404)
    assert fp_geo.initial_bearing(ref_lat, ref_lon, w._wpt_info.lat, w._wpt_info.lon) \
        == pytest.approx(expected_brg)
    assert fp_geo.distance_nm(ref_lat, ref_lon, w._wpt_info.lat, w._wpt_info.lon) \
        == pytest.approx(expected_dist)
    w.grab()  # the 1 Hz refresh timer must not make paint raise
    w._close_wpt_info()
    assert w._wpt_info is None


def test_user_waypoint_create_edit_delete_and_active_plan_refusal(fix, qtbot, tmp_path):
    _define_all_fp1_keys(fix)
    fix.db.set_value("LAT", 34.0)
    fix.db.set_value("LONG", -120.0)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_index(w, _build_fixture_index(tmp_path))

    # create: ident, comment, no reference VOR, lat, lon
    w._open_user_wpt_creator()
    w._modal["value"] = "TESTW"
    w._modal_enter()
    w._modal["value"] = "A COMMENT"
    w._modal_enter()
    assert w._modal["title"] == "REF VOR (BLANK=LAT/LON)"
    w._modal_enter()
    assert w._modal["title"] == "LAT"
    w._modal["value"] = "34.5000N"
    w._modal_enter()
    w._modal["value"] = "120.5000W"
    w._modal_enter()

    created = w._ensure_waypoint_index().user.lookup("TESTW")
    assert len(created) == 1
    assert created[0].lat == pytest.approx(34.5)
    assert created[0].lon == pytest.approx(-120.5)
    assert w._message == "CREATED TESTW"

    # edit: comment, lat, lon
    w._open_wpt_info(created[0])
    w._open_user_wpt_editor(w._wpt_info)
    w._modal["value"] = "EDITED"
    w._modal_enter()
    w._modal["value"] = "35.0000N"
    w._modal_enter()
    w._modal["value"] = "121.0000W"
    w._modal_enter()

    edited = w._ensure_waypoint_index().user.lookup("TESTW")[0]
    assert edited.comment == "EDITED"
    assert edited.lat == pytest.approx(35.0)
    assert edited.lon == pytest.approx(-121.0)
    assert w._message == "SAVED"

    # refused while it's in the active plan
    w._plan = fp_model.FlightPlan(waypoints=[
        fp_model.Waypoint(id="TESTW", type="user", lat=35.0, lon=-121.0)])
    w._open_wpt_info(w._plan.waypoints[0])
    w._user_wpt_delete_request(w._wpt_info)
    assert "active flight plan" in w._message
    assert w._ensure_waypoint_index().user.lookup("TESTW")

    # succeeds once it's no longer active
    w._plan = fp_model.FlightPlan()
    w._user_wpt_delete_request(edited)
    assert w._ensure_waypoint_index().user.lookup("TESTW") == []


# User waypoint by radial/distance or radial/radial (BRF21, AER-7926). Real
# rows (NASR effective 2026/10/29): VTU VOR/DME 15E, RZS VORTAC 14E. FIM
# carries no declination, as in a pack built before the column.
RADIAL_NAVAIDS = [
    ("VTU", "VOR/DME", "Ventura", "108.2", 0, 34.11506461, -119.04949866, 15.0),
    ("RZS", "VORTAC", "San Marcus", "114.9", 0, 34.50953197, -119.77098813, 14.0),
    ("FIM", "VORTAC", "Fillmore", "112.5", 0, 34.35669361, -118.88129111, None),
]


def _radial_widget(fix, qtbot, tmp_path):
    _define_all_fp1_keys(fix)
    fix.db.set_value("LAT", 34.0)
    fix.db.set_value("LONG", -120.0)
    path = tmp_path / "navaids.sqlite"
    con = sqlite3.connect(str(path))
    con.executescript(
        "CREATE TABLE navaids (id TEXT, type TEXT, name TEXT, freq TEXT, "
        "  elev_ft REAL, lat REAL, lon REAL, declination REAL);"
        "CREATE TABLE fixes (id TEXT, use_code TEXT, lat REAL, lon REAL);")
    con.executemany("INSERT INTO navaids VALUES (?,?,?,?,?,?,?,?)", RADIAL_NAVAIDS)
    con.commit()
    con.close()
    idx = fp_waypoints.WaypointIndex(navaids_db_path=path,
                                      user_file=tmp_path / "user.json")
    idx.wait_ready(5.0)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_index(w, idx)
    return w


def _enter(w, title, value):
    assert w._modal is not None and w._modal["title"] == title
    w._modal["value"] = value
    w._modal_enter()


def test_user_waypoint_by_radial_and_distance(fix, qtbot, tmp_path):
    w = _radial_widget(fix, qtbot, tmp_path)
    w._open_user_wpt_creator()
    _enter(w, "IDENT (BLANK=AUTO)", "VTU25")
    _enter(w, "COMMENT", "")
    _enter(w, "REF VOR (BLANK=LAT/LON)", "VTU")
    _enter(w, "RADIAL", "090")
    _enter(w, "DIST NM (BLANK=CROSS RADIAL)", "25")
    assert w._modal is None
    assert w._message == "CREATED VTU25"
    wp, = w._ensure_waypoint_index().user.lookup("VTU25")
    # VTU is aligned to 15E: the 090 radial is true 105.
    want = fp_geo.destination_point(34.11506461, -119.04949866, 105.0, 25.0)
    assert (wp.lat, wp.lon) == pytest.approx(want, abs=1e-9)
    assert fp_geo.distance_nm(34.11506461, -119.04949866, wp.lat, wp.lon) == pytest.approx(25.0)
    assert wp.comment == "VTU090/25"


def test_user_waypoint_by_two_radials(fix, qtbot, tmp_path):
    w = _radial_widget(fix, qtbot, tmp_path)
    w._open_user_wpt_creator()
    _enter(w, "IDENT (BLANK=AUTO)", "XING")
    _enter(w, "COMMENT", "MY CROSSING")
    _enter(w, "REF VOR (BLANK=LAT/LON)", "VTU")
    _enter(w, "RADIAL", "270")
    _enter(w, "DIST NM (BLANK=CROSS RADIAL)", "")
    _enter(w, "2ND VOR", "RZS")
    _enter(w, "2ND RADIAL", "180")
    assert w._message == "CREATED XING"
    wp, = w._ensure_waypoint_index().user.lookup("XING")
    # On VTU's 270 radial (true 285) and on RZS's 180 radial (true 194).
    assert fp_geo.initial_bearing(34.11506461, -119.04949866, wp.lat, wp.lon) \
        == pytest.approx(285.0, abs=1e-6)
    assert fp_geo.initial_bearing(34.50953197, -119.77098813, wp.lat, wp.lon) \
        == pytest.approx(194.0, abs=1e-6)
    assert wp.comment == "MY CROSSING"


def test_radial_refusals_reopen_their_field(fix, qtbot, tmp_path):
    w = _radial_widget(fix, qtbot, tmp_path)
    w._open_user_wpt_creator()
    _enter(w, "IDENT (BLANK=AUTO)", "")
    _enter(w, "COMMENT", "")
    _enter(w, "REF VOR (BLANK=LAT/LON)", "FIM")
    assert w._modal["message"] == "NO DECLINATION FOR FIM: OLD PACK"
    assert w._modal["value"] == "FIM"
    _enter(w, "REF VOR (BLANK=LAT/LON)", "VTU")
    _enter(w, "RADIAL", "400")
    assert w._modal["message"] == "RADIAL 0-360"
    _enter(w, "RADIAL", "360")
    _enter(w, "DIST NM (BLANK=CROSS RADIAL)", "")
    _enter(w, "2ND VOR", "RZS")
    # VTU's 360 radial (true 015) runs north-north-east, east of RZS, and
    # RZS's 270 radial runs west, away from it: the lines meet only behind
    # RZS. Its 090 radial does reach VTU's.
    _enter(w, "2ND RADIAL", "270")
    assert w._modal["message"] == "RADIALS DO NOT CROSS"
    assert w._ensure_waypoint_index().user.list() == []
    _enter(w, "2ND RADIAL", "090")
    assert w._message == "CREATED USR001"
    assert w._ensure_waypoint_index().user.lookup("USR001")[0].comment == "VTU360/RZS090"


def _keypad_top(w):
    """The top of the modal's first keypad row: the lowest-y tap target
    below the cancel X."""
    w.grab()
    box_y = w.height() * 0.1
    return min(y for x, y, tw, th, _ in w._tap_targets if y > box_y + w.height() * 0.8 * 0.1)


def test_radial_refusal_is_drawn_clear_of_the_keypad(fix, qtbot, tmp_path):
    """The shared modal kept a line for a refusal only on the route modal;
    elsewhere the keypad covered it. A radial field keeps the line from the
    start (box 22-28%), so the keypad does not move when a refusal appears."""
    w = _radial_widget(fix, qtbot, tmp_path)
    w.resize(800, 480)
    w._open_user_wpt_creator()
    _enter(w, "IDENT (BLANK=AUTO)", "")
    _enter(w, "COMMENT", "")
    box_y, box_h = w.height() * 0.1, w.height() * 0.8
    before = _keypad_top(w)
    _enter(w, "REF VOR (BLANK=LAT/LON)", "FIM")
    assert w._modal["message"]
    after = _keypad_top(w)
    assert after == pytest.approx(before)
    assert after >= box_y + box_h * 0.28 - 1e-6


def test_map_tap_prefill_skips_the_reference_vor(fix, qtbot, tmp_path):
    w = _radial_widget(fix, qtbot, tmp_path)
    w._act_create_waypoint((34.5, -120.0))
    _enter(w, "IDENT (BLANK=AUTO)", "TAP")
    _enter(w, "COMMENT", "")
    assert w._modal["title"] == "LAT"


# ---------------------------------------------------------------------------
# Physical keyboard (FP5b)
# ---------------------------------------------------------------------------
def test_keyboard_keyclicks_build_field_and_enter_commits(fix, qtbot, tmp_path):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    _install_index(w, _build_fixture_index(tmp_path))
    w.keyboard = True

    w._footer_add()
    QTest.keyClicks(w, "KSBA")
    assert w._entry_field == "KSBA"
    QTest.keyClick(w, Qt.Key.Key_Return)

    assert w._page == "fpl"
    assert w._plan.waypoints[-1].id == "KSBA"


def test_keyboard_escape_cancels_entry(fix, qtbot):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.keyboard = True

    w._footer_add()
    QTest.keyClicks(w, "AB")
    QTest.keyClick(w, Qt.Key.Key_Escape)

    assert w._page == "fpl"
    assert w._entry_mode is None


def test_keyboard_unbound_letter_not_consumed_when_page_closed(fix, qtbot):
    """When no ident-entry surface is open, a letter key is left un-accepted
    so it propagates to gui.py's ``keyPress`` signal / hmi/keys.py bindings,
    same as before this instrument's keyboard path existed (brief 3.5)."""
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.keyboard = True
    w._page = "fpl"

    evt = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_A, Qt.KeyboardModifier.NoModifier, "A")
    w.keyPressEvent(evt)

    assert evt.isAccepted() is False


def test_keyboard_disabled_consumes_nothing(fix, qtbot):
    _define_all_fp1_keys(fix)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.keyboard = False
    w._footer_add()

    evt = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_K, Qt.KeyboardModifier.NoModifier, "K")
    w.keyPressEvent(evt)

    assert evt.isAccepted() is False
    assert w._entry_field == ""


# ---------------------------------------------------------------------------
# The X-Plane crossfill line (fix-gateway FPLX4, AER-7315)
# ---------------------------------------------------------------------------
def _crossfill_widget(fix, qtbot, xfstat=1, xfmsg="", define=True, size=(480, 320)):
    _define_all_fp1_keys(fix)
    if define:
        _define(fix, "XFSTAT", "int", xfstat)
        _define(fix, "XFMSG", "str", xfmsg)
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.resize(*size)
    w._plan = _plan(3)
    w._commit()
    w._sync_engine_from_bridge()
    return w


def test_crossfill_message_shows_in_cyan_when_in_step(fix, qtbot):
    w = _crossfill_widget(fix, qtbot, xfstat=1, xfmsg="XP SENT 15")
    assert w._crossfill_text() == ("XP SENT 15", flight_plan._XF_INFO_COLOR)
    w.grab()
    assert w._crossfill_drawn == "XP SENT 15"


@pytest.mark.parametrize("xfstat,xfmsg", [(3, "XP NO APPROACH"), (4, "XP NO FIX BLOSS"),
                                          (0, "XP NO LINK")])
def test_crossfill_caution_states_are_amber(fix, qtbot, xfstat, xfmsg):
    w = _crossfill_widget(fix, qtbot, xfstat=xfstat, xfmsg=xfmsg)
    assert w._crossfill_text() == (xfmsg, flight_plan._EXPIRED_COLOR)


def test_crossfill_old_state_is_amber_whatever_its_value(fix, qtbot):
    # The link lost: XFSTAT old (the gateway flags it), the message says why.
    w = _crossfill_widget(fix, qtbot, xfstat=1, xfmsg="XP NO LINK")
    fix.db.get_item("XFSTAT").old = True
    w._sync_engine_from_bridge()
    assert w._crossfill_text() == ("XP NO LINK", flight_plan._EXPIRED_COLOR)


def test_no_message_no_line(fix, qtbot):
    # In step, crossfill off (XFSTAT never written: 0 and old), or nothing to say.
    w = _crossfill_widget(fix, qtbot, xfstat=0, xfmsg="")
    fix.db.get_item("XFSTAT").old = True
    w._sync_engine_from_bridge()
    assert w._crossfill_text() is None
    w.grab()
    assert w._crossfill_drawn is None


def test_older_gateway_without_the_keys_draws_no_line(fix, qtbot):
    w = _crossfill_widget(fix, qtbot, define=False)
    assert w._bridge.available is True
    assert w._crossfill_text() is None
    w.grab()
    assert w._crossfill_drawn is None


def test_a_new_crossfill_message_alone_repaints(fix, qtbot):
    w = _crossfill_widget(fix, qtbot, xfstat=1, xfmsg="")
    fix.db.set_value("XFMSG", "XP NO FIX BLOSS")   # no explicit sync: the listener
    fix.db.set_value("XFSTAT", 4)
    assert w._crossfill_text() == ("XP NO FIX BLOSS", flight_plan._EXPIRED_COLOR)


def test_crossfill_line_never_covers_the_approach_or_procedure_text(fix, qtbot, monkeypatch):
    """Whatever the font: the line starts after the approach state, ends
    before the procedure text it leaves standing, and is whole when the line
    can hold it (the procedure text gives way first)."""
    for size in ((649, 993), (800, 480), (480, 320)):
        w = _crossfill_widget(fix, qtbot, xfstat=3, xfmsg="XP NO APPROACH", size=size)
        fix.db.set_value("FPLAPR", 2)
        fix.db.set_value("FPLINTEG", True)        # no LOI
        monkeypatch.setattr(w, "_procedure_text", lambda: ("RNAV  AIRAC 2611", "#9a9a9a"))
        w._sync_engine_from_bridge()
        w.grab()
        r = w._crossfill_rect
        assert r is not None, size
        assert r.left() > 4, size                 # after "LNAV" and its gap
        assert r.right() < w._proc_ink_left, size
        if w._crossfill_drawn != "XP NO APPROACH":
            # Cut only once the procedure text has given way.
            assert w._proc_ink_left == w.width() - 4, size


def test_on_a_narrow_pane_the_procedure_text_gives_way(fix, qtbot, monkeypatch):
    # A procedure text too long to share the line with any font: it gives way,
    # and the crossfill message is drawn whole.
    w = _crossfill_widget(fix, qtbot, xfstat=0, xfmsg="XP NO LINK", size=(400, 320))
    fix.db.set_value("FPLINTEG", True)
    monkeypatch.setattr(w, "_procedure_text", lambda: ("RNAV  AIRAC 2611  " * 6, "#9a9a9a"))
    w._sync_engine_from_bridge()
    w.grab()
    assert w._crossfill_drawn == "XP NO LINK"
    assert w._proc_ink_left == w.width() - 4      # no procedure text drawn
