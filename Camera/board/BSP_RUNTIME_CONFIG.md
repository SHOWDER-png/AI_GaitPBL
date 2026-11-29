# FRDM-i.MX95 BSP and runtime configuration (SCRUM-302, SCRUM-374)

Recorded on the board over the debug console, 29 Nov 2026 (read-only checks, nothing installed
in the system; project files only under `/root/gait`). Earlier baseline: `FRDM_IMX95_BOARD_SETUP.md`.

| Item | Value |
|---|---|
| Board / hostname | NXP FRDM-IMX95, `imx95-15x15-lpddr4x-frdm` |
| Image | NXP i.MX Release Distro `fsl-imx-xwayland` 6.18-whinlatter |
| Kernel | `6.18.2-1.0.0-gf49f45233f7b` SMP PREEMPT, aarch64 |
| CPU / RAM / rootfs | 6x Cortex-A55; 7684 MB RAM; `/dev/root` 11 GB, 3.7 GB free |
| Camera | OS08A20 on MIPI CSI1 (`i2c@42540000`, 0x36); `cam -l` lists it with `LIBCAMERA_PIPELINES_MATCH_LIST=nxp/neo`; tuning file `/usr/share/libcamera/ipa/nxp/neo/os08a20.yaml`; IPA `NXPNEO_IPA_v0.0.0+6489-lf-6.18.2-1.0.0` |
| Video nodes | `/dev/video0`..`video60`, `/dev/media0`..`media8` |
| Display | one DRM connector reports `connected` (HDMI EDID issue from 5 Nov not re-tested) |
| OpenCV | 4.12.0 (`opencv-4.12.0.imx`, contrib), libraries in `/usr/lib/libopencv_*.so.412`, Python `cv2` 4.12.0; GStreamer 1.26.6, V4L2, QT6/GTK3, TBB; **no C++ headers / opencv4.pc** |
| ONNX Runtime | 1.23.2, `/usr/lib/libonnxruntime.so.1`; Python providers `NeutronExecutionProvider`, `CPUExecutionProvider`; no headers |
| TFLite / NPU delegates | `libtensorflow-lite.so.2.19.0`, `libneutron_delegate.so`, `liblitert_neutron_delegate.so` |
| Compilers | `g++ (GCC) 15.2.0`, `cmake 4.1.2` (native builds work, see `BOARD_BUILD.md`) |
| Thermal zones at idle | 38.7 C, 38.7 C (three further zones read 105.0 C = trip points / unused sensors) |
| Network | `eth0`, `eth1`, `mlan0` (Wi-Fi), `uap0`, `wfd0`, `can0/1` all **DOWN**; no IP |
| Bluetooth | `bluetoothctl list` shows no controller (IW612 BT not brought up) |
| Clock | was 6 Aug 2025 at boot; set to UTC from the Mac and written to the RTC (`hwclock -w`) on 29 Nov 2026 |
| Debug console | J1 USB-C, WCH quad serial; port 1 = Linux `ttyLP0` 115200 8N1, port 3 = System Manager debug monitor |

## What still needs a person

* **Network**: plug an Ethernet cable into the board (same network as the Mac), or join Wi-Fi
  on the board (`mlan0`) with the network password, so `deploy.sh`/scp can replace the serial copy.
* **Bluetooth**: the BLE central tasks (SCRUM-190/245) first need the IW612 Bluetooth controller up
  (`hciattach`/firmware load per NXP's i.MX Linux User's Guide); not done here.
* **RTC battery**: if the clock is wrong again after a power cycle, the RTC has no backup supply;
  enable NTP once the network is up (`timedatectl set-ntp true`).
