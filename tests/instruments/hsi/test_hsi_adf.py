"""ADF on an HSI bearing pointer by installation option (ADF2, pyEfis#629).

Bill's rulings, 2026-11-27 (ADF spike decisions 1 and 3): each pointer keeps one
fixed source, now chosen per installation (``bearing1_source: vor1|adf1``,
``bearing2_source: vor2|adf1``), and the tab cycle is unchanged (HSIBRG4). The
readout shows "ADF", the tuned frequency and the NDB ident looked up from the
navaids pack, in a lighter style with no verified mark. ANT shows "ANT" with no
needle. An ADF never drives the CDI, so it is never dropped as a CDI duplicate.
"""

import sqlite3
from unittest import mock

import pytest
from PyQt6.QtGui import QColor, QPaintEvent

from pyefis.instruments import hsi
from pyefis.flightplan import ndb_ident


def _define(fix, key, value, dtype="float", lo=0.0, hi=359.9):
    fix.db.define_item(key, key, dtype, lo, hi, "", 50000, "")
    fix.db.set_value(key, value)
    it = fix.db.get_item(key)
    it.old = it.bad = it.fail = False
    return it


def _adf_keys(fix, *, brg=200.0, freq=338.0, mode=2, src1=0.0, src2=1.0):
    """The bearing keys plus the ADF block (roadmap 9.1). BRG2 carries the
    ADF bearing when BRG2SRC is 4; the test sets it directly."""
    _define(fix, "BRG1", 30.0)
    _define(fix, "BRG2", brg)
    _define(fix, "BRG1SRC", src1, lo=0.0, hi=4.0)
    _define(fix, "BRG2SRC", src2, lo=0.0, hi=4.0)
    _define(fix, "ADF1FREQ", freq, lo=190.0, hi=1799.5)
    _define(fix, "ADF1MODE", mode, dtype="int", lo=0, hi=3)


def _mk(qtbot, fix, *, orientation="heading_up", layout="top_panel",
        size=(400, 400), navsrc=2.0, **keys):
    _adf_keys(fix, **keys)
    w = hsi.HSI(font_percent=0.05)
    qtbot.addWidget(w)
    w.bearing1_enabled = w.bearing2_enabled = True
    w.bearing2_source = "adf1"
    w.orientation = orientation
    w.readout_layout = layout
    w.resize(*size)
    w.show()
    qtbot.waitExposed(w)
    w._HeadFail = w._HeadBad = w._HeadOld = False
    w.navsrcdb = object()
    w._navsrc = navsrc
    for n in (1, 2):
        w._brgOld[n] = w._brgBad[n] = w._brgFail[n] = False
    return w


def _turn_on_adf(w):
    for _ in range(len(w._BEARING_STATES)):
        if w._bearing_selected(2):
            return
        w._step_bearing_state()
    assert w._bearing_selected(2)


# --- the installation option -------------------------------------------------

def test_default_sources_are_the_vors(fix, qtbot):
    """No option: today's behaviour, pointer 1 VOR1 (0), pointer 2 VOR2 (1)."""
    _adf_keys(fix)
    w = hsi.HSI(font_percent=0.05)
    qtbot.addWidget(w)
    assert (w._bearing_source(1), w._bearing_source(2)) == (0, 1)


@pytest.mark.parametrize("n, opt, src", [
    (1, "vor1", 0), (1, "adf1", 4), (1, "ADF1", 4),
    (2, "vor2", 1), (2, "adf1", 4),
    # a value the pointer does not take falls back to its VOR
    (1, "vor2", 0), (2, "vor1", 1), (2, "gps", 1), (1, "", 0), (2, None, 1),
])
def test_bearing_source_option(fix, qtbot, n, opt, src):
    _adf_keys(fix)
    w = hsi.HSI(font_percent=0.05)
    qtbot.addWidget(w)
    setattr(w, "bearing%d_source" % n, opt)
    assert w._bearing_source(n) == src


def test_turning_an_adf_pointer_on_sends_brgsrc_4(fix, qtbot, monkeypatch):
    """The HSI writes BRGnSRC = 4 for an ADF pointer, as it writes 0/1 for a
    VOR one, so fix-gateway's select routes ADF1BRG into BRG2."""
    w = _mk(qtbot, fix, src1=2.0, src2=2.0)          # both on GPS to start
    sent = []
    monkeypatch.setattr(hsi.fix.db, "queue_out", lambda b: sent.append(
        tuple(b.decode().split(";")[:2])))
    seen = []
    for _ in range(4):
        w._step_bearing_state()
        seen.append(w._bearing_tab_label())
    assert seen == ["BRG 1", "BRG 2", "BOTH", "NONE"]      # cycle unchanged
    assert ("BRG2SRC", "4.0") in sent
    assert set(sent) == {("BRG1SRC", "0.0"), ("BRG2SRC", "4.0")}
    assert fix.db.get_item("BRG2SRC").value == 4.0


