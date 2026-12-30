#  SPDX-License-Identifier: GPL-2.0-or-later
#  Moving map instrument -- Phase A skeleton (docs/moving_map_spec.md).
#  Top-down view: MapTransform owns ALL world->screen math, layers from
#  the provider registry paint in z order, ownship rides a configurable
#  screen anchor. Plain QWidget/QPainter: renders offscreen, no GL.

import itertools
import math
import re
import time

from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QImage, QPainter,
                         QPainterPath, QPainterPathStroker, QPen,
                         QPolygonF, QRegion)
from PyQt6.QtWidgets import QPinchGesture, QWidget

import pyavtools.fix as fix

from pyefis import display_metrics
from pyefis.common import non_finite
from pyefis.common.heading import heading_text
from pyefis import hmi
from pyefis import kiosk
from pyefis.flightplan import fixbridge as fp_fixbridge
from pyefis.flightplan import geo as fp_geo
from pyefis.flightplan import refusal as fp_refusal
from pyefis.flightplan import model as fp_model
from pyefis.flightplan.waypoints import Waypoint
from pyefis.instruments.ai.camera import M_PER_DEG_LAT
from pyefis.instruments import edit_focus
from pyefis.instruments.ai import terrain_shading
from pyefis.instruments.map import layers as map_layers
from pyefis.instruments.map import nd as map_nd
from pyefis.instruments.map.perf import MapPerfStats
from pyefis.instruments.live_binding import LiveBind, LiveBindingMixin

NM_M = 1852.0

#: desktop-parity drag: degrees of map rotation per pixel of a modifier-drag.
_ROTATE_DEG_PER_PX = 0.5
#: a press/release with less than this much travel is a tap (-> select,
#: FP10), not a drag.
_TAP_PX = 4.0
#: gesture-settle debounce (MP1): render is deferred until this long after
#: the last gesture/wheel/drag event, so a continuous pinch/wheel/drag
#: coalesces into one worker render instead of one per event.
_SETTLE_MS = 150
#: FP10 (billmallard/pyEfis#186): a tap selects a painted object whose symbol
#: centre is within this many px (inclusive) -- touch-sized, ~3 mm on the
#: bench panels.
HIT_TOL_PX = 12.0
#: ident and type of a bare map point sent direct-to or inserted (guide 3-46).
MAPWPT_ID = "MAPWPT"

# ADF3 (CAP-216): the map's TUNE ADF writes the tapped NDB's frequency to the
# ADF key of roadmap 9.1's ADF block (kHz, 190.0-1799.5, 0.5 kHz steps).
ADF_FREQ_KEY = "ADF1FREQ"
ADF_KHZ_MIN = 190.0
ADF_KHZ_MAX = 1799.5
ADF_KHZ_STEP = 0.5


def adf_khz(freq):
    """A navaid's frequency (the pack's text, e.g. ``"209"``) as an ADF
    tuning in kHz, or None when it is missing, not a number, outside
    190.0-1799.5 kHz, or not on a 0.5 kHz step. Nothing is rounded: a
    frequency the ADF cannot tune exactly is not offered."""
    try:
        khz = float(str(freq).strip())
    except (TypeError, ValueError):
        return None
    if not (ADF_KHZ_MIN <= khz <= ADF_KHZ_MAX):
        return None
    if abs(khz / ADF_KHZ_STEP - round(khz / ADF_KHZ_STEP)) > 1e-6:
        return None
    return khz
#: MAPTRK1 (billmallard/pyEfis#700): below this GPS ground speed the track
#: is noise (a parked aircraft read 97, 85, 276, 239 deg in four seconds at
#: 0.005 kt), so the map, the TRK box and the ownship hold the last track
#: from above it. Garmin GTN 725/750 Pilot's Guide 190-01007-03 Rev. Q,
#: p. 9-2: track up "will 'latch' to the last valid track prior to the
#: groundspeed going below 5 kts" and reorients above 5 kts.
_TRACK_LATCH_GS_KT = 5.0
#: stacked-object chooser shows at most this many rows.
_CHOOSER_MAX = 6
#: how long a banner result ("DIRECT TO RZS", a rejection) stays on screen.
_TOAST_MS = 3000
#: zoom rail (billmallard/pyEfis#205): width of its touch column and height
#: of each +/- cap. CAP-1107: ~3% touch error at 20 mm under vibration
#: against 47% at 5 mm. The drawn line and thumb stay slim inside it.
ZOOM_RAIL_TOUCH_MM = 20.0
#: the rail's detent track, as a fraction of the map height (#205: 35-40%).
_ZOOM_RAIL_TRACK_FRAC = 0.38
#: nothing of the rail reaches below this fraction of the map height, so it
#: never runs into the pointer banner at the bottom.
_ZOOM_RAIL_BOTTOM_FRAC = 0.75


def _wrap180(deg):
    """Normalise degrees to the half-open range (-180, 180]."""
    d = (float(deg) + 180.0) % 360.0 - 180.0
    return 180.0 if d == -180.0 else d


def _leg_distance_nm(a, b, lat, lon):
    """Distance from ``(lat, lon)`` to the great-circle leg a->b, clamped to
    the leg's ends: off either end it is the distance to that end.
    ``along_track_distance_nm`` is unsigned (an acos), so "behind the start"
    is tested separately: the point bears more than 90 deg off the leg."""
    to_a = fp_geo.distance_nm(lat, lon, a.lat, a.lon)
    leg = fp_geo.distance_nm(a.lat, a.lon, b.lat, b.lon)
    if leg <= 0.0 or to_a <= 0.0:
        return to_a
    off = math.radians(fp_geo.initial_bearing(a.lat, a.lon, lat, lon)
                       - fp_geo.initial_bearing(a.lat, a.lon, b.lat, b.lon))
    if math.cos(off) <= 0.0:
        return to_a
    try:
        atd = fp_geo.along_track_distance_nm(lat, lon, a.lat, a.lon, b.lat, b.lon)
    except ValueError:      # acos a hair past 1.0: the point is on the leg line
        atd = to_a
    if atd >= leg:
        return fp_geo.distance_nm(lat, lon, b.lat, b.lon)
    return abs(fp_geo.cross_track_nm(lat, lon, a.lat, a.lon, b.lat, b.lon))


def insert_index(waypoints, lat, lon):
    """FP10 banner Insert: the flat index to ``insert_before`` so the new
    waypoint splits the plan leg nearest ``(lat, lon)``, or None to append
    (a plan with no leg yet: empty, or one waypoint). Ties go to the earlier
    leg. A point beyond the last waypoint is nearest the last leg's end, so
    it lands before the destination, not after it -- extending the plan is
    the FPL page's Add Waypoint."""
    if len(waypoints) < 2:
        return None
    best_k, best_d = None, None
    for k in range(1, len(waypoints)):
        d = _leg_distance_nm(waypoints[k - 1], waypoints[k], lat, lon)
        if best_d is None or d < best_d:
            best_k, best_d = k, d
    return best_k


class MapTransform:
    """World (lat/lon) -> screen (px). Local azimuthal-equidistant about
    the ownship position; rotation = track when track_up. The ONE owner
    of projection math -- layers never do their own (spec section 3)."""

    def __init__(self, lat, lon, range_nm, rot_deg, w, h, anchor_frac,
                 font_family="DejaVu Sans Condensed", palette=None,
                 range_px=None):
        self.lat0, self.lon0 = lat, lon
        # G12: the map_style palette every layer paints with.
        self.palette = (palette if palette is not None
                        else map_layers.STANDARD_PALETTE)
        self.range_nm = range_nm
        self.rot = math.radians(rot_deg)
        self.w, self.h = w, h
        self.cx = w / 2.0
        self.cy = h * (1.0 - anchor_frac)   # ownship anchor (% up from bottom)
        self.font_family = font_family
        # range_nm spans range_px screen px from the ownship anchor: the
        # top edge by default, the compass arc in ND EXPANDED (G11a).
        self.range_px = self.cy if range_px is None else float(range_px)
        # Height a window image centred on the view centre must cover as if
        # that centre were mid-panel: twice the farther of the top and
        # bottom edges. Equal to h at the default 50% anchor; taller for a
        # low anchor (ND EXPANDED), whose far top corners a window sized
        # from hypot(w, h) would leave bare.
        self.cover_h = 2.0 * max(self.cy, h - self.cy)
        self._px_per_m = max(1.0, self.range_px) / max(1.0, range_nm * NM_M)
        self._coslat = math.cos(math.radians(lat))
        # MP1: True while a gesture is live or its settle timer is running
        # (MovingMap.defer_render). Layers skip _request/collect while set
        # and keep blitting the last image scaled -- the settle debounce
        # that stops a pinch from churning the worker on every event.
        self.defer_render = False
        # G59: ident -> [(screen pos, free y below, labelled)] for each place
        # a database layer drew this frame (layers.mark_drawn/find_drawn).
        # One transform per paint, so it starts empty every frame.
        self.drawn_points = {}
        # WXD6: [(ident, upper-right anchor, symbol radius)] for each airport
        # the airports layer drew this frame (layers.mark_airport).
        self.drawn_airports = []
        # GLIDE5: the reachable idents the glide layer published this frame,
        # which the airports layer (one z above it) marks.
        self.glide_airports = frozenset()
        # WXD6: the top of the lowest bottom-right legend drawn so far this
        # frame (the radar's), so the next one stacks above it. paintEvent
        # resets it before the overlays.
        self.legend_floor = None
        # G11c: screen rects an overlay draws over (ND EXPANDED's TRK box).
        # A label that would land in one is not drawn. Empty off the ND.
        self.label_keep_out = ()

    def nm_to_px(self, nm):
        return nm * NM_M * self._px_per_m

    def to_screen(self, lat, lon):
        de = (lon - self.lon0) * M_PER_DEG_LAT * self._coslat
        dn = (lat - self.lat0) * M_PER_DEG_LAT
        if self.rot:
            c, s = math.cos(self.rot), math.sin(self.rot)
            de, dn = de * c - dn * s, de * s + dn * c
        return QPointF(self.cx + de * self._px_per_m,
                       self.cy - dn * self._px_per_m)

    def to_screen_xy(self, lat, lon):
        """:meth:`to_screen` over numpy arrays: ``(x, y)`` arrays, the same
        arithmetic in the same order, so each point lands on the same float
        as the scalar call (MAPPAINT1: one projection per layer per frame,
        not one Python call per feature)."""
        de = (lon - self.lon0) * M_PER_DEG_LAT * self._coslat
        dn = (lat - self.lat0) * M_PER_DEG_LAT
        if self.rot:
            c, s = math.cos(self.rot), math.sin(self.rot)
            de, dn = de * c - dn * s, de * s + dn * c
        return self.cx + de * self._px_per_m, self.cy - dn * self._px_per_m

    def to_world(self, x, y):
        """Inverse of :meth:`to_screen`: screen px -> ``(lat, lon)`` (FP10
        map pointer)."""
        de = (x - self.cx) / self._px_per_m
        dn = (self.cy - y) / self._px_per_m
        if self.rot:
            c, s = math.cos(self.rot), math.sin(self.rot)
            de, dn = de * c + dn * s, -de * s + dn * c
        return (self.lat0 + dn / M_PER_DEG_LAT,
                self.lon0 + de / (M_PER_DEG_LAT * self._coslat))


