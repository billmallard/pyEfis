#  Copyright (c) 2013 Phil Birkelbach; 2018-2019 Garrett Herschleb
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

from PyQt6.QtGui import *
from PyQt6.QtCore import *
from PyQt6.QtWidgets import *

import math
import time
import logging

import pyavtools.fix as fix
from pyefis import common, fix_coalesce, flush_pacer
from pyefis.common import non_finite
from pyefis.instruments import edit_focus, helpers
from pyefis.instruments.helpers import bugs
# The SVS reaches this widget only through the background-renderer seam
# (CERT12 brief R2b): this module imports no SVS code, so an AI with no
# renderer loads none.
from pyefis.instruments.ai import background
from pyefis.instruments.ai.projection import terrain_horizontal_px
from pyefis.screens import instrument_table

log = logging.getLogger(__name__)

# Target-bank bug knob (AER-5149): 5 deg detents, 0 = off, up to 60 (the
# Commercial steep spiral's limit) or the excessive-bank caution if lower.
BANK_BUG_STEP_DEG = 5
BANK_BUG_MAX_DEG = 60

# Flight director (AFC5, CAP-508). fix-gateway autopilot.yaml: FDPITCH and
# FDROLL are the commanded attitude, absolute, in the same sense as PITCH and
# ROLL; FDENG is "FD on". The autopilot source rewrites each at least once per
# tol (FD 1 s, FDENG 2 s), so a key that goes old means the source went quiet.
FD_KEYS = ("FDENG", "FDPITCH", "FDROLL")
# fd_style: "single_cue" (a command chevron the aircraft symbol flies into,
# the default, D4), "cross_pointer" (separate pitch and roll bars) or "off".
FD_STYLES = ("single_cue", "cross_pointer", "off")
FD_COLOR = "#ff00ff"
# Cross-pointer roll bar: full deflection at this much bank error.
FD_ROLL_FULL_SCALE_DEG = 30.0

# TODO:
#   Check TAS quality and revert to turn rate indication
#   Fix quality indications
#   Add quality flags to indicate the actual failures
#   Remove internal assignments of database items.  Should be a normal
#      Qt widget and these things done externally.
#   Add configuration for bank angle tick sizes

