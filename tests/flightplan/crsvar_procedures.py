#  SPDX-License-Identifier: GPL-2.0-or-later
"""A ``procedures`` pack with the CRSVAR1 variation data (makerplane-data#534,
schema 6), for the CRSVAR3 tests (AER-9721).

The rows are decoder output, not typed by hand: makerplane-data
``packtools.build.procedures.build_procedures`` (makerplane-data ``dev`` at
937931c) run over FAA CIFP cycle 2610 (``FAACIFP18``, public domain), then
copied here as literals. They are three approaches:

- KHKY ILS RWY 24 (``I24``): the airport is charted at 6.0 W, as is its
  localizer IHKY. Bill flew its final 0.23 nm off the line on 2026-12-31.
- KAST ILS RWY 26 (``I26``): an east-variation airport, 15.0 E.
- KTLH VOR/DME RWY 18 (``S18``): the airport is 5.0 W, but the final is
  flown on SEMINOLE (SZW), whose station declination is 2.0 E. The value
  belongs to the leg, not to the procedure.

:func:`build` writes them to a sqlite file; ``old=True`` writes them as a
pack from before CRSVAR1, with no ``airport_variation`` table and no
``legs.recd_navaid_variation`` column.
"""

import sqlite3

SCHEMA = """
CREATE TABLE procedures (
    id              INTEGER PRIMARY KEY,
    airport         TEXT NOT NULL,
    kind            TEXT NOT NULL,   -- sid | star | approach
    ident           TEXT NOT NULL,
    runway          TEXT,
    approach_type   TEXT,
    rnp             REAL,
    cycle           TEXT NOT NULL
);
CREATE TABLE transitions (
    id          INTEGER PRIMARY KEY,
    proc_id     INTEGER NOT NULL REFERENCES procedures(id),
    role        TEXT NOT NULL,        -- enroute | runway | common
    ident       TEXT
);
CREATE TABLE legs (
    transition_id   INTEGER NOT NULL REFERENCES transitions(id),
    seq             INTEGER NOT NULL,
    path_term       TEXT NOT NULL,
    fix_id          TEXT,
    fix_lat         REAL,
    fix_lon         REAL,
    fix_type        TEXT,
    recd_navaid     TEXT,
    theta           REAL,
    rho             REAL,
    course          REAL,
    dist_nm         REAL,
    time_min        REAL,
    alt_desc        TEXT,
    alt1_ft         INTEGER,
    alt2_ft         INTEGER,
    speed_kt        INTEGER,
    turn_dir        TEXT,
    rnp             REAL,
    flags           INTEGER NOT NULL,
    centre_fix      TEXT,       -- RF legs: the arc centre. Other legs: the procedure's MSA centre
                                -- (one leg per procedure carries it; joins msa on airport + centre_fix)
    centre_lat      REAL,
    centre_lon      REAL,
    arc_radius_nm   REAL,       -- RF legs only: great_circle(centre, fix); convenience for the renderer
    fix_region      TEXT,       -- the leg record's fix ICAO code (K2, MY); NULL = blank
    vertical_angle_deg REAL,    -- 5.70 as coded, degrees, negative = descending; NULL = blank
    threshold_elev_ft  INTEGER, -- runway fixes only: the PG record's 5.68, feet MSL; NULL = blank / not a runway
    recd_navaid_variation REAL  -- 5.66 of recd_navaid (VOR or localizer), degrees, positive west;
                                -- NULL = no such navaid, another kind, blank, or true-referenced
);
CREATE TABLE airport_variation (
    airport     TEXT PRIMARY KEY,  -- every airport with a procedure in this pack
    variation   REAL,              -- PA 5.39, degrees, positive west (as MAGVAR); NULL = blank or true-referenced
    cycle       TEXT NOT NULL
);
CREATE INDEX idx_proc_airport ON procedures(airport, kind);
CREATE INDEX idx_trans_proc ON transitions(proc_id);
CREATE INDEX idx_legs_trans ON legs(transition_id, seq);
"""

