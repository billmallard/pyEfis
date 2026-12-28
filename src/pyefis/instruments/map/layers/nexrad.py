#  SPDX-License-Identifier: GPL-2.0-or-later
"""FIS-B NEXRAD radar on the moving map (WXD4, CAP-402, billmallard/pyEfis#656).

The gateway holds the mosaic and owns its age (fix-gateway GDL3: a block is
old 30 minutes after its image's observation time, and an old block is
never sent). This layer asks for the blocks in its window with the netfix
box request ``@xnexrad`` (WXD3, through :mod:`pyefis.weather_client`) and
draws what comes back. It computes no block's age. Requirements are
WX-RADAR-001 to WX-RADAR-015 in ``docs/weather_radar_spec.md``; the hazard
row is WX-2 in ``docs/safety/fha_avionics_stack.md``.

Same contract as the roads layer: a worker renders a NORTH-UP transparent
image of the snapped window, and ``paint()`` only rotate-blits it. The
worker asks the gateway again every ``nexrad_refresh_s``; it re-rasterises
only when the window key moves or the reply's blocks change (WX-RADAR-009),
so a still mosaic costs one small request per refresh and no render.

Rasterising is numpy only: the window image is equirectangular about its
centre, so a pixel's latitude depends only on its row and its longitude
only on its column, and each block fills its pixel rectangle with one
fancy-indexed copy of its 4 x 32 bins. Blocks are laid down oldest image
first, so where the regional (63) and CONUS (64) products overlap, the
newer image wins, as the gateway's own store does per position. A CONUS
bin at level 0 ("no data") never covers an older block's bins.

Where no block says anything -- a CONUS "no data" bin with nothing under
it, or a position with no current block at all -- the image carries a faint
grey crosshatch, named "no radar data" in the legend (WXD4b, WX-RADAR-015):
a hole in the radar's coverage must not look like a gap in the weather. An
empty block and a regional level 0 are measured clear air and are not
hatched. With no picture to draw (no good reply yet, or none for three
refresh periods) the whole window is hatched.

Levels (fix-gateway ``doc/plugins/stratux.md``, *FIS-B NEXRAD*) are drawn in
four colours, green, yellow, red and magenta (Bill, 2026-11-28, on the
CAP-402 spec's recommendation), with the dBZ bands named in the legend:
level 2 (20-29 dBZ) green, 3 (30-39) yellow, 4 and 5 (40-49) red, 6 and 7
(50 and up) magenta. Levels 0 and 1 (below 20 dBZ) are not drawn. Joining
levels is a modified scaling, so it is described here and in the legend
(AIM 7-1-9 f.1(b)).
"""

import logging
import math
import threading
import time

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QImage, QPen

from pyefis import weather_client
from pyefis.instruments.ai.camera import M_PER_DEG_LAT
from pyefis.instruments.map.layers import (PollWorkerLayer, RenderHistory,
                                           blit_window_image,
                                           paint_window_images, range_bucket,
                                           register_layer)

log = logging.getLogger(__name__)

#: (first level, last level, colour, legend label), lowest band first.
BANDS = (
    (2, 2, QColor(0, 200, 0), "20"),
    (3, 3, QColor(255, 255, 0), "30"),
    (4, 5, QColor(255, 0, 0), "40"),
    (6, 7, QColor(255, 0, 255), "50+"),
)

#: opacity of the radar fill: the map under it stays readable.
FILL_ALPHA = 190


def _level_lut():
    lut = np.zeros(8, dtype=np.uint32)      # 0 = transparent
    for first, last, col, _label in BANDS:
        argb = (FILL_ALPHA << 24) | (col.red() << 16) | (col.green() << 8) \
            | col.blue()
        lut[first:last + 1] = argb
    return lut


#: level 0-7 -> non-premultiplied ARGB32 pixel
LEVEL_ARGB = _level_lut()