# --- never a CDI duplicate ---------------------------------------------------

@pytest.mark.parametrize("navsrc", [None, 0.0, 1.0, 2.0, 3.0, 4.0])
def test_adf_pointer_is_never_a_cdi_duplicate(fix, qtbot, navsrc):
    """HSIBRG1 drops a pointer whose source is the CDI's. An ADF has no course
    and no deviation, so whatever NAVSRC says -- even a 4 no gateway writes --
    the ADF pointer stays offered, and a NAVSRC change never turns it Off."""
    w = _mk(qtbot, fix, navsrc=2.0)
    _turn_on_adf(w)
    w.setNavsrc(navsrc)
    assert w._bearing_offered(2) is True
    assert w._bearing_selected(2) is True
    assert w._bearing_visible(2) is True
    assert any(2 in st[1] for st in w._bearing_states())


def test_adf_offered_even_if_the_cdi_index_named_it(fix, qtbot, monkeypatch):
    """The ADF exemption is its own rule, not a side effect of NAVSRC's
    range: with the CDI index forced to 4, the ADF pointer is still offered."""
    w = _mk(qtbot, fix)
    monkeypatch.setattr(w, "_cdi_src_index", lambda: 4)
    assert w._bearing_offered(2) is True


def test_cdi_source_index_never_names_the_adf(fix, qtbot):
    """BRGnSRC 4 has no NAVSRC twin: _cdi_src_index maps only the values
    NAVSRC can name."""
    w = _mk(qtbot, fix)
    for s, want in ((0.0, 0), (1.0, 1), (2.0, 2), (3.0, 3), (4.0, None)):
        w._navsrc = s
        assert w._cdi_src_index() == want


def test_a_vor_pointer_beside_the_adf_still_drops_as_a_duplicate(fix, qtbot):
    """The rule is unchanged for the VOR pointer: CDI to NAV1 drops pointer 1
    and leaves the ADF pointer on."""
    w = _mk(qtbot, fix)
    for _ in range(3):
        w._step_bearing_state()
    assert w._bearing_tab_label() == "BOTH"
    w.setNavsrc(0.0)
    assert w._bearing_tab_label() == "BRG 2"
    assert w._brgOn == {1: False, 2: True}


# --- every orientation -------------------------------------------------------

@pytest.mark.parametrize("orientation", ["heading_up", "north_up", "track_up"])
@pytest.mark.parametrize("head, brg", [(0.0, 200.0), (90.0, 45.0), (350.0, 10.0)])
def test_adf_needle_on_the_rose(fix, qtbot, orientation, head, brg):
    """Rose orientations: the ADF needle is drawn like a VOR one, at the
    magnetic bearing minus heading (MB - MH = RB, FAA-H-8083-15B ch. 9)."""
    w = _mk(qtbot, fix, orientation=orientation, brg=brg)
    _turn_on_adf(w)
    w._heading = head
    with mock.patch.object(w, "_draw_bearing_needle") as needle:
        w.paintEvent(QPaintEvent(w.rect()))
    assert [c.args[1] for c in needle.call_args_list] == [2]
    assert w._bearing_angle_deg(2) == pytest.approx((brg - head) % 360.0)


@pytest.mark.parametrize("brg, drawn", [(20.0, True), (180.0, False)])
def test_adf_needle_in_arc(fix, qtbot, brg, drawn):
    """Arc: the ADF needle draws inside the forward sector and is clipped
    behind it, with its readout, exactly as a VOR needle."""
    w = _mk(qtbot, fix, orientation="arc", brg=brg)
    _turn_on_adf(w)
    w._heading = 0.0
    with mock.patch.object(w, "_draw_arc_bearing_needle") as needle:
        w.paintEvent(QPaintEvent(w.rect()))
    assert [c.args[1] for c in needle.call_args_list] == [2]   # called; it clips
    assert w._arc_in_sector(w._brg[2]) is drawn
    assert (w._brg_label_rect[2] is not None) is drawn


# --- the readout -------------------------------------------------------------

@pytest.mark.parametrize("freq, text", [
    (338.0, "2 ADF 338"), (1592.5, "2 ADF 1592.5"), (190.0, "2 ADF 190"),
])
def test_adf_readout_carries_the_frequency(fix, qtbot, freq, text):
    w = _mk(qtbot, fix, freq=freq)
    _turn_on_adf(w)
    assert w._bearing_corner_label(2) == (text, False)


