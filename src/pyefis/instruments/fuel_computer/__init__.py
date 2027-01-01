#  SPDX-License-Identifier: GPL-2.0-or-later
"""The fuel-load control (FUELC4, pyEfis#814, CAP-304).

fix-gateway's ``fuel`` plugin (FUELC3) integrates the fuel flow into fuel
used, and subtracts it from a fuel load the pilot sets (brief
``doc/fuel_computer.md``, fix-gateway, D2). This module is how the pilot sets
it: a tile on an EMS page and, behind a touch, a panel that writes one
``FUELCMD`` line, ``"<seq> VERB [gal] [@START]"``, and shows the gateway's
answer.

* The verbs are the gateway's: ``FULL``, ``TABS``, ``SET <gal>``,
  ``ADD <gal>``, ``TANKS`` and ``SAME``. ``@START`` ("as of engine start")
  rides on ``FULL``, ``TABS`` and ``SET`` only; the panel never sends it on
  another verb, because the gateway refuses the whole line (``PARSE``).
* The answer is ``FUELCMDACK``: ``seq`` accepted, ``-seq`` refused, with the
  reason or the note in ``FUELMSG``, which the gateway writes first. A line
  that draws no answer within ``ACK_TIMEOUT_S`` shows as no reply, never as
  accepted: netfix coalesces, so a line can be lost (brief section 2).
* One line at a time: the panel sends nothing while a line waits for its
  answer, so this panel never loses its own line to the coalescing.
* ``FUELSTAT``'s bits are shown as words, and nothing else is read. The
  bounds (capacity, the burn since start), the run state and the fuel
  arithmetic are the gateway's; the display computes no fuel figure (section
  9 of the roadmap, "Governing rule"). The readouts themselves are plain
  ``numeric_display`` gauges bound to ``FUELUSED``, ``FUELREM`` and ``ENDUR``.

How ``RESTORED`` and ``GAP`` look, and whether anything is annunciated, is
FUELC-ALRT's (brief section 8). Here they are words in the ordinary text
colour.

Like every FIX consumer here, construction never raises: a gateway without
the fuel keys leaves the tile showing ``NO FUEL COMPUTER`` and the panel
sending nothing.
"""

import logging
import math
import time

from PyQt6.QtCore import QEvent, QObject, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter
from PyQt6 import sip
from PyQt6.QtWidgets import QWidget

import pyavtools.fix as fix

from pyefis.instruments import tile as tiles
from pyefis.instruments.helpers import font_scale
from pyefis.instruments.helpers.bugs import BugBinding

log = logging.getLogger(__name__)

VERBS = ("FULL", "TABS", "SET", "ADD", "TANKS", "SAME")
#: The verbs that take a gallon figure.
WITH_GALLONS = ("SET", "ADD")
#: The verbs the gateway takes ``@START`` on (brief section 3).
AT_START = ("FULL", "TABS", "SET")
START_MODIFIER = "@START"

#: FUELSTAT bits (fix-gateway doc/fuel_keys.md).
STAT_SET = 0x01
STAT_RESTORED = 0x02
STAT_GAP = 0x04

#: Seconds a line waits for FUELCMDACK before it shows as no reply. The
#: panel's write, netfix's 0.2 s send cycle each way and the leader's
#: command handling are well under a second; three keeps a slow link from
#: reading as a loss while a lost line still shows promptly.
ACK_TIMEOUT_S = 3.0
#: The panel closes after this long without a touch, as the CAS list does.
IDLE_TIMEOUT_S = 30.0
#: Characters the gallon entry takes: "999.9".
ENTRY_MAX = 5
SEQ_MAX = 2147483647

# Where the last line stands.
IDLE = "idle"            # nothing sent since start-up
SENT = "sent"            # written; waiting for FUELCMDACK
ACCEPTED = "accepted"    # FUELCMDACK == seq
REFUSED = "refused"      # FUELCMDACK == -seq
NO_REPLY = "no_reply"    # nothing within ACK_TIMEOUT_S


def command_text(seq, verb, gallons=None, at_start=False):
    """The ``FUELCMD`` line. ``gallons`` is the entry as typed (a string) and
    goes out unchanged; ``@START`` is added only where the gateway takes it."""
    parts = [str(seq), verb]
    if verb in WITH_GALLONS:
        parts.append(str(gallons))
    if at_start and verb in AT_START:
        parts.append(START_MODIFIER)
    return " ".join(parts)


