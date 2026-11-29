#!/usr/bin/env python3
"""Board-side receiver for Thingy:53 gait packets (SCRUM-303/375, SCRUM-305/377, part of SCRUM-192).

Runs on the FRDM-i.MX95 with the Python standard library only. Input sources:
  --fixture FILE   recorded/synthetic stream, one packet per line:
                   "<host_rx_ms> <imu|plantar> <payload hex> <crc32 hex>"   ('#' = comment)
  --udp HOST:PORT  loopback/bench transport: datagram = kind byte (1 imu, 2 plantar)
                   + 18-byte payload + CRC-32 (little-endian) of the payload
  --stdin          same line format as --fixture (e.g. piped from a BLE helper)
The BLE central itself (BlueZ, SCRUM-190/245) is a separate task: it only has to hand each
notification to Receiver.feed(kind, payload, host_rx_ms) or print fixture-format lines.

Every packet ends up in exactly one place in the session folder:
  accepted_imu.csv / accepted_plantar.csv   decoded values, node time and node time on the
                                            board clock (clock offset/drift estimate)
  rejected.jsonl                            raw hex + reason code (gait_packets.R_*)
  summary.json                              counts, loss, rates, reasons, clock estimate
"""
import argparse, binascii, csv, json, os, socket, struct, sys, time, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gait_packets as gp  # noqa: E402

KIND_BYTES = {1: gp.KIND_IMU, 2: gp.KIND_PLANTAR}
NOMINAL_MS = {gp.KIND_IMU: 10.0, gp.KIND_PLANTAR: 20.0}  # 100 Hz IMU (I5), 50 Hz FSR target


def crc32(payload):
    return zlib.crc32(payload) & 0xFFFFFFFF