def test_adf_readout_with_no_frequency_shows_dashes(fix, qtbot):
    w = _mk(qtbot, fix)
    _turn_on_adf(w)
    fix.db.get_item("ADF1FREQ").fail = True
    assert w._bearing_corner_label(2) == ("2 ADF ---", False)
    w.adffreqdb = None                                    # key absent
    assert w._bearing_corner_label(2) == ("2 ADF ---", False)


@pytest.mark.parametrize("flag", ["_brgOld", "_brgBad", "_brgFail"])
def test_invalid_adf_bearing_hides_the_needle_and_keeps_the_readout(fix, qtbot, flag):
    """ADF1BRG bad (no station) or failed: the needle goes, and the readout
    keeps ADF and the frequency with the invalid X in amber, so the pilot
    sees the pointer is gone rather than an empty card."""
    w = _mk(qtbot, fix)
    _turn_on_adf(w)
    getattr(w, flag)[2] = True
    assert w._bearing_visible(2) is False
    assert w._bearing_corner_label(2) == ("2 ADF 338 X", True)
    with mock.patch.object(w, "_draw_bearing_needle") as needle:
        w.paintEvent(QPaintEvent(w.rect()))
    assert needle.call_count == 0
    assert w._brg_label_rect[2] is not None


def test_ant_mode_shows_ant_and_no_needle(fix, qtbot):
    """ANT has no bearing: "ANT" and the frequency, not flagged invalid (the
    pilot chose it), and no needle even if ADF1BRG were to read valid."""
    w = _mk(qtbot, fix, mode=1)
    _turn_on_adf(w)
    assert w._bearing_visible(2) is False
    assert w._bearing_corner_label(2) == ("2 ANT 338", False)
    with mock.patch.object(w, "_draw_bearing_needle") as needle:
        w.paintEvent(QPaintEvent(w.rect()))
    assert needle.call_count == 0
    assert w._brg_label_rect[2] is not None


@pytest.mark.parametrize("mode, label", [(1, "2 ANT 338"), (0, "2 ADF OFF")])
def test_ant_and_off_readouts_stay_in_arc_whatever_the_stale_bearing(fix, qtbot, mode, label):
    """In arc, a valid needle out of the sector takes its label with it; ANT
    and OFF have no needle, so their readout stays wherever ADF1BRG last
    pointed. AER-7024 found OFF vanishing here once it stopped being amber."""
    w = _mk(qtbot, fix, orientation="arc", mode=mode, brg=180.0)
    _turn_on_adf(w)
    w._brgFail[2] = True              # as the gateway sends it in ANT and OFF
    w._heading = 0.0
    assert w._bearing_corner_label(2) == (label, False)
    w.paintEvent(QPaintEvent(w.rect()))
    assert w._brg_label_rect[2] is not None


def test_off_mode_reads_adf_off(fix, qtbot, tmp_path):
    """Bill, 2026-12-01: OFF is the pilot's selection, not a fault, and a
    receiver that is off has no station to name. "2 ADF OFF" in cyan: no
    frequency, no X, no ident, and no needle. Amber with an X stays the
    no-station fault, so the two no longer look alike."""
    _with_position(fix)
    w = _mk(qtbot, fix, mode=0)
    w.navaid_db_path = _navaids(tmp_path, _ROWS)
    _turn_on_adf(w)
    w._brgFail[2] = True              # as the gateway sends it: ADF1RB fails in OFF
    assert w._bearing_visible(2) is False
    assert w._bearing_corner_label(2) == ("2 ADF OFF", False)
    assert w._bearing_ident(2) == ""
    painter = mock.MagicMock()
    painter.fontMetrics.return_value = w.fontMetrics()
    w._brg_label_rect = {1: None, 2: None}
    w._draw_bearing_corner_label(painter, 2, "2 ADF OFF", False)
    assert [c.args[-1] for c in painter.drawText.call_args_list] == ["2 ADF OFF"]
    assert painter.setPen.call_args_list[0].args[0].color() == QColor("#00ffff")
    # the same receiver, on and hearing nothing: still the amber fault
    fix.db.set_value("ADF1MODE", 2)
    w._brgFail[2] = False
    w._brgBad[2] = True
    assert w._bearing_corner_label(2) == ("2 ADF 338 X", True)


