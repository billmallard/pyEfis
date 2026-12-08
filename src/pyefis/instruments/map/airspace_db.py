#  SPDX-License-Identifier: GPL-2.0-or-later
"""Reader for the airspace pack (AIRSP4, CAP-204, billmallard/pyEfis#757).

The pack is makerplane-data's ``airspace`` kind: one ``airspaces`` table,
written by ``packtools/build/airspace_cifp.py`` (FAA CIFP section U, the
published ``airspace-conus``) and by the openAIP builder
(``packtools/build/airspace.py``), which define the same schema. One row is
one *sector*: Class B and C airspace is several rows of one designation,
each with its own floor and ceiling. Codes are openAIP's:

* ``icao_class`` ``1``/``2``/``3`` is Class B/C/D, ``8`` special use;
* ``type`` restricted ``1``, danger ``2``, prohibited ``3``, alert ``17``,
  warning ``18``, anything else ``0`` (MOA, ARINC "unspecified");
* a limit is a value, a unit (``1`` ft, ``6`` FL) and a reference (``0``
  GND/AGL, ``1`` MSL, ``2`` STD); ``UNLTD`` has no unit.

What the reader does with the source's conventions
(makerplane-data ``docs/airspace_cifp.md``):

* "Up to but not including" is written one foot below (a Class D to
  ``2999``); the label reads ``-30``, the chart's minus ceiling.
* Zero-height sectors (``properties_json.zero_height``) mark holes and are
  not airspace: the reader drops them.
* Sectors overlap and the lowest floor wins at a point, so a Class B outer
  shelf is a full disk under its inner sectors. Outlines draw as given (the
  rings a chart shows); a label is placed off the lower-floor sectors of its
  own airspace (:func:`label_point`).

Construction never raises (PACKRD1): a missing, truncated or wrong-kind
pack leaves ``ready`` False and every query empty. The geometry is read
once, on first use, by the layer's worker; queries after that are numpy
over the sector bounding boxes.
"""

from __future__ import annotations

import json
import logging
import math
import threading

import numpy as np

from pyefis.common.pack_reader import PackReader

log = logging.getLogger(__name__)

#: Drawing categories, one pen each (the conventional chart styles).
CLASS_B = "B"
CLASS_C = "C"
CLASS_D = "D"
#: special use drawn in blue: restricted, prohibited, warning, danger
SUA_BLUE = "SUA_BLUE"
#: special use drawn in magenta: MOA, alert, and the unspecified type
#: (SFRAs, flight-free zones)
SUA_MAGENTA = "SUA_MAGENTA"
CATEGORIES = (CLASS_B, CLASS_C, CLASS_D, SUA_BLUE, SUA_MAGENTA)

_CLASS_CATEGORY = {"1": CLASS_B, "2": CLASS_C, "3": CLASS_D}
_SUA_CLASS = "8"
#: openAIP type codes drawn blue (Aeronautical Chart User's Guide: P, R and
#: W areas share the blue hatched border; MOA and alert areas are magenta)
_SUA_BLUE_TYPES = frozenset({"1", "2", "3", "18"})

_FT, _FL = "1", "6"
_GND = "0"


def category(icao_class, type_):
    """The drawing category for a row's codes, or None for airspace this
    layer does not draw (Class A, E, F, G)."""
    icao_class = str(icao_class if icao_class is not None else "").strip()
    if icao_class in _CLASS_CATEGORY:
        return _CLASS_CATEGORY[icao_class]
    if icao_class == _SUA_CLASS:
        t = str(type_ if type_ is not None else "").strip()
        return SUA_BLUE if t in _SUA_BLUE_TYPES else SUA_MAGENTA
    return None


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def limit_text(value, unit, ref, ceiling):
    """A floor or ceiling as a chart prints it: hundreds of feet (``40``
    is 4,000 ft), ``SFC`` for the ground, ``FL180``, ``UNL``. A ceiling
    written one foot under a hundred is "up to but not including" and reads
    with a minus (``2999`` -> ``-30``); a floor one foot over reads as the
    hundred (``1001`` -> ``10``). A height above ground is in feet with
    ``AGL`` (``500 AGL``), as the chart's special-use tables print it.
    Empty when the value is missing or not a number."""
    if value is None:
        return ""
    if str(value).strip().upper() in ("UNLTD", "UNL", "UNLIMITED"):
        return "UNL"
    v = _number(value)
    if v is None:
        return ""
    unit = str(unit if unit is not None else _FT)
    ref = str(ref if ref is not None else "")
    if unit == _FL:
        return "FL%d" % int(round(v))
    v = int(round(v))
    if v == 0 and ref == _GND:
        return "SFC"
    minus = ""
    if ceiling and v % 100 == 99:
        v += 1
        minus = "-"
    elif v % 100 == 1:
        v -= 1
    if ref == _GND:
        return "%s%d AGL" % (minus, v)
    return "%s%d" % (minus, int(round(v / 100.0)))


