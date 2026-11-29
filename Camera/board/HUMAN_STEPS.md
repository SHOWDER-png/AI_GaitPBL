# Steps that need a person (camera + i.MX95 work, 29 Nov 2026)

Everything else is built, installed under `/root/gait` on the board and tested. These steps need
hands, eyes or an account. Do them in this order; each says what it unblocks.

## 1. Give the board a network (5 min) - unblocks fast copying, NTP, model downloads

Either plug an **Ethernet cable** from the board's RJ45 to the router/switch the Mac is on, or join
**Wi-Fi** on the board (you type the password; nobody else should):

```
# on the board (serial console: screen /dev/cu.usbmodem01234567891 115200)
ip link set eth0 up && udhcpc -i eth0          # cable
# or Wi-Fi: connmanctl / wpa_supplicant per the NXP i.MX Linux User's Guide (interface mlan0)
ip -br addr                                    # note the IP
timedatectl set-ntp true                       # keep the clock right
```
Then from the Mac: `ssh root@<ip>` works and `scripts/deploy.sh` / scp replace the serial copy.

## 2. Live walking test (5 min, one person) - closes SCRUM-380, SCRUM-32, live part of SCRUM-201, first real session for SCRUM-213

Camera 90-100 cm high, person 2-3 m away, whole legs visible, good light.
```
cd /root/gait/Camera && sh board/live_walk_test.sh
```
Follow the prompts (stand, walk, step out of view, walk sideways so one leg hides the other,
walk behind a chair). It prints the quality-gate / occlusion / jump-check transitions, the gait
analysis and the ML export. Check that:
- stepping out of view shows `NO_PERSON` (not a frozen angle),
- hidden legs show `HELD` for at most 300 ms then `OCCLUDED`, never invented angles,
- `[jump]` lines appear when a leg is hidden behind the other (the case confidence cannot see).
Copy `results/live-walk-*/` back (scp, or `board/imx_serial.py pull`) and attach to SCRUM-380.

If the gate is too strict/loose on real footage, replay the recording with other thresholds
instead of walking again: `./build/posture_detection --headless --video results/live-walk-*/walk.avi`.

## 3. Look at the screen (2 min) - display check

Connect the monitor to HDMI, start Weston (`systemctl start weston`), run
`./build/posture_detection` without `--headless`. The 5 Nov note said the 7" screen had an empty
EDID; the board now reports a connected display, but nobody has looked at it.

## 4. eIQ Toolkit (needs an NXP account) - SCRUM-244

The board side is ready (ONNX Runtime with the Neutron provider, TFLite Neutron delegate). The host
eIQ Toolkit (Neutron converter, model tool) is a download behind an NXP login: install it on the
Mac or a Linux PC. Only needed if the ONNX Runtime Neutron path is not enough (see the NPU
benchmark results) or for the TFLite path.

## 5. Bluetooth controller - before SCRUM-190/245 (BLE central, Plyfah)

`bluetoothctl list` shows no controller: the IW612 Bluetooth part is not brought up in this
image. Follow the NXP guide for loading the IW612 BT firmware (`hciattach`/`btnxpuart`). The
receiver (`edge_receiver/`) is ready to take packets from whatever BLE central is written.

## 6. Jira and Git (10 min)

- Push the branch `camera-imx-board` (bundle in `~/AI_Gait_board_work/`) and open one PR to main.
  It includes the SCRUM-176 port-prep commit that PR #26 never delivered to main.
- Close duplicate subtasks: SCRUM-298/299/300 (done as SCRUM-370/371/372), SCRUM-301 (done as
  SCRUM-373), SCRUM-308 (same as SCRUM-380).
- Thresholds in `analysis/alert_rules.json` are engineering placeholders: have them reviewed
  before any alert is shown to a patient.
