# TOUCHADJ1 prototype clips (AER-9579, pyEfis #1192)

These were recorded on the Beelink simulator bench (1920x1080 HDMI panel, 477 mm wide,
so 4.0 px/mm) on 2026-12-31. The branch was staged at `d40fef44` with
`bench-deploy.sh --ref`, using the live PFD screen. X-Plane was off, so the flags are red.
The bench was restored to `dev` afterwards. The moved values (HEADBUG, ALTSEL) were
written back to 55 and 3000, and BARO ended at 29.92, where it started.

Input came from `xdotool` on X11: a left-button press, stepped moves 25 ms apart, then a
release. On a touchscreen Qt delivers a finger the same way. No encoder FIX key was
written.

| File | What it shows |
|---|---|
| `touchadj1_drag.gif` / `_crop.mp4` | Heading bug: a tap focuses it, a drag up 100 px takes it 055 -> 061, a drag down takes it to 053. A swipe on the unfocused selected altitude changes nothing. Once it is focused, a sideways drag (outer ring) takes it 3000 -> 7000 and a drag up (inner) takes it to 7200. |
| `touchadj1_pads.gif` / `_crop.mp4` | Baro: a tap focuses it and the pads appear beside it. + three times, - once, + held (fixed-rate repeat), ++ once (outer ring, 0.10 inHg). PUSH is the baro knob's own push, which sets standard 29.92 and keeps focus. |
| `pads_on_baro.png` | Full frame with the baro focused and the pads beside it. |

Commands, run from this directory:

```sh
scp clip.sh pyefis@10.110.10.241:/tmp/touchadj1_clip.sh
ssh pyefis@10.110.10.241 'flock -w 900 /tmp/pyefis-bench.lock sh /tmp/touchadj1_clip.sh frame'
ssh pyefis@10.110.10.241 'flock -w 900 /tmp/pyefis-bench.lock sh /tmp/touchadj1_clip.sh drag'
ssh pyefis@10.110.10.241 'PADS="1169 540 1169 628 1257 540 1214 715" flock -w 900 /tmp/pyefis-bench.lock sh /tmp/touchadj1_clip.sh pads'
# on the bench, crops:
ffmpeg -i touchadj1_drag.mp4 -vf "crop=760:740:440:0,fps=12,scale=570:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse" touchadj1_drag.gif
ffmpeg -i touchadj1_pads.mp4 -vf "crop=560:420:900:420,fps=12,scale=560:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse" touchadj1_pads.gif
```

The pad coordinates came from the `frame` grab: `pads_on_baro.png`.
