#!/bin/sh
# DSP3j (AER-8845, pyEfis#984): the measured matrix on one bench, every
# configuration twice (two interleaved passes, so drift does not hide in one
# configuration's repeats). Run under the bench lock, display server up:
#
#   BENCH=beelink MAIN_OUT=HDMI-2 SECOND_OUT=HDMI-1 CFG=<config variants> \
#   OUT=<runs dir> REPO=... PY=... SERVER=Xorg DISPLAY_ENV="..." \
#     dual_display_bench_matrix.sh [pass-count] [filter-regex]
#
# CFG holds the variants made by docs/perf/dsp3j/build_config.py.
# TOUCH_POINTS: ';'-separated normalised taps for the touch-2win row, on two
# tabs of the main display's tab section (each tap changes what it shows).
set -u
passes=${1:-2} filter=${2:-.}
here=$(cd "$(dirname "$0")" && pwd)
R=$here/dual_display_bench.sh
M=${MAIN_OUT:-} S=${SECOND_OUT:-}
main() { echo "DDB_CONFIG=$CFG/main-$1/default.yaml DDB_MAIN_OUTPUT=$M"; }
two() { echo "$(main "$1") DDB_SECOND=$2 DDB_SECOND_OUTPUT=$S DDB_SECOND_GEOM=$3"; }
# label | runner env | probe group(s), "--" between processes
matrix() {
cat <<LIST
1win-1920x1200||$(main 1920x1200)
1win-1280x800||$(main 1280x800)
2win-six-1920x1080|CONTENT=SIXPACK|$(two 1920x1200 SIXPACK 1920x1080)
2win-six-1280x720|CONTENT=SIXPACK|$(two 1920x1200 SIXPACK 1280x720)
2win-six-1024x600|CONTENT=SIXPACK|$(two 1920x1200 SIXPACK 1024x600)
2win-six-800x480|CONTENT=SIXPACK|$(two 1920x1200 SIXPACK 800x480)
2win-six-480x480|CONTENT=SIXPACK|$(two 1920x1200 SIXPACK 480x480)
2win-main1280x800-six-1920x1080|CONTENT=SIXPACK|$(two 1280x800 SIXPACK 1920x1080)
2win-map-1920x1080|CONTENT=MOVING_MAP|$(two 1920x1200 MOVING_MAP 1920x1080)
2win-engine-1920x1080|CONTENT=ENGINE|$(two 1920x1200 ENGINE 1920x1080)
x-cap2nd15|CONTENT=SIXPACK|$(two 1920x1200 SIXPACK 1920x1080) DDB_SECOND_CAP_FPS=15
x-capmain30|CONTENT=SIXPACK|$(two 1920x1200 SIXPACK 1920x1080) DDB_MAIN_CAP_FPS=30
x-capboth|CONTENT=SIXPACK|$(two 1920x1200 SIXPACK 1920x1080) DDB_MAIN_CAP_FPS=30 DDB_SECOND_CAP_FPS=15
x-2proc-six-1920x1080|CONTENT=SIXPACK|$(main 1920x1200) -- DDB_CONFIG=$CFG/solo-SIXPACK-1920x1080/default.yaml DDB_MAIN_OUTPUT=$S DDB_MAIN_TITLE=DDB-SECOND
x-novsync|CONTENT=SIXPACK|$(two 1920x1200 SIXPACK 1920x1080) DDB_SWAP_INTERVAL=0
x-membw2|CONTENT=SIXPACK MEMBW=2|$(two 1920x1200 SIXPACK 1920x1080)
x-timingoff|CONTENT=SIXPACK|$(two 1920x1200 SIXPACK 1920x1080) DDB_TIMING=0
x-feed50|CONTENT=SIXPACK FEED_HZ=50|$(two 1920x1200 SIXPACK 1920x1080)
touch-2win|CONTENT=SIXPACK TOUCH=${TOUCH_POINTS:-}|$(two 1920x1200 SIXPACK 1920x1080)
1win-fs||DDB_CONFIG=$CFG/main-fs/default.yaml DDB_MAIN_OUTPUT=$M
y-syncsvs|CONTENT=SIXPACK|$(two 1920x1200 SIXPACK 1920x1080) DDB_MAIN_SYNC_SVS=1
y-syncsvs-cap2nd15|CONTENT=SIXPACK|$(two 1920x1200 SIXPACK 1920x1080) DDB_MAIN_SYNC_SVS=1 DDB_SECOND_CAP_FPS=15
y-capmain15|CONTENT=SIXPACK|$(two 1920x1200 SIXPACK 1920x1080) DDB_MAIN_CAP_FPS=15
y-1win-syncsvs||$(main 1920x1200) DDB_MAIN_SYNC_SVS=1
y-feedatt-1win|FEED_KEYS=attitude|$(main 1920x1200)
y-feedatt-six-1920x1080|CONTENT=SIXPACK FEED_KEYS=attitude|$(two 1920x1200 SIXPACK 1920x1080)
y-feedatt-2proc-six-1920x1080|CONTENT=SIXPACK FEED_KEYS=attitude|$(main 1920x1200) -- DDB_CONFIG=$CFG/solo-SIXPACK-1920x1080/default.yaml DDB_MAIN_OUTPUT=$S DDB_MAIN_TITLE=DDB-SECOND
z-diag-1win||$(main 1920x1200)
z-diag-six-1920x1080|CONTENT=SIXPACK|$(two 1920x1200 SIXPACK 1920x1080)
y-2proc-six-1920x1080|CONTENT=SIXPACK|$(main 1920x1200) -- DDB_CONFIG=$CFG/solo-SIXPACK-1920x1080/default.yaml DDB_MAIN_OUTPUT=$S DDB_MAIN_TITLE=DDB-SECOND
LIST
}
p=0
while [ $p -lt "$passes" ]; do
  p=$((p+1))
  matrix | grep -E "^($filter)" | while IFS='|' read -r label renv groups; do
    d=$OUT/$BENCH-$label-r$p
    [ -f "$d/run.log" ] && grep -q "^RESULT ok" "$d/run.log" && continue
    rm -rf "$d"
    echo "$(date -Is) start $label pass $p"
    # shellcheck disable=SC2086
    env $renv EXTRA_META="{\"bench\": \"$BENCH\", \"pass\": $p}" sh "$R" "$d" "$BENCH-$label" -- $groups
    echo "$(date -Is) done $label pass $p: $(tail -1 "$d/run.log")"
    sleep 5
  done
done
echo "$(date -Is) MATRIX DONE"
