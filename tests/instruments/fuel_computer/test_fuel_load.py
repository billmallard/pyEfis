#  SPDX-License-Identifier: GPL-2.0-or-later
"""FUELC4 (pyEfis#814): the fuel-load control writes one FUELCMD line per
SEND, in the gateway's grammar, and shows the gateway's answer; it reads the
four fuel command keys only and computes no fuel figure."""

import pathlib
import re

import pytest
from PyQt6.QtWidgets import QWidget

import pyefis.instruments.fuel_computer as fc

SRC = pathlib.Path(fc.__file__)


def _define(fix, keys=("FUELCMD", "FUELCMDACK", "FUELMSG", "FUELSTAT")):
    types = {"FUELCMD": ("str", None, None), "FUELMSG": ("str", None, None),
             "FUELCMDACK": ("int", -2147483647, 2147483647),
             "FUELSTAT": ("int", 0, 7)}
    for key in keys:
        dtype, lo, hi = types[key]
        fix.db.define_item(key, key, dtype, lo, hi, "", 0, "")
        item = fix.db.get_item(key)
        item.bad = item.fail = item.old = False
    if "FUELCMD" in keys:
        fix.db.set_value("FUELCMD", "")
    _sent(fix).reset_mock()


def _sent(fix):
    return fix.db.clientthread.sendqueue.put


def _writes(fix):
    """FUELCMD values sent to the gateway."""
    out = []
    for c in _sent(fix).call_args_list:
        line = c.args[0].decode()
        if line.startswith("FUELCMD;"):
            out.append(line.split(";")[1])
    return out


def _answer(fix, ack, msg):
    """The gateway's answer, in its order: FUELMSG first, then the ack."""
    fix.db.get_item("FUELMSG").value = msg
    fix.db.get_item("FUELCMDACK").value = ack


@pytest.fixture
def cmd(fix, qtbot):
    _define(fix)
    return fc.FuelCommand(ack_timeout_s=0.2)


# --- the line ------------------------------------------------------------

@pytest.mark.parametrize("verb,gal,start,line", [
    ("FULL", None, False, "14 FULL"),
    ("FULL", None, True, "14 FULL @START"),
    ("TABS", None, True, "14 TABS @START"),
    ("SET", "30", True, "14 SET 30 @START"),
    ("SET", "30.5", False, "14 SET 30.5"),
    # The gateway refuses @START on these (PARSE): never sent.
    ("ADD", "15", True, "14 ADD 15"),
    ("TANKS", None, True, "14 TANKS"),
    ("SAME", None, True, "14 SAME"),
])
def test_command_text(verb, gal, start, line):
    assert fc.command_text(14, verb, gal, start) == line


@pytest.mark.parametrize("entry,ok", [
    ("30", True), ("0", True), ("30.5", True), ("", False), (".", False),
    ("nan", False), ("inf", False)])
def test_gallons_ok_is_syntax_only(entry, ok):
    assert fc.gallons_ok(entry) is ok


@pytest.mark.parametrize("stat,usable,words", [
    (0, True, "NO LOAD SET"),
    (1, True, "LOAD SET"),
    (3, True, "RESTORED: CONFIRM"),
    (5, True, "FLOW GAP"),
    (7, True, "RESTORED: CONFIRM, FLOW GAP"),
    (1, False, "NO FUEL COMPUTER"),
    (None, True, "NO FUEL COMPUTER"),
])
def test_status_words(stat, usable, words):
    assert fc.status_words(stat, usable) == words


# --- the write -----------------------------------------------------------

def test_send_writes_one_line_past_the_highest_seq(fix, cmd):
    fix.db.get_item("FUELCMD").value = "7 FULL"
    fix.db.get_item("FUELCMDACK").value = -9      # another head's refusal
    _sent(fix).reset_mock()
    assert cmd.send("SET", "30", at_start=True) == 10
    assert _writes(fix) == ["10 SET 30 @START"]
    assert cmd.state == fc.SENT
    assert cmd.result() == "SENT SET 30 @START"


def test_an_output_item_still_sends_once(fix, cmd):
    """With FUELCMD configured as an output, setting the value sends it; a
    second output_value() would be a second command (ADD applied twice)."""
    fix.db.get_item("FUELCMD").output = True
    assert cmd.send("ADD", "15") == 1
    assert _writes(fix) == ["1 ADD 15"]


def test_nothing_is_sent_while_a_line_waits(fix, cmd):
    cmd.send("FULL")
    assert cmd.send("SAME") is None
    assert _writes(fix) == ["1 FULL"]


@pytest.mark.parametrize("verb,gal", [("SET", ""), ("ADD", "."), ("BURN", None)])
def test_a_line_the_gateway_cannot_parse_is_not_sent(fix, cmd, verb, gal):
    assert cmd.send(verb, gal) is None
    assert _writes(fix) == []


# --- the answer ----------------------------------------------------------

def test_accepted_shows_fuelmsg(fix, cmd):
    seq = cmd.send("FULL", at_start=True)
    _answer(fix, seq, "FULL 48.0 @START")
    assert cmd.state == fc.ACCEPTED
    assert cmd.result() == "DONE FULL 48.0 @START"


def test_refused_shows_the_reason(fix, cmd):
    seq = cmd.send("SET", "30", at_start=True)
    _answer(fix, -seq, "BURN > LOAD")
    assert cmd.state == fc.REFUSED
    assert cmd.result() == "REFUSED BURN > LOAD"


