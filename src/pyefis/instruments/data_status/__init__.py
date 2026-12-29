#  Copyright (c) 2026 MakerPlane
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
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 59 Temple Place - Suite 330, Boston, MA 02111-1307, USA.

"""Data Status instrument.

Reads the navigation-data status JSON written by the ``pyefis-data`` updater
(Phase F of makerplane-data) and presents a boot-time Data Status screen:
per-pack currency with a subtle amber/white/healthy colour, a Continue
button (always available — the EFIS informs, it never restricts), and an
Update button that runs the updater over-the-air (USB sticks are picked up
automatically by the updater's udev hook; this screen reflects them on its
next refresh).

The status file is read defensively: a missing or malformed file yields a
quiet "unavailable" state and never raises — the screen must never be the
thing that stops the aircraft from booting.
"""

import json
import logging
import os
import posixpath
from pathlib import Path

from PyQt6.QtCore import Qt, QEvent, QTimer, QRectF, QProcess, qRound
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter
from pyefis import kiosk
from pyefis.instruments.helpers import font_scale
from PyQt6.QtWidgets import (QWidget, QPushButton, QCheckBox, QScrollArea,
                             QVBoxLayout, QHBoxLayout, QLabel)

log = logging.getLogger(__name__)

# Fixed, well-known path the updater writes (mirrors pyefis_data.config).
DEFAULT_STATUS_PATH = "~/.makerplane/pyefis/status.json"

# The updater's own config, and the data root it installs under when that
# names no ``root:`` (mirrors pyefis_data.config). status.json does not carry
# the root, so the page reads it from here.
DEFAULT_DATA_CONFIG_PATH = "~/.makerplane/pyefis/data.yaml"
DEFAULT_DATA_ROOT = "~/makerplane-data"

#: Per pack kind, the path under the data root a builder enters in the panel
#: editor to use it (DATAPATH1). The layout is the updater's (makerplane-data
#: ``packtools.packmeta.KIND_RECORDS``, installed by ``pyefis_data.core``):
#: one file under ``<kind>/current/``; terrain's merged ``terrain/tiles``
#: tree; and for the kinds installed per pack id (``<kind>/<pack id>/
#: current/``) the kind directory, which the map, flight plan and SVS search
#: for every installed region. A kind not listed shows no path.
PACK_PATHS = {
    "navdata": "navdata/current/airports.sqlite",
    "obstacles": "obstacles/current/obstacles.sqlite",
    "water": "water/current/water.sqlite",
    "highways": "highways/current/highways.sqlite",
    "rivers": "rivers/current/rivers.sqlite",
    "navaids": "navaids/current/navaids.sqlite",
    "airspace": "airspace/current/airspace.sqlite",
    "procedures": "procedures/current/procedures.sqlite",
    "gnss": "gnss/current/gnss.json",
    "magmodel": "magmodel/current/magmodel.json",
    "terrain": "terrain/tiles",
    "airports": "airports",
    "plates": "plates",
    "charts": "charts",
}


def data_root(config_path=None):
    """The updater's data root, expanded: ``root:`` in its data.yaml
    (*config_path*, default :data:`DEFAULT_DATA_CONFIG_PATH`), else its
    default. Never raises -- a missing or malformed file gives the default,
    as the updater itself does."""
    root = DEFAULT_DATA_ROOT
    try:
        import yaml
        path = config_path or DEFAULT_DATA_CONFIG_PATH
        text = Path(os.path.expanduser(str(path))).read_text("utf-8")
        doc = yaml.safe_load(text)
        if isinstance(doc, dict) and isinstance(doc.get("root"), str) and doc["root"]:
            root = doc["root"]
    except Exception:
        pass
    return os.path.expanduser(root)


def pack_path(kind, root):
    """The path a builder enters to use a pack of *kind* installed under
    *root*, or None for a kind with no known layout."""
    rel = PACK_PATHS.get(kind)
    return posixpath.join(root, rel) if rel else None

# Subtle by design. Expired/out-of-window is amber; soon-to-expire or missing
# is white; healthy is a calm green. Nothing here is alarming.
SEVERITY_COLORS = {
    "amber": QColor(255, 176, 0),
    "white": QColor(235, 235, 235),
    "none": QColor(120, 190, 120),
}
_TITLE_COLOR = QColor(235, 235, 235)
_DIM = QColor(150, 150, 150)

_BTN_STYLE = (
    "QPushButton { color: #EEEEEE; background-color: #202830;"
    " border: 1px solid #4A5A6A; border-radius: 6px; }"
    "QPushButton:pressed { background-color: #38444F; }"
    "QPushButton:disabled { color: #777777; border-color: #333333; }"
)

_SEV_RANK = {"none": 0, "white": 1, "amber": 2}

# `pyefis-data update` exit code when the software notice is not accepted
# (mirrors pyefis_data.cli.NOTICE_RC). Nothing was installed.
NOTICE_RC = 3


def load_status(status_path):
    """Read the updater's status JSON. Returns the parsed dict, or None on any
    problem (missing/malformed). Never raises — shared by the screen and the
    annunciation."""
    try:
        return json.loads(Path(os.path.expanduser(str(status_path))).read_text("utf-8"))
    except Exception:
        return None


def panel_change(status):
    """The pending ``panel_change`` block a config pull wrote into status.json
    (CERT17; contract: makerplane-data ``docs/panel_change_cue.md``), or None
    when nothing is waiting. Read defensively, like the rest of the file: a
    missing key, a non-dict block or ``pending`` anything but true means no
    banner. Independent of ``ok`` -- config-pull may write a status.json with
    ``"ok": false`` and no packs, and the cue still shows."""
    if not isinstance(status, dict):
        return None
    block = status.get("panel_change")
    if not isinstance(block, dict) or block.get("pending") is not True:
        return None
    return block


def _panel_hash(block):
    """The full config hash to acknowledge, or None when the block has none."""
    h = block.get("config_hash")
    return h if isinstance(h, str) and h else None


def panel_change_text(block):
    """(title, body) for the panel-change banner. The wording is the proposal
    in panel_change_cue.md, "Proposed cue"."""
    title = ("PANEL CHANGED" if block.get("trigger") == "manual"
             else "PANEL CHANGED AT BOOT")
    ver = block.get("config_version")
    what = f"Config v{ver}" if ver is not None else "A new config"
    changed = block.get("changed")
    when = ""
    if isinstance(changed, str) and len(changed) >= 16:
        # 2026-11-12T14:03:22Z -> 2026-11-12 14:03Z
        when = f" {changed[:10]} {changed[11:16]}Z"
    h = _panel_hash(block)
    tag = f", hash {h[:12]}" if h else ""
    body = (f"{what} installed{when}{tag}. Check every instrument shows the "
            "right source before flight.")
    return title, body


def _parse_json(text):
    """Parse the last JSON object printed by a pyefis-data command. The updater
    may emit progress lines before the JSON, so scan from the first '{'. Returns
    None on any problem (the caller degrades gracefully)."""
    if not text:
        return None
    i = text.find("{")
    if i < 0:
        return None
    try:
        return json.loads(text[i:])
    except Exception:
        return None


def worst_severity(status):
    """The most-severe pack severity. 'none' when there is nothing to show
    (no status file, or every pack current) so the PFD annunciation can hide
    rather than clutter a healthy display."""
    if not status or not status.get("ok"):
        return "none"
    return max((p.get("severity", "white") for p in status.get("packs", [])),
               key=lambda s: _SEV_RANK.get(s, 1), default="none")


def annunciation_severity(status):
    """What the PFD DATA flag shows: amber while a config pull's panel change
    waits to be acknowledged (CERT17, Bill 2026-11-14 on AER-5481), else the
    worst pack severity. Data Status never boots (BACKLOG L3), so this flag is
    the pilot's only way to it; with every pack current the cue would
    otherwise show nowhere the pilot looks."""
    if panel_change(status) is not None:
        return "amber"
    return worst_severity(status)


