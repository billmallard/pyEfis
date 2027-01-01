"""Solar position against published worked examples (SVSSUN1, #871)."""

import math
import re
from datetime import datetime, timezone

import pytest

from pyefis.instruments.ai import sun_position as sp


def test_julian_day_meeus_epoch():
    # Meeus, Astronomical Algorithms 2nd ed., Example 7.a: 1957 Oct 4.81
    # = JD 2436116.31.
    dt = datetime(1957, 10, 4, tzinfo=timezone.utc)
    jd = sp.julian_day(dt) + 0.81
    assert jd == pytest.approx(2436116.31, abs=1e-6)


def test_solar_coordinates_meeus_example_25a():
    # Meeus Example 25.a: 1992 Oct 13.0 TD, apparent
    # RA = 198.38083 deg, dec = -7.78507 deg.
    ra, dec = sp.solar_equatorial(2448908.5)
    assert ra == pytest.approx(198.38083, abs=1e-4)
    assert dec == pytest.approx(-7.78507, abs=1e-4)


def test_sidereal_time_meeus_example_12a():
    # Meeus Example 12.a: 1987 Apr 10, 0h UT, mean sidereal time
    # 13h10m46.3668s = 197.693195 deg.
    assert sp.gmst_deg(2446895.5) == pytest.approx(197.693195, abs=1e-5)


def test_az_el_nrel_spa_example():
    # Reda & Andreas, Solar Position Algorithm for Solar Radiation
    # Applications, NREL/TP-560-34302 (rev. 2008), Table A5.1 example:
    # 2003 Oct 17 12:30:30 local (UTC-7), lat 39.742476, lon -105.1786.
    # Topocentric azimuth 194.34024 deg; elevation without refraction
    # e0 = 39.872046 deg. Our geometric, geocentric figures differ only by
    # parallax (~0.002 deg).
    utc = datetime(2003, 10, 17, 19, 30, 30, tzinfo=timezone.utc)
    az, el = sp.sun_az_el(utc, 39.742476, -105.1786)
    assert az == pytest.approx(194.34024, abs=0.01)
    assert el == pytest.approx(39.872046, abs=0.01)


def test_june_solstice_declination():
    # The 2024 June solstice fell at 20:51 UTC on June 20 (USNO); the
    # declination then equals the obliquity, 23.44 deg.
    jd = sp.julian_day(datetime(2024, 6, 20, 20, 51, tzinfo=timezone.utc))
    _, dec = sp.solar_equatorial(jd)
    assert dec == pytest.approx(23.44, abs=0.01)


def test_azimuth_convention_morning_east_afternoon_west():
    # Denver-ish, equinox: the sun rises in the east and sets in the west,
    # azimuth measured clockwise from true north.
    lat, lon = 39.74, -104.99
    am = datetime(2025, 3, 20, 15, 0, tzinfo=timezone.utc)   # ~08:00 MST
    pm = datetime(2025, 3, 20, 23, 0, tzinfo=timezone.utc)   # ~16:00 MST
    az_am, el_am = sp.sun_az_el(am, lat, lon)
    az_pm, el_pm = sp.sun_az_el(pm, lat, lon)
    assert 80 < az_am < 130 and el_am > 0
    assert 230 < az_pm < 280 and el_pm > 0


def test_az_el_to_enu_axes():
    assert sp.az_el_to_enu(0, 0) == pytest.approx((0, 1, 0), abs=1e-12)
    assert sp.az_el_to_enu(90, 0) == pytest.approx((1, 0, 0), abs=1e-12)
    assert sp.az_el_to_enu(123, 90) == pytest.approx((0, 0, 1), abs=1e-12)


def test_fixed_light_is_the_historical_shader_constant():
    # normalize(vec3(-1, 1, 2)): azimuth 315, elevation atan(2/sqrt 2).
    el = math.degrees(math.atan2(2.0, math.sqrt(2.0)))
    assert sp.FIXED_LIGHT_DIR == pytest.approx(sp.az_el_to_enu(315.0, el))


def test_light_dir_off_by_default_and_when_sun_is_down():
    noon = datetime(2025, 3, 20, 19, 0, tzinfo=timezone.utc)
    night = datetime(2025, 3, 20, 6, 0, tzinfo=timezone.utc)
    lat, lon = 39.74, -104.99
    assert sp.light_dir(False, noon, lat, lon) == sp.FIXED_LIGHT_VEC
    assert sp.light_dir(True, night, lat, lon) == sp.FIXED_LIGHT_VEC
    lit = sp.light_dir(True, noon, lat, lon)
    assert lit != sp.FIXED_LIGHT_VEC
    assert math.hypot(*lit) == pytest.approx(1.0)
    # Near local noon the sun is due south.
    assert lit[1] < 0 and abs(lit[0]) < 0.2


def test_parse_utc():
    assert sp.parse_utc(None) is None
    assert sp.parse_utc("") is None
    dt = sp.parse_utc("2026-12-15T17:00:00Z")
    assert dt == datetime(2026, 12, 15, 17, 0, tzinfo=timezone.utc)
    assert sp.parse_utc("2026-12-15T10:00:00-07:00") == dt


def test_shader_off_is_dev_text_on_reads_the_uniform():
    from pyefis.instruments.ai import svs_gl
    off = svs_gl.terrain_vert_body(False)
    on = svs_gl.terrain_vert_body(True)
    # Off: exactly the fixed-light body (byte-identical render to dev).
    assert off == svs_gl._VERT_BODY
    assert off.count("vec3 sun_dir = normalize(vec3(-1.0, 1.0, 2.0));") == 1
    assert "u_sun_dir" not in off
    # On: the uploaded sun vector replaces the fixed light, and nothing else
    # in the body changes.
    assert re.search(r"uniform\s+vec3\s+u_sun_dir\s*;", on)
    assert on.count("vec3 sun_dir = normalize(u_sun_dir);") == 1
    assert "vec3(-1.0, 1.0, 2.0)" not in on
    assert "dot(normal, sun_dir)" in on
    assert (on.replace(svs_gl._SUN_DECL, "")
            .replace(svs_gl._SUN_LIGHT_LINE, svs_gl._FIXED_LIGHT_LINE)) == off


def test_renderer_uploads_the_old_constant_when_off():
    # Off (the default), the uniform carries exactly vec3(-1, 1, 2), the
    # old shader constant, so the default render is byte-identical.
    from pyefis.instruments.ai.svs import SVSRenderer
    r = SVSRenderer.__new__(SVSRenderer)
    assert r.light_dir(34.4, -119.8) == (-1.0, 1.0, 2.0)
    r.sun_lighting = True
    r.sun_time_utc = sp.parse_utc("2026-12-15T19:54:25Z")
    az, el = sp.sun_az_el(r.sun_time_utc, 34.4, -119.8)
    assert r.light_dir(34.4, -119.8) == pytest.approx(sp.az_el_to_enu(az, el))
