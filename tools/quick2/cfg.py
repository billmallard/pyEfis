#  SPDX-License-Identifier: GPL-2.0-or-later
"""QUICK2 (AER-9674): the bench config every QUICK2 run uses.

A copy of DSP3j's ``main-1920x1200`` tree (docs/perf/dsp3j/build_config.py)
with the main screen's HSI drawing only what QUICK1's view draws: the two
bearing pointers and the rose's shadow off (tools/quick1/views.py does not
draw them yet, docs/perf/quick1/design.md). Every configuration, widgets
included, runs this copy, so each draws the same HSI.

    python3 tools/quick2/cfg.py <built cfg dir>/main-1920x1200 <out dir>
"""

import os
import shutil
import sys

OFF = ("bearing1_enabled", "bearing2_enabled", "shadow_enabled")


def patch_screen(text):
    """Set OFF false inside every horizontal_situation_indicator block;
    returns (text, how many options changed)."""
    out, n, inside = [], 0, False
    for line in text.splitlines(keepends=True):
        s = line.strip()
        if s.startswith("- type:"):
            inside = s.endswith("horizontal_situation_indicator")
        elif inside:
            key = s.split(":", 1)[0]
            if key in OFF:
                indent = line[:len(line) - len(line.lstrip())]
                line = "%s%s: false\n" % (indent, key)
                n += 1
        out.append(line)
    return "".join(out), n


def main(src, dst):
    if os.path.exists(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst, symlinks=True)
    total = 0
    sd = os.path.join(dst, "screens")
    for name in sorted(os.listdir(sd)):
        if not (name.startswith("managed") and name.endswith(".yaml")):
            continue
        p = os.path.join(sd, name)
        with open(p) as f:
            text, n = patch_screen(f.read())
        if n:
            with open(p, "w") as f:
                f.write(text)
            print("%s: %d HSI options off" % (name, n))
            total += n
    if not total:
        raise SystemExit("no HSI option changed in %s" % sd)


if __name__ == "__main__":
    main(*sys.argv[1:3])