#: The VFR chart packs' Data Status row (SECT7): its name, and the caution
#: the FAA prints in each chart's FGDC metadata (``Use_Constraints``, read
#: from Denver SEC, edition 2026-12-24), painted under the row.
CHARTS_NAME = "VFR Charts"
CHARTS_CAUTION = (
    "Caution: The source charts are primarily designed for VFR navigational "
    "purposes and do not purport to indicate the presence of all power "
    "transmission and telecommunications lines, terrain, or obstacles "
    "which may be encountered below reasonable and safe altitudes.")


#: How a VFR chart pack's region reads (CHARTLBL1): the manifest carries
#: only the region id, and four rows all reading "VFR Charts" left a builder
#: unable to tell them apart (Bill, 2026-12-29). An id not listed here shows
#: as the id.
CHART_REGION_NAMES = {
    "alaska": "Alaska",
    "us-central": "US Central",
    "us-east": "US East",
    "us-west": "US West",
}


def _region(p):
    """Region name of a region-split pack: its ``regions`` entry, else its
    id without the ``<kind>-`` prefix. A chart pack's region reads in words
    (``CHART_REGION_NAMES``)."""
    if p.get("regions"):
        region = str(p["regions"][0])
    else:
        pid = str(p.get("id", ""))
        prefix = str(p.get("kind", "")) + "-"
        region = pid[len(prefix):] if pid.startswith(prefix) else pid
    if p.get("kind") == "charts":
        return CHART_REGION_NAMES.get(region, region)
    return region


def chart_pack_label(p):
    """One chart pack named on its own: "VFR Charts US West"."""
    region = _region(p)
    return f"{CHARTS_NAME} {region}" if region else CHARTS_NAME


def _collapse(packs, kind, name):
    """One row for every *kind* pack, *name* (with "(N regions)" when there
    are two or more): when every region is current the row shows their
    shared status and detail; otherwise it takes the worst region's
    severity and status, and the detail names each region that is not
    current."""
    worst = max(packs, key=lambda p: _SEV_RANK.get(p.get("severity", "white"), 1))
    flagged = [p for p in packs if p.get("severity", "white") != "none"]
    if len(packs) == 1:
        return dict(packs[0], name=name)
    if flagged:
        status = worst.get("status", "")
        detail = ", ".join(f"{_region(p)} {p.get('status', '')}"
                           for p in flagged)
    else:
        statuses = {p.get("status", "") for p in packs}
        details = {p.get("detail", "") for p in packs}
        status = statuses.pop() if len(statuses) == 1 else "current"
        detail = details.pop() if len(details) == 1 else ""
    return {"id": kind, "kind": kind,
            "name": f"{name} ({len(packs)} regions)",
            "status": status, "detail": detail,
            "severity": worst.get("severity", "white")}


def display_rows(packs):
    """The Data Status rows for the status file's packs. Terrain ships one
    pack per region, and identical "Terrain current 2024edr4" rows crowded
    the list off the screen (Bill, 2026-11-14 on AER-5616), so two or more
    terrain packs collapse into one row at the first terrain pack's place:
    "Terrain (N regions)". The VFR chart packs are region-split too and
    collapse the same way, into a "VFR Charts" row (one pack keeps its own
    status and detail) that carries the FAA's caution (``caution``). Every
    other pack is one row, unchanged."""
    groups = {}
    terrain = [p for p in packs if p.get("kind") == "terrain"]
    if len(terrain) >= 2:
        groups["terrain"] = _collapse(terrain, "terrain", "Terrain")
    charts = [p for p in packs if p.get("kind") == "charts"]
    if charts:
        groups["charts"] = dict(_collapse(charts, "charts", CHARTS_NAME),
                                caution=CHARTS_CAUTION)
    if not groups:
        return list(packs)
    rows, placed = [], set()
    for p in packs:
        kind = p.get("kind")
        if kind in groups:
            if kind not in placed:
                rows.append(groups[kind])
                placed.add(kind)
        else:
            rows.append(p)
    return rows


def fit_detail(pk, fm, width):
    """The pack's detail text if it fits ``width`` (QFontMetrics ``fm``).
    Otherwise a short form from the pack's own fields, cycle and expiry
    ("2611 to 2026-11-26", with ", next 2612 staged" when that also fits),
    so a narrow column keeps the expiry instead of cutting it off mid-word.
    Failing that, the detail elided at the column edge."""
    full = str(pk.get("detail", "") or "")
    if fm.horizontalAdvance(full) <= width:
        return full
    cycle, expires = pk.get("cycle"), pk.get("expires")
    if cycle and expires:
        short = f"{cycle} to {expires}"
        if pk.get("next_staged") and pk.get("next_cycle"):
            longer = f"{short}, next {pk['next_cycle']} staged"
            if fm.horizontalAdvance(longer) <= width:
                return longer
        if fm.horizontalAdvance(short) <= width:
            return short
    return fm.elidedText(full, Qt.TextElideMode.ElideRight, int(width))


def fmt_bytes(n):
    """Human size for the picker (decimal-ish, GB/MB/KB)."""
    n = n or 0
    if n >= 1 << 30:
        return f"{n / (1 << 30):.1f} GB"
    if n >= 1 << 20:
        return f"{n / (1 << 20):.0f} MB"
    if n >= 1 << 10:
        return f"{n / (1 << 10):.0f} KB"
    return f"{n} B" if n else "-"


def installed_bytes(p):
    """A catalog row's size once installed (PACKSIZE1), or None when its
    manifest entry predates the ``installed_bytes`` field."""
    v = p.get("installed_bytes")
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        return None
    return v


def pack_size_text(p):
    """Row size text: both sizes when the manifest gives the installed one,
    else the download size alone (as before the field existed)."""
    dl = fmt_bytes(p.get("bytes", 0))
    inst = installed_bytes(p)
    if inst is None:
        return dl
    return f"{dl} download, {fmt_bytes(inst)} installed"


def _already_current(p):
    """The updater skips a selected pack whose installed cycle is the one it
    would install, so that pack needs no new room."""
    cyc = p.get("cycle")
    return bool(p.get("installed") and cyc and cyc == p.get("available_cycle"))


def room_needed(packs, *, fresh_root=False):
    """Room the updater needs to install ``packs`` (catalog rows): each
    pack's installed size (its download size when the manifest has none),
    plus the largest download among the packs that unpack, since a zip stays
    on disk until its unpack finishes and the updater installs one pack at a
    time. A pack whose two sizes match is moved into place, so holds nothing
    extra. Packs already at the available cycle are skipped, unless the
    install goes to a different drive (``fresh_root``), where nothing is."""
    total = held = 0
    for p in packs:
        if not fresh_root and _already_current(p):
            continue
        dl = p.get("bytes", 0) or 0
        inst = installed_bytes(p)
        total += dl if inst is None else inst
        if inst is not None and inst != dl:
            held = max(held, dl)
    return total + held


def installed_total(packs):
    """Disk the installed packs take, from their manifest installed sizes,
    or None when any installed pack's entry lacks the field (its download
    size would understate the disk in use, which is what PACKSIZE1 fixes)."""
    sizes = [installed_bytes(p) for p in packs if p.get("installed")]
    if not sizes or any(s is None for s in sizes):
        return None
    return sum(sizes)


# Pack kinds collapsed into display groups for the picker, in display order.
_KIND_GROUP = {
    "navdata": "Navigation Data", "obstacles": "Navigation Data",
    "cifp": "Navigation Data", "airports": "Navigation Data",
    "procedures": "Navigation Data",
    "water": "Water", "highways": "Roads",
    "terrain": "Terrain", "charts": "Charts",
}
_GROUP_ORDER = ["Navigation Data", "Water", "Roads", "Terrain", "Charts"]


def _row_label(p):
    """Per-row label: region for the region-split kinds (terrain, and the
    VFR charts in words), else the pack's friendly name."""
    if p.get("kind") == "terrain" and p.get("regions"):
        return p["regions"][0]
    if p.get("kind") == "charts":
        return _region(p)
    return p.get("name") or p.get("id", "")