def floor_ft(value, unit, ref):
    """A floor in feet, for ordering sectors of one airspace: the ground
    is 0, a flight level is hundreds of feet, unparseable sorts last."""
    if str(value).strip().upper() in ("UNLTD", "UNL"):
        return math.inf
    v = _number(value)
    if v is None:
        return math.inf
    if str(unit) == _FL:
        return v * 100.0
    return v


class Sector:
    """One drawable sector. ``rings`` are ``(lat, lon)`` float64 array pairs,
    the outer ring first, each closed (its last vertex equals its first)."""

    __slots__ = ("id", "name", "designation", "category", "floor_ft",
                 "floor_text", "ceiling_text", "rings", "bbox")

    def __init__(self, id_, name, designation, category_, floor,
                 floor_text, ceiling_text, rings):
        self.id = id_
        self.name = name or ""
        self.designation = designation or self.name
        self.category = category_
        self.floor_ft = floor
        self.floor_text = floor_text
        self.ceiling_text = ceiling_text
        self.rings = rings
        lat = rings[0][0]
        lon = rings[0][1]
        self.bbox = (float(lat.min()), float(lat.max()),
                     float(lon.min()), float(lon.max()))


def _ring_arrays(ring):
    """A ``[[lon, lat], ...]`` ring as a closed ``(lat, lon)`` array pair,
    or None if it has fewer than 3 points."""
    a = np.asarray(ring, dtype=np.float64)
    if a.ndim != 2 or a.shape[0] < 3 or a.shape[1] < 2:
        return None
    if a[0, 0] != a[-1, 0] or a[0, 1] != a[-1, 1]:
        a = np.vstack([a, a[:1]])
    return a[:, 1].copy(), a[:, 0].copy()      # GeoJSON is lon, lat


def _polygon_rings_fast(text):
    """The rings of a compact GeoJSON Polygon string, parsed by numpy in C
    (``json.loads`` plus a list-of-lists conversion cost most of the pack's
    load time); None when the text is not that simple shape."""
    if '"Polygon"' not in text:
        return None
    i, j = text.find("[[["), text.rfind("]]]")
    if i < 0 or j <= i:
        return None
    out = []
    for part in text[i + 3:j].split("]],[["):
        flat = np.array(part.replace("],[", ",").split(","), dtype=np.float64)
        if flat.size % 2:
            return None
        ring = _ring_arrays(flat.reshape(-1, 2))
        if ring is not None:
            out.append(ring)
    return out


def _rings(geometry_text):
    """The closed rings of a GeoJSON Polygon (or the first polygon of a
    MultiPolygon) as ``(lat, lon)`` arrays, or [] if unusable."""
    try:
        fast = _polygon_rings_fast(geometry_text)
    except (TypeError, ValueError, AttributeError):
        fast = None
    if fast is not None:
        return fast
    try:
        geom = json.loads(geometry_text)
    except (TypeError, ValueError):
        return []
    coords = geom.get("coordinates") if isinstance(geom, dict) else None
    kind = geom.get("type") if isinstance(geom, dict) else None
    if kind == "MultiPolygon" and coords:
        coords = coords[0]
    elif kind != "Polygon":
        return []
    out = []
    for ring in coords or ():
        try:
            pair = _ring_arrays(ring)
        except (TypeError, ValueError):
            continue
        if pair is not None:
            out.append(pair)
    return out


