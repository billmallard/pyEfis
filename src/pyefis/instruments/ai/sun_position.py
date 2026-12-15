"""Solar position for SVS terrain lighting (SVSSUN1 spike, pyEfis #871).

The terrain shader lights the scene from one fixed direction, high in the
northwest (``FIXED_LIGHT_VEC``). This module computes where the real sun is,
from UTC time and aircraft position, so the shader can optionally be lit from
there instead (``sun_lighting`` SVS option, off by default).

Algorithm: the low-precision solar coordinates of Meeus, *Astronomical
Algorithms* (2nd ed., 1998), chapter 25 (apparent longitude, nutation and
aberration terms included), with Greenwich mean sidereal time from chapter 12
(eq. 12.4). This is the same algorithm as the NOAA Solar Calculator
spreadsheet. Accuracy is about 0.01 deg in solar coordinates, far finer than
lighting needs. Elevation is geometric (no atmospheric refraction): for
shading the scene that is the right quantity, and refraction only matters
within a degree of the horizon.

Pure functions, no Qt, no new dependency.
"""

import math
from datetime import datetime, timezone

# The shader's historical constant light, vec3(-1, 1, 2) in ENU (x east,
# y north, z up): azimuth 315 deg, elevation ~54.7 deg. When light_dir
# returns it, the renderer sets u_sun_on = 0 and the shader keeps its own
# literal constant, so the default render stays byte-identical to dev (any
# uploaded copy of the vector rounded one to three pixels differently in the
# bench A/B).
FIXED_LIGHT_VEC = (-1.0, 1.0, 2.0)
FIXED_LIGHT_DIR = tuple(c / math.sqrt(6.0) for c in FIXED_LIGHT_VEC)

# Below this geometric elevation the sun is down and lighting from it means
# nothing (the night palette is SVSNIGHT1, out of scope here); the renderer
# falls back to FIXED_LIGHT_VEC.
SUN_DOWN_ELEV_DEG = 0.0

_J2000 = 2451545.0


def julian_day(utc):
    """Julian Day of an aware (or naive-as-UTC) datetime."""
    if utc.tzinfo is not None:
        utc = utc.astimezone(timezone.utc).replace(tzinfo=None)
    epoch = datetime(2000, 1, 1, 12, 0, 0)
    return _J2000 + (utc - epoch).total_seconds() / 86400.0


def solar_equatorial(jd):
    """Apparent right ascension and declination of the sun, degrees.

    Meeus ch. 25 (eqs. 25.2-25.8). ``jd`` is treated as TT; the TT-UT
    difference (~69 s) moves the sun by under 0.001 deg, below anything
    this is used for.
    """
    t = (jd - _J2000) / 36525.0
    l0 = (280.46646 + t * (36000.76983 + 0.0003032 * t)) % 360.0
    m = math.radians(357.52911 + t * (35999.05029 - 0.0001537 * t))
    c = ((1.914602 - t * (0.004817 + 0.000014 * t)) * math.sin(m)
         + (0.019993 - 0.000101 * t) * math.sin(2 * m)
         + 0.000289 * math.sin(3 * m))
    true_long = l0 + c
    omega = math.radians(125.04 - 1934.136 * t)
    app_long = math.radians(true_long - 0.00569 - 0.00478 * math.sin(omega))
    # Mean obliquity, Meeus eq. 22.2: 23 deg 26' 21.448" - ...
    arcsec = 21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))
    eps0 = 23.0 + (26.0 + arcsec / 60.0) / 60.0
    eps = math.radians(eps0 + 0.00256 * math.cos(omega))
    ra = math.degrees(math.atan2(math.cos(eps) * math.sin(app_long),
                                 math.cos(app_long))) % 360.0
    dec = math.degrees(math.asin(math.sin(eps) * math.sin(app_long)))
    return ra, dec


def gmst_deg(jd):
    """Greenwich mean sidereal time, degrees (Meeus eq. 12.4)."""
    t = (jd - _J2000) / 36525.0
    return (280.46061837 + 360.98564736629 * (jd - _J2000)
            + t * t * (0.000387933 - t / 38710000.0)) % 360.0


def sun_az_el(utc, lat_deg, lon_deg):
    """Sun azimuth (true, degrees clockwise from north, [0, 360)) and
    geometric elevation (degrees) seen from ``lat_deg``/``lon_deg``
    (east-positive) at ``utc``."""
    jd = julian_day(utc)
    ra, dec = solar_equatorial(jd)
    ha = math.radians((gmst_deg(jd) + lon_deg - ra) % 360.0)
    lat = math.radians(lat_deg)
    d = math.radians(dec)
    sin_el = (math.sin(lat) * math.sin(d)
              + math.cos(lat) * math.cos(d) * math.cos(ha))
    el = math.asin(max(-1.0, min(1.0, sin_el)))
    # Azimuth from north, clockwise (Meeus eq. 13.5 measures from south).
    az = math.atan2(-math.cos(d) * math.sin(ha),
                    math.sin(d) * math.cos(lat)
                    - math.cos(d) * math.sin(lat) * math.cos(ha))
    return math.degrees(az) % 360.0, math.degrees(el)


def az_el_to_enu(az_deg, el_deg):
    """Unit vector toward (az, el) in the shader's ENU frame."""
    az = math.radians(az_deg)
    el = math.radians(el_deg)
    return (math.sin(az) * math.cos(el),
            math.cos(az) * math.cos(el),
            math.sin(el))


def light_dir(enabled, utc, lat_deg, lon_deg):
    """The terrain light vector to upload to the shader's u_sun_dir.

    ``FIXED_LIGHT_VEC`` (not unit length; the shader normalizes) when sun
    lighting is off or the sun is down; otherwise the unit vector toward
    the real sun.
    """
    if not enabled:
        return FIXED_LIGHT_VEC
    az, el = sun_az_el(utc, lat_deg, lon_deg)
    if el <= SUN_DOWN_ELEV_DEG:
        return FIXED_LIGHT_VEC
    return az_el_to_enu(az, el)


def parse_utc(value):
    """ISO-8601 string (or datetime) to an aware UTC datetime; None stays
    None (meaning "now")."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)