class ClockSync:
    """Maps node uptime (t_ms) onto the board's monotonic clock (SCRUM-192, gap G6).

    Radio delay only ever adds time, so host_rx - t_ms is the true offset plus a non-negative
    delay. The lower envelope of that difference is the offset. Drift between the two crystals
    is the slope of the lower envelope: the minimum is taken in windows of window_ms node time
    and a line is fitted through the window minima (least squares).
    """

    def __init__(self, window_ms=2000.0):
        self.window = window_ms
        self.mins = {}  # window index -> (t_ms, diff)

    def add(self, t_ms, host_rx_ms):
        d = host_rx_ms - t_ms
        w = int(t_ms // self.window)
        if w not in self.mins or d < self.mins[w][1]:
            self.mins[w] = (t_ms, d)

    def model(self):
        pts = sorted(self.mins.values())
        if not pts:
            return None
        if len(pts) == 1:
            return {"offset_ms": pts[0][1], "drift_ppm": 0.0, "t0_ms": pts[0][0], "windows": 1}
        n = len(pts)
        mx = sum(p[0] for p in pts) / n
        my = sum(p[1] for p in pts) / n
        sxx = sum((p[0] - mx) ** 2 for p in pts)
        slope = sum((p[0] - mx) * (p[1] - my) for p in pts) / sxx if sxx else 0.0
        resid = [p[1] - (my + slope * (p[0] - mx)) for p in pts]
        return {"offset_ms": my - slope * mx, "drift_ppm": slope * 1e6, "t0_ms": 0.0,
                "windows": n, "envelope_residual_ms_max": max(abs(r) for r in resid)}

    def to_host(self, t_ms, m):
        return None if m is None else t_ms + m["offset_ms"] + m["drift_ppm"] * 1e-6 * t_ms


class Receiver:
    def __init__(self, out_dir):
        os.makedirs(out_dir, exist_ok=True)
        self.out_dir = out_dir
        self.checkers = {k: gp.StreamChecker(NOMINAL_MS[k]) for k in NOMINAL_MS}
        self.clock = ClockSync()
        self.reasons = {}
        self.received = {gp.KIND_IMU: 0, gp.KIND_PLANTAR: 0, "unknown": 0}
        self.accepted = {gp.KIND_IMU: [], gp.KIND_PLANTAR: []}
        self.rej = open(os.path.join(out_dir, "rejected.jsonl"), "w")
        self.first_rx = None
        self.last_rx = None

    def reject(self, kind, payload, host_rx_ms, reason, extra=None):
        self.reasons[reason] = self.reasons.get(reason, 0) + 1
        rec = {"host_rx_ms": round(host_rx_ms, 3), "kind": kind, "reason": reason,
               "hex": binascii.hexlify(payload).decode()}
        if extra:
            rec.update(extra)
        self.rej.write(json.dumps(rec, sort_keys=True) + "\n")

    def feed(self, kind, payload, host_rx_ms, crc=None):
        self.received[kind if kind in self.accepted else "unknown"] += 1
        self.first_rx = host_rx_ms if self.first_rx is None else self.first_rx
        self.last_rx = host_rx_ms
        if crc is not None and crc != crc32(payload):
            return self.reject(kind, payload, host_rx_ms, gp.R_CRC)
        sample, reason = gp.decode(kind, payload)
        if reason:
            return self.reject(kind, payload, host_rx_ms, reason)
        reason = self.checkers[kind].check(sample)
        if reason == gp.R_TIME_JUMP:
            # kept (it is the new reference) but recorded so a node restart is visible
            self.reasons[reason] = self.reasons.get(reason, 0) + 1
        elif reason:
            return self.reject(kind, payload, host_rx_ms, reason,
                               {"seq": sample["seq"], "t_ms": sample["t_ms"]})
        sample["host_rx_ms"] = host_rx_ms
        self.accepted[kind].append(sample)
        self.clock.add(sample["t_ms"], host_rx_ms)

    def close(self):
        self.rej.close()
        m = self.clock.model()
        with open(os.path.join(self.out_dir, "accepted_imu.csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["host_rx_ms", "seq", "t_ms", "t_board_ms", "ax", "ay", "az", "gx", "gy", "gz"])
            for s in self.accepted[gp.KIND_IMU]:
                tb = self.clock.to_host(s["t_ms"], m)
                w.writerow([f"{s['host_rx_ms']:.3f}", s["seq"], s["t_ms"], f"{tb:.3f}"]
                           + [f"{v:.3f}" for v in s["acc"] + s["gyr"]])
        with open(os.path.join(self.out_dir, "accepted_plantar.csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["host_rx_ms", "seq", "t_ms", "t_board_ms"] + list(gp.FSR_NAMES))
            for s in self.accepted[gp.KIND_PLANTAR]:
                tb = self.clock.to_host(s["t_ms"], m)
                w.writerow([f"{s['host_rx_ms']:.3f}", s["seq"], s["t_ms"], f"{tb:.3f}"] + s["fsr"])
        summary = {"schema": "edge-receiver-session.v1", "received": self.received,
                   "accepted": {k: len(v) for k, v in self.accepted.items()},
                   "lost_by_seq": {k: c.lost for k, c in self.checkers.items()},
                   "rejected_by_reason": dict(sorted(self.reasons.items())),
                   "clock": m}
        with open(os.path.join(self.out_dir, "summary.json"), "w") as f:
            json.dump(summary, f, indent=1, sort_keys=True)
        return summary


def parse_line(line):
    parts = line.split()
    if not parts or parts[0].startswith("#"):
        return None
    if len(parts) not in (3, 4):
        raise ValueError("expected '<host_rx_ms> <kind> <hex> [crc32]'")
    payload = binascii.unhexlify(parts[2])
    crc = int(parts[3], 16) if len(parts) == 4 else None
    return float(parts[0]), parts[1], payload, crc


def run_lines(rx, lines):
    for n, line in enumerate(lines, 1):
        try:
            item = parse_line(line)
        except (ValueError, binascii.Error) as e:
            rx.reasons["unparseable_line"] = rx.reasons.get("unparseable_line", 0) + 1
            print(f"line {n}: {e}", file=sys.stderr)
            continue
        if item:
            host_rx, kind, payload, crc = item
            rx.feed(kind, payload, host_rx, crc)


def run_udp(rx, addr, seconds, max_packets):
    host, port = addr.rsplit(":", 1)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((host, int(port)))
    sock.settimeout(0.5)
    end = time.monotonic() + seconds if seconds else None
    n = 0
    while (end is None or time.monotonic() < end) and (not max_packets or n < max_packets):
        try:
            data, _ = sock.recvfrom(64)
        except socket.timeout:
            continue
        now = time.monotonic() * 1000.0
        n += 1
        if len(data) < 5:
            rx.feed("unknown", data, now)
            continue
        kind = KIND_BYTES.get(data[0], "unknown")
        payload, crc = data[1:-4], struct.unpack("<I", data[-4:])[0]
        rx.feed(kind, payload, now, crc)
    sock.close()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--fixture")
    src.add_argument("--udp")
    src.add_argument("--stdin", action="store_true")
    p.add_argument("--out", required=True, help="session folder")
    p.add_argument("--seconds", type=float, default=0)
    p.add_argument("--max-packets", type=int, default=0)
    a = p.parse_args(argv)
    rx = Receiver(a.out)
    if a.fixture:
        with open(a.fixture) as f:
            run_lines(rx, f)
    elif a.stdin:
        run_lines(rx, sys.stdin)
    else:
        run_udp(rx, a.udp, a.seconds, a.max_packets)
    s = rx.close()
    print(json.dumps(s, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