class _PackRow(QWidget):
    """A full-width touch target for one pack: a tap anywhere on the row toggles
    its checkbox. The checkbox (and labels) are made mouse-transparent so every
    tap lands on the row, not the tiny 26px indicator — a precise tap on the box
    is unreliable on the eglfs touchscreen.

    Tap vs. scroll: toggle on *release*, and only when the pointer hasn't moved
    more than ``_TAP_SLOP`` px since press. Two-finger scrolling drags the
    synthesized pointer across the row (and scrolls the content under it), so it
    exceeds the slop and does NOT toggle; a clean tap stays put and selects.
    (The old code toggled on *press*, which fired before the gesture could be
    recognised as a scroll — so scrolling kept flipping whatever row a finger
    first landed on.)"""

    _TAP_SLOP = 12          # px of pointer movement still counted as a tap

    def __init__(self, checkbox, parent=None):
        super().__init__(parent)
        self._cb = checkbox
        self._press_pos = None

    def _moved(self, event):
        if self._press_pos is None:
            return None
        d = event.position() - self._press_pos
        return abs(d.x()) + abs(d.y())          # manhattan distance

    def mousePressEvent(self, event):
        self._press_pos = event.position()
        event.accept()

    def mouseMoveEvent(self, event):
        # Once the pointer wanders past the slop it's a scroll/drag, not a tap;
        # drop the press so the upcoming release won't toggle.
        moved = self._moved(event)
        if moved is not None and moved > self._TAP_SLOP:
            self._press_pos = None
        event.accept()

    def mouseReleaseEvent(self, event):
        moved = self._moved(event)
        if moved is not None and moved <= self._TAP_SLOP:
            self._cb.toggle()
        self._press_pos = None
        event.accept()


class PackPicker(QWidget):
    """Touch list of every available pack, grouped by kind, pre-checked from
    the device's current selection. Emits the chosen ids to install. Built from
    a ``catalog --json`` doc; no network of its own.

    Callbacks: ``on_install(ids)``, ``on_cancel()``, ``on_switch()`` (swap
    source when both Internet and USB are available)."""

    def __init__(self, parent=None, *, doc=None, source_label="Internet",
                 alt_source_label=None, font_family="DejaVu Sans Condensed",
                 on_install=None, on_cancel=None, on_switch=None,
                 on_change_storage=None):
        super().__init__(parent)
        self.font_family = font_family
        self._on_install = on_install or (lambda ids: None)
        self._on_cancel = on_cancel or (lambda: None)
        self._on_switch = on_switch or (lambda: None)
        self._on_change_storage = on_change_storage      # None -> no Change button
        doc = doc or {}
        self.packs = doc.get("packs", []) or []
        self.storage = doc.get("storage", {}) or {}
        self.chosen_root = None                            # set if user picks a drive
        self.checks = {}                                  # id -> QCheckBox
        self.rows = {}                                     # id -> _PackRow
        self._chooser = None                               # drive-chooser overlay
        # Opaque overlay: the picker is raised over the live data-status screen,
        # so its background must fully block what's behind it. A plain QWidget
        # ignores a stylesheet background unless WA_StyledBackground is set —
        # without it the screen underneath (e.g. the storage/drive text) bled
        # through the title and footer margins around the scroll list.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("background:#0B1015;")
        self._build(source_label, alt_source_label)

    def _f(self, px, bold=False):
        f = QFont(self.font_family)
        f.setPixelSize(px)
        f.setBold(bold)
        return f

    def _build(self, source_label, alt_source_label):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 12)
        outer.setSpacing(8)

        head = QHBoxLayout()
        title = QLabel("Select data to install")
        title.setStyleSheet("color:#EEEEEE;")
        title.setFont(self._f(19, bold=True))
        head.addWidget(title)
        hint = QLabel("Tap a row to select  ·  use two fingers to scroll")
        hint.setStyleSheet("color:#6E828F;")
        hint.setFont(self._f(13))                          # same small font as source
        head.addSpacing(14)
        head.addWidget(hint)
        head.addStretch(1)
        src = QLabel(f"Source: {source_label}")
        src.setStyleSheet("color:#9FBBC9;")
        src.setFont(self._f(14))
        head.addWidget(src)
        if alt_source_label:
            sw = QPushButton(f"Use {alt_source_label}")
            sw.setStyleSheet(_BTN_STYLE)
            sw.setFont(self._f(13))
            sw.setMinimumHeight(34)
            sw.clicked.connect(lambda: self._on_switch())
            head.addWidget(sw)
        outer.addLayout(head)

        srow = QHBoxLayout()
        self.storage_label = QLabel(self._storage_text())
        self.storage_label.setStyleSheet("color:#8FA0AB;")
        self.storage_label.setFont(self._f(13))
        srow.addWidget(self.storage_label)
        srow.addStretch(1)
        if self._on_change_storage is not None:
            chg = QPushButton("Change…")
            chg.setStyleSheet(_BTN_STYLE + "QPushButton{padding:5px 18px;}")
            chg.setFont(self._f(13))
            chg.setMinimumHeight(34)
            chg.setCursor(Qt.CursorShape.PointingHandCursor)
            chg.clicked.connect(lambda: self._on_change_storage())
            srow.addWidget(chg)
        outer.addLayout(srow)
        self.warn_label = QLabel("")
        self.warn_label.setStyleSheet("color:#FFB000;")
        self.warn_label.setFont(self._f(12))
        self.warn_label.setWordWrap(True)
        self.warn_label.setVisible(False)
        outer.addWidget(self.warn_label)

        area = QScrollArea(self)
        area.setWidgetResizable(True)
        area.setStyleSheet("QScrollArea{border:1px solid #2B3742;border-radius:8px;"
                           "background:#0E141A;}")
        content = QWidget()
        col = QVBoxLayout(content)
        col.setContentsMargins(10, 6, 10, 8)
        col.setSpacing(2)
        groups = {}
        for p in self.packs:
            groups.setdefault(_KIND_GROUP.get(p.get("kind"), "Other"), []).append(p)
        for g in _GROUP_ORDER + [g for g in groups if g not in _GROUP_ORDER]:
            items = groups.get(g)
            if not items:
                continue
            hdr = QLabel(g)
            hdr.setStyleSheet("color:#79C7A0; padding-top:8px;")
            hdr.setFont(self._f(14, bold=True))
            col.addWidget(hdr)
            for p in sorted(items, key=lambda x: x.get("id", "")):
                col.addWidget(self._row(p))
        col.addStretch(1)
        area.setWidget(content)
        outer.addWidget(area, 1)

        foot = QHBoxLayout()
        self.summary = QLabel("")
        self.summary.setFont(self._f(14))
        foot.addWidget(self.summary)
        foot.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(lambda: self._on_cancel())
        self.btn_install = QPushButton("Install selected")
        self.btn_install.clicked.connect(self._do_install)
        # Extra horizontal padding around the label and a wider gap between the
        # two buttons (touch comfort / breathing room).
        padded = _BTN_STYLE + "QPushButton{padding:7px 30px;}"
        for b in (cancel, self.btn_install):
            b.setStyleSheet(padded)
            b.setFont(self._f(15))
            b.setMinimumHeight(44)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        foot.addWidget(cancel)
        foot.addSpacing(20)
        foot.addWidget(self.btn_install)
        outer.addLayout(foot)
        self._update_summary()

    def _row(self, p):
        cb = QCheckBox()
        cb.setChecked(bool(p.get("tracked")))
        # Fully style the indicator: the native check glyph doesn't render under
        # the running EFIS's Qt style (a size-only indicator drew nothing on the
        # device), so paint our own -- outlined box when unchecked, filled green
        # when checked. Style-independent so it always shows on eglfs.
        cb.setStyleSheet(
            "QCheckBox::indicator{width:26px;height:26px;border:2px solid #8FA3B3;"
            "border-radius:5px;background:#0E141A;}"
            "QCheckBox::indicator:checked{background:#3FB36B;border:2px solid #79C7A0;}")
        cb.stateChanged.connect(self._update_summary)
        self.checks[p["id"]] = cb
        name = QLabel(_row_label(p))
        name.setStyleSheet("color:#EAEAEA;")
        name.setFont(self._f(15))
        sev = p.get("severity", "white")
        col = {"amber": "#FFB000", "white": "#DDDDDD", "none": "#78BE78"}.get(sev, "#DDDDDD")
        meta = QLabel(f"{pack_size_text(p)}    {p.get('status', '')}")
        meta.setStyleSheet(f"color:{col};")
        meta.setFont(self._f(13))
        # The whole row is the touch target; children must not intercept taps.
        for child in (cb, name, meta):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        row = _PackRow(cb)
        row.setMinimumHeight(48)                          # generous touch target
        row.setStyleSheet("_PackRow:hover{background:#141C24;}")
        h = QHBoxLayout(row)
        h.setContentsMargins(4, 6, 4, 6)
        h.setSpacing(10)
        h.addWidget(cb)
        h.addWidget(name, 1)
        h.addWidget(meta)
        self.rows[p["id"]] = row
        return row

    def selected_ids(self):
        return [pid for pid, cb in self.checks.items() if cb.isChecked()]

    def _selected_bytes(self):
        """Room the selection needs on the target drive (see room_needed)."""
        ids = set(self.selected_ids())
        return room_needed([p for p in self.packs if p.get("id") in ids],
                           fresh_root=self.chosen_root is not None)

    def _update_summary(self, *_):
        ids = self.selected_ids()
        total = self._selected_bytes()
        free = self.storage.get("free_bytes")
        over = free is not None and total > free
        if over:
            msg = (f"{len(ids)} selected  -  needs {fmt_bytes(total)}, "
                   f"more than the {fmt_bytes(free)} free")
        elif ids and not total:
            msg = f"{len(ids)} selected  -  already installed"
        else:
            msg = f"{len(ids)} selected  -  needs {fmt_bytes(total)}"
        self.summary.setText(msg)
        self.summary.setStyleSheet("color:#FFB000;" if over else "color:#CCCCCC;")
        self.btn_install.setEnabled(bool(ids) and not over)

    def _do_install(self):
        self.btn_install.setEnabled(False)
        self._on_install(self.selected_ids())

    # --- storage chooser ---
    def _storage_text(self):
        st = self.storage
        # The installed packs live on the catalog's drive; a newly chosen
        # drive holds none of them, so the line drops the figure there.
        used = None
        if self.chosen_root is None:
            # The updater's measured use of the data tree wins: neighbouring
            # terrain packs share boundary tiles, so summing their manifest
            # sizes counts those tiles twice.
            used = installed_bytes({"installed_bytes": st.get("used_bytes")})
            if used is None:
                used = installed_total(self.packs)
        tail = f"  -  installed data uses {fmt_bytes(used)}" if used is not None else ""
        if st.get("free_bytes") is not None:
            return (f"Installing to {st.get('root')}  -  "
                    f"{fmt_bytes(st['free_bytes'])} free of "
                    f"{fmt_bytes(st.get('total_bytes'))}{tail}")
        return f"Installing to {st.get('root', '(default location)')}{tail}"

    def open_drive_chooser(self, drives):
        """Overlay a list of candidate storage drives (from `drives --json`).
        Tapping one sets it as the install target (and warns if removable)."""
        self._close_chooser()
        self._chooser = QWidget(self)
        # Same opaque-overlay requirement as the picker itself (see __init__).
        self._chooser.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._chooser.setStyleSheet("background:#0B1015;")
        v = QVBoxLayout(self._chooser)
        v.setContentsMargins(20, 16, 20, 16)
        v.setSpacing(10)
        title = QLabel("Choose where data is stored")
        title.setStyleSheet("color:#EEEEEE;")
        title.setFont(self._f(18, bold=True))
        v.addWidget(title)
        hint = QLabel("Pick a drive with room for what you're installing. An "
                      "internal drive is recommended for the permanent store.")
        hint.setStyleSheet("color:#8FA0AB;")
        hint.setFont(self._f(13))
        hint.setWordWrap(True)
        v.addWidget(hint)
        area = QScrollArea(self._chooser)
        area.setWidgetResizable(True)
        area.setStyleSheet("QScrollArea{border:1px solid #2B3742;border-radius:8px;"
                           "background:#0E141A;}")
        content = QWidget()
        col = QVBoxLayout(content)
        col.setContentsMargins(8, 6, 8, 8)
        col.setSpacing(4)
        if not drives:
            none = QLabel("No writable drives found.")
            none.setStyleSheet("color:#DDDDDD;")
            none.setFont(self._f(14))
            col.addWidget(none)
        for d in drives:
            col.addWidget(self._drive_row(d))
        col.addStretch(1)
        area.setWidget(content)
        v.addWidget(area, 1)
        back = QPushButton("Back")
        back.setStyleSheet(_BTN_STYLE + "QPushButton{padding:7px 30px;}")
        back.setFont(self._f(15))
        back.setMinimumHeight(44)
        back.clicked.connect(self._close_chooser)
        brow = QHBoxLayout()
        brow.addStretch(1)
        brow.addWidget(back)
        v.addLayout(brow)
        self._chooser.setGeometry(0, 0, self.width(), self.height())
        self._chooser.show()
        self._chooser.raise_()

    def _drive_row(self, d):
        tag = "USB / removable" if d.get("removable") else "internal"
        btn = QPushButton(f"  {d['mount']}      [{tag}]      "
                          f"{fmt_bytes(d.get('free_bytes', 0))} free of "
                          f"{fmt_bytes(d.get('total_bytes', 0))}")
        btn.setStyleSheet(_BTN_STYLE + "QPushButton{text-align:left;padding:12px 16px;}")
        btn.setFont(self._f(14))
        btn.setMinimumHeight(54)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda: self._apply_storage(d))
        return btn

    def _apply_storage(self, d):
        root = d["mount"].rstrip("/") + "/makerplane-data"
        self.chosen_root = root
        self.storage = {"root": root, "free_bytes": d.get("free_bytes"),
                        "total_bytes": d.get("total_bytes")}
        self.storage_label.setText(self._storage_text())
        if d.get("removable"):
            self.warn_label.setText(
                "Removable drive selected. It may not be mounted on the next "
                "boot - terrain and other data could be unavailable until it is. "
                "An internal drive is recommended for the permanent store.")
            self.warn_label.setVisible(True)
        else:
            self.warn_label.setVisible(False)
        self._close_chooser()
        self._update_summary()

    def _close_chooser(self):
        if self._chooser is not None:
            self._chooser.hide()
            self._chooser.deleteLater()
            self._chooser = None


