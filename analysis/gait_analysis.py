#!/usr/bin/env python3
"""Gait analysis from the camera gait log (I4 gait_data.csv).

  SCRUM-212        gait cycle timing: strides, cadence, swing/stance estimate per leg
  SCRUM-306        analysis result schema (analysis-result.v1) and alert rules
  SCRUM-307/379    fixture-driven gait/posture analysis
  SCRUM-309/381    render the result locally (text) and verify it is deterministic

Standard library only (runs on the FRDM-i.MX95 as is).

  gait_analysis.py analyse gait_data.csv [--rules alert_rules.json] [--out result.json]
                   [--report report.txt]

Method (knee angle, front camera; 180 deg = straight knee, -1 = not visible):
  * Each leg's knee angle is cleaned (only visible samples), median-filtered over 5 samples.
  * A stride is the time between two consecutive knee-flexion peaks (local minima of the angle)
    that are at least min_prominence_deg below the surrounding maxima and min_stride_s apart.
    Peak flexion happens once per stride, in early swing.
  * Swing share: fraction of each stride where the knee is flexed past the midpoint between that
    stride's straightest and most-bent angle. Knee flexion only approximates the swing phase
    (it starts a little before toe-off), so it is reported as an estimate, not foot-contact
    timing; plantar pressure (FSR) is the reference for contact once it is available.
  * Strides further than 40% from the leg's median stride are dropped (a missed peak while the
    leg was hidden would otherwise merge two strides).
  * Knee range of motion = median over strides of (straightest - most bent) angle.
  * Cadence (steps/min) = 120 / mean stride time (two steps per stride).
  * When the data-quality gate fails (too few usable frames) only data-quality alerts are raised.
"""
import argparse, csv, json, math, os, statistics, sys

SCHEMA = "analysis-result.v1"
DEFAULT_RULES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "alert_rules.json")
I4_HEADER = ["ts_ms", "l_knee", "r_knee", "l_hip", "r_hip", "symmetry", "l_phase", "r_phase",
             "squat_phase", "l_compress", "r_compress", "infer_ms"]


def r3(x):
    return None if x is None else round(float(x), 3)


def load_i4(path):
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    if not rows or rows[0] != I4_HEADER:
        raise ValueError("not an I4 gait log (header mismatch)")
    out = []
    for r in rows[1:]:
        if len(r) != len(I4_HEADER):
            raise ValueError("row with %d columns" % len(r))
        out.append({"t": float(r[0]) / 1000.0, "l": float(r[1]), "r": float(r[2]),
                    "sym": float(r[5])})
    for a, b in zip(out, out[1:]):
        if b["t"] <= a["t"]:
            raise ValueError("timestamps must increase")
    return out


