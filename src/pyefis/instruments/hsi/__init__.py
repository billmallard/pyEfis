#  Copyright (c) 2013 Neil Domalik; 2018-2019 Garrett Herschleb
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

import math
import time

from PyQt6.QtGui import *
from PyQt6.QtCore import *
from PyQt6.QtWidgets import *


from pyefis import common
import pyavtools.fix as fix
from pyefis import common
from pyefis.instruments import helpers
from pyefis.instruments import conditions
from pyefis.instruments import edit_focus
from pyefis.screens import instrument_table
from pyefis import display_metrics

# TODO: Add CDI and Glide Slope indicators and tick marks but make them
#       configurable.

#: Gap held between the compass rose and the widget edge, in px. Named because
#: the drop-shadow clearance below has to know how much room already exists
#: before reserving any more (pyEfis#158) -- the two must not drift apart.
ROSE_EDGE_MARGIN = 5.0
#: Width of the rose's rim glow, as a fraction of the rose's own radius --
#: about 10 px at the panel sizes this instrument is flown at. Deliberately NOT
#: helpers.SHADOW_BLUR_RATIO: that one is a fraction of the label font, which
#: is right for the readout boxes (they are font-sized) and wrong for the rose
#: (it is widget-sized). See the reservation in resizeEvent.
ROSE_GLOW_WIDTH_RATIO = 0.06
#: Peak opacity of the rim glow, at the disc's own edge, fading to nothing over
#: ROSE_GLOW_WIDTH_RATIO by helpers.RIM_GLOW_FALLOFF. Kept separate from
#: helpers.SHADOW_ALPHA, which the readout boxes share: those are small shapes
#: read at close range, the rose is a large disc read at a glance, and the two
#: do not want the same strength.
ROSE_SHADOW_ALPHA = 0.45
#: The grey an old or bad input's symbol takes (HSI-FAIL-001's "grey"), the
#: map and nav_status's bad / stale grey.
_DEGRADED_GREY = "#808080"
#: Knob steps for the HDG / CRS readouts (pyEfis #309): inner ring fine, outer
#: ring coarse, in degrees.
EDIT_FINE_DEG = 1
EDIT_COARSE_DEG = 10
#: Smallest touch target for an editable readout, in millimetres on the glass
#: (half an inch, a gloved fingertip). A drawn box smaller than this is grown
#: to it for hit-testing only.
EDIT_TOUCH_MM = 12.7
#: The FIX key the CRS readout edits for each NAVSRC (0=NAV1, 1=NAV2). GPS (2)
#: has no entry: its course is the active flight-plan leg (GPSCRS), not
#: pilot-set. COURSE itself is never written -- it is the output of
#: fix-gateway's NAVSRC select (connections/compute.yaml), which would
#: overwrite a direct write on its next run.
CRS_EDIT_KEYS = {0: "NAV1CRS", 1: "NAV2CRS"}
#: Bearing TO the station for each NAVSRC: what a push on CRS centres the CDI
#: on (course = bearing to station gives a centred needle with TO).
CRS_CENTRE_KEYS = {0: "VOR1BRG", 1: "VOR2BRG"}
#: GPS OBS (OBS3, AER-6086). While the flight-plan engine is in OBS
#: (FPLSTATE = 4, fix-gateway OBS2) and the CDI is on the internal plan, the
#: CRS knob sets the OBS course by sending ``FPLCMD OBS <deg>``: there is no
#: course key to write, the engine owns the course and publishes it back as
#: FPLCRS. Outside OBS, CRS stays read-only on GPS (TK2).
FPLSTATE_OBS = 4
#: Shortest gap between two OBS commands, in milliseconds. A knob spin sends
#: at most one command per gap, and the last value always goes out when the
#: gap ends, so the engine ends on the course the readout shows.
OBS_SEND_INTERVAL_MS = 250
#: Bearing TO the active waypoint (magnetic, fix-gateway's compute from
#: WPLAT/WPLON): what a push on CRS in OBS syncs the course to (G1000 p.62).
OBS_CENTRE_KEY = "GPSBRG"
#: NAVSRC values (fix-gateway ``database/ahrs.yaml``, range 0..3). Each value
#: is either a NAV radio (its slot: NAV1, NAV2), drawn in the VOR/LOC colour
#: and labelled VOR/LOC/VLOC with the slot digit, or a GPS, drawn in the GPS
#: colour under its own label. 3 is GPS2, as the database's own comment
#: reserves it (ENUM2, Bill 2026-11-24): before this the first GPS2 would have
#: been annunciated "VLOC4" in green, as a radio. Nothing writes 3 yet.
#: tests/instruments/hsi/test_source_enums.py reads these from source and
#: fails when a value in the gateway's range is in neither table.
NAVSRC_NAV_SLOTS = {0: 1, 1: 2}
NAVSRC_GPS_LABELS = {2: "GPS", 3: "GPS2"}
#: BRG1SRC / BRG2SRC values (same database, range 0..4) as the bearing-source
#: annunciation names; the two selectors share NAVSRC's numbering for 0..3,
#: and 4 is ADF1 (roadmap 9.1's ADF block), named "ADF" on the glass (ADF2).
#: VOR1, VOR2 and ADF are drawn as needles on this display (HSIBRG4, and the
#: bearing#_source installation option), but every value in range has a
#: name (ENUM2).
BRGSRC_LABELS = {0: "VOR1", 1: "VOR2", 2: "GPS", 3: "GPS2", 4: "ADF"}
#: BRGnSRC value of the ADF (ADF1BRG). Never a NAVSRC value: an ADF has no
#: course and no deviation, so it never drives the CDI.
BRGSRC_ADF = 4
#: ADF1MODE values (roadmap 9.1): 0 OFF, 1 ANT, 2 ADF, 3 BFO. ANT and OFF
#: measure no bearing.
ADFMODE_OFF, ADFMODE_ANT = 0, 1