class NoticeAccept(QWidget):
    """Full-screen software notice shown when ``update`` refuses because the
    notice has not been accepted (``notice_required``). The text is the
    updater's, shown in full; Accept re-runs the install with
    ``--accept-notice``, which records that this screen displayed it and the
    user accepted. Only ever reached from the picker, i.e. on the ground.

    Callbacks: ``on_accept()``, ``on_decline()``."""

    def __init__(self, parent=None, *, notice="", font_family="DejaVu Sans Condensed",
                 on_accept=None, on_decline=None):
        super().__init__(parent)
        self.font_family = font_family
        self._on_accept = on_accept or (lambda: None)
        self._on_decline = on_decline or (lambda: None)
        # Opaque, like PackPicker: nothing behind may bleed through the text.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("background:#0B1015;")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(40, 24, 40, 20)
        outer.setSpacing(16)
        title = QLabel("Software notice")
        title.setStyleSheet("color:#EEEEEE;")
        title.setFont(self._f(22, bold=True))
        outer.addWidget(title)
        self.text_label = QLabel(notice)
        self.text_label.setStyleSheet("color:#EEEEEE;")
        self.text_label.setFont(self._f(21))
        self.text_label.setWordWrap(True)
        outer.addWidget(self.text_label)
        sub = QLabel("Accept to continue the install. Decline installs nothing.")
        sub.setStyleSheet("color:#8FA0AB;")
        sub.setFont(self._f(15))
        sub.setWordWrap(True)
        outer.addWidget(sub)
        outer.addStretch(1)
        foot = QHBoxLayout()
        self.btn_decline = QPushButton("Decline")
        self.btn_accept = QPushButton("Accept")
        for b in (self.btn_decline, self.btn_accept):
            b.setStyleSheet(_BTN_STYLE)
            b.setFont(self._f(18))
            b.setMinimumSize(170, 54)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_decline.clicked.connect(lambda: self._on_decline())
        self.btn_accept.clicked.connect(lambda: self._on_accept())
        foot.addWidget(self.btn_decline)
        foot.addStretch(1)
        foot.addWidget(self.btn_accept)
        outer.addLayout(foot)
        if parent is not None:
            # Track the host's size without the host having to know about us.
            parent.installEventFilter(self)
            self.setGeometry(0, 0, parent.width(), parent.height())

    def _f(self, px, bold=False):
        f = QFont(self.font_family)
        f.setPixelSize(px)
        f.setBold(bold)
        return f

    def eventFilter(self, obj, event):
        if obj is self.parent() and event.type() == QEvent.Type.Resize:
            self.setGeometry(0, 0, obj.width(), obj.height())
        return False


