# imu_validation_c29 (SCRUM-364)

Stationary and controlled-motion validation of the standalone IMU data from C29's Thingy:53 (BMI270, ±2 g, ±500 dps, 100 Hz). Captured over USB with `capture_c29.ps1` (from SCRUM-362).

**Result: PASS with noted anomalies. No hardware fault observed.**

## Observed sensor frame
USB port at bottom of the board, top face up: +X toward the top edge, +Y toward the right edge, +Z into the board (top-up reads AZ ≈ -9.8 m/s²). This is rotated 90° from the X/Y arrows printed on the PCB. Accel in m/s², gyro in rad/s.

## Files
| File | What it is |
|---|---|
| `test_matrix.md` | Test plan with expected vs measured values and pass/fail per run |
| `anomalies.md` | Anomalies, classification (configuration / calibration / hardware) and follow-ups |
| `analysis_summary.txt` | Mean, std dev and max-abs tables for all runs |
| `check_signs_output.txt` | Gyro Z sign check (clockwise from top = +97.3° for a ~90° turn) |
| `analyze_s364.py`, `check_signs.py` | Analysis scripts; read CSVs from `data/` |
| `capture_c29.ps1` | Capture script used for all runs |
| `data/` | Raw evidence: for each of 12 runs a `.csv`, `_raw.txt` and `_metrics.txt` |

## Runs
- S1-S6: stationary, 60 s (top up, top down, left edge up, USB edge up, right edge up, top up repeat)
- A1, A2: accel slides along sensor Y (left-right) and X (forward-back), 15 s
- G1, G2, G3: gyro tilts and spin, 15 s. `G1_gyro_x_tilt` hit the 500 dps limit (too fast) and is rejected; `G1_redo_slow_tilt` is the valid G1.

## Re-run the analysis
    python analyze_s364.py
    python check_signs.py

## Known limitations
Edge-up tests were not perfectly vertical (S4 leaned about 22°), gyro X/Y signs are not yet verified, and the axis mapping vs the PCB arrows is not yet confirmed against Nordic docs. See `anomalies.md`.