class HSI(QGraphicsView):
    def __init__(self, parent=None, font_size=15, font_percent=None, fg_color=Qt.GlobalColor.white, bg_color=Qt.GlobalColor.black, gsi_enabled=False, cdi_enabled=False, font_family="DejaVu Sans Condensed"):
        super(HSI, self).__init__(parent)
        self.setStyleSheet("background-color: rgba(0, 0, 0, 0%); border: 0px")
        self.font_family = font_family
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.font_percent = None
        if font_percent:
            self.font_percent = font_percent
            font_size = qRound(self.font_percent * self.width())
        self.fontSize = font_size
        self.tickSize = self.fontSize * 0.7
        self.fg_color = fg_color
        self.bg_color = bg_color
        # Compass-disc fill opacity, percent: 100 = solid face (default), 0 =
        # transparent so the SVS/PFD behind shows through the circle. This fills
        # the round compass disc, not the rectangular widget box.
        self.bg_opacity = 100
        # Selected-course pointer colour (the triangle driven by COURSE). With
        # source_auto_color on (default), this magenta is used for a GPS source
        # and vloc_color (green) for a VOR/LOC source, selected by NAVSRC
        # (2=GPS, 0/1=NAV). Off -> the pointer is always course_color.
        self.course_color = "#ff00ff"
        self.source_auto_color = True
        self.vloc_color = "#00ff00"
        # Nav-source annunciation: a small "GPS" / "VLOC1" / "VLOC2" label on the
        # rose face, coloured to match the source. Refined to VOR/LOC when NAVTYPE
        # is published. On by default.
        self.source_label_enabled = True
        # CDI/GSI deviation-needle colour + width.
        self.needle_color = "#ffff00"
        self.needle_width = 3
        # Garmin-style heading bug (cyan): a marker that scrolls to the selected
        # heading from the HEADBUG FIX key. Off by default -- not every panel
        # publishes a selected heading (a MAVLink trim/cruise autopilot has
        # none), so enable it in the editor once a source exists.
        self.heading_bug_enabled = False
        self.heading_bug_color = "#00ffff"
        # GPS ground-track diamond (magenta): a marker on the rose at the current
        # magnetic GPS ground track (TRACKM). Garmin shows it whenever there is a
        # valid track. Gated on ground speed (GPS track is meaningless near zero
        # groundspeed) -- shown only at or above track_min_speed kt. On by
        # default; it self-hides when TRACKM/GS are absent, stale, or below the
        # speed gate, so it is safe on panels without a GPS track source.
        self.track_indicator_enabled = True
        self.track_color = "#ff00ff"
        self.track_min_speed = 5.0
        # Turn-rate trend (ATT1b): a Garmin-style arc from the lubber line to
        # the heading the aircraft will reach in TURN_TREND_SECONDS at the
        # present rate of turn (ROT), with fixed marks at half and standard
        # rate. Screen-fixed at the lubber, so it reads the same on any card
        # heading. On by default; it self-hides when ROT is absent, old, bad
        # or failed, so it is safe on panels without a turn-rate source.
        self.turn_rate_enabled = True
        self.turn_rate_color = "#ff00ff"
        self.gsi_enabled = gsi_enabled
        self.cdi_enabled = cdi_enabled
        # P5a redesign option defaults (must match the InstrumentSpec Prop
        # defaults; the screenbuilder overrides these from the config).
        self.center_symbol = "aircraft"   # ownship glyph; 'none' hides
        self.readout_layout = "top_panel"  # top_panel | corners | split | none
        self.numeral_scale = 1.5           # rose numeral size multiplier
        self.depth_rings = False           # faint inner rings (off by default)
        # Soft drop shadow on the static elements -- rose disc, readout panel,
        # and (once #140 lands) the nav-source tab -- via the shared
        # helpers.SHADOW_* tokens (AER-392 / pyEfis#142). Off by default, same
        # as depth_rings above.
        self.shadow_enabled = False
        # Compass orientation (P5b.3). north_up/heading_up/track_up all render the
        # existing full-360 rotating rose UNCHANGED (their distinct behaviours are
        # a separate item; today the single rotating card serves all three). "arc"
        # selects a PARALLEL paint path (_paint_arc): the forward ~120 sector
        # spread across the width at an expanded angular scale, decluttered of the
        # rear rose. Default heading_up = today's behaviour.
        self.orientation = "heading_up"
        # HSI bearing pointers (P5b.2): two RMI-style needles (BRG1/BRG2), each
        # pointing to a station. Each has one fixed source (HSIBRG4): pointer 1
        # is VOR1 (pairs with NAV1), pointer 2 is VOR2 (NAV2), written to
        # BRG1SRC/BRG2SRC when the pilot turns it on. GPS is not a bearing
        # source here; it shows only as the CDI. bearingN_enabled is the layout
        # switch that makes a pointer available at all (not every panel has a
        # bearing source). Every needle is drawn in bearing_color (cyan): source
        # colour belongs to the CDI alone (HSI-COLOR-001, HSIBRG1), so a bearing
        # needle never reads as a second course pointer.
        self.bearing1_enabled = False
        self.bearing2_enabled = False
        self.bearing_color = "#00ffff"
        # Each pointer's one source is an installation option (ADF2, Bill
        # 2026-11-27): pointer 1 is vor1 or adf1, pointer 2 is vor2 or adf1.
        # The common legacy panel, one NAV and one ADF, sets
        # bearing2_source: adf1. The tab cycle is unchanged (HSIBRG4).
        self.bearing1_source = "vor1"
        self.bearing2_source = "vor2"
        # navaids.sqlite, for the ident of the NDB an ADF pointer is tuned to
        # (ndb_ident.py). Empty: the ADF readout shows no ident.
        self.navaid_db_path = ""
        # List for tick mark visibility, Top, Bottom, Right, Left
        self.visiblePointers = [True, True, True, True]

        self._CdiOld = True
        self._CdiBad = True
        self._CdiFail = True

        self._GsiOld = True
        self._GsiBad = True
        self._GsiFail = True

        self._CourseOld = True
        self._CourseBad = True
        self._CourseFail = True

        self._HeadOld = True
        self._HeadBad = True
        self._HeadFail = True

        self._courseDeviation = 0
        self._glideSlopeIndicator = 0
        self.labels = list()

        self.item = fix.db.get_item("COURSE")
        self._courseSelect = self.item.value
        self.item.valueChanged[float].connect(self.setCoursePointer)
        self.item.oldChanged[bool].connect(self.setCourseOld)
        self.item.badChanged[bool].connect(self.setCourseBad)
        self.item.failChanged[bool].connect(self.setCourseFail)
        self.setCourseOld(self.item.old)
        self.setCourseBad(self.item.bad)
        self.setCourseFail(self.item.fail)

        if self.cdi_enabled:
            self.cdidb = fix.db.get_item("CDI")
            self._courseDeviation = self.cdidb.value
            self.cdidb.valueChanged[float].connect(self.setCdi)
            self.cdidb.oldChanged[bool].connect(self.setCdiOld)
            self.cdidb.badChanged[bool].connect(self.setCdiBad)
            self.cdidb.failChanged[bool].connect(self.setCdiFail)
            self.setCdiOld(self.cdidb.old)
            self.setCdiBad(self.cdidb.bad)
            self.setCdiFail(self.cdidb.fail)
        else:
            self._CdiOld = False
            self._CdiBad = False
            self._CdiFail = False
        if self.gsi_enabled:
            self.gsidb = fix.db.get_item("GSI")
            self._glideSlopeIndicator = self.gsidb.value
            self.gsidb.valueChanged[float].connect(self.setGsi)
            self.gsidb.oldChanged[bool].connect(self.setGsiOld)
            self.gsidb.badChanged[bool].connect(self.setGsiBad)
            self.gsidb.failChanged[bool].connect(self.setGsiFail)
            self.setGsiOld(self.gsidb.old)
            self.setGsiBad(self.gsidb.bad)
            self.setGsiFail(self.gsidb.fail)
        else:
            self._GsiOld = False
            self._GsiBad = False
            self._GsiFail = False

        self.head = fix.db.get_item("HEAD")
        self._heading = self.head.value
        self.head.valueChanged[float].connect(self.setHeading)
        self.head.oldChanged[bool].connect(self.setHeadOld)
        self.head.badChanged[bool].connect(self.setHeadBad)
        self.head.failChanged[bool].connect(self.setHeadFail)
        self.setHeadFail(self.head.fail)
        self.setHeadOld(self.head.old)
        self.setHeadBad(self.head.bad)
        self.setHeadFail(self.head.fail)

        # Heading-bug source (HEADBUG). Subscribe always (like CDI/GSI); the
        # marker is only drawn when heading_bug_enabled. Guarded so a database
        # without the key can't break construction.
        # Its quality follows HSI-FAIL-001 (INS5, AER-6588): old or bad greys
        # the bug and the HDG readout, fail removes the bug and dashes the
        # readout. An absent key has no bug to draw, so it starts clean.
        self._hdgBug = 0.0
        self._HdgBugOld = False
        self._HdgBugBad = False
        self._HdgBugFail = False
        self.hdg_bug_item = None
        try:
            self.hdgbugdb = fix.db.get_item("HEADBUG")
            self._hdgBug = self.hdgbugdb.value or 0.0
            self.hdgbugdb.valueChanged[float].connect(self.setHdgBug)
            self.hdgbugdb.oldChanged[bool].connect(self.setHdgBugOld)
            self.hdgbugdb.badChanged[bool].connect(self.setHdgBugBad)
            self.hdgbugdb.failChanged[bool].connect(self.setHdgBugFail)
            self._HdgBugOld = self.hdgbugdb.old
            self._HdgBugBad = self.hdgbugdb.bad
            self._HdgBugFail = self.hdgbugdb.fail
        except Exception:
            self.hdgbugdb = None

        # Touch-select + knob edit of the HDG and CRS readouts (pyEfis #309):
        # touching one gives it edit focus through the screen's
        # EncoderController (pyEfis #308). On by default; a panel opts out.
        self.touch_edit = True
        self.enc_has_outer = False
        self._edit_field = None     # "hdg" | "crs" while one holds focus
        self._edit_pending = None   # the field a touch is asking to focus
        self._edit_item = None      # the FIX item the focused field writes
        self._edit_rects = {}       # field -> (box, marks rect, marks bounds)
        # GPS OBS course edit (OBS3): the course the knob has reached, the
        # last one sent, and the send-rate gate (OBS_SEND_INTERVAL_MS).
        self._obs_edit = False
        self._obs_value = None
        self._obs_sent = None
        self._obs_sent_at = None
        self._obs_clock = time.monotonic
        self._obs_timer = QTimer(self)
        self._obs_timer.setSingleShot(True)
        self._obs_timer.timeout.connect(self._obs_flush)

        # GPS ground track (TRACK) + ground speed (GS) for the track diamond.
        # Subscribe always (the marker is drawn only when enabled); guarded so a
        # database without these keys can't break construction -- the diamond
        # then simply never shows. GS gates the marker by speed; if there is no
        # GS source the gate is skipped (track shown whenever valid).
        self._track = 0.0
        self._gs = 0.0
        self._TrackOld = True
        self._TrackBad = True
        self._TrackFail = True
        # GS quality gates the diamond with TRACKM's (HSI-FAIL-001): a stale or
        # invalid ground speed cannot vouch for the speed gate.
        self._GsOld = False
        self._GsBad = False
        self._GsFail = False
        self.track_item = None
        try:
            self.trackdb = fix.db.get_item("TRACKM")
            self._track = self.trackdb.value or 0.0
            self.trackdb.valueChanged[float].connect(self.setTrack)
            self.trackdb.oldChanged[bool].connect(self.setTrackOld)
            self.trackdb.badChanged[bool].connect(self.setTrackBad)
            self.trackdb.failChanged[bool].connect(self.setTrackFail)
            self._TrackOld = self.trackdb.old
            self._TrackBad = self.trackdb.bad
            self._TrackFail = self.trackdb.fail
        except Exception:
            self.trackdb = None
        try:
            self.gsdb = fix.db.get_item("GS")
            self._gs = self.gsdb.value or 0.0
            self.gsdb.valueChanged[float].connect(self.setGs)
            self.gsdb.oldChanged[bool].connect(self.setGsOld)
            self.gsdb.badChanged[bool].connect(self.setGsBad)
            self.gsdb.failChanged[bool].connect(self.setGsFail)
            self._GsOld = self.gsdb.old
            self._GsBad = self.gsdb.bad
            self._GsFail = self.gsdb.fail
        except Exception:
            self.gsdb = None
        # Rate of turn (ROT, deg/s, + = right) for the turn-rate trend. Starts
        # failed so an absent key hides the trend; guarded like TRACKM/GS.
        self._rot = 0.0
        self._RotOld = True
        self._RotBad = True
        self._RotFail = True
        try:
            self.rotdb = fix.db.get_item("ROT")
            self._rot = self.rotdb.value or 0.0
            self.rotdb.valueChanged[float].connect(self.setRot)
            self.rotdb.oldChanged[bool].connect(self.setRotOld)
            self.rotdb.badChanged[bool].connect(self.setRotBad)
            self.rotdb.failChanged[bool].connect(self.setRotFail)
            self._RotOld = self.rotdb.old
            self._RotBad = self.rotdb.bad
            self._RotFail = self.rotdb.fail
        except Exception:
            self.rotdb = None

        # Selected nav source (NAVSRC: 0=NAV1, 1=NAV2, 2=GPS) for source-based
        # colouring of the course pointer + CDI (magenta GPS / green VLOC).
        # Subscribed defensively; absent source -> _navsrc stays None and the
        # static colours are used.
        self._navsrc = None
        try:
            self.navsrcdb = fix.db.get_item("NAVSRC")
            self._navsrc = self.navsrcdb.value
            self.navsrcdb.valueChanged[float].connect(self.setNavsrc)
        except Exception:
            self.navsrcdb = None
        # Active source kind (NAVTYPE: 0=GPS, 1=VOR, 2=LOC, 3=LOC-BC) refines the
        # source label (VOR1/LOC1 vs the NAVSRC-only VLOC1). Defensive; absent ->
        # the label falls back to GPS/VLOCn from NAVSRC alone.
        self._navtype = None
        try:
            self.navtypedb = fix.db.get_item("NAVTYPE")
            self._navtype = self.navtypedb.value
            self.navtypedb.valueChanged[float].connect(self.setNavtype)
        except Exception:
            self.navtypedb = None
        # Supplemental source (NAVSUPP: 1 = the selected NAV slot's receiver is
        # supplemental, not certified -- the SDR receiver, fix-gateway SDRVOR3).
        # The gateway's source plugin says so; the HSI never infers it from a
        # frequency or a config. Defensive; absent (an older gateway) or 0 ->
        # nothing is drawn and the HSI is pixel-identical to before.
        self._navsupp = None
        try:
            self.navsuppdb = fix.db.get_item("NAVSUPP")
            self._navsupp = self.navsuppdb.value
            self.navsuppdb.valueChanged[float].connect(self.setNavsupp)
        except Exception:
            self.navsuppdb = None
        # Glideslope/glidepath validity for the selected source (GSV: 1 = GS
        # present, 0 = none). A VOR has no glideslope, so GSV=0 hides the GS
        # needle while the lateral CDI stays. Defensive; absent -> the GS shows
        # on its own quality, preserving behaviour where GSV is not published.
        self._gsv = None
        try:
            self.gsvdb = fix.db.get_item("GSV")
            self._gsv = self.gsvdb.value
            self.gsvdb.valueChanged[float].connect(self.setGsv)
        except Exception:
            self.gsvdb = None
        # Lateral guidance validity for the selected source (CDIV: 1 = the radio
        # is receiving lateral guidance, 0 = none). A localizer tuned but not
        # received otherwise draws a centred bar from no signal (fix-gateway#20);
        # CDIV=0 removes the bar and raises the NAV flag. Defensive, like GSV;
        # absent -> the CDI shows on its own quality, as on an older gateway.
        self._cdiv = None
        try:
            self.cdivdb = fix.db.get_item("CDIV")
            self._cdiv = self.cdivdb.value
            self.cdivdb.valueChanged[float].connect(self.setCdiv)
        except Exception:
            self.cdivdb = None
        # Flight-plan engine state (FPLSTATE, 4 = OBS) and the GPS guidance
        # source (GPSSRC, 0 = internal plan): together they say whether the
        # CRS knob sets a GPS OBS course (OBS3). Defensive; absent FPLSTATE
        # (an older gateway) -> CRS stays read-only on GPS, as before.
        self._fplstate = None
        try:
            self.fplstatedb = fix.db.get_item("FPLSTATE")
            self._fplstate = self.fplstatedb.value
            self.fplstatedb.valueChanged[self.fplstatedb.dtype].connect(self.setFplstate)
        except Exception:
            self.fplstatedb = None
        self._gpssrc = None
        try:
            self.gpssrcdb = fix.db.get_item("GPSSRC")
            self._gpssrc = self.gpssrcdb.value
            self.gpssrcdb.valueChanged[self.gpssrcdb.dtype].connect(self.setGpssrc)
        except Exception:
            self.gpssrcdb = None
        # VOR TO/FROM for the selected source (TOFROM: 0=off/flag, 1=TO, 2=FROM).
        # Drawn as a triangle on the course line; hidden when 0 (LOC/GPS or no
        # signal). Defensive; absent -> not shown.
        self._tofrom = 0
        try:
            self.tofromdb = fix.db.get_item("TOFROM")
            self._tofrom = self.tofromdb.value or 0
            self.tofromdb.valueChanged[float].connect(self.setTofrom)
        except Exception:
            self.tofromdb = None

        # Bearing pointers (P5b.2): BRG1/BRG2 needle bearings + BRG1SRC/BRG2SRC
        # source selectors. Subscribed defensively (like TRACKM/NAVSRC) so a
        # database without the keys can't break construction -- the needle then
        # simply never shows. Per-pointer quality flags gate visibility
        # (HSI-FAIL-001) alongside the heading flag (HSI-ANN-001).
        self._brg = {1: 0.0, 2: 0.0}
        self._brgOld = {1: True, 2: True}
        self._brgBad = {1: True, 2: True}
        self._brgFail = {1: True, 2: True}
        self._brgSrc = {1: None, 2: None}
        # Pilot's run-time selection (HSIBRG1): an available pointer is Off
        # until the pilot steps it on with the BRG tab or a corner label,
        # Garmin-style. Held here, not on the bus: whether this display draws
        # a needle is presentation, and BRGnSRC keeps meaning "which source".
        # The tab steps the pair through NONE, BRG 1, BRG 2, BOTH (HSIBRG4).
        self._brgOn = {1: False, 2: False}
        self._brg_tab_rect = None
        self.brgdb = {1: None, 2: None}
        self.brgsrcdb = {1: None, 2: None}
        for _n in (1, 2):
            try:
                _it = fix.db.get_item("BRG%d" % _n)
                self.brgdb[_n] = _it
                self._brg[_n] = _it.value or 0.0
                self._brgOld[_n] = _it.old
                self._brgBad[_n] = _it.bad
                self._brgFail[_n] = _it.fail
                _it.valueChanged[float].connect(
                    lambda v, n=_n: self._setBrg(n, v))
                _it.oldChanged[bool].connect(
                    lambda b, n=_n: self._setBrgOld(n, b))
                _it.badChanged[bool].connect(
                    lambda b, n=_n: self._setBrgBad(n, b))
                _it.failChanged[bool].connect(
                    lambda b, n=_n: self._setBrgFail(n, b))
            except Exception:
                self.brgdb[_n] = None
            try:
                _si = fix.db.get_item("BRG%dSRC" % _n)
                self.brgsrcdb[_n] = _si
                self._brgSrc[_n] = _si.value
                _si.valueChanged[float].connect(
                    lambda v, n=_n: self._setBrgSrc(n, v))
            except Exception:
                self.brgsrcdb[_n] = None
        # The ADF receiver's tuned frequency and mode (roadmap 9.1's ADF
        # block), for an ADF pointer's readout, and the position the NDB
        # ident is looked up from. Defensive: absent keys leave the readout
        # with dashes for the frequency and no ident.
        self.adffreqdb = self.adfmodedb = None
        self._latdb = self._londb = None
        for _attr, _key, _watch in (("adffreqdb", "ADF1FREQ", True),
                                    ("adfmodedb", "ADF1MODE", True),
                                    ("_latdb", "LAT", False),
                                    ("_londb", "LONG", False)):
            try:
                _it = fix.db.get_item(_key)
            except Exception:
                continue
            setattr(self, _attr, _it)
            if _watch:
                # Value and flags, through the shared helper (ARCHG4): a
                # frequency or mode change, or its loss, repaints the readout.
                conditions.connect_item(_it, self._adf_changed)
        self._ndb_lookup = None
        self._ndb_lookup_path = None
        self._ndb_ident_cache = (None, "")

        self._showCDI = not self.isOld()
        self._showGSI = not self.isOld()
        self._showHdgFlag = False
        self._showNavFlag = False
        self._showGsFlag = False
        self.cardinal = ["N", "E", "S", "W"]
        self.course_pointer = None
        self.myparent = parent
        self.update_period = None

    def getRatio(self):
        # Return X for 1:x specifying the ratio for this instrument
        return 1

    def resizeEvent(self, event):
        if self.font_percent:
            self.fontSize = qRound(self.font_percent * self.width())
        self.tickSize = self.fontSize * 0.7
        self.scene = QGraphicsScene(0, 0, self.width(), self.height())
        self.cx = self.width() / 2.0
        self.cy = self.height() / 2.0
        self.r = self.height() / 2.0 - ROSE_EDGE_MARGIN
        # Readout gutter (P5a iter4b): layouts that place a single sectioned
        # readout panel OUTSIDE the rose shrink + shift the rose to open room.
        # Everything downstream derives from cx/cy/r, so the whole instrument
        # follows (Bill 2026-08-02).
        self._gutter = 0.0
        _rl = getattr(self, "readout_layout", "top_panel")
        if _rl in ("top_panel", "split"):
            self._gutter = self.height() * 0.16
            self.r = (min(self.width(), self.height() - self._gutter) / 2.0
                      - ROSE_EDGE_MARGIN)
            self.cy = self._gutter + (self.height() - self._gutter) / 2.0
        # Reserve clearance for the rose's rim glow (AER-392, corrected for
        # pyEfis#158, then re-cut as a gradient here). The history is worth
        # keeping, because both mistakes are easy to make again:
        #
        #  * the blur came from self.fontSize. SHADOW_BLUR_RATIO is calibrated
        #    for the readout boxes, whose size genuinely tracks the label font.
        #    The rose does not: it is a ~160px-radius disc sized by the widget.
        #    A font-derived blur came out at ~1.75px, which cannot read against
        #    a shape that large -- and was still invisible at 8x the font.
        #  * the clearance reserved was blur * SHADOW_CANVAS_PAD_RATIO, the
        #    BAKE CANVAS pad (room for a Gaussian to resolve before the QImage
        #    edge), not anything the glow could use on screen. That surrendered
        #    5.2px of radius -- 6.3% of the rose's AREA -- and ignored the
        #    ROSE_EDGE_MARGIN already in hand. It was the only visible effect
        #    of ticking the option.
        #
        # The glow is now a radial gradient rather than a blurred bake, so its
        # width is exact: ROSE_GLOW_WIDTH_RATIO IS how far it reaches, with no
        # Gaussian tail to estimate. Reserve only the part ROSE_EDGE_MARGIN
        # does not already cover -- 0px when shadows are off, and typically
        # still 0px when they are on, since the margin absorbs a ~5px glow at
        # normal panel sizes.
        self._rose_glow_width = 0.0
        if getattr(self, "shadow_enabled", False):
            self._rose_glow_width = self.r * ROSE_GLOW_WIDTH_RATIO
            self.r -= max(0.0, self._rose_glow_width - ROSE_EDGE_MARGIN)
        self.cdippw = self.r * 0.5
        self.gsipph = self.r * 0.5

        # Compass-disc background fill, behind the rose (z=-1), honouring
        # bg_opacity: a solid face by default (1.0), or transparent (0.0) so the
        # SVS/PFD behind the round instrument shows through. Drawn as a scene
        # item (not drawBackground) so it is rendered fresh and isn't subject to
        # the view's background caching.
        _op = max(0.0, min(1.0, float(getattr(self, "bg_opacity", 100)) / 100.0))
        if _op > 0.0:
            _disc = QColor(self.bg_color)
            _disc.setAlphaF(_op)
            # Rose rim glow (AER-392 -> AER-439 -> pyEfis#158 -> here). A
            # symmetric, zero-offset black halo around the disc: it reads as a
            # drop shadow cast from an infinitely distant light source, which
            # is the intended look. It is also the ONLY shadow that can be
            # correct here, because this item is captured by the rose bake
            # (_rose_image, then pre-rotated per heading by
            # _rotated_rose_image) -- an offset one would make the implied
            # light appear to orbit as the card turns (AER-392 gotcha #1).
            #
            # Drawn as a radial gradient rather than a blurred silhouette
            # bake. The bake could not hit a stated width or opacity: a
            # Gaussian step edge lands at only ~50% of its fill alpha at the
            # shape's edge and trails off far past the nominal blur radius, so
            # the glow came out simultaneously too faint and too diffuse to
            # read (pyEfis#158 follow-up -- it measured ~6% mean contrast and
            # was reported invisible on the bench display). A gradient states
            # the profile outright: ROSE_SHADOW_ALPHA at the disc edge, zero
            # at ROSE_GLOW_WIDTH_RATIO out, shaped by helpers.RIM_GLOW_FALLOFF
            # -- and costs no blur pass.
            #
            # Still its own scene item strictly BEHIND the disc fill (z=-2 vs
            # the fill's z=-1), never a QGraphicsDropShadowEffect on the fill
            # item: Qt's effect draws the item's own possibly-translucent
            # source back over an unpunched halo, which tints the disc
            # interior (AER-439).
            if getattr(self, "shadow_enabled", False):
                _centre = QPointF(self.cx, self.cy)
                _outer = self.r + self._rose_glow_width
                _grad = QRadialGradient(_centre, _outer)
                _edge = self.r / _outer          # the disc's edge, in gradient units
                for _t, _frac in helpers.RIM_GLOW_FALLOFF:
                    _col = QColor(helpers.SHADOW_COLOR)
                    _col.setAlphaF(ROSE_SHADOW_ALPHA * _frac)
                    _grad.setColorAt(_edge + (1.0 - _edge) * _t, _col)
                # Paint the RING only, never the interior. The disc's fill is
                # translucent at any bg_opacity below 100, so a glow painted
                # under the whole disc reads straight through and tints the
                # rose interior -- the defect AER-415 fixed by punching the
                # shape out of its own baked halo. Clipping to an annulus is
                # the same guarantee, stated geometrically: there is nothing
                # inside self.r to read through.
                _ring = QPainterPath()
                _ring.addEllipse(_centre, _outer, _outer)
                _hole = QPainterPath()
                _hole.addEllipse(_centre, self.r, self.r)
                _glowitem = self.scene.addPath(_ring.subtracted(_hole),
                                               QPen(Qt.PenStyle.NoPen),
                                               QBrush(_grad))
                _glowitem.setZValue(-2)
            _bgitem = self.scene.addEllipse(
                self.cx - self.r, self.cy - self.r, self.r * 2.0, self.r * 2.0,
                QPen(Qt.PenStyle.NoPen), QBrush(_disc))
            _bgitem.setZValue(-1)

        # Setup Pens
        compassPen = QPen(QColor(self.fg_color), self.fontSize * 0.02)
        textBrush = QBrush(QColor(self.fg_color))
        nobrush = QBrush()

        _cp = self._course_pointer_color()
        headingPen = QPen(_cp)
        headingBrush = QBrush(_cp)
        headingPen.setWidth(1)


        f = QFont(self.font_family)
        f.setPixelSize(self.fontSize)

        # (count, text) for numerals drawn screen-upright in paintEvent. The
        # scene label items (self.labels) are still built below -- kept for the
        # fail/opacity contract the tests assert -- but hidden during the rose
        # bake so only the upright paintEvent numerals show (Bill 2026-08-02).
        self._rose_labels = []
        # The previous scene, and every label item in it, was freed when
        # self.scene was replaced above. Keeping those items let changeFail()
        # touch freed objects: a second resize, then any fail-flag change,
        # segfaulted the process (G66).
        self.labels = []

        for count in range(0, 360, 5):
            angle = (count) * math.pi / 180.0
            cosa = math.cos(angle)
            sina = math.sin(angle)
            iy1 = -self.r
            # Tick weight + length hierarchy (P5a iter2): 30deg heaviest/longest,
            # 10deg medium, 5deg fine. Gives the rose structure vs one hairline.
            if count % 90 == 0:
                iy2 = -self.r + self.tickSize * 1.25
                _tw = self.fontSize * 0.055
            elif count % 30 == 0:
                iy2 = -self.r + self.tickSize * 1.15
                _tw = self.fontSize * 0.045
            elif count % 10 == 0:
                iy2 = -self.r + self.tickSize
                _tw = self.fontSize * 0.03
            else:
                iy2 = -self.r + self.tickSize * 0.5
                _tw = self.fontSize * 0.018
            tickPen = QPen(QColor(self.fg_color), max(1.0, _tw))
            x1 = (-iy1*sina) + self.cx # (ix*cosa - iy*sina) ix factor removed Since x is 0
            y1 = iy1*cosa + self.cy # (iy*cosa + ix*sina)
            x2 = (-iy2*sina) + self.cx
            y2 = iy2*cosa + self.cy
            self.scene.addLine(x1, y1, x2, y2, tickPen)
            if count % 90 == 0:
                t = self.scene.addSimpleText(self.cardinal[int(count / 90)], f)
                br = t.sceneBoundingRect()
                # Upright numerals (Bill 2026-08-02, Airhart): stay screen-level as
                # the card rotates; position still rotates. Was t.setRotation(count).
                t.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
                t.setPen(compassPen)
                t.setBrush(textBrush)
                iy3 = -self.r + self.tickSize*1.1
                ix3 = -br.width()/2
                x3 = (ix3*cosa - iy3*sina) + self.cx
                y3 = (iy3*cosa + ix3*sina) + self.cy
                t.setPos(x3, y3)
                self.labels.append(t)
                self._rose_labels.append((count, self.cardinal[int(count / 90)]))
            elif count % 30 == 0:
                text = str(int(count / 10))
                t = self.scene.addSimpleText(text, f)
                br = t.sceneBoundingRect()
                # Upright numerals (Bill 2026-08-02, Airhart): stay screen-level as
                # the card rotates; position still rotates. Was t.setRotation(count).
                t.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
                t.setPen(compassPen)
                t.setBrush(textBrush)
                iy3 = -self.r + self.tickSize*1.1
                ix3 = -br.width()/2
                x3 = (ix3*cosa - iy3*sina) + self.cx
                y3 = (iy3*cosa + ix3*sina) + self.cy
                t.setPos(x3, y3)
                self.labels.append(t)
                self._rose_labels.append((count, text))

        # Course pointer (driven by COURSE): the selected-course triangle,
        # coloured by source (magenta GPS / green VLOC) when source_auto_color is
        # on, else course_color.
        triangle = self.course_pointer_polygon()
        self.course_pointer = self.scene.addPolygon(triangle, headingPen, headingBrush)
        # The visible course pointer + CDI are drawn in paintEvent, rotated to the
        # course on the heading-up card (HSI style); hide the scene triangle so the
        # head is not doubled. The item is kept for course/state bookkeeping.
        self.course_pointer.setVisible(False)

        # Garmin-style heading bug (cyan): scrolls to the HEADBUG selected
        # heading on the inside of the ring. Drawn only when enabled.
        self.hdg_bug_item = None
        if getattr(self, "heading_bug_enabled", False):
            _hbc = QColor(self.heading_bug_color)
            self.hdg_bug_item = self.scene.addPolygon(
                self._hdg_bug_polygon(), QPen(_hbc), QBrush(_hbc))

        # GPS ground-track diamond (magenta). Created when enabled; its
        # visibility is gated on speed/quality by _update_track().
        self.track_item = None
        if getattr(self, "track_indicator_enabled", False):
            _tc = QColor(self.track_color)
            self.track_item = self.scene.addPolygon(
                self._track_diamond_polygon(), QPen(_tc), QBrush(_tc))
            self._update_track()

        self.setScene(self.scene)
        # Clear any prior view rotation before re-applying. resizeEvent can fire
        # repeatedly (initial layout settling, any geometry change), and the
        # rotation is a view transform that persists across the scene rebuild --
        # without this reset each call stacked another -heading rotation, baking
        # in a permanent offset (the card showed heading+offset, e.g. 290 when
        # actually 052). setHeading then tracks incrementally from this baseline.
        self.resetTransform()
        self.rotate(-self._heading)

        # Draws the static overlay stuff to a pixmap
        self.map = QPixmap(self.width(), self.height())
        self.map.fill(Qt.GlobalColor.transparent)
        p = QPainter(self.map)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # set the width and height for conveinience
        # w = self.width()
        # h = self.height()

        p.setPen(QPen(QColor(self.fg_color),self.fontSize * 0.07))
        p.setBrush(QColor(Qt.GlobalColor.transparent))
        # Outer ring
        p.drawEllipse(QRectF(self.cx-self.r, self.cy-self.r, self.r*2.0, self.r*2.0))
        # Depth rings (P5a iter2): faint concentric rings inside the outer ring.
        # A light STRUCTURAL cue only -- NOT true depth (real depth comes from the
        # translucent disc over the live map + rim treatment). Config-gated so the
        # look can be compared with/without them (Bill 2026-08-02).
        if getattr(self, "depth_rings", True):
            for _rad, _af in ((self.r * 0.78, 0.35), (self.r * 0.52, 0.22)):
                _rc = QColor(self.fg_color); _rc.setAlphaF(_af)
                p.setPen(QPen(_rc, max(1.0, self.fontSize * 0.02)))
                p.setBrush(QColor(Qt.GlobalColor.transparent))
                p.drawEllipse(QRectF(self.cx - _rad, self.cy - _rad, _rad * 2.0, _rad * 2.0))
        # Draw the pointer marks
        # Fixed top lubber-line triangle, points down at the rose. Replaces the
        # four yellow cardinal pointer marks (Bill 2026-08-02: remove the yellow
        # cardinal lozenges; a single neutral top lubber reads cleaner/modern).
        _lub = self.fontSize * 0.7
        _lubber = QPolygonF([
            QPointF(self.cx - _lub * 0.55, self.cy - self.r - _lub),
            QPointF(self.cx + _lub * 0.55, self.cy - self.r - _lub),
            QPointF(self.cx, self.cy - self.r + _lub * 0.35),
        ])
        p.setPen(QPen(QColor(self.fg_color), max(1, int(self.fontSize * 0.05))))
        p.setBrush(QBrush(QColor(self.fg_color)))
        p.drawPolygon(_lubber)

        # Center ownship symbol (P5a iter2). Fixed, points up (drawn in the
        # un-rotated overlay). An AIRCRAFT silhouette, deliberately NOT a triangle:
        # a triangle reads as the TO/FROM / course indicator on many HSIs
        # (Bill 2026-08-02). center_symbol is config-selectable (default 'aircraft',
        # 'none' to hide); more styles can be offered in the configurator later.
        _sym = getattr(self, "center_symbol", "aircraft")
        if _sym != "none":
            s = self.r * 0.16
            ac_pen = QPen(QColor(self.fg_color), max(1.5, self.fontSize * 0.05))
            ac_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            ac_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(ac_pen)
            p.setBrush(QColor(Qt.GlobalColor.transparent))
            p.drawLine(QLineF(self.cx, self.cy - s, self.cx, self.cy + s))          # fuselage
            p.drawLine(QLineF(self.cx - s, self.cy, self.cx + s, self.cy))          # wings
            p.drawLine(QLineF(self.cx - s * 0.4, self.cy + s * 0.7,
                              self.cx + s * 0.4, self.cy + s * 0.7))                 # tailplane

        self.overlay = self.map.toImage()



    def course_pointer_polygon(self):
        inc = int(self.tickSize)
        iyb = -self.r
        points = [ (inc, -self.r),
                  (-inc, -self.r),
                  (0, -self.r + inc)]
        angle = (self._courseSelect) * math.pi / 180
        cosa = math.cos(angle)
        sina = math.sin(angle)

        points = [((ix*cosa - iy*sina), (iy*cosa + ix*sina)) for ix,iy in points]
        points = [QPointF((ix + self.cx), (iy + self.cy)) for ix,iy in points]
        triangle = QPolygonF(points)
        return triangle

    def _hdg_bug_polygon(self):
        # Classic notched heading-bug shape on the inside of the ring, rotated
        # to the selected heading (_hdgBug).
        inc = int(self.tickSize)
        w = inc
        h = inc * 1.3
        yo = -self.r            # outer edge (at the ring)
        yi = -self.r + h        # inner base
        yn = -self.r + h * 0.5  # notch depth
        points = [(-w, yi), (-w, yo), (-w * 0.35, yo), (-w * 0.35, yn),
                  (w * 0.35, yn), (w * 0.35, yo), (w, yo), (w, yi)]
        angle = (self._hdgBug) * math.pi / 180.0
        cosa = math.cos(angle)
        sina = math.sin(angle)
        points = [((ix * cosa - iy * sina), (iy * cosa + ix * sina))
                  for ix, iy in points]
        points = [QPointF((ix + self.cx), (iy + self.cy)) for ix, iy in points]
        return QPolygonF(points)

    def setHdgBug(self, value):
        if value != self._hdgBug:
            self._hdgBug = common.bounds(0, 360, value)
            if self.hdg_bug_item is not None:
                self.hdg_bug_item.setPolygon(self._hdg_bug_polygon())
            # The HDG readout shows this value too, so a knob step (or any
            # other writer) repaints it now, not on the next heading change.
            if self.isVisible():
                self.update()

    def setHdgBugOld(self, old):
        self._HdgBugOld = old
        self.update()

    def setHdgBugBad(self, bad):
        self._HdgBugBad = bad
        self.update()

    def setHdgBugFail(self, fail):
        self._HdgBugFail = fail
        self.update()

    def _hdg_bug_color(self):
        """The heading bug's colour by HEADBUG quality (HSI-FAIL-001): None on
        fail (no bug), grey on old or bad, else heading_bug_color."""
        if self._HdgBugFail:
            return None
        if self._HdgBugOld or self._HdgBugBad:
            return QColor(_DEGRADED_GREY)
        return QColor(self.heading_bug_color)

    def _track_diamond_polygon(self):
        # Small diamond on the rose face near the outer edge, rotated to the GPS
        # ground track (_track). Scene-space like the other markers, so the view
        # rotation places it at (track - heading) from the lubber line.
        s = self.tickSize * 0.55
        yc = -self.r + self.tickSize * 1.3
        points = [(0, yc - s), (s, yc), (0, yc + s), (-s, yc)]
        angle = self._track * math.pi / 180.0
        cosa = math.cos(angle)
        sina = math.sin(angle)
        points = [((ix * cosa - iy * sina), (iy * cosa + ix * sina))
                  for ix, iy in points]
        points = [QPointF((ix + self.cx), (iy + self.cy)) for ix, iy in points]
        return QPolygonF(points)

    def _track_visible(self):
        # Only with a valid track and, when a GS source exists, at or above the
        # speed gate (GPS track is noise near zero groundspeed).
        if not getattr(self, "track_indicator_enabled", False):
            return False
        if self._TrackOld or self._TrackBad or self._TrackFail:
            return False
        if self.gsdb is not None and (
                self._GsOld or self._GsBad or self._GsFail
                or self._gs < self.track_min_speed):
            return False
        return True

    def _update_track(self):
        if self.track_item is None:
            return
        vis = self._track_visible()
        self.track_item.setVisible(vis)
        if vis:
            self.track_item.setPolygon(self._track_diamond_polygon())

    def setTrack(self, value):
        v = common.bounds(0, 360, value)
        if v != self._track:
            self._track = v
            self._update_track()

    def setGs(self, value):
        if value != self._gs:
            self._gs = value
            self._update_track()

    def setGsOld(self, old):
        self._GsOld = old
        self._update_track()

    def setGsBad(self, bad):
        self._GsBad = bad
        self._update_track()

    def setGsFail(self, fail):
        self._GsFail = fail
        self._update_track()

    def setTrackOld(self, old):
        self._TrackOld = old
        self._update_track()

    def setTrackBad(self, bad):
        self._TrackBad = bad
        self._update_track()

    def setTrackFail(self, fail):
        self._TrackFail = fail
        self._update_track()

    # Turn-rate trend (ATT1b), after the Garmin G1000/G3X turn rate indicator:
    # the arc ends where the heading will be in TURN_TREND_SECONDS, so a
    # standard-rate turn (3 deg/s) reaches the 18-deg mark. Above
    # TURN_TREND_MAX_DPS the arc stops at that rate's length and gains an
    # arrowhead: the prediction no longer holds, only "faster than this".
    TURN_TREND_SECONDS = 6.0
    STANDARD_RATE_DPS = 3.0
    TURN_TREND_MAX_DPS = 4.0

    def _turn_trend_shown(self):
        """The trend (and its rate marks) only with a live ROT. It does not
        depend on HEAD: the arc hangs off the fixed lubber line, not the card."""
        if not getattr(self, "turn_rate_enabled", False) or self.rotdb is None:
            return False
        return not (self._RotOld or self._RotBad or self._RotFail)

    def _turn_trend_deg(self):
        """(signed heading change in TURN_TREND_SECONDS, capped?). + = right."""
        lim = self.TURN_TREND_MAX_DPS * self.TURN_TREND_SECONDS
        d = float(self._rot) * self.TURN_TREND_SECONDS
        if abs(d) > lim:
            return math.copysign(lim, d), True
        return d, False

    def _turn_trend_marks(self):
        """Screen-relative degrees of the fixed rate marks: (half, standard)
        rate each side of the lubber."""
        std = self.STANDARD_RATE_DPS * self.TURN_TREND_SECONDS
        return (-std, -std / 2.0, std / 2.0, std)

    def setRot(self, value):
        if value != self._rot:
            self._rot = value
            if self.isVisible() and self._turn_trend_shown():
                self.update()

    # A ROT quality change repaints at once, whatever the value is doing: a
    # stale rate sends no value changes (the VSI XXX lesson, AER-5178).
    def setRotOld(self, old):
        self._RotOld = old
        self.update()

    def setRotBad(self, bad):
        self._RotBad = bad
        self.update()

    def setRotFail(self, fail):
        self._RotFail = fail
        self.update()

    def _turn_trend_rose_radius(self):
        """Radius of the trend arc on the rose: just outside the ring, under
        the lubber, so it never crosses the ticks, bug or track diamond."""
        return self.r + self.fontSize * 0.25

    def _draw_turn_trend_rose(self, c):
        """Rate marks + trend arc on the full rose, in screen space (0 deg =
        the lubber, clockwise +)."""
        col = QColor(getattr(self, "turn_rate_color", "#ff00ff"))
        rt = self._turn_trend_rose_radius()
        # Fixed marks: radial ticks OUTSIDE the ring (the compass ticks are all
        # inside it, so the two scales never mix), white like the lubber; the
        # standard-rate pair longer than the half-rate pair.
        c.setPen(QPen(QColor(self.fg_color), max(1.0, self.fontSize * 0.08)))
        std = self.STANDARD_RATE_DPS * self.TURN_TREND_SECONDS
        r0 = self.r + self.fontSize * 0.08
        for m in self._turn_trend_marks():
            r1 = rt + self.fontSize * (0.4 if abs(m) >= std else 0.15)
            a = math.radians(m)
            sa, ca = math.sin(a), math.cos(a)
            c.drawLine(QLineF(self.cx + r0 * sa, self.cy - r0 * ca,
                              self.cx + r1 * sa, self.cy - r1 * ca))
        d, capped = self._turn_trend_deg()
        if abs(d) < 1e-6:
            return
        pen = QPen(col, max(2.0, self.fontSize * 0.2))
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        c.setPen(pen)
        c.setBrush(Qt.BrushStyle.NoBrush)
        rect = QRectF(self.cx - rt, self.cy - rt, rt * 2.0, rt * 2.0)
        # Qt arcs: 1/16 deg, 0 = 3 o'clock, counter-clockwise +. Start at 12
        # o'clock; a right turn (+d) sweeps clockwise, so the span is -d.
        c.drawArc(rect, 90 * 16, int(round(-d * 16)))
        if capped:
            a = math.radians(d)
            sgn = 1.0 if d > 0 else -1.0
            tip = (self.cx + rt * math.sin(a), self.cy - rt * math.cos(a))
            ux, uy = sgn * math.cos(a), sgn * math.sin(a)   # along the arc
            px, py = math.sin(a), -math.cos(a)              # radial out
            s = self.fontSize * 0.4
            c.setPen(QPen(col, 1.0)); c.setBrush(QBrush(col))
            c.drawPolygon(QPolygonF([
                QPointF(tip[0] + ux * s, tip[1] + uy * s),
                QPointF(tip[0] + px * s * 0.6, tip[1] + py * s * 0.6),
                QPointF(tip[0] - px * s * 0.6, tip[1] - py * s * 0.6)]))

    def _turn_trend_arc_point(self, rel):
        """Arc-mode trend point `rel` deg off the lubber: on the compass band,
        lifted clear of it toward the lubber side (up)."""
        x, y = self._arc_band_point(self._heading + rel)
        return x, y - self.fontSize * 0.35

    def _draw_turn_trend_arc(self, c):
        """Rate marks + trend on the arc band (orientation: arc)."""
        col = QColor(getattr(self, "turn_rate_color", "#ff00ff"))
        c.setPen(QPen(QColor(self.fg_color), max(1.0, self.fontSize * 0.08)))
        std = self.STANDARD_RATE_DPS * self.TURN_TREND_SECONDS
        for m in self._turn_trend_marks():
            half = self.fontSize * (0.3 if abs(m) >= std else 0.2)
            x, y = self._turn_trend_arc_point(m)
            c.drawLine(QLineF(x, y - half, x, y + half))
        d, capped = self._turn_trend_deg()
        if abs(d) < 1e-6:
            return
        n = max(2, int(math.ceil(abs(d) / 0.5)) + 1)
        pts = [QPointF(*self._turn_trend_arc_point(d * i / (n - 1)))
               for i in range(n)]
        pen = QPen(col, max(2.0, self.fontSize * 0.2))
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        c.setPen(pen)
        c.setBrush(Qt.BrushStyle.NoBrush)
        c.drawPolyline(QPolygonF(pts))
        if capped:
            sgn = 1.0 if d > 0 else -1.0
            tx, ty = self._turn_trend_arc_point(d)
            s = self.fontSize * 0.4
            c.setPen(QPen(col, 1.0)); c.setBrush(QBrush(col))
            c.drawPolygon(QPolygonF([QPointF(tx + sgn * s, ty),
                                     QPointF(tx, ty - s * 0.6),
                                     QPointF(tx, ty + s * 0.6)]))

    def _rose_image(self):
        """The static rose (disc, ticks, cardinal/numeral labels) baked
        UNROTATED at 2x supersample -- once per scene build (#94). The
        heading rotation is applied at blit time in paintEvent; the
        dynamic card items (heading bug, track diamond) are hidden
        during the bake and drawn directly under the same rotation.
        The cache holds the scene OBJECT (resizeEvent replaces the
        scene wholesale; id() could be recycled -- same hazard as the
        tape strip cache, #93)."""
        scene = self.scene
        w, hgt = self.width(), self.height()
        key = (w, hgt, float(self.fontSize))
        cached = getattr(self, "_rose_cache", None)
        if (cached is not None and cached[0] is scene
                and cached[1] == key):
            return cached[2]
        ss = 2
        img = QImage(w * ss, hgt * ss,
                     QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        # Hide the dynamic card items AND the scene numeral labels during the
        # bake: numerals are drawn screen-upright in paintEvent, not baked into
        # the rotating rose (they must stay horizontal as the card turns).
        dyn = [i for i in (self.hdg_bug_item, self.track_item)
               if i is not None] + list(self.labels)
        vis = [i.isVisible() for i in dyn]
        for i in dyn:
            i.setVisible(False)
        try:
            p = QPainter(img)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            self.scene.render(p, QRectF(0, 0, w * ss, hgt * ss),
                              QRectF(0, 0, w, hgt))
            p.end()
        finally:
            for i, v in zip(dyn, vis):
                i.setVisible(v)
        self._rose_cache = (scene, key, img)
        return img

    # Pre-rotated rose blit cache (#126) tuning: heading quantization step
    # and how many rotated frames to retain (a few entries absorb heading
    # jitter dithering across a step boundary).
    _ROSE_ROT_STEP_DEG = 0.5
    _ROSE_ROT_CACHE_MAX = 4

    def _rotated_rose_image(self):
        """The rose pre-rotated to the current heading, widget-sized, cached
        by heading quantized to _ROSE_ROT_STEP_DEG (#126). The per-frame
        smooth-filtered rotate+downscale of the 2x bake was the hottest
        paint leaf in flight profiling (8.2% of GIL-held samples on the
        N150); caching the rotated result makes the frame cost an unscaled
        drawImage, and the filter runs only when the heading crosses a step
        (~6/s in a standard-rate turn, ~never in cruise). Max card error is
        a quarter degree -- about one pixel at the rose rim at typical
        sizes; the heading bug, track diamond, needles and numerals still
        use the exact heading. Keyed on the bake's cacheKey() so scene
        rebuilds (resize) invalidate this cache exactly when they
        invalidate the bake."""
        base = self._rose_image()
        step = self._ROSE_ROT_STEP_DEG
        q = (round(self._heading / step) * step) % 360.0
        dpr = float(self.devicePixelRatioF())
        key = (q, base.cacheKey(), dpr)
        cache = getattr(self, "_rot_rose_cache", None)
        if cache is None:
            cache = self._rot_rose_cache = {}
        img = cache.get(key)
        if img is not None:
            return img
        w, hgt = self.width(), self.height()
        img = QImage(max(1, int(round(w * dpr))),
                     max(1, int(round(hgt * dpr))),
                     QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(0)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.translate(self.cx, self.cy)
        p.rotate(-q)
        p.drawImage(QRectF(-self.cx, -self.cy, w, hgt), base)
        p.end()
        cache[key] = img
        while len(cache) > self._ROSE_ROT_CACHE_MAX:
            del cache[next(iter(cache))]
        return img

    def paintEvent(self, event):
        # Arc orientation (P5b.3) is a parallel paint path; every other
        # orientation renders the full 360 rose below, byte-for-byte unchanged.
        if getattr(self, "orientation", "heading_up") == "arc":
            self._paint_arc(event)
            return
        # The rose is static art on a rotating card: blit a cached
        # pre-rotated bake instead of having QGraphicsView re-render
        # ~84 items per frame (#94 -- the HSI was ~24% of all GIL time
        # in flight) or smooth-filtering the rotation every frame
        # (#126 -- see _rotated_rose_image). The heading bug and
        # track diamond are the only dynamic card items; they are drawn
        # here under the exact-heading rotation, in scene coordinates,
        # exactly as their scene polygons are computed. setHeading still
        # rotates the (now unpainted) view so scene-item updates keep
        # scheduling repaints.
        c = QPainter(self.viewport())
        c.setRenderHint(QPainter.RenderHint.Antialiasing)
        c.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        # 1:1 blit of the pre-rotated rose (#126); the rotation filter cost
        # lives in _rotated_rose_image and is paid only on step crossings.
        c.drawImage(self.rect(), self._rotated_rose_image())
        c.save()
        c.translate(self.cx, self.cy)
        c.rotate(-self._heading)
        c.translate(-self.cx, -self.cy)
        # Bug and track diamond sit on the card at (value - heading): with no
        # valid heading the card is frozen and they would point the wrong way
        # (CERT1e), so they go with the numerals, under the HDG flag.
        _hbc = self._hdg_bug_color()
        if self.hdg_bug_item is not None and self._heading_valid() \
                and _hbc is not None:
            c.setPen(QPen(_hbc))
            c.setBrush(QBrush(_hbc))
            c.drawPolygon(self._hdg_bug_polygon())
        if self.track_item is not None and self.track_item.isVisible() \
                and self._heading_valid():
            _tc = QColor(self.track_color)
            c.setPen(QPen(_tc))
            c.setBrush(QBrush(_tc))
            c.drawPolygon(self._track_diamond_polygon())
        c.restore()

        # Turn-rate trend (ATT1b), screen-fixed at the lubber; drawn before the
        # overlay so the lubber triangle sits on the arc's root.
        if self._turn_trend_shown():
            self._draw_turn_trend_rose(c)

        # Put the static overlay image on the view
        c.drawImage(self.rect(), self.overlay)

        # Compass numerals/letters drawn screen-upright at their (count - heading)
        # positions so they stay HORIZONTAL as the card rotates (Bill 2026-08-02),
        # instead of being baked into the rotating rose. Size is configurable via
        # numeral_scale. Hidden on an invalid heading alone, matching changeFail's
        # label opacity: a nav fault never takes the numerals (CERT1f).
        if self._heading_valid():
            nsize = max(10, int(self.fontSize * getattr(self, "numeral_scale", 1.5)))
            nf = QFont(self.font_family)
            nf.setPixelSize(nsize)
            c.setFont(nf)
            c.setPen(QPen(QColor(self.fg_color)))
            _Rlbl = self.r - self.tickSize * 1.5 - nsize * 0.55
            _bw = nsize * 3.0; _bh = nsize * 1.6
            for _cnt, _txt in getattr(self, "_rose_labels", ()):
                _th = (_cnt - self._heading) * math.pi / 180.0
                _lx = self.cx + _Rlbl * math.sin(_th)
                _ly = self.cy - _Rlbl * math.cos(_th)
                c.drawText(QRectF(_lx - _bw / 2, _ly - _bh / 2, _bw, _bh),
                           int(Qt.AlignmentFlag.AlignCenter), _txt)


        # Bearing pointers (P5b.2): RMI needles to the selected stations, drawn
        # BEFORE the course/CDI assembly so the deviation bar is never overridden
        # (visually separated by draw order, hsi_widget_spec sec 6.8). Each shows
        # only when the pilot has it on and it is valid (heading + its own
        # BRGn); cyan whatever the source.
        for _n in (1, 2):
            if self._bearing_visible(_n):
                self._draw_bearing_needle(c, _n)

        compassPen = QPen(QColor(self.fg_color))
        cdiPen = QPen(self._source_color() or QColor(self.needle_color))
        cdiPen.setWidth(int(getattr(self, "needle_width", 3)))
        c.setRenderHint(QPainter.RenderHint.Antialiasing)


        # Course pointer + lateral deviation (CDI) + TO/FROM as one assembly,
        # rotated to the selected course on the heading-up card (on-screen course
        # angle = COURSE - HEADING) so it turns with the rose like a real HSI.
        if self.cdi_enabled or self.gsi_enabled:
            ang = (self._courseSelect - self._heading) * math.pi / 180.0
            ca = math.cos(ang); sa = math.sin(ang)

            def _p(lx, ly):   # local (lateral, along; -along = toward course head)
                return QPointF(self.cx + lx*ca - ly*sa, self.cy + ly*ca + lx*sa)

            ext = self.r - self.fontSize * 2.0
            bar = self.cdippw
            self._showCDI = self._cdi_shown()
            self._showGSI = self._gs_expected() and not self._gs_flag_shown()

            if self.cdi_enabled and self._course_valid():
                # Lateral deviation scale dots (white) along the lateral axis.
                c.setPen(QPen(QColor(self.fg_color)))
                c.setBrush(QBrush(QColor(self.fg_color)))
                dotr = max(1.5, self.tickSize * 0.16)
                for dev in (-1.0, -2.0/3.0, -1.0/3.0, 1.0/3.0, 2.0/3.0, 1.0):
                    c.drawEllipse(_p(dev * bar, 0.0), dotr, dotr)
                # Course pointer (source colour): head + tail through centre with
                # an arrowhead; the CDI bar (middle) carries the lateral deviation.
                cpc = self._course_pointer_color()
                cw = max(2, int(getattr(self, "needle_width", 3)))
                c.setPen(QPen(cpc, cw)); c.setBrush(QBrush(cpc))
                arr = self.tickSize
                c.drawLine(_p(0.0, bar), _p(0.0, ext))                     # tail
                c.drawLine(_p(0.0, -bar), _p(0.0, -ext + arr))             # head
                c.drawPolygon(QPolygonF([_p(0.0, -ext), _p(arr * 0.55, -ext + arr),
                                         _p(-arr * 0.55, -ext + arr)]))    # arrowhead
                if self._showCDI:
                    off = self._courseDeviation * bar
                    c.drawLine(_p(off, -bar), _p(off, bar))                # CDI bar
                # TO/FROM triangle: apex toward the head (TO) or tail (FROM).
                tf = int(round(self._tofrom)) if self._tofrom else 0
                if self._showCDI and tf in (1, 2):
                    rr = self.r * 0.42
                    s = self.tickSize * 0.6
                    length = self.tickSize * 1.1
                    if tf == 1:
                        pts = [(0.0, -(rr + length)), (s, -rr), (-s, -rr)]
                    else:
                        pts = [(0.0, -(rr - length)), (s, -rr), (-s, -rr)]
                    c.drawPolygon(QPolygonF([_p(lx, ly) for lx, ly in pts]))

            if self.gsi_enabled and (self._gsv is None or self._gsv >= 0.5):
                # Glideslope/glidepath: a vertical deviation scale on the RIGHT of
                # the rose (HSI convention) with a source-coloured diamond pointer.
                # Centre = on path; two dots each side. Hidden when there is no
                # glideslope (e.g. a VOR).
                gx = self.cx + self.r * 0.72
                grange = self.gsipph
                c.setPen(QPen(QColor(self.fg_color)))
                c.setBrush(QBrush(QColor(self.fg_color)))
                gdot = max(1.5, self.tickSize * 0.16)
                c.drawLine(qRound(gx - self.tickSize*0.55), qRound(self.cy),
                           qRound(gx + self.tickSize*0.55), qRound(self.cy))
                for dev in (-1.0, -0.5, 0.5, 1.0):
                    c.drawEllipse(QPointF(gx, self.cy - dev*grange), gdot, gdot)
                if self._showGSI:
                    gsc = self._source_color() or QColor(self.needle_color)
                    c.setPen(QPen(gsc)); c.setBrush(QBrush(gsc))
                    gy = self.cy - self._glideSlopeIndicator * grange
                    ds = self.tickSize * 0.6
                    c.drawPolygon(QPolygonF([QPointF(gx, gy - ds), QPointF(gx + ds, gy),
                                             QPointF(gx, gy + ds), QPointF(gx - ds, gy)]))

        # Nav-source annunciation, coloured to match the active source. In
        # `readout_layout: top_panel` this is drawn as a tab on the HDG | MAG |
        # CRS panel's left edge instead (_draw_source_tab, via _draw_readouts
        # below) -- pyEfis#140. Other layouts (corners/split/none) draw no such
        # panel, so they keep this plain top-left label. Its bounding box is
        # stored as a tap target -- tapping it cycles NAVSRC (mousePressEvent).
        self._source_label_rect = None
        if getattr(self, "readout_layout", "top_panel") != "top_panel" \
                and getattr(self, "source_label_enabled", True):
            label = self._source_label()
            if label:
                c.setPen(QPen(self._source_color() or QColor(self.course_color)))
                lf = QFont(self.font_family)
                lf.setPixelSize(int(self.fontSize))
                c.setFont(lf)
                fm = c.fontMetrics()
                lx = qRound(self.width() * 0.03)
                ly = self._source_label_baseline(fm)
                c.drawText(lx, ly, label)
                pad = int(self.fontSize * 0.5)
                self._source_label_rect = (lx - pad, ly - fm.ascent() - pad,
                                           fm.horizontalAdvance(label) + 2*pad,
                                           fm.height() + 2*pad)
                self._draw_supplemental_mark(c, lx, ly + fm.descent(),
                                             fm.horizontalAdvance(label))

        # Per-pointer bearing-source labels (P5b.2), mirroring the tappable
        # nav-source annunciation: pointer 1 bottom-left, pointer 2 bottom-right,
        # cyan like the needles; a tap steps the BRG state, as the tab does
        # (_step_bearing_state; "1 OFF" where no BRG tab carries Off). A
        # trailing "X" annunciates an invalid selected source (the pointer's own BRGn old/bad/fail), the
        # §7 under-specified surface (source-selector requirement candidate --
        # routed through instrument_verification, not authored here).
        self._brg_label_rect = {1: None, 2: None}
        for _n in (1, 2):
            txt, invalid = self._bearing_corner_label(_n)
            if not txt:
                continue
            self._draw_bearing_corner_label(c, _n, txt, invalid)

        # Warning flags (AC 25-11B: warnings red). A flag positively annunciates
        # an invalid signal, distinct from merely hiding an element -- see
        # hsi_widget_spec.md sec 7.1. Heading (compass) flag: HEAD invalid.
        # HDG sits inside the card, upper right (the conventional HSI place). At
        # the top centre the readout panels, drawn later, painted over it.
        self._showHdgFlag = self._hdg_flag_shown()
        if self._showHdgFlag:
            self._draw_flag(c, "HDG", self.cx + self.r * 0.42, self.cy - self.r * 0.5)
        # NAV (lateral) flag: every reason the CDI bar is removed (see
        # _nav_flag_shown); the flag positively annunciates the loss.
        self._showNavFlag = self._nav_flag_shown()
        if self._showNavFlag:
            self._draw_flag(c, "NAV", self.cx - self.r * 0.4, self.cy)
        # GS flag: every reason the GS diamond is removed while a glideslope is
        # expected, so the diamond and this flag are mutually exclusive. Distinct
        # from 'no GS present' (GSV<0.5), where the scale is simply absent.
        self._showGsFlag = self._gs_flag_shown()
        if self._showGsFlag:
            self._draw_flag(c, "GS", self.cx + self.r * 0.72, self.cy)

        # Integral heading/selected-heading/course readout boxes (P5a iter3),
        # screen-fixed, placement selectable via readout_layout.
        self._draw_readouts(c)

    def _readout_shadow_image(self, rect, radius):
        """Cached blurred silhouette of one readout-panel/box shell (Option 4,
        AER-392): the shell is static geometry -- position/size change only on
        resize -- and a shadow silhouette is colour-independent, so ONE bake
        serves every NAVSRC state and every value the panel shows, at zero
        per-frame cost (gotcha #3). Keyed on the rect + widget size, so a
        resize (or a readout_layout change, which moves the rect) rebuilds it.

        The blur radius is capped to the actual on-screen clearance around
        `rect` -- gotcha #2's other case: this panel can sit close to the
        widget edge (the top_panel layout's gutter is thin), and baking a
        halo bigger than that clearance would clip it into a hard edge at the
        real widget boundary. Returns None when there isn't enough clearance
        to draw a shadow at all worth showing.
        """
        margin = min(rect.y(), self.height() - rect.bottom(),
                     rect.x(), self.width() - rect.right())
        blur = min(self.fontSize * helpers.SHADOW_BLUR_RATIO,
                   max(0.0, margin) / helpers.SHADOW_CANVAS_PAD_RATIO)
        if blur < 1.0:
            return None
        key = (round(rect.x(), 1), round(rect.y(), 1),
               round(rect.width(), 1), round(rect.height(), 1),
               round(radius, 1), round(blur, 1), self.width(), self.height())
        cache = getattr(self, "_readout_shadow_cache", None)
        if cache is not None and cache[0] == key:
            return cache[1]

        def _paint_shape(p):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(Qt.GlobalColor.black))
            p.drawRoundedRect(rect, radius, radius)

        result = helpers.bake_blurred_silhouette(
            self.width(), self.height(), _paint_shape, blur)
        self._readout_shadow_cache = (key, result)
        return result

    def _draw_readout_shadow(self, c, rect, radius):
        if not getattr(self, "shadow_enabled", False):
            return
        baked = self._readout_shadow_image(rect, radius)
        if baked is None:
            return
        img, pad = baked
        c.drawImage(QPointF(-pad, -pad), img)

    def _draw_readout_box(self, c, ax, ay, anchor, label, value, color,
                          value_color=None):
        """One boxed readout (small label + degree value) anchored at (ax, ay).
        anchor = 2-char h/v code: h in l/c/r, v in t/m/b. Screen-fixed; a
        translucent black fill keeps it legible over the map/terrain.
        value_color defaults to fg_color."""
        bw = self.fontSize * 3.6
        bh = self.fontSize * 2.4
        x = ax if anchor[0] == 'l' else (ax - bw if anchor[0] == 'r' else ax - bw / 2.0)
        y = ay if anchor[1] == 't' else (ay - bh if anchor[1] == 'b' else ay - bh / 2.0)
        box = QRectF(x, y, bw, bh)
        col = QColor(color)
        self._draw_readout_shadow(c, box, self.fontSize * 0.3)
        # Shared house style (helpers.READOUT_*) -- the same primitive the tape
        # readout boxes draw through (P5c), so the two cannot drift. This
        # variant keeps its own fill/border alphas: the border is the value's
        # own colour at full strength, which is what distinguishes the cyan
        # selected-heading box from the source-coloured course box.
        helpers.draw_readout_panel(
            c, box, self.fontSize * 0.3, col,
            pen_width=self.fontSize * helpers.READOUT_PEN_RATIO,
            fill_alpha=0.55, border_alpha=1.0,
        )
        f = QFont(self.font_family)
        if label:
            f.setPixelSize(max(9, int(self.fontSize * 0.64)))
            f.setBold(True)
            c.setFont(f); c.setPen(QPen(col))
            c.drawText(QRectF(x, y + self.fontSize * 0.12, bw, self.fontSize * 0.8),
                       int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter),
                       label)
            vy = y + self.fontSize * 0.85
            vh = bh - self.fontSize * 0.95
        else:
            vy = y; vh = bh
        f.setPixelSize(max(12, int(self.fontSize * 1.18)))
        c.setFont(f); c.setPen(QPen(QColor(value_color or self.fg_color)))
        c.drawText(QRectF(x, vy, bw, vh),
                   int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter),
                   value)
        return box

    def _draw_readouts(self, c):
        """Integral readout boxes: actual heading (HEAD), selected heading
        (HEADBUG, cyan), selected course (COURSE, source-coloured). Placement is
        config-selectable via readout_layout so the configurator can offer
        vendor-style presets (Bill 2026-08-02)."""
        layout = getattr(self, "readout_layout", "garmin")
        self._edit_rects = {}
        self._brg_tab_rect = None
        if layout == "none":
            return

        def _deg(v):
            try:
                return "%03d°" % (int(round(float(v))) % 360)
            except Exception:
                return "---°"

        hdg = _deg(self._heading)                                  # actual
        crs = _deg(self._crs_display())                            # selected course
        sel = _deg(getattr(self, "_hdgBug", 0.0) or 0.0)          # selected heading (bug)
        white = QColor(self.fg_color)
        # MAG never shows a frozen heading as live (CERT1e): red XXX on a failed
        # or expired HEAD (CERT1a's failed look; old as fail, as CERT1b ruled
        # for the tapes), blank under an amber label on a suspect one.
        magcol = white
        magval = None
        if self._HeadFail or self._HeadOld:
            hdg, magcol, magval = "XXX", QColor(255, 0, 0), QColor(255, 0, 0)
        elif self._HeadBad:
            hdg, magcol = "", QColor(255, 150, 0)
        cyan = QColor(getattr(self, "heading_bug_color", "#00ffff"))
        # The selected heading reads like its bug (HSI-FAIL-001): dashes on a
        # failed HEADBUG, grey on an old or bad one.
        if getattr(self, "_HdgBugFail", False):
            sel = "---°"
        elif getattr(self, "_HdgBugOld", False) or getattr(self, "_HdgBugBad", False):
            cyan = QColor(_DEGRADED_GREY)
        crscol = self._course_pointer_color()

        W = self.width(); H = self.height()
        m = self.fontSize * 0.5
        bh = self.fontSize * 2.4
        if layout == "top_panel":
            # One sectioned panel across the top gutter, OUTSIDE the rose (Bill's
            # pick, 2026-08-02). The rose was shrunk/shifted down in resizeEvent.
            g = getattr(self, "_gutter", 0.0) or (H * 0.16)
            ph = g * 0.76
            pw = self.fontSize * 12.5
            px = W / 2.0 - pw / 2.0
            py = (g - ph) / 2.0
            # Tab drawn BEFORE the panel: the panel's own left border (drawn on
            # top, next) is what defines the crisp shared edge, so there is no
            # separate seam/stroke to align by hand (pyEfis#140).
            self._draw_source_tab(c, px, py, ph)
            self._draw_bearing_tab(c, px + pw, py, ph)
            self._draw_readout_panel(c, px, py, pw, ph, "h",
                [("HDG", sel, cyan), ("MAG", hdg, magcol, magval),
                 ("CRS", crs, crscol)])
            # Inside the sectioned panel the focus ring hugs the cell, so it
            # cannot cross into the neighbouring cell or the source tab.
            for field, i in (("hdg", 0), ("crs", 2)):
                cell = QRectF(px + pw * i / 3.0, py, pw / 3.0, ph)
                self._edit_rects[field] = (
                    cell, edit_focus.inset_for_marks(cell), cell)
        elif layout == "corners":
            # selected-heading (cyan) top-left, course (source) top-right; actual
            # heading read from the rose.
            hbox = self._draw_readout_box(c, m, m, "lt", "HDG", sel, cyan)
            cbox = self._draw_readout_box(c, W - m, m, "rt", "CRS", crs, crscol)
            self._set_box_edit_rects(hbox, cbox)
        elif layout == "split":
            # Actual-heading box ABOVE the rose (top gutter, outside), course +
            # selected heading in the bottom corners (Bill 2026-08-02).
            self._draw_readout_box(c, W / 2.0, m * 0.5, "ct", "MAG", hdg, magcol,
                                   magval)
            cbox = self._draw_readout_box(c, m, H - m, "lb", "CRS", crs, crscol)
            hbox = self._draw_readout_box(c, W - m, H - m, "rb", "HDG", sel, cyan)
            self._set_box_edit_rects(hbox, cbox)
        self._draw_edit_marks(c)

    def _set_box_edit_rects(self, hbox, cbox):
        # A free-standing box: the ring goes OUTSIDE its (cyan / source-
        # coloured) border, kept inside the widget.
        bounds = QRectF(self.rect())
        self._edit_rects["hdg"] = (hbox, hbox, bounds)
        self._edit_rects["crs"] = (cbox, cbox, bounds)

    def _draw_edit_marks(self, c):
        """The shared focus ring + edit icon (pyEfis #308) on each editable
        readout: ring and icon on the focused one, the dim at-rest icon on the
        others. A readout that cannot be edited now (CRS on GPS) gets none."""
        for field, (_box, marks, bounds) in self._edit_rects.items():
            if self._field_editable(field):
                edit_focus.draw_edit_marks(
                    c, marks, self._edit_field == field, bounds=bounds)

    def _draw_readout_panel(self, c, x, y, w, h, orientation, segments):
        """One sectioned readout panel (P5a iter4b): a single rounded container
        divided into equal cells, each a small label + degree value with hairline
        dividers. orientation 'v' stacks cells, 'h' rows them. Translucent fill
        for legibility over the map."""
        # Shared house style (helpers.READOUT_*): this panel is where the look
        # was established, and the tape readout boxes now draw through the same
        # primitive (P5c) so the two cannot drift.
        _panel_rect = QRectF(x, y, w, h)
        # Corner radius keyed to the panel's OWN height (AER-413), the one house
        # token every readout box shares -- not to fontSize.
        _panel_radius = h * helpers.READOUT_RADIUS_RATIO
        self._draw_readout_shadow(c, _panel_rect, _panel_radius)
        _pen, _brush = helpers.draw_readout_panel(
            c, _panel_rect, _panel_radius,
            QColor(self.fg_color),
            pen_width=self.fontSize * helpers.READOUT_PEN_RATIO,
        )
        border = _pen.color()
        n = max(1, len(segments))
        # Labels: bolder + a touch larger so the cyan/magenta read true at small
        # sizes (Bill 2026-08-02: cyan HDG label read greenish when tiny).
        lf = QFont(self.font_family); lf.setPixelSize(max(9, int(self.fontSize * 0.64)))
        lf.setBold(True)
        vf = QFont(self.font_family); vf.setPixelSize(max(12, int(self.fontSize * 1.18)))
        for i, (label, value, color, *value_color) in enumerate(segments):
            if orientation == "v":
                sx, sy, sw, sh = x, y + h * i / n, w, h / n
                if i > 0:
                    c.setPen(QPen(border))
                    c.drawLine(QLineF(x + w * 0.14, sy, x + w * 0.86, sy))
            else:
                sx, sy, sw, sh = x + w * i / n, y, w / n, h
                if i > 0:
                    c.setPen(QPen(border))
                    c.drawLine(QLineF(sx, y + h * 0.14, sx, y + h * 0.86))
            c.setFont(lf); c.setPen(QPen(QColor(color)))
            c.drawText(QRectF(sx, sy + sh * 0.12, sw, sh * 0.36),
                       int(Qt.AlignmentFlag.AlignCenter), label)
            c.setFont(vf)
            c.setPen(QPen(QColor((value_color and value_color[0]) or self.fg_color)))
            c.drawText(QRectF(sx, sy + sh * 0.40, sw, sh * 0.56),
                       int(Qt.AlignmentFlag.AlignCenter), value)

    #: Every label _source_label() can produce (GPS, GPS2, VOR/LOC/VLOC x
    #: NAV1/NAV2) -- the full candidate set the constant tab width is measured
    #: against, so the tab neither breathes as the source cycles nor
    #: special-cases the slot digit (pyEfis#148).
    _SOURCE_TAB_LABELS = tuple(NAVSRC_GPS_LABELS.values()) + tuple(
        "%s%d" % (kind, slot) for kind in ("VOR", "LOC", "VLOC")
        for slot in NAVSRC_NAV_SLOTS.values())

    def _side_tab_metrics(self, c, py, ph):
        """(top, height, corner radius, width) shared by the two tabs hanging
        off the top panel, the nav-source tab on the left and the BRG tab on
        the right (HSIBRG4: the BRG tab is the source tab mirrored), or None
        when the panel is too short for a tab. Sets the tabs' font on `c`.

        Same corner radius the panel itself uses (_draw_readout_panel keys it
        to the panel's own height, AER-413), so the tab's outer corners match
        the panel's and the height is the straight run of the panel's edge.
        Width is the widest of _SOURCE_TAB_LABELS, so neither tab breathes."""
        rr = ph * helpers.READOUT_RADIUS_RATIO
        th = ph - 2.0 * rr
        if th <= 0:
            return None
        tab_r = min(rr, th / 2.0)
        lf = QFont(self.font_family)
        lf.setPixelSize(int(self.fontSize))
        c.setFont(lf)
        fm = c.fontMetrics()
        pad = self.fontSize * 0.35
        tab_w = max(fm.horizontalAdvance(candidate)
                    for candidate in self._SOURCE_TAB_LABELS) + 2.0 * pad
        return py + rr, th, tab_r, tab_w

    def _draw_source_tab(self, c, px, py, ph):
        """Nav-source annunciation as a coloured tab hanging off the left edge
        of the HDG | MAG | CRS panel, `readout_layout: top_panel` only
        (pyEfis#140). Fill = active source colour (magenta GPS / green VLOC,
        `_source_color()`), always at full brightness -- it IS the source
        annunciation (HSI-COLOR-001) and must stay legible at a glance. Label
        is a darkened tint of that same fill (pyEfis#147): `vloc_color`/
        `course_color` are config-selectable, so a hardcoded label colour
        would go unreadable for a custom source colour the same way white on
        the stock green/magenta measured 1.37:1 / 3.14:1 -- both WCAG AA
        fails. helpers.darken_to_contrast() walks the fill's own hue/sat down
        in HSV value until it clears helpers.SOURCE_LABEL_MIN_CONTRAST
        against the (undarkened) fill, so any config colour lands on an
        AA-clearing label automatically. Width is a CONSTANT -- the widest of
        _SOURCE_TAB_LABELS -- rather than tracking the current label, so the
        tab doesn't breathe as the source cycles; centring (AlignCenter
        below) falls out of that for free. Height is the panel height less
        both corner radii -- the straight run of the panel's left edge -- so
        it sits a few pixels shorter than the panel top and bottom, which is
        what reads as a tab rather than a bolted-on box. Left corners rounded
        on the shared READOUT_RADIUS_RATIO token (clamped to half the tab
        height); right edge square and flush at `px`. The whole tab rect
        becomes the tap target (_source_label_rect; mousePressEvent cycles
        NAVSRC unchanged).

        Fit is not guaranteed at every shipped font_percent -- see
        docs/hsi_widget_spec.md sec 7.4. The panel is never moved or resized
        to make room; nothing here truncates the label to hide an overflow."""
        self._source_label_rect = None
        if not getattr(self, "source_label_enabled", True):
            return
        label = self._source_label()
        if not label:
            return
        metrics = self._side_tab_metrics(c, py, ph)
        if metrics is None:
            return
        top, th, tab_r, tab_w = metrics
        right = px
        left = right - tab_w

        # Extend the fill a hair past the shared edge; the panel border,
        # drawn on top right after this call, paints over the sliver and
        # owns the crisp boundary -- avoids an anti-aliasing gap/seam between
        # two independently-stroked shapes without doubling the stroke.
        overlap = max(1.0, self.fontSize * helpers.READOUT_PEN_RATIO * 0.5)
        path = QPainterPath()
        path.moveTo(right + overlap, top)
        path.lineTo(left + tab_r, top)
        path.arcTo(left, top, tab_r * 2.0, tab_r * 2.0, 90, 90)
        path.lineTo(left, top + th - tab_r)
        path.arcTo(left, top + th - tab_r * 2.0, tab_r * 2.0, tab_r * 2.0, 180, 90)
        path.lineTo(right + overlap, top + th)
        path.closeSubpath()
        fill = self._source_color() or QColor(self.course_color)
        c.setPen(Qt.PenStyle.NoPen)
        c.setBrush(QBrush(fill))
        c.drawPath(path)

        c.setPen(QPen(helpers.darken_to_contrast(fill)))
        c.drawText(QRectF(left, top, tab_w, th),
                   int(Qt.AlignmentFlag.AlignCenter), label)
        self._source_label_rect = (left, top, tab_w, th)
        self._draw_supplemental_mark(c, left, py + ph, tab_w)

    #: The BRG tab's states in tap order (HSIBRG4, Bill 2026-11-16): the
    #: label each shows and the pointers it turns on. _bearing_states() drops
    #: any state that needs a pointer this layout lacks or that would repeat
    #: the CDI.
    _BEARING_STATES = (("NONE", ()), ("BRG 1", (1,)), ("BRG 2", (2,)),
                       ("BOTH", (1, 2)))

    def _bearing_tab_label(self):
        """Text of the BRG tab: the state it shows ("NONE" / "BRG 1" /
        "BRG 2" / "BOTH")."""
        on = self._bearing_on_pointers()
        for label, pointers in self._BEARING_STATES:
            if pointers == on:
                return label
        return "NONE"

    def _draw_bearing_tab(self, c, px, py, ph):
        """Bearing-pointer selector (HSIBRG1, one button since HSIBRG4): a cyan
        tab hanging off the RIGHT edge of the HDG | MAG | CRS panel,
        `readout_layout: top_panel` only. It is the nav-source tab
        (_draw_source_tab) mirrored about the panel's centre line: same top,
        height, width, corner radius and font (_side_tab_metrics). Drawn only
        when bearing1_enabled or bearing2_enabled makes a pointer available.
        The label is the state; a tap steps NONE -> BRG 1 -> BRG 2 -> BOTH ->
        NONE, offering only the states that add a needle (_step_bearing_state).
        With a needle on, the tab is filled cyan with a darkened label
        (helpers.darken_to_contrast, as the source tab); at NONE it is the
        readout panel's dark fill with a cyan label and outline, so "a needle
        is on the rose" reads from the fill as well as the text. `px` is the
        panel's right edge; the panel border, drawn after this, owns the
        shared edge. Same fit caveat as the source tab (spec 7.4): the tab is
        never widened to fit a label."""
        self._brg_tab_rect = None
        if not any(self._bearing_selectable(n) for n in (1, 2)):
            return
        metrics = self._side_tab_metrics(c, py, ph)
        if metrics is None:
            return
        top, th, tab_r, tab_w = metrics
        left = px
        right = left + tab_w

        overlap = max(1.0, self.fontSize * helpers.READOUT_PEN_RATIO * 0.5)
        path = QPainterPath()
        path.moveTo(left - overlap, top)
        path.lineTo(right - tab_r, top)
        path.arcTo(right - tab_r * 2.0, top, tab_r * 2.0, tab_r * 2.0, 90, -90)
        path.lineTo(right, top + th - tab_r)
        path.arcTo(right - tab_r * 2.0, top + th - tab_r * 2.0,
                   tab_r * 2.0, tab_r * 2.0, 0, -90)
        path.lineTo(left - overlap, top + th)
        path.closeSubpath()
        # The outline leaves the shared edge to the panel's own border.
        edge = QPainterPath()
        edge.moveTo(left, top)
        edge.lineTo(right - tab_r, top)
        edge.arcTo(right - tab_r * 2.0, top, tab_r * 2.0, tab_r * 2.0, 90, -90)
        edge.lineTo(right, top + th - tab_r)
        edge.arcTo(right - tab_r * 2.0, top + th - tab_r * 2.0,
                   tab_r * 2.0, tab_r * 2.0, 0, -90)
        edge.lineTo(left, top + th)

        cyan = QColor(self.bearing_color)
        dark = QColor(0, 0, 0)
        dark.setAlphaF(0.55)
        on = bool(self._bearing_on_pointers())
        c.setPen(Qt.PenStyle.NoPen)
        c.setBrush(QBrush(cyan if on else dark))
        c.drawPath(path)
        c.setPen(QPen(helpers.darken_to_contrast(cyan) if on else cyan))
        c.drawText(QRectF(left, top, tab_w, th),
                   int(Qt.AlignmentFlag.AlignCenter), self._bearing_tab_label())
        self._brg_tab_rect = (left, top, tab_w, th)
        # Outline in cyan so a NONE tab still reads as a control on the map.
        c.setBrush(Qt.BrushStyle.NoBrush)
        c.setPen(QPen(cyan, max(1.0, self.fontSize * helpers.READOUT_PEN_RATIO)))
        c.drawPath(edge)

    def _readout_box_reach(self):
        """How far a free-standing readout box (``_draw_readout_box``) reaches
        in from the top or bottom edge: its margin plus its height."""
        return self.fontSize * 0.5 + self.fontSize * 2.4

    def _source_label_baseline(self, fm):
        """Baseline of the plain nav-source label (top-left). In ``corners``
        the HDG box owns the top-left corner, and the label used to sit under
        it -- hidden, with its tap target covering most of the box -- so there
        it moves down to clear the box."""
        if getattr(self, "readout_layout", "top_panel") == "corners":
            pad = int(self.fontSize * 0.5)
            return qRound(self._readout_box_reach() + self.fontSize * 0.15
                          + pad + fm.ascent())
        return qRound(self.fontSize * 1.2)

    def _bearing_label_baseline(self, fm):
        """Baseline of the bearing-source labels (bottom corners). In
        ``split`` the CRS and HDG boxes own those corners, so the labels move
        up to clear them, for the same reason as the source label."""
        if getattr(self, "readout_layout", "top_panel") == "split":
            pad = int(self.fontSize * 0.5)
            return qRound(self.height() - self._readout_box_reach()
                          - self.fontSize * 0.15 - pad - fm.descent())
        return qRound(self.height() - self.fontSize * 0.5)

    def _draw_flag(self, c, text, x, y):
        """Draw a red boxed warning flag centred at (x, y) (AC 25-11B: warnings
        red). Black fill keeps it legible over the compass card."""
        red = QColor(255, 0, 0)
        f = QFont(self.font_family)
        f.setBold(True)
        f.setPixelSize(int(self.fontSize))
        c.setFont(f)
        fm = c.fontMetrics()
        tw = fm.horizontalAdvance(text)
        th = fm.height()
        pad = int(self.fontSize * 0.3)
        box = QRectF(x - tw / 2.0 - pad, y - th / 2.0 - pad,
                     tw + 2 * pad, th + 2 * pad)
        c.setBrush(QBrush(QColor(0, 0, 0)))
        c.setPen(QPen(red, max(2, int(self.fontSize * 0.12))))
        c.drawRect(box)
        c.setPen(QPen(red))
        c.drawText(box, int(Qt.AlignmentFlag.AlignCenter), text)

    def getHeading(self):
        return self._heading

    def setHeading(self, heading):
        if heading != self._heading:
            now = time.time()
            newheading = common.bounds(0, 360, heading)
            diff = newheading - self._heading
            if diff > 180:
                diff -= 360
            elif diff < -180:
                diff += 360
            self._heading = newheading
            self.rotate(-diff)
            self.last_update_time = now

    # A HEAD quality change repaints at once: a stale heading sends no value
    # changes, so waiting for the next one would leave the frozen card drawn
    # as live (CERT1e).
    def setHeadOld(self,old):
        if old != self._HeadOld:
            self._HeadOld = old
            self.changeFail()
            self.update()

    def setHeadBad(self,bad):
        if bad != self._HeadBad:
            self._HeadBad = bad
            self.changeFail()
            self.update()

    def setHeadFail(self,fail):
        if fail != self._HeadFail:
            self._HeadFail = fail
            self.changeFail()
            self.update()
 
    heading = property(getHeading, setHeading)

    def isOld(self):
        return self._GsiOld    or self._GsiBad\
            or self._CdiOld    or self._CdiBad\
            or self._HeadOld   or self._HeadBad\
            or self._CourseOld or self._CourseBad

    # Any input failed. The numerals no longer follow this (CERT1f, Bill
    # 2026-11-20): they follow HEAD alone, see changeFail.
    def isFail(self):
        return self._GsiFail\
            or self._CdiFail\
            or not self._heading_valid()\
            or self._CourseBad

    def changeFail(self):
        if not self._heading_valid():
            for l in self.labels:
                l.setOpacity(0)
        else:
            for l in self.labels:
                l.setOpacity(1)

    def getCoursePointer(self):
        return self._courseSelect

    def setCoursePointer(self, course):
        if course != self._courseSelect:
            self._courseSelect = common.bounds(0, 360, course)
            if self.course_pointer is not None:
                self.course_pointer.setPolygon(self.course_pointer_polygon())
            if self.isVisible():
                self.update()

    coursePointer = property(getCoursePointer, setCoursePointer)

    def _source_color(self):
        """Active-source colour for the course pointer and CDI/GSI when
        source_auto_color is on: course_color (magenta) for a GPS source,
        vloc_color (green) for a VOR/LOC source. Returns None when auto-colouring
        is off or NAVSRC is unavailable or outside both source tables, so
        callers fall back to the static per-element colour."""
        if not getattr(self, "source_auto_color", False):
            return None
        src = self._navsrc_index()
        # NAVSRC 2/3 = GPS/GPS2 (magenta); 0/1 = NAV1/NAV2 (green).
        if src in NAVSRC_GPS_LABELS:
            return QColor(self.course_color)
        if src in NAVSRC_NAV_SLOTS:
            return QColor(self.vloc_color)
        return None

    def _course_pointer_color(self):
        return self._source_color() or QColor(self.course_color)

    def setNavsrc(self, value):
        if value != self._navsrc:
            self._navsrc = value
            # A bearing pointer on the CDI's new source would repeat it.
            self._drop_unavailable_bearings()
            # The CRS readout edits a per-source key (NAV1CRS / NAV2CRS), and
            # none at all on GPS: a source change ends a CRS edit rather than
            # leaving the knob on a key the readout no longer shows.
            if self._edit_field == "crs":
                self._release_edit_focus()
            # Recolour the course pointer now; the CDI/GSI recolour on next paint.
            if getattr(self, "course_pointer", None) is not None:
                _cp = self._course_pointer_color()
                self.course_pointer.setPen(QPen(_cp))
                self.course_pointer.setBrush(QBrush(_cp))
            if self.isVisible():
                self.update()

    def setFplstate(self, value):
        if value != self._fplstate:
            self._fplstate = value
            self._end_obs_edit_if_gone()
            if self.isVisible():
                self.update()

    def setGpssrc(self, value):
        if value != self._gpssrc:
            self._gpssrc = value
            self._end_obs_edit_if_gone()
            if self.isVisible():
                self.update()

    def _end_obs_edit_if_gone(self):
        # OBS ended (OBS OFF, an ACT/DTO, the source moved to the external
        # navigator): the knob has no OBS course to set, so the edit ends
        # rather than turning a readout that no longer answers it.
        if self._edit_field == "crs" and self._obs_edit and not self._gps_obs():
            self._release_edit_focus()

    def setNavtype(self, value):
        if value != self._navtype:
            self._navtype = value
            if self.isVisible():
                self.update()

    def setNavsupp(self, value):
        if value != self._navsupp:
            self._navsupp = value
            if self.isVisible():
                self.update()

    def setGsv(self, value):
        if value != self._gsv:
            self._gsv = value
            if self.isVisible():
                self.update()

    def setCdiv(self, value):
        if value != self._cdiv:
            self._cdiv = value
            if self.isVisible():
                self.update()

    def _course_valid(self):
        # A bad or failed COURSE has no direction to draw: the course pointer,
        # the deviation scale rotated to it and the CRS readout all go, rather
        # than showing the failed value (000) as a selected course (G66).
        return not (self._CourseBad or self._CourseFail)

    def _cdi_shown(self):
        # The deviation bar draws only on a usable lateral signal against a
        # usable course. Fail is tested as well as old/bad: the NAV flag shows
        # on fail, and the bar is gone whenever NAV shows, so a fail-only CDI
        # can no longer leave a centred "on course" bar under the flag (G66).
        return self.cdi_enabled and self._course_valid() \
            and not (self._CdiOld or self._CdiBad or self._CdiFail) \
            and not self._no_lateral_signal()

    # Failure flags (Bill, 2026-11-08): the HSI never tells the pilot about a
    # failure only by taking a symbol away. Each flag covers every reason its
    # symbols are removed, on the rose and the arc alike.
    def _heading_valid(self):
        # Old counts as failed (CERT1e, after CERT1b for the tapes): a heading
        # source that stopped while fix-gateway runs leaves HEAD old, not
        # failed, and the frozen card must not read as live.
        return not (self._HeadOld or self._HeadBad or self._HeadFail)

    def _hdg_flag_shown(self):
        return not self._heading_valid()

    def _nav_flag_shown(self):
        # Every reason _cdi_shown() drops the bar: CDI stale, invalid or failed,
        # no lateral signal (CDIV = 0), or no valid COURSE to draw it against.
        return self.cdi_enabled and (
            self._CdiOld or self._CdiBad or self._CdiFail
            or self._no_lateral_signal() or not self._course_valid())

    def _gs_expected(self):
        # GSV absent (an older gateway) leaves the GS on its own quality.
        return self.gsi_enabled and (self._gsv is None or self._gsv >= 0.5)

    def _gs_flag_shown(self):
        return self._gs_expected() \
            and (self._GsiOld or self._GsiBad or self._GsiFail)

    def _no_lateral_signal(self):
        # CDIV published and 0: the selected radio receives no lateral guidance.
        return self._cdiv is not None and self._cdiv < 0.5

    def setTofrom(self, value):
        if value != self._tofrom:
            self._tofrom = value
            if self.isVisible():
                self.update()

    # -- Bearing pointers (P5b.2) ------------------------------------------
    def _setBrg(self, n, value):
        v = common.bounds(0, 360, value)
        if v != self._brg[n]:
            self._brg[n] = v
            if self.isVisible():
                self.update()

    def _setBrgOld(self, n, old):
        self._brgOld[n] = old
        if self.isVisible():
            self.update()

    def _setBrgBad(self, n, bad):
        self._brgBad[n] = bad
        if self.isVisible():
            self.update()

    def _setBrgFail(self, n, fail):
        self._brgFail[n] = fail
        if self.isVisible():
            self.update()

    def _setBrgSrc(self, n, value):
        if value != self._brgSrc[n]:
            self._brgSrc[n] = value
            self._drop_unavailable_bearings()
            if self.isVisible():
                self.update()

    def _adf_changed(self, *_args):
        """ADF1FREQ or ADF1MODE moved (value or flag): repaint an ADF
        pointer's readout."""
        if self.isVisible():
            self.update()

    def _bearing_angle_deg(self, n):
        """On-screen needle angle for pointer n on the heading-up card:
        (BRGn - heading), normalised to [0, 360). 0 = straight up (lubber)."""
        return (self._brg[n] - self._heading) % 360.0

    def _bearing_color(self, n):
        """Pointer n's colour: bearing_color (cyan) whatever the source. Source
        colour (magenta GPS / green VLOC) is the CDI's alone (HSI-COLOR-001);
        a GPS bearing needle in magenta read as the course pointer drawn twice
        (HSIBRG1). Pointer 1 vs 2 is told apart by shape (single / double bar)
        and by its label, never by colour (HSI-COLOR-002)."""
        return QColor(self.bearing_color)

    def _brg_src_index(self, n):
        """Pointer n's BRGnSRC as 0..3 (VOR1/VOR2/GPS/GPS2), or None if
        unknown."""
        src = self._brgSrc[n]
        if src is None:
            return None
        s = int(round(src))
        return s if s in BRGSRC_LABELS else None

    def _cdi_src_index(self):
        """NAVSRC as the matching BRGnSRC index: NAV1 = VOR1 (0), NAV2 = VOR2
        (1), GPS = GPS (2), GPS2 = GPS2 (3) -- the two selectors share their
        numbering for the sources NAVSRC can name. BRGnSRC's ADF (4) has no
        NAVSRC twin, so it is never returned."""
        s = self._navsrc_index()
        return s if s in NAVSRC_NAV_SLOTS or s in NAVSRC_GPS_LABELS else None

    #: Each pointer's one source as its BRGnSRC value (HSIBRG4, Bill
    #: 2026-11-16), by the bearing#_source installation option (ADF2, Bill
    #: 2026-11-27): pointer 1 pairs with NAV1 (VOR1) or the ADF, pointer 2
    #: with NAV2 (VOR2) or the ADF. GPS is never a bearing source on this
    #: display; it shows as the CDI when the source tab selects it.
    _BEARING_SOURCE_OPTIONS = {1: {"vor1": 0, "adf1": BRGSRC_ADF},
                               2: {"vor2": 1, "adf1": BRGSRC_ADF}}
    _BEARING_SOURCE = {1: 0, 2: 1}

    def _bearing_source(self, n):
        """Pointer n's fixed source as a BRGnSRC value: its bearing#_source
        option, or the VOR of its own NAV (the default) when the option is
        unset or not one this pointer takes."""
        opt = str(getattr(self, "bearing%d_source" % n, "") or "").strip().lower()
        return self._BEARING_SOURCE_OPTIONS[n].get(opt, self._BEARING_SOURCE[n])

    def _bearing_is_adf(self, n):
        return self._bearing_source(n) == BRGSRC_ADF

    def _bearing_adf_no_bearing(self, n):
        """Pointer n is an ADF in ANT or OFF, the pilot's selections that
        measure no bearing: a readout, never a needle."""
        return self._bearing_is_adf(n) \
            and self._adf_mode() in (ADFMODE_ANT, ADFMODE_OFF)

    def _bearing_selectable(self, n):
        """Pointer n can be stepped on at run time: the layout enables it and
        its BRGnSRC key exists to carry the source."""
        return bool(getattr(self, "bearing%d_enabled" % n, False)) \
            and self.brgsrcdb[n] is not None

    def _bearing_offered(self, n):
        """Pointer n can be turned on now: selectable, and its fixed source is
        not the CDI's. A pointer on the CDI's own source would repeat the
        course pointer (Bill, 2026-11-12, HSIBRG1). An ADF pointer never
        repeats it: an ADF never drives the CDI."""
        if not self._bearing_selectable(n):
            return False
        src = self._bearing_source(n)
        return src == BRGSRC_ADF or src != self._cdi_src_index()

    def _bearing_selected(self, n):
        """The pilot has pointer n on, BRGnSRC holds its fixed source, and
        that source is not the CDI's. Any other BRGnSRC (GPS, or the other
        VOR, written by another display or the gateway) leaves this pointer
        Off here (HSIBRG4)."""
        if not self._bearing_offered(n) or not self._brgOn[n]:
            return False
        return self._brg_src_index(n) == self._bearing_source(n)

    def _bearing_on_pointers(self):
        """The pointers whose needles are on, as a tuple: (), (1,), (2,) or
        (1, 2) -- the key into _BEARING_STATES."""
        return tuple(n for n in (1, 2) if self._bearing_selected(n))

    def _bearing_states(self):
        """The BRG states a tap steps through, in order (HSIBRG4): every
        state of _BEARING_STATES whose pointers can all be on now. CDI on GPS:
        all four; CDI on NAV1: NONE, BRG 2; CDI on NAV2: NONE, BRG 1; one
        pointer in the layout: NONE and that one."""
        return [st for st in self._BEARING_STATES
                if all(self._bearing_offered(n) for n in st[1])]

    def _drop_unavailable_bearings(self):
        """Turn Off any pointer that can no longer be drawn: its source became
        the CDI's (a NAVSRC change), or BRGnSRC was set elsewhere to anything
        but its fixed source (GPS included). Off rather than merely hidden,
        so the BRG tab never reads NONE over a needle that comes back later;
        from BOTH the other pointer stays on."""
        for _n in (1, 2):
            if self._brgOn[_n] and not self._bearing_selected(_n):
                self._brgOn[_n] = False

    def _bearing_visible(self, n):
        """A bearing needle shows only when the pilot has it on (enabled by the
        layout, stepped on, not on the CDI's source), its key exists, the
        heading is valid (HSI-ANN-001 -- a bearing is heading-referenced), and
        its own BRGn is valid (HSI-FAIL-001)."""
        if not self._bearing_selected(n):
            return False
        if self.brgdb[n] is None:
            return False
        if not self._heading_valid():
            return False
        if self._brgOld[n] or self._brgBad[n] or self._brgFail[n]:
            return False
        # An ADF in ANT or OFF measures no bearing (roadmap 9.1): no needle,
        # whatever ADF1BRG's flags say.
        if self._bearing_is_adf(n) and self._adf_mode() in (ADFMODE_OFF,
                                                             ADFMODE_ANT):
            return False
        return True

    def _draw_bearing_needle(self, c, n):
        """Draw the RMI bearing needle for pointer n in viewport space, rotated
        to (BRGn - heading). Head (arrowhead) points at the station; a centre gap
        keeps the ownship symbol clear; the tail is the reciprocal. Pointer 1 is
        a single bar, pointer 2 a double bar (classic RMI). Cyan."""
        color = self._bearing_color(n)
        ang = self._bearing_angle_deg(n) * math.pi / 180.0
        ca = math.cos(ang)
        sa = math.sin(ang)

        def _p(lx, ly):
            return QPointF(self.cx + lx * ca - ly * sa, self.cy + ly * ca + lx * sa)

        ho = self.r * 0.80          # head tip radius (short of the numerals)
        to = self.r * 0.80          # tail end radius
        inner = self.r * 0.24       # centre gap half-length
        arr = self.tickSize         # arrowhead size
        w = max(2, int(getattr(self, "needle_width", 3)))
        pen = QPen(color, w)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        c.setPen(pen)
        c.setBrush(QBrush(color))
        offs = [0.0] if n == 1 else [-arr * 0.35, arr * 0.35]
        for off in offs:
            c.drawLine(_p(off, -inner), _p(off, -ho + arr))     # head shaft
            c.drawLine(_p(off, inner), _p(off, to))             # tail shaft
        # Single centred arrowhead at the head end (points to the station).
        c.drawPolygon(QPolygonF([_p(0.0, -ho), _p(arr * 0.55, -ho + arr),
                                 _p(-arr * 0.55, -ho + arr)]))

    def _adf_mode(self):
        """ADF1MODE as an int (0 OFF, 1 ANT, 2 ADF, 3 BFO), or None when the
        key is absent or failed: then the pointer follows ADF1BRG's flags
        alone."""
        it = self.adfmodedb
        if it is None or it.fail:
            return None
        try:
            return int(round(it.value))
        except (TypeError, ValueError):
            return None

    def _adf_freq_khz(self):
        """ADF1FREQ in kHz, or None when absent, bad or failed."""
        it = self.adffreqdb
        if it is None or it.bad or it.fail:
            return None
        try:
            return float(it.value)
        except (TypeError, ValueError):
            return None

    def _adf_freq_text(self):
        """The tuned frequency as the pilot reads it: "352", "1592.5", or
        "---" when it is not known. The pilot identifies the station aurally
        on it, so it stays up whenever an ADF pointer's readout does."""
        f = self._adf_freq_khz()
        if f is None:
            return "---"
        f = round(f * 2.0) / 2.0          # the 0.5 kHz tuning step
        return "%d" % f if f == int(f) else "%.1f" % f

    def _bearing_ident(self, n):
        """The ident of the NDB an ADF pointer is tuned to, LOOKED UP from the
        navaids pack (the nearest NDB on ADF1FREQ within 75 NM), or "". Never
        decoded from the signal: the readout draws it in a lighter style with
        no verified mark (ADF decision 3, Bill 2026-11-27). Cached per
        frequency and ~1 NM of position, so a paint does no pack work."""
        if not self._bearing_is_adf(n) or not self._bearing_selected(n):
            return ""
        # A receiver that is off has no station to name (Bill, 2026-12-01).
        if self._adf_mode() == ADFMODE_OFF:
            return ""
        f = self._adf_freq_khz()
        lat = self._position_value(self._latdb)
        lon = self._position_value(self._londb)
        path = str(getattr(self, "navaid_db_path", "") or "")
        if f is None or lat is None or lon is None or not path:
            return ""
        key = (path, f, round(lat, 2), round(lon, 2))
        if self._ndb_ident_cache[0] == key:
            return self._ndb_ident_cache[1]
        # The lookup reads SQLite, so it is not core: resolved by name, and
        # only here, where a panel has configured a pack.
        if self._ndb_lookup is None or self._ndb_lookup_path != path:
            self._ndb_lookup = instrument_table.lookup("ndb_ident")(path)
            self._ndb_lookup_path = path
        ident = self._ndb_lookup.ident(f, lat, lon)
        self._ndb_ident_cache = (key, ident)
        return ident

    @staticmethod
    def _position_value(item):
        if item is None or item.old or item.bad or item.fail:
            return None
        try:
            return float(item.value)
        except (TypeError, ValueError):
            return None

    def _bearing_src_label(self, n):
        """Bearing-source annunciation text for pointer n: "1 GPS" / "2 VOR1"
        etc. The leading digit ties the label to its needle (single/double bar).
        An ADF carries its tuned frequency, "2 ADF 352", and "2 ANT 352" in
        ANT mode, which has no needle. An ADF switched OFF reads "2 ADF OFF":
        no frequency, since the receiver is not tuned to anything it reports
        (Bill, 2026-12-01). Empty when the source is unknown."""
        src = self._brgSrc[n]
        if src is None:
            return ""
        s = int(round(src))
        name = BRGSRC_LABELS.get(s, "")
        if not name:
            return ""
        if s == BRGSRC_ADF:
            if self._adf_mode() == ADFMODE_OFF:
                return "%d %s OFF" % (n, name)
            if self._adf_mode() == ADFMODE_ANT:
                name = "ANT"
            return "%d %s %s" % (n, name, self._adf_freq_text())
        return "%d %s" % (n, name)

    def _bearing_corner_label(self, n):
        """(text, invalid) for pointer n's bottom-corner label, or ("", False)
        when none is drawn. A pointer that is on carries its source ("1 VOR1",
        "2 ADF 352"), with a trailing "X" when its BRGn is invalid. ANT and
        OFF are the pilot's choice, not a failure: "2 ANT 352" and "2 ADF
        OFF", no X and no needle (Bill, 2026-12-01: OFF in amber with an X
        read as the no-station fault). An Off pointer that can be turned on shows "1 OFF"
        as a tap target only where there is no BRG tab; under `top_panel` the
        tab carries the state and the corner stays clear."""
        if not self._bearing_selected(n):
            if not self._bearing_offered(n) \
                    or getattr(self, "readout_layout", "top_panel") == "top_panel":
                return "", False
            return "%d OFF" % n, False
        txt = self._bearing_src_label(n)
        if not txt:
            return "", False
        invalid = (self.brgdb[n] is None or self._brgOld[n]
                   or self._brgBad[n] or self._brgFail[n])
        if self._bearing_is_adf(n):
            if self._bearing_adf_no_bearing(n):
                invalid = False
        return (txt + " X" if invalid else txt), invalid

    #: Opacity of the looked-up NDB ident beside an ADF readout: dimmer than
    #: the readout, so it never reads as part of what the receiver reports,
    #: but readable at a glance. 150 drew a dark teal that was the hardest
    #: thing on the HSI to read (Bill, 2026-12-01); 205 is a mid cyan.
    _IDENT_ALPHA = 205

    def _draw_bearing_corner_label(self, c, n, txt, invalid):
        """Draw pointer n's corner label at its corner (1 bottom-left, 2
        bottom-right), the looked-up NDB ident after it in the lighter style,
        and store the tap target over both."""
        lf = QFont(self.font_family)
        lf.setPixelSize(int(self.fontSize * 0.85))
        c.setFont(lf)
        fm = c.fontMetrics()
        ident = self._bearing_ident(n)
        gap = fm.horizontalAdvance(" ") if ident else 0
        tw_main = fm.horizontalAdvance(txt)
        tw = tw_main + gap + (fm.horizontalAdvance(ident) if ident else 0)
        th = fm.height()
        _bc = QColor(255, 150, 0) if invalid else self._bearing_color(n)
        ly = self._bearing_label_baseline(fm)
        if n == 1:
            lx = qRound(self.width() * 0.03)
        else:
            lx = qRound(self.width() * 0.97 - tw)
        c.setPen(QPen(_bc))
        c.drawText(lx, ly, txt)
        if ident:
            _ic = QColor(_bc)
            _ic.setAlpha(self._IDENT_ALPHA)
            c.setPen(QPen(_ic))
            c.drawText(lx + tw_main + gap, ly, ident)
        pad = int(self.fontSize * 0.5)
        self._brg_label_rect[n] = (lx - pad, ly - fm.ascent() - pad,
                                   tw + 2 * pad, th + 2 * pad)

    # -- Arc orientation mode (P5b.3) --------------------------------------
    # The forward heading sector (+/- ARC_HALF_DEG, so 120 deg total) is spread
    # LINEARLY across the widget width at an expanded angular scale, bowed down
    # at the edges so it reads as a compass arc. Every heading-referenced element
    # (ticks, numerals, heading bug, track diamond, bearing needles, course/CDI)
    # is placed through _arc_band_point / _arc_in_sector so they all share the one
    # scale. This is a SEPARATE paint path -- it never touches the rose bake or
    # the view rotation, so the north_up/heading_up/track_up rose is unchanged.
    #
    # DECISION (pyEfis#133, 2026-08-23): this widget is an HSI, and its arc
    # mode's CDI stays COURSE-BOUND -- the deviation bar and dots are drawn at
    # ownship, perpendicular to the course line, so the whole CDI rotates with
    # the course pointer as heading/course change. That is _draw_arc_course's
    # behaviour today and it is staying. Precedent: Garmin G1000/G3X Touch PFD
    # HSI, both of which keep the CDI bound to the course arrow in ARC mode.
    #
    # This was flagged because it borrows the arc idiom from transport-category
    # Navigation Displays (Boeing 737 ND, Airbus ND), which instead show a
    # SCREEN-FIXED deviation scale at the display edge -- confirmed against
    # authoritative 737 avionics material (see #133). That is a genuinely
    # different idiom, not a variant of this one, so it does not belong here:
    # it is scoped to a separate Navigation Display mode on the moving-map
    # instrument (pyEfis#134), which this HSI widget does not implement and
    # must not grow toward. If a screen-fixed deviation scale is ever wanted
    # on THIS widget, that is a reopening of #133, not a tweak to arc mode.
    ARC_HALF_DEG = 60.0

    @staticmethod
    def _rel_angle(a, b):
        """Shortest signed (a - b) in (-180, 180]."""
        d = (a - b) % 360.0
        if d > 180.0:
            d -= 360.0
        return d

    def _arc_params(self):
        """Arc screen geometry, cached by (w, h, fontSize):
        (cx, top_y, own_y, half_w, sag). The forward +/-ARC_HALF_DEG sector maps
        linearly onto x in [cx-half_w, cx+half_w] (so the scale is half_w /
        ARC_HALF_DEG px per heading degree -- larger than the full rose's
        r*pi/180, the expansion), and the band bows down by sag*frac^2."""
        w = self.width()
        h = self.height()
        key = (w, h, float(self.fontSize))
        cached = getattr(self, "_arc_cache", None)
        if cached is not None and cached[0] == key:
            return cached[1]
        cx = w / 2.0
        half_w = 0.94 * cx
        top_y = self.fontSize * 1.7          # band y at the lubber (rel=0)
        # Clear the top-panel/split integral readouts: resizeEvent set a top
        # gutter for those layouts, so drop the band below it.
        g = getattr(self, "_gutter", 0.0) or 0.0
        if g > 0.0:
            top_y = g + self.fontSize * 0.9
        sag = min(h * 0.16, half_w * 0.34)   # downward bow at the sector edges
        own_y = h * 0.82                      # ownship near lower centre
        params = (cx, top_y, own_y, half_w, sag)
        self._arc_cache = (key, params)
        return params

    def _arc_scale(self):
        """The arc angular-scale factor: screen px per heading degree along the
        band. This is the 'new scale factor' arc mode adds; it exceeds the full
        rose's edge scale (r * pi/180) so the forward sector reads expanded."""
        cx, top_y, own_y, half_w, sag = self._arc_params()
        return half_w / self.ARC_HALF_DEG

    def _arc_in_sector(self, bearing):
        """True when `bearing` falls inside the shown forward sector."""
        return abs(self._rel_angle(bearing, self._heading)) <= self.ARC_HALF_DEG + 1e-9

    def _arc_band_point(self, bearing):
        """Screen (x, y) on the compass band for a world `bearing` at the current
        heading. rel=0 (straight ahead) sits at the top lubber (cx, top_y);
        +rel goes right, -rel left, linearly; y bows down by sag*frac^2."""
        cx, top_y, own_y, half_w, sag = self._arc_params()
        frac = self._rel_angle(bearing, self._heading) / self.ARC_HALF_DEG
        return cx + frac * half_w, top_y + sag * frac * frac

    def _paint_arc(self, event):
        """Expanded forward-arc HSI. A decluttered forward-sector compass, drawn
        directly in viewport space (no rose bake, no view rotation)."""
        c = QPainter(self.viewport())
        c.setRenderHint(QPainter.RenderHint.Antialiasing)
        c.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        cx, top_y, own_y, half_w, sag = self._arc_params()
        fg = QColor(self.fg_color)

        # 1. Compass band ticks (every 5 deg in-sector), weight/length hierarchy
        # matching the rose; each tick fans slightly toward ownship. The loops
        # step from the 5-deg mark at or below the left sector edge, so ticks and
        # numerals sit on true compass marks at any heading (AER-5920).
        first = int(math.floor((self._heading - self.ARC_HALF_DEG) / 5.0)) * 5
        last = int(math.ceil(self._heading + self.ARC_HALF_DEG))
        marks = range(first, last + 1, 5)
        for d in marks:
            cnt = d % 360
            if not self._arc_in_sector(cnt):
                continue
            if cnt % 90 == 0:
                tlen = self.tickSize * 1.25; tw = self.fontSize * 0.055
            elif cnt % 30 == 0:
                tlen = self.tickSize * 1.15; tw = self.fontSize * 0.045
            elif cnt % 10 == 0:
                tlen = self.tickSize; tw = self.fontSize * 0.03
            else:
                tlen = self.tickSize * 0.5; tw = self.fontSize * 0.018
            bx, by = self._arc_band_point(cnt)
            dx = cx - bx; dy = own_y - by
            dl = math.hypot(dx, dy) or 1.0
            ix = bx + dx / dl * tlen
            iy = by + dy / dl * tlen
            c.setPen(QPen(fg, max(1.0, tw)))
            c.drawLine(QLineF(bx, by, ix, iy))

        # 2. Numerals (screen-upright) at 30-deg, cardinal letters at 90-deg,
        # just inside the band. Hidden on an invalid heading alone (matches the
        # rose label opacity; CERT1f).
        if self._heading_valid():
            nsize = max(10, int(self.fontSize * getattr(self, "numeral_scale", 1.5)))
            nf = QFont(self.font_family); nf.setPixelSize(nsize)
            c.setFont(nf); c.setPen(QPen(fg))
            _bw = nsize * 3.0; _bh = nsize * 1.6
            for d in marks:
                cnt = d % 360
                if cnt % 30 != 0 or not self._arc_in_sector(cnt):
                    continue
                txt = self.cardinal[cnt // 90] if cnt % 90 == 0 else str(cnt // 10)
                bx, by = self._arc_band_point(cnt)
                dx = cx - bx; dy = own_y - by
                dl = math.hypot(dx, dy) or 1.0
                lx = bx + dx / dl * (self.tickSize * 1.4 + nsize * 0.7)
                ly = by + dy / dl * (self.tickSize * 1.4 + nsize * 0.7)
                c.drawText(QRectF(lx - _bw / 2, ly - _bh / 2, _bw, _bh),
                           int(Qt.AlignmentFlag.AlignCenter), txt)

        # 2b. Turn-rate trend (ATT1b) along the band, under the lubber.
        if self._turn_trend_shown():
            self._draw_turn_trend_arc(c)

        # 3. Top lubber triangle at (cx, top_y), pointing UP at the band.
        _lub = self.fontSize * 0.7
        lubber = QPolygonF([
            QPointF(cx - _lub * 0.55, top_y - _lub),
            QPointF(cx + _lub * 0.55, top_y - _lub),
            QPointF(cx, top_y + _lub * 0.35),
        ])
        c.setPen(QPen(fg, max(1, int(self.fontSize * 0.05))))
        c.setBrush(QBrush(fg))
        c.drawPolygon(lubber)

        # 4. Bearing needles (P5b.2) + course/CDI, drawn from ownship toward the
        # band. Bearing needles first so the deviation bar is never overridden.
        for _n in (1, 2):
            if self._bearing_visible(_n):
                self._draw_arc_bearing_needle(c, _n, cx, own_y)

        self._showCDI = self._cdi_shown()
        self._showGSI = self._gs_expected() and not self._gs_flag_shown()
        if self.cdi_enabled or self.gsi_enabled:
            self._draw_arc_course(c, cx, own_y)

        # 5. Heading bug + track diamond as band markers (in-sector only).
        _hbc = self._hdg_bug_color()
        if getattr(self, "heading_bug_enabled", False) and self._heading_valid() \
                and _hbc is not None:
            if self._arc_in_sector(self._hdgBug):
                self._draw_arc_band_marker(c, self._hdgBug, _hbc, "bug")
        if self._track_visible() and self._heading_valid() \
                and self._arc_in_sector(self._track):
            self._draw_arc_band_marker(c, self._track, QColor(self.track_color), "diamond")

        # 6. Ownship symbol at (cx, own_y), pointing up.
        _sym = getattr(self, "center_symbol", "aircraft")
        if _sym != "none":
            s = min(half_w, own_y - top_y) * 0.10
            ac_pen = QPen(fg, max(1.5, self.fontSize * 0.05))
            ac_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            ac_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            c.setPen(ac_pen); c.setBrush(QColor(Qt.GlobalColor.transparent))
            c.drawLine(QLineF(cx, own_y - s, cx, own_y + s))
            c.drawLine(QLineF(cx - s, own_y, cx + s, own_y))
            c.drawLine(QLineF(cx - s * 0.4, own_y + s * 0.7, cx + s * 0.4, own_y + s * 0.7))

        # 7. Nav-source + bearing-source labels (same annunciations + tap targets
        # as the rose path), then the integral readouts.
        self._draw_arc_source_labels(c)
        self._draw_readouts(c)

        # 8. Warning flags (same rules as the rose path).
        self._showHdgFlag = self._hdg_flag_shown()
        if self._showHdgFlag:
            self._draw_flag(c, "HDG", cx, top_y)
        self._showNavFlag = self._nav_flag_shown()
        if self._showNavFlag:
            self._draw_flag(c, "NAV", cx, own_y - self.fontSize * 2.0)
        self._showGsFlag = self._gs_flag_shown()
        if self._showGsFlag:
            self._draw_flag(c, "GS", self.width() - self.fontSize * 1.5, own_y)

    def _draw_arc_bearing_needle(self, c, n, ox, oy):
        """Arc bearing needle: a line from ownship (ox, oy) to the band point of
        BRGn with an arrowhead at the band; hidden when out of the forward
        sector (forward clip). Single bar for pointer 1, double for pointer 2."""
        if not self._arc_in_sector(self._brg[n]):
            return
        color = self._bearing_color(n)
        bx, by = self._arc_band_point(self._brg[n])
        dx = bx - ox; dy = by - oy
        dl = math.hypot(dx, dy) or 1.0
        ux, uy = dx / dl, dy / dl
        px, py = -uy, ux                       # unit perpendicular
        w = max(2, int(getattr(self, "needle_width", 3)))
        pen = QPen(color, w); pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        c.setPen(pen); c.setBrush(QBrush(color))
        gap = min(dl * 0.28, self.tickSize * 2.0)   # centre gap past the ownship
        arr = self.tickSize
        offs = [0.0] if n == 1 else [-arr * 0.35, arr * 0.35]
        for off in offs:
            sx = ox + px * off; sy = oy + py * off
            c.drawLine(QLineF(sx + ux * gap, sy + uy * gap,
                              bx - ux * arr, by - uy * arr))
        tip = QPointF(bx, by)
        l = QPointF(bx - ux * arr + px * arr * 0.55, by - uy * arr + py * arr * 0.55)
        r = QPointF(bx - ux * arr - px * arr * 0.55, by - uy * arr - py * arr * 0.55)
        c.drawPolygon(QPolygonF([tip, l, r]))

    def _draw_arc_course(self, c, ox, oy):
        """Arc course pointer + lateral CDI: the pointer runs from ownship toward
        the COURSE band point (when in sector); the deviation dots and CDI bar sit
        at ownship, perpendicular to the course line, so the CDI angle tracks the
        arc scale. GS is the screen-fixed right-side scale, shared with the rose.
        Course-bound by decision, not by default -- see pyEfis#133; a
        screen-fixed lateral scale is the Navigation Display idiom and belongs
        on the moving-map ND mode (pyEfis#134), not here."""
        if self.cdi_enabled and self._course_valid() \
                and self._arc_in_sector(self._courseSelect):
            bx, by = self._arc_band_point(self._courseSelect)
            dx = bx - ox; dy = by - oy
            dl = math.hypot(dx, dy) or 1.0
            ux, uy = dx / dl, dy / dl
            px, py = -uy, ux
            bar = min(self._arc_params()[3], oy - self._arc_params()[1]) * 0.22
            # deviation dots
            c.setPen(QPen(QColor(self.fg_color))); c.setBrush(QBrush(QColor(self.fg_color)))
            dotr = max(1.5, self.tickSize * 0.16)
            for dev in (-1.0, -2.0/3.0, -1.0/3.0, 1.0/3.0, 2.0/3.0, 1.0):
                c.drawEllipse(QPointF(ox + px * dev * bar, oy + py * dev * bar), dotr, dotr)
            cpc = self._course_pointer_color()
            cw = max(2, int(getattr(self, "needle_width", 3)))
            c.setPen(QPen(cpc, cw)); c.setBrush(QBrush(cpc))
            arr = self.tickSize
            c.drawLine(QLineF(ox + ux * bar, oy + uy * bar, bx - ux * arr, by - uy * arr))
            tip = QPointF(bx, by)
            l = QPointF(bx - ux * arr + px * arr * 0.55, by - uy * arr + py * arr * 0.55)
            r = QPointF(bx - ux * arr - px * arr * 0.55, by - uy * arr - py * arr * 0.55)
            c.drawPolygon(QPolygonF([tip, l, r]))
            if self._showCDI:
                off = self._courseDeviation * bar
                c.drawLine(QLineF(ox + px * off - ux * bar, oy + py * off - uy * bar,
                                  ox + px * off + ux * bar, oy + py * off + uy * bar))
        if self.gsi_enabled and (self._gsv is None or self._gsv >= 0.5):
            gx = self.width() - self.fontSize * 1.5
            gy0 = self._arc_params()[2]                 # own_y
            grange = min(self.width(), self.height()) * 0.16
            c.setPen(QPen(QColor(self.fg_color))); c.setBrush(QBrush(QColor(self.fg_color)))
            gdot = max(1.5, self.tickSize * 0.16)
            c.drawLine(QLineF(gx - self.tickSize * 0.55, gy0, gx + self.tickSize * 0.55, gy0))
            for dev in (-1.0, -0.5, 0.5, 1.0):
                c.drawEllipse(QPointF(gx, gy0 - dev * grange), gdot, gdot)
            if self._showGSI:
                gsc = self._source_color() or QColor(self.needle_color)
                c.setPen(QPen(gsc)); c.setBrush(QBrush(gsc))
                gy = gy0 - self._glideSlopeIndicator * grange
                ds = self.tickSize * 0.6
                c.drawPolygon(QPolygonF([QPointF(gx, gy - ds), QPointF(gx + ds, gy),
                                         QPointF(gx, gy + ds), QPointF(gx - ds, gy)]))

    def _draw_arc_band_marker(self, c, bearing, color, shape):
        """A small marker (heading 'bug' or track 'diamond') on the arc band at
        `bearing`."""
        bx, by = self._arc_band_point(bearing)
        s = self.tickSize * 0.55
        c.setPen(QPen(color)); c.setBrush(QBrush(color))
        if shape == "diamond":
            c.drawPolygon(QPolygonF([QPointF(bx, by - s), QPointF(bx + s, by),
                                     QPointF(bx, by + s), QPointF(bx - s, by)]))
        else:                                            # heading bug (notched)
            w = s * 1.1; h = s * 1.6
            c.drawPolygon(QPolygonF([
                QPointF(bx - w, by + h), QPointF(bx - w, by),
                QPointF(bx - w * 0.35, by), QPointF(bx - w * 0.35, by + h * 0.5),
                QPointF(bx + w * 0.35, by + h * 0.5), QPointF(bx + w * 0.35, by),
                QPointF(bx + w, by), QPointF(bx + w, by + h)]))

    def _draw_arc_source_labels(self, c):
        """Nav-source annunciation (top-left, unless `readout_layout: top_panel`
        draws it as a tab via _draw_source_tab -- pyEfis#140) + per-pointer
        bearing-source labels (bottom corners), with the same tap targets as
        the rose path."""
        self._source_label_rect = None
        if getattr(self, "readout_layout", "top_panel") != "top_panel" \
                and getattr(self, "source_label_enabled", True):
            label = self._source_label()
            if label:
                c.setPen(QPen(self._source_color() or QColor(self.course_color)))
                lf = QFont(self.font_family); lf.setPixelSize(int(self.fontSize))
                c.setFont(lf); fm = c.fontMetrics()
                lx = qRound(self.width() * 0.03); ly = self._source_label_baseline(fm)
                c.drawText(lx, ly, label)
                pad = int(self.fontSize * 0.5)
                self._source_label_rect = (lx - pad, ly - fm.ascent() - pad,
                                           fm.horizontalAdvance(label) + 2 * pad,
                                           fm.height() + 2 * pad)
                self._draw_supplemental_mark(c, lx, ly + fm.descent(),
                                             fm.horizontalAdvance(label))
        self._brg_label_rect = {1: None, 2: None}
        for _n in (1, 2):
            txt, invalid = self._bearing_corner_label(_n)
            if not txt:
                continue
            # A valid pointer clipped outside the forward sector draws no
            # needle (_draw_arc_bearing_needle); its label must not outlive
            # it, or the annunciation reads as "on screen" when it is not.
            # Invalid pointers keep the label regardless of sector -- the
            # failure is real regardless of where the stale bearing points.
            # An Off pointer's label is a control, not a needle's annunciation.
            # ANT and OFF draw no needle at all, so the label has nothing to
            # outlive, wherever the stale bearing points (AER-7024 found OFF
            # vanishing here once it stopped being flagged invalid).
            if self._bearing_selected(_n) and not invalid \
                    and not self._bearing_adf_no_bearing(_n) \
                    and not self._arc_in_sector(self._brg[_n]):
                continue
            self._draw_bearing_corner_label(c, _n, txt, invalid)

    @staticmethod
    def _send_key(key, value):
        """Set a FIX key and send it to fix-gateway. fix.db.set_value() alone
        only changes pyEfis's local copy (pyEfis #294): the source taps looked
        right on the glass while the gateway's select never re-routed."""
        item = fix.db.get_item(key)
        item.value = value
        item.output_value()

    def _step_bearing_state(self):
        """Step the BRG state to the next one _bearing_states() offers:
        NONE -> BRG 1 -> BRG 2 -> BOTH -> NONE, less any state that would
        repeat the CDI or needs a pointer the layout lacks (HSIBRG4). Turning
        a pointer on writes its fixed source to BRGnSRC if it is not there
        already, so the fix-gateway select re-routes the canonical BRGn
        (one-key-one-writer); Off is this display's own state and leaves
        BRGnSRC as it was."""
        states = [st[1] for st in self._bearing_states()]
        if len(states) < 2:
            return
        cur = self._bearing_on_pointers()
        i = states.index(cur) if cur in states else 0
        nxt = states[(i + 1) % len(states)]
        for n in (1, 2):
            if n in nxt:
                src = self._bearing_source(n)
                if self._brg_src_index(n) != src:
                    self._send_key("BRG%dSRC" % n, float(src))
                    # Track the write at once; the item's own valueChanged
                    # lands the same value through _setBrgSrc.
                    self._brgSrc[n] = float(src)
            self._brgOn[n] = n in nxt
        self.update()

    def mousePressEvent(self, event):
        # Tapping the nav-source annunciation cycles the source: GPS -> NAV1 ->
        # NAV2 -> GPS (NAVSRC 2/0/1). GPS2 (3) is not in the cycle (nothing
        # writes it yet); a tap on it goes to NAV1, as from GPS. Anywhere
        # else, default handling.
        r = getattr(self, "_source_label_rect", None)
        if r is not None and getattr(self, "navsrcdb", None) is not None:
            px, py = event.pos().x(), event.pos().y()
            if r[0] <= px <= r[0] + r[2] and r[1] <= py <= r[1] + r[3]:
                cur = self._navsrc_index()
                nxt = 0 if cur is None or cur in NAVSRC_GPS_LABELS else (cur + 1) % 3
                self._send_key("NAVSRC", float(nxt))
                event.accept()
                return
        # Tapping the BRG tab, or either bearing-source corner label where
        # there is no tab, steps the BRG state (_step_bearing_state).
        px, py = event.pos().x(), event.pos().y()
        labels = getattr(self, "_brg_label_rect", None) or {}
        for rr in (getattr(self, "_brg_tab_rect", None),
                   labels.get(1), labels.get(2)):
            if rr is not None and rr[0] <= px <= rr[0] + rr[2] \
                    and rr[1] <= py <= rr[1] + rr[3]:
                self._step_bearing_state()
                event.accept()
                return
        # Touching the HDG or CRS readout gives it edit focus for the knob
        # (pyEfis #309). Checked after the source taps above, so those keep
        # working exactly as before wherever they overlap.
        field = self._edit_field_at(event.position())
        if field is not None:
            ctl = self._encoder_controller()
            if ctl is not None:
                self._edit_pending = field
                try:
                    ctl.touch_focus(self)
                finally:
                    self._edit_pending = None
                event.accept()
                return
        super(HSI, self).mousePressEvent(event)

    # --- touch-select + knob edit: HDG -> HEADBUG, CRS -> NAV1CRS/NAV2CRS ----
    # (pyEfis #309). The screen's EncoderController owns focus, the timeout and
    # the knob routing (pyEfis #308); this widget answers its enc_* calls for
    # whichever readout was touched. Every step is written straight to the
    # bus, the way a heading or OBS knob moves the bug as it turns, so a
    # timeout ends the edit and keeps the value -- there is nothing to revert.

    def _fix_item(self, key):
        if not key:
            return None
        try:
            return fix.db.get_item(key)
        except Exception:
            return None

    def _navsrc_index(self):
        if self._navsrc is None:
            return None
        try:
            return int(round(self._navsrc))
        except (TypeError, ValueError):
            return None

    def _gps_obs(self):
        """True when the CRS knob sets a GPS OBS course (OBS3): the CDI is
        on GPS, GPS guidance is the internal plan (GPSSRC 0, or no GPSSRC),
        and the engine says it is in OBS (FPLSTATE = 4). Read from the
        engine's state only; with no FPLSTATE key this is never true."""
        if self._navsrc_index() != 2 or self._fplstate is None:
            return False
        try:
            if int(self._fplstate) != FPLSTATE_OBS:
                return False
            if self._gpssrc is not None and int(round(self._gpssrc)) != 0:
                return False
        except (TypeError, ValueError):
            return False
        return self._fix_item("FPLCMD") is not None

    def _edit_key(self, field):
        """The FIX key a readout writes, or None when it is not editable now:
        CRS has no key on a GPS source (or with no NAVSRC). In GPS OBS it
        has none either -- it sends commands (_gps_obs)."""
        if field == "hdg":
            return "HEADBUG" if self.hdgbugdb is not None else None
        if field == "crs":
            return CRS_EDIT_KEYS.get(self._navsrc_index())
        return None

    def _field_editable(self, field):
        if not getattr(self, "touch_edit", False):
            return False
        if field == "crs" and self._gps_obs():
            return True
        return self._fix_item(self._edit_key(field)) is not None

    def _crs_display(self):
        """The course the CRS readout shows. While CRS is being edited that is
        the edited key itself: COURSE only follows it after fix-gateway's
        select runs, and the knob has to answer at once."""
        if self._edit_field == "crs" and self._obs_edit:
            return self._obs_value
        if self._edit_field == "crs" and self._edit_item is not None:
            return self._edit_item.value
        if not self._course_valid():
            return None                   # dashed: "---°"
        return self._courseSelect

    def _min_touch_px(self):
        main = getattr(getattr(self, "myparent", None), "parent", None)
        try:
            qscreen = self.screen()
        except Exception:
            qscreen = None
        try:
            return display_metrics.mm_to_px(
                EDIT_TOUCH_MM, getattr(main, "screenWidth", None),
                getattr(main, "screenHeight", None),
                getattr(main, "screenDiagonalInches", None), qscreen)
        except Exception:
            return display_metrics.mm_to_px(EDIT_TOUCH_MM)

    def _touch_rect(self, box):
        """``box`` grown to the gloved-finger minimum (hit-testing only)."""
        m = self._min_touch_px()
        dx = max(0.0, (m - box.width()) / 2.0)
        dy = max(0.0, (m - box.height()) / 2.0)
        return QRectF(box).adjusted(-dx, -dy, dx, dy)

    def _edit_field_at(self, pos):
        """The editable readout under ``pos`` (viewport coordinates), or None.
        Where two grown targets overlap, the nearer box centre wins."""
        best = None
        for field, (box, _marks, _bounds) in self._edit_rects.items():
            if not self._field_editable(field):
                continue
            if not self._touch_rect(box).contains(QPointF(pos)):
                continue
            d = QLineF(box.center(), QPointF(pos)).length()
            if best is None or d < best[0]:
                best = (d, field)
        return best[1] if best else None

    def edit_focus_key(self, key):
        """The ``focus`` action (EncoderController.focus_key): take focus on
        the shown readout that edits ``key``, as a touch on it would. CRS
        answers for the key it edits now, so it follows NAVSRC; the GPS OBS
        course has no key and cannot be named."""
        for field in ("hdg", "crs"):
            if field in self._edit_rects and self._field_editable(field) \
                    and self._edit_key(field) == key:
                ctl = self._encoder_controller()
                if ctl is None:
                    return False
                if ctl.focused_instrument() is self and self._edit_field != field:
                    ctl.release_focus()
                self._edit_pending = field
                try:
                    return ctl.touch_focus(self)
                finally:
                    self._edit_pending = None
        return False

    def edit_focus_hit(self, global_pos):
        """EncoderController.focus_hit: is a press on the focused readout? A
        press anywhere else -- including the other readout -- releases focus,
        and the press then reaches mousePressEvent, which may refocus."""
        if self._edit_field is None:
            return False
        try:
            local = self.viewport().mapFromGlobal(QPointF(global_pos))
        except (AttributeError, RuntimeError):
            return False
        return self._edit_field_at(local) == self._edit_field

    def _encoder_controller(self):
        w = self.parent()
        while w is not None:
            ctl = getattr(w, "encoder_controller", None)
            if ctl is not None:
                return ctl
            w = w.parent()
        return None

    def _release_edit_focus(self):
        ctl = self._encoder_controller()
        if ctl is not None and ctl.focused_instrument() is self:
            ctl.release_focus()
        else:
            self.enc_highlight(False)

    def enc_select(self):
        field = self._edit_pending
        if not self._field_editable(field):
            return False
        self._edit_field = field
        if field == "crs" and self._gps_obs():
            # The knob starts from the course the readout shows: the
            # engine's OBS course, through GPSCRS -> COURSE.
            self._edit_item = None
            self._obs_edit = True
            try:
                self._obs_value = int(round(float(self._courseSelect or 0.0))) % 360
            except (TypeError, ValueError):
                self._obs_value = 0
            self._obs_sent = self._obs_value
        else:
            self._edit_item = self._fix_item(self._edit_key(field))
        self.update()
        return True

    def enc_highlight(self, onoff):
        if not onoff:
            if self._obs_edit:
                # A timeout or a tap away ends the edit on the last value
                # turned to, not on whatever the rate gate let through.
                self._obs_flush()
                self._obs_edit = False
            self._edit_field = None
            self._edit_item = None
            self.update()

    def enc_changed(self, steps):
        return self._edit_step(steps * EDIT_FINE_DEG)

    def enc_outer_changed(self, steps):
        return self._edit_step(steps * EDIT_COARSE_DEG)

    def _edit_step(self, delta):
        if self._edit_field == "crs" and self._obs_edit:
            self._obs_send((int(self._obs_value or 0) + int(delta)) % 360)
            return True
        item = self._edit_item
        if self._edit_field is None or item is None:
            return False
        # Step from the whole degree the readout shows, wrapping through 360.
        try:
            cur = int(round(float(item.value or 0.0)))
        except (TypeError, ValueError):
            cur = 0
        self._write_edit((cur + int(delta)) % 360)
        return True

    def _write_edit(self, value):
        """Write the focused key and send it to fix-gateway. A local
        ``value`` assignment alone never leaves pyEfis (pyEfis #294)."""
        item = self._edit_item
        item.value = float(value)
        # _edit_key's keys, which fix-gateway's writer scan cannot follow
        # here (ARCHG2b).
        item.output_value()  # writes: HEADBUG, NAV1CRS, NAV2CRS
        self.update()

    def enc_clicked(self):
        """Push. HDG: sync the bug to the current heading. CRS: centre the
        CDI with a TO indication by setting the course to the bearing to the
        station. Where the push cannot act -- heading invalid, a localizer, or
        no valid bearing -- it ends the edit instead."""
        if self._edit_field == "hdg":
            if not self._heading_valid():
                return False
            self._write_edit(int(round(float(self._heading or 0.0))) % 360)
            return True
        if self._edit_field == "crs" and self._obs_edit:
            brg = self._obs_bearing()
            if brg is None:
                return False
            self._obs_send(int(round(brg)) % 360)
            return True
        if self._edit_field == "crs":
            brg = self._station_bearing()
            if brg is None:
                return False
            self._write_edit(int(round(brg)) % 360)
            return True
        return False

    def _obs_send(self, value):
        """Turn the OBS course to *value*: the readout follows at once, and
        ``FPLCMD OBS <value>`` goes out now or, inside
        OBS_SEND_INTERVAL_MS of the last one, when that gap ends."""
        self._obs_value = value
        self.update()
        now = self._obs_clock()
        gap = OBS_SEND_INTERVAL_MS / 1000.0
        if self._obs_sent_at is None or now - self._obs_sent_at >= gap:
            self._obs_flush()
        elif not self._obs_timer.isActive():
            wait = gap - (now - self._obs_sent_at)
            self._obs_timer.start(max(1, int(math.ceil(wait * 1000.0))))

    def _obs_flush(self):
        """Send the course the knob has reached, if it is not the one last
        sent. Nothing goes out once the engine has left OBS: a late command
        would put it back in."""
        self._obs_timer.stop()
        value = self._obs_value
        if value is None or value == self._obs_sent or not self._gps_obs():
            return
        if self._send_fpl_command("OBS %d" % value):
            self._obs_sent = value
            self._obs_sent_at = self._obs_clock()

    def _send_fpl_command(self, text):
        """Write ``FPLCMD = "<seq> <text>"`` straight to the bus. The HSI is
        primary-flight core and may not import the flight-plan package (rule
        R1, docs/safety/core_modules.yaml), so it keeps FixBridge's seq rule
        here: one past the highest seq on the bus, the last FPLCMD or the
        last FPLCMDACK, so this writer and the page's bridges never repeat
        each other's seq. A test holds the two rules together. False when
        the gateway does not define the command keys."""
        cmd = self._fix_item("FPLCMD")
        ack = self._fix_item("FPLCMDACK")
        if cmd is None or ack is None:
            return False
        try:
            last = int(str(cmd.value or "").split()[0])
        except (IndexError, ValueError):
            last = 0
        try:
            last = max(last, abs(int(ack.value or 0)))
        except (TypeError, ValueError):
            pass
        cmd.value = "%d %s" % (last + 1, text)
        cmd.output_value()
        return True

    def _obs_bearing(self):
        """Bearing TO the active waypoint (GPSBRG), or None when there is
        none valid to sync to."""
        item = self._fix_item(OBS_CENTRE_KEY)
        if item is None or item.old or item.bad or item.fail:
            return None
        try:
            return float(item.value)
        except (TypeError, ValueError):
            return None

    def _station_bearing(self):
        """Bearing TO the selected VOR (VOR1BRG / VOR2BRG), or None when there
        is none to centre on: no key, a flagged value, or a localizer (its
        course is fixed by the runway, not set by the OBS)."""
        nt = None if self._navtype is None else int(round(self._navtype))
        if nt in (2, 3):
            return None
        item = self._fix_item(CRS_CENTRE_KEYS.get(self._navsrc_index()))
        if item is None or item.old or item.bad or item.fail:
            return None
        try:
            return float(item.value)
        except (TypeError, ValueError):
            return None

    def _source_label(self):
        """Nav-source annunciation text: "GPS" / "GPS2" for a GPS source,
        "VOR{n}" / "LOC{n}" when NAVTYPE identifies the NAV radio, else
        "VLOC{n}" from NAVSRC alone. Empty when no source is available, or
        NAVSRC is in neither source table."""
        src = self._navsrc_index()
        if src in NAVSRC_GPS_LABELS:
            return NAVSRC_GPS_LABELS[src]
        if src not in NAVSRC_NAV_SLOTS:
            return ""
        slot = NAVSRC_NAV_SLOTS[src]            # NAVSRC 0->NAV1, 1->NAV2
        nt = None if self._navtype is None else int(round(self._navtype))
        if nt == 1:
            return f"VOR{slot}"
        if nt in (2, 3):
            return f"LOC{slot}"
        return f"VLOC{slot}"

    #: Text of the supplemental-source mark under the source annunciation.
    SUPPLEMENTAL_MARK = "SUPP"

    def _supplemental(self):
        """True when the selected NAV source is supplemental (NAVSUPP >= 0.5).
        Never for GPS, and never when NAVSUPP is absent. The mark does not
        drop on the key's quality flags: a supplemental source is never shown
        as a certified one."""
        if self._navsupp is None or self._navsrc_index() not in NAVSRC_NAV_SLOTS:
            return False
        try:
            return float(self._navsupp) >= 0.5
        except (TypeError, ValueError):
            return False

    def _draw_supplemental_mark(self, c, left, top, width):
        """Amber "SUPP" centred under the source annunciation, `width` wide,
        its top at `top` (SDRVOR3, AER-6245). Amber, the caution colour the
        suspect tapes use (HSI-COLOR-002): the
        needle is advisory, not an IFR source. The source label and colour
        above it are unchanged, so VOR/LOC and NAV1/NAV2 still read as before.
        Draws nothing unless _supplemental()."""
        if not self._supplemental():
            return
        lf = QFont(self.font_family)
        lf.setPixelSize(int(self.fontSize))
        c.setFont(lf)
        fm = c.fontMetrics()
        c.setPen(QPen(QColor(helpers.SUSPECT_TAPE_COLOR)))
        c.drawText(QRectF(left, top, width, fm.height()),
                   int(Qt.AlignmentFlag.AlignCenter), self.SUPPLEMENTAL_MARK)

    def setCourseOld(self,old):
        self._CourseOld = old

    def setCourseBad(self,bad):
        self._CourseBad = bad
        if self.isVisible():
            self.update()

    def setCourseFail(self,fail):
        if fail != self._CourseFail:
            self._CourseFail = fail
            self.changeFail()
            if self.isVisible():
                self.update()

    def getCdi(self):
        return self._courseDeviation

    def setCdi(self, cdi):
        if cdi != self._courseDeviation:
            self._courseDeviation = cdi
            if self.isVisible(): 
                self.update()

    def setCdiOld(self, old):
        if self.cdi_enabled:
            self._CdiOld = old
            if self.isVisible():
                self.update()

    def setCdiBad(self, bad):
        if self.cdi_enabled:
            self._CdiBad = bad
            if self.isVisible():
                self.update()

    def setCdiFail(self, fail):
        if self.cdi_enabled:
            if fail != self._CdiFail:
                self._CdiFail = fail
                self.changeFail()
                if self.isVisible():
                    self.update()


    cdi = property(getCdi, setCdi)

    def getGsi(self):
        return self._glideSlopeIndicator

    def setGsi(self, gsi):
        if gsi != self._glideSlopeIndicator:
            self._glideSlopeIndicator = gsi
            if self.isVisible(): self.update()

    gsi = property(getGsi, setGsi)

    def setGsiOld(self, old):
        if self.gsi_enabled:
            self._GsiOld = old
            if self.isVisible():
                self.update()

    def setGsiBad(self, bad):
        if self.gsi_enabled:
            self._GsiBad = bad
            if self.isVisible():
                self.update()

    def setGsiFail(self, fail):
        if self.gsi_enabled:
            if fail != self._GsiFail:
                self._GsiFail = fail
                self.changeFail()


    # We don't want this responding to keystrokes
    def keyPressEvent(self, event):
        pass

    # Don't want it acting with the mouse scroll wheel either
    def wheelEvent(self, event):
        pass

    def showEvent(self, event):
        self.update()


class HeadingDisplay(QWidget):
    def __init__(self, parent=None, fg_color="#ffffff", bg_color="#000000", bg_opacity=100, font_family="DejaVu Sans Condensed" ):
        super(HeadingDisplay, self).__init__(parent)
        self.font_family = font_family
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.fg_color = fg_color
        self.bg_color = bg_color
        # Background-fill opacity, percent: 100 = solid box (default), 0 = fully
        # transparent so whatever is behind the box (e.g. the SVS/PFD) shows
        # through. The widget area itself is made transparent so the paintEvent
        # fill alpha is what controls the look.
        self.bg_opacity = bg_opacity
        self.setStyleSheet("background: transparent")

        self._Old = True
        self._Bad = True
        self._Fail = True

        self.item = fix.db.get_item("HEAD")
        self.item.valueChanged[float].connect(self.setHeading)
        self.item.failChanged[bool].connect(self.setFail)
        self.item.badChanged[bool].connect(self.setBad)
        self.item.oldChanged[bool].connect(self.setOld)
        self.setOld(self.item.old)
        self.setBad(self.item.bad)
        self.setFail(self.item.fail)

        self._heading = self.item.value

        self.font = QFont(self.font_family)
        self.font.setBold(True)
        # Include the degree sign so the font is sized to the actual content
        # ("030°"), not three bare digits — otherwise the trailing ° pushes the
        # centred text tight against the box edges.
        self.font_mask = "999°"
        self.font_percent = 0.80
        self.font_size = helpers.fit_to_mask(self.width()*self.font_percent ,self.height()*self.font_percent,self.font_mask,self.font_family)
        self.font.setPointSizeF(self.font_size)

    def resizeEvent(self, event):
        self.font_size = helpers.fit_to_mask(self.width()*self.font_percent ,self.height()*self.font_percent,self.font_mask,self.font_family)
        self.font.setPointSizeF(self.font_size)

    def paintEvent(self, event):
        self.font.setPointSizeF(self.font_size)
        c = QPainter(self)
        compassPen = QPen(QColor(self.fg_color))
        bg = QColor(self.bg_color)
        try:
            bg.setAlphaF(max(0.0, min(1.0, float(self.bg_opacity) / 100.0)))
        except (TypeError, ValueError):
            pass
        compassBrush = QBrush(bg)
        c.setPen(compassPen)
        c.setBrush(compassBrush)
        c.setFont(self.font)
        tr = QRectF(0, 0, self.width()-1, self.height()-1)
        c.drawRect(tr)
        if self._Fail:
            heading_text = "XXX"
            c.setBrush(QBrush(QColor(Qt.GlobalColor.red)))
            c.setPen(QPen(QColor(Qt.GlobalColor.red)))
        elif self._Bad:
            heading_text = ""
            c.setBrush(QBrush(QColor(255, 150, 0)))
            c.setPen(QPen(QColor(255, 150, 0)))
        elif self._Old:
            heading_text = ""
            c.setBrush(QBrush(QColor(255, 150, 0)))
            c.setPen(QPen(QColor(255, 150, 0)))
        else:
            heading_text = self._fmt_heading(self._heading)

        c.drawText(tr, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, heading_text)

    @staticmethod
    def _fmt_heading(value):
        """Heading as three zero-padded digits with a trailing degree sign:
        3 -> "003°", 30 -> "030°", 360/0 -> "000°"."""
        return f"{int(value) % 360:03d}°"

    def getHeading(self):
        return self._heading

    def setHeading(self, heading):
        if heading != self._heading:
            self._heading = common.bounds(0, 360, heading)
            if self.isVisible(): self.update()

    heading = property(getHeading, setHeading)

    def setFail(self, fail):
        self._Fail = fail
        self.repaint()

    def setOld(self, old):
        self._Old = old
        self.repaint()

    def setBad(self, bad):
        self._Bad = bad
        self.repaint()

    def showEvent(self, event):
        self.update()

class DG_Tape(QGraphicsView):
    def __init__(self, parent=None, font_family="DejaVu Sans Condensed"):
        super(DG_Tape, self).__init__(parent)
        self.setStyleSheet("border: 0px")
        self.font_family = font_family
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.fontsize = 20
        self._heading = 1
        self._headingSelect = 1
        self._courseSelect = 1
        self._courseDevation = 1
        self.cardinal = ["N", "E", "S", "W", "N"]

        self.item = fix.db.get_item("HEAD", True)
        self.item.valueChanged[float].connect(self.setHeading)
        self._heading = self.item.value

        # Heading-invalid annunciation (AC 23.1311-1C sec 8.6.a): a lost/stale
        # heading must be flagged, not scrolled as a frozen tape (loss of
        # direction reduces the pilot's capability; governing "no misleading
        # info" principle).
        self._fail = self.item.fail
        self._old = self.item.old
        self._bad = self.item.bad
        self.item.failChanged[bool].connect(self.setFail)
        self.item.oldChanged[bool].connect(self.setOld)
        self.item.badChanged[bool].connect(self.setBad)

        self.dpp = 10
    def resizeEvent(self, event):
        w = self.width()
        h = self.height()

        compassPen = QPen(QColor(Qt.GlobalColor.white))
        compassPen.setWidth(2)

        headingPen = QPen(QColor(Qt.GlobalColor.red))
        headingPen.setWidth(8)

        f = QFont(self.font_family)
        f.setPixelSize(self.fontsize)

        self.scene = QGraphicsScene(0, 0, 5000, h)
        self.scene.addRect(0, 0, 5000, h,
                           QPen(QColor(Qt.GlobalColor.black)), QBrush(QColor(Qt.GlobalColor.black)))

        self.setScene(self.scene)

        for i in range(-50, 410, 5):
            if i % 10 == 0:
                self.scene.addLine((i * 10) + w / 2, 0, (i * 10) + w / 2, h / 2,
                                   compassPen)
                if i > 360:
                    t = self.scene.addText(str(i - 360))
                    t.setFont(f)
                    self.scene.setFont(f)
                    t.setDefaultTextColor(QColor(Qt.GlobalColor.white))
                    t.setX(((i * 10) + w / 2) - t.boundingRect().width() / 2)
                    t.setY(h - t.boundingRect().height())
                elif i < 1:
                    t = self.scene.addText(str(i + 360))
                    t.setFont(f)
                    self.scene.setFont(f)
                    t.setDefaultTextColor(QColor(Qt.GlobalColor.white))
                    t.setX(((i * 10) + w / 2) - t.boundingRect().width() / 2)
                    t.setY(h - t.boundingRect().height())
                else:
                    if i % 90 == 0:
                        t = self.scene.addText(self.cardinal[int(i / 90)])
                        t.setFont(f)
                        self.scene.setFont(f)
                        t.setDefaultTextColor(QColor(Qt.GlobalColor.cyan))
                        t.setX(((i * 10) + w / 2) - t.boundingRect().width() / 2)
                        t.setY(h - t.boundingRect().height())
                    else:
                        t = self.scene.addText(str(i))
                        t.setFont(f)
                        self.scene.setFont(f)
                        t.setDefaultTextColor(QColor(Qt.GlobalColor.white))
                        t.setX(((i * 10) + w / 2) - t.boundingRect().width() / 2)
                        t.setY(h - t.boundingRect().height())
            else:
                self.scene.addLine((i * 10) + w / 2, 0,
                                   (i * 10) + w / 2, h / 2 - 20,
                                    compassPen)

    def redraw(self):
        self.resetTransform()
        self.centerOn(self._heading * self.dpp + self.width() / 2,
                      self.height() / 2)

    def getHeading(self):
        return self._heading

    def setHeading(self, heading):
        if heading != self._heading:
            self._heading = heading
            self.redraw()

    heading = property(getHeading, setHeading)

    def setFail(self, fail):
        self._fail = fail
        self.viewport().update()

    def setOld(self, old):
        self._old = old
        self.viewport().update()

    def setBad(self, bad):
        self._bad = bad
        self.viewport().update()

    def paintEvent(self, event):
        super(DG_Tape, self).paintEvent(event)
        # Annunciate an invalid heading over the centre read window. fail -> red
        # XXX masking the reading (a frozen tape must not read as valid); old/bad
        # -> grey wash + amber HDG flag (degraded). Same convention as the boxed
        # HeadingDisplay and the other tapes.
        if not (self._fail or self._old or self._bad):
            return
        w = self.width()
        h = self.height()
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._fail:
            color = QColor(Qt.GlobalColor.red)
            text = "XXX"
        else:                                   # old / bad -> degraded
            p.fillRect(self.viewport().rect(), QColor(128, 128, 128, 120))
            color = QColor(255, 150, 0)
            text = "HDG"
        bw = w * 0.34
        bh = h * 0.72
        rect = QRectF(w / 2 - bw / 2, h / 2 - bh / 2, bw, bh)
        if self._fail:
            p.fillRect(rect, QColor(Qt.GlobalColor.black))
        pen = QPen(color)
        pen.setWidth(max(2, qRound(h * 0.03)))
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(rect)
        f = QFont(self.font_family)
        f.setBold(True)
        f.setPixelSize(max(10, qRound(h * 0.4)))
        p.setFont(f)
        p.setPen(QPen(color))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)

    def showEvent(self, event):
        self.redraw()

    # We don't want this responding to keystrokes
    def keyPressEvent(self, event):
        pass

    # Don't want it acting with the mouse scroll wheel either
    def wheelEvent(self, event):
        pass