class DataStatus(QWidget):
    def __init__(self, parent=None, font_family="DejaVu Sans Condensed",
                 status_path=DEFAULT_STATUS_PATH, continue_screen="PFD",
                 update_command="pyefis-data", about_screen="About",
                 font_percent=None, data_config_path=None):
        super().__init__(parent)
        self.font_family = font_family
        self.data_config_path = data_config_path
        self.data_root = data_root(data_config_path)
        self.about_screen = about_screen
        # Font size: a multiplier on the region-derived text sizes set in
        # resizeEvent (pyEfis #231). Only text scales; rows, columns and the
        # button rects stay where they are, and every text draw is clipped to
        # its rect, so a large value clips rather than overlapping.
        self.font_percent = font_percent
        self.status_path = Path(os.path.expanduser(status_path))
        self.continue_screen = continue_screen
        self.update_command = update_command
        self.status = None            # parsed dict, or None when unavailable
        self.message = ""             # transient line (e.g. "Updating…")
        self._proc = None
        self.row_h = 24
        # picker flow: "status" (default), "picker" (choose packs), "busy"
        # (installing). `_sources` is the last `sources` probe; `_source` is the
        # chosen source (None = Internet, else a USB dir path).
        self.mode = "status"
        self.picker = None
        self._sources = None
        self._source = None
        self._prog = None             # install progress: {index,total,name,pct}
        self._canceling = False       # True between Cancel tap and process exit
        # Software-notice gate: the `notice_required` event of a refused
        # install, the args to re-run on Accept, and the overlay showing it.
        self._notice = None
        self._install_args = None
        self.notice_panel = None
        # Panel-change cue (CERT17): the hash Acknowledge was pressed for, so
        # the result can tell "a newer change arrived" from "not recorded".
        self._ack_hash = None
        self._banner_rect = QRectF()
        self._pack_span = None        # (top, bottom) of the last painted pack list
        self._painted_details = []    # detail strings as last painted (tests)
        self._painted_cautions = []   # (text, QRectF) as last painted (tests)
        self._painted_paths = []      # (path, QRectF) as last painted (tests)
        self._message_y = None        # y of the last painted message line (tests)
        # The pack list scrolls by drag or wheel when it runs past the
        # buttons: with a path line under each row (DATAPATH1) a bench's
        # list is taller than the page.
        self._scroll = 0              # px the list is scrolled up
        self._max_scroll = 0          # from the last paint
        self._list_view = None        # (top, bottom) of the list viewport
        self._drag = None             # (press y, scroll at press)

        self.btn_continue = QPushButton("Continue", self)
        self.btn_update = QPushButton("Update", self)
        # The always-reachable notice screen (BACKLOG L4).
        self.btn_about = QPushButton("About", self)
        # Cancel button for the install/progress (busy) screen, so a long
        # transfer never traps the user. Hidden except in busy mode.
        self.btn_cancel_dl = QPushButton("Cancel", self)
        self.btn_cancel_dl.clicked.connect(self._cancel_download)
        self.btn_cancel_dl.setVisible(False)
        # Acknowledge for the panel-change banner. Shown only while a change is
        # pending; Continue stays available regardless.
        self.btn_ack = QPushButton("Acknowledge", self)
        self.btn_ack.clicked.connect(self._on_ack)
        self.btn_ack.setVisible(False)
        for b in (self.btn_continue, self.btn_update, self.btn_about,
                  self.btn_cancel_dl, self.btn_ack):
            b.setStyleSheet(_BTN_STYLE)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_continue.clicked.connect(self._on_continue)
        self.btn_update.clicked.connect(self._on_update)
        # DEMO4: a demo kiosk's packs are frozen before the show (brief 4).
        self.btn_update.setEnabled(not kiosk.locked())
        self.btn_about.clicked.connect(self._on_about)

        # Refresh periodically so a USB import (handled by the updater's udev
        # hook) or a background timer update shows up without interaction.
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.reload)
        self._timer.start(60_000)
        self.reload()

    # --- data ---
    def reload(self):
        self.status = load_status(self.status_path)   # construct-never-raises
        self.data_root = data_root(self.data_config_path)
        self._sync_visibility()
        self.update()

    def showEvent(self, event):
        self.reload()
        super().showEvent(event)

    # --- actions ---
    def _on_continue(self):
        from pyefis import hmi       # lazy: avoids import-time app dependency
        if getattr(hmi, "actions", None) is not None:
            try:
                hmi.actions.trigger("show screen", self.continue_screen)
                return
            except Exception as e:
                log.warning("Continue action failed: %s", e)
        log.info("Continue pressed (no HMI action available)")

    def _on_about(self):
        from pyefis import hmi
        if getattr(hmi, "actions", None) is not None:
            try:
                hmi.actions.trigger("show screen", self.about_screen)
            except Exception as e:
                log.warning("About action failed: %s", e)

    def _on_ack(self):
        """Acknowledge the panel change on the banner. Passes the full hash of
        the change displayed, so panel-ack refuses (exit 2) if a later pull has
        installed a different config since."""
        block = panel_change(self.status)
        h = _panel_hash(block) if block else None
        if h is None or self._proc is not None or self.mode != "status":
            return
        self._ack_hash = h
        self.btn_ack.setEnabled(False)
        self.message = "Recording acknowledgement…"
        self.update()
        self._run(["panel-ack", "--yes", "--hash", h, "--json"], self._after_ack)

    def _after_ack(self, code, out):
        shown, self._ack_hash = self._ack_hash, None
        self.reload()                 # panel-ack rewrote status.json
        block = panel_change(self.status)
        now = _panel_hash(block) if block else None
        if now is not None and now != shown:
            # Exit 2: the installed config is no longer the one shown. The
            # reload above put the newer change on the banner.
            self.message = ("A newer panel change was installed. Check it, then "
                            "acknowledge again.")
        elif code == 0 and now is None:
            self.message = "Panel change acknowledged."
        else:
            # Exit 2 with the same change still installed: the record could
            # not be written.
            self.message = "Couldn't record the acknowledgement. Try again."
        self._sync_visibility()
        self.update()

    # --- subprocess plumbing ---
    def _run(self, args, on_finish, on_line=None):
        """Run ``pyefis-data <args>`` asynchronously and call
        ``on_finish(code, stdout_text)`` exactly once. If ``on_line`` is given,
        it's called with each complete stdout line as it arrives (used to stream
        install-progress events). A failure to even start the updater routes to
        ``_fail`` (never blocks the screen)."""
        if self._proc is not None:
            return
        proc = QProcess(self)
        self._proc = proc
        state = {"done": False, "out": "", "buf": ""}

        def read_ready():
            chunk = bytes(proc.readAllStandardOutput()).decode("utf-8", "replace")
            state["out"] += chunk
            if on_line:
                state["buf"] += chunk
                while "\n" in state["buf"]:
                    line, state["buf"] = state["buf"].split("\n", 1)
                    on_line(line)

        def finish(code, _status):
            if state["done"]:
                return
            state["done"] = True
            read_ready()                       # drain anything buffered
            self._proc = None
            on_finish(code, state["out"])

        def errored(_e):
            if state["done"]:
                return
            state["done"] = True
            self._proc = None
            # A user cancel terminates the process, which Qt may report as a
            # crash. Route it to the normal finish handler (cancel branch)
            # rather than the start-failure message.
            if self._canceling:
                on_finish(-1, state["out"])
            else:
                self._fail("Updater unavailable on this device.")

        proc.readyReadStandardOutput.connect(read_ready)
        proc.finished.connect(finish)
        proc.errorOccurred.connect(errored)
        # Expand ~ so a config can use ~/.local/bin/pyefis-data. An absolute
        # path is required when pyEfis runs as a systemd service, whose minimal
        # PATH excludes ~/.local/bin (a bare name would fail to start).
        proc.start(os.path.expanduser(self.update_command), args)

    def _fail(self, message):
        self._close_picker()
        self.mode = "status"
        self.message = message
        self.btn_update.setEnabled(not kiosk.locked())
        self._ack_hash = None
        self._sync_visibility()
        self.update()

    # --- Update flow: sources -> catalog -> picker -> install ---
    def _on_update(self):
        """Tapping Update no longer blindly runs an OTA update; it first asks
        what sources are available, then shows the pack picker."""
        if self._proc is not None or self.mode != "status" or kiosk.locked():
            return
        self.message = "Checking for updates…"
        self.btn_update.setEnabled(False)
        self.update()
        self._run(["sources", "--json"], self._after_sources)

    def _after_sources(self, code, out):
        info = _parse_json(out) or {}
        net = bool(info.get("network"))
        usb = list(info.get("usb") or [])
        self._sources = {"network": net, "usb": usb}
        if not net and not usb:
            self._fail("No internet connection and no USB drive found. "
                       "Your current data is unchanged.")
            return
        # Default source: USB if it's the only one, else Internet (freshest).
        self._source = (usb[0] if (usb and not net) else None)
        self._load_catalog()

    def _load_catalog(self):
        self.message = "Loading available data…"
        self.update()
        args = ["catalog", "--json"]
        if self._source:
            args += ["--source", self._source]
        self._run(args, self._after_catalog)

    def _after_catalog(self, code, out):
        doc = _parse_json(out)
        if not doc or not doc.get("ok"):
            self._fail("Couldn't read the data catalog from that source.")
            return
        self._show_picker(doc)

    def _source_labels(self):
        """(current label, the-other-available label or None)."""
        net = self._sources.get("network")
        usb = self._sources.get("usb") or []
        on_usb = self._source is not None
        cur = "USB drive" if on_usb else "Internet"
        alt = None
        if on_usb and net:
            alt = "Internet"
        elif (not on_usb) and usb:
            alt = "USB drive"
        return cur, alt

    def _show_picker(self, doc):
        self._close_picker()
        cur, alt = self._source_labels()
        self.picker = PackPicker(
            self, doc=doc, source_label=cur, alt_source_label=alt,
            font_family=self.font_family,
            on_install=self._install_selected,
            on_cancel=self._cancel_picker,
            on_switch=self._switch_source,
            on_change_storage=self._choose_storage)
        self.mode = "picker"
        self.message = ""
        self._sync_visibility()
        self.picker.setGeometry(0, 0, self.width(), self.height())
        self.picker.show()
        self.picker.raise_()

    def _switch_source(self):
        usb = self._sources.get("usb") or []
        # toggle Internet <-> first USB
        self._source = (usb[0] if self._source is None and usb else None)
        self._load_catalog()

    def _cancel_picker(self):
        self._fail("")                # back to status, no message

    def _choose_storage(self):
        """Picker 'Change…' -> enumerate drives, then show the chooser overlay."""
        if self._proc is not None or self.picker is None:
            return
        self._run(["drives", "--json"], self._after_drives)

    def _after_drives(self, code, out):
        if self.picker is None:
            return
        doc = _parse_json(out) or {}
        self.picker.open_drive_chooser(doc.get("drives", []))

    def _install_selected(self, ids):
        if not ids:
            return
        chosen_root = getattr(self.picker, "chosen_root", None) if self.picker else None
        self.mode = "busy"
        self._prog = None
        self.message = "Installing… large packs can take several minutes."
        self._sync_visibility()
        self.update()
        args = ["update", "--only", ",".join(ids), "--progress"]
        if self._source:
            args += ["--source", self._source]
        if chosen_root:                          # picker storage chooser changed it
            args += ["--root", chosen_root]
        self._start_install(args)

    def _start_install(self, args):
        self._notice = None
        self._install_args = args
        self._run(args, self._after_install, on_line=self._on_progress_line)

    def _on_progress_line(self, line):
        """Parse one JSON progress event from `update --progress` and refresh
        the busy screen's bar. Non-JSON lines (plain logs) are ignored."""
        line = line.strip()
        if not line.startswith("{"):
            return
        try:
            ev = json.loads(line)
        except Exception:
            return
        kind = ev.get("event")
        if kind == "begin":
            self._prog = {"total": ev.get("total", 0), "index": 0, "name": "", "pct": None}
        elif kind == "pack":
            name = ev.get("name", "")
            pid = str(ev.get("id", ""))
            if pid.startswith("charts-"):     # which region is downloading
                name = chart_pack_label({"id": pid, "kind": "charts"})
            self._prog = {"total": ev.get("total", 0), "index": ev.get("index", 0),
                          "name": name, "pct": None}
        elif kind == "progress":
            if self._prog is None:
                self._prog = {"total": 0, "index": 0, "name": ""}
            self._prog["pct"] = ev.get("pct")
        elif kind == "notice_required":
            self._notice = ev                     # acted on when the run exits
            return
        else:
            return
        if self.mode == "busy":
            self.update()

    def _cancel_download(self):
        """Tapping Cancel on the progress screen: ask the updater to stop. It
        gets a SIGTERM, unwinds the (possibly mid-) download, and leaves the
        installed data untouched (verify-then-atomic-swap). We then return to
        the pack picker with the selection preserved."""
        if self._proc is None or self._canceling:
            return
        self._canceling = True
        self.btn_cancel_dl.setEnabled(False)
        self.message = "Canceling…"
        self.update()
        self._proc.terminate()                    # SIGTERM -> graceful unwind
        # Safety net: if the updater ignores SIGTERM, hard-kill it so the user
        # is never stuck on a spinner.
        QTimer.singleShot(5000, self._force_kill_proc)

    def _force_kill_proc(self):
        if self._proc is not None and self._canceling:
            self._proc.kill()

    def _after_install(self, code, out):
        if self._canceling:
            self._canceling = False
            self.btn_cancel_dl.setEnabled(True)
            # code == 0 means the install actually finished in the race before
            # SIGTERM landed — treat it as success and fall through.
            if code != 0:
                self._prog = None
                self.message = ""
                if self.picker is not None:
                    # Back to the picker (the previous screen); their selection
                    # is intact so they can adjust or retry, or Cancel to status.
                    self.mode = "picker"
                    self.picker._update_summary()     # re-enable Install button
                    self._sync_visibility()
                    self.picker.show()
                    self.picker.raise_()
                    self.update()
                else:
                    self._fail("Update canceled — your data is unchanged.")
                return
        if code == NOTICE_RC and (self._notice or {}).get("notice"):
            self._show_notice(self._notice["notice"])
            return
        self._close_picker()
        self.mode = "status"
        self._prog = None
        self.btn_update.setEnabled(not kiosk.locked())
        self.message = ("Update complete." if code == 0 else
                        "Update finished with problems — your previous data is "
                        "still in place. See the rows above.")
        self._sync_visibility()
        self.reload()                 # the updater also rewrote status.json

    def _show_notice(self, text):
        """The updater refused: nothing was installed. Show its notice in full
        over the (hidden) picker; the selection survives for the re-run."""
        self._close_notice()
        self.notice_panel = NoticeAccept(
            self, notice=text, font_family=self.font_family,
            on_accept=self._accept_notice, on_decline=self._decline_notice)
        self.mode = "notice"
        self.message = ""
        self._prog = None
        self._sync_visibility()
        self.notice_panel.show()
        self.notice_panel.raise_()
        self.update()

    def _accept_notice(self):
        """Re-run the same install, telling the updater this screen showed the
        full notice and the user accepted (it records that, then installs)."""
        if self._proc is not None or self._install_args is None:
            return
        args = list(self._install_args)
        if "--accept-notice" not in args:
            args.append("--accept-notice")
        self._close_notice()
        self.mode = "busy"
        self.message = "Installing… large packs can take several minutes."
        self._sync_visibility()
        self.update()
        self._start_install(args)

    def _decline_notice(self):
        self._close_notice()
        self._fail("Notice not accepted — nothing was installed.")

    def _close_notice(self):
        if self.notice_panel is not None:
            self.notice_panel.hide()
            self.notice_panel.deleteLater()
            self.notice_panel = None

    def _close_picker(self):
        if self.picker is not None:
            self.picker.hide()
            self.picker.deleteLater()
            self.picker = None

    # --- layout ---
    def _sync_visibility(self):
        """Show the status buttons only in status mode; the picker covers the
        whole widget in picker mode."""
        status_mode = self.mode == "status"
        self.btn_continue.setVisible(status_mode)
        self.btn_update.setVisible(status_mode)
        self.btn_about.setVisible(status_mode)
        self.btn_cancel_dl.setVisible(self.mode == "busy")
        block = panel_change(self.status)
        self.btn_ack.setVisible(status_mode and block is not None)
        self.btn_ack.setEnabled(block is not None and _panel_hash(block) is not None
                                and self._ack_hash is None)
        if self.mode == "busy":
            self.btn_cancel_dl.raise_()
        if self.picker is not None:
            self.picker.setVisible(self.mode == "picker")
            if self.mode == "picker":
                self.picker.setGeometry(0, 0, self.width(), self.height())

    def resizeEvent(self, event):
        w, h = self.width(), self.height()
        self.row_h = max(16, qRound(h * 0.055))
        scale = font_scale(self.font_percent)
        self.font = QFont(self.font_family)
        self.font.setPixelSize(max(1, qRound(self.row_h * 0.62 * scale)))
        self.title_font = QFont(self.font_family)
        self.title_font.setPixelSize(max(1, qRound(self.row_h * 0.85 * scale)))

        bw, bh = qRound(w * 0.22), qRound(h * 0.10)
        by = h - bh - qRound(h * 0.05)
        self.btn_continue.setGeometry(qRound(w * 0.10), by, bw, bh)
        self.btn_update.setGeometry(qRound(w * 0.68), by, bw, bh)
        self.btn_about.setGeometry((w - bw) // 2, by, bw, bh)
        f = QFont(self.font_family)
        f.setPixelSize(max(1, qRound(bh * 0.4 * scale)))
        self.btn_continue.setFont(f)
        self.btn_update.setFont(f)
        self.btn_about.setFont(f)
        # Cancel sits centred below the progress bar in the busy screen.
        self.btn_cancel_dl.setGeometry((w - bw) // 2, qRound(h * 0.62), bw, bh)
        self.btn_cancel_dl.setFont(f)
        # Panel-change banner: under the title, above the pack list (title at
        # 0.10h + 1.8 rows, as in paintEvent). Acknowledge sits at its right.
        x = qRound(w * 0.10)
        top = qRound(h * 0.10) + qRound(self.row_h * 1.8)
        self._banner_rect = QRectF(x, top, w - 2 * x, self.row_h * 3.6)
        aw, ah = qRound(w * 0.18), qRound(self.row_h * 1.8)
        self.btn_ack.setGeometry(qRound(self._banner_rect.right()) - aw - qRound(self.row_h * 0.4),
                                 qRound(self._banner_rect.center().y()) - ah // 2, aw, ah)
        af = QFont(self.font_family)
        af.setPixelSize(max(1, qRound(ah * 0.4 * scale)))
        self.btn_ack.setFont(af)
        if self.picker is not None:
            self.picker.setGeometry(0, 0, w, h)

    # --- paint ---
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        if self.mode == "busy":
            # Installing: a calm centred panel with a per-pack progress bar.
            p.fillRect(self.rect(), QColor(11, 16, 21))
            hc = int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
            p.setFont(self.title_font)
            p.setPen(_TITLE_COLOR)
            p.drawText(QRectF(0, h * 0.30, w, self.row_h * 1.4), hc,
                       "Canceling…" if self._canceling
                       else "Installing navigation data")
            prog = self._prog
            p.setFont(self.font)
            if prog and prog.get("total"):
                name = prog.get("name") or "…"
                sub = f"{name}    ({prog.get('index', 0)} of {prog.get('total', 0)})"
                p.setPen(SEVERITY_COLORS["white"])
                p.drawText(QRectF(0, h * 0.30 + self.row_h * 1.7, w, self.row_h), hc, sub)
                bw = int(w * 0.6)
                bx = (w - bw) // 2
                by = qRound(h * 0.30 + self.row_h * 3.1)
                bh = max(10, qRound(self.row_h * 0.5))
                pct = prog.get("pct")
                p.setPen(QColor(70, 84, 96))
                p.setBrush(QColor(20, 28, 36))
                p.drawRoundedRect(QRectF(bx, by, bw, bh), 4, 4)
                if pct is not None:
                    fillw = int(bw * max(0, min(100, pct)) / 100)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(63, 179, 107))
                    if fillw > 0:
                        p.drawRoundedRect(QRectF(bx, by, fillw, bh), 4, 4)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(SEVERITY_COLORS["white"])
                p.drawText(QRectF(0, by + bh + 6, w, self.row_h),
                           int(Qt.AlignmentFlag.AlignHCenter),
                           f"{pct}%" if pct is not None else "working…")
            else:
                p.setPen(SEVERITY_COLORS["white"])
                p.drawText(QRectF(0, h * 0.30 + self.row_h * 1.7, w, self.row_h),
                           hc, self.message or "Installing…")
            return

        # Single-line so a long detail string clips at its column instead of
        # wrapping down into the next pack's row.
        flags = int(Qt.TextFlag.TextSingleLine | Qt.AlignmentFlag.AlignLeft
                    | Qt.AlignmentFlag.AlignVCenter)
        x = qRound(w * 0.10)
        col_status = qRound(w * 0.42)
        col_detail = qRound(w * 0.58)
        y = qRound(h * 0.10)

        p.setFont(self.title_font)
        p.setPen(_TITLE_COLOR)
        p.drawText(QRectF(x, y, w * 0.8, self.row_h), flags, "NAVIGATION DATA")
        gen = (self.status or {}).get("generated")
        if gen:
            p.setFont(self.font)
            p.setPen(_DIM)
            p.drawText(QRectF(col_detail, y, w - col_detail - x, self.row_h), flags,
                       f"catalog {gen[:10]}")
        y += qRound(self.row_h * 1.8)

        block = panel_change(self.status)
        if block is not None:
            y = self._paint_banner(p, block)

        p.setFont(self.font)
        if not self.status or not self.status.get("ok"):
            p.setPen(SEVERITY_COLORS["white"])
            p.drawText(QRectF(x, y, w - 2 * x, self.row_h), flags,
                       "Data status unavailable — run an update to populate it.")
        else:
            packs = display_rows(self.status.get("packs", []))
            step = self.row_h
            top = y
            # The list's viewport ends above the buttons, leaving the message
            # line's room when there is a message; a longer list scrolls.
            bottom = (self.btn_continue.y() - qRound(self.row_h * 0.25)
                      - (self.row_h if self.message else 0))
            bottom = max(top, bottom)
            content = sum(self._row_height(pk, w - 2 * x) for pk in packs)
            self._max_scroll = max(0, content - (bottom - top))
            self._scroll = max(0, min(self._scroll, self._max_scroll))
            self._list_view = (top, bottom)
            self._painted_details = []
            self._painted_cautions = []
            self._painted_paths = []
            p.save()
            p.setClipRect(QRectF(0, top, w, bottom - top))
            y = top - self._scroll
            for pk in packs:
                color = SEVERITY_COLORS.get(pk.get("severity", "white"),
                                            SEVERITY_COLORS["white"])
                p.setPen(color)
                p.drawText(QRectF(x, y, col_status - x, step), flags,
                           str(pk.get("name", pk.get("id", ""))))
                p.drawText(QRectF(col_status, y, col_detail - col_status, step), flags,
                           str(pk.get("status", "")))
                dw = w - col_detail - x
                detail = fit_detail(pk, p.fontMetrics(), dw)
                self._painted_details.append(detail)
                p.drawText(QRectF(col_detail, y, dw, step), flags, detail)
                y += step
                path = pack_path(pk.get("kind"), self.data_root)
                if path:
                    y = self._paint_path(p, x, y, w - 2 * x, path)
                    p.setFont(self.font)
                if pk.get("caution"):
                    y = self._paint_caution(p, x, y, w - 2 * x, pk["caution"])
            p.restore()
            if self._max_scroll:
                self._paint_scrollbar(p, w - x * 0.5, top, bottom, content)
            self._pack_span = (top, min(y, bottom))    # message line, tests

        if self.message:
            p.setFont(self.font)
            p.setPen(SEVERITY_COLORS["white"])
            # Below the pack list when the list reaches the usual message line
            # (a long list under the panel-change banner), so it never paints
            # over a row.
            my = h * 0.74
            if self._pack_span is not None and self.status and self.status.get("ok"):
                my = max(my, self._pack_span[1])
            self._message_y = my
            p.drawText(QRectF(x, my, w - 2 * x, self.row_h), flags, self.message)

    def _small_font(self):
        """The dim second-line font: the path and caution lines."""
        f = QFont(self.font)
        f.setPixelSize(max(1, qRound(self.font.pixelSize() * 0.8)))
        return f

    def _path_step(self):
        return qRound(self.row_h * 0.8)

    def _row_height(self, pk, width):
        """The height one pack row takes: the row, its path line, and its
        caution wrapped to *width*."""
        hgt = self.row_h
        if pack_path(pk.get("kind"), self.data_root):
            hgt += self._path_step()
        if pk.get("caution"):
            wrap = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
                       | Qt.TextFlag.TextWordWrap)
            hgt += QFontMetrics(self._small_font()).boundingRect(
                0, 0, int(width), 10000, wrap, pk["caution"]).height()
        return hgt

    def _paint_path(self, p, x, y, width, path):
        """A pack row's install path (DATAPATH1), on its own line under the
        row in the dim second-line font, indented under the name. Elided in
        the middle when too long, so the root and the file both stay.
        Returns the y below it."""
        indent = qRound(self.row_h * 0.5)
        rect = QRectF(x + indent, y, width - indent, self._path_step())
        p.setFont(self._small_font())
        p.setPen(_DIM)
        text = p.fontMetrics().elidedText(path, Qt.TextElideMode.ElideMiddle,
                                          int(rect.width()))
        p.drawText(rect, int(Qt.TextFlag.TextSingleLine | Qt.AlignmentFlag.AlignLeft
                             | Qt.AlignmentFlag.AlignTop), text)
        self._painted_paths.append((text, rect))
        return y + self._path_step()

    def _paint_scrollbar(self, p, cx, top, bottom, content):
        """A thin thumb at the right margin showing where the list is
        scrolled, so a builder knows there are rows below."""
        view = bottom - top
        if view <= 0 or content <= 0:
            return
        thumb = max(self.row_h, view * view / content)
        ty = top + (view - thumb) * (self._scroll / self._max_scroll)
        bw = max(3.0, self.row_h * 0.15)
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(60, 70, 80))
        p.drawRoundedRect(QRectF(cx - bw / 2, top, bw, view), bw / 2, bw / 2)
        p.setBrush(_DIM)
        p.drawRoundedRect(QRectF(cx - bw / 2, ty, bw, thumb), bw / 2, bw / 2)
        p.restore()

    # --- list scrolling ---
    def scroll_list(self, dy):
        """Scroll the pack list by *dy* px (positive: later rows up)."""
        new = max(0, min(self._max_scroll, self._scroll + dy))
        if new != self._scroll:
            self._scroll = new
            self.update()

    def mousePressEvent(self, event):
        if self.mode == "status" and self._max_scroll:
            self._drag = (event.position().y(), self._scroll)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag is not None:
            y0, s0 = self._drag
            self.scroll_list(s0 + (y0 - event.position().y()) - self._scroll)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag = None
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        if self.mode == "status":
            self.scroll_list(-event.angleDelta().y() / 120 * self.row_h)
        event.accept()

    def _paint_caution(self, p, x, y, width, text):
        """A pack row's caution (the VFR charts' FAA text), wrapped under
        the row in a smaller dim font. Returns the y below it."""
        p.save()
        p.setFont(self._small_font())
        p.setPen(_DIM)
        wrap = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
                   | Qt.TextFlag.TextWordWrap)
        r = p.fontMetrics().boundingRect(0, 0, int(width), 10000, wrap, text)
        rect = QRectF(x, y, width, r.height())
        p.drawText(rect, wrap, text)
        p.restore()
        self._painted_cautions.append((text, rect))
        return y + r.height()

    def _paint_banner(self, p, block):
        """Amber panel-change banner (CERT17). Returns the y the pack list
        starts at below it."""
        r = self._banner_rect
        amber = SEVERITY_COLORS["amber"]
        p.setPen(amber)
        p.setBrush(QColor(amber.red(), amber.green(), amber.blue(), 40))
        p.drawRoundedRect(r, 6, 6)
        p.setBrush(Qt.BrushStyle.NoBrush)
        title, body = panel_change_text(block)
        pad = self.row_h * 0.4
        text_w = self.btn_ack.x() - r.x() - 2 * pad
        bold = QFont(self.font)
        bold.setBold(True)
        p.setFont(bold)
        p.drawText(QRectF(r.x() + pad, r.y() + pad * 0.5, text_w, self.row_h),
                   int(Qt.TextFlag.TextSingleLine | Qt.AlignmentFlag.AlignLeft
                       | Qt.AlignmentFlag.AlignVCenter), title)
        p.setFont(self.font)
        p.setPen(SEVERITY_COLORS["white"])
        p.drawText(QRectF(r.x() + pad, r.y() + pad * 0.5 + self.row_h, text_w,
                          r.height() - self.row_h - pad),
                   int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft
                       | Qt.AlignmentFlag.AlignTop), body)
        return qRound(r.bottom() + self.row_h * 0.25)


