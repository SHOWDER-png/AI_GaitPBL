"""Thingy:53 -> FRDM-i.MX95 gait packets (Nordic/protocol/BLE_GAIT_PROTOCOL.md) and their checks.

SCRUM-304 / SCRUM-376: validate schema, timestamps, framing and checksums.

Wire format (little-endian, 18 bytes, one sample per notification):
  IMU      u16 seq | u32 t_ms | i16 acc[3] (0.001 m/s^2) | i16 gyr[3] (0.001 rad/s)
  plantar  u16 seq | u32 t_ms | i16 raw[6] ADS7128 counts (L heel, L ball, L toe, R heel, R ball, R toe)

Checksum: the protocol has none on purpose; BLE already protects every link-layer packet with a
24-bit CRC and drops bad ones, so a damaged notification never reaches the receiver. What can
still go wrong end to end is loss, duplication, reordering, wrong length and bad values, so those
are what is checked here. Fixtures and the UDP loopback add their own CRC-32 (see receiver.py)
because UDP/files do not give that guarantee.

Every check returns a reason code (never raises), so the receiver can store the packet with why it
was rejected (rejected.jsonl) instead of dropping it silently.
"""
import math
import struct

PACKET_LEN = 18
SEQ_MOD = 1 << 16
TIME_MOD = 1 << 32

KIND_IMU = "imu"
KIND_PLANTAR = "plantar"
FSR_NAMES = ("l_heel", "l_ball", "l_toe", "r_heel", "r_ball", "r_toe")

# Ranges. IMU: configured BMI270 ranges from the frozen contract I5 (accel +/-2 g, gyro +/-500 dps)
# with 10 % margin; plantar: ADS7128 is 12-bit.
G = 9.80665
ACC_LIMIT = 2.0 * G * 1.1          # m/s^2
GYR_LIMIT = math.radians(500) * 1.1  # rad/s
FSR_MIN, FSR_MAX = 0, 4095

# Reason codes (stable strings: they are stored and counted).
R_LENGTH = "bad_length"
R_KIND = "unknown_kind"
R_RANGE = "value_out_of_range"
R_DUPLICATE = "duplicate_seq"
R_STALE = "out_of_order"
R_TIME_BACK = "time_went_backwards"
R_TIME_JUMP = "time_jump"
R_CRC = "crc_mismatch"

_FMT = struct.Struct("<HI6h")


def encode(kind, seq, t_ms, values):
    """Build a packet. IMU values: 3 acc (m/s^2) + 3 gyr (rad/s); plantar: 6 raw counts."""
    if kind == KIND_IMU:
        ints = [max(-32768, min(32767, int(round(v * 1000.0)))) for v in values]
    elif kind == KIND_PLANTAR:
        ints = [max(-32768, min(32767, int(v))) for v in values]
    else:
        raise ValueError(kind)
    return _FMT.pack(seq % SEQ_MOD, t_ms % TIME_MOD, *ints)


def decode(kind, payload):
    """-> (sample dict, None) or (None, reason). Checks framing and value ranges only."""
    if kind not in (KIND_IMU, KIND_PLANTAR):
        return None, R_KIND
    if len(payload) != PACKET_LEN:
        return None, R_LENGTH
    seq, t_ms, *raw = _FMT.unpack(payload)
    s = {"kind": kind, "seq": seq, "t_ms": t_ms}
    if kind == KIND_IMU:
        acc = [v / 1000.0 for v in raw[:3]]
        gyr = [v / 1000.0 for v in raw[3:]]
        if any(abs(a) > ACC_LIMIT for a in acc) or any(abs(g) > GYR_LIMIT for g in gyr):
            s.update(acc=acc, gyr=gyr)
            return s, R_RANGE
        s.update(acc=acc, gyr=gyr)
    else:
        if any(v < FSR_MIN or v > FSR_MAX for v in raw):
            s.update(fsr=list(raw))
            return s, R_RANGE
        s.update(fsr=list(raw))
    return s, None


def seq_delta(prev, cur):
    """Forward distance from prev to cur on the 16-bit ring (0 = same)."""
    return (cur - prev) % SEQ_MOD


class StreamChecker:
    """Per-characteristic order/time checks. One instance per kind.

    Accepts a sample when its sequence number moves forward (gaps are counted as lost packets,
    not rejected) and its node time does not go backwards. A forward sequence step of more than
    half the ring is treated as a stale/reordered packet, a step of 0 as a duplicate.
    t_ms may wrap at 2^32 (49.7 days of uptime); larger backwards steps are rejected.
    max_time_jump_ms: node time moving forward much more than the sequence step explains is
    flagged (e.g. node reboot without the receiver noticing).
    """

    def __init__(self, nominal_period_ms, max_time_jump_ms=2000):
        self.nominal = nominal_period_ms
        self.max_jump = max_time_jump_ms
        self.last_seq = None
        self.last_t = None
        self.lost = 0
        self.accepted = 0

    def check(self, sample):
        seq, t = sample["seq"], sample["t_ms"]
        if self.last_seq is None:
            self._take(seq, t)
            return None
        d = seq_delta(self.last_seq, seq)
        if d == 0:
            return R_DUPLICATE
        if d > SEQ_MOD // 2:
            return R_STALE
        dt = (t - self.last_t) % TIME_MOD
        if dt > TIME_MOD // 2:
            return R_TIME_BACK
        if dt > self.max_jump + d * self.nominal:
            # Accept the packet as a new reference (the node probably restarted), but say so.
            self.lost += d - 1
            self._take(seq, t)
            return R_TIME_JUMP
        self.lost += d - 1
        self._take(seq, t)
        return None

    def _take(self, seq, t):
        self.last_seq, self.last_t = seq, t
        self.accepted += 1
