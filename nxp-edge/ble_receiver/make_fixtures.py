#!/usr/bin/env python3
"""Synthetic packet streams for the receiver (fixture format of receiver.py), with expected results.

Writes fixtures/<name>.txt and fixtures/expected/<name>.json. Deterministic (fixed seed).
Node clock: starts at 5000 ms uptime and runs 50 ppm fast; the board receive time adds a 7 ms
true offset plus 2-14 ms radio delay, so the clock estimate has a known answer.
"""
import json, math, os, random, sys, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gait_packets as gp  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OFFSET_MS = 1_000_000.0 - 5000.0  # board monotonic ms when the node uptime is 0 (true offset)
DRIFT = 50e-6


def line(kind, payload, node_ms, rng, crc=None):
    host = OFFSET_MS + node_ms * (1 - DRIFT) + 7.0 + rng.uniform(2.0, 14.0)
    c = zlib.crc32(payload) & 0xFFFFFFFF if crc is None else crc
    return f"{host:.3f} {kind} {payload.hex()} {c:08x}"


def imu_values(i):
    ph = 2 * math.pi * i / 100.0
    return [0.5 * math.sin(ph), 9.81 * math.cos(0.1 * ph), 0.2, 1.0 * math.sin(ph), 0.1, -0.3]


def plantar_values(i):
    return [int(2000 + 1500 * math.sin(2 * math.pi * i / 50 + k)) for k in range(6)]


def stream(seconds=10, faults=False, seed=7):
    rng = random.Random(seed)
    out, t0 = [], 5000
    imu_seq, pl_seq = 65500, 10       # IMU sequence wraps during the run
    lost = {"imu": 0, "plantar": 0}
    reasons = {}
    for i in range(seconds * 100):
        t = t0 + i * 10
        p = gp.encode("imu", imu_seq, t, imu_values(i))
        skip = False
        if faults:
            if i in (120, 121, 122):            # three lost packets
                skip = True; lost["imu"] += 1
            elif i == 300:                      # duplicate
                out.append(line("imu", p, t, rng)); reasons[gp.R_DUPLICATE] = reasons.get(gp.R_DUPLICATE, 0) + 1
            elif i == 400:                      # truncated notification
                out.append(line("imu", p[:12], t, rng)); reasons[gp.R_LENGTH] = reasons.get(gp.R_LENGTH, 0) + 1
            elif i == 500:                      # corrupted in transit (CRC)
                bad = bytearray(p); bad[7] ^= 0x40
                out.append(line("imu", bytes(bad), t, rng, crc=zlib.crc32(p) & 0xFFFFFFFF))
                reasons[gp.R_CRC] = reasons.get(gp.R_CRC, 0) + 1
            elif i == 600:                      # accel far outside +/-2 g
                out.append(line("imu", gp.encode("imu", imu_seq + 1, t + 5, [30, 0, 0, 0, 0, 0]), t, rng))
                reasons[gp.R_RANGE] = reasons.get(gp.R_RANGE, 0) + 1
        if not skip:
            out.append(line("imu", p, t, rng))
        imu_seq = (imu_seq + 1) % gp.SEQ_MOD
        if i % 2 == 0:
            q = gp.encode("plantar", pl_seq, t, plantar_values(i // 2))
            if faults and i == 700:             # reordered: an old plantar packet arrives late
                out.append(line("plantar", gp.encode("plantar", pl_seq - 5, t - 50, plantar_values(0)), t, rng))
                reasons[gp.R_STALE] = reasons.get(gp.R_STALE, 0) + 1
            if faults and i == 800:             # node clock went backwards
                out.append(line("plantar", gp.encode("plantar", pl_seq, t - 3000, plantar_values(0)), t, rng))
                reasons[gp.R_TIME_BACK] = reasons.get(gp.R_TIME_BACK, 0) + 1
                pl_seq += 1
                q = gp.encode("plantar", pl_seq, t, plantar_values(i // 2))
                lost["plantar"] += 1  # the backwards packet used up one sequence number
            if faults and i == 900:             # FSR value outside 12 bit
                out.append(line("plantar", gp.encode("plantar", pl_seq, t, [5000, 0, 0, 0, 0, 0]), t, rng))
                reasons[gp.R_RANGE] = reasons.get(gp.R_RANGE, 0) + 1
            out.append(line("plantar", q, t, rng))
            pl_seq += 1
    return out, lost, reasons


def main():
    os.makedirs(os.path.join(HERE, "fixtures", "expected"), exist_ok=True)
    for name, faults in (("stream_valid", False), ("stream_faults", True)):
        lines, lost, reasons = stream(faults=faults)
        with open(os.path.join(HERE, "fixtures", name + ".txt"), "w") as f:
            f.write("# synthetic, make_fixtures.py; host_rx_ms kind hex crc32\n")
            f.write("\n".join(lines) + "\n")
        exp = {"imu.lost_by_seq": lost["imu"], "plantar.lost_by_seq": lost["plantar"], "rejected_total": sum(reasons.values()),
               "reason_recheck_mismatches": []}
        for r, n in reasons.items():
            exp["rejected_by_reason." + r] = n
        json.dump(exp, open(os.path.join(HERE, "fixtures", "expected", name + ".json"), "w"),
                  indent=1, sort_keys=True)
        print(name, len(lines), "lines", exp)


if __name__ == "__main__":
    main()
