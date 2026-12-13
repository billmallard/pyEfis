# MAGVAR2: the magnetic model line on About

`about-builtin.png`, `about-pack.png` and `about-none.png` are the About screen
at 1024x600 with fix-gateway's `MAGMODEL` reading `WMM2025 BUILTIN`,
`WMM2025v2 PACK`, and absent (an older gateway or a simulator session). The
FIX database is a stand-in that serves those values; the build lines are
fixed so the pictures do not move with the checkout.

Regenerate (offscreen Qt; DejaVu Sans stands in for DejaVu Sans Condensed
where the condensed face is not installed):

    LD_LIBRARY_PATH=<qt libs> FONTCONFIG_FILE=<fonts.conf> QT_QPA_PLATFORM=offscreen \
        PYTHONPATH=src python3 docs/images/magvar2/render.py docs/images/magvar2