def test_another_seq_is_not_this_lines_answer(fix, cmd):
    seq = cmd.send("FULL")
    _answer(fix, seq + 5, "TABS 30.0")
    assert cmd.state == fc.SENT


def test_no_answer_is_no_reply_never_accepted(fix, cmd, qtbot):
    cmd.send("FULL")
    qtbot.waitUntil(lambda: cmd.state == fc.NO_REPLY, timeout=2000)
    assert cmd.result() == "NO REPLY FULL"
    # A late answer still lands, and the panel can send again.
    _answer(fix, 1, "FULL 48.0")
    assert cmd.state == fc.ACCEPTED
    assert cmd.send("SAME") == 2


def test_a_second_refusal_of_the_same_value_is_seen(fix, cmd):
    """The ack is read on every write, not only on a change."""
    seq = cmd.send("SAME")
    _answer(fix, -seq, "NO LOAD")
    fix.db.get_item("FUELCMDACK").value = 0
    seq2 = cmd.send("SAME")
    _answer(fix, -seq2, "NO LOAD")
    assert cmd.state == fc.REFUSED and cmd.seq == seq2


def test_status_follows_fuelstat_and_its_flags(fix, cmd):
    stat = fix.db.get_item("FUELSTAT")
    stat.value = 3
    assert cmd.status() == "RESTORED: CONFIRM"
    stat.old = True
    assert cmd.status() == "NO FUEL COMPUTER"


def test_a_gateway_without_the_keys_never_raises(fix, qtbot):
    _define(fix, keys=("FUELSTAT",))
    tile = fc.FuelLoad()
    qtbot.addWidget(tile)
    assert not tile.command.available()
    assert tile.press() is None
    assert tile.command.send("FULL") is None
    assert tile.command.status() == "NO FUEL COMPUTER"
    tile.resize(150, 60)
    tile.show()
    qtbot.waitExposed(tile)
    tile.repaint()


# --- the panel -----------------------------------------------------------

@pytest.fixture
def panel(fix, qtbot):
    _define(fix)
    host = QWidget()
    qtbot.addWidget(host)
    host.resize(1280, 720)
    tile = fc.FuelLoad(host)
    tile.setGeometry(1000, 660, 150, 60)
    host.show()
    qtbot.waitExposed(host)
    assert tile.press() == "panel"
    p = tile.panel
    assert p.parentWidget() is host
    # Yield, not return: pytest-qt holds widgets weakly, and a host that
    # goes out of scope here is deleted under the test.
    yield p
    del host


def _press(panel, kind, value=None):
    for k, v, rect in panel.regions():
        if k == kind and (value is None or v == value):
            return panel.press_at(rect.center().x(), rect.center().y())
    raise AssertionError((kind, value))


def test_panel_set_30_as_of_start(fix, panel):
    assert panel.at_start            # start_default
    _press(panel, "verb", "SET")
    assert not panel.can_send()      # no gallons yet
    _press(panel, "send")
    assert _writes(fix) == []
    for k in ("3", "0", ".", "5", ".", "0"):   # the second '.' is ignored
        _press(panel, "key", k)
    assert panel.entry == "30.50"
    assert panel.preview() == "SET 30.50 @START"
    _press(panel, "send")
    assert _writes(fix) == ["1 SET 30.50 @START"]


def test_panel_start_off_and_verbs_without_it(fix, panel):
    _press(panel, "verb", "FULL")
    _press(panel, "start")
    assert not panel.at_start
    _press(panel, "send")
    _answer(fix, 1, "FULL 48.0")
    _press(panel, "start")
    _press(panel, "verb", "TANKS")
    assert panel.preview() == "TANKS"
    _press(panel, "start")           # does nothing on TANKS
    assert panel.at_start
    _press(panel, "send")
    assert _writes(fix) == ["1 FULL", "2 TANKS"]


def test_panel_keypad_only_for_gallon_verbs(fix, panel):
    _press(panel, "verb", "FULL")
    _press(panel, "key", "5")
    assert panel.entry == ""
    _press(panel, "verb", "ADD")
    for _ in range(fc.ENTRY_MAX + 2):
        _press(panel, "key", "9")
    assert panel.entry == "9" * fc.ENTRY_MAX
    _press(panel, "key", "DEL")
    assert panel.entry == "9" * (fc.ENTRY_MAX - 1)
    _press(panel, "verb", "SET")      # a new verb starts a new entry
    assert panel.entry == ""


def test_panel_close_and_reopen_is_one_panel(fix, panel, qtbot):
    host = panel.parentWidget()
    tile = host.findChildren(fc.FuelLoad)[0]
    assert fc.FuelLoadPanel.open_over(tile) is panel
    _press(panel, "close")
    qtbot.waitUntil(lambda: getattr(host, "_fuel_load_panel", 1) is None)


def test_panel_paints_every_state(fix, panel, qtbot):
    for verb in fc.VERBS:
        _press(panel, "verb", verb)
        panel.repaint()
    _press(panel, "verb", "SET")
    _press(panel, "key", "1")
    _press(panel, "send")
    panel.repaint()
    _answer(fix, -1, "RANGE")
    panel.repaint()


# --- reads the keys only (roadmap section 9 governing rule) -------------

def test_the_module_reads_the_four_command_keys_only():
    """No fuel figure is read, so none can be re-derived: the readouts are
    numeric_display gauges on the gateway's own keys."""
    keys = set(re.findall(r'(?:get_item|BugBinding)\("(\w+)"', SRC.read_text()))
    assert keys == {"FUELCMD", "FUELCMDACK", "FUELMSG", "FUELSTAT"}