def gallons_ok(entry):
    """Is the typed entry a number the line can carry? Syntax only: whether
    the figure is in range is the gateway's answer, not the panel's."""
    try:
        value = float(entry)
    except (TypeError, ValueError):
        return False
    return math.isfinite(value)


def status_words(stat, usable=True):
    """``FUELSTAT`` as the words the tile and the panel show."""
    if not usable or stat is None:
        return "NO FUEL COMPUTER"
    stat = int(stat)
    if not stat & STAT_SET:
        return "NO LOAD SET"
    words = []
    if stat & STAT_RESTORED:
        words.append("RESTORED: CONFIRM")
    if stat & STAT_GAP:
        words.append("FLOW GAP")
    return ", ".join(words) if words else "LOAD SET"


def _seq_of(line):
    try:
        return abs(int(str(line or "").split()[0]))
    except (ValueError, IndexError):
        return 0


class FuelCommand(QObject):
    """The ``FUELCMD`` channel: the one write per line, and the answer.
    ``changed`` fires whenever anything the tile or panel shows moves."""

    changed = pyqtSignal()

    def __init__(self, ack_timeout_s=ACK_TIMEOUT_S, parent=None):
        super().__init__(parent)
        self.state = IDLE
        self.seq = None
        self.line = ""           # the last line sent
        self.message = ""        # FUELMSG with the answer
        self._last_seq = 0
        self.cmd = self.ack = self.msg = self.stat = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(int(ack_timeout_s * 1000))
        self.timer.timeout.connect(self._no_reply)
        try:
            self.cmd = fix.db.get_item("FUELCMD")
            self.ack = fix.db.get_item("FUELCMDACK")
            self.msg = fix.db.get_item("FUELMSG")
        except Exception:
            log.warning("fuel load: the gateway does not define the fuel "
                        "computer keys (FUELCMD, FUELCMDACK, FUELMSG, "
                        "FUELSTAT); the fuel-load control is unavailable")
            self.cmd = self.ack = self.msg = self.stat = None
            return
        # Every write, not every change: a second refusal of the same line
        # repeats the same ack value.
        self.ack.valueWrite[int].connect(self._on_ack)
        self.msg.valueWrite[str].connect(self._on_msg)
        # FUELSTAT's value and flags through the shared one-key helper.
        self._stat = BugBinding("FUELSTAT", parent=self, warn=False)
        self._stat.changed.connect(self.changed.emit)
        self._stat.qualityChanged.connect(self.changed.emit)
        self.stat = self._stat.item

    # --- what the tile and the panel show ---
    def available(self):
        return self.cmd is not None

    def stat_usable(self):
        s = self.stat
        return s is not None and not (s.old or s.bad or s.fail)

    def status(self):
        return status_words(self.stat.value if self.stat is not None else None,
                            self.stat_usable())

    def result(self):
        """The last line's outcome as one line of text, or ``""``."""
        shown = self.line.split(" ", 1)[1] if " " in self.line else self.line
        if self.state == SENT:
            return "SENT %s" % shown
        if self.state == ACCEPTED:
            return "DONE %s" % (self.message or shown)
        if self.state == REFUSED:
            return "REFUSED %s" % (self.message or shown)
        if self.state == NO_REPLY:
            return "NO REPLY %s" % shown
        return ""

    def busy(self):
        return self.state == SENT

    # --- the write ---
    def _next_seq(self):
        """One past the highest seq seen on the bus or sent from here, so a
        second head and this one never reuse a seq (the FPLCMD rule)."""
        seen = _seq_of(self.cmd.value)
        try:
            seen = max(seen, abs(int(self.ack.value or 0)))
        except (TypeError, ValueError):
            pass
        nxt = max(seen, self._last_seq) + 1
        return nxt if nxt <= SEQ_MAX else 1

    def send(self, verb, gallons=None, at_start=False):
        """Write one line. Returns the seq, or None when nothing was sent
        (no channel, a line still waiting, an unknown verb or an entry that
        is not a number)."""
        if not self.available() or self.busy() or verb not in VERBS:
            return None
        if verb in WITH_GALLONS and not gallons_ok(gallons):
            return None
        seq = self._next_seq()
        text = command_text(seq, verb, gallons, at_start)
        item = fix.db.get_item("FUELCMD")
        item.value = text
        if not item.output:
            # An item configured as an output has already sent the change;
            # a second send would be a second command (ADD twice).
            item.output_value()
        self._last_seq = seq
        self.seq, self.line, self.message = seq, text, ""
        self.state = SENT
        self.timer.start()
        log.info("fuel load: sent %r", text)
        self.changed.emit()
        return seq

    # --- the gateway's answer ---
    def _on_ack(self, value):
        if self.seq is None or self.state not in (SENT, NO_REPLY):
            return
        if abs(int(value)) != self.seq:
            return
        self.timer.stop()
        self.state = ACCEPTED if value > 0 else REFUSED
        self.message = str(self.msg.value or "") if self.msg is not None else ""
        log.info("fuel load: %r %s: %s", self.line, self.state, self.message)
        self.changed.emit()

    def _on_msg(self, value):
        # FUELMSG is written before the ack; a later rewrite while this
        # answer is shown (the leader changed hands) keeps the text current.
        if self.state in (ACCEPTED, REFUSED):
            self.message = str(value or "")
            self.changed.emit()

    def _no_reply(self):
        if self.state == SENT:
            self.state = NO_REPLY
            log.warning("fuel load: no FUELCMDACK for %r in %.1f s",
                        self.line, self.timer.interval() / 1000)
            self.changed.emit()


