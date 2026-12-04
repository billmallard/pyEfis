#  SPDX-License-Identifier: GPL-2.0-or-later
"""The ident of the NDB an ADF is tuned to, looked up from the navaids pack (ADF2).

A receiver does not decode the Morse identifier, so no ident key exists on the bus
(roadmap 9.1's ADF block, ratified 2026-11-27). The HSI's ADF pointer readout shows
the ident of the nearest NDB on the tuned frequency instead, in a lighter style and
never marked verified: it names the station the pilot should hear, it does not say
that the station was heard. Aural identification stays the pilot's integrity check
(AIM 1-1-2.d; FAA-H-8083-15B ch. 9, "improper tuning and station identification").

The search radius is the largest NDB service volume, class HH, 75 NM (AIM 1-1-2,
TBL 1-1-2, edition 2026-07-09). A station beyond it is not one the receiver should
be hearing, so no ident is shown.

Construct-never-raises, like the other pack readers: a missing or unreadable pack
leaves ``ready`` False and every lookup returns "".

Not core (it reads SQLite): the HSI, which is, reaches it by name through
``screens/instrument_table.py`` (``LOOKUPS``), and only when a panel gives the HSI
a ``navaid_db_path``, so a core-only boot never loads it.
"""

import logging
import math
import os

from pyefis.common.pack_reader import connect_ro

log = logging.getLogger(__name__)

#: Largest NDB service volume, class HH (AIM TBL 1-1-2).
NDB_SERVICE_NM = 75.0
#: Half the 0.5 kHz tuning step: a pack frequency matches the tuned one within it.
_FREQ_TOL_KHZ = 0.25
_NM_PER_DEG = 60.0


def _distance_nm(lat1, lon1, lat2, lon2):
    """Great-circle distance in NM (haversine on a sphere of 1 NM per arc-minute)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return math.degrees(2 * math.asin(min(1.0, math.sqrt(a)))) * _NM_PER_DEG


class NdbIdentLookup:
    """Nearest NDB on a frequency, from ``navaids.sqlite`` (tools/build_navaid_db.py).

    The NDB rows are read once, on the first lookup, and indexed by whole kHz;
    each lookup then scans only the stations near that frequency.
    """

    def __init__(self, path):
        self._path = str(path or "")
        self._by_khz = None
        self.ready = False

    def _load(self):
        self._by_khz = {}
        if not self._path or not os.path.isfile(self._path):
            return
        try:
            con = connect_ro(self._path)
            try:
                rows = con.execute(
                    "SELECT id, type, freq, lat, lon FROM navaids "
                    "WHERE type LIKE '%NDB%'").fetchall()
            finally:
                con.close()
        except Exception as e:
            log.warning("NDB ident lookup: cannot read %s (%s)", self._path, e)
            return
        for ident, _type, freq, lat, lon in rows:
            try:
                f = float(freq)
                lat = float(lat)
                lon = float(lon)
            except (TypeError, ValueError):
                continue
            if not ident:
                continue
            self._by_khz.setdefault(int(math.floor(f)), []).append(
                (str(ident).strip(), f, lat, lon))
        self.ready = True

    def ident(self, freq_khz, lat, lon):
        """The ident of the nearest NDB on ``freq_khz`` within NDB_SERVICE_NM of
        (lat, lon), or "" when there is none, or the pack is unavailable."""
        if self._by_khz is None:
            self._load()
        if not self.ready or freq_khz is None or lat is None or lon is None:
            return ""
        best, best_d = "", None
        k = int(math.floor(freq_khz))
        for bucket in (k - 1, k, k + 1):
            for ident, f, slat, slon in self._by_khz.get(bucket, ()):
                if abs(f - freq_khz) > _FREQ_TOL_KHZ:
                    continue
                d = _distance_nm(lat, lon, slat, slon)
                if d <= NDB_SERVICE_NM and (best_d is None or d < best_d):
                    best, best_d = ident, d
        return best