LEG_COLUMNS = ('transition_id', 'seq', 'path_term', 'fix_id', 'fix_lat', 'fix_lon', 'fix_type', 'recd_navaid', 'theta', 'rho', 'course', 'dist_nm', 'time_min', 'alt_desc', 'alt1_ft', 'alt2_ft', 'speed_kt', 'turn_dir', 'rnp', 'flags', 'centre_fix', 'centre_lat', 'centre_lon', 'arc_radius_nm', 'fix_region', 'vertical_angle_deg', 'threshold_elev_ft', 'recd_navaid_variation')

PROCEDURES = [
    (6865, 'KHKY', 'approach', 'I24', '24', 'I', None, '2610'),
    (2490, 'KAST', 'approach', 'I26', '26', 'I', None, '2610'),
    (13021, 'KTLH', 'approach', 'S18', '18', 'S', None, '2610'),
]

TRANSITIONS = [
    (25277, 6865, 'enroute', 'BZM'),
    (25278, 6865, 'enroute', 'SANFI'),
    (25279, 6865, 'enroute', 'VAESE'),
    (25280, 6865, 'common', None),
    (8693, 2490, 'enroute', 'AST'),
    (8694, 2490, 'enroute', 'PULYI'),
    (8695, 2490, 'enroute', 'ZIGPI'),
    (8696, 2490, 'enroute', 'ZUNAB'),
    (8697, 2490, 'common', None),
    (48035, 13021, 'enroute', 'SZW'),
    (48036, 13021, 'common', None),
]

