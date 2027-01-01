#!/usr/bin/env python3
"""BRF26 (AER-8967): what changes on the glass, from the data. Compares the
consecutive-leg pairs of a procedures pack (CIFP airway_legs, what the
layer now draws) with a navaids pack's NASR awy_segments (what it drew).
Segments are matched by ident and unordered endpoint fix idents.

    python3 docs/aer-8967-evidence/source_diff.py procedures.sqlite navaids.sqlite
"""
import collections
import sqlite3
import sys


def region(lat, lon):
    if lat > 51 and lon < -129:
        return "alaska"
    if 18 < lat < 23 and -161 < lon < -154:
        return "hawaii"
    if 24 < lat < 50 and -125 < lon < -66:
        return "conus"
    return "oceanic/other"


def main(proc, nav):
    p, n = sqlite3.connect(proc), sqlite3.connect(nav)
    meta = dict(p.execute("SELECT key, value FROM pack_meta"))
    legs = collections.defaultdict(list)
    for ident, fix, lat, lon in p.execute(
            "SELECT a.ident, l.fix_id, l.fix_lat, l.fix_lon FROM airway_legs l "
            "JOIN airways a ON a.id = l.airway_id ORDER BY l.airway_id, l.seq"):
        legs[ident].append((fix, lat, lon))
    cifp = {(k, frozenset((a[0], b[0]))): region(a[1], a[2])
            for k, v in legs.items() for a, b in zip(v, v[1:])}
    nasr = {(k, frozenset((p1, p2))): region(la, lo) for k, p1, la, lo, p2 in n.execute(
        "SELECT awy_id, p1, lat1, lon1, p2 FROM awy_segments")}
    print("procedures pack:", meta.get("id"), "cycle", meta.get("cycle"))
    print("airways: cifp %d, nasr %d" % (len(legs), len({k for k, _ in nasr})))
    print("segments: cifp %d, nasr %d, same ident+ends %d"
          % (len(cifp), len(nasr), len(set(cifp) & set(nasr))))
    for name, only in (("nasr only (no longer drawn)", set(nasr) - set(cifp)),
                       ("cifp only (newly drawn)", set(cifp) - set(nasr))):
        src = nasr if "nasr" in name else cifp
        print("%s: %d by region %s" % (name, len(only), dict(
            collections.Counter(src[s] for s in only))))


if __name__ == "__main__":
    main(*sys.argv[1:3])
