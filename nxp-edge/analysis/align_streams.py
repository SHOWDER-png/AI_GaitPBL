#!/usr/bin/env python3
"""Join the camera gait log with IMU / plantar samples on the board clock (SCRUM-192).

  align_streams.py gait_data.csv gait_data.clock.json RECEIVER_SESSION_DIR
                   [--tolerance-ms 20] [--out joined.csv]

Time bases:
  camera   board monotonic = t0_monotonic_ms (gait_data.clock.json) + ts_ms (I4 row)
  IMU/FSR  board monotonic = t_board_ms (edge_receiver accepted_*.csv, node time mapped through
           the receiver's clock estimate)
Each camera row is paired with the nearest IMU and plantar sample; a pair farther apart than
--tolerance-ms (20 ms = requirement AG-SWR-205) is left empty and counted as unmatched.
Reports matched fractions and the time differences of the matches.
"""
import argparse, bisect, csv, json, statistics, sys


def load_stream(path):
    with open(path) as f:
        rows = list(csv.DictReader(f))
    rows.sort(key=lambda r: float(r["t_board_ms"]))
    return [float(r["t_board_ms"]) for r in rows], rows


def nearest(times, t):
    i = bisect.bisect_left(times, t)
    best = None
    for j in (i - 1, i):
        if 0 <= j < len(times) and (best is None or abs(times[j] - t) < abs(times[best] - t)):
            best = j
    return best


def align(gait_csv, clock_json, session, tol):
    t0 = json.load(open(clock_json))["t0_monotonic_ms"]
    with open(gait_csv) as f:
        cam = list(csv.DictReader(f))
    streams = {k: load_stream(f"{session}/accepted_{k}.csv") for k in ("imu", "plantar")}
    joined, report = [], {"camera_rows": len(cam), "tolerance_ms": tol}
    diffs = {k: [] for k in streams}
    for row in cam:
        tb = t0 + float(row["ts_ms"])
        out = dict(row, t_board_ms=f"{tb:.3f}")
        for k, (times, rows) in streams.items():
            j = nearest(times, tb)
            if j is not None and abs(times[j] - tb) <= tol:
                diffs[k].append(times[j] - tb)
                for key, v in rows[j].items():
                    if key not in ("host_rx_ms", "t_board_ms"):
                        out[f"{k}_{key}"] = v
        joined.append(out)
    for k, d in diffs.items():
        report[k] = {"samples": len(streams[k][0]), "matched_rows": len(d),
                     "matched_fraction": round(len(d) / len(cam), 4) if cam else 0.0,
                     "abs_dt_ms_mean": round(statistics.fmean(abs(x) for x in d), 3) if d else None,
                     "abs_dt_ms_max": round(max(abs(x) for x in d), 3) if d else None}
    return joined, report


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("gait_csv"); p.add_argument("clock_json"); p.add_argument("session")
    p.add_argument("--tolerance-ms", type=float, default=20.0)
    p.add_argument("--out")
    a = p.parse_args(argv)
    joined, report = align(a.gait_csv, a.clock_json, a.session, a.tolerance_ms)
    if a.out and joined:
        keys = sorted({k for r in joined for k in r}, key=lambda k: (k not in joined[0], k))
        with open(a.out, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys, restval="")
            w.writeheader(); w.writerows(joined)
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
