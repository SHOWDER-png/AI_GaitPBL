#!/bin/sh
# SCRUM-269: camera pipeline integration test on the FRDM-i.MX95 (no person needed).
# Checks, each PASS/FAIL, exit 1 if any fails:
#   1 camera listed by libcamera (nxp/neo)          2 app opens the camera and gets frames
#   3 capture rate >= MIN_FPS over SECONDS            4 no INVALID_DATA / STALE_DATA frames
#   5 offline fixture replays pass with the board build (ctest, if fixtures/model present)
#   6 recorded clip replays through --video with the same quality counts twice (deterministic)
set -u
SECONDS_RUN=${SECONDS_RUN:-20}; MIN_FPS=${MIN_FPS:-5}
export GAIT_MODEL=${GAIT_MODEL:-models/yolov8n-pose-int8-head_fp32.onnx}
cd "$(dirname "$0")/.." || exit 1
export LIBCAMERA_PIPELINES_MATCH_LIST=nxp/neo
OUT=results/camera-pipeline-$(date -u +%Y%m%dT%H%M%SZ); mkdir -p "$OUT"
fail=0
check() { if [ "$2" = 0 ]; then echo "PASS $1"; else echo "FAIL $1"; fail=1; fi; }
cam -l 2>/dev/null | grep -q os08a20; check "1 libcamera lists os08a20" $?
./build/posture_detection --headless --skip-calibration --seconds "$SECONDS_RUN" \
  --record "$OUT/clip.avi" --stats "$OUT/live.json" > "$OUT/live.log" 2>&1
grep -q '"frames":[1-9]' "$OUT/live.json" 2>/dev/null; check "2 frames received from the camera" $?
FPS=$(sed -n 's/.*"loop_fps":\([0-9.]*\).*/\1/p' "$OUT/live.json")
awk -v f="${FPS:-0}" -v m="$MIN_FPS" 'BEGIN{exit !(f>=m)}'; check "3 loop fps ${FPS:-0} >= $MIN_FPS" $?
grep -q '"INVALID_DATA":0' "$OUT/live.json" && grep -q '"STALE_DATA":0' "$OUT/live.json"; check "4 no invalid/stale frames" $?
if [ -f models/yolov8n-pose.onnx ] && [ -d fixtures/walking ]; then
  (cd build && ctest --output-on-failure > "../$OUT/ctest.log" 2>&1); check "5 ctest (unit + fixture replays)" $?
else echo "SKIP 5 (model or fixtures not on the board)"; fi
if [ -s "$OUT/clip.avi" ]; then
  for i in 1 2; do ./build/posture_detection --headless --skip-calibration --video "$OUT/clip.avi" \
      --stats "$OUT/replay$i.json" > "$OUT/replay$i.log" 2>&1; done
  a=$(sed 's/.*"quality_counts"//' "$OUT/replay1.json"); b=$(sed 's/.*"quality_counts"//' "$OUT/replay2.json")
  [ -n "$a" ] && [ "$a" = "$b" ]; check "6 clip replay deterministic" $?
fi
echo "results: $OUT"; exit $fail