LEGS = [
    (25277, 10, 'IF', 'BZM', 35.86885278, -81.24052778, 'vor', None, None, None, None, None, None, None, None, None, None, None, None, 0, None, None, None, None, 'K7', None, None, None),
    (25277, 20, 'TF', 'TAWBA', 35.786575, -81.305625, 'waypoint', None, None, None, None, None, None, '+', 4200, None, None, None, None, 0, None, None, None, None, 'K7', None, None, None),
    (25277, 30, 'PI', 'TAWBA', 35.786575, -81.305625, 'waypoint', 'IHKY', 61.4, 5.6, 106.4, 10.0, None, '+', 3400, None, None, 'L', None, 2, None, None, None, None, 'K7', None, None, 6.0),
    (25278, 10, 'FC', 'SANFI', 35.96152222, -80.99262222, 'waypoint', 'IHKY', 61.4, 24.1, 241.4, 12.5, None, '+', 3400, None, None, None, None, 2, None, None, None, None, 'K7', None, None, 6.0),
    (25278, 20, 'CF', 'MIRTY', 35.82449167, -81.238075, 'waypoint', 'IHKY', 61.4, 9.6, 241.4, 2.0, None, '+', 3400, None, None, None, None, 0, None, None, None, None, 'K7', None, None, 6.0),
    (25279, 10, 'IF', 'VAESE', 35.73105556, -81.55025278, 'waypoint', None, None, None, None, None, None, None, None, None, None, None, None, 0, None, None, None, None, 'K7', None, None, None),
    (25279, 20, 'TF', 'TAWBA', 35.786575, -81.305625, 'waypoint', None, None, None, None, None, None, '+', 4500, None, None, None, None, 0, None, None, None, None, 'K7', None, None, None),
    (25279, 30, 'PI', 'TAWBA', 35.786575, -81.305625, 'waypoint', 'IHKY', 61.4, 5.6, 106.4, 10.0, None, '+', 3400, None, None, 'L', None, 2, None, None, None, None, 'K7', None, None, 6.0),
    (25280, 10, 'IF', 'MIRTY', 35.82449167, -81.238075, 'waypoint', 'IHKY', 61.4, 9.6, None, None, None, 'J', 3400, 2700, None, None, None, 64, None, None, None, None, 'K7', None, None, 6.0),
    (25280, 20, 'CF', 'TAWBA', 35.786575, -81.305625, 'waypoint', 'IHKY', 61.4, 5.6, 241.0, 4.0, None, 'H', 2700, 2640, None, None, None, 4, 'HK', 35.786525, -81.30530833, None, 'K7', -3.0, None, 6.0),
    (25280, 30, 'CF', 'RW24', 35.74498333, -81.37956111, 'runway', 'IHKY', 61.4, 1.2, 241.0, 4.4, None, None, 1243, None, None, None, None, 9, None, None, None, None, 'K7', -3.0, 1190, 6.0),
    (25280, 40, 'CA', None, None, None, None, None, None, None, 241.4, None, None, '+', 1700, None, None, None, None, 32, None, None, None, None, None, None, None, None),
    (25280, 50, 'VI', None, None, None, None, None, None, None, 340.0, None, None, None, None, None, None, 'R', None, 0, None, None, None, None, None, None, None, None),
    (25280, 60, 'CF', 'BZM', 35.86885278, -81.24052778, 'vor', 'BZM', 0.0, 0.0, 94.0, 16.0, None, '+', 4000, None, None, 'R', None, 1, None, None, None, None, 'K7', None, None, 6.0),
    (25280, 70, 'HM', 'BZM', 35.86885278, -81.24052778, 'vor', None, None, None, 183.0, None, 1.0, '+', 4000, None, None, 'L', None, 16, None, None, None, None, 'K7', None, None, None),
    (8693, 10, 'IF', 'AST', 46.1617, -123.880375, 'vor', None, None, None, None, None, None, None, None, None, None, None, None, 0, None, None, None, None, 'K1', None, None, None),
    (8693, 20, 'TF', 'ZINKY', 46.12795, -123.42755833, 'waypoint', None, None, None, None, None, None, '+', 5300, None, None, None, None, 1, None, None, None, None, 'K1', None, None, None),
    (8693, 30, 'HF', 'ZINKY', 46.12795, -123.42755833, 'waypoint', 'IAST', 80.5, 19.4, 260.5, None, 1.0, '+', 4400, None, None, 'R', None, 18, None, None, None, None, 'K1', None, None, -15.0),
    (8694, 10, 'IF', 'PULYI', 46.46983889, -123.98491111, 'waypoint', None, None, None, None, None, None, None, None, None, None, None, None, 2, None, None, None, None, 'K1', None, None, None),
    (8694, 20, 'AF', 'ZINKY', 46.12795, -123.42755833, 'waypoint', 'AST', 81.0, 19.0, 331.8, None, None, '+', 4400, None, None, 'R', None, 0, None, None, None, None, 'K1', None, None, -15.0),
    (8695, 10, 'IF', 'ZIGPI', 45.84617222, -123.91701944, 'waypoint', None, None, None, None, None, None, None, None, None, None, None, None, 2, None, None, None, None, 'K1', None, None, None),
    (8695, 20, 'AF', 'ZINKY', 46.12795, -123.42755833, 'waypoint', 'AST', 81.0, 19.0, 169.6, None, None, '+', 4400, None, None, 'L', None, 0, None, None, None, None, 'K1', None, None, -15.0),
    (8696, 10, 'IF', 'ZUNAB', 46.15066667, -123.27, 'waypoint', None, None, None, None, None, None, None, None, None, None, None, None, 2, None, None, None, None, 'K1', None, None, None),
    (8696, 20, 'VI', None, None, None, None, None, None, None, 216.0, None, None, '+', 4400, None, None, None, None, 0, None, None, None, None, None, None, None, None),
    (8696, 30, 'CF', 'ZINKY', 46.12795, -123.42755833, 'waypoint', 'IAST', 80.5, 19.4, 260.5, 4.4, None, '+', 4400, None, None, None, None, 0, None, None, None, None, 'K1', None, None, -15.0),
    (8697, 10, 'IF', 'ZINKY', 46.12795, -123.42755833, 'waypoint', 'IAST', 80.5, 19.4, None, None, None, 'J', 4400, 4000, None, None, None, 64, None, None, None, None, 'K1', None, None, -15.0),
    (8697, 20, 'CF', 'JUNSA', 46.13840833, -123.57523611, 'waypoint', 'IAST', 80.5, 13.2, 261.0, 6.2, None, 'H', 4000, 4000, None, None, None, 4, 'AST', 46.1617, -123.880375, None, 'K1', None, None, -15.0),
    (8697, 30, 'CF', 'RW26', 46.15850278, -123.86978333, 'runway', 'IAST', 80.5, 0.9, 261.0, 12.3, None, None, 68, None, None, None, None, 9, None, None, None, None, 'K1', -3.0, 12, -15.0),
    (8697, 40, 'CA', None, None, None, None, None, None, None, 260.5, None, None, '+', 1500, None, None, None, None, 32, None, None, None, None, None, None, None, None),
    (8697, 50, 'DF', 'AST', 46.1617, -123.880375, 'vor', None, None, None, None, None, None, '+', 2900, None, None, 'R', None, 1, None, None, None, None, 'K1', None, None, None),
    (8697, 60, 'HM', 'AST', 46.1617, -123.880375, 'vor', None, None, None, 79.0, None, 1.0, '+', 2900, None, None, 'R', None, 16, None, None, None, None, 'K1', None, None, None),
    (48035, 10, 'HF', 'SZW', 30.55622778, -84.37394167, 'vor', 'SZW', 0.0, 0.0, 172.9, None, 1.0, '+', 3000, None, None, 'R', None, 18, None, None, None, None, 'K7', None, None, -2.0),
    (48036, 20, 'IF', 'SZW', 30.55622778, -84.37394167, 'vor', 'SZW', 0.0, 0.0, None, None, None, '+', 3000, None, None, None, None, 4, 'SZW', 30.55622778, -84.37394167, None, 'K7', None, None, -2.0),
    (48036, 21, 'CF', 'WAPIM', 30.44641667, -84.36252222, 'waypoint', 'SZW', 172.9, 6.6, 172.9, 6.6, None, '+', 780, None, None, None, None, 0, None, None, None, None, 'K7', -3.13, None, -2.0),
    (48036, 30, 'CF', 'RW18', 30.41248333, -84.35898333, 'runway', 'SZW', 172.8, 8.6, 172.9, 2.0, None, None, 128, None, None, None, None, 9, None, None, None, None, 'K7', -3.13, 83, -2.0),
    (48036, 40, 'CA', None, None, None, None, None, None, None, 172.9, None, None, '+', 1500, None, None, None, None, 32, None, None, None, None, None, None, None, None),
    (48036, 50, 'DF', 'SZW', 30.55622778, -84.37394167, 'vor', None, None, None, None, None, None, '+', 3000, None, None, 'R', None, 1, None, None, None, None, 'K7', None, None, None),
    (48036, 60, 'HM', 'SZW', 30.55622778, -84.37394167, 'vor', None, None, None, 172.9, None, 1.0, '+', 3000, None, None, 'R', None, 16, None, None, None, None, 'K7', None, None, None),
]