class _Painted(QWidget):
    """Shared paint helpers: buttons drawn as the shared lamp tile."""

    def __init__(self, parent=None, font_family="DejaVu Sans Condensed",
                 font_percent=None):
        super().__init__(parent)
        self.font_family = font_family
        self.font_percent = font_percent
        self.background_color = QColor("#000000")
        self.text_color = QColor(tiles.DEFAULT_COLORS[tiles.ADVISORY])

    def _text(self, p, rect, text, px, align=Qt.AlignmentFlag.AlignLeft
              | Qt.AlignmentFlag.AlignVCenter, color=None):
        p.setFont(tiles.font(self.font_family, px))
        p.setPen(color or self.text_color)
        p.drawText(rect, align, text)


class FuelLoad(_Painted):
    """``fuel_load``: the tile on the EMS page. It shows ``FUEL LOAD``, the
    load's status and the last line's answer; a touch opens the panel."""

    def __init__(self, parent=None, font_family="DejaVu Sans Condensed",
                 font_percent=None, command=None, clock=time.monotonic):
        super().__init__(parent, font_family, font_percent)
        self.clock = clock
        #: The ``@START`` toggle's state each time the panel opens.
        self.start_default = True
        self.command = command if command is not None else FuelCommand(parent=self)
        self.command.changed.connect(self.update)
        self.panel = None

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.fillRect(r, self.background_color)
        pad = max(1.0, r.height() * 0.04)
        box = r.adjusted(pad, pad, -pad, -pad)
        avail = self.command.available()
        head = QRectF(box.x(), box.y(), box.width(), box.height() * 0.45)
        tile = tiles.Tile("FUEL LOAD", tiles.ADVISORY if avail else tiles.OFF)
        px = tiles.fit_px(p.device(), self.font_family, ["FUEL LOAD"],
                          head.width() * 0.8, head.height() * 0.8,
                          head.height() * 0.7 * font_scale(self.font_percent))
        tiles.paint_tile(p, head, tile, family=self.font_family, px=px,
                         border_px=max(1.0, head.height() * 0.06))
        lines = [self.command.status(), self.command.result()]
        lines = [ln for ln in lines if ln]
        rest = QRectF(box.x(), head.bottom(), box.width(),
                      box.bottom() - head.bottom())
        if lines:
            h = rest.height() / 2.0
            lpx = tiles.fit_px(p.device(), self.font_family, lines,
                               rest.width(), h * 0.9, h * 0.8)
            for i, text in enumerate(lines):
                self._text(p, QRectF(rest.x(), rest.y() + i * h, rest.width(), h),
                           text, lpx, Qt.AlignmentFlag.AlignCenter)
        p.end()

    def press(self):
        if not self.command.available():
            return None
        self.panel = FuelLoadPanel.open_over(self)
        return "panel"

    def mousePressEvent(self, event):
        if self.press() is not None:
            event.accept()
            return
        super().mousePressEvent(event)


