import os; path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "G3_gyro_z_spin.csv")
header, rows = None, []
for line in open(path):
    line = line.strip()
    if not line or line.startswith("#"):
        continue
    p = line.split(",")
    if header is None:
        header = [h.strip().lower() for h in p]
    else:
        rows.append(p)

gz = next(i for i, h in enumerate(header) if h == "gz" or h.startswith("gyro_z") or h.startswith("gz_"))
t = header.index("t_us")
vals = [(float(r[t]) / 1e6, float(r[gz])) for r in rows]

first_t, first_g = next((s, g) for s, g in vals if abs(g) > 1.0)
sign = 1 if first_g > 0 else -1
print("first rotation at", round(first_t, 2), "s, gz =", round(first_g, 2), "rad/s")
print("sign of first rotation:", "POSITIVE" if sign > 0 else "NEGATIVE")

angle, prev = 0.0, None
for s, g in vals:
    if s < first_t - 0.05:
        continue
    if prev is not None:
        angle += g * (s - prev)
    prev = s
    if g * sign < -0.3:
        break
print("angle of first rotation:", round(angle * 57.2958, 1), "degrees")
