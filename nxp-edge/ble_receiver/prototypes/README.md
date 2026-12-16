# prototypes — first BLE test scripts (moved from Nordic/edge_receiver)

`plantar_rx.py` and `gatt_test_client.py` are the first laptop/i.MX95 scripts that read the
Thingy:53 over BLE with `bleak`. The validated receiver is one folder up (`../receiver.py`).
The text below is the original plan for this folder, kept for reference.

Runs on the FRDM-IMX95 (Linux). Connects to the Thingy:53 `GaitNode`, subscribes to the
IMU and plantar characteristics, decodes packets per `../../../protocol/BLE_GAIT_PROTOCOL.md`,
and logs them with the i.MX95 receive time so they can be aligned with the camera stream
in `../../vision/`.

Output CSV columns (proposal):
- IMU: `rx_time_utc, seq, t_ms, ax_mps2, ay_mps2, az_mps2, gx_rads, gy_rads, gz_rads`
  (same units as `firmware/experiments/imu_bmi270_c29`)
- Plantar: `rx_time_utc, seq, t_ms, l_heel, l_ball, l_toe, r_heel, r_ball, r_toe`
