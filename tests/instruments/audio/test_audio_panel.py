#  SPDX-License-Identifier: GPL-2.0-or-later
"""The ``audio_panel`` instrument (AUD4, pyEfis #931).

It reads only the AUD0 key block (fix-gateway ``database/audio_panel.yaml``)
for the seat it shows, and writes only ``AUDCMD``, ``"<seq> VERB args"``
with the brief's absolute verbs and steps (``doc/audio_panel_keys.md``
section 3).  Every lamp is the audio plugin's state, never the press.  The
keys and their meanings are the Tessera AUDIO page's
(``config/tessera/audio.yaml``).
"""

from unittest import mock

import pytest
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QImage

from pyefis.instruments.audio import (ALWAYS_ON, AudioPanel, CREW_ONLY, DARK,
                                      DISABLED, FIXED, LAYOUT, LIT, NO_DATA,
                                      OFF, ON, STALE, level_text)
from pyefis.screens import screenbuilder_factory as factory

# The AUD0 block as fix-gateway declares it: key: (dtype, min, max, tol).
STATION = {
    "MIC": ("int", 0, 2, 0), "COM1": ("bool", None, None, 0),
    "COM2": ("bool", None, None, 0), "NAV1": ("bool", None, None, 0),
    "NAV2": ("bool", None, None, 0), "ADF1": ("bool", None, None, 0),
    "MKR": ("bool", None, None, 0), "ALRT": ("bool", None, None, 0),
    "ISO": ("bool", None, None, 0), "GRP": ("int", 0, 2, 0),
    "VOL": ("int", -40, 0, 0), "ALRTV": ("int", 0, 20, 0),
    "AUX": ("bool", None, None, 0), "AUXV": ("int", -40, 0, 0),
}
AIRCRAFT = {
    "AUDCMD": ("str", None, None, 0), "AUDMODE": ("int", 1, 3, 0),
    "AUDSQL": ("int", 0, 10, 0), "AUDSEQ": ("int", 0, 2147483647, 0),
    "AUDACK": ("int", 0, 2147483647, 0), "AUDPATH": ("int", 0, 5, 2000),
}
# First boot (brief section 6.1), mode ALL, the sim bench's path.
FIRST_BOOT = {"MIC": 1, "COM1": True, "COM2": False, "NAV1": False,
              "NAV2": False, "ADF1": False, "MKR": True, "ALRT": True,
              "ISO": False, "GRP": 1, "VOL": -12, "ALRTV": 10, "AUX": False,
              "AUXV": -12}
PASSENGER = dict(FIRST_BOOT, MIC=0, MKR=False, ALRT=False)


def _set(fix, key, value):
    item = fix.db.get_item(key)
    item.value = value
    item.bad = item.fail = item.old = False


def _define_block(fix, stations=4, skip=()):
    for key, (dtype, lo, hi, tol) in AIRCRAFT.items():
        if key in skip:
            continue
        fix.db.define_item(key, key, dtype, lo, hi, "", tol * 25 if tol else 0, "")
    for s in range(1, stations + 1):
        for suffix, (dtype, lo, hi, tol) in STATION.items():
            key = "AUD%d%s" % (s, suffix)
            fix.db.define_item(key, key, dtype, lo, hi, "", 0, "")
            _set(fix, key, (FIRST_BOOT if s <= 2 else PASSENGER)[suffix])
    if "AUDCMD" not in skip:
        _set(fix, "AUDCMD", "")
    _set(fix, "AUDMODE", 3)
    _set(fix, "AUDSQL", 3)
    _set(fix, "AUDPATH", 3)


@pytest.fixture
def bus(fix, monkeypatch):
    _define_block(fix)
    monkeypatch.setattr(fix.db, "queue_out", mock.Mock())
    return fix


def _panel(qtbot, station=1, w=480, h=300):
    panel = AudioPanel()
    panel.station = station
    panel.resize(w, h)
    qtbot.addWidget(panel)
    return panel


def _sent(fix):
    """Every AUDCMD line sent to the gateway, in order."""
    return [c.args[0].decode().split(";")[1]
            for c in fix.db.queue_out.call_args_list
            if c.args[0].decode().startswith("AUDCMD;")]


def _sent_keys(fix):
    return {c.args[0].decode().split(";")[0]
            for c in fix.db.queue_out.call_args_list}


def _click(qtbot, panel, kid):
    qtbot.mouseClick(panel, Qt.MouseButton.LeftButton,
                     pos=panel.key_rect(kid).center().toPoint())


# --- every control sends the right AUDCMD line for the state shown ----------

