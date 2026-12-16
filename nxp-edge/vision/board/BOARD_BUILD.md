# Building and running the camera app natively on the FRDM-i.MX95

Connecting to the board (cables, serial console, Wi-Fi, ssh): see `CONNECT_AND_CONTROL.md`.

Closes the open items of `PORTING.md` (SCRUM-176): the app now builds **on the board** against
the image's own OpenCV 4.12.0 and ONNX Runtime 1.23.2; no Yocto SDK or image rebuild is needed.

## Why it works

The NXP image (6.18-whinlatter) ships the libraries but no C++ headers:

| | Library on the board | Headers used |
|---|---|---|
| OpenCV | `/usr/lib/libopencv_*.so.412` (4.12.0, NXP build, GStreamer YES) | upstream OpenCV 4.12.0 module headers + `opencv_modules.hpp` and `cv_cpu_config.h` written to match the board build (Baseline NEON FP16) |
| ONNX Runtime | `/usr/lib/libonnxruntime.so.1` (1.23.2, providers Neutron + CPU) | newer ONNX Runtime headers (API 32); the app selects **API level 23** at start-up (`src/ort_compat.h`, `-DGAIT_ORT_API_VERSION=23`). The C API table only grows, so this is safe. |

The headers live in a small kit, `imx95_sdk.tar.xz` (1 MB, not in git: it is generated, see
"Rebuilding the kit"). The board's `g++ 15.2`, `cmake 4.1.2` do the build.

## Build (on the board)

```
cd /root/gait && tar -xJf imx95_sdk.tar.xz            # once
cd /root/gait/Camera
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
  -DOpenCV_DIR=/root/gait/imx95_sdk/cmake \
  -DONNXRUNTIME_ROOT=/root/gait/imx95_sdk/onnxruntime \
  -DORT_LIB=/usr/lib/libonnxruntime.so.1 -DGAIT_ORT_API_VERSION=23
cmake --build build -j6                                # about 90 s
(cd build && ctest)                                    # unit tests; replays need models/ + fixtures/
```

Verified 29 Nov 2026: all targets build; `frame_quality_tests`, `occlusion_fallback_tests`,
`board_camera_tests`, `keypoint_jump_tests`, `offline_validation_tests` pass on the board;
`ldd` shows `libopencv_*.so.412` and `libonnxruntime.so.1` from `/usr/lib`.

## Run

```
export LIBCAMERA_PIPELINES_MATCH_LIST=nxp/neo
./build/posture_detection --headless --seconds 30 --stats live.json      # camera, no display
./build/posture_detection --headless --video clip.avi --stats r.json      # replay a recording
GAIT_MODEL=models/yolov8n-pose-int8-head_fp32.onnx ./build/posture_detection --headless ...
```
Options: `--record FILE.avi` saves raw frames for later replay/tuning, `--skip-calibration`,
`--no-jump-check`. Without `--headless` it opens a window (needs Weston on the display).

## Board scripts

| Script | Task | Needs a person? |
|---|---|---|
| `board/live_walk_test.sh` | SCRUM-380/201/32 live run, SCRUM-213 first real session | **yes**, one person walking |
| `board/camera_pipeline_test.sh` | SCRUM-269 camera pipeline integration test | no |
| `board/thermal_stress.sh` | SCRUM-248 sustained-load thermal test | no |
| `board/npu_benchmark.py` | SCRUM-194/246/235 CPU vs NPU latency and accuracy | no |

## Copying files without a network

All interfaces were down on 29 Nov (no Ethernet cable, Wi-Fi not joined), so files went over the
USB debug cable with `board/imx_serial.py` (Mac side, needs `pyserial`):

```
python3 board/imx_serial.py run 'uname -a'
python3 board/imx_serial.py push local.tar.xz /root/gait/local.tar.xz   # ~7 KB/s, checksummed, resumable
python3 board/imx_serial.py pull /root/gait/Camera/results/x.json x.json
```
With an Ethernet cable (or Wi-Fi joined on the board) use `scripts/deploy.sh` / scp instead; it is
about 1000x faster.

## Rebuilding the kit

On a Mac/Linux host: sparse-clone `opencv` tag `4.12.0` (`modules/*/include`, `include/`), copy
the module headers into `opencv/include/opencv4`, add `opencv2/opencv.hpp`, write
`opencv2/opencv_modules.hpp` (HAVE_OPENCV_* for the copied modules) and `cv_cpu_config.h`
(content in the kit), copy any ONNX Runtime >= 1.23 `include/onnxruntime` tree, add
`cmake/OpenCVConfig.cmake` (in the kit). Rebuild when the board image's OpenCV changes.