class MovingMap(LiveBindingMixin, QWidget):
    #: FP10: an FPLCMD rejection reason, queued from the FIX thread to the GUI.
    _ack_toast = pyqtSignal(str)

    def __init__(self, parent=None, font_family="DejaVu Sans Condensed"):
        super(MovingMap, self).__init__(parent)
        self.setStyleSheet("background: transparent; border: 0px")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        # Touch input: pinch to zoom the range (two-finger drag to pan is Phase
        # 2). A single PinchGesture reports both scaleFactor and centerPoint, so
        # one handler covers both. Grab it unconditionally; the handler honours
        # the touch_gestures option (set later by the screenbuilder).
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, True)
        self.grabGesture(Qt.GestureType.PinchGesture)
        self.font_family = font_family
        # Options (screenbuilder setattrs; defaults per the spec):
        self._range_nm = 10.0
        self.range_ladder = "2,5,10,20,40,80,160"
        self.orientation = "track_up"          # or "north_up"
        self.touch_gestures = True             # pinch-zoom / two-finger pan+rotate
        self.gesture_timeout = 30.0            # s before a pan/rotate re-locks
        # Pinch dead-band (#202/AER-1216): a zoom-only pinch must not also pan
        # or rotate the view. Rotation/pan each engage only after the
        # gesture's CUMULATIVE motion since it started crosses one of these
        # thresholds; below both, the pinch is zoom-only. Proposed defaults,
        # not measured -- judged on the glass per the bench process, same as
        # MP10c's 20 NM.
        self.pinch_rotate_threshold_deg = 15.0
        self.pinch_pan_threshold_px = 20.0
        self.ownship_position = 50             # percent up from bottom
        self.symbol_color = "yellow"
        # G12 (#135): "standard" (terrain map) or "nav_only" -- terrain
        # relief off whatever layer_terrain says, nav layers repainted for
        # a plain black background, water drawn flat under layer_water.
        # CHARTSTYLE1: "vfr" is the standard map with the VFR chart on;
        # a map with no chart to draw takes standard instead.
        self.map_style = "standard"
        # MAPCTL2: map_style_key names a FIX key (MAPSTYLE) holding the
        # style's index in map_layers.MAP_STYLES; a write restyles the map
        # on the next frame (_sync_style), with no screen reload.
        self.map_style_key = ""
        self._style_applied = None             # the style the layers hold
        self._plain_style = "standard"         # the chart row's way back
        self.layer_water = True                # nav_only only (see above)
        self.layer_range_rings = True
        # Range-ring options (G13, #136); defaults = the original half/full
        # white rings. Read once by RangeRingsLayer.configure().
        self.range_ring_fractions = "0.5,1"    # comma list of range fractions
        self.range_ring_labels = True
        self.range_ring_label_angle = 0        # screen clock deg, 0 = top
        self.range_ring_color = "#ffffff"
        self.range_ring_opacity = 55           # percent
        self.range_ring_width = 0              # px, 0 = auto (scales with width)
        self.range_ring_label_size = 0         # px, 0 = auto (scales with width)
        self.layer_terrain = True
        self.tile_path = ""                    # GLO-30/SRTM HGT tree
        self.terrain_mode = "relief"           # or "caution"
        # Caution mode paints the SVS hazard bands over the relief
        # (SVSSHADE2): the same thresholds, palette and airport collapse,
        # defaults from pyefis.instruments.ai.terrain_shading.
        self.terrain_palette = terrain_shading.DEFAULT_PALETTE
        self.clearance_green_ft = terrain_shading.CLEARANCE_GREEN_FT
        self.clearance_yellow_ft = terrain_shading.CLEARANCE_YELLOW_FT
        self.airport_proximity_nm = terrain_shading.AIRPORT_PROXIMITY_NM
        self.airport_gate_agl_ft = terrain_shading.AIRPORT_GATE_AGL_FT
        self.water_db_path = ""                # water.sqlite (#91)
        self.water_max_vertices = 512          # per-polygon raster cap
        # MP5 (#98): numpy even-odd scanline fill is the default; "qt"
        # keeps the legacy QPointF/QPolygonF/drawPath path for one
        # release of A/B (brief map_gesture_perf_plan.md section 4).
        self.water_raster = "numpy"            # or "qt"
        # MP10c (#98): above this NOMINAL range the crisp WaterDB polygon
        # overlay is skipped in favour of the terrain pack's own .wmask
        # channel (one gather, already folded into the sampled elevation's
        # water flag) -- when the pack has no mask at the chosen level,
        # polygons still draw regardless of range (reader fallback). 20 NM
        # is a proposal from the brief's measurements, Bill-approved
        # 2026-09-06; if it reads coarse on the touchscreen the A/B is a
        # step of this item, not a reopened decision.
        self.water_polygon_max_nm = 20.0
        # FAA VFR raster charts (SECT7, CAP-206): off unless a screen turns
        # it on. charts_path is the installed charts pack (map/chart_tiles.py
        # lists the forms it takes).
        self.layer_charts = False
        self.charts_path = ""
        self.charts_max_nm = 40.0
        self.charts_cache_mb = 32.0
        self.layer_roads = True
        self.highway_db_path = ""              # highways.sqlite (SVS pack)
        self.road_color = "#c0c0c0"
        self.road_casing_color = "#5a5a5a"     # RD2 close-in road outline
        self.layer_rivers = True
        self.river_db_path = ""                # rivers.sqlite (highways schema, #92)
        self.river_color = "#4a6d8c"
        self.layer_airports = True
        self.nasr_db_path = ""                 # NASR airports.sqlite
        self.airport_provider_dir = ""         # provider airport packs (BRF11)
        self.layer_airspace = True             # AIRSP4 (CAP-204)
        self.airspace_db_path = ""             # airspace pack (AIRSP4)
        self.layer_navaids = True
        self.layer_fixes = False
        self.layer_airways = False
        self.navaid_db_path = ""               # navaids.sqlite (Phase D)
        self.procedures_db_path = ""           # CIFP airways (BRF26)
        self.layer_flight_plan = True          # route/active-leg/direct-to (FP6)
        # Range gates (DCLTR5, CAP-217): each layer reads its own in
        # configure(); the defaults are the constants they replaced.
        self.airports_ident_max_nm = 40.0
        self.airports_max_nm = 80.0
        self.airports_far_max_nm = 250.0       # DCLTR7 far band
        self.airports_far_min_rwy_ft = 5000.0
        self.airspace_max_nm = 160.0
        self.airspace_d_max_nm = 80.0
        self.airspace_label_max_nm = 40.0
        self.navaids_max_nm = 160.0
        self.navaids_freq_max_nm = 40.0
        self.fixes_max_nm = 20.0
        self.airways_max_nm = 160.0
        self.airways_label_max_nm = 80.0
        self.flight_plan_ident_max_nm = 80.0
        self.flight_plan_max_nm = 160.0
        self.roads_max_nm = 80.0
        self.rivers_max_nm = 60.0
        self.layer_traffic = True              # ADS-B TFC block (P3b, #53)
        # The engine-out glide ring (GLIDE5, CAP-505): off unless a screen,
        # the layer panel or MAPGLIDE turns it on (MAPGLIDE's initial).
        self.layer_glide = False
        # FIS-B NEXRAD radar (WXD4, #656): off unless a screen turns it on;
        # nexrad_control puts the pilot's RADAR toggle on the map.
        self.layer_nexrad = False
        self.nexrad_control = False
        self.nexrad_refresh_s = 15.0
        # METAR flight category on the airports (WXD6, #657): off unless a
        # screen turns it on, like the radar.
        self.layer_flight_category = False
        self.flight_category_refresh_s = 30.0
        # MAPCTL2: nexrad_key (MAPRADAR) and flight_category_key (MAPMETAR)
        # carry those two layers on the bus, as layer_keys does the
        # pilot-toggle layers; the RADAR key on the map writes MAPRADAR.
        self.nexrad_key = ""
        self.flight_category_key = ""
        # Control-binding keys (control_bindings.md): when an <x>_key option
        # names a FIX key, a control (button/knob) drives that setting at
        # runtime. Empty = the setting stays a static config option.
        self.range_key = ""
        self.orientation_key = ""
        # ND mode (G11a/G11b, #134): "off", "expanded" or "ctr" (map/nd.py).
        # Bound to a FIX key by nd_mode_key, the orientation_key precedent.
        self.nd_mode = "off"
        self.nd_mode_key = ""
        self._nd_read = map_nd.Reader()
        # Declutter (DCLTR1, CAP-217): 0 = the map as configured, 1-4 hide
        # each layer whose declutter_level is at or below it. Bound to a FIX
        # key by declutter_key, the nd_mode_key precedent. declutter_levels
        # ("roads:2,fixes:1" or a YAML mapping) moves a layer in the table.
        self._declutter = 0
        self.declutter_key = ""
        self._declutter_levels = ""            # the option, as set
        self._declutter_table = {}             # parsed: layer id -> level
        # Layer toggles (DCLTR4, CAP-217): layer_keys names a key prefix, so
        # each pilot-toggle layer binds <prefix><ID> (MAP -> MAPROADS) and a
        # restored or shared state drives it; empty keeps each layer_<id>
        # option map-local. layer_panel puts the LAYERS key on the map, which
        # opens a panel of one-tap toggles. Off by default: existing screens
        # are unchanged.
        self.layer_keys = ""
        self.layer_panel = False
        self._layer_panel_open = False
        # One-finger zoom rail (#205): a vertical detent control under the
        # status chip. Off by default so existing screens are unchanged.
        self.zoom_rail = False
        self.zoom_rail_side = "left"           # or "right"
        # The knob (TESS2, AER-6622): the ``focus`` action for the range key
        # gives the map the knob; a touch on the map still pans, so the map
        # is never focused by touch. touch_edit enrols it with the screen's
        # EncoderController (and so with the focus action).
        self.touch_edit = True
        self._knob_focus = False
        self._range_text_rect = None           # the chip's "10 NM", as drawn
        self._layers = []
        self._layers_built = False

        # --- decoupled view state (#99 pan / #111 rotate) --------------------
        # Manual view-centre offset from ownship (east/north metres) and a
        # manual rotation offset (degrees); all zero = locked to ownship. One
        # shared single-shot timer re-locks the view gesture_timeout seconds
        # after the last pan/rotate touch (full re-lock, decision C).
        self._pan_e = 0.0
        self._pan_n = 0.0
        self._rot_offset = 0.0
        self._drag_last = None          # desktop drag anchor (QPointF)
        self._drag_total = 0.0          # cumulative drag px (tap vs drag)
        # Which part of the zoom rail owns the current press: None, "plus",
        # "minus" or "track" (#205). Set when a press lands inside the
        # rail, cleared on release; while set, no pan, tap or recenter runs.
        self._rail_active = None
        self._revert_timer = QTimer(self)
        self._revert_timer.setSingleShot(True)
        self._revert_timer.timeout.connect(self.recenter)

        # --- gesture-phase gating + settle debounce (MP1) --------------------
        # A continuous pinch/wheel/drag turns every input event into a new
        # render key; the worker never gets to publish before the key moves
        # on again (brief map_gesture_perf_plan.md section 2, R2). While
        # _gesture_active or the settle timer is running, defer_render is
        # True and every layer skips _request/collect, blitting the stale
        # scaled image instead; the timer firing repaints once, after the
        # gesture settles, so exactly one render lands.
        self._gesture_active = False

        # --- pinch dead-band state (#202/AER-1216) ---------------------------
        # True from a PinchGesture's Started state through Finished/Canceled;
        # used both to gate the rotate/pan dead-band below and to suppress a
        # synthesized mouse drag arriving from the same two-finger touch (a
        # drag racing the pinch's own pan_by would double it -- unverified on
        # real hardware, see #202). accum_* track cumulative gesture motion
        # since the last reset (see _reset_pinch_deadband); *_engaged latches
        # True for the rest of the gesture once its threshold is crossed, so
        # a component that has engaged never re-arms mid-pinch.
        self._pinch_active = False
        self._pinch_rot_accum_deg = 0.0
        self._pinch_rot_engaged = False
        self._pinch_pan_accum_dx = 0.0
        self._pinch_pan_accum_dy = 0.0
        self._pinch_pan_engaged = False
        # range_nm as of this pinch's Started event (AER-1216 follow-up):
        # zoom is re-derived from this fixed baseline and Qt's cumulative
        # totalScaleFactor() on every event, rather than compounded onto
        # the already-zoomed range_nm via the per-event scaleFactor() delta
        # -- see _pinch_zoom for the (once-confused) distinction.
        self._pinch_zoom_baseline_nm = None

        self._settle_timer = QTimer(self)
        self._settle_timer.setSingleShot(True)
        self._settle_timer.timeout.connect(self.update)
        self._ack_toast.connect(self.show_toast)

        self._lat = self._lon = 0.0
        # _track is TRACKM (magnetic): what the TRK box and the rose read.
        # _track_true is TRACK, what the map turns by, since the layers project
        # true lat/lon about true north (P3g). None on a gateway without TRACK:
        # the map then turns by TRACKM, as it did before.
        self._track = 0.0
        self._track_true = None
        # _gs is GS: below _TRACK_LATCH_GS_KT the two tracks stop following
        # their keys and hold the last value from above it (MAPTRK1). None,
        # or a GS that is old, bad or failed, gates nothing: the tracks
        # follow their keys, as before GS was read.
        self._gs = None
        # _alt_ft is TALT, the GPS/EKF MSL height, never ALT: caution mode
        # measures terrain clearance from it, and ALT is indicated altitude,
        # so 1 inHg of baro error moves every band about 900 ft (MAPALT1,
        # the SVSALT1 ruling). A TALT that is missing, old, bad or failed
        # makes caution mode unavailable: plain relief, annunciated.
        self._alt_ft = 0.0
        # Per-key quality of LAT, LONG, TRACKM, TALT and TRACK. _stale(key) is
        # any of the three (INS5, AER-6588); a key the gateway does not define
        # reads stale through _old, except TRACK, which is optional.
        self._old = {}
        self._bad = {}
        self._fail = {}
        # Keys holding NaN or inf (NANDISP1): stale by _stale(), the value
        # never stored, cleared by the key's next finite value.
        self._nonfinite = set()

        # --- map pointer + banner (FP10, billmallard/pyEfis#186) -------------
        # _pointer is None, or {"lat", "lon", "objects": [Waypoint],
        # "target": Waypoint | None, "choosing": bool, "elev_ft"}: target None
        # is a bare map point (MAPWPT). _ui_targets are this frame's banner /
        # chooser / CTR-chip tap rects, recorded during paint (the
        # flight_plan instrument's per-frame tap-target pattern).
        self._pointer = None
        self._ui_targets = []
        self._fp_bridge = None
        self._toast = ""
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._clear_toast)
        # Frame clock (#89, mirrors the AI's P4 pattern): inputs only
        # store values; the clock repaints at a bounded rate and only
        # when the pose moved enough to change pixels. X-Plane/GPS can
        # deliver LAT/LONG/TRACKM/ALT at tens of Hz each -- routing
        # every update through QWidget.update() repainted the whole
        # map (rotated terrain blit included) at the data rate.
        self._frame_rate = 10.0
        # MP3: gesture-driven view changes (zoom_by/pan_by/rotate_by) also
        # route through this clock instead of calling update() per event --
        # a touch panel or a fast pinch can deliver 60-120 events/s, and the
        # gesture callers just flip this flag; the tick below repaints it at
        # most once per clock period. The clock itself runs faster
        # (gesture_frame_rate) while a gesture is live so panning/rotating
        # still feels responsive.
        self._gesture_frame_rate = 30.0
        self._frame_dirty = False
        self._frame_last_pose = None
        self._frame_last_overlay = None
        # MAPPAINT1: the layers are drawn into _layer_img and blitted; a
        # repaint that changes only what is drawn over them (the ND overlay,
        # the TRK box) reuses that image. _layer_gen counts every repaint
        # request that may change what a layer draws -- each update() call
        # (toggles, gestures, flag changes) -- and is part of the image's
        # key, so only the frame clock's overlay-only request can reuse it.
        # _frame_seq is the same for request_frame (layer workers
        # publishing, bus-fed layers): it may come from any thread, so it is
        # its own counter, stepped by an atomic next(), and a paint that is
        # not the clock's (a grab of a hidden map) still sees new data.
        self._layer_gen = 0
        self._frame_counter = itertools.count(1)
        self._frame_seq = 0
        self._layer_img = None
        self._layer_x = None
        self._layer_own = None
        self._layer_key = None
        self._partial_paint = False
        self._halo_cache = None                 # (s, ownship halo path)
        # MAPGL1 prototype: the window-image layers on the GPU (gl.py).
        self.gl_layers = False
        self.gl_smooth = False                  # filter every window image
        # With gl_layers, track up: the screen-space layers' image is a
        # texture too, turned by the GPU and redrawn every gl_turn_deg of
        # turn (0: every 0.25 deg, as dev) and every gl_pan_px of motion.
        self.gl_turn_deg = 0.0
        self.gl_pan_px = 0.5
        self._gl_last_rq = None
        self._gl = None                         # (MapGLBase, MapCPUOverlay)
        self._gl_pending = False
        self._gl_key = None                     # the key _gl_x was made for
        self._gl_x = None
        self._frame_timer = QTimer(self)
        self._frame_timer.timeout.connect(self._frame_tick)
        self._frame_timer.start(int(round(1000.0 / self._frame_rate)))

        # --- MP6 perf instrumentation (map_gesture_perf_plan.md section 4) --
        # MapPerfStats is always created (a few counters, cheap); the
        # GUI-thread probe timer only runs while map_perf_log or
        # map_perf_overlay is on (both default False -- no behaviour change
        # unless a screen opts in).
        self.perf = MapPerfStats()
        self._map_perf_log = False
        self._map_perf_overlay = False
        self._perf_chip_rect = None             # where the chip was drawn
        self._perf_last_gesture_ns = None
        self._perf_settle_pending = False

        for key, attr in (("LAT", "_lat"), ("LONG", "_lon"),
                          ("TRACKM", "_track"), ("TALT", "_alt_ft"),
                          ("TRACK", "_track_true"), ("GS", "_gs")):
            try:
                item = fix.db.get_item(key)
                if key in ("TRACK", "TRACKM"):
                    item.valueChanged[float].connect(
                        lambda v, k=key, a=attr: self._set_track(a, v, k))
                else:
                    item.valueChanged[float].connect(
                        lambda v, k=key, a=attr: self._set_value(k, a, v))
                for flag, table in (("old", self._old), ("bad", self._bad),
                                    ("fail", self._fail)):
                    getattr(item, flag + "Changed")[bool].connect(
                        lambda s, k=key, t=table: (t.__setitem__(k, s),
                                                   self.update()))
                    table[key] = getattr(item, flag)
                self._set_value(key, attr, item.value)
            except KeyError:
                # Graceful missing-key pattern: run with what exists. A
                # gateway without TRACK turns the map by TRACKM instead, and
                # one without GS never latches the track.
                if key not in ("TRACK", "GS"):
                    self._old[key] = True

    def track_latched(self):
        """True while the ground speed is below ``_TRACK_LATCH_GS_KT``: the
        track is noise, so the map holds the last track from above it
        (MAPTRK1). A missing or stale GS latches nothing."""
        return (self._gs is not None and not self._stale("GS")
                and self._gs < _TRACK_LATCH_GS_KT)

    def _mark_nonfinite(self, key, value):
        """Mark *key* stale while it holds NaN or inf, and repaint when that
        changes (NANDISP1). True when the value is non-finite."""
        was = key in self._nonfinite
        if non_finite(value):
            self._nonfinite.add(key)
        else:
            self._nonfinite.discard(key)
        if was != (key in self._nonfinite):
            self.update()
        return key in self._nonfinite

    def _set_value(self, key, attr, value):
        """A key's update: stored unless it is NaN or inf."""
        if not self._mark_nonfinite(key, value):
            setattr(self, attr, value)

    def _set_track(self, attr, value, key=None):
        """A TRACK or TRACKM update: stored unless the track is latched,
        or the value is NaN or inf."""
        if key is not None and self._mark_nonfinite(key, value):
            return
        if not self.track_latched():
            setattr(self, attr, value)

    def _stale(self, key):
        """True when *key* is old, bad or failed, or the gateway lacks it:
        the map's fail/old/bad rule, one predicate (INS5, AER-6588)."""
        return (self._old.get(key, True) or self._bad.get(key, False)
                or self._fail.get(key, False) or key in self._nonfinite)

    def _track_stale(self):
        """The ground track is not current: TRACKM, or TRACK when the
        gateway has it (the map turns by TRACK, see view_track)."""
        return self._stale("TRACKM") or (
            self._track_true is not None and self._stale("TRACK"))

    def _trk_box_stale(self):
        """The ND's TRK box greys: the track is stale, or a GS the gateway
        has is old, bad or failed. The track comes from the same GPS fix,
        so this follows the HSI, which drops its track diamond on such a
        GS (NDTRK1, #715). A gateway without GS greys nothing. The
        lubber and the ownship keep ``_track_stale``."""
        return self._track_stale() or ("GS" in self._old
                                       and self._stale("GS"))

    def terrain_caution_wanted(self):
        """Caution mode is configured and would be drawn: the terrain layer
        is on, in ``caution`` mode, and not the nav_only style (which
        draws no relief at all)."""
        if (str(self.terrain_mode) != "caution"
                or map_layers.map_style(self) == "nav_only"):
            return False
        for layer in self._layers:
            if layer.id == "terrain":
                return bool(layer.enabled)
        return self.layer_enabled("terrain")

    def terrain_caution_available(self):
        """TALT is defined, current, not bad and not failed (MAPALT1).
        Without it caution mode is unavailable: the terrain layer paints
        plain relief and the status chip says TERR UNAVAIL."""
        return not self._stale("TALT")

    # --- frame clock (#89) --------------------------------------------------
    @property
    def frame_rate(self):
        return self._frame_rate

    @frame_rate.setter
    def frame_rate(self, fps):
        """Screenbuilder option: map repaint clock in Hz (clamped 1-30)."""
        self._frame_rate = max(1.0, min(30.0, float(fps)))
        if not self._gesture_active:
            self._frame_timer.start(int(round(1000.0 / self._frame_rate)))

    @property
    def gesture_frame_rate(self):
        return self._gesture_frame_rate

    @gesture_frame_rate.setter
    def gesture_frame_rate(self, fps):
        """Screenbuilder option (MP3): frame-clock rate in Hz while a
        gesture is active (clamped 10-60); ``frame_rate`` applies the rest
        of the time."""
        self._gesture_frame_rate = max(10.0, min(60.0, float(fps)))
        if self._gesture_active:
            self._frame_timer.start(int(round(1000.0 / self._gesture_frame_rate)))

    # --- range: one write path (#202 requirement 3) --------------------------
    @property
    def range_nm(self):
        return self._range_nm

    @range_nm.setter
    def range_nm(self, nm):
        """The single range-write path: zoom_by, range_up/range_down and the
        future zoom rail (#205) all set range through this setter, which
        also publishes the range in NM to range_key (MAPRANGE) when one is
        bound (MAPNM1, AER-6954), a free value after a pinch, wheel or knob
        zoom included -- so the panel shows the range on screen. range_nm
        itself stays exactly what the caller set (Bill, AER-1216
        2026-09-15: a pinch must feel continuous, so a bound range_key must
        not write itself back onto range_nm -- see
        LiveBindingMixin._live_writeback)."""
        try:
            self._range_nm = float(nm)
        except (TypeError, ValueError):
            return
        b, item = self._live_bind_and_item("range_nm")
        if item is None:
            return
        self._live_writeback("range_nm", item, self._range_nm)

    def _apply_range_key(self, nm):
        """A range_key write (MAPNM1, AER-6954): MAPRANGE is the range in NM,
        and a write from outside -- a kiosk reset, another map on the key --
        lands on this map's nearest rung. A value equal to the range on
        screen is this map's own publish coming back, and is left alone, so
        a free zoom is not snapped. Runs on the FIX thread: a plain
        attribute only, which the frame timer polls."""
        if abs(nm - self._range_nm) <= 1e-6 * max(1.0, abs(nm)):
            return
        lad = self._ladder()
        self._range_nm = min(lad, key=lambda v: abs(v - nm))

    def _set_gesture_active(self, active):
        """(De)activate the gesture phase and switch the frame clock
        between ``gesture_frame_rate`` (a gesture is live) and
        ``frame_rate`` (MP3) -- the clock is what actually repaints while
        zoom_by/pan_by/rotate_by only mark a frame dirty.

        AER-1216 follow-up (Bill, 2026-09-16 -- "the screen redraw is so
        slow the visual feedback doesn't match what command it's
        receiving"): ``_gesture_phase`` calls this on EVERY GestureUpdated
        event, not just the transition into/out of a gesture. QTimer.start()
        on an already-running timer resets its countdown to a full interval
        (Qt semantics), so calling it unconditionally here meant a real
        pinch -- which reports events faster than the ~33 ms gesture tick --
        perpetually restarted the clock before it could ever fire: input
        was applied instantly but the screen only repainted during a gap
        between touch events wider than one tick. Only touch the timer on
        an actual active/inactive transition; once running at the right
        rate it free-runs on its own."""
        if active == self._gesture_active:
            return
        self._gesture_active = active
        hz = self._gesture_frame_rate if active else self._frame_rate
        self._frame_timer.start(int(round(1000.0 / hz)))

    # --- MP6 perf instrumentation -------------------------------------------
    @property
    def map_perf_log(self):
        return self._map_perf_log

    @map_perf_log.setter
    def map_perf_log(self, on):
        """Screenbuilder option: print a MapPerfStats summary every 2s
        (mirrors ``svs_perf_log``). Default False."""
        self._map_perf_log = bool(on)
        self._sync_perf_probe()

    @property
    def map_perf_overlay(self):
        return self._map_perf_overlay

    @map_perf_overlay.setter
    def map_perf_overlay(self, on):
        """Screenbuilder option: draw a small on-screen stats chip (dev
        only). Default False."""
        self._map_perf_overlay = bool(on)
        self._sync_perf_probe()

    def _sync_perf_probe(self):
        """The GUI-thread responsiveness probe (brief section 4) only
        needs to run while its numbers are actually consumed -- start/stop
        it as map_perf_log/map_perf_overlay are (de)activated so a screen
        that never opts in pays nothing."""
        want = bool(self._map_perf_log or self._map_perf_overlay)
        if want and not self.perf.probe.running:
            self.perf.probe.start(self)
        elif not want and self.perf.probe.running:
            self.perf.probe.stop()

    def _perf_mark_gesture_event(self):
        """Settle latency (brief section 4) = last gesture/pan/zoom/rotate
        event -> first paint where every enabled layer's cached render
        matches the current transform. Called from the same three entry
        points MP3 routes through the frame clock."""
        self._perf_last_gesture_ns = time.perf_counter_ns()
        self._perf_settle_pending = True

    @property
    def defer_render(self):
        """True while a gesture is live or its settle timer is still
        running -- layers read this off the MapTransform (below) rather
        than reaching back into the widget."""
        return self._gesture_active or self._settle_timer.isActive()

    def request_frame(self):
        """Ask the frame clock for a repaint on its next tick. For a caller
        that changes what the map draws at a rate it does not control (a
        layer fed from the bus): any number of requests between two ticks
        cost one repaint, where ``update()`` per request repaints the whole
        map at the caller's rate. Safe from any thread: it only sets two
        attributes the GUI thread reads, where ``update()`` is GUI-thread
        only (MAPWORK1: every layer worker repaints through here)."""
        self._frame_seq = next(self._frame_counter)
        self._frame_dirty = True

    def update(self, *args):
        """QWidget.update(), and the layer image is redrawn on the next
        paint. Every caller but the frame clock's overlay-only repaint comes
        through here (MAPPAINT1)."""
        self._layer_gen += 1
        if self._gl is not None:
            self._gl[0].update()
            self._gl[1].update(*args)
            return
        super().update(*args)

    def _frame_tick(self):
        """Repaint at most at the clock rate, and only when the pose
        changed enough to move pixels: position by ~half a screen px,
        track by 0.25 deg (rotation), altitude by 100 ft (caution tint),
        or a gesture call (zoom_by/pan_by/rotate_by, MP3) or a layer
        (request_frame: async layer completions, bus-fed layers) marked a
        frame dirty. Explicit UI actions (range, orientation, layer toggles)
        still call update() directly.

        What only the overlay draws -- the ND data blocks and scales
        (``nd.signature``), the magnetic track in the TRK box and, north up,
        the ownship arrow's heading -- repaints without redrawing the layers
        (MAPPAINT1, MAPPAINT2): see _paint_layers."""
        if not self.isVisible():
            return
        if self.gl_turn_mode():
            # The GPU turns and moves the layer images at dev's own steps.
            m_per_px = (float(self.range_nm) * NM_M) / max(
                1.0, self._range_px(self.height()))
            q = max(1e-7, (0.5 * m_per_px) / M_PER_DEG_LAT)
            rq = (round(self.view_rotation_track() * 4.0),
                  round(self._lat / q), round(self._lon / q))
            if rq != self._gl_last_rq:
                self._gl_last_rq = rq
                self._gl[0].update()
        pose = self._clock_pose()
        overlay = (round(self._track * 4.0), round(self.view_track() * 4.0),
                   map_nd.signature(self, self._nd_read)
                   if self.nd_active() else None)
        if pose != self._frame_last_pose or self._frame_dirty:
            self._frame_last_pose = pose
            self._frame_dirty = False
            if self._layer_key is None \
                    or self._layer_image_key() != self._layer_key:
                self._frame_last_overlay = overlay
                self.update()
                return
            # A whole repaint since the last tick (an ND or overlay repaint
            # that found the pose moved) has drawn the layers here already;
            # another would reuse that image and draw what is on screen
            # (MAPPAINT2). The overlay is checked as on any other tick.
        if overlay != self._frame_last_overlay:
            self._frame_last_overlay = overlay
            # Not self.update(): the layer image stays valid. Without the ND
            # the overlay key is the track alone, which only ownship's arrow
            # reads, so only its square (and the perf chip's numbers) is
            # repainted (MAPPAINT2).
            region = None if self.nd_active() else self._ownship_dirty_region()
            target = self if self._gl is None else self._gl[1]
            if region is None:
                QWidget.update(target)
            else:
                QWidget.update(target, region)

    def _ownship_dirty_region(self):
        """The part of the widget an ownship turn repaints, or None for the
        whole widget: the square the arrow and its radar halo can reach at
        any angle, about where the layer image has it (the next paint reuses
        that image), and while the perf chip is drawn the box its numbers can
        fill at their widest. None until a layer image exists, and while the
        view is offset: the CTR chip's countdown is redrawn by whatever
        repaints the map."""
        if self._layer_img is None or self._layer_x is None or self.is_offset:
            return None
        s = max(8.0, self.width() * 0.025)
        # The arrow's points lie within s of its centre; the halo ring
        # reaches max(2, 0.15 s) past them, the outline half a px, and
        # antialiasing one more.
        r = s + max(2.0, 0.15 * s) + 3.0
        c = self._layer_x.to_screen(*self._layer_own)
        region = QRegion(QRectF(c.x() - r, c.y() - r, 2.0 * r, 2.0 * r)
                         .toAlignedRect().adjusted(-1, -1, 1, 1))
        if self._map_perf_overlay:
            if self._perf_chip_rect is None:
                return None
            region += QRegion(self._perf_chip_rect.toAlignedRect()
                              .adjusted(-1, -1, 1, 1))
        return region

    def _clock_pose(self):
        """The view, quantized to what moves pixels: position to half a
        screen px, track to 0.25 deg, altitude to 100 ft. The frame clock
        repaints the layers when it changes; between changes they stay
        where they were drawn. The track is the one the rotation is built
        from, so north up a turn moves only ownship (MAPPAINT2): no layer
        reads the track but through the transform's rotation."""
        # Metres per screen px as the transform draws them: range_nm spans
        # range_px (the compass radius in ND mode, about 280 px on a
        # 650x1000 portrait panel), not half the height, which made the
        # clock repaint for every 0.28 px of motion there (MAPPAINT1).
        m_per_px = (float(self.range_nm) * NM_M) / max(
            1.0, self._range_px(self.height()))
        turn = self.gl_turn_mode()
        px = float(self.gl_pan_px) if turn else 0.5
        q = max(1e-7, (px * m_per_px) / M_PER_DEG_LAT)  # deg per px step
        rot = (round(self.view_rotation_track() / float(self.gl_turn_deg))
               if turn else round(self.view_rotation_track() * 4.0))
        return (round(self._lat / q), round(self._lon / q),
                rot,
                round(self._alt_ft / 100.0),
                self.view_orientation(), float(self.range_nm),
                round(self._pan_e), round(self._pan_n),
                round(self._rot_offset * 4.0),
                self.view_nd_mode(), self._declutter,
                map_layers.map_style(self),
                tuple(layer.enabled for layer in self._layers))

    # --- layer plumbing ---------------------------------------------------
    def _build_layers(self):
        from pyefis.instruments.map.layers import airports  # noqa: F401
        from pyefis.instruments.map.layers import airspace  # noqa: F401
        from pyefis.instruments.map.layers import charts  # noqa: F401
        from pyefis.instruments.map.layers import flight_category  # noqa: F401
        from pyefis.instruments.map.layers import flight_plan  # noqa: F401
        from pyefis.instruments.map.layers import glide  # noqa: F401
        from pyefis.instruments.map.layers import navaids  # noqa: F401
        from pyefis.instruments.map.layers import nexrad  # noqa: F401
        from pyefis.instruments.map.layers import rivers  # noqa: F401
        from pyefis.instruments.map.layers import roads  # noqa: F401
        from pyefis.instruments.map.layers import terrain  # noqa: F401
        from pyefis.instruments.map.layers import traffic  # noqa: F401
        self._layers = []
        for lid, cls in sorted(map_layers.LAYER_REGISTRY.items(),
                               key=lambda kv: kv[1].z):
            layer = cls()
            layer.enabled = self.layer_enabled(lid, cls.default_on)
            layer.configure(self)
            self._layers.append(layer)
        # CHARTSTYLE1: a configured VFR style with no chart to draw is the
        # standard map; the chart layer is on exactly in its style.
        if not self.style_available(map_layers.map_style(self)):
            self.map_style = "standard"
        for layer in self._layers:
            if layer.style is not None:
                layer.enabled = self.layer_enabled(layer.id)
        self._style_applied = map_layers.map_style(self)
        if self.style_layer(self._style_applied) is None:
            self._plain_style = self._style_applied
        # MAPWORK1: the layer workers sleep on an Event; end them with the
        # widget. The slot holds the list, not the widget it outlives.
        layers = list(self._layers)
        self.destroyed.connect(lambda *_: map_layers.stop_workers(layers))
        self._layers_built = True

    def layer_enabled(self, layer_id, default_on=True):
        """Whether layer *layer_id* starts enabled: its ``layer_<id>``
        option, except under ``map_style: nav_only``, where the terrain
        layer draws water only and so follows ``layer_water`` instead of
        ``layer_terrain`` (G12), and a layer a style is the whole of (the
        VFR chart, CHARTSTYLE1), which is on exactly in that style, if its
        ``layer_<id>`` allows it. Every other layer keeps its own key."""
        if (layer_id == "terrain"
                and map_layers.map_style(self) == "nav_only"):
            return bool(self.layer_water)
        own = bool(getattr(self, "layer_" + layer_id, default_on))
        cls = map_layers.LAYER_REGISTRY.get(layer_id)
        if cls is not None and cls.style is not None:
            return own and map_layers.map_style(self) == cls.style
        return own

    def style_layer(self, style):
        """The built layer *style* is the whole of (``MapLayer.style``), or
        None: the chart layer for ``vfr``, none for standard or nav only."""
        for layer in self._layers:
            if layer.style is not None and layer.style == style:
                return layer
        return None

    def style_available(self, style):
        """Whether this map can draw *style* (CHARTSTYLE1). A style that is
        the whole of a layer needs that layer allowed by its ``layer_<id>``
        (``layer_charts``) and able to draw (a chart pack opened); every
        other style always can. Before the layers are built, every style
        can: the build settles it."""
        if not self._layers:
            return True
        layer = self.style_layer(style)
        if layer is None:
            return True
        return (bool(getattr(self, "layer_" + layer.id, False))
                and layer.can_draw())

    def available_styles(self):
        """The styles this map can draw, in MAPSTYLE order."""
        return [s for s in map_layers.MAP_STYLES if self.style_available(s)]

    def _sync_style(self):
        """Restyle the built layers when ``map_style`` has changed since
        they took it (MAPCTL2: a MAPSTYLE write sets the plain attribute on
        the FIX thread). GUI thread, from paintEvent. The terrain layer
        swaps relief for the flat water fill and follows ``layer_water``
        under nav_only, ``layer_terrain`` under standard, as at build."""
        style = map_layers.map_style(self)
        if not self._layers_built or style == self._style_applied:
            return
        if not self.style_available(style):
            self.map_style = style = "standard"     # CHARTSTYLE1
            if style == self._style_applied:
                return
        self._style_applied = style
        if self.style_layer(style) is None:
            self._plain_style = style
        for layer in self._layers:
            layer.restyle(self)
            if layer.id == "terrain" or layer.style is not None:
                layer.enabled = self.layer_enabled(layer.id)

    def _apply_style_key(self, style):
        """A ``map_style_key`` write. Runs on the FIX thread: the plain
        attribute only, which the frame clock's pose carries, and paint
        applies (_sync_style). A style this map cannot draw (VFR with no
        chart, CHARTSTYLE1) steps on to standard, the next in the STYLE
        cycle, and the key is written back, so the STYLE key never reads
        VFR over a map that changed nothing."""
        if not self.style_available(style):
            style = "standard"
            _b, item = self._live_bind_and_item("map_style")
            if item is None and self.map_style_key:
                # A restored VFR applies in the start-up seed, before the
                # bind is listed (live_binding._seed).
                try:
                    item = fix.db.get_item(str(self.map_style_key))
                except Exception:              # noqa: BLE001
                    item = None
            if item is not None:
                self._live_writeback("map_style", item,
                                     map_layers.MAP_STYLES.index(style))
        self.map_style = style

    def set_style(self, style):
        """Set the map style from the glass (the LAYERS panel's chart row)
        and publish it to a bound ``map_style_key``, as range_nm does to
        range_key. GUI thread. False for a style this map cannot draw."""
        if style not in map_layers.MAP_STYLES or not self.style_available(
                style):
            return False
        self.map_style = style
        _b, item = self._live_bind_and_item("map_style")
        if item is not None:
            self._live_writeback("map_style", item,
                                 map_layers.MAP_STYLES.index(style))
        self._sync_style()
        self.update()
        return True

    def set_layer(self, layer_id, on=None):
        """HMI hook: toggle (or set) a layer at runtime. A layer with a bound
        key publishes its new state there, as range_nm does to range_key:
        a pilot-toggle layer to ``<layer_keys><ID>``, the radar to
        ``nexrad_key`` (its RADAR key on the map comes here, MAPCTL2). A
        layer a style is the whole of (the VFR chart) switches the style
        instead: on is that style, off the style the map had before it
        (CHARTSTYLE1), so the panel and the STYLE key always agree."""
        for layer in self._layers:
            if layer.id == layer_id and layer.style is not None:
                on = (not layer.enabled) if on is None else bool(on)
                if on == bool(layer.enabled):
                    return True
                return self.set_style(layer.style if on
                                      else self._plain_style)
            if layer.id == layer_id:
                layer.on_toggle((not layer.enabled) if on is None else on)
                _b, item = self._live_bind_and_item("layer_" + layer_id)
                if item is not None:
                    # The key is <layer_keys><ID> built at run time, or a
                    # screen's nexrad_key or flight_category_key, so the
                    # write is declared for the writer scan (DCLTR8).
                    with self._live_writeback_echo("layer_" + layer_id):
                        item.value = bool(layer.enabled)
                        item.output_value()  # writes: MAPAIRPORTS, MAPAIRSPACE, MAPFIXES, MAPNAVAIDS, MAPAIRWAYS, MAPROADS, MAPRIVERS, MAPTRAFFIC, MAPGLIDE, MAPRADAR, MAPMETAR
                self.update()
                return True
        return False

    # --- layer toggles (DCLTR4, CAP-217) -----------------------------------
    #: The panel's order, ForeFlight's quick-filter order on our layer ids;
    #: a pilot-toggle layer not listed (a later one) follows these.
    #: The glide ring (GLIDE5) goes before traffic; traffic (MAPCTL3) goes
    #: last, apart from the chart layers.
    PILOT_TOGGLE_ORDER = ("airports", "airspace", "fixes", "navaids",
                          "airways", "roads", "rivers", "glide", "traffic")

    def pilot_toggle_layers(self):
        """The layers the panel offers, in panel order: each layer that
        declares ``pilot_toggle``. Of the essential layers only traffic
        declares it (MAP-DCL-001 as rewritten by MAPCTL3): declutter still
        never hides it, but the pilot may turn it off. A layer a style is
        the whole of is offered only where the map can draw that style:
        the VFR chart row needs ``layer_charts`` and a chart pack
        (CHARTSTYLE1)."""
        order = {lid: i for i, lid in enumerate(self.PILOT_TOGGLE_ORDER)}
        found = [layer for layer in self._layers if layer.pilot_toggle
                 and (layer.style is None
                      or self.style_available(layer.style))]
        return sorted(found, key=lambda la: order.get(la.id, len(order)))

    def layer_hidden_by_declutter(self, layer):
        """On, but the declutter level hides it: the panel shows it so."""
        return bool(layer.enabled) and not self.layer_visible(layer)

    def _apply_layer_key(self, layer_id, on):
        """A layer key write (``layer_keys``). Runs on the FIX thread: sets
        the plain ``enabled`` attribute only, no Qt call and no on_toggle;
        the frame clock's pose carries the layer set and repaints."""
        for layer in self._layers:
            if (layer.id == layer_id and layer.pilot_toggle
                    and layer.style is None):
                layer.enabled = bool(on)
                return

    def _apply_worker_layer_key(self, layer_id, on):
        """A ``nexrad_key`` or ``flight_category_key`` write (MAPCTL2). Runs
        on the FIX thread, through the layer's on_toggle, as the RADAR key
        on the map does: on_toggle sets ``enabled`` and wakes the layer's
        worker (a threading.Event), so the first reply is asked for at
        once; no Qt call. The frame clock's pose carries ``enabled``."""
        for layer in self._layers:
            if layer.id == layer_id:
                if bool(layer.enabled) != bool(on):
                    layer.on_toggle(bool(on))
                return

    def toggle_layer_panel(self, open_=None):
        """Open or close the layer panel (the LAYERS key). Opening it drops
        a map pointer: the two share the bottom of the map."""
        self._layer_panel_open = (not self._layer_panel_open) \
            if open_ is None else bool(open_)
        if self._layer_panel_open:
            self.clear_pointer()
        self.update()

    # --- declutter (DCLTR1, CAP-217) ---------------------------------------
    #: Levels 0 (the map as configured) to DECLUTTER_MAX.
    DECLUTTER_MAX = 4

    @staticmethod
    def _clamp_declutter(level):
        """*level* as an int in 0..DECLUTTER_MAX, or None if not a number."""
        try:
            level = int(round(float(level)))
        except (TypeError, ValueError):
            return None
        return max(0, min(MovingMap.DECLUTTER_MAX, level))

    @property
    def declutter(self):
        return self._declutter

    @declutter.setter
    def declutter(self, level):
        """The declutter level, clamped to 0-4; a non-number is ignored. A
        plain attribute: the frame clock's pose carries it, so the layers
        repaint on the next tick. Publishes the level to a bound
        declutter_key, as range_nm does to range_key."""
        level = self._clamp_declutter(level)
        if level is None:
            return
        self._declutter = level
        _b, item = self._live_bind_and_item("declutter")
        if item is not None:
            self._live_writeback("declutter", item, level)

    def _apply_declutter_key(self, level):
        """A declutter_key write. Runs on the FIX thread: a plain attribute
        only, which the frame clock polls (live_binding.py)."""
        level = self._clamp_declutter(level)
        if level is not None:
            self._declutter = level

    @property
    def declutter_levels(self):
        return self._declutter_levels

    @declutter_levels.setter
    def declutter_levels(self, spec):
        """Screen override of the level table: a mapping or a comma list of
        ``layer_id:level``. A malformed entry is skipped, the rest kept; a
        level is clamped to 0-4."""
        items = spec.items() if isinstance(spec, dict) else (
            part.split(":", 1) for part in str(spec or "").split(",")
            if ":" in part)
        out = {}
        for lid, level in items:
            level = self._clamp_declutter(level)
            if level is not None and str(lid).strip():
                out[str(lid).strip()] = level
        self._declutter_levels = spec
        self._declutter_table = out

    def layer_declutter_level(self, layer):
        """The level that hides *layer* (0 = never): its class default, or
        the screen's declutter_levels entry. An essential layer stays at 0
        whatever the override says (MAP-DCL-001)."""
        if layer.declutter_essential:
            return 0
        return self._declutter_table.get(layer.id, layer.declutter_level)

    def layer_visible(self, layer):
        """The layer is drawn, settled and tappable: the pilot has it on AND
        the declutter level does not hide it. Declutter only ever removes a
        layer; it never changes ``layer.enabled`` (MAP-DCL-002)."""
        if not layer.enabled:
            return False
        hide_at = self.layer_declutter_level(layer)
        return hide_at == 0 or self._declutter < hide_at

    def declutter_step(self, n=1):
        """HMI hook: step the declutter level by *n*, wrapping 0-4, as the
        DCLTR button cycles ALL, -1, -2, -3, -4, ALL."""
        span = self.DECLUTTER_MAX + 1
        self.declutter = (self._declutter + int(n)) % span
        self.update()

    # --- HMI hooks (bound to buttons/encoder in screen YAML later) --------
    def _ladder(self):
        try:
            vals = [float(v) for v in str(self.range_ladder).split(",") if v]
            return vals or [10.0]
        except ValueError:
            return [10.0]

    def range_up(self):
        lad = self._ladder()
        self.range_nm = next((v for v in lad if v > self.range_nm), lad[-1])
        self.update()

    def range_down(self):
        lad = self._ladder()
        self.range_nm = next((v for v in reversed(lad)
                              if v < self.range_nm), lad[0])
        self.update()

    def edit_step_key(self, key, steps):
        """The ``step value`` action (EncoderController.step_key): RANGE - and
        + step one rung of this map's own ladder a step, stopping at its
        ends, for the range key (``range_key``, else MAPRANGE). The rung
        belongs to the map, so a fixed delta on MAPRANGE cannot do it
        (MAPNM1, AER-6954)."""
        if key != (self.range_key or "MAPRANGE"):
            return False
        for _ in range(abs(int(steps))):
            if steps > 0:
                self.range_up()
            else:
                self.range_down()
        return True

    # --- the knob (TESS2, AER-6622) ----------------------------------------
    #: One inner-knob detent zooms by this factor, a mouse-wheel notch's.
    KNOB_ZOOM_STEP = 1.25

    def edit_focus_key(self, key):
        """The ``focus`` action (EncoderController.focus_key): take the knob
        for the range key (``range_key``, else MAPRANGE), as a touch on a
        value would."""
        if not self.touch_edit or key != (self.range_key or "MAPRANGE"):
            return False
        ctl = self._encoder_controller()
        return bool(ctl is not None and ctl.touch_focus(self))

    def _encoder_controller(self):
        w = self.parent()
        while w is not None:
            ctl = getattr(w, "encoder_controller", None)
            if ctl is not None:
                return ctl
            w = w.parent()
        return None

    def enc_highlight(self, onoff):
        self._knob_focus = bool(onoff)
        self._frame_dirty = True
        self.update()

    def enc_select(self):
        self.enc_highlight(True)
        return True

    def enc_changed(self, steps):
        """Inner knob: a smooth zoom, KNOB_ZOOM_STEP a detent. Clockwise
        (positive) widens the range, as RANGE + does."""
        self._settle_timer.start(_SETTLE_MS)
        self.zoom_by(self.KNOB_ZOOM_STEP ** -float(steps))
        return True

    def enc_outer_changed(self, steps):
        """Outer ring: one rung of the ladder a detent."""
        for _ in range(abs(int(steps))):
            if steps > 0:
                self.range_up()
            else:
                self.range_down()
        return True

    def enc_clicked(self):
        """Push: snap to the nearest rung, and keep the knob."""
        lad = self._ladder()
        self.range_nm = min(lad, key=lambda v: abs(v - float(self.range_nm)))
        self.update()
        return True

    def edit_focus_hit(self, global_pos):
        """A press on the range text keeps the knob; anywhere else on the map
        (a pan) or off it releases it."""
        if self._range_text_rect is None:
            return False
        local = self.mapFromGlobal(global_pos.toPoint())
        return self._range_text_rect.contains(QPointF(local))

    def _live_binding_specs(self):
        """Runtime control bindings (control_bindings.md). Each fires only if its
        ``<x>_key`` option names a FIX key; otherwise the setting stays static.
        range = NM, snapped to the ladder (MAPNM1), orientation, ND mode and
        declutter = enum index -- all plain attributes the frame timer already
        polls, so applying them from the (non-GUI) FIX thread is safe.

        The pilot-toggle layers bind through ``layer_keys`` (DCLTR4): the apply
        sets ``layer.enabled``, a plain attribute in the clock's pose, never
        on_toggle; traffic is one of them (MAPCTL3, ``MAPTRAFFIC``). The
        style, the radar and the METAR flight category bind
        through their own keys (MAPCTL2): the style is a plain attribute
        that paintEvent applies (_sync_style), and the two weather layers
        apply through on_toggle, which wakes their workers. Terrain stays
        unbound."""
        return [
            LiveBind("range_nm", "scalar", "range_key",
                     apply=lambda w, nm: w._apply_range_key(nm)),
            # MAPORIENT1: MAPORIENT's initial is 0, track up (fix-gateway
            # database/map.yaml), so a map that binds after a head set north
            # up adopts it rather than seeding its own default over it.
            LiveBind("orientation", "enum", "orientation_key",
                     enum=("track_up", "north_up"), initial=0),
            # TESSND1: MAPNDMODE's initial is 0, off (fix-gateway
            # database/map.yaml), so a map that binds after a head set an ND
            # mode adopts it rather than seeding its own default over it.
            LiveBind("nd_mode", "enum", "nd_mode_key", enum=map_nd.ND_MODES,
                     initial=0),
            # BRF3: MAPDCLTR's initial is 0, show all (fix-gateway
            # database/map.yaml); state_persist restores it, so a key
            # holding anything else was restored and wins.
            LiveBind("declutter", "enum", "declutter_key",
                     enum=tuple(range(self.DECLUTTER_MAX + 1)), initial=0,
                     apply=lambda w, level: w._apply_declutter_key(level)),
            # MAPCTL2 (fix-gateway MAPCTL1): MAPSTYLE's initial is 0,
            # standard; MAPRADAR's and MAPMETAR's are off, each layer's
            # default_on. A key holding anything else was restored and wins.
            # CHARTSTYLE1: MAPSTYLE 2 is VFR; a map with no chart to draw
            # steps on to standard and writes the key back.
            LiveBind("map_style", "enum", "map_style_key",
                     enum=map_layers.MAP_STYLES, initial=0,
                     apply=lambda w, style: w._apply_style_key(style)),
            LiveBind("layer_nexrad", "bool", "nexrad_key", initial=False,
                     apply=lambda w, on:
                         w._apply_worker_layer_key("nexrad", on)),
            LiveBind("layer_flight_category", "bool", "flight_category_key",
                     initial=False,
                     apply=lambda w, on:
                         w._apply_worker_layer_key("flight_category", on)),
        ] + [
            # One option binds every pilot-toggle layer (DCLTR4): layer_keys
            # MAP -> MAPAIRPORTS ... MAPRIVERS, MAPGLIDE (GLIDE5, initial
            # off) and MAPTRAFFIC (MAPCTL3, initial on). The key's initial is the
            # layer's default_on (fix-gateway DCLTR8), so a key holding
            # anything else was restored or set elsewhere and wins. The VFR
            # chart has no key of its own: MAPSTYLE carries it (CHARTSTYLE1).
            LiveBind("layer_" + layer.id, "bool", "layer_keys",
                     key_suffix=layer.id.upper(), initial=layer.default_on,
                     apply=lambda w, on, lid=layer.id:
                         w._apply_layer_key(lid, on))
            for layer in self.pilot_toggle_layers() if layer.style is None
        ]

    # --- ND mode (G11a, billmallard/pyEfis#134) ------------------------------
    def nd_active(self):
        """True while an ND mode (EXPANDED or CTR) is drawn."""
        return map_nd.normalize_mode(self.nd_mode) != "off"

    def nd_north_up(self):
        """True while the ND is drawn north up (MAPORIENT2): an ND mode is
        on, ``orientation_key`` is bound and it says north up. A map with no
        key keeps the ND track up whatever ``orientation`` says, as before."""
        return (self.nd_active() and bool(self.orientation_key)
                and self.orientation == "north_up")

    def view_nd_mode(self):
        """The ND mode as drawn: ``nd_mode``, except that EXPANDED draws the
        CTR rose while the ND is north up (MAPORIENT2, Bill's ruling on
        AER-8141). ``nd_mode`` itself, the configured mode and the value of
        ``nd_mode_key``, is never rewritten, so track up restores it."""
        mode = map_nd.normalize_mode(self.nd_mode)
        return "ctr" if mode == "expanded" and self.nd_north_up() else mode

    def view_track(self):
        """The ground track the map turns by, true: ``TRACK``, or ``TRACKM``
        on a gateway without it. The layers project true lat/lon about true
        north, so a magnetic rotation would leave the ground under the
        aircraft's path MAGVAR off screen-up (P3g)."""
        return self._track if self._track_true is None else self._track_true

    def rose_variation(self):
        """Degrees to add to the true bearing at the top of the screen for
        the ND rose to read magnetic: ``MAGVAR`` (MAG = TRUE + VAR) while the
        map turns by ``TRACK``; 0 when it turns by ``TRACKM`` (already
        magnetic) or the gateway publishes no ``MAGVAR``. A north-up ND
        (MAPORIENT2) turns by neither: its top is true north, so ``MAGVAR``
        applies whichever track key the gateway has."""
        if self._track_true is None and not self.nd_north_up():
            return 0.0
        return self._magvar() or 0.0

    def ownship_screen_deg(self, x):
        """Clockwise screen angle of the ownship nose: the true track as it
        lands on screen. 0 in the locked track-up case, the true track in
        locked north-up, and correct under a manual rotation offset (track
        minus the screen rotation)."""
        return self.view_track() - math.degrees(x.rot)

    def view_rotation_track(self):
        """The track the map's rotation is built from: ``view_track`` while
        the view is track up, 0 while it is north up (the manual rotation
        offset comes on top of either)."""
        return self.view_track() if self.view_orientation() == "track_up" \
            else 0.0

    def view_orientation(self):
        """The orientation on screen: the ND is track-up whatever
        ``orientation`` says, which is kept for when the ND is switched off,
        unless ``orientation_key`` turns it north up (``nd_north_up``)."""
        if self.nd_active() and not self.nd_north_up():
            return "track_up"
        return self.orientation

    def _anchor_frac(self):
        """Ownship anchor, fraction up from the bottom: ``ownship_position``,
        the HSI arc's ``own_y = h * 0.82`` in ND EXPANDED, or the centre in
        ND CTR."""
        if self.nd_active():
            return 1.0 - map_nd.own_y_frac(self.view_nd_mode())
        return max(0.0, min(100.0, float(self.ownship_position))) / 100.0

    def _range_px(self, h):
        """Screen px that ``range_nm`` spans from ownship: to the top edge,
        or to the compass arc / rose in ND mode."""
        if self.nd_active():
            return map_nd.geometry(self.view_nd_mode(), float(self.width()),
                                   float(h), self.font_family)["r"]
        return h * (1.0 - self._anchor_frac())

    def toggle_orientation(self):
        self.orientation = ("north_up" if self.orientation == "track_up"
                            else "track_up")
        self.update()

    # --- touch / pointer zoom ---------------------------------------------
    def _range_bounds(self):
        lad = self._ladder()
        return min(lad), max(lad)

    def zoom_by(self, factor):
        """Scale the view continuously by ``factor`` (>1 = zoom IN = smaller
        ``range_nm``) applied as a DELTA against the current range_nm --
        correct for wheel-up (each notch is its own independent step) and
        the future zoom rail (#205). Pinch does NOT use this: it needs the
        gesture's cumulative-since-start scale (Qt's ``totalScaleFactor()``,
        NOT ``scaleFactor()`` -- see _pinch_zoom for the distinction, which
        AER-1216 got backwards once already), re-derived from a fixed
        per-gesture baseline rather than compounded per event.
        Clamped to the range-ladder span; ``range_up``/``range_down`` still
        do the discrete button/knob stepping. Returns the new range.

        MP3: marks a frame dirty instead of calling update() directly -- a
        fast wheel can call this tens of times a second; the frame clock
        (_frame_tick) is what actually repaints, at most once per clock
        period."""
        try:
            factor = float(factor)
        except (TypeError, ValueError):
            return self.range_nm
        if factor <= 0.0:
            return self.range_nm
        lo, hi = self._range_bounds()
        self.range_nm = max(lo, min(hi, float(self.range_nm) / factor))
        self._frame_dirty = True
        self._perf_mark_gesture_event()
        return self.range_nm

    # --- one-finger zoom rail (#205) ---------------------------------------
    def _px_per_mm(self):
        """Pixels per millimetre on this panel. The configured diagonal lives
        on the main window, somewhere up the parent chain; a map built without
        one (tests, the offscreen renderer) falls back to Qt's DPI and then to
        the nominal 96 (pyefis.display_metrics)."""
        main = self.parentWidget()
        while main is not None and not hasattr(main, "screenDiagonalInches"):
            main = main.parentWidget()
        try:
            qscreen = self.screen()
        except Exception:
            qscreen = None
        return display_metrics.pixels_per_mm(
            getattr(main, "screenWidth", None),
            getattr(main, "screenHeight", None),
            getattr(main, "screenDiagonalInches", None),
            qscreen)

    def _rail_ladder(self):
        """The rail's rungs, smallest range first (= the top detent)."""
        return sorted(set(self._ladder()))

    def zoom_rail_geometry(self):
        """Where the zoom rail sits this frame, or None when ``zoom_rail`` is
        off or the map is too small to hold it. Computed from the widget
        size, not recorded during paint, so a press is claimed the same way
        whether or not a frame has been drawn since the last resize.

        Keys: ``claim`` (every touch inside it belongs to the rail),
        ``plus``/``minus`` (the cap rects, plus = zoom in, at the top),
        ``x`` (the drawn line), ``y0``/``y1`` (the first and last detent),
        ``ladder`` (the rungs, top to bottom) and ``touch`` (column width)."""
        if not self.zoom_rail:
            return None
        w, h = float(self.width()), float(self.height())
        if w <= 0 or h <= 0:
            return None
        chip_h = max(9, int(w * 0.03)) + 6       # the status chip's height
        top = 4.0 + 2.0 * chip_h                 # one chip-height below it
        avail = h * _ZOOM_RAIL_BOTTOM_FRAC - top
        if avail <= 0:
            return None
        touch = ZOOM_RAIL_TOUCH_MM * self._px_per_mm()
        touch = max(24.0, min(touch, w * 0.25))
        total = min(avail, 2.0 * touch + _ZOOM_RAIL_TRACK_FRAC * h)
        # The caps are the turbulence path (a tap beats a drag in bumps), so
        # they keep the full touch size; the track takes what is left and
        # only squeezes them once it would drop under a third of the rail.
        cap = min(touch, total / 3.0)
        x0 = w - touch if self.zoom_rail_side == "right" else 0.0
        claim = QRectF(x0, top, touch, total)
        plus = QRectF(x0, top, touch, cap)
        minus = QRectF(x0, top + total - cap, touch, cap)
        return {"claim": claim, "plus": plus, "minus": minus,
                "x": x0 + touch / 2.0, "y0": plus.bottom(),
                "y1": minus.top(), "ladder": self._rail_ladder(),
                "touch": touch}

    @staticmethod
    def _rail_step(g):
        n = len(g["ladder"])
        return (g["y1"] - g["y0"]) / (n - 1) if n > 1 else 0.0

    def _rail_rung_y(self, g, i):
        if len(g["ladder"]) == 1:
            return (g["y0"] + g["y1"]) / 2.0
        return g["y0"] + i * self._rail_step(g)

    def _rail_rung_at(self, g, y):
        """Index of the detent nearest screen height *y*."""
        n = len(g["ladder"])
        step = self._rail_step(g)
        if n == 1 or step <= 0:
            return 0
        return max(0, min(n - 1, int(round((y - g["y0"]) / step))))

    def _rail_thumb_y(self, g):
        """Thumb height for the range on screen. A rung sits on its detent;
        a range between rungs (a free pinch or wheel) sits between them,
        interpolated in log space, so the thumb never lies about the range."""
        lad = g["ladder"]
        r = float(self.range_nm)
        if r <= lad[0] or len(lad) == 1:
            return self._rail_rung_y(g, 0)
        if r >= lad[-1]:
            return self._rail_rung_y(g, len(lad) - 1)
        for i in range(len(lad) - 1):
            if lad[i] <= r <= lad[i + 1]:
                frac = math.log(r / lad[i]) / math.log(lad[i + 1] / lad[i])
                return self._rail_rung_y(g, i) + frac * self._rail_step(g)
        return self._rail_rung_y(g, 0)

    def _rail_set_rung(self, g, i):
        """Jump to rung *i* through the one range-write path (#202), which
        also publishes the range in NM to a bound range_key."""
        target = g["ladder"][i]
        if float(self.range_nm) != target:
            self.range_nm = target
            self._frame_dirty = True
            self._perf_mark_gesture_event()
            self.update()

    def _rail_press(self, pos):
        """Claim a press inside the rail before the map's pan/tap logic sees
        it. Caps step one rung through range_up/range_down -- the same calls
        a button makes, so they stop at the ends the same way; a press on the
        track jumps to the nearest rung and a drag from there snaps rung to
        rung. Returns True when the rail took the press."""
        g = self.zoom_rail_geometry()
        if g is None or pos is None or not g["claim"].contains(pos):
            return False
        self._drag_last = None
        if g["plus"].contains(pos):
            self._rail_active = "plus"
            self.range_down()                     # up = zoom in
        elif g["minus"].contains(pos):
            self._rail_active = "minus"
            self.range_up()
        else:
            self._rail_active = "track"
            self._rail_set_rung(g, self._rail_rung_at(g, pos.y()))
        # Preview the new range the way a pinch does: the scaled image while
        # the finger is down, one render once it settles (MP1).
        self._set_gesture_active(True)
        return True

    def _rail_move(self, pos):
        if self._rail_active == "track":
            g = self.zoom_rail_geometry()
            if g is not None:
                self._rail_set_rung(g, self._rail_rung_at(g, pos.y()))

    def _rail_release(self):
        self._rail_active = None
        self._set_gesture_active(False)
        self._settle_timer.start(_SETTLE_MS)
        self.update()

    # --- decoupled pan / rotate (#99 / #111) ------------------------------
    @property
    def is_offset(self):
        """True while the view is manually panned or rotated off ownship."""
        return bool(self._pan_e or self._pan_n or self._rot_offset)

    def _restart_revert_timer(self):
        """(Re)start the single shared last-touch timer; ``gesture_timeout``=0
        disables auto-revert (the view stays where left until a double-tap,
        the CTR chip or an HMI recenter)."""
        try:
            secs = float(self.gesture_timeout)
        except (TypeError, ValueError):
            secs = 30.0
        if secs > 0.0:
            self._revert_timer.start(int(secs * 1000.0))
        elif self._revert_timer.isActive():
            self._revert_timer.stop()

    def pan_by(self, dx, dy):
        """Shift the manual view-centre offset by a screen-space drag of
        ``(dx, dy)`` pixels (two-finger drag / left-drag), decoupling the view
        from ownship. The screen delta is un-rotated into world ENU (#99's
        track-up rule) and stored as an east/north metre offset, so the panned
        point stays geographically fixed as the aircraft turns. Content follows
        the finger. (Re)starts the auto-revert timer. Returns ``(pan_e,
        pan_n)``."""
        try:
            dx = float(dx)
            dy = float(dy)
        except (TypeError, ValueError):
            return (self._pan_e, self._pan_n)
        if dx == 0.0 and dy == 0.0:
            return (self._pan_e, self._pan_n)
        px = (max(1.0, self._range_px(self.height() or 1))
              / max(1.0, float(self.range_nm) * NM_M))      # screen px / metre
        rot = math.radians(self.view_rotation_track() + self._rot_offset)
        c, s = math.cos(rot), math.sin(rot)
        # View centre moves opposite the finger drag, un-rotated to world ENU.
        self._pan_e += (-dx * c + dy * s) / px
        self._pan_n += (dx * s + dy * c) / px
        self._restart_revert_timer()
        self._frame_dirty = True   # MP3: repaint via the frame clock
        self._perf_mark_gesture_event()
        return (self._pan_e, self._pan_n)

    def rotate_by(self, deg):
        """Rotate the map by a manual offset on top of the configured
        orientation (two-finger rotate / modifier-drag). (Re)starts the
        auto-revert timer. Returns the new rotation offset in degrees."""
        try:
            deg = float(deg)
        except (TypeError, ValueError):
            return self._rot_offset
        if deg == 0.0:
            return self._rot_offset
        self._rot_offset = _wrap180(self._rot_offset + deg)
        self._restart_revert_timer()
        self._frame_dirty = True   # MP3: repaint via the frame clock
        self._perf_mark_gesture_event()
        return self._rot_offset

    def recenter(self):
        """Re-lock the view to ownship: clear the pan offset AND the rotation
        offset (full re-lock, decision C) and stop the auto-revert timer. Safe
        to call any time -- a double-tap, the CTR chip, an HMI action, or the
        timer firing."""
        changed = self.is_offset
        self._pan_e = self._pan_n = 0.0
        self._rot_offset = 0.0
        if self._revert_timer.isActive():
            self._revert_timer.stop()
        if changed:
            self.update()

    # --- map pointer, hit-test and banner (FP10, billmallard/pyEfis#186) ---
    def hit_test(self, x, y, tol_px=HIT_TOL_PX):
        """Every painted object within *tol_px* of screen ``(x, y)``, nearest
        first, one entry per ``(ident, type)`` (an airport the flight_plan
        layer also draws is listed once). Only visible layers answer, and
        each answers only for what it paints. A layer the declutter level
        hides answers nothing (DCLTR1)."""
        if not self._layers_built:
            return []
        xf = self._transform()
        found = {}
        for layer in self._layers:
            if not self.layer_visible(layer):
                continue
            try:
                hits = layer.hit(xf, x, y, tol_px)
            except Exception:
                import logging
                logging.getLogger(__name__).exception(
                    "map %s hit-test failed", layer.id)
                continue
            for d, wp in hits:
                key = (wp.id, wp.type)
                if key not in found or d < found[key][0]:
                    found[key] = (d, wp)
        return [wp for _d, wp in sorted(found.values(), key=lambda t: t[0])]

    @property
    def pointer(self):
        """The live map pointer state (see ``__init__``), or None."""
        return self._pointer

    def _terrain_elevation_ft(self, lat, lon):
        for layer in self._layers:
            if layer.enabled and hasattr(layer, "elevation_ft"):
                return layer.elevation_ft(lat, lon)
        return None

    def place_pointer(self, x, y):
        """A tap at screen ``(x, y)`` with no pointer up: one object in reach
        -> its banner; several -> the stacked chooser; none -> a bare map
        point there."""
        objs = self.hit_test(x, y)
        if objs and len(objs) == 1:
            lat, lon = objs[0].lat, objs[0].lon
        else:
            lat, lon = self._transform().to_world(x, y)
        self._pointer = {"lat": lat, "lon": lon, "objects": objs,
                         "target": objs[0] if len(objs) == 1 else None,
                         "choosing": len(objs) > 1, "elev_ft": None}
        if len(objs) <= 1:
            self._pointer["elev_ft"] = self._terrain_elevation_ft(lat, lon)
        self.update()
        return self._pointer

    def choose(self, wp):
        """Stacked chooser pick: the banner now acts on *wp*."""
        if self._pointer is None:
            return
        self._pointer.update(target=wp, choosing=False, lat=wp.lat, lon=wp.lon,
                             elev_ft=self._terrain_elevation_ft(wp.lat, wp.lon))
        self.update()

    def clear_pointer(self):
        if self._pointer is not None:
            self._pointer = None
            self.update()

    def pointer_waypoint(self):
        """What the banner acts on: the chosen object, or a ``MAPWPT`` map
        point (type ``map``) at the pointer."""
        p = self._pointer
        if p is None or p["choosing"]:
            return None
        if p["target"] is not None:
            return p["target"]
        return Waypoint(id=MAPWPT_ID, type="map", lat=p["lat"], lon=p["lon"])

    def _flightplan_bridge(self):
        """Lazily built: the map only needs the bus on a banner action."""
        if self._fp_bridge is None:
            self._fp_bridge = fp_fixbridge.FixBridge(fix)
        return self._fp_bridge if self._fp_bridge.available else None

    def show_toast(self, text):
        self._toast = str(text or "")
        if self._toast:
            self._toast_timer.start(_TOAST_MS)
        self.update()

    def _clear_toast(self):
        self._toast = ""
        self.update()

    def _ack_handler(self, done_text):
        """An ``FPLCMDACK`` callback that toasts *done_text* on success and
        the engine's ``FPLMSG`` on rejection, in plain words (G61a) -- the banner reports what the
        engine did, not what was asked. The ack arrives on the FIX client
        thread; the signal queues the toast onto the GUI thread."""
        def on_ack(_seq, ok, msg):
            self._ack_toast.emit(done_text if ok else
                                 "REJECTED: %s" % (fp_refusal.plain_reason(msg) or "?"))
        return on_ack

    def banner_direct_to(self):
        """Stage ``DTO*`` for the object (or ``MAPWPT`` at the pointer) and
        issue ``DTO``. A plan waypoint is matched to its slot by the engine
        (Appendix C: ident and position within 0.001 deg)."""
        if kiosk.locked():
            return
        wp = self.pointer_waypoint()
        if wp is None:
            return
        bridge = self._flightplan_bridge()
        if bridge is None:
            self.show_toast("NO FLIGHT PLAN")
            return
        bridge.stage_direct_to(wp)
        bridge.command("DTO", on_ack=self._ack_handler("DIRECT TO %s" % wp.id))
        self.clear_pointer()

    def banner_insert(self):
        """Insert into the plan on the bus at the leg nearest the pointer
        (append when it has no leg yet) and publish -- every flight_plan
        instrument re-reads it on ``FPLSEQ``.

        The slots are the flight plan only once the engine has loaded them
        (``FPLLDSEQ`` equal to ``FPLSEQ``, the FPL page's guard). Otherwise
        they are a refused (or not yet answered) route, and inserting into
        it would republish that route while the flown one is unchanged, so
        nothing is published and the pilot is sent to the FPL page, which
        shows why. A gateway without ``FPLLDSEQ`` keeps the behaviour from
        before the key."""
        if kiosk.locked():
            return
        wp = self.pointer_waypoint()
        if wp is None:
            return
        bridge = self._flightplan_bridge()
        if bridge is None:
            self.show_toast("NO FLIGHT PLAN")
            return
        key = bridge.route_key()
        plan = bridge.read_plan()
        if key is None or plan is None:
            self.show_toast("NO FLIGHT PLAN")
            return
        seq, loaded = key[0], key[3]
        if loaded is not None and loaded != seq:
            self.show_toast("ROUTE NOT LOADED: SEE FPL")
            return
        new = fp_model.Waypoint(id=wp.id, type=wp.type, lat=wp.lat, lon=wp.lon,
                                name=wp.name or "")
        p = self._pointer
        idx = insert_index(plan.waypoints, p["lat"], p["lon"])
        try:
            if idx is None:
                plan.insert_after(plan.count - 1, new)
            else:
                plan.insert_before(idx, new)
        except fp_model.FlightPlanError as e:
            self.show_toast(str(e))
            return
        bridge.publish(plan)
        self.clear_pointer()
        self.show_toast("INSERTED %s" % wp.id)

    def banner_create_wpt(self):
        """Open the flight_plan instrument's user-waypoint form, prefilled
        with the pointer position."""
        if kiosk.locked():
            return
        p = self._pointer
        if p is None:
            return
        if hmi.actions is not None:
            hmi.actions.flightplanCreateWaypoint.emit((p["lat"], p["lon"]))
        self.clear_pointer()

    def banner_info(self):
        """WPT Info for the object (or the map point) on the flight_plan
        instrument."""
        wp = self.pointer_waypoint()
        if wp is None:
            return
        if hmi.actions is not None:
            hmi.actions.flightplanWptInfo.emit(wp)
        self.clear_pointer()

    def pointer_adf_khz(self):
        """The ADF frequency the banner's TUNE ADF would set: the tapped
        NDB's frequency in kHz, or None when the target is not an NDB, the
        bus has no ``ADF1FREQ`` (ADF1), or the frequency is not one an ADF
        can tune (:func:`adf_khz`)."""
        wp = self.pointer_waypoint()
        if wp is None or wp.type != "ndb":
            return None
        khz = adf_khz(wp.freq)
        if khz is None:
            return None
        try:
            fix.db.get_item(ADF_FREQ_KEY)
        except KeyError:
            return None
        return khz

    def banner_tune_adf(self):
        """Write the tapped NDB's frequency to ``ADF1FREQ`` (ADF3). The
        receiver tunes from the bus and echoes its own active frequency
        back (roadmap 9.1's ADF block), so the toast says what was sent."""
        if kiosk.locked():
            return
        wp = self.pointer_waypoint()
        khz = self.pointer_adf_khz()
        if khz is None:
            return
        item = fix.db.get_item(ADF_FREQ_KEY)
        item.value = khz
        item.output_value()
        self.clear_pointer()
        self.show_toast("ADF %s %.1f KHZ" % (wp.id, khz))

    def _on_tap(self, x, y):
        """A tap (press/release under ``_TAP_PX`` of travel): a banner,
        chooser or CTR-chip control under the finger runs; otherwise an open
        layer panel closes, a live pointer is cleared (a second tap away),
        else a pointer is placed."""
        for rect, cb in reversed(self._ui_targets):
            if rect.contains(QPointF(x, y)):
                cb()
                return
        if self._layer_panel_open:
            self.toggle_layer_panel(False)
            return
        if self._pointer is not None:
            self.clear_pointer()
            return
        self.place_pointer(x, y)

    def _gesture_phase(self, state):
        """(Re)arm the settle debounce off a QGesture's state (MP1). Fake
        gesture objects in tests that don't implement ``state()`` are
        treated as phase-less: they exercise the touch math without
        engaging the gating.

        #202/AER-1216: also brackets ``_pinch_active`` (Started..Finished/
        Canceled), resetting the rotate/pan dead-band on a fresh gesture.
        Range does NOT snap when the gesture ends (Bill, 2026-09-15: pinch
        zoom must feel continuous end to end) -- range_nm stays exactly
        where the fingers left it; only its on-screen display rounds."""
        GS = Qt.GestureState
        if state in (GS.GestureStarted, GS.GestureUpdated):
            if not self._pinch_active:
                self._reset_pinch_deadband()
                self._drag_last = None   # a pinch kills any in-flight synthesized drag
            self._pinch_active = True
            self._set_gesture_active(True)
        elif state in (GS.GestureFinished, GS.GestureCanceled):
            self._pinch_active = False
            self._set_gesture_active(False)
            self._settle_timer.start(_SETTLE_MS)

    def _reset_pinch_deadband(self):
        """New pinch: clear the cumulative rotate/pan motion and un-latch
        both components (#202), and capture the range_nm this pinch's zoom
        will be computed from (see _pinch_zoom)."""
        self._pinch_rot_accum_deg = 0.0
        self._pinch_rot_engaged = False
        self._pinch_pan_accum_dx = 0.0
        self._pinch_pan_accum_dy = 0.0
        self._pinch_pan_engaged = False
        self._pinch_zoom_baseline_nm = self.range_nm

    def _pinch_rotate_threshold_deg(self):
        try:
            return max(0.0, float(self.pinch_rotate_threshold_deg))
        except (TypeError, ValueError):
            return 15.0

    def _pinch_pan_threshold_px(self):
        try:
            return max(0.0, float(self.pinch_pan_threshold_px))
        except (TypeError, ValueError):
            return 20.0

    def _pinch_rotate(self, deg):
        """Dead-band gate on cumulative twist since this pinch started
        (#202): below ``pinch_rotate_threshold_deg`` a pinch must not rotate
        the view at all, so a couple of degrees of finger wobble during a
        zoom-only pinch raises no CTR chip. Once the accumulated twist
        crosses the threshold, the WHOLE accumulated rotation is applied in
        one step (so no motion is lost at the crossing) and the component
        latches engaged for the rest of the gesture."""
        self._pinch_rot_accum_deg += deg
        if self._pinch_rot_engaged:
            self.rotate_by(deg)
            return
        if abs(self._pinch_rot_accum_deg) >= self._pinch_rotate_threshold_deg():
            self._pinch_rot_engaged = True
            self.rotate_by(self._pinch_rot_accum_deg)

    def _pinch_pan(self, dx, dy):
        """Same dead-band shape as :meth:`_pinch_rotate`, gated on the
        centroid's cumulative displacement from where this pinch started
        (#202) rather than any single event's delta -- a slow drift must
        still engage once it adds up, even though no one event crosses the
        threshold on its own."""
        self._pinch_pan_accum_dx += dx
        self._pinch_pan_accum_dy += dy
        if self._pinch_pan_engaged:
            self.pan_by(dx, dy)
            return
        dist = math.hypot(self._pinch_pan_accum_dx, self._pinch_pan_accum_dy)
        if dist >= self._pinch_pan_threshold_px():
            self._pinch_pan_engaged = True
            self.pan_by(self._pinch_pan_accum_dx, self._pinch_pan_accum_dy)

    def _pinch_zoom(self, total_scale_factor):
        """AER-1216 follow-up correction: the FIRST attempt at this fix
        (37a6e99) misread Qt's own semantics and fed this ``g.scaleFactor()``
        -- confirmed backwards against Qt's actual recognizer source
        (qtbase qstandardgestures.cpp): ``d->scaleFactor = line.length() /
        lastLine.length()`` is the DELTA since the *last* event, while
        ``d->totalScaleFactor = d->totalScaleFactor * d->scaleFactor`` is the
        cumulative product since the gesture STARTED -- i.e. scaleFactor()
        and totalScaleFactor() have exactly the opposite meaning from what
        37a6e99 assumed. Feeding the tiny near-1.0 per-event delta into this
        baseline-relative formula made a real pinch's zoom nearly inert --
        confirmed by driving a synthesized 2x pinch through this formula
        with only the per-event delta available: range_nm moved from 10.0
        to 9.99, not 5.0. The caller MUST pass ``g.totalScaleFactor()``.
        Re-deriving range_nm from this pinch's
        fixed start-of-gesture baseline on every event -- instead of calling
        zoom_by() per event, which would compound the per-event deltas onto
        the ALREADY-zoomed range_nm -- is mathematically equivalent (total
        scale is exactly the product of the per-event deltas) but immune to
        floating-point drift over a long, finely-sampled gesture."""
        try:
            factor = float(total_scale_factor)
        except (TypeError, ValueError):
            return
        if factor <= 0.0 or self._pinch_zoom_baseline_nm is None:
            return
        lo, hi = self._range_bounds()
        self.range_nm = max(lo, min(hi, self._pinch_zoom_baseline_nm / factor))
        self._frame_dirty = True
        self._perf_mark_gesture_event()

    def event(self, e):
        if (e.type() == QEvent.Type.Gesture
                and getattr(self, "touch_gestures", True)):
            g = e.gesture(Qt.GestureType.PinchGesture)
            if g is not None:
                state_fn = getattr(g, "state", None)
                if state_fn is not None:
                    self._gesture_phase(state_fn())
                flags = g.changeFlags()
                CF = QPinchGesture.ChangeFlag
                if flags & CF.ScaleFactorChanged:
                    self._pinch_zoom(g.totalScaleFactor())
                if flags & CF.CenterPointChanged:
                    d = g.centerPoint() - g.lastCenterPoint()
                    self._pinch_pan(d.x(), d.y())
                if flags & CF.RotationAngleChanged:
                    # Negate: a positive _rot_offset rotates the map content
                    # counter-clockwise (see MapTransform.to_screen), so the raw
                    # pinch delta must be inverted for the map to FOLLOW the
                    # fingers -- clockwise twist -> clockwise map (#114).
                    self._pinch_rotate(-(g.rotationAngle() - g.lastRotationAngle()))
                return True
        return super().event(e)

    # --- desktop parity: drag = pan, modifier-drag = rotate, tap = select
    def mousePressEvent(self, e):
        if self._pinch_active:
            # A synthesized mouse press from the same two fingers driving an
            # active pinch must not also start a competing drag (#202,
            # unverified on real touch hardware).
            return
        if (e.button() == Qt.MouseButton.LeftButton
                and self._rail_press(e.position())):
            e.accept()
            return
        if (getattr(self, "touch_gestures", True)
                and e.button() == Qt.MouseButton.LeftButton):
            self._drag_last = e.position()
            self._drag_total = 0.0
            self._set_gesture_active(True)   # brackets the drag path (MP1)
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._rail_active is not None:
            self._rail_move(e.position())
            e.accept()
            return
        if self._drag_last is None or not getattr(self, "touch_gestures", True):
            super().mouseMoveEvent(e)
            return
        pos = e.position()
        d = pos - self._drag_last
        self._drag_last = pos
        self._drag_total += math.hypot(d.x(), d.y())
        if e.modifiers() & (Qt.KeyboardModifier.ShiftModifier
                            | Qt.KeyboardModifier.ControlModifier):
            # Same convention as the touch path (#114): negate so drag-right
            # rotates the map clockwise -- content follows the gesture.
            self.rotate_by(-d.x() * _ROTATE_DEG_PER_PX)
        else:
            self.pan_by(d.x(), d.y())
        e.accept()

    def mouseReleaseEvent(self, e):
        if self._rail_active is not None:
            self._rail_release()
            e.accept()
            return
        if self._drag_last is not None:
            tap = self._drag_total < _TAP_PX
            self._drag_last = None
            self._set_gesture_active(False)
            self._settle_timer.start(_SETTLE_MS)
            if tap:
                # FP10: a tap selects (map pointer / banner). Recenter is the
                # double-tap or the CTR chip.
                pos = e.position()
                self._on_tap(pos.x(), pos.y())
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        """Double-tap = recenter (FP10 moved it off the single tap). The
        first tap of the pair has already placed a pointer; drop it.

        Qt delivers the second press of a double tap HERE, not to
        mousePressEvent, so a quick double tap on a rail cap must be claimed
        here too: it steps a second rung instead of recentring (#205)."""
        pos_fn = getattr(e, "position", None)
        if pos_fn is not None and self._rail_press(pos_fn()):
            e.accept()
            return
        if getattr(self, "touch_gestures", True):
            self.clear_pointer()
            self.recenter()
            e.accept()
            return
        super().mouseDoubleClickEvent(e)

    def wheelEvent(self, e):
        """Desktop / configurator zoom, mirroring pinch (wheel-up = zoom in).
        One notch (120 eighths-of-a-degree) = 1.25x."""
        if getattr(self, "touch_gestures", True):
            dy = e.angleDelta().y()
            if dy:
                self._settle_timer.start(_SETTLE_MS)   # (re)start (MP1)
                self.zoom_by(1.25 ** (dy / 120.0))
        e.accept()

    # --- painting ----------------------------------------------------------
    def _transform(self):
        rot = self.view_rotation_track() + self._rot_offset
        anchor = self._anchor_frac()
        # View centre = ownship + the manual pan offset (east/north metres).
        # Feeding the OFFSET centre as the transform origin keeps every layer
        # (terrain image, vector features, rings) registered to it for free;
        # ownship then projects to its own off-centre position in paintEvent.
        coslat = math.cos(math.radians(self._lat)) or 1e-6
        vlat = self._lat + self._pan_n / M_PER_DEG_LAT
        vlon = self._lon + self._pan_e / (M_PER_DEG_LAT * coslat)
        x = MapTransform(vlat, vlon, float(self.range_nm),
                         rot, self.width(), self.height(), anchor,
                         self.font_family, map_layers.palette(self),
                         range_px=self._range_px(self.height()))
        x.defer_render = self.defer_render
        if self.nd_active():
            x.label_keep_out = map_nd.keep_out(self, x)
        return x

    def _status_chip_text(self, stale):
        """The top-left status chip: range + orientation (+ NO POS, + TERR
        UNAVAIL while caution mode is configured and TALT is unusable, + TFC
        OFF while the pilot has traffic off, MAP-DCL-006, + DCLTR -n while a
        declutter level hides layers, MAP-DCL-003). DCLTR goes last so a chip
        clipped by a narrow map loses it before the cautions and TFC OFF."""
        mode = "TRK UP" if self.view_orientation() == "track_up" else "NORTH UP"
        chip = "%s NM  %s" % (map_layers.format_range_nm(self.range_nm), mode)
        if stale:
            chip += "  NO POS"
        if (self.terrain_caution_wanted()
                and not self.terrain_caution_available()):
            chip += "  TERR UNAVAIL"
        if self.traffic_off():
            chip += "  TFC OFF"
        if self._declutter:
            chip += "  DCLTR -%d" % self._declutter
        return chip

    def traffic_off(self):
        """True while the traffic layer is off: the pilot's toggle, the
        ``MAPTRAFFIC`` key or the screen's ``layer_traffic`` (MAP-DCL-006)."""
        return any(layer.id == "traffic" and not layer.enabled
                   for layer in self._layers)

    def _gl_setup(self):
        """MAPGL1 prototype: the GL child under, the CPU child over."""
        from pyefis.instruments.map import gl as map_gl
        base, over = map_gl.MapGLBase(self), map_gl.MapCPUOverlay(self)
        for w in (base, over):
            w.setGeometry(self.rect())
            w.show()
        over.raise_()
        self._gl = (base, over)
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._gl is not None:
            for w in self._gl:
                w.setGeometry(self.rect())

    def gl_turn_mode(self):
        """True while the GPU turns the screen-space layers' image too."""
        return (self._gl is not None and float(self.gl_turn_deg) > 0.0
                and self.view_orientation() == "track_up"
                and not self.nd_active())

    def gl_vector_entry(self):
        """Turn mode: the screen-space layers' image and the transform it
        was drawn at, redrawn when the (coarse) layer image key moved."""
        key = self._layer_image_key()
        if self._layer_img is None or key != self._layer_key:
            x = self.gl_frame_transform()
            self._draw_vector_image(x, key)
        return self._layer_img, self._layer_x

    def gl_frame_transform(self):
        """The transform this frame is drawn at, shared by the GL child
        and the CPU child: made new when the layer image key moves, as
        _paint_layers would."""
        key = self._layer_image_key()
        if self._gl_x is None or key != self._gl_key:
            self._gl_key, self._gl_x = key, self._transform()
        return self._gl_x

    def paint_gpu_layers(self, p, x, smooth):
        """The background and the window-image layers, for the GL child."""
        from pyefis.instruments.map import gl as map_gl
        cover = max((layer.z for layer in self._layers
                     if self.layer_visible(layer) and layer.covers(x)),
                    default=None)
        if cover is None:
            p.fillRect(self.rect(), map_layers.qcolor(x.palette["background"]))
        x.gl_pass = "window"
        x.gl_smooth = smooth
        for layer in self._layers:
            if layer.id not in map_gl.GPU_LAYERS:
                continue
            if self.layer_visible(layer):
                p.save()
                if cover is not None and layer.z < cover:
                    layer.paint_hidden(p, x)
                else:
                    layer.paint(p, x)
                p.restore()
            elif not layer.enabled:
                p.save()
                layer.paint_off(p, x)
                p.restore()
        x.gl_pass = None

    def paintEvent(self, event):
        if self.gl_layers and self._gl is None and not self._gl_pending:
            # Not inside a paint: a child made here crashes Qt's repaint.
            self._gl_pending = True
            QTimer.singleShot(0, self._gl_setup)
        if self._gl is not None:
            if not self._layers_built:
                self._build_layers()
                QTimer.singleShot(0, self._init_live_bindings_once)
            return
        self.paint_map(event, self)

    def paint_map(self, event, target):
        _perf_t0 = time.perf_counter()
        if not self._layers_built:
            self._build_layers()
            # Options are applied by now; wire runtime control bindings once, but
            # DEFER out of the paint. Binding init writes the seed values (FIX
            # emissions) and can touch layers; doing that inside paintEvent risks
            # re-entering the painter. singleShot(0) runs it after this paint.
            QTimer.singleShot(0, self._init_live_bindings_once)
        self._sync_style()
        self._ui_targets = []
        # Less than the whole widget: an ownship turn (_frame_tick), or an
        # expose; the screen outside the region keeps the last frame.
        self._partial_paint = event.region().boundingRect() != self.rect()
        p = QPainter(target)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x = self._paint_layers(p)
        # Ownship as the layer image has it: where it is now on a fresh
        # image, where it was when the image was drawn on a reused one.
        own = self._layer_own

        # Ownship: top-down aircraft arrow at the anchor, up = track
        # (track_up) or rotated to track (north_up). Grey when the position
        # or the track it points along is stale, bad or failed.
        stale = self._stale("LAT") or self._stale("LONG")
        col = QColor(Qt.GlobalColor.gray) if stale or self._track_stale() \
            else QColor(self.symbol_color)
        if not col.isValid():
            col = QColor(Qt.GlobalColor.yellow)
        s = max(8.0, self.width() * 0.025)
        osp = x.to_screen(*own)                   # off-centre when panned
        arrow = QPolygonF([
            QPointF(0, -s), QPointF(s * 0.6, s * 0.8),
            QPointF(0, s * 0.35), QPointF(-s * 0.6, s * 0.8)])
        p.save()
        p.translate(osp.x(), osp.y())
        p.rotate(self.ownship_screen_deg(x))
        if self._radar_drawn():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(self._OWNSHIP_RADAR_HALO))
            # The ring depends on s alone; the stroke and the two boolean
            # path operations are made once per size (MAPPAINT2).
            if self._halo_cache is None or self._halo_cache[0] != s:
                self._halo_cache = (s, self.ownship_halo_ring(arrow, s))
            p.drawPath(self._halo_cache[1])
        p.setPen(QPen(QColor(Qt.GlobalColor.black), 1))
        p.setBrush(QBrush(col))
        p.drawPolygon(arrow)
        p.restore()

        if self.nd_active():
            map_nd.paint(self, p, x, self._nd_read, own=own)

        # Status chip: range + orientation (+ NO POS when stale).
        f = QFont(self.font_family)
        f.setPixelSize(max(9, int(self.width() * 0.03)))
        p.setFont(f)
        p.setPen(QPen(QColor(255, 255, 255, 200)))
        chip = self._status_chip_text(stale)
        p.drawText(QRectF(6, 4, self.width() - 12, f.pixelSize() + 6),
                   Qt.AlignmentFlag.AlignLeft, chip)
        # The range text the knob edits, for its focus ring and hit test.
        fm = QFontMetricsF(f)
        rng = "%s NM" % map_layers.format_range_nm(self.range_nm)
        self._range_text_rect = QRectF(
            6, 4 + (f.pixelSize() + 6 - fm.height()) / 2.0,
            fm.horizontalAdvance(rng), fm.height())
        if self._knob_focus:
            edit_focus.draw_edit_marks(p, self._range_text_rect, True,
                                       bounds=QRectF(self.rect()))

        self._paint_zoom_rail(p)

        # Screen-space parts a layer draws over the map every frame, enabled
        # or not (the radar legend and its toggle, WXD4; the flight-category
        # legend stacked above it, WXD6).
        x.legend_floor = None
        for layer in self._layers:
            layer.paint_overlay(p, x, self._ui_targets)

        # Revert indicator (decision A): while the view is manually offset a
        # small top-RIGHT chip (distinct from the top-left range chip) signals
        # the pending auto-revert -- "CTR" plus the remaining seconds while a
        # timer runs (amber = action pending; no countdown when gesture_timeout
        # is 0, so the view holds until a double-tap / CTR tap / HMI
        # recenter).
        if self.is_offset:
            rem = self._revert_timer.remainingTime()
            label = "CTR %ds" % int(math.ceil(rem / 1000.0)) \
                if rem and rem > 0 else "CTR"
            fr = QFont(self.font_family)
            fr.setPixelSize(max(9, int(self.width() * 0.03)))
            p.setFont(fr)
            pad = 5.0
            bw = p.fontMetrics().horizontalAdvance(label) + 2 * pad
            bh = fr.pixelSize() + 2 * pad
            box = QRectF(self.width() - bw - 6.0, 4.0, bw, bh)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(QColor(30, 30, 30, 170)))
            p.drawRoundedRect(box, 4.0, 4.0)
            p.setPen(QPen(QColor(255, 190, 60)))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, label)
            # The chip is also the recenter soft key (FP10: a single tap on
            # the map selects now). Padded to a touch-sized target.
            self._ui_targets.append(
                (box.adjusted(-8.0, -4.0, 6.0, 8.0), self.recenter))

        self._paint_layer_panel(p)
        self._paint_pointer(p, x)

        # --- MP6 perf accounting -------------------------------------------
        self.perf.record_paint_ms((time.perf_counter() - _perf_t0) * 1000.0)
        if self._perf_settle_pending and self._perf_last_gesture_ns is not None:
            if all(not self.layer_visible(layer) or layer.is_settled(x)
                   for layer in self._layers):
                self.perf.settle_latency_ms = (
                    (time.perf_counter_ns() - self._perf_last_gesture_ns)
                    / 1e6)
                self._perf_settle_pending = False
        if self._map_perf_overlay:
            self._paint_perf_overlay(p)
        if self._map_perf_log:
            self.perf.maybe_report()

    def _layer_image_key(self):
        """When the layer image may be reused: no update() or
        request_frame() since it was drawn (layer workers publish through
        request_frame, so this covers their snapshots), the clock's pose and
        everything else the transform is built from unchanged."""
        return (self._layer_gen, self._frame_seq, self._clock_pose(),
                self.width(), self.height(), id(map_layers.palette(self)),
                self.defer_render, self.devicePixelRatioF())

    def _paint_layers(self, p):
        """The background and every visible layer (layer_visible), drawn into the layer
        image and blitted; returns the transform the frame is drawn in.

        A repaint the frame clock asks for only for the overlay (an ND
        readout, the TRK box) blits the image from the last paint instead
        and returns that paint's transform; paintEvent draws ownship and
        the ND at the ownship position the image was drawn at
        (_layer_own), so the frame is the last one with new readouts. The
        aircraft has moved less than half a px since, the clock's own
        threshold (MAPPAINT1). The ND's label keep-out is checked against
        the image's at that position too, since the TRK box width follows
        the track's digits.
        The background is opaque, so the image is too, and the blit is a
        copy."""
        key = self._layer_image_key()
        if self.gl_turn_mode():
            return self._paint_cpu_layers(p, key)
        img, x = self._layer_img, self._layer_x
        if (img is not None and self._partial_paint and not self.nd_active()
                and key[0] == self._layer_key[0]
                and key[3:] == self._layer_key[3:]):
            # A partial repaint goes over the frame on screen, so it is drawn
            # from the image that frame was: a pose or a layer publish since
            # (key[2], key[1]) is the next tick's whole-widget repaint, as it
            # would be without this one. Redrawing the layers here would
            # leave the screen outside the region a step behind them.
            # update() repaints the whole widget (key[0]).
            p.drawImage(QPointF(0.0, 0.0), img)
            self.perf.layer_reuses += 1
            return x
        if img is not None and key == self._layer_key:
            keep = map_nd.keep_out(self, x, self._layer_own) \
                if self.nd_active() else ()
            if map_layers.rect_key(keep) == map_layers.rect_key(
                    x.label_keep_out):
                p.drawImage(QPointF(0.0, 0.0), img)
                self.perf.layer_reuses += 1
                return x
        if self._gl is not None:
            return self._paint_cpu_layers(p, key)
        x = self._transform()
        dpr = self.devicePixelRatioF()
        pw = max(1, int(math.ceil(self.width() * dpr)))
        ph = max(1, int(math.ceil(self.height() * dpr)))
        if img is None or img.width() != pw or img.height() != ph:
            img = QImage(pw, ph, QImage.Format.Format_RGB32)
        img.setDevicePixelRatio(dpr)
        lp = QPainter(img)
        lp.setRenderHint(QPainter.RenderHint.Antialiasing)
        # A layer opaque over the whole view (the VFR chart) hides the
        # background and every layer under it: those skip their blits
        # (CHARTSMOOTH1), and only keep their windows current.
        cover = max((layer.z for layer in self._layers
                     if self.layer_visible(layer) and layer.covers(x)),
                    default=None)
        if cover is None:
            lp.fillRect(self.rect(),
                        map_layers.qcolor(x.palette["background"]))
        for layer in self._layers:
            if self.layer_visible(layer):
                lp.save()
                if cover is not None and layer.z < cover:
                    layer.paint_hidden(lp, x)
                else:
                    layer.paint(lp, x)
                lp.restore()
            elif not layer.enabled:
                # Off by the pilot: a layer may still owe the frame
                # something (traffic's alerted targets, MAP-DCL-007).
                lp.save()
                layer.paint_off(lp, x)
                lp.restore()
        lp.end()
        self._layer_img, self._layer_x, self._layer_key = img, x, key
        self._layer_own = (self._lat, self._lon)
        self.perf.layer_renders += 1
        p.drawImage(QPointF(0.0, 0.0), img)
        return x

    def _paint_cpu_layers(self, p, key):
        """MAPGL1 prototype: _paint_layers' redraw for the CPU child: the
        screen-space layers (and airspace's labels) into a transparent
        image, at the transform the GL child drew this frame at."""
        if self.gl_turn_mode():
            # The GL child draws the image; the overlay goes where ownship
            # is now, at the transform the GL child draws the windows at.
            self._layer_own = (self._lat, self._lon)
            return self._transform()
        if key != self._gl_key:
            # A repaint the GL child was not asked for (an expose): bring it
            # to this transform too.
            self._gl[0].update()
        x = self.gl_frame_transform()
        self._draw_vector_image(x, key)
        p.drawImage(QPointF(0.0, 0.0), self._layer_img)
        return x

    def _draw_vector_image(self, x, key):
        """The screen-space layers (and airspace's labels) into the
        transparent layer image, at *x*."""
        from pyefis.instruments.map import gl as map_gl
        img = self._layer_img
        dpr = self.devicePixelRatioF()
        pw = max(1, int(math.ceil(self.width() * dpr)))
        ph = max(1, int(math.ceil(self.height() * dpr)))
        if img is None or img.width() != pw or img.height() != ph \
                or img.format() != QImage.Format.Format_ARGB32_Premultiplied:
            img = QImage(pw, ph, QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(0)
        lp = QPainter(img)
        lp.setRenderHint(QPainter.RenderHint.Antialiasing)
        x.gl_pass = "screen"
        for layer in self._layers:
            if layer.id in map_gl.GPU_LAYERS and layer.id != "airspace":
                continue
            if self.layer_visible(layer):
                lp.save()
                layer.paint(lp, x)
                lp.restore()
            elif not layer.enabled:
                lp.save()
                layer.paint_off(lp, x)
                lp.restore()
        x.gl_pass = None
        lp.end()
        self._layer_img, self._layer_x, self._layer_key = img, x, key
        self._layer_own = (self._lat, self._lon)
        self.perf.layer_renders += 1

    #: Ownship's halo while the radar is on (WXD4a): an opaque dark ring
    #: OUTSIDE the arrow, so it stands out on every radar colour (a yellow
    #: ownship on a 30 dBZ yellow cell had only its 1 px outline). A ring,
    #: never a filled underlay: the arrow's own fill (``symbol_color``, which
    #: a panel may set translucent) must not take on the halo's tint.
    _OWNSHIP_RADAR_HALO = QColor(0, 0, 0)

    @staticmethod
    def ownship_halo_ring(arrow, s):
        """The halo ring around ownship polygon *arrow* of size *s*: a band
        ``max(2, 0.15 s)`` px wide outside the outline, with the arrow's own
        area cut out of it."""
        body = QPainterPath()
        body.addPolygon(arrow)
        body.closeSubpath()
        stroker = QPainterPathStroker()
        stroker.setWidth(2.0 * max(2.0, 0.15 * s))
        stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        return stroker.createStroke(body).united(body).subtracted(body)

    def _radar_drawn(self):
        """True while the radar layer is enabled (WXD4a's ownship halo)."""
        return any(layer.id == "nexrad" and layer.enabled
                   for layer in self._layers)

    #: rail ink: an opaque light grey at rest (the status chip's white at
    #: its alpha, over a dark map), full white while a finger is on it.
    #: Opaque on purpose -- the dark halo is drawn first, and a translucent
    #: stroke over it would take on the halo's tint.
    _RAIL_REST = QColor(205, 205, 205)
    _RAIL_ACTIVE = QColor(255, 255, 255)
    _RAIL_HALO = QColor(0, 0, 0, 170)

    def _paint_zoom_rail(self, p):
        """The zoom rail (#205): a slim line with a tick per rung, + and -
        glyphs in the caps, a filled thumb at the range on screen and, while
        touched, the range in a larger font beside the thumb."""
        g = self.zoom_rail_geometry()
        if g is None:
            return
        w = float(self.width())
        x = g["x"]
        touch = g["touch"]
        lw = max(2.0, w * 0.004)
        tick = max(4.0, touch * 0.12)
        glyph = max(5.0, touch * 0.15)
        r = max(6.0, touch * 0.14)
        ink = self._RAIL_ACTIVE if self._rail_active else self._RAIL_REST

        path = QPainterPath()
        path.moveTo(x, g["y0"])
        path.lineTo(x, g["y1"])
        for i in range(len(g["ladder"])):
            y = self._rail_rung_y(g, i)
            path.moveTo(x - tick, y)
            path.lineTo(x + tick, y)
        for rect, vertical in ((g["plus"], True), (g["minus"], False)):
            c = rect.center()
            path.moveTo(c.x() - glyph, c.y())
            path.lineTo(c.x() + glyph, c.y())
            if vertical:
                path.moveTo(c.x(), c.y() - glyph)
                path.lineTo(c.x(), c.y() + glyph)

        p.save()
        p.setBrush(Qt.BrushStyle.NoBrush)
        halo = QPen(self._RAIL_HALO, lw + 3.0)
        halo.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(halo)
        p.drawPath(path)
        pen = QPen(ink, lw)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawPath(path)

        # Thumb: an opaque disc over the line. The halo is a ring OUTSIDE the
        # disc's edge, never an underlay, so the disc reads its own colour.
        ty = self._rail_thumb_y(g)
        p.setPen(QPen(self._RAIL_HALO, 2.0))
        p.drawEllipse(QPointF(x, ty), r + 1.0, r + 1.0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(ink))
        p.drawEllipse(QPointF(x, ty), r, r)

        if self._rail_active:
            f = QFont(self.font_family)
            f.setPixelSize(max(12, int(w * 0.045)))
            f.setBold(True)
            p.setFont(f)
            label = "%s NM" % map_layers.format_range_nm(self.range_nm)
            pad = 5.0
            bw = p.fontMetrics().horizontalAdvance(label) + 2 * pad
            bh = f.pixelSize() + 2 * pad
            if self.zoom_rail_side == "right":
                bx = g["claim"].left() - bw - 4.0
            else:
                bx = g["claim"].right() + 4.0
            box = QRectF(bx, ty - bh / 2.0, bw, bh)
            p.setBrush(QBrush(QColor(20, 20, 24, 225)))
            p.drawRoundedRect(box, 4.0, 4.0)
            p.setPen(QPen(self._RAIL_ACTIVE))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, label)
        p.restore()

    # --- the layer panel (DCLTR4) -------------------------------------------
    #: ForeFlight's convention (CAP-217 section 11 item 5): a filled key when
    #: the layer is on, an outline when off, and a dimmed fill when it is on
    #: but the declutter level hides it. All opaque: the panel is translucent
    #: and a translucent key would take on its tint.
    _TOGGLE_ON = QColor(30, 110, 210)
    _TOGGLE_HIDDEN = QColor(30, 55, 88)
    _TOGGLE_OFF_LINE = QColor(120, 120, 120)

    def layer_panel_geometry(self):
        """The LAYERS key and, while the panel is open, a rect per toggle,
        or None when ``layer_panel`` is off. ``{"key": QRectF, "panel":
        QRectF | None, "toggles": [(layer, QRectF)]}``. The key sits at the
        bottom left; the panel opens above it in as many columns as the
        height needs, every key touch-sized."""
        if not self.layer_panel:
            return None
        fs, btn_h, pad = self._ui_metrics()
        f = QFont(self.font_family)
        f.setPixelSize(fs)
        fm = QFontMetricsF(f)
        h = float(self.height())
        key_w = max(btn_h * 1.8, fm.horizontalAdvance("LAYERS") + 4 * pad)
        key = QRectF(pad, h - btn_h - pad, key_w, btn_h)
        out = {"key": key, "panel": None, "toggles": []}
        layers = self.pilot_toggle_layers()
        if not self._layer_panel_open or not layers:
            return out
        tag_w = fm.horizontalAdvance("DCLTR") + 2 * pad
        col_w = max(btn_h * 2.6, max(fm.horizontalAdvance(la.label.upper())
                                     for la in layers) + tag_w + 3 * pad)
        chip_h = max(9, int(self.width() * 0.03)) + 6
        top = 4.0 + 2.0 * chip_h                 # under the status chip
        avail = key.top() - pad - top - 2 * pad
        rows = max(1, min(len(layers), int((avail + pad) // (btn_h + pad))))
        cols = -(-len(layers) // rows)
        rows = -(-len(layers) // cols)
        # A narrow map squeezes the columns rather than run off the edge.
        col_w = min(col_w, (float(self.width()) - (cols + 2) * pad) / cols)
        pw = cols * col_w + (cols + 1) * pad
        ph = rows * btn_h + (rows + 1) * pad
        panel = QRectF(pad, key.top() - pad - ph, pw, ph)
        out["panel"] = panel
        for i, layer in enumerate(layers):
            c, r = divmod(i, rows)
            out["toggles"].append((layer, QRectF(
                panel.left() + pad + c * (col_w + pad),
                panel.top() + pad + r * (btn_h + pad), col_w, btn_h)))
        return out

    def layer_key_rect(self):
        """The LAYERS key's rect while the map draws it, else None: off
        with ``layer_panel``, hidden while a pointer banner holds the bottom
        of the map. The ND option list stacks on it (NDLYR1)."""
        g = self.layer_panel_geometry()
        if g is None or self._pointer is not None:
            return None
        return g["key"]

    def _paint_layer_panel(self, p):
        """The LAYERS key (hidden while a pointer banner holds the bottom of
        the map) and, while open, the panel of one-tap toggles."""
        if self.layer_key_rect() is None:
            return
        g = self.layer_panel_geometry()
        fs, _btn_h, pad = self._ui_metrics()
        f = QFont(self.font_family)
        f.setPixelSize(fs)
        f.setBold(True)
        p.save()
        p.setFont(f)
        if g["panel"] is not None:
            self._panel(p, g["panel"])
            # The panel swallows taps between its keys.
            self._ui_targets.append((QRectF(g["panel"]), lambda: None))
            for layer, rect in g["toggles"]:
                self._paint_toggle(p, rect, layer, pad)
                self._ui_targets.append(
                    (QRectF(rect), lambda lid=layer.id: self.set_layer(lid)))
        key = g["key"]
        opened = g["panel"] is not None
        p.setPen(QPen(QColor(200, 200, 200) if opened
                      else QColor(150, 150, 150), 1))
        p.setBrush(QBrush(QColor(70, 70, 80) if opened
                          else QColor(45, 45, 52)))
        p.drawRoundedRect(key, 4.0, 4.0)
        p.setPen(QPen(QColor(255, 255, 255)))
        p.drawText(key, Qt.AlignmentFlag.AlignCenter, "LAYERS")
        self._ui_targets.append((QRectF(key), self.toggle_layer_panel))
        p.restore()

    def _paint_toggle(self, p, rect, layer, pad):
        """One toggle: filled when on, dimmed with a DCLTR tag when on but
        the level hides it, an outline when off."""
        hidden = self.layer_hidden_by_declutter(layer)
        if layer.enabled:
            fill = self._TOGGLE_HIDDEN if hidden else self._TOGGLE_ON
            p.setPen(QPen(fill.lighter(140), 1))
            p.setBrush(QBrush(fill))
            text = QColor(170, 170, 170) if hidden else QColor(255, 255, 255)
        else:
            p.setPen(QPen(self._TOGGLE_OFF_LINE, 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            text = QColor(150, 150, 150)
        p.drawRoundedRect(rect, 4.0, 4.0)
        p.setPen(QPen(text))
        inner = rect.adjusted(2 * pad, 0, -2 * pad, 0)
        p.drawText(inner, Qt.AlignmentFlag.AlignLeft
                   | Qt.AlignmentFlag.AlignVCenter, layer.label.upper())
        if hidden:
            p.drawText(inner, Qt.AlignmentFlag.AlignRight
                       | Qt.AlignmentFlag.AlignVCenter, "DCLTR")

    # --- FP10 pointer / banner / chooser painting ---------------------------
    _TYPE_LABEL = {"airport": "APT", "vor": "VOR", "ndb": "NDB", "fix": "FIX",
                   "user": "USER", "map": "MAP"}
    _POINTER_COLOR = QColor(0, 255, 255)

    def _magvar(self):
        """``MAGVAR`` (positive west, MAG = TRUE + VAR), or None if the
        gateway does not publish it, or it holds NaN or inf (NANDISP1)."""
        try:
            var = float(fix.db.get_item("MAGVAR").value or 0.0)
        except (KeyError, TypeError, ValueError):
            return None
        return None if non_finite(var) else var

    @staticmethod
    def _fmt_dm(lat, lon):
        def part(v, pos, neg, width):
            hemi = pos if v >= 0 else neg
            v = abs(v)
            d = int(v)
            return "%0*d %05.2f%s" % (width, d, (v - d) * 60.0, hemi)
        return "%s %s" % (part(lat, "N", "S", 2), part(lon, "E", "W", 3))

    def pointer_banner_text(self):
        """``(title, info)`` for the banner -- what it is, then bearing and
        distance from present position, elevation if the terrain layer can
        answer, and a navaid's frequency."""
        wp = self.pointer_waypoint()
        if wp is None:
            return "", ""
        if wp.type == "map" and wp.id == MAPWPT_ID:
            title = "MAP POINT  " + self._fmt_dm(wp.lat, wp.lon)
        else:
            title = "%s  %s" % (wp.id, self._TYPE_LABEL.get(wp.type, wp.type.upper()))
        brg = fp_geo.initial_bearing(self._lat, self._lon, wp.lat, wp.lon)
        var = self._magvar()
        if var is None:
            brg_txt = heading_text(brg, "°T")
        else:
            brg_txt = heading_text(brg + var)
        dist = fp_geo.distance_nm(self._lat, self._lon, wp.lat, wp.lon)
        info = "%s  %s NM" % (brg_txt, ("%.1f" % dist) if dist < 100 else "%d" % round(dist))
        elev = self._pointer.get("elev_ft") if self._pointer else None
        if elev is not None:
            info += "  ELEV %d FT" % int(round(elev))
        if wp.freq:
            info += "  " + wp.freq
        return title, info

    def _ui_metrics(self):
        w, h = self.width(), self.height()
        fs = max(11, int(min(w, h) * 0.035))
        btn_h = max(36.0, min(64.0, h * 0.08))   # touch-sized soft keys
        return fs, btn_h, 6.0

    def _paint_pointer(self, p, x):
        ptr = self._pointer
        if ptr is not None:
            c = x.to_screen(ptr["lat"], ptr["lon"])
            pen = QPen(self._POINTER_COLOR)
            pen.setWidthF(2.0)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            r = HIT_TOL_PX
            p.drawEllipse(c, r, r)
            p.drawLine(QPointF(c.x() - 1.6 * r, c.y()), QPointF(c.x() - 0.5 * r, c.y()))
            p.drawLine(QPointF(c.x() + 0.5 * r, c.y()), QPointF(c.x() + 1.6 * r, c.y()))
            p.drawLine(QPointF(c.x(), c.y() - 1.6 * r), QPointF(c.x(), c.y() - 0.5 * r))
            p.drawLine(QPointF(c.x(), c.y() + 0.5 * r), QPointF(c.x(), c.y() + 1.6 * r))
            if ptr["choosing"]:
                self._paint_chooser(p)
            else:
                self._paint_banner(p)
        if self._toast:
            self._paint_toast(p)

    def _panel(self, p, rect):
        p.setPen(QPen(QColor(90, 90, 90), 1))
        p.setBrush(QBrush(QColor(20, 20, 24, 225)))
        p.drawRoundedRect(rect, 6.0, 6.0)

    def _soft_key(self, p, rect, label, cb, enabled=True):
        p.setPen(QPen(QColor(150, 150, 150) if enabled else QColor(70, 70, 70), 1))
        p.setBrush(QBrush(QColor(45, 45, 52) if enabled else QColor(30, 30, 34)))
        p.drawRoundedRect(rect, 4.0, 4.0)
        p.setPen(QPen(QColor(255, 255, 255) if enabled else QColor(100, 100, 100)))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)
        if enabled:
            self._ui_targets.append((QRectF(rect), cb))

    def _paint_banner(self, p):
        w, h = self.width(), self.height()
        fs, btn_h, pad = self._ui_metrics()
        line_h = fs * 1.35
        bh = pad + 2 * line_h + pad + btn_h + pad
        panel = QRectF(pad, h - bh - pad, w - 2 * pad, bh)
        self._panel(p, panel)
        # The banner swallows taps: a tap on its body must not count as a
        # "second tap away" and close it.
        self._ui_targets.append((QRectF(panel), lambda: None))
        title, info = self.pointer_banner_text()
        f = QFont(self.font_family)
        f.setPixelSize(fs)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QPen(self._POINTER_COLOR))
        tx = panel.x() + pad
        tw = panel.width() - 2 * pad
        p.drawText(QRectF(tx, panel.y() + pad, tw, line_h),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QPen(QColor(235, 235, 235)))
        p.drawText(QRectF(tx, panel.y() + pad + line_h, tw, line_h),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, info)
        bus = self._flightplan_bridge() is not None
        keys = (("DIRECT TO", self.banner_direct_to, bus, 1.25),
                ("INSERT", self.banner_insert, bus, 1.0),
                ("CREATE WPT", self.banner_create_wpt, True, 1.25),
                ("INFO", self.banner_info, True, 0.85),
                ("X", self.clear_pointer, True, 0.6))
        if self.pointer_adf_khz() is not None:
            # ADF3: an NDB the ADF can tune offers TUNE ADF.
            keys = keys[:-2] + (("TUNE ADF", self.banner_tune_adf, True, 1.25),) + keys[-2:]
        if kiosk.locked():
            # DEMO4: a demo kiosk keeps the read-only keys only (brief 6.2).
            keys = tuple(k for k in keys if k[0] in ("INFO", "X"))
        total = sum(k[3] for k in keys)
        gap = pad
        unit = (tw - gap * (len(keys) - 1)) / total
        bf = QFont(self.font_family)
        bf.setPixelSize(max(10, min(fs, int(btn_h * 0.36))))
        p.setFont(bf)
        bx = tx
        by = panel.bottom() - pad - btn_h
        for label, cb, enabled, weight in keys:
            r = QRectF(bx, by, unit * weight, btn_h)
            self._soft_key(p, r, label, cb, enabled)
            bx += unit * weight + gap

    def _paint_chooser(self, p):
        w, h = self.width(), self.height()
        fs, btn_h, pad = self._ui_metrics()
        objs = self._pointer["objects"][:_CHOOSER_MAX]
        row_h = btn_h
        line_h = fs * 1.35
        n = len(objs) + 1            # + CANCEL
        ch = pad + line_h + n * (row_h + pad) + pad
        ch = min(ch, h - 2 * pad)
        panel = QRectF(pad, h - ch - pad, w - 2 * pad, ch)
        self._panel(p, panel)
        self._ui_targets.append((QRectF(panel), lambda: None))
        f = QFont(self.font_family)
        f.setPixelSize(fs)
        p.setFont(f)
        p.setPen(QPen(self._POINTER_COLOR))
        tx = panel.x() + pad
        tw = panel.width() - 2 * pad
        p.drawText(QRectF(tx, panel.y() + pad, tw, line_h),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   "%d OBJECTS HERE - SELECT ONE" % len(self._pointer["objects"]))
        y = panel.y() + pad + line_h + pad
        for wp in objs:
            dist = fp_geo.distance_nm(self._lat, self._lon, wp.lat, wp.lon)
            label = "%s   %s   %.1f NM" % (
                wp.id, self._TYPE_LABEL.get(wp.type, wp.type.upper()), dist)
            self._soft_key(p, QRectF(tx, y, tw, row_h), label,
                           lambda wp=wp: self.choose(wp))
            y += row_h + pad
        self._soft_key(p, QRectF(tx, y, tw, row_h), "CANCEL", self.clear_pointer)

    def _paint_toast(self, p):
        w, h = self.width(), self.height()
        fs, btn_h, pad = self._ui_metrics()
        f = QFont(self.font_family)
        f.setPixelSize(fs)
        p.setFont(f)
        tw = p.fontMetrics().horizontalAdvance(self._toast) + 4 * pad
        r = QRectF((w - tw) / 2.0, h * 0.12, tw, fs * 1.8)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor(20, 20, 24, 225)))
        p.drawRoundedRect(r, 4.0, 4.0)
        p.setPen(QPen(self._POINTER_COLOR))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self._toast)

    def _paint_perf_overlay(self, p):
        """map_perf_overlay: true (dev only) -- a small bottom-left stats
        chip so a bench run can be eyeballed without grepping the log
        (brief section 4)."""
        p50, p95, _mx, n = self.perf.paint_ms.stats()
        gp = self.perf.probe.stats()
        lines = [
            "paint p50/p95 %.1f/%.1f ms (n=%d)" % (p50, p95, n),
            "gui gap p95 %.1f ms >%dms:%d" % (
                gp["p95_ms"], int(self.perf.probe.gap_warn_ms),
                gp["over_count"]),
        ]
        if self.perf.settle_latency_ms is not None:
            lines.append("settle %.0f ms" % self.perf.settle_latency_ms)
        f = QFont(self.font_family)
        f.setPixelSize(max(8, int(self.width() * 0.022)))
        p.setFont(f)
        pad = 4.0
        lh = f.pixelSize() + 3
        bw = max(p.fontMetrics().horizontalAdvance(s) for s in lines) \
            + 2 * pad
        bh = lh * len(lines) + 2 * pad
        box = QRectF(6.0, self.height() - bh - 6.0, bw, bh)
        # The most these lines can fill, every number at 8 digits and the
        # settle line shown: what an ownship-only repaint must cover of the
        # chip (_ownship_dirty_region).
        widest = max(p.fontMetrics().horizontalAdvance(
            re.sub(r"[0-9.]+", "8888888.8", s))
            for s in lines + ["settle 0 ms"]) + 2 * pad
        tallest = lh * 3 + 2 * pad
        self._perf_chip_rect = QRectF(box.x(), self.height() - tallest - 6.0,
                                      max(bw, widest), max(bh, tallest))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor(20, 20, 20, 170)))
        p.drawRoundedRect(box, 4.0, 4.0)
        p.setPen(QPen(QColor(120, 255, 120)))
        for i, s in enumerate(lines):
            p.drawText(QRectF(box.x() + pad, box.y() + pad + i * lh,
                              bw - 2 * pad, lh),
                       Qt.AlignmentFlag.AlignLeft, s)

    def _init_live_bindings_once(self):
        self.init_live_bindings(self._live_binding_specs())