class AI(QGraphicsView):
    # Below this groundspeed the flight-path marker has no usable solution:
    # GPS track (the FPM's lateral position) is undefined when stationary and
    # noisy while taxiing, so the marker darts around the screen (issue #70).
    # Hide it until the aircraft is actually moving -- standard HUD/SVS
    # behavior, and correct with real sensors too (not just X-Plane).
    _FPM_MIN_GS_KT = 30.0

    def __init__(self, parent=None, font_percent=None, font_family="DejaVu Sans Condensed", show_fpm=True):
        super(AI, self).__init__(parent)
        self.myparent = parent
        self.font_family = font_family
        self.show_fpm = show_fpm
        # The following information is meant to be configurable from the screen
        # definition file
        self.font_percent = font_percent
        if self.font_percent:
            self.fontSize = qRound(self.width() * self.font_percent)
        else:
            self.fontSize = 30
        # Number of degrees shown from top to bottom. This sets
        # pixelsPerDeg = widget_height / pitchDegreesShown, the pitch
        # ladder's vertical gain. Terrain's HORIZONTAL scale is now pinned
        # separately (AER-1973, svs_gl.py's _TERRAIN_HFOV_PITCH_DEG via
        # camera.view_projection's pixels_per_deg_h) rather than following
        # this value the way it used to -- see docs/svs_rendering.md
        # "Azimuthal Extent (HFOV)". Raising pitchDegreesShown fits more
        # degrees of pitch into the widget's height (less screen-space per
        # degree, ladder marks closer together) and widens the visible pitch
        # range. It still sets the terrain's VERTICAL scale -- svs_gl.py
        # passes pixelsPerDeg as the camera's vertical scale so the terrain
        # stays on the ladder's degree marks -- but not its horizontal one.
        # So terrain is true to shape only at 30: above it, hills keep
        # their width and lose height, to 30 / pitchDegreesShown of their
        # true shape (0.6 at 50). The terrain's view width comes from the
        # widget's aspect alone. SVSFOV1 (pyEfis #1046) documents the trade
        # for builders; TestTerrainShapeAtPitchDegreesShown in
        # tests/instruments/ai/test_camera.py pins the numbers.
        #
        # 30->50 (AER-1973) raises the visible pitch range from +9.6/-15 to
        # +16.0/-25 deg at the live horizon_position=68 (pyEfis#76,
        # reaffirmed AER-1802 2026-09-23) -- see the horizon_position
        # comment below for why that horizon offset is a deliberate owner
        # departure from AC 23.1311-1C 8.5(a)/(c). The historical value of
        # 30 (HFOV 50 deg on a 5:3 panel -- matches the Garmin GI-275 SVS
        # and most G1000-class PFD synthetic-vision views) is preserved as
        # the terrain HFOV pin above and as a parametrized test row in
        # tests/instruments/ai/test_pitch_ladder_geometry.py.
        #
        # 50 is the plain Attitude Indicator's default. The synthetic-vision
        # view (virtual_vfr) sets 30 in its builder (SVSFOV2, AER-9257, on
        # Bill's 2026-12-27 ruling) so its terrain is drawn true to shape;
        # see screenbuilder_factory.SVS_PITCH_DEGREES_SHOWN.
        self.pitchDegreesShown = 50
        # Pitch tick mark configurations
        self.minorDiv = 1   # Degrees between minor divisions
        self.majorDiv = 5  # Degrees between major divisions
        self.numberedDiv = 10 # Degrees between numbered divisions
        # Line widths of the pitch tick marks
        self.minorDivWidth = 10
        self.majorDivWidth = 40
        self.numberedDivWidth = 50
        # When True (default) the tick widths + bank-mark size scale with the
        # font on resize; set False to honour the explicit pixel sizes above
        # (so they can be exposed as independent editor options).
        self.tick_autoscale = True
        # Amount of visible pitch angle marks. Owned by pitchDegreesShown
        # (half the total span) rather than an independent literal --
        # AER-1806: the AER-1799 v1 eval build raised pitchDegreesShown to
        # 50 (+-25 intended) but left this hardcoded at 15, silently
        # truncating the ladder while the suite stayed green. Deriving it
        # here means a future pitchDegreesShown change carries this along
        # for free. At the unchanged default of 30 this is still exactly
        # 15, so no visual change. int() keeps the attribute's type stable
        # (screenbuilder_options._coerce_to_attr_type picks a config
        # string's target type off this attribute's current type; several
        # sibling pitch-ladder options segfault Qt/geometry code if that
        # type ever drifts to float, per test_option_coercion.py).
        self.visiblePitchAngle = int(self.pitchDegreesShown / 2)
        self.pitchOpacity = 0.6
        # Bank angle tick indicators
        self.bankMarkSize = 10
        # Standard rate turn bank angle indicators.
        self.drawBankMarkers = True
        self._bankAngleRadius = None  # Radius of the bank angle markings
        self._bankAngleRadius_explicit = False  # True once a config/YAML
        # value (not resizeEvent's own auto-calc) has set bankAngleRadius --
        # see the bankAngleRadius property and resizeEvent (AER-1785).
        self.bankAngleMaximum = 25  # Largest bank angle that will be indicated
        # Envelope-awareness caution thresholds (AC 25-11B App A A.2.5 / A.2.6):
        # amber annunciation past excessive bank / sideslip. Configurable.
        # excessiveBankDeg is a per-aircraft configurator setting (Prop in
        # screenbuilder_factory). Default 60 (Bill, 2026-11-07, AER-5149):
        # above the Commercial steep turn (50 +/-5) and the Private one
        # (45 +/-5), so neither practised manoeuvre lights the caution, and
        # at the 14 CFR 91.307 aerobatic-flight bank. Was 45, which cautioned
        # the Private steep turn itself.
        self.excessiveBankDeg = 60
        self.excessiveSlip = 0.25
        self._excessive_bank = False
        self._excessive_slip = False
        # Unusual-attitude recovery chevrons (AC 25-11B App A A.2.2): past
        # these pitch thresholds large chevrons point to the nearest horizon
        # so the pilot recognises + initiates recovery within one second.
        # Asymmetric per common EFIS/Part 25 convention (spec sec 4);
        # configurable. This is a regime cue (an extreme attitude in its own
        # right, independent of what the display happens to show) -- it is
        # OR'd with the geometric horizon-off-scale cue below
        # (_horizon_off_glass, AC 23.1311-1C 8.5(b)), not replaced by it: a
        # wide pitchDegreesShown / centred horizon_position can keep the
        # horizon line on-glass well past 30/-20, and that is still an
        # unusual attitude.
        self.unusualPitchHighDeg = 30
        self.unusualPitchLowDeg = -20
        self._show_recovery_chevrons = False
        # De-clutter (AC 25-11B p.47, App A): at an unusual attitude remove
        # non-essential overlays (FPM, standard-rate turn diamonds, horizon
        # heading scale), keeping only recovery-critical symbology. Engages on
        # the unusual-pitch condition above or a steep bank past this threshold.
        # (65 deg, past the excessive-bank caution, is the unusual-attitude
        # regime -- not a normal steep turn.) Configurable.
        self.unusualBankDeg = 65
        # Target-bank bug (AER-5149, ATT1): the selected bank magnitude
        # (FIX key BANKBUG, 0 = off) drawn on both sides of the bank scale
        # with a tolerance band, so holding a steep turn reads as "pointer
        # inside the band". bankBugTolerance is a configurator setting; the
        # ACS steep turns are flown to +/-5 deg (Private 45, Commercial 50).
        # Cyan: the selected-value colour the HDG bug uses. Set by touching
        # the bank scale and turning the knob (pyEfis #308 focus model).
        self.bankBugTolerance = 5.0
        self.bank_bug_color = "#00ffff"
        self.touch_edit = True
        self._bank_bug_focused = False
        self._decluttered = False
        # Pitch-limit indicator (AC 25-11B App A A.2.4, AI-LIM-001): the
        # pitch at which the stall-warning AOA would be reached at the
        # current flight path. The margin is AOA.Warn - AOA degrees, so the
        # marker sits that far above the aircraft symbol. Shown only once
        # the margin is inside pitchLimitShowMarginDeg (no cue in cruise);
        # red at or past the warning AOA. Configurable.
        self.pitchLimitShowMarginDeg = 8.0
        self._show_pitch_limit = False
        self._pitch_limit_margin = None

        # Pitch-limit inputs: AOA and its Warn aux (the flap-dependent
        # stall-warning AOA, fix-gateway onspeed plugin). Assume invalid
        # until the FIX item says otherwise.
        # The keys holding NaN or inf (NANDISP1). Each is a failed value:
        # ORed into that key's fail test below, never stored as drawn
        # state, cleared by the key's next finite value. See _finite().
        self._nonfinite = set()
        self._aoa = 0.0
        self._aoa_warn = None
        self._aoa_flags = {"old": True, "bad": True, "fail": True}
        # Fixed aircraft reference symbol (the "wings" the horizon moves
        # behind). style: "classic" (split wing bars + center dot),
        # "garmin"/"gi275" (GI-275-style stepped wing bars + center
        # chevron), or "none" (no symbol -- SVS-as-background mode). Set
        # from the screen YAML options (aircraft_symbol, symbol_color);
        # applied by the screenbuilder factory.
        self.aircraft_symbol = "classic"
        self.symbol_color = "yellow"
        # Proportional size multiplier for the reference symbol (1 =
        # standard). Scales each style's own dimensions around the
        # horizon anchor, so wingspan and proportions grow together.
        self.symbol_scale = 1.0
        # Bank-angle cluster placement: the arc centre sits at
        # bank_position percent of widget height measured UP from the
        # bottom (50 = centred, the classic look -- same convention as
        # horizon_position), with radius bank_radius percent of height
        # (33.3 = the classic height/3). The whole cluster -- arc,
        # roll pointer, datum triangle, standard-rate diamonds and
        # slip/skid ball -- moves and scales together. An explicit
        # bankAngleRadius (px) in the YAML still wins over bank_radius.
        # G1000-style declutter (checkbox): stop drawing pitch-ladder
        # rows whose SCREEN position rises above a line just below the
        # bank arc, so ladder dashes/numbers never render through it.
        self.pitch_ladder_avoid_bank = False
        self.bank_position = 50
        self.bank_radius = 100.0 / 3.0   # percent; == the classic height/3
        # Overlay opacities (0 = invisible .. 1 = solid), the same dial
        # pitchOpacity gives the ladder. bankOpacity fades the whole
        # bank-angle cluster (bank scale + roll pointer + standard-rate
        # diamonds + slip/skid ball); horizonOpacity fades the white
        # zero-pitch reference line. With aircraft_symbol "none",
        # pitchOpacity 0, bankOpacity 0, horizonOpacity 0 and show_fpm
        # off, the widget renders the bare SVS environment.
        self.bankOpacity = 1.0
        self.horizonOpacity = 1.0
        # Vertical position of the pitch=0 horizon, as a percent of widget
        # height measured UP from the bottom. 50 = centred (the default; the
        # plain AI never changes this). The SVS widget can raise it (e.g. ~67 =
        # two-thirds up) to expand the ground area; the WHOLE attitude reference
        # -- horizon, pitch ladder, aircraft symbol and SVS terrain -- shifts
        # together so level flight still shows the wings on the horizon.
        #
        # Deployed SVS panels set this to 68 (config, not this default --
        # see managed_PFD_AI_ONLY.yaml on the bench). That is a deliberate
        # owner decision (Bill's pyEfis#76, reaffirmed AER-1802 on
        # 2026-09-23) and a KNOWING departure from AC 23.1311-1C 8.5(a)
        # ("caged to the center of the display") and 8.5(c) (+25/-15 deg
        # visible pitch caged): at horizon_position=68 with
        # pitchDegreesShown=50 the visible pitch range is +16.0/-25 deg
        # (AER-1973), not caged to centre. Do not treat this as a bug or
        # re-open it without a new ruling from Bill -- AER-1799 -> AER-1802
        # already re-derived it twice.
        self.horizon_position = 50

        # Compass heading scale on the white horizon line (off by default):
        # short vertical ticks every `interval` degrees with an upright numeric
        # label every `label_interval` degrees. Driven by magnetic HEAD, so it
        # scrolls as the aircraft turns and tilts with the horizon.
        self.horizon_heading_marks = False
        self.horizon_heading_interval = 10
        self.horizon_heading_label_interval = 20
        self.horizon_heading_tick_length = 5
        self.horizon_heading_color = "#ffffff"

        # Clean-terrain capture mode (for the configurator's static SVS preview):
        # when True the widget renders ONLY the environment -- SVS terrain + sky
        # / ground -- and suppresses every symbology layer (horizon line, pitch
        # ladder, aircraft symbol, bank scale, slip ball, FPM, heading marks,
        # chevrons). Used by the visual harness (SVS_TERRAIN_ONLY) to grab a
        # symbology-free terrain frame that the configurator twin draws over.
        self.terrain_only = False

        self.setStyleSheet("border: 0px")
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        # ------------------------------------------------------------------
        # Frame clock (plan P4). FIX value slots only STORE state; this
        # timer samples the interpolated pose at the display rate and
        # triggers the repaint. Decouples render cadence from gateway
        # burst patterns and bounds the main-thread CPU. Flag changes
        # (old/bad/fail) still repaint immediately — they are alerts.
        # ------------------------------------------------------------------
        # The position interpolator comes with a background renderer
        # (set_background_renderer); with none, nothing here uses position.
        self._pose = None
        self._frame_dirty = True
        self._frame_last_pose = None
        self._frame_timer = QTimer(self)
        # Coarse timers (the default) have 5% slack on top of the
        # 15.6 ms Windows tick — at 33 ms intervals that reads as
        # ~47 ms frames. Precise typing keeps the cadence honest.
        self._frame_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._frame_timer.timeout.connect(self._frame_tick)
        self.set_frame_rate(30.0)

        # Assume True until told otherwise
        self._AIOld = dict()
        self._AIBad = dict()
        self._AIFail = dict()
        for p in ['PITCH', 'ROLL','ALAT','TAS']:
            self._AIOld[p] = True
            self._AIBad[p] = True
            self._AIFail[p] = True
        pitch = bugs.item_or_failed("PITCH")
        pitch.valueChanged[float].connect(self.setPitchAngle)
        pitch.oldChanged[bool].connect(self.setAIOldPitch)
        pitch.badChanged[bool].connect(self.setAIBadPitch)
        pitch.failChanged[bool].connect(self.setAIFailPitch)
        self._AIOld['PITCH'] = pitch.old
        self._AIBad['PITCH'] = pitch.bad
        self._AIFail['PITCH'] = pitch.fail
        self._pitchAngle = self._finite("PITCH", pitch.value, 0.0)
        roll = bugs.item_or_failed("ROLL")
        roll.valueChanged[float].connect(self.setRollAngle)
        roll.oldChanged[bool].connect(self.setAIOldRoll)
        roll.badChanged[bool].connect(self.setAIBadRoll)
        roll.failChanged[bool].connect(self.setAIFailRoll)
        self._rollAngle = self._finite("ROLL", roll.value, 0.0)
        self._AIOld['ROLL'] = roll.old
        self._AIBad['ROLL'] = roll.bad
        self._AIFail['ROLL'] = roll.fail
        alat = bugs.item_or_failed("ALAT")
        alat.valueChanged[float].connect(self.setLateralAcceleration)
        alat.oldChanged[bool].connect(self.setAIOldLAcc)
        alat.badChanged[bool].connect(self.setAIBadLAcc)
        alat.failChanged[bool].connect(self.setAIFailLAcc)
        self._AIOld['ALAT'] = alat.old
        self._AIBad['ALAT'] = alat.bad
        self._AIFail['ALAT'] = alat.fail
        self._latAccel = self._finite("ALAT", alat.value, 0.0)
        tas = bugs.item_or_failed("TAS")
        tas.valueChanged[float].connect(self.setTrueAirspeed)
        tas.oldChanged[bool].connect(self.setAIOldTAS)
        tas.badChanged[bool].connect(self.setAIBadTAS)
        tas.failChanged[bool].connect(self.setAIFailTAS)
        self._AIOld['TAS'] = tas.old
        self._AIBad['TAS'] = tas.bad
        self._AIFail['TAS'] = tas.fail

        self._tas = self._finite("TAS", tas.value, 0.0)

        # Flight Path Marker (GPS method): VS, GS, TRACK, HEAD.
        # Keys default to fail=True so that if any are missing from the FIX
        # database (e.g. gateway doesn't publish TRACK), _drawFPM stays
        # silently disabled rather than crashing.
        # VPATH (vertical flight path angle, deg) is preferred when the
        # data source can produce it directly (X-Plane publishes it via
        # idx 18 slot 3 as the same value its own FPM symbol uses).
        # When VPATH isn't published we fall back to atan2(VS, GS),
        # which is correct in steady state but lags VPATH during
        # transient descents — the FIX key still wires up cleanly via
        # the missing-key guard below.
        # A VPATH that nothing writes is old, not failed: it sits at 0.0
        # and would pin the marker to the horizon, so old VPATH falls back
        # too (AER-5799). The four required keys track old as well (INS5,
        # AER-6588): a stale one draws the marker in its degraded amber, as
        # a bad one does, rather than as a live solution.
        self._fpm_fail = {k: True for k in ('VS', 'GS', 'TRACK', 'HEAD', 'VPATH')}
        self._fpm_bad  = {k: False for k in ('VS', 'GS', 'TRACK', 'HEAD', 'VPATH')}
        self._fpm_old  = {k: False for k in ('VS', 'GS', 'TRACK', 'HEAD')}
        self._fpm_vpath_old = True
        self._fpm_vs    = 0.0
        self._fpm_gs    = 0.0
        self._fpm_track = 0.0
        self._fpm_head  = 0.0
        self._fpm_vpath = 0.0
        for key in ('VS', 'GS', 'TRACK', 'HEAD', 'VPATH'):
            try:
                _item = fix.db.get_item(key)
            except KeyError:
                log.warning(
                    f"AI: FIX key '{key}' not defined — Flight Path Marker disabled")
                continue
            _item.valueChanged[float].connect(lambda v, k=key: self._fpmValueChanged(k, v))
            _item.failChanged[bool].connect(lambda f, k=key: self._fpmFailChanged(k, f))
            _item.badChanged[bool].connect(lambda b, k=key: self._fpmBadChanged(k, b))
            if key == 'VPATH':
                _item.oldChanged[bool].connect(self._fpmVpathOldChanged)
                self._fpm_vpath_old = _item.old
            else:
                _item.oldChanged[bool].connect(
                    lambda o, k=key: self._fpmOldChanged(k, o))
                self._fpm_old[key] = _item.old
            self._fpm_fail[key] = _item.fail
            self._fpm_bad[key]  = _item.bad
            setattr(self, f'_fpm_{key.lower()}',
                    self._finite(key, _item.value, 0.0))

        # SVS position inputs: LAT, LONG, TALT (disabled by default; renderer
        # set via set_svs_config). Missing keys leave the SVS position at 0
        # and the renderer's ready gate will skip drawing if no tiles match.
        # SVSALT1 (AER-6458): the camera height is TALT, the GPS/EKF MSL
        # height, never ALT. ALT is indicated altitude and moves with the
        # baro setting: 1 inHg off puts the terrain about 900 ft wrong.
        self._svs_lat  = 0.0
        self._svs_lon  = 0.0
        self._svs_alt  = 0.0
        self.svs = None
        # AER-4243: position quality. A LAT/LONG that is old, bad or failed
        # removes the terrain (SVS UNAVAIL), the way a GL failure does --
        # terrain held at a frozen position while the aircraft flies on is
        # hazardously misleading. A missing key counts as invalid. TALT is
        # gated the same way (Bill's ruling, SVSALT1): no silent fallback to
        # ALT, so an install with no TALT writer shows SVS UNAVAIL.
        self._svs_pos_flags = {k: {"old": True, "bad": True, "fail": True}
                               for k in ("LAT", "LONG", "TALT")}
        for key, attr in (("LAT", "_svs_lat"), ("LONG", "_svs_lon"), ("TALT", "_svs_alt")):
            try:
                _item = fix.db.get_item(key)
            except KeyError:
                log.warning(
                    f"AI: FIX key '{key}' not defined — SVS will show SVS UNAVAIL")
                continue
            _item.valueChanged[float].connect(
                lambda v, k=key: self._positionValueChanged(k, v))
            setattr(self, attr, self._finite(key, _item.value, 0.0))
            if key in self._svs_pos_flags:
                for flag in ("old", "bad", "fail"):
                    getattr(_item, f"{flag}Changed")[bool].connect(
                        lambda s, k=key, f=flag: self._positionFlagChanged(k, f, s))
                    self._svs_pos_flags[key][flag] = getattr(_item, flag)
        # The position as the bus last gave it. _svs_lat and _svs_lon are
        # what is drawn, which with a pose source is its sample: a fix is a
        # LAT and a LONG, and pairing a new one with the other's sample
        # hands the pose source a position no fix reported.
        self._raw_lat, self._raw_lon = self._svs_lat, self._svs_lon
        # When the newest of them arrived (time.monotonic), while the pose
        # source has not been handed it yet; see _feed_pose.
        self._fix_at = None

        # Magnetic variation. SVS does its geographic projection in
        # true-north coordinates, so it needs TRUE heading. HEAD is by
        # convention magnetic (so the HSI rose reads naturally). The
        # AI widget converts HEAD to TRUE at SVS call time as
        # ``HEAD - MAGVAR``. Positive MAGVAR = west variation (FAA
        # "West is best": MAG = TRUE + W_VAR). When MAGVAR isn't
        # published the correction is zero and the SVS sits with a
        # constant rotational offset equal to local variation — small
        # error in low-variation regions, larger near the magnetic
        # poles.
        #
        # A bad or failed MAGVAR turns the terrain by an unknown amount, so it
        # removes the SVS (SVS UNAVAIL) the way an invalid position does, and
        # puts the FPM (whose drift uses it) in its degraded amber (INS5,
        # AER-6588). An old one keeps its last value: variation moves about a
        # degree per 60 NM, and a MAGVAR nothing writes ages to old at 0.0,
        # which is the "not published" case above -- gating on old would
        # remove the SVS on every install without a MAGVAR writer.
        self._magvar = 0.0
        self._magvar_flags = {"bad": False, "fail": False}
        try:
            _item = fix.db.get_item("MAGVAR")
            _item.valueChanged[float].connect(self._magvarValueChanged)
            self._magvar = self._finite("MAGVAR", _item.value, 0.0)
            for flag in ("bad", "fail"):
                getattr(_item, f"{flag}Changed")[bool].connect(
                    lambda s, f=flag: self._magvarFlagChanged(f, s))
                self._magvar_flags[flag] = getattr(_item, flag)
        except KeyError:
            log.warning(
                "AI: FIX key 'MAGVAR' not defined — SVS heading "
                "will be treated as true heading (no mag-var correction)")

        # Pitch-limit indicator inputs (AI-LIM-001). A missing AOA key, or
        # an AOA without a Warn aux, leaves the indicator disabled.
        try:
            _item = fix.db.get_item("AOA")
            _item.valueChanged[float].connect(self._aoaValueChanged)
            _item.auxChanged.connect(self._aoaAuxChanged)
            for flag in ("old", "bad", "fail"):
                getattr(_item, f"{flag}Changed")[bool].connect(
                    lambda s, f=flag: self._aoaFlagChanged(f, s))
                self._aoa_flags[flag] = getattr(_item, flag)
            self._aoa = self._finite("AOA", _item.value, 0.0)
            self._aoaAuxChanged(_item.aux)
            if "Warn" not in _item.aux:
                log.warning(
                    "AI: FIX key 'AOA' has no Warn aux — pitch-limit "
                    "indicator disabled")
        except KeyError:
            log.warning(
                "AI: FIX key 'AOA' not defined — pitch-limit indicator disabled")

        # BANKBUG: absent from the database -> no bug and nothing to touch
        # (BugBinding logs and leaves .item None; no local fallback).
        self._bank_bug = bugs.BugBinding("BANKBUG", self)
        self._bank_bug.changed.connect(
            lambda: setattr(self, "_frame_dirty", True))

        # Flight director command (AFC5). Drawn only while FDENG is true and
        # all three keys are current, not bad and not failed: a stale command
        # is removed, never frozen in place (brief section 5.7). Every key
        # starts invalid, so a missing key leaves the FD undrawn.
        self.fd_style = "single_cue"
        self._fd_value = {"FDENG": False, "FDPITCH": 0.0, "FDROLL": 0.0}
        self._fd_flags = {k: {"old": True, "bad": True, "fail": True}
                          for k in FD_KEYS}
        self._fd_drawn = False
        for key in FD_KEYS:
            try:
                _item = fix.db.get_item(key)
            except KeyError:
                log.warning(
                    f"AI: FIX key '{key}' not defined — flight director "
                    "disabled")
                continue
            _item.valueChanged[_item.dtype].connect(
                lambda v, k=key: self._fdValueChanged(k, v))
            for flag in ("old", "bad", "fail"):
                getattr(_item, f"{flag}Changed")[bool].connect(
                    lambda s, k=key, f=flag: self._fdFlagChanged(k, f, s))
                self._fd_flags[key][flag] = getattr(_item, flag)
            self._fd_value[key] = self._finite(key, _item.value, 0.0)

        # We store all the pitch tick marks and text in a list so that
        # we can adjust the opacity of the items.
        self.pitchItems = []

    @property
    def bankAngleRadius(self):
        return self._bankAngleRadius

    @bankAngleRadius.setter
    def bankAngleRadius(self, value):
        # Distinguishes an explicit config/YAML override (screenbuilder's
        # apply_options does a plain setattr) from resizeEvent's own
        # auto-calc, which writes _bankAngleRadius directly and must NOT
        # be latched here -- see resizeEvent (AER-1785).
        self._bankAngleRadius = value
        self._bankAngleRadius_explicit = value is not None

    def _draw_aircraft_symbol(self, p, w, h):
        """Draw the fixed aircraft reference symbol into the static
        overlay. Style + colour come from self.aircraft_symbol /
        self.symbol_color (screen YAML options)."""
        style = str(getattr(self, "aircraft_symbol", "classic")).lower()
        if style in ("none", "off", "hidden"):
            return   # SVS-as-background mode: no fixed reference symbol
        # The symbol rides the horizon, so it shifts up with horizon_position
        # (0 offset by default = centred).
        cx, cy = w / 2.0, h / 2.0 - self._horizon_offset_px()
        # symbol_scale multiplies every style's own dimensions around the
        # horizon anchor -- wingspan and proportions grow together.
        ss = max(0.3, min(3.0, float(getattr(self, "symbol_scale", 1.0))))
        col = QColor(self.symbol_color)
        if not col.isValid():
            col = QColor(Qt.GlobalColor.yellow)
        p.setPen(QPen(QColor(Qt.GlobalColor.black), 1))
        p.setBrush(QBrush(col))
        if style in ("garmin", "delta"):
            # Garmin G3X-style "bat wing": two slender ANHEDRAL triangles
            # sweeping down-outboard from a notched apex on the horizon
            # line. Each wing is split lengthwise into a lit upper face
            # (the symbol colour) and a shaded darker lower face -- the
            # bevelled 3D look of the real display -- with a matching
            # two-tone horizon-reference barb (rounded pill) riding the
            # horizon out toward each edge.
            span = w * 0.15 * ss        # wing length, apex -> outer edge
            drop = span * 0.30          # anhedral: outer edge below the apex
            thick = max(6.0, span * 0.16)  # outer-edge thickness (vertical)
            ext = span * 0.12           # base slant: bottom corner runs this
                                        # much further outboard than the top
            gap = max(3.0, w * 0.012 * ss)  # half-notch between the apexes
            dark = QColor(col).darker(165)
            for s in (-1, 1):
                xi = cx + s * gap                 # SHARP apex, on the horizon
                xo = cx + s * (gap + span)        # outer edge, top corner x
                xt = xo + s * ext                 # outer edge, bottom-tip x
                # slanted outer base: top corner -> lower, further-out tip,
                # so the wing end droops down-and-out like the G3X
                mx = (xo + xt) / 2.0              # tone split midpoint
                my = cy + drop + thick * 0.5
                p.setBrush(QBrush(col))           # lit upper face
                p.drawPolygon(QPolygonF([
                    QPointF(xi, cy),
                    QPointF(xo, cy + drop),
                    QPointF(mx, my)]))
                p.setBrush(QBrush(dark))          # shaded lower face
                p.drawPolygon(QPolygonF([
                    QPointF(xi, cy),
                    QPointF(mx, my),
                    QPointF(xt, cy + drop + thick)]))
            # Horizon reference barbs: two-tone pills centred ON the
            # horizon line, out near the roll-scale edges.
            bl = w * 0.062 * ss         # barb length
            bx = w * 0.35 * ss          # barb centre offset from centre
            bh = max(6.0, h * 0.024 * ss)   # barb thickness (total)
            for s in (-1, 1):
                x0 = cx + s * bx - bl / 2.0
                p.setBrush(QBrush(col))           # full pill, lit tone
                p.drawRoundedRect(QRectF(x0, cy - bh / 2.0, bl, bh),
                                  bh / 2.0, bh / 2.0)
                p.setBrush(QBrush(dark))          # lower half, shaded
                p.drawRoundedRect(QRectF(x0, cy, bl, bh / 2.0),
                                  bh / 4.0, bh / 4.0)
        elif style in ("g1000", "g3x"):
            # G1000/G3X style: two FLAT split wing bars with a small upward
            # triangle standing in the centre gap between them (distinct from the
            # garmin delta, whose wings taper off the delta base).
            bt = max(2.5, h * 0.017 * ss)   # wing bar half-thickness
            gap = w * 0.05 * ss         # half-gap from centre to the inboard bar
            wing = w * 0.15 * ss        # wing-bar length
            trih = max(6.0, h * 0.052 * ss)  # centre triangle height
            triw = gap * 0.72           # centre triangle half-base (fits the gap)
            p.drawRect(QRectF(cx - gap - wing, cy - bt, wing, 2 * bt))  # left bar
            p.drawRect(QRectF(cx + gap, cy - bt, wing, 2 * bt))         # right bar
            p.drawPolygon(QPolygonF([                 # centre up-triangle
                QPointF(cx, cy - trih),
                QPointF(cx + triw, cy),
                QPointF(cx - triw, cy)]))
        elif style in ("gi275", "gi-275", "boresight", "ring"):
            # Boresight style: two flat wing bars flanking an OPEN ring (the
            # aircraft "boresight"/waterline circle) at the centre.
            bt = max(2.5, h * 0.015 * ss)   # wing bar half-thickness
            gap = w * 0.055 * ss        # half-gap from centre to the inboard bar
            wing = w * 0.15 * ss        # wing-bar length
            rr = max(4.0, h * 0.030 * ss)   # boresight ring radius
            p.drawRect(QRectF(cx - gap - wing, cy - bt, wing, 2 * bt))  # left bar
            p.drawRect(QRectF(cx + gap, cy - bt, wing, 2 * bt))         # right bar
            ring = QPen(col)                       # open yellow ring (no fill)
            ring.setWidth(max(2, qRound(h * 0.012)))
            p.setPen(ring)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, cy), rr, rr)
        elif style in ("brackets", "grt", "l", "l-bracket", "l_bracket"):
            # GRT-style L-brackets: a wing bar each side with an inboard
            # down-tick (forming an "L"), flanking a small centre dot.
            bt = max(3.0, h * 0.012 * ss)   # bar thickness
            inner = w * 0.07 * ss        # half-gap from centre to the inboard tip
            wing = w * 0.14 * ss         # wing-bar length
            tick = bt * 2.6              # inboard down-tick length
            p.drawRect(QRectF(cx - inner - wing, cy - bt / 2, wing, bt))  # left bar
            p.drawRect(QRectF(cx - inner - bt, cy - bt / 2, bt, tick))    # left tick
            p.drawRect(QRectF(cx + inner, cy - bt / 2, wing, bt))         # right bar
            p.drawRect(QRectF(cx + inner, cy - bt / 2, bt, tick))         # right tick
            p.drawEllipse(QPointF(cx, cy), bt * 0.7, bt * 0.7)            # centre dot
        else:
            # Classic: split wing bars + centre dot. Rewritten
            # centre-relative so the scale grows the bars around the
            # anchor: at ss=1 the inboard edge sits at w/12 from centre
            # and the bar is w/6 long -- exactly the historical
            # [w/4, w/4 + w/6] placement.
            inner = (w / 12.0) * ss
            wing = (w / 6.0) * ss
            bh2 = 3.0 * ss               # bar half-height
            p.drawRect(QRectF(cx - inner - wing, cy - bh2, wing, 2 * bh2))
            p.drawRect(QRectF(cx + inner, cy - bh2, wing, 2 * bh2))
            p.drawEllipse(QRectF(cx - 3 * ss, cy - 3 * ss, 9 * ss, 9 * ss))

    def resizeEvent(self, event):
        self.pitchItems = []
        # Detach the SVS item from the outgoing scene BEFORE we replace
        # it. QGraphicsScene deletes its items on destruction; if the
        # item rides the old scene down, the Python wrapper is left
        # pointing at a deleted C++ object and the next attach crashes.
        # Seen on eglfs (Pi), where fullscreen startup produces extra
        # resize events with the old scene destroyed in between.
        _svs_item = getattr(self, "_svs_item", None)
        if _svs_item is not None:
            try:
                _old_scene = _svs_item.scene()
                if _old_scene is not None:
                    _old_scene.removeItem(_svs_item)
            except RuntimeError:
                # C++ side already deleted — drop the dead wrapper;
                # _attach_svs_item_if_ready rebuilds it from self.svs.
                self._svs_item = None
        if self.font_percent:
            self.fontSize = qRound(self.width() * self.font_percent)
            if self.tick_autoscale:
                self.minorDivWidth = qRound(self.fontSize * 0.3)
                self.majorDivWidth = self.minorDivWidth * 4
                self.numberedDivWidth = self.minorDivWidth * 5
                self.bankMarkSize = qRound(self.fontSize * 0.3 )
        #Setup the scene that we use for the background of the AI
        sceneHeight = self.height() * 4.5
        # Wide enough for the viewport rotated to any bank about the point
        # redraw() pivots on: the raised horizon, _horizon_offset_px() off
        # centre. The farthest viewport corner is sqrt((w/2)^2 +
        # (h/2 + |off|)^2) from that pivot; sizing for the centre instead
        # (sqrt(w^2 + h^2)) left a background triangle in a top corner at
        # moderate bank whenever horizon_position != 50 (pyEfis #319).
        _reach = self.height() + 2.0 * abs(self._horizon_offset_px())
        sceneWidth = math.sqrt(self.width() * self.width() +
                               _reach * _reach)
        self.pixelsPerDeg = self.height() / self.pitchDegreesShown
        self.scene = QGraphicsScene(0, 0, sceneWidth, sceneHeight)
        # Setup default values. bank_radius (percent of height, default
        # 33.3 = the classic height/3) sizes the bank arc; an explicit
        # bankAngleRadius px from the YAML still wins. Recomputed on EVERY
        # resize (not just the first) so a widget that receives more than
        # one resizeEvent before settling -- e.g. a windowed top-level on
        # eglfs, which lays out once at the requested size and again when
        # the platform forces it fullscreen -- doesn't freeze the bank
        # cluster's radius at whatever height happened to be current on
        # the FIRST call (AER-1785). Writes the backing field directly,
        # not through the property, so this auto-calc is never mistaken
        # for an explicit override.
        if not self._bankAngleRadius_explicit:
            self._bankAngleRadius = self.height() * max(
                5.0, min(80.0,
                         float(getattr(self, "bank_radius", 33.3)))) / 100.0
        # Get a failure scene ready in case it's needed
        self.fail_scene = QGraphicsScene(0, 0, sceneWidth, sceneHeight)
        self.fail_scene.addRect(0,0, sceneWidth, sceneHeight, QPen(QColor(Qt.GlobalColor.white)), QBrush(QColor(50,50,50)))
        font = QFont(self.font_family, 80, QFont.Weight.Bold)
        t = self.fail_scene.addSimpleText("XXX", font)
        t.setPen (QPen(QColor(Qt.GlobalColor.red)))
        t.setBrush (QBrush(QColor(Qt.GlobalColor.red)))
        r = t.boundingRect()
        t.setPos ((sceneWidth-r.width())/2, (sceneHeight-r.height())/2)

        #Draw the Blue and Brown rectangles
        gradientBlue = QLinearGradient(0, 0, 0, sceneHeight / 2)
        gradientBlue.setColorAt(0.7, QColor(0, 51, 102))
        gradientBlue.setColorAt(1.0, QColor(51, 153, 255))
        gradientBlue.setSpread(QGradient.Spread.PadSpread)
        self.blue_pen = QPen(QColor(Qt.GlobalColor.blue))
        self.gblue_brush = QBrush(gradientBlue)
        gradientLGray = QLinearGradient(0, 0, 0, sceneHeight / 2)
        gradientLGray.setColorAt(0.7, QColor(100, 100, 100))
        gradientLGray.setColorAt(1.0, QColor(153, 153, 153))
        gradientLGray.setSpread(QGradient.Spread.PadSpread)
        self.gray_sky = QBrush(gradientLGray)
        if self.getAIOld() or self.getAIBad():
            brush = self.gray_sky
        else:
            brush = self.gblue_brush
        self.sky_rect = self.scene.addRect(0, 0, sceneWidth, sceneHeight / 2, self.blue_pen, brush)
        self.setScene(self.scene)
        gradientBrown = QLinearGradient(0, sceneHeight / 2, 0, sceneHeight)
        gradientBrown.setColorAt(0.0, QColor(105, 46, 1))
        gradientBrown.setColorAt(0.3, QColor(244, 164, 96))
        gradientBrown.setSpread(QGradient.Spread.PadSpread)
        self.brown_pen = QPen(QColor(160, 82, 45))  # Brown Color
        self.gbrown_brush = QBrush(gradientBrown)
        gradientDGray = QLinearGradient(0, sceneHeight / 2, 0, sceneHeight)
        gradientDGray.setColorAt(0.0, QColor(20, 20, 20))
        gradientDGray.setColorAt(0.2, QColor(75, 75, 75))
        gradientDGray.setSpread(QGradient.Spread.PadSpread)
        self.gray_land = QBrush(gradientDGray)
        if self.getAIOld() or self.getAIBad():
            brush = self.gray_land
        else:
            brush = self.gbrown_brush
        self.land_rect = self.scene.addRect(0, sceneHeight / 2 + 1, sceneWidth, sceneHeight,
                           self.brown_pen, brush)

        self.setScene(self.scene)

        #Draw the main horizontal line
        pen = QPen(QColor(Qt.GlobalColor.white))
        pen.setWidth(qRound(self.fontSize * 0.05))
        # z=1 (with the pitch ladder) so the zero-pitch reference line
        # stays visible OVER the SVS terrain (z=0.5) — otherwise
        # mountains rising above the horizon hide it, removing the
        # attitude reference exactly when terrain fills the view.
        self._horizon_line = self.scene.addLine(
            0, sceneHeight / 2, sceneWidth, sceneHeight / 2, pen)
        self._horizon_line.setZValue(1)
        # horizonOpacity (0..1): fade/hide the zero-pitch reference line
        # (SVS-as-background mode). Applied here because the scene is
        # rebuilt on every resize.
        self._horizon_line.setOpacity(
            max(0.0, min(1.0, float(getattr(self, "horizonOpacity", 1.0)))))
        # draw the degree hash marks
        pen.setColor(Qt.GlobalColor.white)
        w = self.scene.width()
        h = self.scene.height()
        f = QFont(self.font_family)
        f.setPixelSize(self.fontSize)

        # Draw the tick mark lines on the scene
        for i in range(-90, 91):
            if i == 0:  # Don't draw a line at zero
                pass
            elif i % self.numberedDiv == 0:
                left = w / 2 - self.numberedDivWidth / 2
                right = w / 2 + self.numberedDivWidth / 2
                y = h / 2 - self.pixelsPerDeg * i

                l = self.scene.addLine(left, y, right, y, pen)
                l.setZValue(1)
                self.pitchItems.append((i, l))
                t = self.scene.addText(str(i))
                t.setFont(f)
                self.scene.setFont(f)
                t.setDefaultTextColor(Qt.GlobalColor.white)
                t.setX(right + 5)
                t.setY(y - t.boundingRect().height() / 2)
                t.setZValue(1)
                self.pitchItems.append((i, t))

                t = self.scene.addText(str(i))
                t.setFont(f)
                self.scene.setFont(f)
                t.setDefaultTextColor(Qt.GlobalColor.white)
                t.setX(left - (t.boundingRect().width() + 5))
                t.setY(y - t.boundingRect().height() / 2)
                t.setZValue(1)
                self.pitchItems.append((i, t))

            elif i % self.majorDiv == 0:
                left = w / 2 - self.majorDivWidth / 2
                right = w / 2 + self.majorDivWidth / 2
                y = h / 2 - self.pixelsPerDeg * i
                l = self.scene.addLine(left, y, right, y, pen)
                l.setZValue(1)
                self.pitchItems.append((i, l))

            elif i % self.minorDiv == 0:
                left = w / 2 - self.minorDivWidth / 2
                right = w / 2 + self.minorDivWidth / 2
                y = h / 2 - self.pixelsPerDeg * i
                l = self.scene.addLine(left, y, right, y, pen)
                l.setZValue(1)
                self.pitchItems.append((i, l))
        # Each item's linear scene y; setPitchItems offsets from it.
        self._pitchItemY = [item.y() for _i, item in self.pitchItems]
        self.setPitchItems()

        # Draws the static overlay stuff to a pixmap
        self.map = QPixmap(self.width(), self.height())
        self.map.fill(Qt.GlobalColor.transparent)
        p = QPainter(self.map)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # change width and height to the view instead of the scene
        w = self.width()
        h = self.height()
        r = self.bankAngleRadius
        self._draw_aircraft_symbol(p, w, h)

        # Fixed bank-datum pointer at the top of the bank arc: part of the
        # bank-angle display, so it follows bankOpacity like the rotating
        # scale in paintEvent.
        _bank_op = max(0.0, min(1.0,
                                float(getattr(self, "bankOpacity", 1.0))))
        if _bank_op > 0.0:
            p.setOpacity(_bank_op)
            m = self.bankMarkSize
            p.setBrush(QColor(Qt.GlobalColor.white))
            p.translate(w / 2, self._bank_anchor_y(h) - r)
            triangle = QPolygonF([QPointF(m,  m*2),
                                 QPointF(-m, m*2),
                                 QPointF(0,  m/2)])
            p.drawPolygon(triangle)
            p.setOpacity(1.0)

        self.overlay = self.map.toImage()

        # resizeEvent builds a new self.scene; re-attach the SVS item so it
        # tracks the current scene rather than being orphaned on the old one.
        self._attach_svs_item_if_ready()

        # setFail acts only on a change, so a fail already set when the
        # screen is built (a source that boots failed, the watchdog's
        # mark_all_fail) never reached it: the normal scene set above
        # showed a live-looking attitude frozen at the initial pose. Apply
        # the current state here, as the sky and land brushes already are
        # (IFLAG6). Old counts: a key already expired at build is removed
        # too (IFLAG7).
        if self.getAIRemoved():
            self.resetTransform()
            self.setScene(self.fail_scene)

        self.redraw()

    def set_svs_config(self, config: dict):
        """Plug the SVS in as this widget's background renderer, from its
        config dict (called by the screenbuilder). The SVS module is
        resolved by name through the instrument table
        (``instrument_table.renderer``), so it loads only when a screen asks
        for it.

        The scene itself is built in ``resizeEvent``, so if this method runs
        before the first resize the attachment is deferred —
        ``resizeEvent`` re-runs ``_attach_svs_item_if_ready``.
        """
        self.set_background_renderer(
            instrument_table.renderer("svs")(config),
            z_value=float(config.get("z_value", 0.5)),
            msaa_samples=int(config.get("msaa_samples", 2)),
            frame_rate=config.get("frame_rate", 30.0))

    def set_background_renderer(self, renderer, z_value=0.5,
                                msaa_samples=2, frame_rate=30.0):
        """Host *renderer* behind the symbology (the seam's interface is
        documented in ``background.py``). It draws in this widget's paint
        pass from a ``FramePose``; the widget owns the GL viewport it draws
        into."""
        # If we already had a renderer item, detach it from whatever scene
        # held it so we can swap in a fresh renderer cleanly.
        if getattr(self, "_svs_item", None) is not None:
            old_scene = self._svs_item.scene()
            if old_scene is not None:
                old_scene.removeItem(self._svs_item)
            self._svs_item = None

        self.svs = renderer
        # Canonical renderer handle. The screenbuilder assigns YAML `options`
        # as raw attributes, so `self.svs` is frequently overwritten with the
        # `svs:` config DICT after this runs (see the note in paintEvent). Keep
        # a reference under a name that is NOT a YAML option key so code that
        # needs the live renderer (e.g. _svs_drawing) can always find it.
        self._svs_renderer = renderer
        self._attach_pose_source(renderer)
        # Z-order layers inside the AI scene:
        #   z =  1.0  — pitch ladder lines, numerals  (setZValue(1) in resizeEvent)
        #   z =  0.5  — background renderer (this item, default)
        #   z =  0.0  — sky_rect, land_rect (the static artificial horizon)
        # So the renderer covers the static blue/brown background but stays
        # behind the pitch ladder. Configurable via the SVS `z_value` key.
        #
        # GL viewport (P5): the renderer draws directly into the view's
        # backing GL surface between begin/endNativePainting — no
        # offscreen FBO, no glReadPixels. The QPainter scene items
        # (pitch ladder, symbology) render through Qt's GL paint
        # engine on the same surface. FullViewportUpdate is required
        # for GL viewports (partial updates are not supported).
        from PyQt6.QtOpenGLWidgets import QOpenGLWidget
        if not isinstance(self.viewport(), QOpenGLWidget):
            glw = QOpenGLWidget()
            # MSAA (P7): antialiases the whole AI — terrain silhouettes
            # and QPainter symbology alike. The driver grants the
            # closest supported sample count (0 if unsupported), so
            # this degrades silently.
            # Default 2x: at panel sizes the visual difference from 4x is
            # marginal, but terrain fill cost roughly halves — measured
            # decisive for holding 30 Hz at metro worst-case poses.
            if msaa_samples > 1:
                fmt = QSurfaceFormat()
                fmt.setSamples(msaa_samples)
                glw.setFormat(fmt)
            self.setViewport(glw)
            self.setViewportUpdateMode(
                QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        # Display frame rate (P4): the AI frame clock's tick rate.
        self.set_frame_rate(frame_rate)
        self._svs_z = z_value
        self._svs_item = self._make_background_item(renderer)
        self._attach_svs_item_if_ready()

    def _attach_pose_source(self, renderer):
        """Take the renderer's position interpolator, if it has one, and
        seed it from the current FIX values — the valueChanged signals for
        anything set before now have already fired and will not repeat
        until the value changes again."""
        make = getattr(renderer, "make_pose_source", None)
        self._pose = make() if make is not None else None
        if self._pose is None:
            return
        for key in ("GS", "TRACK", "VS"):
            self._pose.set_fail(key, self._fpm_failed(key))
        self._pose.set_dynamics(gs_kt=self._fpm_gs,
                                track_deg=self._fpm_track,
                                vs_fpm=self._fpm_vs)
        if self._raw_lat or self._raw_lon:
            self._pose.set_position(self._raw_lat, self._raw_lon)
        if self._svs_alt:
            self._pose.set_altitude(self._svs_alt)

    def _make_background_item(self, renderer):
        item = background.make_background_item(self, renderer)
        item.setZValue(getattr(self, "_svs_z", 0.5))
        return item

    def frame_pose(self):
        """The pose the background renderer draws the current frame for:
        a value, so the renderer never reads this widget's state."""
        vp = self.viewport()
        offset_px = self._horizon_offset_px()
        return background.FramePose(
            width=vp.width(), height=vp.height(),
            lat=self._svs_lat, lon=self._svs_lon, alt_ft=self._svs_alt,
            pitch_deg=self._pitchAngle, roll_deg=self._rollAngle,
            # The renderer projects in true-north coordinates, so subtract
            # local magnetic variation from the magnetic HEAD. _magvar is 0
            # when the FIX MAGVAR key isn't published -- the picture then
            # sits with a constant rotation equal to local variation.
            heading_true_deg=self._fpm_head - getattr(self, "_magvar", 0.0),
            px_per_deg=getattr(self, "pixelsPerDeg",
                               vp.height() / self.pitchDegreesShown),
            device_pixel_ratio=vp.devicePixelRatioF(),
            roll_pivot_px=offset_px,
            lens_shift_px=offset_px,
            position_valid=self._svs_geometry_valid())

    def _attach_svs_item_if_ready(self):
        """Idempotently add the background renderer's scene item to the
        current scene. ``resizeEvent`` rebuilds ``self.scene`` on every
        resize, so the item has to be re-attached each time the scene
        changes. If the item's C++ object was deleted with a destroyed
        scene, rebuild the thin wrapper around the surviving renderer.

        Resolved clobber-safe (self.svs is often the YAML config DICT the
        screenbuilder overwrites it with — see the note in set_svs_config):
        rebuilding around that dict instead of the live renderer leaves the
        item wrapping something with no ``paint_frame``, so every SVS layer
        silently stops drawing after the next scene rebuild."""
        svs = self._live_svs()
        if svs is None:
            return
        # self.scene is the inherited QGraphicsView.scene method until
        # resizeEvent assigns the instance attribute — guard against that.
        scene = self.__dict__.get("scene")
        if scene is None:
            return
        item = getattr(self, "_svs_item", None)
        if item is not None:
            try:
                if item.scene() is scene:
                    return
                scene.addItem(item)
                return
            except RuntimeError:
                pass  # wrapper points at a deleted C++ object — rebuild
        self._svs_item = self._make_background_item(svs)
        scene.addItem(self._svs_item)

    def _fpmValueChanged(self, key, value):
        was = key in self._nonfinite
        if self._finite(key, value) is None:
            if not was:
                if self._pose is not None and key in ("GS", "TRACK", "VS"):
                    self._pose.set_fail(key, True)
                self.update()
            return
        if was:
            if self._pose is not None and key in ("GS", "TRACK", "VS"):
                self._pose.set_fail(key, self._fpm_fail[key])
            self.update()
        setattr(self, f'_fpm_{key.lower()}', value)
        # Feed the dead-reckoning inputs; the frame clock repaints.
        dynamics = {"GS": "gs_kt", "TRACK": "track_deg", "VS": "vs_fpm"}
        if self._pose is not None and key in dynamics:
            self._pose.set_dynamics(**{dynamics[key]: value})
        self._frame_dirty = True

    def _fpmFailChanged(self, key, fail):
        self._fpm_fail[key] = fail
        if self._pose is not None:
            self._pose.set_fail(key, fail or key in self._nonfinite)
        if self.isVisible():
            self.update()

    def _fpmBadChanged(self, key, bad):
        self._fpm_bad[key] = bad
        if self.isVisible():
            self.update()

    def _fpmOldChanged(self, key, old):
        self._fpm_old[key] = old
        if self.isVisible():
            self.update()

    def _magvarFlagChanged(self, flag, state):
        """MAGVAR bad/fail. Repaint at once, like the position flags: the
        terrain goes and SVS UNAVAIL shows."""
        self._magvar_flags[flag] = state
        self._frame_dirty = True
        self._update_land_brush()
        if self.isVisible():
            self.update()

    def _magvarValueChanged(self, value):
        was = "MAGVAR" in self._nonfinite
        value = self._finite("MAGVAR", value)
        if value is not None:
            self._magvar = value
        if was != ("MAGVAR" in self._nonfinite):
            self._update_land_brush()
            self.update()
        self._frame_dirty = True

    def _magvar_valid(self):
        """False while MAGVAR is bad or failed (old is still usable), or
        NaN or inf (NANDISP1)."""
        return not (any(self._magvar_flags.values())
                    or "MAGVAR" in self._nonfinite)

    def _svs_geometry_valid(self):
        """What the SVS needs to place terrain: a valid position and a
        usable MAGVAR for the true heading."""
        return self._svs_position_valid() and self._magvar_valid()

    def _fpmVpathOldChanged(self, old):
        self._fpm_vpath_old = old
        if self.isVisible():
            self.update()

    def update(self):  # noqa: A003 — deliberate QWidget.update override
        """Route repaint requests to the viewport widget. With the P5
        QOpenGLWidget viewport, update() on the view widget itself
        does not invalidate the GL surface — only the initial expose
        would ever paint. viewport().update() is correct for both GL
        and raster viewports."""
        self.viewport().update()

    def _positionValueChanged(self, key, value):
        """GPS position inputs (LAT, LONG, TALT): store raw, with the
        time the value arrived (the frame clock may be what delivered it,
        up to a frame later: FIXCOAL1). TALT goes to the pose source, if
        a renderer brought one, at once; LAT and LONG wait for the frame
        clock to hand them over as a pair (_feed_pose), and it samples the
        interpolated pose."""
        was = key in self._nonfinite
        if self._finite(key, value) is None or was:
            # A non-finite position removes the terrain as a failed one
            # does (NANDISP1); repaint at once on the change either way.
            self._update_land_brush()
            self.update()
            if key in self._nonfinite:
                self._frame_dirty = True
                return
        pose = self._pose
        at = fix_coalesce.value_time()
        if key == "LAT":
            self._svs_lat = self._raw_lat = value
            self._fix_at = time.monotonic() if at is None else at
        elif key == "LONG":
            self._svs_lon = self._raw_lon = value
            self._fix_at = time.monotonic() if at is None else at
        elif key == "TALT":
            self._svs_alt = value
            if pose is not None:
                pose.set_altitude(value, **({} if at is None else {"at": at}))
        self._frame_dirty = True

    def _feed_pose(self):
        """Hand the pose source the position fix that arrived since the
        last frame: LAT and LONG as the one pair the bus now holds, dated
        by its arrival. Once per frame, not once per key. The two reach
        the widget one after the other, and a pair made of one new value
        and one old is a position no fix reported: a fix interval's travel
        off, which at 200 kt on a 1 Hz receiver the pose source would take
        for the aircraft having been moved."""
        at, self._fix_at = self._fix_at, None
        if at is not None and self._pose is not None:
            self._pose.set_position(self._raw_lat, self._raw_lon, at=at)

    def _positionFlagChanged(self, key, flag, state):
        """LAT/LONG/TALT old/bad/fail. Repaint at once, like the attitude flags:
        dropping the terrain is an alert, not a frame-clock sample."""
        self._svs_pos_flags[key][flag] = state
        self._frame_dirty = True
        self._update_land_brush()
        if self.isVisible():
            self.update()

    def _svs_position_valid(self):
        """True when LAT, LONG and TALT are all current, not bad, not failed
        and finite."""
        return not (any(any(f.values()) for f in self._svs_pos_flags.values())
                    or self._nonfinite & {"LAT", "LONG", "TALT"})

    def _aoaValueChanged(self, value):
        was = "AOA" in self._nonfinite
        if self._finite("AOA", value) is None or was:
            self._frame_dirty = True
            if "AOA" in self._nonfinite:
                return
        if value != self._aoa:
            self._aoa = value
            self._frame_dirty = True

    def _aoaAuxChanged(self, aux):
        warn = aux.get("Warn")
        if warn != self._aoa_warn:
            self._aoa_warn = warn
            self._frame_dirty = True

    def _aoaFlagChanged(self, flag, state):
        """AOA old/bad/fail. Repaint at once, like the position flags: a
        stall-margin cue drawn from a stale AOA is misleading."""
        self._aoa_flags[flag] = state
        self._frame_dirty = True
        if self.isVisible():
            self.update()

    def _pitch_limit_margin_deg(self):
        """Degrees of AOA left before the stall-warning AOA (AOA.Warn - AOA),
        or None when there is no honest margin: AOA old, bad or failed (the
        onspeed plugin publishes AOA bad below its mute airspeed), or no
        warning setpoint (AOA.Warn None)."""
        if (any(self._aoa_flags.values()) or self._aoa_warn is None
                or "AOA" in self._nonfinite or non_finite(self._aoa_warn)):
            return None
        return self._aoa_warn - self._aoa

    def _fdValueChanged(self, key, value):
        if self._finite(key, value) is not None:
            self._fd_value[key] = value
        self._frame_dirty = True

    def _fdFlagChanged(self, key, flag, state):
        """FDENG/FDPITCH/FDROLL old/bad/fail. Repaint at once: the frame
        clock skips a frame whose pose did not move, and a bar left on the
        glass after its command went stale is a frozen FD."""
        self._fd_flags[key][flag] = state
        self._frame_dirty = True
        if self.isVisible():
            self.update()

    def flight_director_command(self):
        """The commanded (pitch, roll) to draw, or None for no FD.

        None when fd_style is off, when FDENG is false, when any FD key is
        old, bad or failed, or when PITCH or ROLL is: the bars show the error
        between the command and the attitude, so without a valid attitude
        they point at nothing."""
        if self._fd_style() == "off":
            return None
        if any(any(f.values()) for f in self._fd_flags.values()):
            return None
        if any(k in self._nonfinite for k in FD_KEYS):
            return None
        if not self._fd_value["FDENG"]:
            return None
        for k in ("PITCH", "ROLL"):
            if self._AIOld[k] or self._AIBad[k] or self._att_failed(k):
                return None
        return self._fd_value["FDPITCH"], self._fd_value["FDROLL"]

    def _fd_style(self):
        style = str(getattr(self, "fd_style", "single_cue")).lower()
        return style if style in FD_STYLES else "single_cue"

    def set_frame_rate(self, fps):
        """(Re)start the display frame clock at *fps* (clamped 5-60)."""
        fps = max(5.0, min(60.0, float(fps)))
        self._frame_rate = fps
        self._frame_timer.start(int(round(1000.0 / fps)))

    def _frame_tick(self):
        """Display-rate tick: sample the interpolated pose, apply it,
        and repaint — but only when something actually changed, so a
        parked aircraft costs near-zero CPU. Every tick of a visible AI
        also releases the main window's held flush (FLUSH1), so the window
        flushes once per frame instead of once per FIX key. The FIX values
        that arrived since the last tick are applied first (FIXCOAL1), so
        the frame shows them."""
        if not self.isVisible():
            return
        try:
            fix_coalesce.drain()
            self._frame_step()
        finally:
            pacer = flush_pacer.for_widget(self)
            if pacer is not None:
                pacer.tick(self)

    def _frame_step(self):
        if self.__dict__.get("scene") is None:
            return
        self._feed_pose()
        sampled = self._pose.sample() if self._pose is not None else None
        if sampled is not None:
            lat, lon, alt = sampled
            self._svs_lat = lat
            self._svs_lon = lon
            if alt is not None:
                self._svs_alt = alt
        pose_key = (round(self._svs_lat, 8), round(self._svs_lon, 8),
                    round(self._svs_alt, 2), self._pitchAngle,
                    self._rollAngle, self._fpm_head, self._latAccel,
                    self._tas)
        # AER-1714: an async SVS overlay collector (water/highways/airports/
        # obstacles) can land a result on a background worker with the pose
        # completely unchanged -- a stationary aircraft. Nothing else would
        # set _frame_dirty in that case, so the result would sit parked
        # forever behind the early-out below. consume_async_dirty() is a
        # cheap flag check, not an unconditional repaint, so a genuinely
        # static scene still costs near-zero CPU.
        svs = self._live_svs()
        if svs is not None and svs.consume_async_dirty():
            self._frame_dirty = True
        if not self._frame_dirty and pose_key == self._frame_last_pose:
            return
        self._frame_last_pose = pose_key
        self._frame_dirty = False
        self._update_land_brush()
        self.redraw()
        self.update()

    def _draw_traffic_label(self, p, w, h, svs):
        """The SVS traffic-source legend, bottom left (TFCNET3): ``TFC
        (NET)`` while the scene draws internet traffic, ``NO NET TFC`` in
        amber once that source has failed. The renderer supplies the
        ``(text, failed)`` pair; anything else (no renderer, no traffic,
        a receiver, a stand-in) draws nothing."""
        if svs is None or not getattr(svs, "enabled", False):
            return
        fn = getattr(svs, "traffic_label", None)
        label = fn() if callable(fn) else None
        if not (isinstance(label, tuple) and len(label) == 2
                and isinstance(label[0], str) and label[0]):
            return
        text, failed = label
        p.save()
        f = QFont(self.font_family, -1, QFont.Weight.Bold)
        f.setPixelSize(max(10, qRound(self.fontSize * 0.6)))
        p.setFont(f)
        fm = p.fontMetrics()
        pad = 4.0
        bw = fm.horizontalAdvance(text) + 2 * pad
        bh = fm.height() + 2 * pad
        box = QRectF(6.0, h - bh - 6.0, bw, bh)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(30, 30, 30, 190))
        p.drawRoundedRect(box, 3.0, 3.0)
        p.setPen(QPen(QColor(255, 190, 60) if failed is True
                      else QColor(Qt.GlobalColor.white)))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        p.restore()

    def _live_svs(self):
        """The live ``SVSRenderer``, resolved clobber-safe — or None.

        Prefers ``_svs_renderer`` (stashed by set_svs_config under a non-YAML
        name), falls back to ``self.svs`` for the base-AI case, and never
        returns the YAML config DICT the screenbuilder commonly overwrites
        ``self.svs`` with. Every consumer that needs the renderer's live
        state (``enabled`` / ``gl_failed`` / ``drew_terrain``) must go through
        here, or it silently reads a dict and sees every flag as False."""
        s = getattr(self, "_svs_renderer", None)
        if s is None or isinstance(s, dict):
            s = getattr(self, "svs", None)   # base-AI case: self.svs is the renderer
        if s is None or isinstance(s, dict):
            return None
        return s

    def _svs_drawing(self):
        """True when the SVS is genuinely painting terrain — enabled, ready,
        not GL-failed, the position is valid, and it actually drew terrain on
        the last frame. Used to decide whether the artificial brown ground can
        be replaced by sky."""
        s = self._live_svs()
        if s is None:
            return False
        return (getattr(s, "enabled", False)
                and getattr(s, "ready", False)
                and not getattr(s, "gl_failed", False)
                and self._svs_geometry_valid()
                and getattr(s, "drew_terrain", False))

    def _update_land_brush(self):
        """Set the below-horizon (land) fill. Degraded data stays grey; when
        the SVS is actively drawing terrain we paint the land area SKY so the
        synthetic terrain (and the haze that melts it into the sky) is all you
        see below the horizon — no brown sliver between terrain and horizon.
        Otherwise the normal brown attitude ground is the fail-safe. Only
        re-applies on change, so it never thrashes the scene per frame."""
        if not hasattr(self, "land_rect"):
            return
        if self.getAIOld() or self.getAIBad():
            want = self.gray_land
        elif self._svs_drawing():
            want = self.gblue_brush          # sky — SVS terrain is the ground
        else:
            want = self.gbrown_brush         # fail-safe brown attitude ground
        if want is not getattr(self, "_land_brush_cur", None):
            self.land_rect.setBrush(want)
            self._land_brush_cur = want

    def _fpm_solution_valid(self):
        """Whether the flight-path marker has a usable solution to draw.

        Needs the GPS inputs present (VPATH is optional -- real GPS sources
        won't publish it, so it must not gate the FPM) AND a groundspeed above
        ``_FPM_MIN_GS_KT``. Below that the track is undefined/noisy and the
        marker would dart around the screen (issue #70); the user's report was
        rapid horizontal movement while stationary at idle."""
        required = ('VS', 'GS', 'TRACK', 'HEAD')
        if any(self._fpm_failed(k) for k in required):
            return False
        if self._fpm_gs < self._FPM_MIN_GS_KT:
            return False
        return True

    def _drawFPM(self, p, w, h):
        """Draw GPS flight path marker if a valid solution exists and show_fpm
        is set."""
        if not self.show_fpm or not self._fpm_solution_valid():
            return
        required = ('VS', 'GS', 'TRACK', 'HEAD')
        fpm_bad = (any(self._fpm_bad[k] or self._fpm_old[k] for k in required)
                   or not self._magvar_valid())

        # Vertical flight path angle. Prefer the authoritative VPATH
        # FIX key when the source publishes it (X-Plane idx 18 slot 3
        # is the same value X-Plane's own primary-flight-display FPM
        # uses). Fall back to atan2(VS, GS), which is correct in
        # steady state but lags VPATH on transient descents. VPATH is
        # used only while it is fresh: a source that does not publish it
        # leaves it old at 0.0, not failed (AER-5799).
        if not (self._fpm_failed('VPATH') or self._fpm_vpath_old
                or self._fpm_bad['VPATH']):
            fpa_deg = self._fpm_vpath
        else:
            gs_fpm = self._fpm_gs * 101.269  # knots → ft/min
            if gs_fpm > 10.0:
                fpa_deg = math.degrees(math.atan2(self._fpm_vs, gs_fpm))
            else:
                fpa_deg = 0.0
        self._fpm_fpa_deg = fpa_deg  # observability for AER-5799 tests
        # Drift angle: crab relative to heading, normalised ±180°.
        # TRACK (idx 18 slot 2 = hpath) is the TRUE ground track;
        # HEAD is magnetic. Subtract MAGVAR from HEAD so both legs of
        # the subtraction are in the true-north frame — otherwise the
        # FPM sits one local-mag-var off its real screen position
        # (same bug class as the pre-MAGVAR SVS projection).
        head_true = self._fpm_head - getattr(self, "_magvar", 0.0)
        self._fpm_head_true = head_true  # observability contract: see tests/instruments/ai/test_magvar.py
        drift_deg = ((self._fpm_track - head_true) + 180.0) % 360.0 - 180.0

        ppd = getattr(self, 'pixelsPerDeg', self.height() / self.pitchDegreesShown)
        sym_r = self.bankMarkSize * 0.65
        x_roll = self._horizontal_px(drift_deg, ppd)
        self._fpm_x_px = x_roll  # pre-clamp; observability for #304 tests
        # The flight path is measured from the HORIZON, not the boresight. The
        # aircraft symbol sits `pitch` above the horizon, so the FPM belongs
        # (pitch - fpa) below the symbol -- i.e. fpa above the horizon. In
        # nose-high level flight (high AoA, fpa ~ 0) that drops the marker from
        # the boresight onto the horizon line, where it belongs.
        # On the ladder's scale, so over SVS terrain it is the terrain's
        # tangent: the FPM sits on the terrain the airplane is headed for
        # (AC 23-26 3.c, AER-5125).
        y_roll = self._pitch_px(self._pitchAngle - fpa_deg, ppd)
        self._fpm_y_px = y_roll  # pre-clamp; observability for AER-5125 tests

        # Clamp to widget interior (in rolled frame, conservative)
        max_x = w / 2.0 - sym_r * 3.0
        max_y = h / 2.0 - sym_r * 3.0
        x_roll = max(-max_x, min(max_x, x_roll))
        y_roll = max(-max_y, min(max_y, y_roll))

        fpm_color = QColor(0, 200, 0) if not fpm_bad else QColor(255, 165, 0)
        pen = QPen(fpm_color)
        pen.setWidth(max(1, qRound(self.fontSize * 0.05)))

        p.save()
        p.resetTransform()
        # Raise the FPM base with the rest of the attitude reference so it
        # tracks the (possibly raised) horizon; 0 offset by default = centred.
        p.translate(w / 2.0, h / 2.0 - self._horizon_offset_px())
        p.rotate(self._rollAngle * -1.0)   # align with pitch ladder
        p.translate(x_roll, y_roll)         # move to flight-path position
        p.rotate(self._rollAngle)           # symbol stays upright in display space
        p.setPen(pen)
        p.setBrush(Qt.GlobalColor.transparent)
        p.drawEllipse(QPointF(0.0, 0.0), sym_r, sym_r)
        p.drawLine(QPointF(-sym_r * 2.4, 0.0), QPointF(-sym_r * 1.1, 0.0))
        p.drawLine(QPointF( sym_r * 1.1, 0.0), QPointF( sym_r * 2.4, 0.0))
        p.drawLine(QPointF(0.0, -sym_r * 1.1), QPointF(0.0, -sym_r * 2.0))
        p.restore()

    def _draw_flight_director(self, p, w, h, command):
        """Draw the flight director command bars for *command* (FDPITCH,
        FDROLL) in fd_style.

        Both styles show the error between the command and the attitude,
        relative to the fixed aircraft symbol: the cue sits (FDPITCH - PITCH)
        above it, on the pitch ladder's scale (so with wings level it is on
        the ladder rung at FDPITCH), and shows the bank error FDROLL - ROLL.
        Flying the command puts the symbol in the cue.

        single_cue: a chevron that banks by the bank error, just above the
        symbol when satisfied (the Garmin look). cross_pointer: a horizontal
        pitch bar and a vertical roll bar that moves sideways, full deflection
        at FD_ROLL_FULL_SCALE_DEG of bank error."""
        fd_pitch, fd_roll = command
        style = self._fd_style()
        ss = max(0.3, min(3.0, float(getattr(self, "symbol_scale", 1.0))))
        ppd = getattr(self, 'pixelsPerDeg', h / self.pitchDegreesShown)
        cx, cy = w / 2.0, h / 2.0 - self._horizon_offset_px()
        y = self._pitch_px(self._pitchAngle - fd_pitch, ppd)
        roll_err = fd_roll - self._rollAngle
        roll_err = (roll_err + 180.0) % 360.0 - 180.0
        span = w * 0.16 * ss                  # half-span of either cue
        thick = max(3.0, h * 0.014 * ss)
        # Pinned inside the glass, so a large error still points the way.
        margin = thick * 3.0
        ay = max(margin - cy, min(h - margin - cy, y))
        self._fd_y_px = y                     # pre-clamp; observability
        self._fd_roll_err = roll_err

        pen = QPen(QColor(Qt.GlobalColor.black))
        pen.setWidthF(1.5)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        p.save()
        p.resetTransform()
        p.translate(cx, cy + ay)
        p.setPen(pen)
        p.setBrush(QBrush(QColor(FD_COLOR)))
        if style == "cross_pointer":
            x = max(-1.0, min(1.0, roll_err / FD_ROLL_FULL_SCALE_DEG)) * span
            self._fd_x_px = x
            # Pitch bar moves with the pitch error, roll bar sideways with
            # the bank error; they cross at the symbol when satisfied.
            p.drawRect(QRectF(-span, -thick / 2.0, 2.0 * span, thick))
            p.translate(0.0, -ay)
            p.drawRect(QRectF(x - thick / 2.0, -span, thick, 2.0 * span))
        else:
            self._fd_x_px = 0.0
            p.rotate(roll_err)
            gap = max(2.0, h * 0.006)
            drop = span * 0.30                # the garmin symbol's anhedral
            p.drawPolygon(QPolygonF([
                QPointF(0.0, -gap),
                QPointF(span, drop - gap),
                QPointF(span, drop - gap - thick),
                QPointF(0.0, -gap - thick * 1.6),
                QPointF(-span, drop - gap - thick),
                QPointF(-span, drop - gap)]))
        p.restore()
        self._fd_drawn = True

    def _draw_recovery_chevrons(self, p, w, h):
        """AC 25-11B App A A.2.2: at an unusual pitch attitude, large chevrons
        point to the nearest horizon so the pilot can recognise the attitude and
        initiate recovery within one second. Drawn in the rolled attitude frame
        (like the pitch ladder / FPM) so they track the horizon at any bank; the
        stack marches toward the horizon and the apexes point at it -- down when
        nose-high (the horizon has fallen below the symbol), up when nose-low.
        Direction is which side of level the aircraft is on, not which of the
        two OR'd trigger conditions fired -- since AER-1805 the geometric term
        can engage below unusualPitchHighDeg (e.g. pitch=25 at a raised
        horizon_position), where a threshold-relative test would point the
        chevrons the wrong way."""
        nose_high = self._pitchAngle > 0
        d = 1.0 if nose_high else -1.0     # +y is down: +1 points/leads to ground
        half = w * 0.16                    # chevron half-width (shoulder to centre)
        depth = h * 0.09                   # how far the apex leads the shoulders
        step = h * 0.15                    # vertical spacing of the stack
        y0 = d * h * 0.13                  # first chevron, offset toward the horizon

        pen = QPen(QColor(255, 176, 0))    # amber -- caution, not a failure
        pen.setWidth(max(3, qRound(self.fontSize * 0.14)))
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)

        p.save()
        p.resetTransform()
        p.translate(w / 2.0, h / 2.0 - self._horizon_offset_px())
        p.rotate(self._rollAngle * -1.0)   # align with the pitch ladder
        p.setPen(pen)
        p.setBrush(Qt.GlobalColor.transparent)
        for i in range(3):
            yc = y0 + d * i * step
            p.drawPolyline(QPolygonF([
                QPointF(-half, yc),
                QPointF(0.0, yc + d * depth),
                QPointF(half, yc),
            ]))
        p.restore()

    def _draw_pitch_limit(self, p, w, h, margin):
        """AC 25-11B App A A.2.4: the pitch-limit indicator. Two bars either
        side of the aircraft symbol, each with three ticks rising outboard,
        `margin` degrees (AOA.Warn - AOA) above the symbol at the pitch-ladder
        scale. AOA is measured in the aircraft's plane of symmetry, which is
        the screen vertical, so the marker is drawn upright rather than in the
        rolled ladder frame; wings level it lands at PITCH + margin on the
        ladder. Amber while there is margin left, red at or past the warning
        AOA (the marker then sits on or below the symbol). Clamped to the
        glass so a large margin pins at the edge instead of vanishing."""
        ppd = getattr(self, "pixelsPerDeg", self.height() / self.pitchDegreesShown)
        cy = h / 2.0 - self._horizon_offset_px()
        y = cy - self._pitch_px(margin, ppd)
        pad = h * 0.04
        y = max(pad, min(h - pad, y))

        inner = w * 0.07                   # gap half-width (clears the symbol centre)
        outer = w * 0.19                   # bar outer end
        tick = h * 0.035                   # tick height
        col = QColor(255, 40, 40) if margin <= 0 else QColor(255, 176, 0)
        pen = QPen(col)
        pen.setWidth(max(3, qRound(self.fontSize * 0.12)))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        halo = QPen(QColor(Qt.GlobalColor.black))
        halo.setWidth(pen.width() + 2)
        halo.setCapStyle(Qt.PenCapStyle.RoundCap)

        lines = []
        for s in (-1.0, 1.0):
            lines.append(QLineF(s * inner, y, s * outer, y))
            for i in range(3):
                x = s * (inner + (outer - inner) * (i + 0.5) / 3.0)
                lines.append(QLineF(x, y, x + s * tick * 0.6, y - tick))

        p.save()
        p.resetTransform()
        p.translate(w / 2.0, 0.0)
        p.setBrush(Qt.GlobalColor.transparent)
        for pn in (halo, pen):             # dark halo first: legible over sky and terrain
            p.setPen(pn)
            p.drawLines(lines)
        p.restore()

    # the pitchItems list contains a tuple that represents all of the tick marks
    # and text of the Pitch graducations.  The first item of the tuple is the angle
    # and the second is the item reference.  We use this to make the tick marks
    # disappear when they are a certain distance from the current pitch angle
    def setPitchItems(self):
        # Optional G1000-style declutter: the ladder may climb INTO the
        # arch of the bank arc (useful space), but stops just below the
        # slip/skid ball -- rows whose screen position rises above the
        # ball's bottom edge are hidden. The ball rides at
        # anchor - r + 3*markSize with radius 0.8*markSize (paintEvent),
        # so the cutoff is that bottom edge plus a half-mark of air.
        # Row-granular, evaluated in SCREEN space so it tracks roll,
        # pitch, horizon_position and the bank placement knobs.
        cut = None
        if getattr(self, "pitch_ladder_avoid_bank", False):
            h = self.height()
            r = self.bankAngleRadius if self.bankAngleRadius else h / 3
            m = self.bankMarkSize
            cut = self._bank_anchor_y(h) - r + m * 4.3
        # Over SVS terrain each visible rung moves off its linear scene y to
        # the terrain's tangent (_pitch_px): rung i belongs _pitch_px(i - p)
        # above the boresight, and the view centres the boresight
        # _pitch_px(p) above the scene's horizon. Zero shift without SVS.
        base_y = getattr(self, "_pitchItemY", None)
        if base_y is not None and len(base_y) != len(self.pitchItems):
            base_y = None
        conformal = self._svs_conformal()
        p = self._pitchAngle
        ppd = getattr(self, "pixelsPerDeg", self.height() / self.pitchDegreesShown)
        horizon_px = self._pitch_px(p, ppd) if conformal else 0.0
        for n, each in enumerate(self.pitchItems):
            visible = abs(each[0] - p) < self.visiblePitchAngle
            if base_y is not None:
                dy = 0.0
                if conformal and visible:
                    dy = (ppd * each[0] - horizon_px
                          - self._pitch_px(each[0] - p, ppd))
                if each[1].y() != base_y[n] + dy:
                    each[1].setY(base_y[n] + dy)
            if visible:
                if cut is not None:
                    pt = self.mapFromScene(
                        each[1].sceneBoundingRect().center())
                    if pt.y() < cut:
                        each[1].setOpacity(0)
                        continue
                each[1].setOpacity(self.pitchOpacity)
            else:
                each[1].setOpacity(0)

    def _draw_horizon_heading(self, p, w, h):
        # Compass heading scale on the white horizon line: short vertical ticks
        # every horizon_heading_interval degrees and an upright numeric label
        # every horizon_heading_label_interval degrees. Drawn in the rolled
        # frame (the FPM's transform) so the ticks sit on -- and tilt with --
        # the horizon and scroll as the aircraft turns. Magnetic HEAD drives the
        # positions; the marks and the aircraft heading are both magnetic, so
        # the relative offset equals the true-bearing offset and the ticks line
        # up with the SVS terrain (the magnetic variation cancels out).
        if not getattr(self, "horizon_heading_marks", False):
            return
        if self._fpm_bad.get("HEAD") or self._fpm_failed("HEAD") \
                or self._fpm_old.get("HEAD"):
            return
        ppd = getattr(self, "pixelsPerDeg",
                      self.height() / self.pitchDegreesShown)
        head = self._fpm_head
        interval = max(1, int(getattr(self, "horizon_heading_interval", 10)))
        label_iv = max(interval,
                       int(getattr(self, "horizon_heading_label_interval", 20)))
        tick_len = float(getattr(self, "horizon_heading_tick_length", 5))
        col = QColor(getattr(self, "horizon_heading_color", "#ffffff"))
        if not col.isValid():
            col = QColor(Qt.GlobalColor.white)
        roll = self._rollAngle

        p.save()
        p.resetTransform()
        p.translate(w / 2.0, h / 2.0 - self._horizon_offset_px())
        p.rotate(-roll)
        horizon_y = self._pitch_px(self._pitchAngle, ppd)   # the pitch=0 line in this frame
        # The same rolled frame as a QTransform, to place each label's anchor
        # (AIGLYPH1). Rotating back by +roll for an upright label leaves m11
        # 1 +/- an ulp, which Qt's GL engine keys a separate glyph cache on
        # (QTransform.fromScale compares exactly, four caches a font), so the
        # labels kept refilling the glyph texture and stalled the V3D. Mapping
        # the anchor and drawing with a pure translate gives one cache.
        rolled = QTransform()
        rolled.translate(w / 2.0, h / 2.0 - self._horizon_offset_px())
        rolled.rotate(-roll)

        pen = QPen(col)
        pen.setWidth(max(1, qRound(self.fontSize * 0.04)))
        p.setPen(pen)
        f = QFont(self.font_family)
        f.setPixelSize(max(8, qRound(self.fontSize * 0.55)))
        p.setFont(f)
        fm = p.fontMetrics()
        cull = w * 0.75

        # Fill the glyph cache with every label once, in a transparent pen,
        # so a label turning into view for the first time does not fill the
        # texture mid-flight either (AIGLYPH1). Qt keys cached glyphs on the
        # glyph and its position in this local frame, which is the same at
        # any translate, so this covers every later draw of the same font.
        warm = (f.key(), label_iv)
        if getattr(self, "_heading_glyphs_warm", None) != warm:
            self._heading_glyphs_warm = warm
            p.save()
            p.resetTransform()
            p.setPen(Qt.GlobalColor.transparent)
            for mk in range(0, 360, label_iv):
                lbl = self._heading_label(mk)
                p.drawText(QPointF(-fm.horizontalAdvance(lbl) / 2.0, -3.0), lbl)
            p.restore()

        for mk in range(0, 360, interval):
            d = ((mk - head + 180.0) % 360.0) - 180.0
            if abs(d) >= 89.0:
                continue
            x = self._horizontal_px(d, ppd)
            if abs(x) > cull:
                continue
            p.drawLine(QPointF(x, horizon_y), QPointF(x, horizon_y - tick_len))
            if mk % label_iv == 0:
                lbl = self._heading_label(mk)
                anchor = rolled.map(QPointF(x, horizon_y - tick_len))
                p.save()
                p.resetTransform()   # upright despite bank, translate only
                p.translate(anchor.x(), anchor.y())
                p.drawText(QPointF(-fm.horizontalAdvance(lbl) / 2.0, -3.0), lbl)
                p.restore()
        p.restore()

    def _horizontal_px(self, deg, ppd):
        """Screen-x offset for something *deg* off the nose on the horizon
        (a heading tick, the FPM's drift). With SVS configured it uses the
        terrain's own horizontal projection, so the mark sits over the
        terrain at that bearing; the vertical ppd is the wrong scale there
        (h/pitchDegreesShown vs the terrain's pinned h/30) and linear where
        the terrain is a tangent (pyEfis #304). Without SVS there is no
        terrain to register with, so the long-standing linear scale stays."""
        if self._svs_conformal():
            return terrain_horizontal_px(deg, self.height())
        return deg * ppd

    def _pitch_px(self, deg, ppd=None):
        """Screen offset, in pixels along the rolled vertical, of something
        *deg* above the boresight on the pitch ladder's scale (negative =
        below). Every pitch-scale consumer goes through here: the ladder
        rungs, the zero-pitch line, the FPM, the horizon heading ticks and
        the pitch-limit cue.

        With SVS configured it is the terrain camera's own tangent,
        ppd * deg(tan(deg)), the same projection view_projection applies
        vertically. A linear ladder over a pinhole camera puts the terrain
        horizon 0.35 deg off the zero-pitch line at 15 deg of pitch and
        0.85 deg at 20, which lets terrain above the aircraft draw below
        that line (AC 23-26 3.c, AC 20-167B 4.3.2.5.3; AER-5125). Without
        SVS there is no terrain to register with, so the long-standing
        linear ladder stays, as in _horizontal_px."""
        if ppd is None:
            ppd = getattr(self, "pixelsPerDeg",
                          self.height() / self.pitchDegreesShown)
        if self._svs_conformal():
            d = max(-89.0, min(89.0, float(deg)))
            return ppd * math.degrees(math.tan(math.radians(d)))
        return deg * ppd

    def _svs_conformal(self):
        """True when SVS terrain is configured and enabled, so the symbology
        must register with its projection. Deliberately not _svs_drawing():
        the scale must not jump when one frame fails to paint terrain."""
        s = self._live_svs()
        return s is not None and bool(getattr(s, "enabled", False))

    @staticmethod
    def _heading_label(deg):
        # Magnetic heading label: cardinal letter at N/E/S/W, else the heading
        # in tens (060 -> "6", 340 -> "34"), matching the HSI compass rose.
        deg = int(round(deg)) % 360
        return {0: "N", 90: "E", 180: "S", 270: "W"}.get(deg, str(deg // 10))

    def _horizon_offset_px(self):
        # Pixels to shift the pitch=0 horizon UP from the viewport centre,
        # derived from horizon_position (percent up the screen; 50 = centred,
        # which yields 0). Positive = horizon higher on the screen.
        return (float(getattr(self, "horizon_position", 50)) / 100.0
                - 0.5) * self.height()

    def _bank_anchor_y(self, h):
        # Screen y of the bank-arc CENTRE, from bank_position (percent of
        # height measured UP from the bottom, like horizon_position;
        # 50 = the classic viewport centre). The whole bank cluster --
        # arc, roll pointer, datum triangle, diamonds, slip ball --
        # anchors here.
        pos = max(0.0, min(100.0,
                           float(getattr(self, "bank_position", 50))))
        return h * (1.0 - pos / 100.0)

    @staticmethod
    def _horizon_exit_pitch(horizon_position, pitch_degrees_shown):
        # Pure geometry (AC 23.1311-1C 8.5(b)): the pitch=0 horizon line
        # sits horizon_position percent up the screen, and the viewport
        # shows pitch_degrees_shown degrees top-to-bottom. Nose-down
        # (negative) pitch scrolls the horizon toward the TOP edge; nose-up
        # (positive) pitch scrolls it toward the BOTTOM edge. Returns the
        # (top_exit, bottom_exit) pitch angles -- in degrees -- at which the
        # horizon line leaves the glass on each side. f is the fraction of
        # the screen above the level horizon.
        f = 1.0 - float(horizon_position) / 100.0
        return (-f * pitch_degrees_shown, (1.0 - f) * pitch_degrees_shown)

    def _horizon_off_glass(self):
        # True once the current pitch has scrolled the pitch=0 horizon line
        # fully off the top or bottom edge of the viewport -- the condition
        # AC 23.1311-1C 8.5(b) actually asks for ("when the true horizon
        # line would not normally be displayed"), as a function of the live
        # horizon_position / pitchDegreesShown rather than a fixed angle.
        top, bottom = self._horizon_exit_pitch(
            getattr(self, "horizon_position", 50), self.pitchDegreesShown)
        if self._svs_conformal():
            # The horizon rides the terrain's tangent (_pitch_px), so it
            # reaches the edge at the pitch whose tangent is the linear exit.
            top, bottom = (math.degrees(math.atan(math.radians(a)))
                           for a in (top, bottom))
        return self._pitchAngle <= top or self._pitchAngle >= bottom

    def redraw(self):
        # self.scene is the inherited QGraphicsView.scene METHOD until
        # resizeEvent builds the instance attribute (see
        # _attach_svs_item_if_ready). showEvent can fire before the first
        # resizeEvent, so guard against drawing before the scene exists --
        # resizeEvent calls redraw() again once it's built.
        scene = self.__dict__.get("scene")
        if scene is None:
            return
        self.resetTransform()
        # The XXX scene is not an attitude: hold it level and centred, as
        # setFail shows it, rather than tilting it by the frozen roll on the
        # next frame some other input (TAS, ALAT) dirties (IFLAG6).
        _fail_scene = self.__dict__.get("fail_scene")
        if _fail_scene is not None and QGraphicsView.scene(self) is _fail_scene:
            self.centerOn(_fail_scene.width() / 2, _fail_scene.height() / 2)
            return
        # Raise the whole attitude reference per horizon_position. The view
        # rotates roll about the viewport CENTRE, so a plain vertical centre
        # offset would make the raised horizon swing around the centre (the
        # symbol would drift off the horizon at bank). Injecting the "up by
        # _off" shift rotated by the bank angle makes it a pure SCREEN-space
        # vertical shift after the -roll view rotation, so the horizon keeps
        # pivoting on the (raised) aircraft symbol at any bank. _off = 0 (the
        # default) leaves everything centred and unchanged.
        _off = self._horizon_offset_px()
        _rr = math.radians(self._rollAngle)
        self.centerOn(
            scene.width() / 2 + _off * math.sin(_rr),
            scene.height() / 2 + _off * math.cos(_rr)
            - self._pitch_px(self._pitchAngle, self.pixelsPerDeg))
        self.rotate(self._rollAngle * -1.0)

        # Pitch-item visibility tracks the pose applied above. This is
        # the ONLY steady-state caller (#127): the FIX pitch slot just
        # stores + marks the frame dirty, so the ladder walk runs at
        # most once per changed frame regardless of FIX burst rate.
        # (Previously run here only under pitch_ladder_avoid_bank, with
        # the FIX slot double-covering every other config.)
        self.setPitchItems()

    def paintEvent(self, event):
        # Wall-clock-bound paintEvent timing for perf debugging. When
        # svs_perf_log is enabled on the SVS renderer we report the
        # full paintEvent duration AND the gap between consecutive
        # paintEvents alongside the SVS-internal timings, so we can
        # see how much of the per-frame budget is consumed inside vs
        # outside SVS. Cheap to leave compiled in — perf object is
        # held by the SVS renderer and only does work when its
        # ``enabled`` flag is set.
        import time as _time
        perf = getattr(self._live_svs(), "_perf", None)
        if perf is not None and perf.enabled:
            _pe_t0 = _time.perf_counter_ns()
            _pe_last = getattr(self, "_perf_last_paint_ns", 0)
            if _pe_last:
                perf.add_ns("frame.gap_between_paintEvent",
                            _pe_t0 - _pe_last)
            self._perf_last_paint_ns = _pe_t0
        else:
            _pe_t0 = 0

        # Choose the below-horizon fill (grey / sky-while-SVS-draws / brown)
        # BEFORE the scene renders, so it's correct this frame. paintEvent runs
        # on every repaint, however it was triggered (FIX callbacks, the frame
        # clock, runway updates) — unlike _frame_tick, which short-circuits when
        # the pose key is unchanged. Change-cached, so it only touches the brush
        # on an actual transition.
        self._update_land_brush()
        if self.terrain_only:
            # Clean SVS-environment frame: hide the z=1 symbology scene items
            # (horizon line + pitch ladder), render terrain + sky only, and skip
            # every paintEvent overlay (aircraft symbol, bank, slip, FPM, ...).
            hl = getattr(self, "_horizon_line", None)
            if hl is not None:
                hl.setOpacity(0.0)
            for _i, _item in self.pitchItems:
                _item.setOpacity(0.0)
            super(AI, self).paintEvent(event)
            return
        super(AI, self).paintEvent(event)
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._paint_overlays(p)

        if _pe_t0:
            perf.add_ns("frame.ai_paintEvent_total",
                        _time.perf_counter_ns() - _pe_t0)

    def _paint_overlays(self, p):
        """Draw everything paintEvent adds on top of the composited scene:
        the static overlay image, the SVS-unavailable annunciation, the bank
        cluster, flight director, FPM, horizon heading scale and recovery
        chevrons.

        Painted directly with a QPainter rather than as QGraphicsItems, so it
        always lands in front of the SVS terrain (a low-z scene item added
        inside ``super().paintEvent()``). Split out of ``paintEvent`` so an
        offscreen capture path (``tools/svs_capture.py``, AER-763) can drive
        the same overlay drawing against a manually bound paint device --
        paintEvent itself is unreachable there since it needs a live
        QOpenGLWidget viewport, which in turn needs a real platform window.
        """
        w = self.width()
        h = self.height()
        r = self.bankAngleRadius
        m = self.bankMarkSize

        # Unusual-attitude regime (AC 25-11B App A A.2.2 / p.47) OR the
        # horizon line having scrolled off the glass (AC 23.1311-1C 8.5(b),
        # AER-1805) -- drives both the recovery chevrons and the de-clutter.
        # The two are independent conditions: a wide pitchDegreesShown /
        # centred horizon_position can hold an extreme pitch on-glass past
        # 30/-20 (still unusual -- the constants govern), while a raised
        # horizon_position can lose the horizon line well inside 30/-20
        # (the geometric term governs). Computed up front so the
        # non-essential overlays below can be suppressed this frame; the
        # chevrons themselves are drawn last (on top).
        self._show_recovery_chevrons = (
            self._pitchAngle > self.unusualPitchHighDeg
            or self._pitchAngle < self.unusualPitchLowDeg
            or self._horizon_off_glass())
        self._decluttered = (self._show_recovery_chevrons
                             or abs(self._rollAngle) > self.unusualBankDeg)

        # Flight director (AFC5): non-essential at an unusual attitude, so
        # de-cluttered like the FPM. The single cue goes under the aircraft
        # symbol, which nests in it; the cross-pointer bars cross over it.
        self._fd_drawn = False
        fd = None if self._decluttered else self.flight_director_command()
        if fd is not None and self._fd_style() == "single_cue":
            self._draw_flight_director(p, w, h, fd)

        # Put the static overlay image on the view
        p.drawImage(self.rect(), self.overlay)

        if fd is not None and self._fd_style() == "cross_pointer":
            self._draw_flight_director(p, w, h, fd)

        # SVS UNAVAIL annunciation. The SVS is GL-required; if the GL
        # renderer failed to initialise or draw (e.g. SVS enabled on a
        # machine with no usable GPU/driver), it disables itself and we
        # annunciate rather than silently showing the sky/ground two-tone
        # as if terrain awareness were available. Resolve the renderer
        # clobber-safe (self.svs is often the YAML config DICT, on which
        # every getattr returns False — which would suppress this warning).
        # A LAT/LONG/TALT that is old, bad or failed removes the terrain too
        # (AER-4243, SVSALT1), so it gets the same annunciation.
        _svs = self._live_svs()
        # SVS HGT (SVSFLOOR1): the renderer lifted the camera more than the
        # silent band to keep it above the surface it draws, so the height
        # input disagrees with the terrain or runway data. The terrain stays
        # drawn; the tag says the picture's height is not the input's.
        # ``is True``: a stand-in renderer's unset attribute is not a tag.
        _svs_tag = None
        if _svs is not None and getattr(_svs, "enabled", False):
            if (getattr(_svs, "gl_failed", False)
                    or not self._svs_geometry_valid()):
                _svs_tag = "SVS UNAVAIL"
            elif getattr(_svs, "height_tag", False) is True:
                _svs_tag = "SVS HGT"
        if _svs_tag is not None:
            p.save()
            _af = QFont(self.font_family, -1, QFont.Weight.Bold)
            _af.setPixelSize(max(12, qRound(self.fontSize * 0.9)))
            p.setFont(_af)
            p.setPen(QPen(QColor(255, 176, 0)))
            p.drawText(QRectF(0, h * 0.18, w, h * 0.12),
                       Qt.AlignmentFlag.AlignCenter, _svs_tag)
            p.restore()
        if _svs_tag != "SVS UNAVAIL":   # no scene, so no traffic in it
            self._draw_traffic_label(p, w, h, _svs)

        pen = QPen(Qt.GlobalColor.white)
        pen.setWidth(qRound(self.fontSize * 0.025))
        p.setPen(pen)
        p.setBrush(QColor(Qt.GlobalColor.white))
        marks = QPen(Qt.GlobalColor.white)

        # Bank-cluster anchor (bank_position; 50 = the classic centre).
        p.translate(w / 2, self._bank_anchor_y(h))

        # Caution states are computed even when the bank cluster is drawn
        # transparent -- other logic (annunciations, tests) reads them.
        # Slip / Skid: amber past the excessive-sideslip threshold
        # (AC 25-11B App A A.2.6: caution). Excessive bank
        # (AC 25-11B App A A.2.5): amber scale + pointer past the
        # threshold, before stall buffet.
        # No excessive-slip caution from an ALAT that is old, bad or
        # failed: the turn coordinator already withholds it (tc
        # paintEvent), and the two ALAT indications must agree (IFLAG6).
        self._excessive_slip = (
            abs(self._latAccel) >= self.excessiveSlip
            and not (self._AIOld['ALAT'] or self._AIBad['ALAT']
                     or self._att_failed('ALAT')))
        self._excessive_bank = abs(self._rollAngle) > self.excessiveBankDeg

        # bankOpacity (0..1): the whole bank-angle cluster -- slip/skid
        # ball, bank scale + roll pointer, standard-rate diamonds -- fades
        # together, the same dial pitchOpacity gives the ladder. 0 skips
        # the drawing entirely (SVS-as-background mode).
        bank_op = max(0.0, min(1.0,
                               float(getattr(self, "bankOpacity", 1.0))))
        if bank_op > 0.0:
            if bank_op < 1.0:
                p.setOpacity(bank_op)
            p.setPen(QColor(Qt.GlobalColor.black))
            p.setBrush(QColor(255, 150, 0) if self._excessive_slip
                       else QColor(Qt.GlobalColor.white))
            p.drawEllipse(QPointF(self._latAccel * -m*12, -r + m*3),
                          m*0.8, m*0.8)

            _bank_col = (QColor(255, 150, 0) if self._excessive_bank
                         else QColor(Qt.GlobalColor.white))
            p.rotate(self._rollAngle * -1.0)
            # Add moving Bank Angle Markers
            marks.setColor(_bank_col)
            marks.setWidth(qRound(self.fontSize * 0.05))
            p.setPen(marks)
            p.setBrush(_bank_col)
            smallMarks = [10, 20, 45]
            largeMarks = [30, 60]
            shortLine = QLineF(0, -r, 0, -(r-m))
            longLine = QLineF(0, -(r+m), 0, -(r-m))
            for angle in smallMarks:
                p.rotate(angle)
                p.drawLine(shortLine)
                p.rotate(- 2 * angle)
                p.drawLine(shortLine)
                p.rotate(angle)
            for angle in largeMarks:
                p.rotate(angle)
                p.drawLine(longLine)
                p.rotate(- 2 * angle)
                p.drawLine(longLine)
                p.rotate(angle)
            triangle = QPolygonF([QPointF(m/2, -(r+m/2)),
                                 QPointF(-m/2, -(r+m/2)),
                                 QPointF(0, -(r - m/2))])
            p.drawPolygon(triangle)
            # Draw standard rate turn markers (non-essential -- de-cluttered
            # at an unusual attitude).
            if self.drawBankMarkers and not self._decluttered:
                a = self.standard_rate_bank_deg()
                diamond = QPolygonF([QPointF(0, -r),
                                    QPointF(-m*0.8, -(r+m*0.8)),
                                    QPointF(-0, -r - m*1.6),
                                    QPointF(m*0.8, -(r+m*0.8))])
                p.save()
                p.setBrush(Qt.GlobalColor.transparent)
                p.rotate(a)
                p.drawPolygon(diamond)
                p.rotate(-2 * a)
                p.drawPolygon(diamond)
                p.restore()
            # Target-bank bug (non-essential -- de-cluttered too).
            if self.bank_bug_target() > 0 and not self._decluttered:
                self._draw_bank_bug(p, r, m)
            if bank_op < 1.0:
                p.setOpacity(1.0)

        # FPM and the horizon heading scale are non-essential recovery clutter --
        # suppressed at an unusual attitude (de-clutter).
        if not self._decluttered:
            self._drawFPM(p, w, h)
            self._draw_horizon_heading(p, w, h)

        # Pitch-limit indicator (AC 25-11B App A A.2.4, AI-LIM-001). Stall
        # margin is recovery information, so it survives the de-clutter.
        margin = self._pitch_limit_margin_deg()
        self._pitch_limit_margin = margin
        self._show_pitch_limit = (margin is not None
                                  and margin <= self.pitchLimitShowMarginDeg)
        if self._show_pitch_limit:
            self._draw_pitch_limit(p, w, h, margin)

        # Target-bank bug edit readout / focus marks (hidden when decluttered).
        self._draw_bank_bug_edit(p)

        # Unusual-attitude recovery chevrons (AC 25-11B App A A.2.2). Past the
        # pitch thresholds, guide the recovery toward the nearest horizon. Drawn
        # last so they sit on top of the de-cluttered display.
        if self._show_recovery_chevrons:
            self._draw_recovery_chevrons(p, w, h)

    def _draw_bank_bug(self, p, r, m):
        """Target-bank bug + tolerance band on both sides of the bank scale.
        Called in the scale's own (rolled) frame, centred on the arc centre,
        so the band rotates with the scale and the fixed roll pointer reads
        against it."""
        t = self.bank_bug_target()
        tol = max(0.0, float(self.bankBugTolerance))
        col = self._bank_bug.color(QColor(self.bank_bug_color))
        p.save()
        # Band: a translucent arc over the short-tick ring (r-m .. r). The
        # fixed roll pointer's tip touches the ring, so on target it sits
        # inside the band: "pointer inside the band" is the whole read.
        band = QColor(col)
        band.setAlpha(140)
        bp = QPen(band)
        bp.setWidthF(m)
        bp.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(bp)
        p.setBrush(Qt.BrushStyle.NoBrush)
        rb = r - m * 0.5
        rect = QRectF(-rb, -rb, 2 * rb, 2 * rb)
        lo, hi = max(0.0, t - tol), t + tol
        for sign in (1, -1):
            # Qt arc angles: 0 = 3 o'clock, counter-clockwise; the scale's
            # 0 deg mark is straight up (90), +bank marks sit clockwise.
            start = 90.0 - hi if sign > 0 else 90.0 + lo
            p.drawArc(rect, qRound(start * 16), qRound((hi - lo) * 16))
        # Bug: a solid arrow outside the ring at +/-t, pointing in at the
        # target mark, clear of the long ticks and the standard-rate
        # diamonds (r .. r+1.6m).
        p.setPen(QPen(QColor(Qt.GlobalColor.black), max(1.0, m * 0.08)))
        p.setBrush(col)
        bug = QPolygonF([QPointF(-m * 0.7, -(r + m * 2.4)),
                         QPointF(m * 0.7, -(r + m * 2.4)),
                         QPointF(m * 0.7, -(r + m * 1.7)),
                         QPointF(0, -(r + m * 1.0)),
                         QPointF(-m * 0.7, -(r + m * 1.7))])
        for sign in (1, -1):
            p.save()
            p.rotate(sign * t)
            p.drawPolygon(bug)
            p.restore()
        p.restore()

    # --- target-bank bug: value, touch + knob edit (AER-5149) -------------

    def standard_rate_bank_deg(self):
        """Bank for a standard-rate (3 deg/s) turn at the current TAS, where
        the standard-rate diamonds sit: atan(TAS/364), capped at
        bankAngleMaximum (25 by default). The cap is the bank to fly, not a
        display limit: AIM 5-3-8 holds at 3 deg/s, 30 deg or 25 deg with a
        flight director, whichever needs least bank. Standard rate reaches
        25 deg at about 170 KTAS (AER-5149)."""
        a = math.degrees(math.atan(self._tas / 364.0))
        return min(a, self.bankAngleMaximum)

    def bank_bug_target(self):
        """The selected bank magnitude to draw, in degrees; 0 = no bug (off,
        or BANKBUG missing or failed)."""
        if not self._bank_bug.drawable():
            return 0.0
        try:
            return max(0.0, min(float(self._bank_bug.value), 90.0))
        except (TypeError, ValueError):
            return 0.0

    def bank_bug_cap(self):
        """The highest bug the knob sets: 60, or the excessive-bank caution
        if lower, rounded down to a whole step. A bug past the caution
        would ask the pilot to fly in it."""
        top = min(float(BANK_BUG_MAX_DEG), float(self.excessiveBankDeg))
        return BANK_BUG_STEP_DEG * math.floor(top / BANK_BUG_STEP_DEG)

    def bank_bug_step(self, steps):
        """Move the bug ``steps`` knob detents (5 deg each) from the value
        shown, snapped to the step, clamped to 0 (off) .. bank_bug_cap(),
        and send it to fix-gateway. Returns False with no BANKBUG key."""
        item = self._bank_bug.item
        if item is None:
            return False
        step = BANK_BUG_STEP_DEG
        base = step * round(self.bank_bug_target() / step)
        value = max(0.0, min(float(self.bank_bug_cap()),
                             base + step * int(steps)))
        item.bad = False
        item.fail = False
        item.value = float(value)
        # A local assignment alone never leaves pyEfis (pyEfis #294).
        item.output_value()
        self._frame_dirty = True
        self.viewport().update()
        return True

    def bank_bug_editable(self):
        """The bank scale is touch-editable: the ``touch_edit`` option is on
        (YAML may hand it over as a string) and BANKBUG exists."""
        on = self.touch_edit
        if isinstance(on, str):
            on = on.strip().lower() not in ("false", "0", "no", "off", "")
        return bool(on) and self._bank_bug.item is not None

    def _bank_scale_hit(self, pt):
        """Is viewport point ``pt`` on the bank scale? An annulus around the
        arc from inside the short ticks to past the bug arrows, over the
        upper half of the dial (the scale rolls, so it is not cut to the
        +/-60 marks). The slip ball and the aircraft symbol sit inside it."""
        if self._decluttered:
            return False
        r = float(self.bankAngleRadius)
        m = float(self.bankMarkSize)
        dx = pt.x() - self.width() / 2.0
        dy = pt.y() - self._bank_anchor_y(self.height())
        d = math.hypot(dx, dy)
        if not (r - 2.0 * m <= d <= r + 3.0 * m):
            return False
        return abs(math.degrees(math.atan2(dx, -dy))) <= 90.0

    def _encoder_controller(self):
        w = self.parent()
        while w is not None:
            ctl = getattr(w, "encoder_controller", None)
            if ctl is not None:
                return ctl
            w = w.parent()
        return None

    def mousePressEvent(self, event):
        if self.bank_bug_editable() and self._bank_scale_hit(event.position()):
            ctl = self._encoder_controller()
            if ctl is not None and ctl.touch_focus(self):
                event.accept()
                return
        super().mousePressEvent(event)

    def edit_focus_hit(self, global_pos):
        local = self.viewport().mapFromGlobal(global_pos.toPoint())
        return self._bank_scale_hit(QPointF(local))

    # The EncoderController protocol (pyEfis #308).
    def enc_selectable(self):
        return self.bank_bug_editable()

    def enc_highlight(self, onoff):
        self._bank_bug_focused = bool(onoff)
        self._frame_dirty = True
        self.viewport().update()

    def enc_select(self):
        if not self.bank_bug_editable():
            return False
        self._bank_bug_focused = True
        self._frame_dirty = True
        return True

    def enc_changed(self, steps):
        return self.bank_bug_step(steps)

    def enc_clicked(self):
        # Push ends the edit and keeps the value, as the timeout does.
        return False

    def _bank_bug_readout_rect(self):
        """The BANK readout box, in viewport px: centred under the slip
        ball, inside the arc. Drawn only while the bug has edit focus."""
        r = float(self.bankAngleRadius)
        m = float(self.bankMarkSize)
        bh = max(12.0, self.fontSize * 0.45)
        bw = bh * 4.2
        cy = self._bank_anchor_y(self.height()) - r + 4.2 * m + bh / 2.0
        return QRectF(self.width() / 2.0 - bw / 2.0, cy - bh / 2.0, bw, bh)

    def _draw_bank_bug_edit(self, p):
        """Edit focus: the BANK readout with the focus ring and icon; at
        rest (panel hint on) the dim icon alone, where the ring's would sit."""
        if not self.bank_bug_editable() or self._decluttered:
            return
        rect = self._bank_bug_readout_rect()
        p.save()
        p.resetTransform()
        if self._bank_bug_focused:
            helpers.draw_readout_panel(
                p, rect, helpers.READOUT_RADIUS_RATIO * rect.height(),
                QColor(self.bank_bug_color),
                pen_width=max(1.0, rect.height() * 0.06), fill_alpha=1.0)
            t = self.bank_bug_target()
            f = QFont(self.font_family, -1, QFont.Weight.Bold)
            f.setPixelSize(max(8, qRound(rect.height() * 0.7)))
            p.setFont(f)
            p.setPen(QColor(self.bank_bug_color))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter,
                       "BANK %d" % round(t) if t > 0 else "BANK OFF")
        edit_focus.draw_edit_marks(p, rect, focused=self._bank_bug_focused,
                                   bounds=QRectF(self.rect()))
        p.restore()

    # We don't want this responding to keystrokes
    def keyPressEvent(self, event):
        pass

    # Don't want it acting with the mouse scroll wheel either
    def wheelEvent(self, event):
        pass

    def showEvent(self, event):
        self.redraw()

    def hideEvent(self, event):
        # A hidden AI's frame clock stops releasing the window's flushes:
        # let a held one go now rather than after the pacer's timeout.
        pacer = flush_pacer.for_widget(self)
        if pacer is not None:
            pacer.release()
        super().hideEvent(event)

    def setRollAngle(self, angle):
        if self._att_nonfinite("ROLL", angle):
            return
        if angle != self._rollAngle and not self.getAIFail():
            self._rollAngle = common.bounds(-180, 180, angle)
            self._frame_dirty = True

    def getRollAngle(self):
        return self._rollAngle

    rollAngle = property(getRollAngle, setRollAngle)

    def setLateralAcceleration(self, value):
        if self._att_nonfinite("ALAT", value):
            return
        if value != self._latAccel:
            self._latAccel = common.bounds(-0.3, 0.3, value)
            self._frame_dirty = True

    def setTrueAirspeed(self, value):
        if self._att_nonfinite("TAS", value):
            return
        if value != self._tas:
            self._tas = value
            self._frame_dirty = True

    def getPitchAngle(self):
        return self._pitchAngle

    def setPitchAngle(self, angle):
        # P4 decoupling (#127): store only; the 30 Hz _frame_tick ->
        # redraw applies the pitch-item visibility on the next frame,
        # like the sibling slots. Calling setPitchItems here walked the
        # whole ladder again on every FIX attitude burst on top of the
        # frame clock's own pass.
        if self._att_nonfinite("PITCH", angle):
            return
        if angle != self._pitchAngle and not self.getAIFail():
            self._pitchAngle = common.bounds(-90, 90, angle)
            self._frame_dirty = True

    pitchAngle = property(getPitchAngle, setPitchAngle)

    def getPitchAngle(self):
        return self._pitchAngle

    def getAIFail(self):
        return (True in self._AIFail.values()
                or bool(self._nonfinite & self._ATTITUDE_KEYS))

    def getAIRemoved(self):
        """True while the attitude is removed: the fail scene, red XXX over
        grey. A failed key, and an old one, as the tapes remove an old value:
        a source that stopped leaves the attitude frozen at its last value
        (IFLAG7, AI-FAIL-001). Bad keeps the attitude on a grey sky and
        ground."""
        return self.getAIFail() or self.getAIOld()

    #: The inputs whose failure fails the whole attitude picture.
    _ATTITUDE_KEYS = frozenset(("PITCH", "ROLL", "ALAT", "TAS"))

    def _finite(self, key, value, default=None):
        """``value``, or ``default`` with ``key`` marked as holding NaN or
        inf (NANDISP1). A finite value clears the mark."""
        if non_finite(value):
            self._nonfinite.add(key)
            return default
        self._nonfinite.discard(key)
        return value

    def _att_failed(self, key):
        return self._AIFail[key] or key in self._nonfinite

    def _fpm_failed(self, key):
        return self._fpm_fail[key] or key in self._nonfinite

    def _att_nonfinite(self, key, value):
        """For an attitude value slot: mark ``key``, and show or clear the
        fail scene when the whole picture's fail state changes. True when
        the value is non-finite, so the slot stores nothing."""
        before = self.getAIRemoved()
        self._finite(key, value)
        if self.getAIRemoved() != before:
            self._apply_ai_fail()
        return key in self._nonfinite

    def setAIFailRoll(self, fail):
        self.setFail(fail,'ROLL')

    def setAIFailPitch(self, fail):
        self.setFail(fail,'PITCH')

    def setAIFailLAcc(self, fail):
        self.setFail(fail,'ALAT')

    def setAIFailTAS(self, fail):
        self.setFail(fail,'TAS')

    def setFail(self, fail,item=None):
        if fail != self._AIFail[item]:
            self._AIFail[item] = fail
            self._apply_ai_fail()

    def _apply_ai_fail(self):
        """Show the fail scene while getAIRemoved(), else the live scene."""
        if hasattr(self, 'fail_scene'):
            if self.getAIRemoved():
                self.resetTransform()
                self.setScene (self.fail_scene)
            else:
                self.setScene (self.scene)
                # Initially set to grey
                # we may have old data while recovering
                if hasattr(self, 'sky_rect'):
                    if self.getAIOld() or self.getAIBad():
                        self.sky_rect.setBrush (self.gray_sky)
                    else:
                        self.sky_rect.setBrush (self.gblue_brush)
                    self._update_land_brush()   # land: grey/sky/brown
                self.redraw()

    def getAIOld(self):
        return True in self._AIOld.values()

    def setAIOldRoll(self, old):
        self.setOld(old,'ROLL')

    def setAIOldPitch(self, old):
        self.setOld(old,'PITCH')

    def setAIOldLAcc(self, old):
        self.setOld(old,'ALAT')

    def setAIOldTAS(self, old):
        self.setOld(old,'TAS')

    def setOld(self, old, item=None):
        log.debug("Set AI Old")
        if old != self._AIOld[item]:
            before = self.getAIRemoved()
            self._AIOld[item] = old
            if self.getAIRemoved() != before:
                # Old removes the attitude as fail does (IFLAG7).
                self._apply_ai_fail()
            elif hasattr(self, 'sky_rect'):
                # Old and bad grey the sky together, as the land brush
                # does: clearing old while a key is still bad must not
                # turn the sky blue again (IFLAG6).
                if self.getAIOld() or self.getAIBad():
                    self.sky_rect.setBrush (self.gray_sky)
                    #self.old_text.show()
                else:
                    self.sky_rect.setBrush (self.gblue_brush)
                    #self.old_text.hide()
                self._update_land_brush()
                self.redraw()

    def getAIBad(self):
        return True in self._AIBad.values()

    def setAIBadRoll(self, bad):
        self.setBad(bad,'ROLL')

    def setAIBadPitch(self, bad):
        self.setBad(bad,'PITCH')

    def setAIBadLAcc(self, bad):
        self.setBad(bad,'ALAT')

    def setAIBadTAS(self, bad):
        self.setBad(bad,'TAS')

    def setBad(self, bad, item=None):
        log.debug("Set AI Bad")
        if bad != self._AIBad[item]:
            self._AIBad[item] = bad
            if hasattr(self, 'sky_rect'):
                # As setOld: clearing bad while a key is still old keeps
                # the sky grey (IFLAG6).
                if self.getAIOld() or self.getAIBad():
                    self.sky_rect.setBrush (self.gray_sky)
                    #self.bad_text.show()
                else:
                    self.sky_rect.setBrush (self.gblue_brush)
                    #self.bad_text.hide()
                self._update_land_brush()
                self.redraw()




class FDTarget(QGraphicsView):
    def __init__(self, center, pixelsPerDeg, parent=None):
        super(FDTarget, self).__init__(parent)
        self.setStyleSheet("background-color: rgba(0, 0, 0, 0%); border: 0px")
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.aicenter = center
        self.pixelsPerDeg = pixelsPerDeg

    def resizeEvent(self, event):
        self.w = self.width()
        self.h = self.height()
        polyheight = 8
        self.poly_points = [(-self.w/2,-polyheight/2)
                           ,( self.w/2,-polyheight/2)
                           ,( self.w/2, polyheight/2)
                           ,(-self.w/2, polyheight/2)]

        self.scene = QGraphicsScene(0, 0, self.w*2, self.w*2)
        pen = QPen(QColor(Qt.GlobalColor.black))
        brush = QBrush (QColor (Qt.GlobalColor.magenta))
        ps = [QPointF (x,y) for x,y in self.poly_points]
        fdpoly = QPolygonF (ps)
        self.poly = self.scene.addPolygon (fdpoly, pen, brush)
        self.poly.setX(self.w)
        self.poly.setY(self.w)

        self.setScene(self.scene)
        self.aicenter.setX (self.aicenter.x()-self.w/2)
        self.aicenter.setY (self.aicenter.y()-self.h/2)
        self.centerOn (self.w, self.w)

    def update(self, fdpitch, fdroll):
        self.move (qRound(self.aicenter.x()), qRound(self.aicenter.y() - fdpitch * self.pixelsPerDeg))
        roll = fdroll * math.pi / 180
        sinroll = math.sin(roll)
        cosroll = math.cos(roll)
        ps = [QPointF (cosroll*x - sinroll*y, sinroll*x + cosroll*y) for x,y in self.poly_points]
        fdpoly = QPolygonF (ps)
        self.poly.setPolygon (fdpoly)
