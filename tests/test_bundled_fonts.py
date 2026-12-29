"""The bundled B612 families resolve to themselves, not to a fallback (FONT1)."""

import os

import pytest
from PyQt6.QtGui import QFont, QFontDatabase, QFontInfo, QFontMetricsF

from pyefis import bundled_fonts


FILES = [
    "B612-Regular.ttf", "B612-Bold.ttf", "B612-Italic.ttf",
    "B612-BoldItalic.ttf",
    "B612Mono-Regular.ttf", "B612Mono-Bold.ttf", "B612Mono-Italic.ttf",
    "B612Mono-BoldItalic.ttf",
]


def test_font_files_and_licence_ship_in_the_package():
    for name in FILES + ["OFL.txt"]:
        assert os.path.isfile(os.path.join(bundled_fonts.FONT_DIR, name)), name
    with open(os.path.join(bundled_fonts.FONT_DIR, "OFL.txt")) as f:
        text = f.read()
    assert "SIL OPEN FONT LICENSE Version 1.1" in text
    assert "The B612 Project Authors" in text


def test_manifest_ships_the_font_directory():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "MANIFEST.in")) as f:
        assert "recursive-include src/pyefis/fonts *" in f.read().splitlines()


def test_register_loads_both_families(qapp):
    families = bundled_fonts.register()
    assert families == ["B612", "B612 Mono"]
    assert bundled_fonts.register() is families


@pytest.mark.parametrize("family", ["B612", "B612 Mono"])
@pytest.mark.parametrize("bold,italic", [(False, False), (True, False),
                                         (False, True), (True, True)])
def test_family_resolves_to_b612_not_a_fallback(qapp, family, bold, italic):
    bundled_fonts.register()
    font = QFont(family)
    font.setBold(bold)
    font.setItalic(italic)
    info = QFontInfo(font)
    # QFontInfo names the face Qt actually matched; a fallback would name
    # another family here even though the QFont asked for B612.
    assert info.family() == family
    assert info.bold() == bold
    assert info.italic() == italic
    assert family in QFontDatabase.families()


def test_mono_has_one_advance_and_b612_does_not(qapp):
    # The files do not set the fixed-pitch flag, so measure the advances.
    bundled_fonts.register()

    def advances(family):
        fm = QFontMetricsF(QFont(family, 20))
        return {round(fm.horizontalAdvance(c), 3) for c in "il1W0M."}

    assert len(advances("B612 Mono")) == 1
    assert len(advances("B612")) > 1


def test_missing_directory_is_logged_not_raised(qapp, tmp_path, caplog):
    missing = str(tmp_path / "nope")
    assert bundled_fonts.register(missing) == []
    assert "Bundled fonts not found" in caplog.text
