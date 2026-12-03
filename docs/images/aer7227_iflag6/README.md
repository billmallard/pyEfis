# IFLAG6 evidence (AER-7227, pyEfis #705)

`strip.png`, left to right, 1:1, 320x320 each: **normal** (demo pose, flags clear);
**fail at boot on `dev` `69ffd951`** (PITCH/ROLL/ALAT/TAS failed before the screen is
built: the healthy attitude, pixel-identical to normal); **fail at boot with this fix**;
**fail set after the build** (the existing XXX scene). The last two are pixel-identical.
The four single frames sit beside it.

Made with the IFLAG1 tool (`docs/images/aer6952_iflag/README.md`), offscreen Qt:

```bash
export QT_QPA_PLATFORM=offscreen PYTHONPATH="$PWD/src:$PWD"
cp docs/images/aer6952_iflag/summary.json /tmp/iflag/
python tools/render_flag_states.py --out /tmp/iflag --types atitude_indicator
# frames: /tmp/iflag/atitude_indicator__{normal,fail,fail_boot}.png
```

`fail_boot_dev.png` is the same command with `src/` checked out at `69ffd951`.
