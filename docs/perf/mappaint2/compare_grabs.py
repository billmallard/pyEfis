#!/usr/bin/env python3
"""MAPPAINT2 (AER-9374): compare mapbench.py captures of two trees.

    python3 compare_grabs.py <grabs dir> <before tree> <after tree>

<grabs dir> holds <tree>-fresh/ and <tree>-hold/ (pi.sh/bl.sh GRABS). Prints
one markdown row per frame: identical decoded pixels or not, each PNG's
sha256 prefix, and the layer redraws and reuses the widget had made by then.
Also checks the frames of a run are not all the same picture (a turn moves
ownship), so "identical" is not two blank grabs.
"""
import hashlib
import json
import os
import sys

from PyQt6.QtGui import QImage


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:12]


def main(top, before, after):
    bad = 0
    print("| Capture | Frame | Pixels | %s sha256 | %s sha256 | %s redraws / reuses | %s redraws / reuses |"
          % (before, after, before, after))
    print("|---|---|---|---|---|---|---|")
    for mode in ("fresh", "hold"):
        a, b = os.path.join(top, before + "-" + mode), os.path.join(top, after + "-" + mode)
        ja, jb = (json.load(open(os.path.join(d, "grabs.json"))) for d in (a, b))
        for name, j, d in ((before, ja, a), (after, jb, b)):
            # The tree that drew the frames, not the one asked for: a
            # mapbench.py run from another tree imports that tree's code.
            if "map_module" in j:
                print("<!-- %s %s: rev %s, %s -->" % (name, mode, j["rev"][:8], j["map_module"]))
        if ja.get("rev") and ja.get("rev") == jb.get("rev"):
            print("\nERROR: %s and %s were drawn by the same revision %s" % (before, after, ja["rev"][:8]))
            return 2
        seen = set()
        for fa, fb in zip(ja["frames"], jb["frames"]):
            pa, pb = os.path.join(a, fa["png"]), os.path.join(b, fb["png"])
            same = QImage(pa) == QImage(pb)
            bad += not same
            seen.add(sha(pa))
            print("| %s | t = %.2f s | %s | %s | %s | %d / %d | %d / %d |" % (
                mode, fa["t"], "identical" if same else "**DIFFERENT**", sha(pa), sha(pb),
                fa["layer_redraws"], fa["layer_reuses"], fb["layer_redraws"], fb["layer_reuses"]))
        if len(seen) < len(ja["frames"]):
            print("\nWARNING: %s frames repeat a picture (%d distinct of %d)" % (mode, len(seen), len(ja["frames"])))
    print("\n%s" % ("All frames identical." if not bad else "%d frame(s) differ." % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtGui import QGuiApplication
    app = QGuiApplication(sys.argv[:1])
    sys.exit(main(*sys.argv[1:4]))