class AirspaceDB(PackReader):
    """Read-only access to an ``airspace`` pack."""

    TABLES = ("airspaces",)
    KINDS = ("airspace",)

    _COLUMNS = ("id, name, type, icao_class, lower_limit, lower_limit_unit, "
                "lower_limit_reference, upper_limit, upper_limit_unit, "
                "upper_limit_reference, geometry")

    def __init__(self, path):
        self._sectors = None
        self._boxes = None
        self._load_lock = threading.Lock()
        self._open_pack(path)

    # --- load (once, on first query) ---------------------------------------
    def _extras(self):
        """``id -> (designation, zero_height)`` from ``properties_json``.
        sqlite's JSON functions read the two fields without handing the
        verbatim source records (most of the pack's bytes) to Python; a
        sqlite built without them falls back to parsing in Python."""
        try:
            rows = self._con.execute(
                "SELECT id, json_extract(properties_json, '$.designation'), "
                "json_extract(properties_json, '$.zero_height') "
                "FROM airspaces").fetchall()
            return {r[0]: (r[1], bool(r[2])) for r in rows}
        except Exception:   # no JSON1: parse in Python
            out = {}
            for rid, text in self._con.execute(
                    "SELECT id, properties_json FROM airspaces"):
                try:
                    p = json.loads(text)
                except (TypeError, ValueError):
                    p = {}
                out[rid] = (p.get("designation"), bool(p.get("zero_height")))
            return out

    def _load(self):
        sectors = []
        try:
            extras = self._extras()
            rows = self._con.execute(
                "SELECT %s FROM airspaces" % self._COLUMNS).fetchall()
        except Exception as e:
            log.warning("AirspaceDB: read failed: %s -- disabled", e)
            return []
        skipped = 0
        for (rid, name, type_, icao_class, lo, lo_u, lo_r, hi, hi_u, hi_r,
             geometry) in rows:
            cat = category(icao_class, type_)
            if cat is None:
                continue
            designation, zero_height = extras.get(rid, (None, False))
            if zero_height:
                continue        # a hole marker, not airspace (convention 3)
            rings = _rings(geometry)
            if not rings:
                skipped += 1
                continue
            sectors.append(Sector(
                rid, name, designation, cat, floor_ft(lo, lo_u, lo_r),
                limit_text(lo, lo_u, lo_r, ceiling=False),
                limit_text(hi, hi_u, hi_r, ceiling=True), rings))
        if skipped:
            log.warning("AirspaceDB: %d sectors with unusable geometry "
                        "skipped", skipped)
        return sectors

    def sectors(self):
        """Every drawable sector (loaded on the first call)."""
        if self._con is None:
            return []
        with self._load_lock:
            if self._sectors is None:
                self._sectors = self._load()
                self._boxes = (np.array([s.bbox for s in self._sectors],
                                        dtype=np.float64).reshape(-1, 4))
            return self._sectors

    def in_box(self, lat_min, lat_max, lon_min, lon_max, categories=None):
        """The sectors whose bounding box meets the given box, in pack
        order, optionally only those of *categories*."""
        sectors = self.sectors()
        if not sectors:
            return []
        b = self._boxes
        hit = ((b[:, 0] <= lat_max) & (b[:, 1] >= lat_min)
               & (b[:, 2] <= lon_max) & (b[:, 3] >= lon_min))
        out = [sectors[i] for i in np.flatnonzero(hit).tolist()]
        if categories is not None:
            out = [s for s in out if s.category in categories]
        return out

    def in_range(self, lat0, lon0, range_nm, categories=None):
        """The sectors whose bounding box comes within *range_nm* of the
        point, as a box test (the layer clips to its window)."""
        d = range_nm / 60.0
        dl = d / max(0.05, math.cos(math.radians(lat0)))
        return self.in_box(lat0 - d, lat0 + d, lon0 - dl, lon0 + dl,
                           categories)


# --- label placement -------------------------------------------------------

