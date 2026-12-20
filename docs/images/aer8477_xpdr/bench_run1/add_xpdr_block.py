"""AER-8477 bench session: write <dst> as <src> with fix-gateway's XPDR1
`xpdr:` block (connections/xplane.yaml, shipped off) turned on after the
`nav:` block, so the bench's X-Plane plugin reports the transponder and
takes XPDRCMD.  A file that already has an `xpdr:` block (the bench's
config, caught up with the checkout, carries fix-gateway's, shipped off)
gets that block's `enabled:` turned on instead.  python3 add_xpdr_block.py SRC DST"""
import sys

XPDR = ["    xpdr:\n", "        enabled: true\n", "        vfr_code: 1200\n"]
src, dst = sys.argv[1], sys.argv[2]
lines = open(src).readlines()
if not any(line.rstrip() == "    xpdr:" for line in lines):
    i = next(k for k, line in enumerate(lines) if line.rstrip() == "    nav:")
    i += 1
    while i < len(lines) and (lines[i].startswith("        ")
                              or not lines[i].strip()):
        i += 1
    lines[i:i] = XPDR + ["\n"]
else:
    # The bench config now carries the checkout's
    # xpdr block, shipped `enabled: false`; turn that one on instead.
    i = next(k for k, line in enumerate(lines) if line.rstrip() == "    xpdr:")
    for k in range(i + 1, len(lines)):
        if lines[k].strip().startswith("enabled:"):
            lines[k] = "        enabled: true\n"
            break
        if lines[k].strip() and not lines[k].startswith("        "):
            break
open(dst, "w").writelines(lines)