# key, the seat, the state key's value at that seat, the verb that press sends.
SWITCHES = [
    ("iso", 1, ("ISO", False), "ISO 1 ON"),
    ("iso", 3, ("ISO", True), "ISO 3 OFF"),
    ("com1", 1, ("COM1", True), "LISTEN 1 COM1 OFF"),
    ("com1", 4, ("COM1", False), "LISTEN 4 COM1 ON"),
    ("com2", 2, ("COM2", False), "LISTEN 2 COM2 ON"),
    ("nav1", 1, ("NAV1", False), "LISTEN 1 NAV1 ON"),
    ("nav2", 2, ("NAV2", True), "LISTEN 2 NAV2 OFF"),
    ("adf", 1, ("ADF1", False), "LISTEN 1 ADF1 ON"),
    ("mkr", 1, ("MKR", True), "LISTEN 1 MKR OFF"),
    ("aux", 3, ("AUX", False), "AUX 3 ON"),
    ("aux", 1, ("AUX", True), "AUX 1 OFF"),
    ("alerts", 3, ("ALRT", False), "LISTEN 3 ALRT ON"),
    ("alerts", 4, ("ALRT", True), "LISTEN 4 ALRT OFF"),
    ("mic1", 2, ("MIC", 2), "MIC 2 1"),
    ("mic1", 1, ("MIC", 1), "MIC 1 0"),
    ("mic2", 1, ("MIC", 1), "MIC 1 2"),
    ("mic2", 2, ("MIC", 2), "MIC 2 0"),
    ("mic2", 1, ("MIC", 0), "MIC 1 2"),
]


@pytest.mark.parametrize("kid,seat,state,verb", SWITCHES)
def test_a_switch_sends_the_target_it_does_not_show(bus, qtbot, kid, seat,
                                                    state, verb):
    panel = _panel(qtbot, seat)
    _set(bus, "AUD%d%s" % (seat, state[0]), state[1])
    shown = panel.look(kid)
    _click(qtbot, panel, kid)
    assert _sent(bus) == ["1 " + verb]
    # A dark lamp sends ON (or a mic select), a lit one OFF (or MIC s 0).
    assert (verb.endswith((" OFF", " 0")) == (shown == LIT))
    assert _sent_keys(bus) == {"AUDCMD"}


@pytest.mark.parametrize("mode,verb", [(1, "MODE CREW"), (2, "MODE ALL"),
                                       (3, "MODE ISO")])
@pytest.mark.parametrize("seat", [1, 2])
def test_mode_steps_from_the_mode_shown_at_a_crew_seat(bus, qtbot, mode, verb,
                                                       seat):
    panel = _panel(qtbot, seat)
    _set(bus, "AUDMODE", mode)
    _click(qtbot, panel, "mode")
    assert _sent(bus) == ["1 " + verb]


def test_mode_takes_no_press_at_a_passenger_seat(bus, qtbot):
    panel = _panel(qtbot, 3)
    assert panel.verb("mode") is None
    _click(qtbot, panel, "mode")
    assert _sent(bus) == []


@pytest.mark.parametrize("kid,seat,verb", [
    ("vol-", 1, "VOLSTEP 1 -2"), ("vol+", 3, "VOLSTEP 3 +2"),
    ("alrtv-", 2, "ALRTSTEP 2 -2"), ("alrtv+", 1, "ALRTSTEP 1 +2"),
    ("sql-", 1, "SQLSTEP -1"), ("sql+", 4, "SQLSTEP +1"),
    ("auxv-", 4, "AUXSTEP 4 -2"), ("auxv+", 2, "AUXSTEP 2 +2"),
])
def test_a_level_key_sends_one_step(bus, qtbot, kid, seat, verb):
    panel = _panel(qtbot, seat)
    _click(qtbot, panel, kid)
    assert _sent(bus) == ["1 " + verb]


def test_every_press_is_sequenced_past_the_command_on_the_bus(bus, qtbot):
    """A writer takes seq one past the last AUDCMD on the bus, so a line the
    Tessera wrote in between moves this panel's next seq too."""
    panel = _panel(qtbot)
    _click(qtbot, panel, "nav1")
    _set(bus, "AUDCMD", "41 LISTEN 3 COM1 ON")     # the Tessera's press
    _click(qtbot, panel, "vol+")
    assert _sent(bus) == ["1 LISTEN 1 NAV1 ON", "42 VOLSTEP 1 +2"]


def test_a_press_lights_nothing(bus, qtbot):
    """The panel asks, the audio plugin decides: a lamp follows the state
    key, so a press with no answer leaves it dark."""
    panel = _panel(qtbot)
    assert panel.look("nav1") == DARK
    _click(qtbot, panel, "nav1")
    assert panel.look("nav1") == DARK
    _set(bus, "AUD1NAV1", True)                      # the plugin's answer
    assert panel.look("nav1") == LIT


