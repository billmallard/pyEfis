# NDTRK1: the ND's TRK box under a degraded GS (AER-8964, #715)

`trk_box_strip.png` (3x nearest-neighbour): the TRK box and the lubber under
it, crop `QRect(320, 0, 160, 48)` of an 800x480 ND (expanded). Dev on the
left, this branch on the right. On dev an old, bad or failed `GS` leaves the
box white; on the branch the box greys, as the HSI drops its track diamond
on the same `GS`. The lubber stays white under a degraded `GS` (Bill ruled on
the box only) and greys with the track, as before. `compose.py` asserts the
all-valid frames are byte-identical between the trees; the `TRACK fail`
frames are byte-identical too (same sha256 in both runs).

`nd_gs_fail_branch.png`: the whole ND frame on the branch with `GS` failed.
The `GS XXX` readout in the top-left block is dev's own behaviour, unchanged.

## How they were made

In the agent sandbox, offscreen, with the in-memory mock FIX database and
no data packs (`--data /nonexistent`: no terrain, airports or water). The
only font available was DejaVu Sans (from matplotlib's `mpl-data`), so the
widgets' DejaVu Sans Condensed falls back to it. Each tree was run with this
branch's `tools/render_ins5_evidence.py` (which gained the `gs_*` map
scenes); the dev tree was a `git worktree` of `origin/dev`.

```sh
for t in dev branch; do
  QT_QPA_PLATFORM=offscreen PYTHONPATH=$t/src:$t python3 $t/tools/render_ins5_evidence.py \
    --data /nonexistent --font "DejaVu Sans" --widgets map hsi --timeout 10 --out out-$t
done
python3 docs/images/aer-8964/compose.py out-dev out-branch docs/images/aer-8964
```

(The DejaVu TTFs were registered with `QFontDatabase.addApplicationFont`
before `main()` ran, through a small wrapper, since the sandbox has no
system fonts.)
