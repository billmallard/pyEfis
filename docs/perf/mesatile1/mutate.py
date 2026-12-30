"""MESATILE1: the deliberate tiling faults for texcheck.py's positive controls.

    python3 mutate.py <v3d_tiling.c> [pixel|utile]

pixel (out/mut): texel (1, 2) of every UIF utile is stored to, and loaded
  from, texel (0, 2)'s address. Only the per-pixel path for unaligned edges
  asks for such an offset, so this fault shows only where a box has a ragged
  edge.
utile (out/mut2): the UIF utile at x % 8 == 4, y % 8 == 4 (in texels) lands
  on its left neighbour. The aligned path fa7779c9 changes computes one offset
  per utile corner, so this fault shows in every UIF upload.

Never installed; build.sh and mut2.sh only.
"""
import sys

p = sys.argv[1]
mode = sys.argv[2] if len(sys.argv) > 2 else "pixel"
s = open(p).read()
old = "return v3d_get_uif_pixel_offset(cpp, image_h, x, y, false);"
cond = {"pixel": "((x & 3) == 1 && (y & 3) == 2) ? x - 1 : x",
        "utile": "((x & 7) == 4 && (y & 7) == 4) ? x - 4 : x"}[mode]
new = "return v3d_get_uif_pixel_offset(cpp, image_h, %s, y, false);" % cond
assert s.count(old) == 1, "mutation site not found"
open(p, "w").write(s.replace(old, new))
print("mutated", mode, p)
