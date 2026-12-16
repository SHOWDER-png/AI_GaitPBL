# AI_GaitPBL

The AI Assist gait (walking) training system is a project designed to develop industry-ready
Physical AI engineers by building a full-stack, AI-powered hardware system for lower-limb
rehabilitation: a camera and wireless sensor nodes feed an NXP i.MX95 edge computer that
analyses the patient's gait.

[3.2 - AI Assist Gait (walking) training system.docx](https://github.com/user-attachments/files/28914640/3.2.-.AI.Assist.Gait.walking.training.system.docx)

## Repository map

The repository is split by **where the code runs**.

```
AI_GaitPBL/
├── nxp-edge/            Runs on the NXP FRDM-i.MX95 (Linux). Also builds and runs on macOS/Linux hosts.
│   ├── vision/          Camera pipeline: capture, YOLOv8 pose, joint angles, gait phase (C++, CMake)
│   │                    board/ = i.MX95 setup and on-board tests, scripts/ = fetch ONNX Runtime, deploy
│   ├── ble_receiver/    Receives IMU and plantar packets from the Thingy:53, checks and logs them
│   │                    prototypes/ = first bleak test scripts
│   └── analysis/        Aligns camera and sensor streams, computes gait metrics and alerts
│
├── nordic-node/         Runs on the Nordic Thingy:53 (nRF5340), built with nRF Connect SDK
│   ├── firmware/gait_node/      The firmware that is flashed: IMU + plantar + BLE
│   ├── firmware/experiments/    One folder per bring-up task (IMU, ADS7128, BLE hello)
│   └── hardware/  tools/
│
├── protocol/            BLE packet contract between the Thingy:53 and the i.MX95 (both sides follow it)
└── Integration/         System-wide interface contracts, synthetic fixtures and smoke tests
```

Where to start:

| I work on | Read |
|---|---|
| Camera, pose model, i.MX95 board | [nxp-edge/vision/board/FRDM_IMX95_BOARD_SETUP.md](nxp-edge/vision/board/FRDM_IMX95_BOARD_SETUP.md), [nxp-edge/vision/OFFLINE_INFERENCE.md](nxp-edge/vision/OFFLINE_INFERENCE.md) |
| Thingy:53 firmware (IMU, plantar, BLE) | [nordic-node/README.md](nordic-node/README.md), [nordic-node/FLASHING.md](nordic-node/FLASHING.md) |
| BLE packets between the two boards | [protocol/BLE_GAIT_PROTOCOL.md](protocol/BLE_GAIT_PROTOCOL.md) |
| Whole-system tests | [Integration/README.md](Integration/README.md) |

Run all host tests from the repository root (no hardware needed):

```
python3 -B -m unittest discover -s nxp-edge/vision/tests
python3 -B -m unittest discover -s nxp-edge/ble_receiver/tests
python3 -B -m unittest discover -s nxp-edge/analysis/tests
python3 -B -m unittest discover -s Integration/tests
python3 -B Integration/tools/check_contracts.py
```

## Model weights

The ONNX models used by the camera pipeline are in `nxp-edge/vision/models/`
(`yolov8n-pose.onnx` and the INT8 model used on the board). To download the FP32 model again:

```
wget -P nxp-edge/vision/models/ https://github.com/ultralytics/assets/releases/download/v8.2.0/yolov8n-pose.onnx
```

## Performance baseline — macOS M1

```
=== Performance Benchmark Report ===
Date:        [16 Aug 2026]
Platform:    macOS M1 (Apple Silicon arm64)
Model:       YOLOv8n-pose ONNX (ONNX Runtime)
Runtime:     ONNX Runtime
Resolution:  1280x720
Frames:      470
Duration:    75.5 sec

Inference time (mean):  77.8 ms   [PASS/FAIL < 100ms]
Inference time (P95):   81.8 ms
FPS (mean):             10.0      [PASS/FAIL > 15 FPS]

=== Pass/Fail ===
Infer < 100ms: PASS (77.8 ms)
FPS > 15:      FAIL (10.0 FPS)
```

## Documents

- [Software requirement](https://kmitlthailand-my.sharepoint.com/:w:/g/personal/66991004_kmitl_ac_th/cQrqueFHweLZTZsqBDdtOeXDEgUCuP_nRaLlUL-OkIKEk6PSXw)
- [Software Detailed](https://kmitlthailand-my.sharepoint.com/:w:/g/personal/66991004_kmitl_ac_th/cQqq-tuftmatTI9PysgqlKGFEgUCJWHmfLBuIUgrTI4eG73MRw)
- [Software Architecture](https://kmitlthailand-my.sharepoint.com/:w:/g/personal/66991004_kmitl_ac_th/cQoftPTDlaueTas4U90XdeBzEgUCPntfeogXZd6vp9i8rNfFuQ)
