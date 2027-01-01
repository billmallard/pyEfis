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

"""The fonts that ship with pyEfis (FONT1).

B612 and B612 Mono, the house data face, live in ``fonts/`` beside this file
under the SIL Open Font License 1.1 (``fonts/OFL.txt``). ``register()`` adds
them to the application font database, so a config that names
``font_family: B612`` resolves on a device with no B612 installed. Qt only.

Like the database loaders, it never raises: a missing or unreadable file is
logged and skipped, and the widgets fall back as they did before.
"""

import logging
import os

from PyQt6.QtGui import QFontDatabase

log = logging.getLogger(__name__)

FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")

_registered = {}


def register(font_dir=FONT_DIR):
    """Add every .ttf in ``font_dir`` to the application font database.

    Needs a QGuiApplication. Returns the sorted family names loaded. A second
    call for the same directory returns the first call's result without
    adding the files again.
    """
    if font_dir in _registered:
        return _registered[font_dir]
    try:
        names = sorted(os.listdir(font_dir))
    except OSError as e:
        log.warning("Bundled fonts not found at %s: %s", font_dir, e)
        return []
    families = set()
    for name in names:
        if not name.lower().endswith(".ttf"):
            continue
        fid = QFontDatabase.addApplicationFont(os.path.join(font_dir, name))
        if fid == -1:
            log.warning("Bundled font %s could not be loaded", name)
            continue
        families.update(QFontDatabase.applicationFontFamilies(fid))
    result = sorted(families)
    _registered[font_dir] = result
    log.info("Bundled fonts registered: %s", ", ".join(result) or "none")
    return result
