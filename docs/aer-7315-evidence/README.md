# FPL page: the X-Plane crossfill line (AER-7315, fix-gateway FPLX4)

The header's second line shows the gateway's `XFMSG` after the approach state, and
before the procedure's type and cycle. It is cyan when it only informs (`XP SENT 15`)
and the caution amber when the sim does not fly our plan or cannot be reached
(`XFSTAT` 0, 3 or 4, or flagged old). An empty message draws nothing: in step,
crossfill off, or a gateway without the keys.

Each strip stacks the header band of six cases, nearest-neighbour 2x. The cases, top
to bottom:

1. No crossfill message: the header as before.
2. `XP SENT 15`, in step.
3. LNAV with an RNAV approach loaded, and `XP NO APPROACH` (partial).
4. `XP NO FIX BLOSS` (differ).
5. `XP NO LINK` (the link lost), with a procedure loaded.
6. LNAV, LOI and a procedure loaded, and `XP MOVED ELZUS 0.8NM`.

Panes: `strip_649x993.png` is the Beelink's Flight Plan tab (`font_percent` 0.8, the
bench screen's geometry), `strip_800x480.png` and `strip_649x400.png` are the other
panes `tools/render_fpl_message_overlap.py` uses.

Regenerate (the sandbox has no system fonts: point `FONTCONFIG_FILE` at a fonts.conf
whose `<dir>` holds DejaVu Sans):

    FONTCONFIG_FILE=/path/to/fonts.conf QT_QPA_PLATFORM=offscreen PYTHONPATH=src \
        python3 tools/render_fpl_crossfill.py OUTDIR
