import csv, glob, os, re, statistics as st

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
NAMES = ["ax", "ay", "az", "gx", "gy", "gz"]

def find_cols(header):
    low = [c.strip().lower() for c in header]
    idx = []
    for n in NAMES:
        kind = "accel" if n[0] == "a" else "gyro"
        ch = n[1]
        found = None
        for i, c in enumerate(low):
            if c == n or c.startswith(kind + "_" + ch) or c.startswith(n + "_"):
                found = i
                break
        idx.append(found)
    return idx

def load(path):
    header, rows = None, []
    with open(path, newline="") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(",")
            if header is None:
                header = parts
            else:
                rows.append(parts)
    return header, rows

files = sorted(p for p in glob.glob(os.path.join(DATA, "*.csv"))
               if re.match(r"[SAG]\d_", os.path.basename(p)))

results = {}
for p in files:
    header, rows = load(p)
    idx = find_cols(header)
    if None in idx:
        print("Cannot find axis columns. Header is:", header)
        raise SystemExit
    cols = [[] for _ in NAMES]
    for r in rows:
        try:
            vals = [float(r[i]) for i in idx]
        except (ValueError, IndexError):
            continue
        for k, v in enumerate(vals):
            cols[k].append(v)
    results[os.path.basename(p)[:-4]] = cols

def table(title, fn):
    print("\n" + title)
    print(f"{'file':20}" + "".join(f"{n:>10}" for n in NAMES))
    for name, cols in results.items():
        print(f"{name:20}" + "".join(f"{fn(c):10.4f}" for c in cols))

table("MEAN (accel m/s2, gyro rad/s)", st.mean)
table("STD DEV (noise)", st.pstdev)
table("MAX ABS (peak / saturation check)", lambda c: max(abs(min(c)), abs(max(c))))