AIRPORT_VARIATION = [
    ('KAST', -15.0, '2610'),
    ('KHKY', 6.0, '2610'),
    ('KTLH', 5.0, '2610'),
]


def build(path, old=False):
    """Write the pack to *path* and return it. *old*: as a pack from before
    CRSVAR1 (schema 5), the same rows without the variation data."""
    con = sqlite3.connect(str(path))
    con.executescript(SCHEMA)
    con.executemany("INSERT INTO procedures VALUES (%s)" % ", ".join("?" * len(PROCEDURES[0])),
                    PROCEDURES)
    con.executemany("INSERT INTO transitions VALUES (?, ?, ?, ?)", TRANSITIONS)
    con.executemany("INSERT INTO legs VALUES (%s)" % ", ".join("?" * len(LEG_COLUMNS)), LEGS)
    con.executemany("INSERT INTO airport_variation VALUES (?, ?, ?)", AIRPORT_VARIATION)
    if old:
        con.execute("DROP TABLE airport_variation")
        kept = ", ".join(c for c in LEG_COLUMNS if c != "recd_navaid_variation")
        con.executescript(f"""
            CREATE TABLE legs5 AS SELECT {kept} FROM legs;
            DROP TABLE legs;
            ALTER TABLE legs5 RENAME TO legs;
            CREATE INDEX idx_legs_trans ON legs(transition_id, seq);""")
    con.commit()
    con.close()
    return path
