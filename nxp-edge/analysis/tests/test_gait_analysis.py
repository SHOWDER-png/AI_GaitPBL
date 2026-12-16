"""Tests for nxp-edge/analysis/gait_analysis.py (SCRUM-212, 306, 307/379, 309/381).
Run from the repo root: python3 -B -m unittest discover -s nxp-edge/analysis/tests -v"""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import gait_analysis as ga  # noqa: E402

RULES = json.load(open(ga.DEFAULT_RULES))


def run(name):
    return ga.analyse(ga.load_i4(os.path.join(ROOT, "fixtures", name + ".csv")), RULES)


def codes(res):
    return sorted(a["code"] for a in res["alerts"])


class Analysis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run([sys.executable, "-B", os.path.join(ROOT, "make_fixtures.py")],
                       check=True, capture_output=True)

    def test_normal_walk(self):
        r = run("normal_walk")
        self.assertEqual(r["schema"], "analysis-result.v1")
        for leg in ("left", "right"):
            st = r["legs"][leg]["stride_time_s"]
            self.assertGreaterEqual(st["n"], 15)
            self.assertAlmostEqual(st["mean"], 1.1, delta=0.03)
            self.assertAlmostEqual(r["legs"][leg]["knee_rom_deg"], 60, delta=8)
            sw = r["legs"][leg]["swing_share_estimate"]["mean"]
            self.assertTrue(0.15 < sw < 0.45, sw)
        self.assertAlmostEqual(r["gait"]["cadence_steps_per_min"], 120 / 1.1, delta=3)
        self.assertLess(r["gait"]["stride_time_asymmetry_pct"], 3)
        self.assertEqual(codes(r), [])

    def test_asymmetric_walk(self):
        r = run("asymmetric_walk")
        self.assertIn("LOW_KNEE_ROM_RIGHT", codes(r))
        self.assertNotIn("LOW_KNEE_ROM_LEFT", codes(r))
        self.assertIn("KNEE_ROM_ASYMMETRY", codes(r))

    def test_occluded_walk(self):
        r = run("occluded_walk")
        self.assertLess(r["gait"]["usable_fraction"], 0.6)
        self.assertEqual(codes(r), ["LOW_USABLE_DATA"])  # no clinical alerts from too little data
        for leg in ("left", "right"):
            self.assertAlmostEqual(r["legs"][leg]["stride_time_s"]["mean"], 1.1, delta=0.05)

    def test_standing_has_no_strides(self):
        r = run("standing")
        self.assertIsNone(r["gait"]["cadence_steps_per_min"])
        self.assertEqual(codes(r), ["NO_STRIDES"])
        self.assertEqual(r["alerts"][0]["severity"], "warning")

    def test_bad_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.csv")
            open(p, "w").write("a,b\n1,2\n")
            self.assertRaises(ValueError, ga.load_i4, p)
            open(p, "w").write(",".join(ga.I4_HEADER) + "\n" + "\n".join(
                ["100,170,170,170,170,1,S,S,STANDING,0,0,1", "90,170,170,170,170,1,S,S,STANDING,0,0,1"]) + "\n")
            self.assertRaises(ValueError, ga.load_i4, p)

    def test_render_is_deterministic_and_matches_golden(self):
        for name in ("normal_walk", "asymmetric_walk", "occluded_walk", "standing"):
            with self.subTest(name=name):
                a = ga.render(run(name))
                b = ga.render(run(name))
                self.assertEqual(a, b)
                golden = os.path.join(ROOT, "fixtures", "expected", name + ".txt")
                if os.environ.get("UPDATE_GOLDEN"):
                    os.makedirs(os.path.dirname(golden), exist_ok=True)
                    open(golden, "w").write(a)
                self.assertEqual(a, open(golden).read())

    def test_rules_are_data(self):
        r = run("normal_walk")
        strict = json.loads(json.dumps(RULES))
        for rule in strict["rules"]:
            if rule["code"] == "CADENCE_LOW":
                rule["threshold"] = 200.0
        self.assertIn("CADENCE_LOW", codes(ga.analyse(ga.load_i4(os.path.join(ROOT, "fixtures", "normal_walk.csv")), strict)))


if __name__ == "__main__":
    unittest.main()
