#  Copyright (c) 2026 MakerPlane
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

# The one heading formatter (BRF6, pyEfis #787).
#
# Every heading, course, track and bearing readout -- the HSI boxes, the ND,
# the map's pointer banner, the autopilot HDG box and the flight plan page --
# formats through here, so a value reads the same wherever it is shown.
# Rounded to the nearest degree, three digits, and north reads 360 as a
# heading is spoken (Bill, 2026-12-25): 359.6 and 0.2 both read "360",
# 0.6 reads "001".  Standard library only: this module is core.


def heading_digits(deg):
    """``deg`` as three digits, 001-360: ``5.0`` -> ``"005"``, ``0.2`` and
    ``359.6`` -> ``"360"``.  Raises ``ValueError`` on NaN and ``TypeError`` on
    None, like ``int(round(...))``; callers own their invalid text."""
    return "%03d" % (int(round(float(deg))) % 360 or 360)


def heading_text(deg, suffix="°"):
    """``deg`` with its suffix: ``"005°"``, ``"360°T"`` with ``suffix="°T"``."""
    return heading_digits(deg) + suffix
