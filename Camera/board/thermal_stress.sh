#!/bin/sh
# SCRUM-248: sustained-load thermal test on the FRDM-i.MX95.
# Runs pose inference continuously (posture_detection --video on a looped clip, or the camera)
# for DURATION seconds and logs every thermal zone, CPU frequency and inference speed every 5 s.
#   board/thermal_stress.sh [DURATION_S=600] [MODEL=models/yolov8n-pose-int8-head_fp32.onnx] [SOURCE=camera|FILE]
# Output: results/thermal-<date>/thermal.csv, app.log, summary.txt
set -u
DUR=${1:-600}; MODEL=${2:-models/yolov8n-pose-int8-head_fp32.onnx}; SRC=${3:-camera}
cd "$(dirname "$0")/.." || exit 1
OUT=results/thermal-$(date -u +%Y%m%dT%H%M%SZ); mkdir -p "$OUT"
export LIBCAMERA_PIPELINES_MATCH_LIST=nxp/neo
ZONES=$(ls -d /sys/class/thermal/thermal_zone* 2>/dev/null)
{ printf "t_s"; for z in $ZONES; do printf ",%s" "$(cat "$z/type")"; done; printf ",cpu0_khz\n"; } > "$OUT/thermal.csv"
if [ "$SRC" = camera ]; then ARGS=""; else ARGS="--video $SRC"; fi
( i=0; while [ $i -lt $((DUR / 60 + 1)) ]; do
    GAIT_MODEL=$MODEL ./build/posture_detection --headless --skip-calibration --seconds 60 $ARGS \
      --stats "$OUT/stats_$i.json" >> "$OUT/app.log" 2>&1; i=$((i + 1)); done ) &
APP=$!
T0=$(date +%s)
while [ $(( $(date +%s) - T0 )) -lt "$DUR" ]; do
  { printf "%s" $(( $(date +%s) - T0 )); for z in $ZONES; do printf ",%s" "$(cat "$z/temp")"; done
    printf ",%s\n" "$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq 2>/dev/null || echo -1)"; } >> "$OUT/thermal.csv"
  sleep 5
done
kill $APP 2>/dev/null; pkill -f "posture_detection --headless" 2>/dev/null
dmesg | grep -i -E "thermal|throttl|critical" | tail -20 > "$OUT/dmesg_thermal.txt"
awk -F, 'NR==1{for(i=2;i<NF;i++)h[i]=$i; next} {for(i=2;i<NF;i++){if($i>m[i])m[i]=$i; if(NR==2)f[i]=$i; l[i]=$i}}
  END{for(i in h) printf "%s: start %.1f C, max %.1f C, end %.1f C\n", h[i], f[i]/1000, m[i]/1000, l[i]/1000}' \
  "$OUT/thermal.csv" | sort > "$OUT/summary.txt"
grep -h -o '"loop_fps":[0-9.]*\|"infer_ms_mean":[0-9.]*' "$OUT"/stats_*.json | tr '\n' ' ' >> "$OUT/summary.txt"; echo >> "$OUT/summary.txt"
cat "$OUT/summary.txt"; echo "results: $OUT"