#: The no-coverage crosshatch: one-pixel grey lines on both diagonals,
#: HATCH_SPACING_PX apart, anchored to the ground so the pattern does not
#: jump when the window image is re-rendered about a new centre.
HATCH_COLOR = QColor(160, 160, 160)
HATCH_ALPHA = 150
HATCH_SPACING_PX = 10
HATCH_ARGB = np.uint32((HATCH_ALPHA << 24) | (HATCH_COLOR.red() << 16)
                       | (HATCH_COLOR.green() << 8) | HATCH_COLOR.blue())
NO_DATA_LABEL = "no radar data"

#: Without a good reply for this many refresh periods, the radar is not
#: drawn and the legend says NOT UPDATED (the weather page's WX-PAGE-014).
STALE_PERIODS = 3

CAVEAT = "Echoes may be older than shown"
LEGEND_COLOR = QColor(255, 255, 255)
ALERT_COLOR = QColor(255, 191, 0)

#: What the legend says for a request that failed, by client status.
STATUS_TEXT = {
    weather_client.NO_STORE: "NO FIS-B: no receiver on the gateway",
    weather_client.UNKNOWN_COMMAND: "NO RADAR: gateway too old",
    weather_client.NO_GATEWAY: "NO RADAR: no answer from gateway",
    weather_client.PROTOCOL_ERROR: "NO RADAR: answer not readable",
    weather_client.BAD_STATION: "NO RADAR: box refused",
}

#: failures that say the gateway has no radar at all: drop the picture now,
#: rather than hold it for the stale periods.
_DEFINITIVE = (weather_client.NO_STORE, weather_client.UNKNOWN_COMMAND)


def ddhhmmz(iso):
    """"2020-10-30T08:54:00Z" -> "300854Z", the weather page's form."""
    if not iso or len(iso) < 16 or iso[10] != "T":
        return iso or ""
    return "%s%s%sZ" % (iso[8:10], iso[11:13], iso[14:16])


def lost_line(source, reception):
    """The legend's lost-source banner, or None: "NO FIS-B: last uplink
    DDHHMMZ" for FIS-B, "NO NET WX: last fetch DDHHMMZ" for the internet
    source (WXNET2). *reception* is ``weather_client.reception``'s tuple."""
    _reported, lost, last = reception
    if not lost:
        return None
    banner, event = weather_client.lost_words(source)
    if last:
        return "%s: last %s %s" % (banner, event, ddhhmmz(last))
    return "%s: no %s" % (banner, event)


def tagged(word, source):
    """"RADAR" for FIS-B, "RADAR (NET)" for the internet source, an unknown
    source verbatim in the brackets (WXNET2)."""
    tag = weather_client.source_tag(source)
    return word if tag is None else "%s (%s)" % (word, tag)


def window_geometry(lat0, lon0, range_nm, w, cover_h, range_px):
    """``(n, mpp, half_m)``: the window image's side in px, its metres per
    px, and the ground half side in metres -- the roads layer's geometry,
    so the radar registers with the layers under it."""
    px_per_m = max(1.0, range_px) / max(1.0, range_nm * 1852.0)
    half_diag_m = 0.5 * math.hypot(w, cover_h) / px_per_m * 1.25
    n = int(min(1024, max(64, 2 * half_diag_m * px_per_m)))
    return n, 2 * half_diag_m / n, half_diag_m


def window_box(lat0, lon0, half_m):
    """``(south, west, north, east)`` in degrees round the window."""
    dlat = half_m / M_PER_DEG_LAT
    dlon = half_m / (M_PER_DEG_LAT * max(0.01, math.cos(math.radians(lat0))))
    south = max(-89.9, lat0 - dlat)
    north = min(89.9, lat0 + dlat)
    west = (lon0 - dlon + 180.0) % 360.0 - 180.0
    east = (lon0 + dlon + 180.0) % 360.0 - 180.0
    return south, west, north, east