class DataAnnunciation(QWidget):
    """A small, persistent 'DATA' flag for the flight (PFD) view.

    Subtle by design: amber when any installed navdata is expired or a config
    pull's panel change is waiting to be acknowledged, white when expiring
    soon or missing, and **hidden** when everything is current (or no updater
    is present) so a healthy display is never cluttered. Tapping it jumps to
    the Data Status screen.
    """

    def __init__(self, parent=None, font_family="DejaVu Sans Condensed",
                 status_path=DEFAULT_STATUS_PATH, target_screen="DataStatus",
                 font_percent=None):
        super().__init__(parent)
        self.font_family = font_family
        # Font size: a multiplier on the height-derived flag text (pyEfis
        # #232). The 8 px legibility floor stays; "DATA" is drawn clipped to
        # the flag's rect, so text at the floor in a tiny flag truncates
        # rather than spilling over the PFD around it.
        self.font_percent = font_percent
        self.status_path = os.path.expanduser(status_path)
        self.target_screen = target_screen
        self.status = None
        self.font = QFont(font_family)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.reload)
        self._timer.start(60_000)
        self.reload()

    def reload(self):
        self.status = load_status(self.status_path)
        self.update()

    def showEvent(self, event):
        self.reload()
        super().showEvent(event)

    def mousePressEvent(self, event):
        from pyefis import hmi
        if getattr(hmi, "actions", None) is not None:
            try:
                hmi.actions.trigger("show screen", self.target_screen)
            except Exception as e:
                log.warning("DATA annunciation tap failed: %s", e)

    def resizeEvent(self, event):
        self.font = QFont(self.font_family)
        self.font.setPixelSize(
            max(8, qRound(self.height() * 0.7 * font_scale(self.font_percent))))

    def paintEvent(self, event):
        sev = annunciation_severity(self.status)
        if sev == "none":
            return                      # healthy / no updater -> show nothing
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = SEVERITY_COLORS.get(sev, SEVERITY_COLORS["white"])
        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        pen = p.pen()
        pen.setColor(color)
        p.setPen(pen)
        p.drawRoundedRect(rect, 3, 3)
        p.setFont(self.font)
        p.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), "DATA")