@pytest.mark.parametrize("mode", [2, 3])
def test_adf_and_bfo_modes_draw_the_needle(fix, qtbot, mode):
    w = _mk(qtbot, fix, mode=mode)
    _turn_on_adf(w)
    assert w._bearing_visible(2) is True


def test_adf_needle_and_readout_stay_cyan(fix, qtbot):
    """Source colour is the CDI's alone (HSI-COLOR-001): an ADF pointer is
    bearing_color like every other."""
    w = _mk(qtbot, fix)
    _turn_on_adf(w)
    assert w._bearing_color(2) == QColor("#00ffff")


def test_vor_pointer_label_is_unchanged(fix, qtbot):
    w = _mk(qtbot, fix)
    w._step_bearing_state()
    assert w._bearing_corner_label(1) == ("1 VOR1", False)


# --- the looked-up ident -----------------------------------------------------

def _navaids(tmp_path, rows):
    p = tmp_path / "navaids.sqlite"
    con = sqlite3.connect(str(p))
    con.execute("CREATE TABLE navaids (id TEXT, type TEXT, name TEXT, freq TEXT,"
                " elev_ft REAL, lat REAL, lon REAL, state TEXT, country TEXT)")
    con.executemany("INSERT INTO navaids VALUES (?,?,?,?,?,?,?,?,?)", rows)
    con.commit()
    con.close()
    return str(p)


# Aircraft near 40N 100W. Two NDBs on 338 kHz, one 30 NM away and one 10 NM;
# a VOR on a coincident number that is not an NDB; one 338 NDB 90 NM away.
_ROWS = [
    ("FAR", "NDB", "FAR", "338", 0, 40.5, -100.0, "NE", "US"),
    ("NEA", "NDB/DME", "NEAR", "338", 0, 40.0 + 10 / 60.0, -100.0, "NE", "US"),
    ("VOR", "VOR", "VOR", "338", 0, 40.0, -100.0, "NE", "US"),
    ("OUT", "NDB", "OUT", "338", 0, 38.5, -100.0, "KS", "US"),
    ("HLF", "NDB", "HALF", "1592.5", 0, 40.2, -100.0, "NE", "US"),
]


def test_lookup_is_the_nearest_ndb_on_the_frequency_in_range(tmp_path):
    lk = ndb_ident.NdbIdentLookup(_navaids(tmp_path, _ROWS))
    assert lk.ident(338.0, 40.0, -100.0) == "NEA"         # nearest of two, VOR ignored
    assert lk.ident(338.0, 41.0, -100.0) == "FAR"          # now FAR is nearer
    assert lk.ident(338.0, 37.0, -100.0) == ""             # OUT is 90 NM: beyond 75
    assert lk.ident(338.5, 40.0, -100.0) == ""             # half a step off: no match
    assert lk.ident(1592.5, 40.0, -100.0) == "HLF"
    assert lk.ident(1592.0, 40.0, -100.0) == ""


def test_lookup_range_is_the_hh_service_volume(tmp_path):
    """75 NM: AIM 1-1-2 TBL 1-1-2, class HH. Due south of a lone NDB, 74 NM
    finds it and 76 NM does not (1 NM per arc-minute of latitude)."""
    assert ndb_ident.NDB_SERVICE_NM == 75.0
    lk = ndb_ident.NdbIdentLookup(_navaids(tmp_path, [_ROWS[0]]))
    assert lk.ident(338.0, 40.5 - 74.0 / 60.0, -100.0) == "FAR"
    assert lk.ident(338.0, 40.5 - 76.0 / 60.0, -100.0) == ""


@pytest.mark.parametrize("path", ["", "/nonexistent/navaids.sqlite"])
def test_lookup_without_a_pack_never_raises(path):
    lk = ndb_ident.NdbIdentLookup(path)
    assert lk.ident(338.0, 40.0, -100.0) == ""
    assert lk.ready is False


def test_lookup_of_a_corrupt_pack_never_raises(tmp_path):
    p = tmp_path / "bad.sqlite"
    p.write_bytes(b"not a database")
    lk = ndb_ident.NdbIdentLookup(str(p))
    assert lk.ident(338.0, 40.0, -100.0) == ""


def _with_position(fix, lat=40.0, lon=-100.0):
    _define(fix, "LAT", lat, lo=-90.0, hi=90.0)
    _define(fix, "LONG", lon, lo=-180.0, hi=180.0)


