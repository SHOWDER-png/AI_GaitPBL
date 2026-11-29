#!/bin/sh
# Live walking test on the FRDM-i.MX95 - needs ONE PERSON in front of the camera.
# Closes the live-run part of SCRUM-380 (frame-quality gate), SCRUM-201 (occlusion fallback +
# keypoint jump check), SCRUM-32 (camera posture analysis) and gives SCRUM-213 its first real
# session. Everything else (build, model, scripts) is already on the board.
#
# Set-up: camera 90-100 cm high, person 2-3 m away, whole legs in view, good light.
# Run from the serial console or an ssh shell:   cd /root/gait/Camera && sh board/live_walk_test.sh
# Follow the prompts; the whole run takes 75 s. Results: results/live-walk-<date>/
set -u
cd "$(dirname "$0")/.." || exit 1
export LIBCAMERA_PIPELINES_MATCH_LIST=nxp/neo
# FP32 is too slow on the A55 CPU (every frame would be STALE); use the INT8 model.
MODEL=${MODEL:-models/yolov8n-pose-int8-head_fp32.onnx}
OUT=results/live-walk-$(date -u +%Y%m%dT%H%M%SZ); mkdir -p "$OUT"
[ "$(date +%Y)" -ge 2026 ] || echo "WARNING: board clock looks wrong ($(date)); timestamps in the log will be off"
say() { printf '\n>>> %s\n' "$1"; }
say "Starting the camera. Stand facing the camera, legs straight (calibration)."
GAIT_MODEL=$MODEL ./build/posture_detection --headless --seconds 75 --record "$OUT/walk.avi" \
  --stats "$OUT/live.json" > "$OUT/live.log" 2>&1 &
APP=$!
sleep 12; say "0:12  WALK toward the camera and back, normal speed (about 25 s)."
sleep 25; say "0:37  STEP OUT of the camera view and stay out (5 s)."
sleep 5;  say "0:42  COME BACK and walk SIDEWAYS so one leg hides the other (10 s)."
sleep 10; say "0:52  Walk past a chair/box that hides your LOWER LEGS (10 s)."
sleep 10; say "1:02  Walk normally toward and away again until the end (13 s)."
wait $APP
say "Recording done. Processing..."
cp gait_data.csv "$OUT/gait_data.csv" 2>/dev/null
for jc in on off; do
  flag=""; [ $jc = off ] && flag="--no-jump-check"
  GAIT_MODEL=$MODEL ./build/posture_detection --headless --video "$OUT/walk.avi" $flag \
    --stats "$OUT/replay_jump_$jc.json" > "$OUT/replay_jump_$jc.log" 2>&1
done
python3 ../analysis/gait_analysis.py analyse "$OUT/gait_data.csv" --out "$OUT/analysis.json" \
  --report "$OUT/analysis.txt" > /dev/null 2>&1 && cat "$OUT/analysis.txt"
python3 tools/export_ml_dataset.py "$OUT/gait_data.csv" --output "$OUT/ml_dataset.csv" > "$OUT/ml_export.log" 2>&1 \
  && echo "ML export: $OUT/ml_dataset.csv" || echo "ML export failed: see $OUT/ml_export.log"
say "Quality-gate transitions seen (expect NO_PERSON at 0:37, LOW_CONFIDENCE/HELD while legs are hidden):"
grep -E "\[quality\]|\[occlusion\]|\[jump\]" "$OUT/live.log" | head -40
echo; grep -h "Performance\|Frame quality\|Occlusion summary\|Keypoint jump" "$OUT/live.log"
echo "results: $OUT   (copy back with: imx.py pull, or scp when the network is up)"
