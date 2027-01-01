#  Copyright (c) 2026 Bill Mallard
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.

"""The ``audio_panel`` instrument (AUD4, pyEfis #931): the audio panel on the
glass, a second control head beside the Tessera AUDIO page (fix-gateway
``config/tessera/audio.yaml``, AUD2), with the same keys and meanings.

It reads only the AUD0 key block, fix-gateway ``database/audio_panel.yaml``
(brief ``doc/audio_panel_keys.md``), for the seat it shows (``s``):

- ``AUDsMIC``, the receivers ``AUDsCOM1`` ... ``AUDsMKR``, ``AUDsISO``,
  ``AUDsALRT`` and ``AUDsAUX``: the lamps;
- ``AUDsVOL``, ``AUDsALRTV`` and ``AUDsAUXV``, and the aircraft's ``AUDSQL``:
  the levels;
- ``AUDMODE``, the aircraft's intercom mode, and ``AUDPATH``, the audio path.

It writes only ``AUDCMD``, ``"<seq> VERB args"`` with the brief's verbs
(section 3), sequenced by :func:`radio_tuning.command_line` as the radio
and autopilot widgets sequence ``COMCMDd`` and ``APCMD``.

**The panel asks, the audio plugin decides.** A lamp lights only from the
state key, never from a press, so a refused request changes no lamp. A
switch sends the absolute target it does not show (a dark lamp sends ``ON``,
a lit one ``OFF``), never a toggle, so two displays and a Tessera pressing
the same key at once agree. Levels are - and + keys that send a step
(``VOLSTEP``, ``ALRTSTEP``, ``SQLSTEP``, ``AUXSTEP``). Nothing is resent:
a step sent twice would step twice (the condition on the ``AUDCMD`` grant).

The keys, as the rail's (brief section 9, "AUD2 as built"):

- SEAT, the station shown, 1 to the last station the gateway defines
  (``AUDsMIC`` exists: the installation's ``h``, set by the configurator's
  intercom section, AUD3), and round. It writes nothing.
- MODE shows ``AUDMODE`` and steps ISO, CREW, ALL and round: a press asks
  for the mode after the one shown. It takes a press only at seats 1 and 2;
  at a passenger's seat it reads SET BY CREW.
- ISO and ALERTS. The crew's ALERTS are always on (I2): lit, ALWAYS ON, no
  press.
- MIC 1, MIC 2 (``MIC s 1`` or ``MIC s 2`` when dark, ``MIC s 0`` when lit);
  CREW ONLY, with no press, at a passenger's seat (I3).
- COM 1, COM 2, NAV 1, NAV 2, ADF, MKR and AUX.
- VOLUME, ALERT LEVEL, SQUELCH and AUX LEVEL, each with - and +. The alert
  level is in dB above the installed alert floor, the bottom of its range:
  it reads FLOOR there and FLOOR +n above it.
- AUDIO PATH (``AUDPATH``): ANALOG, UNKNOWN and NOT APPLIED (read PENDING,
  as on the rail) are amber cautions; NONE is grey; DIGITAL and SIM are
  white.

Data quality, per the IFLAG reference (``docs/instrument_flag_inventory.md``):
the state keys have no tol, and ``AUDPATH`` is written once a second with a
2 s tol, so it is the audio plugin's heartbeat. When ``AUDPATH`` is old, bad,
failed or missing, as when a key a control reads is, that control reads NO
DATA, greyed with a dashed outline, and takes no press; a level shows ``--``
and its - and + take no press. A level that is bad but fresh is amber and
still steps. AUDIO PATH itself reads NO DATA in amber. SEAT always works.
"""

import logging

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from pyavtools import fix
from pyefis.common import non_finite
from pyefis.instruments import helpers
from pyefis.instruments.gauges import radio_tuning
from pyefis.instruments.helpers import bugs

logger = logging.getLogger(__name__)

#: The one key written: the audio panel's command channel.
COMMAND = "AUDCMD"
#: The aircraft's keys.
MODE = "AUDMODE"
SQUELCH = "AUDSQL"
PATH = "AUDPATH"
AIRCRAFT_KEYS = (MODE, SQUELCH, PATH)
#: The per-station keys, by suffix: AUD{s}MIC and so on.
STATION_SUFFIXES = ("MIC", "COM1", "COM2", "NAV1", "NAV2", "ADF1", "MKR",
                    "ALRT", "ISO", "AUX", "VOL", "ALRTV", "AUXV")
#: The station count's probe, as the Tessera page's ``stations: AUD{s}MIC``.
STATION_PROBE = "MIC"
MAX_STATIONS = 8
CREW = (1, 2)

