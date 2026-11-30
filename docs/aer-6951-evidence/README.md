# AER-6951 / #635 evidence: CHT/EGT bars sized to the cylinder count

Rendered on the Pi 5 bench (`pyefis`, aarch64, Qt 6.8.2, the bench's own
`~/pyEfis/.venv`), offscreen, in throwaway clones under
`~/bench-scratch/aer6951/` (the live checkout and service were not touched).
`pi5/host.txt` records the host and the two SHAs: `dev` at `ed62732f`
("before") and this branch at `ca96305a` ("after").

Each frame is the whole stock `EMS` screen built by the real
`screenbuilder.Screen` from `src/pyefis/config`. The FIX database defines
exactly `CHT11..CHT1c` and `EGT11..EGT1c`, as fix-gateway does for its `c`
variable; every other key is auto-defined by the `render_instrument` harness.
Demo temperatures are deterministic (`cylinder_temps()` in the tool): the
hottest CHT is the last cylinder, and EGT cylinder 1 runs 25 degC cool so
past the cap it drops out of the slots and shows only in EGT SPAN.

- `pi5/{dev,branch}_{1024x600,1920x1200}_c{4,6,9,24}.png`: the 16 full frames.
- `montage_1920x1200.png`: the CHT/EGT box, before (left) and after (right),
  c = 4, 6, 9, 24 top to bottom, 1:1.
- `montage_1024x600_x2.png`: the same at the 7-inch panel's 1024x600,
  nearest-neighbour upscaled 2x.

At c = 4 the before and after frames are pixel-identical at both
resolutions (PIL `ImageChops.difference(...).getbbox()` is `None`); at
6, 9 and 24 every changed pixel is inside the CHT/EGT box.

Regenerate (on the Pi, or anywhere with PyQt6):

```sh
S=~/bench-scratch/aer6951
git clone https://github.com/billmallard/pyEfis.git $S/dev && git -C $S/dev checkout ed62732f
git clone https://github.com/billmallard/pyEfis.git $S/branch && git -C $S/branch checkout ca96305a
cp $S/branch/tools/render_cylinder_bars.py $S/dev/tools/
for side in dev branch; do for c in 4 6 9 24; do
  (cd $S/$side && QT_QPA_PLATFORM=offscreen PYTHONPATH=src python \
     tools/render_cylinder_bars.py --cylinders $c --width 1920 --height 1200 \
     -o $S/out/${side}_1920x1200_c$c.png)
done; done
```

The montages are crops of those frames: box (860, 790, 1480, 1170) at
1920x1200, and (400, 388, 790, 592) at 1024x600 scaled 2x.