class FuelLoadPanel(_Painted):
    """The panel, opened over the whole display by a touch on the tile.

    Pick a verb, type the gallons for SET and ADD, choose AS OF START where
    the verb takes it, and SEND: one ``FUELCMD`` line. The answer shows on
    the bottom line. CLOSE, or ``IDLE_TIMEOUT_S`` without a touch, closes it.
    """

    KEYS = ("7", "8", "9", "4", "5", "6", "1", "2", "3", ".", "0", "DEL")

    def __init__(self, parent=None, font_family="DejaVu Sans Condensed",
                 font_percent=None, command=None, start_default=True):
        super().__init__(parent, font_family, font_percent)
        self.command = command if command is not None else FuelCommand(parent=self)
        self.command.changed.connect(self.update)
        self.verb = None
        self.entry = ""
        self.at_start = bool(start_default)
        self._close = QTimer(self)
        self._close.setSingleShot(True)
        self._close.setInterval(int(IDLE_TIMEOUT_S * 1000))
        self._close.timeout.connect(self.close)
        if parent is not None:
            parent.installEventFilter(self)

    @classmethod
    def open_over(cls, tile):
        top = tile.window()
        existing = getattr(top, "_fuel_load_panel", None)
        if existing is not None and not sip.isdeleted(existing):
            existing.raise_()
            existing._close.start()
            return existing
        panel = cls(top, font_family=tile.font_family,
                    font_percent=tile.font_percent, command=tile.command,
                    start_default=tile.start_default)
        panel.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        # Forgotten in closeEvent, never from `destroyed` (see CASList).
        top._fuel_load_panel = panel
        panel.fit_to_parent()
        panel.show()
        panel.raise_()
        panel._close.start()
        return panel

    def eventFilter(self, obj, event):
        if obj is self.parentWidget() and event.type() == QEvent.Type.Resize:
            self.fit_to_parent()
        return False

    def fit_to_parent(self):
        p = self.parentWidget()
        if p is None:
            return
        w, h = p.size().width(), p.size().height()
        lw, lh = int(w * 0.6), int(h * 0.85)
        self.setGeometry(int((w - lw) / 2), int((h - lh) / 2), lw, lh)

    def closeEvent(self, event):
        top = self.parentWidget()
        if top is not None and getattr(top, "_fuel_load_panel", None) is self:
            top._fuel_load_panel = None
        super().closeEvent(event)

    # --- what the panel offers ---
    def start_applies(self):
        return self.verb in AT_START

    def can_send(self):
        if self.verb is None or self.command.busy() or not self.command.available():
            return False
        return self.verb not in WITH_GALLONS or gallons_ok(self.entry)

    def preview(self):
        """The line SEND writes, without its seq."""
        if self.verb is None:
            return "PICK A COMMAND"
        gal = (self.entry or "___") if self.verb in WITH_GALLONS else None
        return command_text(0, self.verb, gal, self.at_start).split(" ", 1)[1]

    # --- the panel's touches ---
    def pick(self, verb):
        if verb not in VERBS:
            return
        if verb != self.verb:
            self.entry = ""
        self.verb = verb
        self.update()

    def key(self, label):
        if self.verb not in WITH_GALLONS:
            return
        if label == "DEL":
            self.entry = self.entry[:-1]
        elif label == "." and "." in self.entry:
            return
        elif len(self.entry) < ENTRY_MAX:
            self.entry += label
        self.update()

    def toggle_start(self):
        if self.start_applies():
            self.at_start = not self.at_start
            self.update()

    def send(self):
        if not self.can_send():
            return None
        gal = self.entry if self.verb in WITH_GALLONS else None
        seq = self.command.send(self.verb, gal, self.at_start)
        self.update()
        return seq

    # --- geometry: one place both paint and touch read ---
    def regions(self):
        """``[(kind, value, QRectF)]`` for every touch target, plus the
        header, entry and answer lines (kind ``label``)."""
        r = QRectF(self.rect())
        pad = max(2.0, r.height() * 0.015)
        rows = 9.0
        rh = (r.height() - 2 * pad) / rows
        x0, w = r.x() + pad, r.width() - 2 * pad
        out = [("label", "header", QRectF(x0, pad, w, rh))]
        bw = w / len(VERBS)
        for i, verb in enumerate(VERBS):
            out.append(("verb", verb, QRectF(x0 + i * bw, pad + rh, bw, rh)))
        y = pad + 2 * rh
        out.append(("start", None, QRectF(x0, y, w * 0.5, rh)))
        out.append(("label", "entry", QRectF(x0 + w * 0.5, y, w * 0.5, rh)))
        y += rh
        kw = w * 0.6 / 3.0
        for i, label in enumerate(self.KEYS):
            out.append(("key", label, QRectF(x0 + (i % 3) * kw,
                                             y + (i // 3) * rh, kw, rh)))
        side = QRectF(x0 + w * 0.6, y, w * 0.4, rh * 4)
        out.append(("send", None, QRectF(side.x(), side.y(), side.width(),
                                         side.height() * 0.5)))
        out.append(("close", None, QRectF(side.x(), side.y() + side.height() * 0.5,
                                          side.width(), side.height() * 0.5)))
        y += 4 * rh
        out.append(("label", "preview", QRectF(x0, y, w, rh)))
        out.append(("label", "result", QRectF(x0, y + rh, w, rh)))
        return out

    def _button(self, kind, value):
        """The tile a touch target is drawn as."""
        if kind == "verb":
            if value == self.verb:
                return tiles.Tile(value, tiles.INFO, boxed=True)
            return tiles.Tile(value, tiles.ADVISORY)
        if kind == "key":
            return tiles.Tile(value, tiles.ADVISORY if self.verb in WITH_GALLONS
                              else tiles.OFF)
        if kind == "start":
            text = "AS OF START: %s" % ("ON" if self.at_start else "OFF")
            if not self.start_applies():
                return tiles.Tile(text, tiles.OFF)
            return tiles.Tile(text, tiles.INFO if self.at_start else tiles.ADVISORY,
                              boxed=self.at_start)
        if kind == "send":
            return tiles.Tile("SEND", tiles.ADVISORY if self.can_send() else tiles.OFF)
        if kind == "close":
            return tiles.Tile("CLOSE", tiles.ADVISORY)
        return None

    def _label(self, value):
        if value == "header":
            return "FUEL LOAD   %s" % self.command.status()
        if value == "entry":
            if self.verb in WITH_GALLONS:
                return "GAL  %s" % (self.entry or "___")
            return ""
        if value == "preview":
            return "SENDS  %s" % self.preview()
        if value == "result":
            return self.command.result()
        return ""

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        bg = QColor(self.background_color)
        bg.setAlphaF(0.92)
        p.fillRect(r, bg)
        p.setPen(QColor(tiles.DEFAULT_COLORS[tiles.ADVISORY]))
        p.drawRect(r.adjusted(0.5, 0.5, -0.5, -0.5))
        regions = self.regions()
        rh = regions[0][2].height()
        buttons = [(k, v, rect) for k, v, rect in regions if k != "label"]
        inset = max(1.0, rh * 0.06)
        # One size for every button, set by the widest caption in its box.
        start = next(rect for k, _, rect in regions if k == "start")
        verb = next(rect for k, _, rect in regions if k == "verb")
        px = min(tiles.fit_px(p.device(), self.font_family, ["AS OF START: OFF"],
                              start.width() * 0.85, rh * 0.6,
                              rh * 0.5 * font_scale(self.font_percent)),
                 tiles.fit_px(p.device(), self.font_family, ["TANKS"],
                              verb.width() * 0.8, rh * 0.6,
                              rh * 0.5 * font_scale(self.font_percent)))
        for kind, value, rect in buttons:
            tiles.paint_tile(p, rect.adjusted(inset, inset, -inset, -inset),
                             self._button(kind, value), family=self.font_family,
                             px=px, border_px=max(1.0, rh * 0.04))
        labels = [(v, rect) for k, v, rect in regions if k == "label"]
        texts = [self._label(v) for v, _ in labels]
        lpx = tiles.fit_px(p.device(), self.font_family, [t for t in texts if t],
                           labels[-1][1].width() * 0.98, rh * 0.8, px)
        for (value, rect), text in zip(labels, texts):
            if text:
                self._text(p, rect.adjusted(inset * 2, 0, 0, 0), text, lpx)
        p.end()

    def press_at(self, x, y):
        """Act on a touch at (x, y). Returns what it hit, or None."""
        self._close.start()
        for kind, value, rect in self.regions():
            if kind == "label" or not rect.contains(x, y):
                continue
            if kind == "verb":
                self.pick(value)
            elif kind == "key":
                self.key(value)
            elif kind == "start":
                self.toggle_start()
            elif kind == "send":
                self.send()
            elif kind == "close":
                self.close()
            return kind
        return None

    def mousePressEvent(self, event):
        pos = event.position()
        self.press_at(pos.x(), pos.y())
        event.accept()