def test_nothing_is_resent(bus, qtbot):
    """One press, one write: no step goes out twice (the AUDCMD grant)."""
    panel = _panel(qtbot)
    _click(qtbot, panel, "vol+")
    qtbot.wait(50)
    panel.repaint()
    assert _sent(bus) == ["1 VOLSTEP 1 +2"]


def test_two_heads_showing_a_dark_lamp_both_send_on(bus, qtbot):
    """Absolute targets: two displays that both show NAV 1 dark both ask for
    it on, and the result is on, where a toggle would end off."""
    a, b = _panel(qtbot), _panel(qtbot)
    _click(qtbot, a, "nav1")
    _click(qtbot, b, "nav1")
    assert [line.split(" ", 1)[1] for line in _sent(bus)] == [
        "LISTEN 1 NAV1 ON", "LISTEN 1 NAV1 ON"]


def test_the_crews_alerts_are_fixed_on(bus, qtbot):
    for seat in (1, 2):
        panel = _panel(qtbot, seat)
        assert panel.look("alerts") == FIXED
        assert panel.caption("alerts") == ALWAYS_ON
        _click(qtbot, panel, "alerts")
    assert _sent(bus) == []


def test_a_passenger_has_no_mic_select(bus, qtbot):
    panel = _panel(qtbot, 3)
    for kid in ("mic1", "mic2"):
        assert panel.look(kid) == DISABLED
        assert panel.caption(kid) == CREW_ONLY
        _click(qtbot, panel, kid)
    assert _sent(bus) == []


def test_lamp_captions_say_the_state_in_words(bus, qtbot):
    panel = _panel(qtbot)
    assert panel.caption("com1") == ON
    assert panel.caption("com2") == OFF
    assert panel.caption("mic1") == ON
    assert panel.caption("mic2") == OFF


def test_without_audcmd_a_press_writes_nothing(fix, qtbot, monkeypatch, caplog):
    _define_block(fix, skip=("AUDCMD",))
    monkeypatch.setattr(fix.db, "queue_out", mock.Mock())
    panel = _panel(qtbot)
    assert panel.press("nav1") is None
    assert fix.db.queue_out.call_count == 0
    assert "the gateway has no AUDCMD" in caplog.text


# --- the station count -----------------------------------------------------

@pytest.mark.parametrize("stations", [1, 2, 4, 8])
def test_seat_steps_through_the_installed_stations_only(fix, qtbot,
                                                        monkeypatch, stations):
    _define_block(fix, stations)
    monkeypatch.setattr(fix.db, "queue_out", mock.Mock())
    panel = _panel(qtbot)
    assert panel.station_count() == stations
    seen = [panel.station]
    for _ in range(stations + 1):
        _click(qtbot, panel, "seat")
        seen.append(panel.station)
    assert seen == list(range(1, stations + 1)) + [1, 2 if stations > 1 else 1]
    assert fix.db.queue_out.call_count == 0          # SEAT writes nothing


def test_a_station_option_past_the_installation_shows_the_last(fix, qtbot,
                                                               monkeypatch):
    _define_block(fix, 2)
    monkeypatch.setattr(fix.db, "queue_out", mock.Mock())
    panel = _panel(qtbot, 6)
    assert panel.station == 2
    _click(qtbot, panel, "iso")
    assert _sent(fix) == ["1 ISO 2 ON"]


def test_a_press_names_the_seat_shown(bus, qtbot):
    panel = _panel(qtbot)
    _click(qtbot, panel, "seat")
    _click(qtbot, panel, "seat")
    _click(qtbot, panel, "aux")
    assert _sent(bus) == ["1 AUX 3 ON"]


# --- flag handling -------------------------------------------------------

LAMP_KEYS = ("iso", "com1", "com2", "nav1", "nav2", "adf", "mkr", "aux",
             "mic1", "mic2")
LEVEL_KEYS = ("vol", "alrtv", "sql", "auxv")


@pytest.mark.parametrize("flag", ["old", "bad", "fail"])
def test_a_flagged_state_key_greys_its_control_and_takes_no_press(
        bus, qtbot, flag):
    panel = _panel(qtbot)
    setattr(bus.db.get_item("AUD1NAV1"), flag, True)
    assert panel.look("nav1") == STALE
    assert panel.caption("nav1") == NO_DATA
    _click(qtbot, panel, "nav1")
    assert _sent(bus) == []
    assert panel.look("nav2") == DARK                # only that control


@pytest.mark.parametrize("flag", ["old", "fail"])
def test_a_flagged_level_shows_dashes_and_its_keys_take_no_press(
        bus, qtbot, flag):
    panel = _panel(qtbot)
    setattr(bus.db.get_item("AUD1VOL"), flag, True)
    text, color = panel.level_look("vol")
    assert text == "--"
    assert color == QColor(panel.label_color)
    _click(qtbot, panel, "vol+")
    _click(qtbot, panel, "vol-")
    assert _sent(bus) == []
    assert panel.level_look("alrtv")[0] == "FLOOR +10"


