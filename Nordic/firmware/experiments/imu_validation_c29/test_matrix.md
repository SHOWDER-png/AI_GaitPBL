# SCRUM-364 Test Matrix and Results - C29 Thingy:53 (BMI270, ±2 g, ±500 dps, 100 Hz)

Observed sensor frame (USB port at bottom of board, top face up): +X toward the top edge (away from USB), +Y toward the right edge, +Z into the board (down). Accel in m/s², gyro in rad/s.

| ID | Capture file | Orientation / motion | Expected | Measured | Result |
|----|--------------|----------------------|----------|----------|--------|
| S1 | S1_top_up | Flat, top up, 60 s | AZ ≈ -9.81, others ≈ 0 | AX -0.02, AY -0.14, AZ -9.80 | PASS |
| S2 | S2_top_down | Flat, top down, 60 s | AZ ≈ +9.81 | AX 0.09, AY -0.26, AZ +9.67 | PASS |
| S3 | S3_x_edge_up | Left edge up, 60 s | AY ≈ -9.81 | AX 0.00, AY -9.91, AZ 0.99 | PASS (board leaned about 6°) |
| S4 | S4_usb_edge_up | USB (bottom) edge up, 60 s | AX ≈ -9.81 | AX -8.98, AY -0.21, AZ 3.66 | PASS (board leaned about 22°, \|g\| 9.70) |
| S5 | S5_right_edge_up | Right edge up, 60 s | AY ≈ +9.81 | AX -0.02, AY +9.46, AZ 0.99 | PASS (\|g\| 9.51, -3%) |
| S6 | S6_top_up_repeat | Repeat of S1, 60 s | Same as S1 | AZ -9.80 (diff 0.001), AX diff 0.05 | PASS |
| A1 | A1_acc_x_slide | Slide left-right, 15 s | AY dominant | AY std 1.50, peak 6.51 | PASS |
| A2 | A2_acc_y_slide | Slide forward-back, 15 s | AX dominant | AX std 1.60, peak 5.35 | PASS |
| G1 | G1_redo_slow_tilt | Tilt forward-back, 15 s | GY dominant, no saturation | GY peak 2.19, GX 1.58 | PASS (axis only, sign not checked) |
| G1 (first try) | G1_gyro_x_tilt | Same, too fast | - | GY peak 8.73 = 500 dps limit | REJECTED (saturated) |
| G2 | G2_gyro_y_tilt | Tilt left-right, 15 s | GX dominant | GX peak 2.62, GY 1.27 | PASS (axis only, sign not checked) |
| G3 | G3_gyro_z_spin | Spin clockwise from top, 15 s | GZ positive | First rotation +97.3°, peak 7.58 | PASS |

Timing (all runs): 0 lost samples, 0 non-monotonic timestamps, 100 Hz, device counters dropped=0 read_errors=0.