def _scan(rings, y):
    """Inside intervals ``[(x0, x1), ...]`` of the polygon *rings* (lat,
    lon) along the line of latitude *y*, even-odd over every ring."""
    xs = []
    for lat, lon in rings:
        y1, y2 = lat[:-1], lat[1:]
        x1, x2 = lon[:-1], lon[1:]
        m = ((y1 <= y) & (y2 > y)) | ((y2 <= y) & (y1 > y))
        if m.any():
            t = (y - y1[m]) / (y2[m] - y1[m])
            xs.append(x1[m] + t * (x2[m] - x1[m]))
    if not xs:
        return []
    xs = np.sort(np.concatenate(xs))
    return [(float(xs[i]), float(xs[i + 1]))
            for i in range(0, len(xs) - 1, 2)]


def _subtract(intervals, cut):
    out = []
    for a, b in intervals:
        pieces = [(a, b)]
        for c, d in cut:
            nxt = []
            for p, q in pieces:
                if d <= p or c >= q:
                    nxt.append((p, q))
                    continue
                if c > p:
                    nxt.append((p, c))
                if d < q:
                    nxt.append((d, q))
            pieces = nxt
        out.extend(pieces)
    return out


#: fractions of a latitude span tried as label scanlines, in order of
#: preference: a third of the way in before the middle, because the middle
#: line of a surface area runs through its airport, whose symbol (and, on
#: the ground there, ownship) would cover the label (AER-7590, KBUR)
_SCAN_FRACTIONS = (0.35, 0.65, 0.5, 0.2, 0.8, 0.1, 0.9)
#: a chord at least this fraction of the widest counts as wide enough, so
#: the preference order decides between them
_WIDE_ENOUGH = 0.8


def label_points(sector, covering=(), box=None):
    """Points inside *sector* for its label, widest room first: on each of
    a few lines of latitude, the midpoint of the widest inside chord, clear
    of the *covering* sectors (the lower-floor sectors of the same airspace,
    which take the area where they sit on it). With *box* ``(lat_min,
    lat_max, lon_min, lon_max)`` the lines and chords are cut to it, so the
    points fall in the part of a big sector a window shows. Each is
    ``(lat, lon)``; empty when there is no room. The chords nearly as wide
    as the widest come first, in ``_SCAN_FRACTIONS`` order; the rest
    follow, widest first.

    A chord midpoint is always inside the polygon, unlike a centroid, which
    an arc-shaped shelf puts in its hole."""
    lat_min, lat_max = sector.bbox[0], sector.bbox[1]
    lon_min, lon_max = -math.inf, math.inf
    if box is not None:
        lat_min, lat_max = max(lat_min, box[0]), min(lat_max, box[1])
        lon_min, lon_max = box[2], box[3]
        if lat_max <= lat_min:
            return []
    span = lat_max - lat_min
    found = []
    for rank, f in enumerate(_SCAN_FRACTIONS):
        y = lat_min + f * span
        iv = _scan(sector.rings, y)
        for other in covering:
            if other.bbox[0] <= y <= other.bbox[1]:
                iv = _subtract(iv, _scan(other.rings, y))
        iv = [(max(a, lon_min), min(b, lon_max)) for a, b in iv]
        iv = [(a, b) for a, b in iv if b > a]
        if iv:
            a, b = max(iv, key=lambda ab: ab[1] - ab[0])
            found.append((b - a, rank, (y, 0.5 * (a + b))))
    if not found:
        return []
    widest = max(w for w, _r, _p in found)
    found.sort(key=lambda wrp: (0, wrp[1]) if wrp[0] >= _WIDE_ENOUGH * widest
               else (1, -wrp[0]))
    return [p for _w, _r, p in found]


def label_point(sector, covering=()):
    """The best of :func:`label_points`, or None when there is no room."""
    points = label_points(sector, covering)
    return points[0] if points else None


def covering_sectors(sector, candidates):
    """The *candidates* of *sector*'s own airspace (same designation and
    category) with a lower floor whose box meets its box."""
    a = sector.bbox
    out = []
    for o in candidates:
        if (o is sector or o.category != sector.category
                or o.designation != sector.designation
                or not o.floor_ft < sector.floor_ft):
            continue
        b = o.bbox
        if b[0] <= a[1] and b[1] >= a[0] and b[2] <= a[3] and b[3] >= a[2]:
            out.append(o)
    return out