#: AUDMODE and the mode a press asks for from it: ISO, CREW, ALL and round.
MODE_NAMES = {1: "ISO", 2: "CREW", 3: "ALL"}
MODE_NEXT = {1: "CREW", 2: "ALL", 3: "ISO"}
#: AUDPATH, as the rail reads it: NOT APPLIED fits a key as PENDING.
PATH_NAMES = {0: "NONE", 1: "DIGITAL", 2: "ANALOG", 3: "SIM", 4: "UNKNOWN",
              5: "PENDING"}
PATH_CAUTIONS = (2, 4, 5)
PATH_NONE = 0

#: The words a key's caption says its state in, so it reads without colour.
ON = "ON"
OFF = "OFF"
ALWAYS_ON = "ALWAYS ON"
CREW_ONLY = "CREW ONLY"
NO_DATA = "NO DATA"
SET_BY_CREW = "SET BY CREW"
ROLES = {1: "PILOT", 2: "COPILOT"}
PASSENGER = "PASSENGER"

#: Key looks (:meth:`AudioPanel.look`).
LIT = "lit"
DARK = "dark"
FIXED = "fixed"        # lit, no press (the crew's ALERTS)
DISABLED = "disabled"  # no press, not lit (a passenger's MIC)
STALE = "stale"        # NO DATA

#: fit_to_mask masks: the widest key centre and the widest caption.
CENTRE_MASK = "FLOOR +20"
CAPTION_MASK = "SET BY CREW"

#: The grid: 6 columns, 5 rows. Each key is (id, row, column, span).
COLUMNS = 6
ROWS = 5
LAYOUT = (
    ("seat", 0, 0, 1), ("mode", 0, 1, 1), ("iso", 0, 2, 1),
    ("alerts", 0, 3, 1), ("path", 0, 4, 2),
    ("mic1", 1, 0, 1), ("com1", 1, 1, 1), ("mic2", 1, 2, 1),
    ("com2", 1, 3, 1), ("aux", 1, 4, 1),
    ("nav1", 2, 0, 1), ("nav2", 2, 1, 1), ("adf", 2, 2, 1), ("mkr", 2, 3, 1),
    ("vol", 3, 0, 1), ("vol-", 3, 1, 1), ("vol+", 3, 2, 1),
    ("alrtv", 3, 3, 1), ("alrtv-", 3, 4, 1), ("alrtv+", 3, 5, 1),
    ("sql", 4, 0, 1), ("sql-", 4, 1, 1), ("sql+", 4, 2, 1),
    ("auxv", 4, 3, 1), ("auxv-", 4, 4, 1), ("auxv+", 4, 5, 1),
)

#: The switch lamps: id -> (centre text, station suffix, verb for ON, OFF).
#: ``{s}`` is the seat shown.
LAMPS = {
    "iso": ("ISO", "ISO", "ISO {s} ON", "ISO {s} OFF"),
    "alerts": ("ALERTS", "ALRT", "LISTEN {s} ALRT ON", "LISTEN {s} ALRT OFF"),
    "com1": ("COM 1", "COM1", "LISTEN {s} COM1 ON", "LISTEN {s} COM1 OFF"),
    "com2": ("COM 2", "COM2", "LISTEN {s} COM2 ON", "LISTEN {s} COM2 OFF"),
    "nav1": ("NAV 1", "NAV1", "LISTEN {s} NAV1 ON", "LISTEN {s} NAV1 OFF"),
    "nav2": ("NAV 2", "NAV2", "LISTEN {s} NAV2 ON", "LISTEN {s} NAV2 OFF"),
    "adf": ("ADF", "ADF1", "LISTEN {s} ADF1 ON", "LISTEN {s} ADF1 OFF"),
    "mkr": ("MKR", "MKR", "LISTEN {s} MKR ON", "LISTEN {s} MKR OFF"),
    "aux": ("AUX", "AUX", "AUX {s} ON", "AUX {s} OFF"),
}
#: The mic select keys: id -> (centre text, the AUDsMIC value it lights at).
MICS = {"mic1": ("MIC 1", 1), "mic2": ("MIC 2", 2)}
#: The level readouts: id -> (caption, key: a station suffix, or the
#: aircraft's AUDSQL, and the step verb's form).
LEVELS = {
    "vol": ("VOLUME", "VOL", "VOLSTEP {s} {d:+d}", 2),
    "alrtv": ("ALERT LEVEL", "ALRTV", "ALRTSTEP {s} {d:+d}", 2),
    "sql": ("SQUELCH", None, "SQLSTEP {d:+d}", 1),
    "auxv": ("AUX LEVEL", "AUXV", "AUXSTEP {s} {d:+d}", 2),
}