def box_inside(inner, outer):
    """True when box *inner* lies inside *outer* (neither across 180)."""
    if inner[1] > inner[3] or outer[1] > outer[3]:
        return False
    return (inner[0] >= outer[0] and inner[2] <= outer[2]
            and inner[1] >= outer[1] and inner[3] <= outer[3])


_LEVEL_DIGITS = set("01234567")


def drawable_blocks(reply):
    """The reply's blocks this layer may draw: state ``current`` only (an
    old or unknown state is never drawn, WX-RADAR-004), with readable
    edges. Returned oldest image first, CONUS before regional at the same
    time, the order they are laid down in."""
    out = []
    for b in (reply or {}).get("blocks") or ():
        if not isinstance(b, dict) or b.get("state") != "current":
            continue
        try:
            n, s = float(b["north"]), float(b["south"])
            wst, e = float(b["west"]), float(b["east"])
            product = int(b["product"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (n > s and e > wst):
            continue
        bins = b.get("bins")
        if bins is not None and (not isinstance(bins, str) or len(bins) != 128
                                 or not set(bins) <= _LEVEL_DIGITS):
            continue
        out.append((str(b.get("observed") or ""), 0 if product == 64 else 1,
                    n, s, wst, e, product, bins))
    out.sort(key=lambda t: (t[0], t[1]))
    return out


def blocks_signature(reply):
    """What a re-render depends on in a reply: its blocks' identity, time
    and bins. ``sequence`` alone is not enough: a block that goes old drops
    out of the reply before the store's purge moves the sequence."""
    return hash(tuple((t[0], t[6], t[2], t[4], t[7])
                      for t in drawable_blocks(reply)))


def rasterize(blocks, lat0, lon0, n, mpp, conus_no_data=True):
    """``(levels, drawn, no_data)`` for *blocks* in the north-up window of
    side *n* px at *mpp* metres per px about ``(lat0, lon0)``: the level
    grid (n x n uint8, row 0 north), the observation times of the blocks
    drawn -- those that own at least one pixel of the finished image (a
    block a newer one covers entirely is not drawn) -- and the n x n bool
    grid of pixels no block speaks for. An empty block is drawn: it says
    no precipitation there.

    A pixel has no data when no block covers it, or only a CONUS bin at
    level 0 does (WX-RADAR-015). With *conus_no_data* False (a source whose
    CONUS level 0 is not only "no data", see ``NexradLayer._render``) such
    a bin is not hatched; it still never covers another block's bins."""
    levels = np.zeros((n, n), dtype=np.uint8)
    owner = np.full((n, n), -1, dtype=np.int32)
    spoken = np.zeros((n, n), dtype=bool)   # CONUS level 0 read as clear
    half = (n - 1) / 2.0
    ppd_lat = M_PER_DEG_LAT / mpp
    ppd_lon = M_PER_DEG_LAT * math.cos(math.radians(lat0)) / mpp
    # pixel centres: x = i + 0.5 in image coordinates
    centres = np.arange(n, dtype=np.float64) + 0.5
    lat_px = lat0 - (centres - half) / ppd_lat          # falls with the row
    lon_px = lon0 + (centres - half) / ppd_lon          # rises with the column
    for k, (_observed, _order, north, south, west, east, product, bins) \
            in enumerate(blocks):
        # rows whose centre lies in (south, north], columns in [west, east)
        j0 = max(0, int(math.ceil((lat0 - north) * ppd_lat + half - 0.5)))
        j1 = min(n, int(math.ceil((lat0 - south) * ppd_lat + half - 0.5)))
        i0 = max(0, int(math.ceil((west - lon0) * ppd_lon + half - 0.5)))
        i1 = min(n, int(math.ceil((east - lon0) * ppd_lon + half - 0.5)))
        if j1 <= j0 or i1 <= i0:
            continue
        if bins is None:
            # radar coverage and no precipitation: clears an older image
            levels[j0:j1, i0:i1] = 0
            owner[j0:j1, i0:i1] = k
            continue
        grid = np.frombuffer(bins.encode(), dtype=np.uint8).reshape(4, 32) - 48
        r = np.clip(((north - lat_px[j0:j1]) * (4.0 / (north - south)))
                    .astype(np.int64), 0, 3)
        c = np.clip(((lon_px[i0:i1] - west) * (32.0 / (east - west)))
                    .astype(np.int64), 0, 31)
        patch = grid[r[:, None], c[None, :]]
        if product == 64:
            # CONUS level 0 is "no data": it leaves what is under it
            take = patch != 0
            if not conus_no_data:
                spoken[j0:j1, i0:i1] = True
            levels[j0:j1, i0:i1] = np.where(take, patch, levels[j0:j1, i0:i1])
            owner[j0:j1, i0:i1] = np.where(take, k, owner[j0:j1, i0:i1])
        else:
            levels[j0:j1, i0:i1] = patch
            owner[j0:j1, i0:i1] = k
    drawn = [blocks[k][0] for k in np.unique(owner) if k >= 0]
    return levels, drawn, (owner < 0) & ~spoken


def hatch_lines(lat0, lon0, n, mpp):
    """The crosshatch's lines over the window (n x n bool, row 0 north).

    A pixel's place in the pattern is counted in *mpp* steps of ground from
    the whole degree nearest the window's centre, so a line stays on the
    same ground while the centre moves and the window is re-rendered; it
    shifts only when the centre crosses a half degree. Columns are counted
    at that degree's scale, not the window's, which differ by under 2%: a
    line skips or doubles a pixel at most every 60 columns or so."""
    half = (n - 1) / 2.0
    lat_ref, lon_ref = round(lat0), round(lon0)
    ppd_lat = M_PER_DEG_LAT / mpp
    ppd_lon = M_PER_DEG_LAT * math.cos(math.radians(lat0)) / mpp
    ppd_ref = M_PER_DEG_LAT * math.cos(math.radians(lat_ref)) / mpp
    centres = np.arange(n, dtype=np.float64) + 0.5 - half
    lat_px = lat0 - centres / ppd_lat
    lon_px = lon0 + centres / ppd_lon
    # rounded, not floored: on a whole-degree centre the counts fall on
    # integers, where a floor flips with the last bit of the float
    rows = np.floor((lat_ref - lat_px) * ppd_lat + 0.5).astype(np.int64)
    cols = np.floor((lon_px - lon_ref) * ppd_ref + 0.5).astype(np.int64)
    return _hatch(rows, cols)


def _hatch(rows, cols):
    r, c = rows[:, None], cols[None, :]
    s = HATCH_SPACING_PX
    return ((r + c) % s == 0) | ((r - c) % s == 0)


def hatch_swatch(side):
    """The legend's "no radar data" swatch: the map's crosshatch, *side* px
    square."""
    side = max(1, int(side))
    idx = np.arange(side, dtype=np.int64)
    return levels_image(np.zeros((side, side), dtype=np.uint8),
                        _hatch(idx, idx))


def levels_image(levels, hatched=None):
    """A QImage (ARGB32) of a level grid in the radar colours, with the
    no-coverage crosshatch on the pixels *hatched* (bool grid) marks."""
    argb = LEVEL_ARGB[levels]
    if hatched is not None:
        argb[hatched] = HATCH_ARGB
    argb = np.ascontiguousarray(argb)
    h, w = argb.shape
    img = QImage(argb.data, w, h, 4 * w, QImage.Format.Format_ARGB32)
    return img.copy()                       # own the pixels, not numpy's


@register_layer
class NexradLayer(PollWorkerLayer):
    id = "nexrad"
    label = "Radar"
    z = 12                      # over terrain, rivers and roads; under the nav layers
    default_on = False
    declutter_level = 0         # DCLTR1: weather is a threat, never hidden

    def __init__(self):
        super().__init__()
        self.refresh_s = 15.0
        self.control = False
        self._request_fn = weather_client.request_nexrad
        self._lock = threading.Lock()
        self._img = None              # (QImage, key, meta)
        self._blank = False           # _img is the all-hatched no-picture image
        self._history = RenderHistory()
        self._job = None
        # the last good reply: (box, reply dict, monotonic time, signature)
        self._reply = None
        # the legend's snapshot (see _publish_status)
        self._status = {"result": None, "ok_t": None, "oldest": None,
                        "truncated": False, "drawn": 0, "held": None,
                        "source": weather_client.FISB,
                        "reception": (False, False, None)}

    def configure(self, owner):
        self._owner = owner
        try:
            self.refresh_s = max(1.0, float(getattr(owner, "nexrad_refresh_s", 15.0)))
        except (TypeError, ValueError):
            self.refresh_s = 15.0
        self.control = bool(getattr(owner, "nexrad_control", False))

    def on_toggle(self, on):
        super().on_toggle(on)
        if on:
            self._wake.set()

    # --- window key: the roads layer's ------------------------------------
    @staticmethod
    def _key(x):
        span_m = x.range_nm * 1852.0 * 2.0
        snap = span_m * 0.15
        return (round(x.lat0 * M_PER_DEG_LAT / snap),
                round(x.lon0 * M_PER_DEG_LAT / snap),
                range_bucket(x.range_nm), round(x.w), round(x.cover_h),
                round(x.range_px))

    def stale(self, now=None):
        """True when no good reply came for STALE_PERIODS refresh periods,
        or a failure said the gateway has no radar: nothing is drawn."""
        st = self._status
        if st["ok_t"] is None:
            return True
        res = st["result"]
        if res is not None and res in _DEFINITIVE:
            return True
        now = time.monotonic() if now is None else now
        return now - st["ok_t"] > STALE_PERIODS * self.refresh_s

    def is_settled(self, x):
        if self.stale():
            return True             # nothing to draw, nothing to wait for
        with self._lock:
            img = self._img
        return img is not None and img[1] == self._key(x)

    def paint(self, p, x):
        key = self._key(x)
        with self._lock:
            img, blank = self._img, self._blank
        if not getattr(x, "defer_render", False):
            self._request(key, x)
        if img is None:
            return
        if blank:
            # no picture: hatched all over, never backed by an older image,
            # which would bring its echoes back
            blit_window_image(p, x, img, smooth=False)
            return
        if self.stale():
            return                  # the worker is about to hatch it all
        paint_window_images(p, x, img, self._history, key, smooth=False)

    # --- the worker ---------------------------------------------------------
    def _request(self, key, x):
        job = (key, x.lat0, x.lon0, x.range_nm, x.w, x.cover_h, x.range_px)
        with self._lock:
            if self._job is not None and self._job[0] == key:
                return
            self._job = job
            perf = getattr(self._owner, "perf", None)
            if perf is not None:
                perf.layer(self.id).jobs_requested += 1
            self._start_worker()
        self._wake.set()

    def _poll_state(self):
        # Repaint only when what the map shows moved: a new image, a new
        # legend, or the radar going stale. A still mosaic costs nothing.
        return {"rendered": None, "last_try": None, "shown": None}

    def _step(self, state):
        """One pass of the worker: ask the gateway when the refresh is due
        or the window left the last reply's box, and render when the key or
        the blocks changed. *state* carries ``rendered`` (the image's key
        and blocks), ``last_try`` and ``shown`` (the legend and staleness
        last drawn) between passes. True when the map must repaint."""
        if not self.enabled:
            return False
        with self._lock:
            job = self._job
        if job is None:
            return False
        last_try = state["last_try"]
        key, lat0, lon0, range_nm, w, cover_h, range_px = job
        n, mpp, half_m = window_geometry(lat0, lon0, range_nm, w, cover_h,
                                         range_px)
        box = window_box(lat0, lon0, half_m)
        now = time.monotonic()
        reply = self._reply
        due = last_try is None or now - last_try >= self.refresh_s
        covered = (reply is not None and box_inside(box, reply[0])
                   and not reply[1].get("truncated"))
        if due or not covered:
            state["last_try"] = now
            self._fetch(box)
            reply = self._reply
        changed = False
        # stale: no position has a current block, so the whole window is
        # hatched (WX-RADAR-015)
        want = (key, None) if self.stale() else (key, reply[3])
        if want != state["rendered"]:
            self._render(job, None if want[1] is None else reply, n, mpp)
            state["rendered"] = want
            changed = True
        shown = (self.stale(), tuple(self.legend_lines()))
        if shown != state["shown"]:
            state["shown"] = shown
            changed = True
        return changed

    def _fetch(self, box):
        result = self._request_fn(*box)
        now = time.monotonic()
        if result.ok:
            reply = result.reply
            self._reply = (box, reply, now, blocks_signature(reply))
            held = reply.get("held")
            self._publish_status(result=weather_client.OK, ok_t=now,
                                 truncated=bool(reply.get("truncated")),
                                 held=held if type(held) is int else None,
                                 source=result.source,
                                 reception=weather_client.reception(reply))
        else:
            log.info("map nexrad: %s (%s)", result.status, result.detail)
            self._publish_status(result=result.status)

    def _render(self, job, reply, n, mpp):
        perf = getattr(self._owner, "perf", None)
        ls = perf.layer(self.id) if perf is not None else None
        if ls is not None:
            ls.jobs_started += 1
        t0 = time.perf_counter()
        key, lat0, lon0 = job[0], job[1], job[2]
        if reply is None:
            blocks, conus_no_data = (), True
        else:
            blocks = drawable_blocks(reply[1])
            # The internet source's CONUS level 0 is also its clear air
            # inside the image (fix-gateway wx_online: IEM's missing value
            # is both), so there it is not hatched; FIS-B's is "no data".
            conus_no_data = (weather_client.reply_source(reply[1])
                             != weather_client.INTERNET)
        levels, drawn, no_data = rasterize(blocks, lat0, lon0, n, mpp,
                                           conus_no_data=conus_no_data)
        img = levels_image(levels, no_data & hatch_lines(lat0, lon0, n, mpp))
        with self._lock:
            superseded = self._job != job
            self._img = (img, key, (lat0, lon0, mpp))
            self._blank = reply is None
        if reply is not None:
            self._history.add(self._img)
            self._publish_status(oldest=min(drawn) if drawn else None,
                                 drawn=len(drawn))
        if ls is not None:
            ls.record_render_ms((time.perf_counter() - t0) * 1000.0)
            ls.jobs_published += 1
            if superseded:
                ls.jobs_superseded += 1

    def _publish_status(self, **changes):
        # a new dict, swapped whole: paint reads it without the lock
        st = dict(self._status)
        st.update(changes)
        self._status = st

    # --- legend and toggle (drawn every frame, over the layer image) -------
    def legend_lines(self, now=None):
        """The legend's text lines as ``(text, colour)``, top to bottom,
        without the colour key (WX-RADAR-005 to -008)."""
        st = self._status
        lines = []
        res = st["result"]
        if res is None:
            return [("RADAR: waiting for gateway", LEGEND_COLOR)]
        if res != weather_client.OK and (res in _DEFINITIVE or st["ok_t"] is None):
            return [(STATUS_TEXT.get(res, "NO RADAR"), ALERT_COLOR)]
        if self.stale(now):
            return [("RADAR NOT UPDATED", ALERT_COLOR),
                    (STATUS_TEXT.get(res, "NO RADAR"), ALERT_COLOR)]
        lost = lost_line(st["source"], st["reception"])
        if lost:
            lines.append((lost, ALERT_COLOR))
        # A source other than FIS-B is named on the RADAR line (WXNET2):
        # labelled, never locked out.
        radar = tagged("RADAR", st["source"])
        if st["oldest"]:
            lines.append(("%s %s" % (radar, ddhhmmz(st["oldest"])), LEGEND_COLOR))
            lines.append((CAVEAT, LEGEND_COLOR))
        elif st["held"] == 0:
            # the gateway holds no current block anywhere: before its first
            # image (up to 15 minutes, AIM table 7-1-3), or after every
            # block has aged out
            lines.append(("%s: waiting for radar" % radar, LEGEND_COLOR))
        else:
            lines.append(("%s: no blocks in view" % radar, LEGEND_COLOR))
        if st["truncated"]:
            lines.append(("PARTIAL: zoom in for all", ALERT_COLOR))
        return lines

    def toggle(self):
        owner = self._owner
        if owner is not None and hasattr(owner, "set_layer"):
            owner.set_layer(self.id)
        else:
            self.on_toggle(not self.enabled)

    def paint_overlay(self, p, x, targets):
        """The legend while the radar is on, and with ``nexrad_control`` a
        RADAR OFF key while it is off; either box toggles the layer."""
        if not self.enabled and not self.control:
            return
        fs = max(9, int(x.w * 0.022))
        f = QFont(x.font_family)
        f.setPixelSize(fs)
        fm = QFontMetricsF(f)
        lh = fm.height()
        pad = max(3.0, fs * 0.35)
        if self.enabled:
            lines = self.legend_lines()
            sw = fs * 1.1
            key_w = sum(sw + 2 + fm.horizontalAdvance(b[3]) + pad
                        for b in BANDS) + fm.horizontalAdvance("dBZ")
            hatch_w = sw + 2 + fm.horizontalAdvance(NO_DATA_LABEL)
            width = max([fm.horizontalAdvance(t) for t, _ in lines]
                        + [key_w, hatch_w])
            height = lh * (len(lines) + 2)
        else:
            lines, width, height = [("RADAR OFF", QColor(170, 170, 170))], \
                fm.horizontalAdvance("RADAR OFF"), lh
        box = QRectF(x.w - width - 2 * pad - 6.0, x.h - height - 2 * pad - 6.0,
                     width + 2 * pad, height + 2 * pad)
        p.save()
        p.setFont(f)
        p.setPen(QPen(QColor(90, 90, 90), 1))
        p.setBrush(QBrush(QColor(20, 20, 24, 200)))
        p.drawRoundedRect(box, 4.0, 4.0)
        y = box.top() + pad
        for text, col in lines:
            p.setPen(QPen(col))
            p.drawText(QRectF(box.left() + pad, y, width, lh),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       text)
            y += lh
        if self.enabled:
            xk = box.left() + pad
            for _first, _last, col, label in BANDS:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QBrush(col))
                p.drawRect(QRectF(xk, y + (lh - sw) / 2.0, sw, sw))
                xk += sw + 2
                p.setPen(QPen(LEGEND_COLOR))
                p.drawText(QPointF(xk, y + fm.ascent() + (lh - fm.height()) / 2.0),
                           label)
                xk += fm.horizontalAdvance(label) + pad
            p.drawText(QPointF(xk, y + fm.ascent() + (lh - fm.height()) / 2.0),
                       "dBZ")
            y += lh
            xk = box.left() + pad
            sq = QRectF(xk, y + (lh - sw) / 2.0, sw, sw)
            p.drawImage(sq.topLeft(), hatch_swatch(sw))
            p.setPen(QPen(HATCH_COLOR, 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(sq)
            p.setPen(QPen(LEGEND_COLOR))
            p.drawText(QPointF(xk + sw + 2,
                               y + fm.ascent() + (lh - fm.height()) / 2.0),
                       NO_DATA_LABEL)
        p.restore()
        x.legend_floor = box.top()      # the category legend stacks above
        if self.control and targets is not None:
            targets.append((QRectF(box), self.toggle))
