#!/usr/bin/env python3
"""Replay metrics for a receiver session folder (SCRUM-305 / SCRUM-377).

Reads accepted_*.csv, rejected.jsonl and summary.json written by receiver.py and reports, per
stream: accepted samples, packets lost (sequence gaps), loss %, effective rate, period jitter,
longest gap, rejections by reason, and the clock estimate. It also re-decodes every rejected
packet and checks that the stored reason is still what gait_packets gives for framing/range
problems, so a session can be re-checked after a code change.

Output is deterministic (sorted keys, fixed rounding): replaying the same folder twice gives
byte-identical replay_metrics.json.

  replay.py SESSION_DIR [--expect expected.json]
"""
import argparse, binascii, csv, json, math, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gait_packets as gp  # noqa: E402


def stream_metrics(rows, lost):
    n = len(rows)
    out = {"accepted": n, "lost_by_seq": lost,
           "loss_pct": round(100.0 * lost / (n + lost), 3) if n + lost else 0.0}
    if n >= 2:
        t = [int(r["t_ms"]) for r in rows]
        d = [((b - a) % gp.TIME_MOD) for a, b in zip(t, t[1:])]
        span = sum(d)
        mean = span / len(d)
        out.update(rate_hz=round(1000.0 * (n - 1) / span, 3) if span else None,
                   period_ms_mean=round(mean, 3),
                   period_ms_std=round(math.sqrt(sum((x - mean) ** 2 for x in d) / len(d)), 3),
                   longest_gap_ms=max(d))
    return out


def replay(session):
    def rows(name):
        with open(os.path.join(session, name)) as f:
            return list(csv.DictReader(f))
    summary = json.load(open(os.path.join(session, "summary.json")))
    rejected = [json.loads(l) for l in open(os.path.join(session, "rejected.jsonl")) if l.strip()]
    mismatches = []
    for r in rejected:
        if r["reason"] in (gp.R_LENGTH, gp.R_RANGE, gp.R_KIND):
            _, reason = gp.decode(r["kind"], binascii.unhexlify(r["hex"]))
            if reason != r["reason"]:
                mismatches.append({"hex": r["hex"], "stored": r["reason"], "now": reason})
    metrics = {
        "schema": "edge-receiver-replay.v1",
        "imu": stream_metrics(rows("accepted_imu.csv"), summary["lost_by_seq"]["imu"]),
        "plantar": stream_metrics(rows("accepted_plantar.csv"), summary["lost_by_seq"]["plantar"]),
        "rejected_total": len(rejected),
        "rejected_by_reason": summary["rejected_by_reason"],
        "reason_recheck_mismatches": mismatches,
        "clock": {k: (round(v, 3) if isinstance(v, float) else v)
                  for k, v in (summary["clock"] or {}).items()},
    }
    return metrics


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("session")
    p.add_argument("--expect", help="JSON with expected values; exit 1 on any difference")
    a = p.parse_args(argv)
    m = replay(a.session)
    text = json.dumps(m, indent=1, sort_keys=True)
    open(os.path.join(a.session, "replay_metrics.json"), "w").write(text + "\n")
    print(text)
    if a.expect:
        exp = json.load(open(a.expect))
        bad = []
        for path, want in exp.items():
            cur = m
            for key in path.split("."):
                cur = cur.get(key) if isinstance(cur, dict) else None
            if cur != want:
                bad.append(f"{path}: expected {want!r}, got {cur!r}")
        for b in bad:
            print("MISMATCH", b, file=sys.stderr)
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
