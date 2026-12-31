"""MESATILE1 (AER-9470): the compose's CPU by phase, per Mesa variant, from the
folded GUI-thread profiles (COMPOSE1's perf.sh and fold.py).

    python3 perf_split.py <runs dir>

Reads runs/pi5-perf-1win-{stock,ctl,tile}/perf.folded and prints the README's
profile table: samples under QPlatformBackingStore::rhiFlush (the compose),
and of those the texture upload, its tiling loop, Qt's whole-image copy and
the swap, plus the hottest leaf frames inside the upload.
"""
import collections
import os
import sys

TILING = ("v3d_move_pixels", "v3d_store_tiled", "v3d_load_tiled", "v3d_get_uif")


def split(path):
    total = comp = 0
    phase = collections.Counter()
    leaf = collections.Counter()
    for ln in open(path):
        stack, n = ln.rstrip().rsplit(" ", 1)
        n = int(n)
        total += n
        frames = stack.split(";")
        if not any("rhiFlush" in f for f in frames):
            continue
        comp += n

        def has(*keys):
            return any(k in f for f in frames for k in keys)
        if has("v3d_texture_subdata"):
            phase["upload"] += n
            leaf[frames[-1]] += n
            if has(*TILING):
                phase["tiling"] += n
        if has("QImage::detach", "QImage::copy"):
            phase["copy"] += n
        if has("swapBuffers"):
            phase["swap"] += n
    return total, comp, phase, leaf


def main(runs):
    for v in ("stock", "ctl", "tile"):
        p = os.path.join(runs, "pi5-perf-1win-%s" % v, "perf.folded")
        if not os.path.exists(p):
            continue
        total, comp, phase, leaf = split(p)
        print("%s: %d on-CPU samples; compose %d (%.1f%%)" % (v, total, comp, 100.0 * comp / total))
        for k in ("upload", "tiling", "copy", "swap"):
            print("  %-7s %6d  %4.1f%% of the compose" % (k, phase[k], 100.0 * phase[k] / comp))
        for f, n in leaf.most_common(3):
            print("    leaf %5d  %s" % (n, f))


if __name__ == "__main__":
    main(sys.argv[1])