def test_readout_shows_the_looked_up_ident_in_the_lighter_style(fix, qtbot, tmp_path):
    """Decision 3: the ident is drawn after the readout, the same hue at a
    lower alpha, with no verified mark, and the tap target covers both."""
    _with_position(fix)
    w = _mk(qtbot, fix)
    w.navaid_db_path = _navaids(tmp_path, _ROWS)
    _turn_on_adf(w)
    assert w._bearing_ident(2) == "NEA"
    assert w._bearing_corner_label(2) == ("2 ADF 338", False)   # no ident, no mark
    painter = mock.MagicMock()
    painter.fontMetrics.return_value = w.fontMetrics()
    w._brg_label_rect = {1: None, 2: None}
    w._draw_bearing_corner_label(painter, 2, "2 ADF 338", False)
    texts = [c.args[-1] for c in painter.drawText.call_args_list]
    assert texts == ["2 ADF 338", "NEA"]
    pens = [c.args[0].color() for c in painter.setPen.call_args_list]
    assert pens[0] == QColor("#00ffff") and pens[0].alpha() == 255
    assert pens[1].rgb() == QColor("#00ffff").rgb()
    # Dimmer than the readout, but not the dark teal of alpha 150 that Bill
    # found the hardest thing on the HSI to read (2026-12-01).
    assert 180 <= pens[1].alpha() <= 225
    fm = w.fontMetrics()
    x, _y, width, _h = w._brg_label_rect[2]
    assert width >= fm.horizontalAdvance("2 ADF 338 NEA")


def test_no_ident_without_a_position_or_a_frequency(fix, qtbot, tmp_path):
    _with_position(fix)
    w = _mk(qtbot, fix)
    w.navaid_db_path = _navaids(tmp_path, _ROWS)
    _turn_on_adf(w)
    fix.db.get_item("LAT").bad = True
    assert w._bearing_ident(2) == ""
    fix.db.get_item("LAT").bad = False
    fix.db.get_item("ADF1FREQ").fail = True
    assert w._bearing_ident(2) == ""
    fix.db.get_item("ADF1FREQ").fail = False
    assert w._bearing_ident(2) == "NEA"


def test_no_ident_on_a_vor_pointer(fix, qtbot, tmp_path):
    _with_position(fix)
    w = _mk(qtbot, fix)
    w.navaid_db_path = _navaids(tmp_path, _ROWS)
    w._step_bearing_state()                               # BRG 1 (VOR1)
    assert w._bearing_ident(1) == ""


def test_ident_lookup_is_cached_between_paints(fix, qtbot, tmp_path):
    _with_position(fix)
    w = _mk(qtbot, fix)
    w.navaid_db_path = _navaids(tmp_path, _ROWS)
    _turn_on_adf(w)
    w._bearing_ident(2)
    with mock.patch.object(w._ndb_lookup, "ident") as look:
        for _ in range(5):
            w.paintEvent(QPaintEvent(w.rect()))
    assert look.call_count == 0


def test_no_pack_configured_loads_no_lookup(fix, qtbot):
    """The lookup reads SQLite and is not core: an HSI with no navaid_db_path
    never resolves it, however its ADF pointer is used."""
    _with_position(fix)
    w = _mk(qtbot, fix)
    _turn_on_adf(w)
    with mock.patch.object(hsi.instrument_table, "lookup") as lookup:
        w.paintEvent(QPaintEvent(w.rect()))
        assert w._bearing_ident(2) == ""
    assert lookup.call_count == 0


def test_a_frequency_change_repaints_the_readout(fix, qtbot):
    w = _mk(qtbot, fix)
    _turn_on_adf(w)
    with mock.patch.object(w, "update") as upd:
        fix.db.set_value("ADF1FREQ", 412.0)
        fix.db.get_item("ADF1FREQ").fail = True
        fix.db.set_value("ADF1MODE", 1)
    assert upd.call_count >= 3
    fix.db.get_item("ADF1FREQ").fail = False
    assert w._bearing_corner_label(2) == ("2 ANT 412", False)


def test_construct_and_paint_never_raise_without_adf_keys(fix, qtbot):
    """A gateway without the ADF block: an adf1 pointer is still offered on
    BRGnSRC, its readout has dashes, and nothing raises."""
    _define(fix, "BRG2", 10.0)
    _define(fix, "BRG2SRC", 4.0, lo=0.0, hi=4.0)
    w = hsi.HSI(font_percent=0.05)
    qtbot.addWidget(w)
    w.bearing2_enabled = True
    w.bearing2_source = "adf1"
    w.resize(300, 300)
    w.show()
    qtbot.waitExposed(w)
    assert w.adffreqdb is None and w.adfmodedb is None
    w._step_bearing_state()
    w.paintEvent(QPaintEvent(w.rect()))
    assert w._bearing_src_label(2) == "2 ADF ---"
