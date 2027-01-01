"""COMPOSE1 (AER-9371): fold `perf script -F comm,tid,ip,sym,dso` output into
one line per distinct stack, root first: "frame;frame;... count". A frame is
"symbol [dso]", or "[dso]+0x<ip>" when perf has no symbol for it."""
import collections
import os
import sys


def frames(lines):
    out = []
    for ln in lines:
        parts = ln.strip().split(None, 1)
        if len(parts) < 2:
            continue
        rest = parts[1]
        dso = ""
        if rest.endswith(")") and " (" in rest:
            rest, dso = rest.rsplit(" (", 1)
            dso = os.path.basename(dso[:-1])
        sym = rest.split("+0x")[0].strip()
        out.append(f"{sym} [{dso}]" if sym and sym != "[unknown]" else f"[{dso}]")
    return out


def main():
    counts = collections.Counter()
    block = []
    for ln in sys.stdin:
        if ln.strip():
            block.append(ln)
            continue
        if len(block) > 1:
            counts[";".join(reversed(frames(block[1:])))] += 1
        block = []
    if len(block) > 1:
        counts[";".join(reversed(frames(block[1:])))] += 1
    for stack, n in counts.most_common():
        print(stack, n)


if __name__ == "__main__":
    main()
