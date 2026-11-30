# SCRUM-364 Anomalies and Classification

| # | Anomaly | Evidence | Class | Follow-up |
|---|---------|----------|-------|-----------|
| 1 | Gyro saturated in first G1 run | G1_gyro_x_tilt GY peak 8.73 rad/s = 500 dps limit | Test procedure (not sensor) | None. Redone slowly as G1_redo_slow_tilt (peak 2.19 rad/s) |
| 2 | Sensor axes rotated 90° from PCB arrows | PCB arrows: X left, Y up (USB at bottom). Measured: +X toward top, +Y toward right, +Z into board. Confirmed by S1-S5, A1/A2, G1/G2 | Configuration / documentation (unconfirmed) | Check Nordic docs and devicetree for BMI270 orientation; confirm whether the PCB arrows describe the BMI270 or another sensor |
| 3 | Accel magnitude differs by orientation | \|g\| from 9.51 (S5) to 9.96 (S3) m/s²; Y offset about -0.2 m/s², Z offset about -0.07, Z scale about -0.7% | Calibration (small offsets) | Compare with BMI270 datasheet tolerance; decide if offset calibration is needed |
| 4 | Board leaned in edge-up tests | S3 AZ 0.99, S4 AZ 3.66 (about 22°), S5 AZ 0.99 | Test setup | Redo S3-S5 against a right-angle jig if exact offsets are needed (also tightens anomaly 3) |
| 5 | Gyro sign for X and Y not verified | G1/G2 show the right axis dominant but sign was not checked; only G3 (Z) has a sign check (+97.3° clockwise) | Test coverage gap | Add a one-direction rotation test for gyro X and Y |
| 6 | Small gyro bias at rest | S1 to S6 gyro mean about 0.002 to 0.004 rad/s (about 0.2 dps) | Calibration (minor) | None unless an application needs better |

Not anomalies: G3 peaked at 7.58 rad/s (87% of range, no saturation); 0 lost samples, 0 non-monotonic timestamps, 100 Hz in all runs; no hardware fault observed.