def median5(xs):
    out = []
    for i in range(len(xs)):
        w = sorted(xs[max(0, i - 2):i + 3])
        out.append(w[len(w) // 2])
    return out


def leg_cycles(t, a, min_prom, min_stride, max_stride):
    """Knee-flexion peaks -> strides. Returns dict with peaks, strides and swing shares."""
    if len(a) < 5:
        return {"samples": len(a), "strides": [], "peaks_s": [], "swing_share": [], "rom_deg": None}
    s = median5(a)
    peaks = []
    for i in range(1, len(s) - 1):
        if s[i] < s[i - 1] and s[i] <= s[i + 1]:
            lo, hi = max(0, i - 15), min(len(s), i + 16)
            if min(max(s[lo:i + 1]), max(s[i:hi])) - s[i] >= min_prom:
                if peaks and t[i] - t[peaks[-1]] < min_stride:
                    if s[i] < s[peaks[-1]]:
                        peaks[-1] = i
                    continue
                peaks.append(i)
    strides, swing, roms = [], [], []
    pairs = [(p, q) for p, q in zip(peaks, peaks[1:]) if min_stride <= t[q] - t[p] <= max_stride]
    # A missed flexion peak (leg hidden at that moment) merges two strides into one: drop strides
    # far from this leg's median instead of reporting them.
    if pairs:
        med = statistics.median(t[q] - t[p] for p, q in pairs)
        pairs = [(p, q) for p, q in pairs if 0.6 * med <= t[q] - t[p] <= 1.4 * med]
    for p, q in pairs:
        dt = t[q] - t[p]
        seg = s[p:q + 1]
        mid = (max(seg) + min(seg)) / 2.0
        ts = t[p:q + 1]
        flexed = sum(ts[k + 1] - ts[k] for k in range(len(seg) - 1)
                     if (seg[k] + seg[k + 1]) / 2.0 < mid)
        strides.append(dt)
        swing.append(flexed / dt)
        roms.append(max(seg) - min(seg))
    # Range of motion is reported per stride (while walking), never for standing still.
    return {"samples": len(a), "strides": strides, "peaks_s": [t[i] for i in peaks],
            "swing_share": swing, "rom_deg": statistics.median(roms) if roms else None}


def stats(xs):
    if not xs:
        return {"n": 0, "mean": None, "sd": None, "cv_pct": None}
    m = statistics.fmean(xs)
    sd = statistics.pstdev(xs) if len(xs) > 1 else 0.0
    return {"n": len(xs), "mean": r3(m), "sd": r3(sd), "cv_pct": r3(100 * sd / m) if m else None}


def analyse(rows, rules):
    p = rules["parameters"]
    out = {"schema": SCHEMA, "source": {"frames": len(rows),
                                        "duration_s": r3(rows[-1]["t"] - rows[0]["t"]) if rows else 0}}
    legs = {}
    for leg in ("l", "r"):
        vis = [(x["t"], x[leg]) for x in rows if 0 <= x[leg] <= 180]
        c = leg_cycles([v[0] for v in vis], [v[1] for v in vis], p["min_prominence_deg"],
                       p["min_stride_s"], p["max_stride_s"])
        legs[leg] = {
            "visible_fraction": r3(len(vis) / len(rows)) if rows else 0.0,
            "knee_rom_deg": r3(c["rom_deg"]),
            "stride_time_s": stats(c["strides"]),
            "swing_share_estimate": stats(c["swing_share"]),
            "flexion_peaks_s": [r3(x) for x in c["peaks_s"]],
        }
    out["legs"] = {"left": legs["l"], "right": legs["r"]}
    all_strides = []
    for leg in ("l", "r"):
        m = legs[leg]["stride_time_s"]["mean"]
        if m:
            all_strides.append(m)
    mean_stride = statistics.fmean(all_strides) if all_strides else None
    sym = [x["sym"] for x in rows if x["sym"] >= 0]
    lm, rm = legs["l"]["stride_time_s"]["mean"], legs["r"]["stride_time_s"]["mean"]
    lr, rr = legs["l"]["knee_rom_deg"], legs["r"]["knee_rom_deg"]
    out["gait"] = {
        "cadence_steps_per_min": r3(120.0 / mean_stride) if mean_stride else None,
        "stride_time_asymmetry_pct": r3(100 * abs(lm - rm) / ((lm + rm) / 2)) if lm and rm else None,
        "knee_rom_asymmetry_pct": r3(100 * abs(lr - rr) / ((lr + rr) / 2)) if lr and rr else None,
        # Frame-by-frame L/R knee angle difference from the app (I4 "symmetry"). Meaningful for
        # squats and standing tests; in walking the legs are half a stride apart, so it is high
        # even for a perfectly symmetric gait. Reported, not used by the walking alert rules.
        "knee_symmetry_index_mean_pct": r3(statistics.fmean(sym)) if sym else None,
        "usable_fraction": r3(min(legs["l"]["visible_fraction"], legs["r"]["visible_fraction"])),
    }
    out["alerts"] = evaluate_rules(out, rules["rules"])
    out["rules_version"] = rules["version"]
    return out


def lookup(result, path):
    cur = result
    for k in path.split("."):
        if not isinstance(cur, dict) or k not in cur:
            return None
        cur = cur[k]
    return cur


def evaluate_rules(result, rules):
    alerts = []
    gate = [r for r in rules if r.get("data_quality_gate")]
    usable = True
    for rule in gate:
        v = lookup(result, rule["metric"])
        if v is not None and ((v < rule["threshold"]) if rule["op"] == "<" else (v > rule["threshold"])):
            usable = False
    for rule in rules:
        if rule.get("needs_usable_data") and not usable:
            continue  # too little data: do not raise clinical-looking alerts from noise
        v = lookup(result, rule["metric"])
        if v is None:
            if rule.get("when_missing"):
                alerts.append({"code": rule["code"], "severity": rule["when_missing"],
                               "metric": rule["metric"], "value": None,
                               "message": rule["message_missing"]})
            continue
        op, thr = rule["op"], rule["threshold"]
        hit = (v < thr) if op == "<" else (v > thr) if op == ">" else False
        if hit:
            alerts.append({"code": rule["code"], "severity": rule["severity"], "metric": rule["metric"],
                           "value": v, "threshold": thr, "message": rule["message"]})
    order = {"warning": 0, "info": 1}
    return sorted(alerts, key=lambda a: (order.get(a["severity"], 9), a["code"]))


def render(result):
    """Plain-text report. Deterministic: same result -> same bytes."""
    g, L, R = result["gait"], result["legs"]["left"], result["legs"]["right"]
    f = lambda v, unit="": "n/a" if v is None else (f"{v:.1f}{unit}" if isinstance(v, float) else f"{v}{unit}")
    lines = ["Gait session summary (%s, rules %s)" % (result["schema"], result["rules_version"]),
             "Frames: %d over %s s; usable: %s" % (result["source"]["frames"], f(result["source"]["duration_s"]),
                                                  f(None if g["usable_fraction"] is None else 100 * g["usable_fraction"], "%")),
             "Cadence: %s steps/min" % f(g["cadence_steps_per_min"]),
             "Stride time: left %s s (n=%d), right %s s (n=%d); difference %s" % (
                 f(L["stride_time_s"]["mean"]), L["stride_time_s"]["n"],
                 f(R["stride_time_s"]["mean"]), R["stride_time_s"]["n"], f(g["stride_time_asymmetry_pct"], "%")),
             "Knee range of motion: left %s deg, right %s deg" % (f(L["knee_rom_deg"]), f(R["knee_rom_deg"])),
             "Swing share (estimate from knee flexion): left %s, right %s" % (
                 f(None if L["swing_share_estimate"]["mean"] is None else 100 * L["swing_share_estimate"]["mean"], "%"),
                 f(None if R["swing_share_estimate"]["mean"] is None else 100 * R["swing_share_estimate"]["mean"], "%")),
             "Knee range-of-motion difference: %s" % f(g["knee_rom_asymmetry_pct"], "%"),
             "Alerts:"]
    if not result["alerts"]:
        lines.append("  none")
    for a in result["alerts"]:
        lines.append("  [%s] %s: %s" % (a["severity"].upper(), a["code"], a["message"]))
    return "\n".join(lines) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analyse")
    a.add_argument("csv")
    a.add_argument("--rules", default=DEFAULT_RULES)
    a.add_argument("--out")
    a.add_argument("--report")
    args = p.parse_args(argv)
    rules = json.load(open(args.rules))
    result = analyse(load_i4(args.csv), rules)
    text = json.dumps(result, indent=1, sort_keys=True) + "\n"
    if args.out:
        open(args.out, "w").write(text)
    rep = render(result)
    if args.report:
        open(args.report, "w").write(rep)
    sys.stdout.write(rep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
