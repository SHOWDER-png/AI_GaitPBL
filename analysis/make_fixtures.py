#!/usr/bin/env python3
"""Synthetic I4 gait logs with known answers for gait_analysis.py (deterministic).

Knee angle model (degrees, 180 = straight): 178 minus a small stance flexion bump (peak 15 deg
at 15% of the stride) and a swing bump (peak `rom` deg at 72%). The right leg is half a stride
behind the left. 30 frames/s, stride 1.1 s -> cadence 109.1 steps/min.
"""
import math, os, random

HERE = os.path.dirname(os.path.abspath(__file__))
HEADER = "ts_ms,l_knee,r_knee,l_hip,r_hip,symmetry,l_phase,r_phase,squat_phase,l_compress,r_compress,infer_ms"


def bump(x, centre, width):
    d = min(abs(x - centre), 1 - abs(x - centre))
    return math.exp(-0.5 * (d / width) ** 2)


def knee(phase, rom):
    return 178 - 15 * bump(phase, 0.15, 0.05) - rom * bump(phase, 0.72, 0.09)


def session(seconds=20, stride=1.1, rom_l=60, rom_r=60, hide=0.0, walking=True, seed=3):
    rng = random.Random(seed)
    rows = [HEADER]
    for i in range(int(seconds * 30)):
        t = i / 30.0
        ph = (t / stride) % 1.0
        l = knee(ph, rom_l) if walking else 177.0
        r = knee((ph + 0.5) % 1.0, rom_r) if walking else 176.0
        l += rng.uniform(-1, 1); r += rng.uniform(-1, 1)
        if hide and rng.random() < hide:
            l = -1
        if hide and rng.random() < hide:
            r = -1
        sym = -1 if (l < 0 or r < 0) else 100 * abs(l - r) / ((l + r) / 2)
        rows.append("%.1f,%.2f,%.2f,170,170,%.2f,SWING,STANCE,STANDING,0.1,0.1,30.0" % (
            t * 1000, l, r, sym))
    return "\n".join(rows) + "\n"


CASES = {
    "normal_walk": dict(),
    "asymmetric_walk": dict(rom_r=30),
    "occluded_walk": dict(hide=0.5),
    "standing": dict(walking=False),
}


def main():
    os.makedirs(os.path.join(HERE, "fixtures"), exist_ok=True)
    for name, kw in CASES.items():
        open(os.path.join(HERE, "fixtures", name + ".csv"), "w").write(session(**kw))
        print("wrote", name)


if __name__ == "__main__":
    main()