def level_text(level, value):
    """A level as the panel shows it: dB for the volumes, the step for the
    squelch, and the alert level above the floor, the bottom of its range."""
    v = int(round(float(value)))
    if level == "sql":
        return "%d" % v
    if level == "alrtv":
        return "FLOOR" if v <= 0 else "FLOOR +%d" % v
    return "%d dB" % v


class AudioPanel(QWidget):
    #: The instrument type, in log lines.
    TYPE = "audio_panel"

    def __init__(self, parent=None, font_family="DejaVu Sans Condensed",
                 font_percent=None):
        super().__init__(parent)
        self.font_family = font_family
        self.font_percent = font_percent
        # Panel options (InstrumentSpec Props in screenbuilder_factory).
        self._station = 1
        self.text_color = "#ffffff"
        self.label_color = "#aaaaaa"
        self.lamp_color = "#00ff00"
        self.mode_color = "#4d8dff"
        self.caution_color = "#ffaa00"
        self.key_color = "#101418"
        self.line_color = "#ffffff"
        self.bg_color = "#000000"

        self._fonts = {}
        self._aircraft = {}
        for key in AIRCRAFT_KEYS:
            b = bugs.BugBinding(key, self)
            b.changed.connect(self.update)
            self._aircraft[key] = b
        self._bindings = {}
        self._bound_station = None
        self._bind()

    # --- options ---------------------------------------------------------

    @property
    def station(self):
        """The seat shown: the ``station`` option, held to the stations the
        gateway defines."""
        count = self.station_count()
        if count < 1:
            return 1
        return min(max(1, self._station), count)

    @station.setter
    def station(self, value):
        try:
            value = int(value)
        except (TypeError, ValueError):
            logger.warning("%s: station %r is not a number, using 1",
                           self.TYPE, value)
            value = 1
        self._station = max(1, min(MAX_STATIONS, value))
        self._bind()

    def _font_scale(self):
        try:
            return float(self.font_percent) if self.font_percent else 1.0
        except (TypeError, ValueError):
            return 1.0

    # --- FIX plumbing ----------------------------------------------------

    def station_count(self):
        """The installation's headset stations: 1 up to the last ``s`` for
        which the gateway defines ``AUDsMIC`` (it expands the per-station
        keys to ``h``). 0 when it defines none."""
        count = 0
        for s in range(1, MAX_STATIONS + 1):
            try:
                fix.db.get_item("AUD%d%s" % (s, STATION_PROBE))
            except KeyError:
                break
            count = s
        return count

    @staticmethod
    def key(station, suffix):
        return "AUD%d%s" % (station, suffix)

    def _bind(self):
        """Bind the seat shown's keys, when the seat changed."""
        s = self.station
        if s == self._bound_station:
            return
        for b in self._bindings.values():
            b.unbind()
            b.deleteLater()
        self._bindings = {}
        for suffix in STATION_SUFFIXES:
            b = bugs.BugBinding(self.key(s, suffix), self,
                                warn=self.station_count() > 0)
            b.changed.connect(self.update)
            self._bindings[suffix] = b
        self._bound_station = s
        self.update()

    def _station_item(self, suffix):
        self._bind()
        return self._bindings[suffix].item

    @staticmethod
    def _fresh(item):
        return (item is not None and not item.fail and not item.old
                and not item.bad)

    def healthy(self):
        """``AUDPATH`` is fresh: the audio plugin is running. With it old,
        bad, failed or missing, every control reads NO DATA, as on the
        rail."""
        return self._fresh(self._aircraft[PATH].item)

    def is_crew(self):
        return self.station in CREW

    # --- what each key shows ---------------------------------------------

    def look(self, kid):
        """The key's look: LIT, DARK, FIXED, DISABLED or STALE."""
        if kid in MICS:
            if not self.is_crew():
                return DISABLED
            item = self._station_item("MIC")
            if not (self.healthy() and self._fresh(item)):
                return STALE
            try:
                lit = int(item.value) == MICS[kid][1]
            except (TypeError, ValueError):
                return STALE
            return LIT if lit else DARK
        if kid == "alerts" and self.is_crew():
            return FIXED if self.healthy() else STALE
        item = self._station_item(LAMPS[kid][1])
        if not (self.healthy() and self._fresh(item)):
            return STALE
        return LIT if item.value else DARK

    def caption(self, kid):
        """A lamp's state in words."""
        return {LIT: ON, DARK: OFF, FIXED: ALWAYS_ON, DISABLED: CREW_ONLY,
                STALE: NO_DATA}[self.look(kid)]

    def mode_name(self):
        """``AUDMODE``'s name, or None when it is not usable."""
        item = self._aircraft[MODE].item
        if not (self.healthy() and self._fresh(item)):
            return None
        try:
            return MODE_NAMES.get(int(item.value))
        except (TypeError, ValueError):
            return None

    def path_look(self):
        """``(text, colour)`` for AUDIO PATH."""
        item = self._aircraft[PATH].item
        if not self._fresh(item):
            return NO_DATA, QColor(self.caution_color)
        try:
            code = int(item.value)
        except (TypeError, ValueError):
            return NO_DATA, QColor(self.caution_color)
        text = PATH_NAMES.get(code, NO_DATA)
        if code in PATH_CAUTIONS or code not in PATH_NAMES:
            return text, QColor(self.caution_color)
        if code == PATH_NONE:
            return text, QColor(self.label_color)
        return text, QColor(self.text_color)

    def _level_item(self, level):
        suffix = LEVELS[level][1]
        if suffix is None:
            return self._aircraft[SQUELCH].item
        return self._station_item(suffix)

    def level_usable(self, level):
        """The level has a value to show and to step: fresh or bad, and the
        audio plugin running."""
        item = self._level_item(level)
        return (self.healthy() and item is not None and not item.fail
                and not item.old and not non_finite(item.value))

    def level_look(self, level):
        """``(text, colour)`` for a level readout: ``--`` greyed when not
        usable, amber when bad."""
        if not self.level_usable(level):
            return "--", QColor(self.label_color)
        item = self._level_item(level)
        try:
            text = level_text(level, item.value)
        except (TypeError, ValueError):
            return "--", QColor(self.label_color)
        return text, QColor(self.caution_color if item.bad
                            else self.text_color)

    # --- requests --------------------------------------------------------

    def verb(self, kid):
        """The request a press on key ``kid`` makes, from the state shown,
        or None when the key takes no press."""
        s = self.station
        if kid in LAMPS or kid in MICS:
            look = self.look(kid)
            if look not in (LIT, DARK):
                return None
            if kid in MICS:
                return "MIC %d %d" % (s, MICS[kid][1] if look == DARK else 0)
            on, off = LAMPS[kid][2], LAMPS[kid][3]
            return (on if look == DARK else off).format(s=s)
        if kid == "mode":
            if not self.is_crew():
                return None
            item = self._aircraft[MODE].item
            if self.mode_name() is None:
                return None
            return "MODE %s" % MODE_NEXT[int(item.value)]
        if kid[:-1] in LEVELS and kid[-1] in "+-":
            level = kid[:-1]
            if not self.level_usable(level):
                return None
            step = LEVELS[level][3] * (1 if kid[-1] == "+" else -1)
            return LEVELS[level][2].format(s=s, d=step)
        return None

    def send(self, verb):
        """Write ``"<seq> VERB"`` to ``AUDCMD`` once. Returns True when it
        was written."""
        try:
            item = fix.db.get_item(COMMAND)
        except KeyError:
            logger.warning("%s: %r dropped, the gateway has no %s",
                           self.TYPE, verb, COMMAND)
            return False
        item.bad = False
        item.fail = False
        item.value = radio_tuning.command_line(item.value, verb)
        item.output_value()
        return True

    def next_station(self):
        """SEAT: the next station, 1 to the installation's last and round."""
        count = self.station_count()
        s = self.station
        self._station = 1 if count < 1 or s >= count else s + 1
        self._bind()

    def press(self, kid):
        """A press on key ``kid``. Returns the request written, or None."""
        if kid == "seat":
            self.next_station()
            return None
        verb = self.verb(kid)
        if verb is None or not self.send(verb):
            return None
        return verb

    # --- geometry --------------------------------------------------------

    def _pad(self):
        return max(2.0, min(float(self.width()), float(self.height())) * 0.015)

    def key_rect(self, kid):
        """The key's cell, in widget pixels."""
        for k, row, col, span in LAYOUT:
            if k == kid:
                return self._cell(row, col, span)
        raise KeyError(kid)

    def _cell(self, row, col, span):
        pad = self._pad()
        cw = (self.width() - pad * (COLUMNS + 1)) / COLUMNS
        ch = (self.height() - pad * (ROWS + 1)) / ROWS
        return QRectF(pad + col * (cw + pad), pad + row * (ch + pad),
                      cw * span + pad * (span - 1), ch)

    def key_at(self, pos):
        for kid, row, col, span in LAYOUT:
            if self._cell(row, col, span).contains(pos):
                return kid
        return None

    @staticmethod
    def _parts(r):
        """A key's centre and caption rects."""
        centre = QRectF(r.left(), r.top() + r.height() * 0.08, r.width(),
                        r.height() * 0.52)
        caption = QRectF(r.left(), centre.bottom(), r.width(),
                         r.height() * 0.32)
        return centre, caption

    def resizeEvent(self, event):
        self._fonts = {}
        super().resizeEvent(event)

    def _font(self, role):
        """The panel's two fonts, fitted to one key: every key is one
        size, so every centre and every caption is one size."""
        pt = self._fonts.get(role)
        if pt is None:
            centre, caption = self._parts(self._cell(0, 0, 1))
            r = centre if role == "centre" else caption
            mask = CENTRE_MASK if role == "centre" else CAPTION_MASK
            pt = helpers.fit_to_mask(max(1.0, r.width() * 0.88),
                                     max(1.0, r.height() * 0.8),
                                     mask, self.font_family)
            self._fonts[role] = pt
        f = QFont(self.font_family)
        f.setPointSizeF(max(1.0, pt * self._font_scale()))
        f.setBold(role == "centre")
        return f

    # --- painting --------------------------------------------------------

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(self.bg_color))
        for kid, row, col, span in LAYOUT:
            r = self._cell(row, col, span)
            if kid == "seat":
                s = self.station
                self._paint_key(p, r, "SEAT %d" % s,
                                ROLES.get(s, PASSENGER), DARK)
            elif kid == "mode":
                self._paint_mode(p, r)
            elif kid == "path":
                text, color = self.path_look()
                self._paint_text(p, r, text, color, "AUDIO PATH")
            elif kid in LAMPS or kid in MICS:
                text = LAMPS[kid][0] if kid in LAMPS else MICS[kid][0]
                self._paint_key(p, r, text, self.caption(kid), self.look(kid))
            elif kid in LEVELS:
                text, color = self.level_look(kid)
                self._paint_text(p, r, text, color, LEVELS[kid][0])
            else:
                level = kid[:-1]
                self._paint_key(p, r, kid[-1], "",
                                DARK if self.level_usable(level) else STALE)
        p.end()

    def _face(self, p, r, border, dashed=False, fill=None):
        lw = max(1.0, r.height() * 0.03)
        radius = min(r.width(), r.height()) * 0.12
        pen = QPen(border, lw)
        if dashed:
            pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(fill if fill is not None else QColor(self.key_color))
        p.drawRoundedRect(r.adjusted(lw / 2, lw / 2, -lw / 2, -lw / 2),
                          radius, radius)

    def _paint_key(self, p, r, text, caption, look):
        """A key: its face, the centre text and the caption under it."""
        if look in (LIT, FIXED):
            lamp = QColor(self.lamp_color)
            self._face(p, r, lamp, fill=lamp)
            ink = cap = QColor(self.bg_color)
        elif look == DARK:
            self._face(p, r, QColor(self.line_color))
            ink, cap = QColor(self.text_color), QColor(self.label_color)
        else:   # DISABLED, STALE
            self._face(p, r, QColor(self.label_color), dashed=look == STALE)
            ink = cap = QColor(self.label_color)
        self._paint_text(p, r, text, ink, caption, cap)

    def _paint_mode(self, p, r):
        crew = self.is_crew()
        name = self.mode_name()
        if name is None:
            self._face(p, r, QColor(self.label_color), dashed=True)
            self._paint_text(p, r, "MODE", QColor(self.label_color), NO_DATA)
            return
        self._face(p, r, QColor(self.line_color if crew else self.label_color))
        self._paint_text(p, r, name, QColor(self.mode_color),
                         "MODE" if crew else SET_BY_CREW)

    def _paint_text(self, p, r, text, color, caption, caption_color=None):
        centre, cap = self._parts(r)
        if not caption:
            # A - or + key: no caption, so the sign sits at the key's middle.
            centre = QRectF(r.left(), r.center().y() - centre.height() / 2,
                            r.width(), centre.height())
        p.setFont(self._font("centre"))
        p.setPen(color)
        p.drawText(centre, Qt.AlignmentFlag.AlignCenter, text)
        if caption:
            p.setFont(self._font("caption"))
            p.setPen(caption_color if caption_color is not None
                     else QColor(self.label_color))
            p.drawText(cap, Qt.AlignmentFlag.AlignCenter, caption)

    # --- touch -----------------------------------------------------------

    def mousePressEvent(self, event):
        kid = self.key_at(event.position())
        if kid is None:
            super().mousePressEvent(event)
            return
        self.press(kid)
        event.accept()