def test_a_bad_level_is_amber_and_still_steps(bus, qtbot):
    panel = _panel(qtbot)
    bus.db.get_item("AUDSQL").bad = True
    text, color = panel.level_look("sql")
    assert (text, color) == ("3", QColor(panel.caution_color))
    _click(qtbot, panel, "sql+")
    assert _sent(bus) == ["1 SQLSTEP +1"]


@pytest.mark.parametrize("flag", ["old", "bad", "fail"])
def test_mode_flagged_reads_no_data_and_takes_no_press(bus, qtbot, flag):
    panel = _panel(qtbot)
    setattr(bus.db.get_item("AUDMODE"), flag, True)
    assert panel.mode_name() is None
    _click(qtbot, panel, "mode")
    assert _sent(bus) == []


@pytest.mark.parametrize("flag", ["old", "bad", "fail"])
def test_the_audio_plugin_stopped_greys_every_control(bus, qtbot, flag):
    """AUDPATH is the audio plugin's heartbeat (tol 2 s, written at 1 Hz);
    the state keys have no tol. With it old, every lamp, the mode and the
    levels read NO DATA and take no press, as on the rail. SEAT works."""
    panel = _panel(qtbot)
    setattr(bus.db.get_item("AUDPATH"), flag, True)
    for kid in LAMP_KEYS + ("alerts",):
        assert panel.look(kid) == STALE, kid
    assert panel.mode_name() is None
    for level in LEVEL_KEYS:
        assert panel.level_look(level)[0] == "--"
    for kid, *_ in LAYOUT:
        if kid != "seat":
            _click(qtbot, panel, kid)
    assert _sent(bus) == []
    _click(qtbot, panel, "seat")
    assert panel.station == 2
    assert panel.path_look() == (NO_DATA, QColor(panel.caution_color))


def test_a_gateway_without_the_block_builds_and_shows_no_data(fix, qtbot,
                                                              monkeypatch):
    """Construct-never-raises: no AUD0 keys at all (no intercom section)."""
    monkeypatch.setattr(fix.db, "queue_out", mock.Mock())
    panel = _panel(qtbot)
    assert panel.station_count() == 0
    assert panel.station == 1
    for kid in LAMP_KEYS:
        assert panel.look(kid) in (STALE, DISABLED)
    panel.grab()
    for kid, *_ in LAYOUT:
        panel.press(kid)
    assert fix.db.queue_out.call_count == 0


# --- AUDPATH annunciation --------------------------------------------------

@pytest.mark.parametrize("code,text,role", [
    (0, "NONE", "label_color"), (1, "DIGITAL", "text_color"),
    (2, "ANALOG", "caution_color"), (3, "SIM", "text_color"),
    (4, "UNKNOWN", "caution_color"), (5, "PENDING", "caution_color"),
])
def test_audio_path_annunciation(bus, qtbot, code, text, role):
    panel = _panel(qtbot)
    _set(bus, "AUDPATH", code)
    assert panel.path_look() == (text, QColor(getattr(panel, role)))
    # NONE, DIGITAL and SIM are the plugin running: the controls work.
    assert panel.look("nav1") == DARK


# --- what is drawn ---------------------------------------------------------

def test_level_text():
    assert level_text("vol", -12) == "-12 dB"
    assert level_text("auxv", 0) == "0 dB"
    assert level_text("sql", 3) == "3"
    assert level_text("alrtv", 0) == "FLOOR"     # the bottom of its range
    assert level_text("alrtv", 20) == "FLOOR +20"


def test_paints_at_every_state_without_error(bus, qtbot):
    panel = _panel(qtbot)
    img = panel.grab().toImage()
    assert img.width() == 480
    bus.db.get_item("AUDPATH").old = True
    panel.grab()
    panel.station = 3
    panel.grab()


def _pixel(panel, kid, image):
    r = panel.key_rect(kid)
    # Just inside the face's left edge, mid-height: the key's fill.
    return QColor(image.pixel(int(r.left() + r.width() * 0.06),
                              int(r.center().y())))


def test_a_lit_lamp_is_filled_and_a_dark_one_is_not(bus, qtbot):
    panel = _panel(qtbot)
    panel.show()
    qtbot.waitExposed(panel)
    image = panel.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)
    assert _pixel(panel, "com1", image) == QColor(panel.lamp_color)
    assert _pixel(panel, "com2", image) == QColor(panel.key_color)


def test_the_builder_applies_the_station_option(bus, qtbot):
    spec = factory.REGISTRY["audio_panel"]
    panel = spec.builder(None, {"options": {}})
    qtbot.addWidget(panel)
    panel.station = "2"
    assert panel.station == 2
    panel.station = "x"
    assert panel.station == 1
