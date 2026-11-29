"""SCRUM-192: camera rows joined with receiver samples on the board clock."""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REPO = os.path.dirname(ROOT)
sys.path.insert(0, ROOT)
import align_streams  # noqa: E402


class Align(unittest.TestCase):
    def test_join_on_board_clock(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([sys.executable, "-B", os.path.join(REPO, "edge_receiver", "make_fixtures.py")],
                           check=True, capture_output=True)
            subprocess.run([sys.executable, "-B", os.path.join(REPO, "edge_receiver", "receiver.py"),
                            "--fixture", os.path.join(REPO, "edge_receiver", "fixtures", "stream_valid.txt"),
                            "--out", d], check=True, capture_output=True)
            # Camera at 30 fps starting when the node uptime was 6000 ms (board ~ 1,001,009 ms),
            # running 2 s; plus one row 3 s after the IMU stream ended (must stay unmatched).
            t0 = 995009.0 + 6000.0
            json.dump({"t0_monotonic_ms": t0}, open(os.path.join(d, "clock.json"), "w"))
            rows = ["ts_ms,l_knee,r_knee,l_hip,r_hip,symmetry,l_phase,r_phase,squat_phase,l_compress,r_compress,infer_ms"]
            rows += ["%.1f,170,170,170,170,1,S,S,STANDING,0,0,1" % (i * 33.3) for i in range(60)]
            rows += ["%.1f,170,170,170,170,1,S,S,STANDING,0,0,1" % 12000.0]
            open(os.path.join(d, "g.csv"), "w").write("\n".join(rows) + "\n")
            joined, rep = align_streams.align(os.path.join(d, "g.csv"), os.path.join(d, "clock.json"), d, 20.0)
            self.assertEqual(rep["camera_rows"], 61)
            self.assertEqual(rep["imu"]["matched_rows"], 60)        # 100 Hz: always within 5 ms
            self.assertLessEqual(rep["imu"]["abs_dt_ms_max"], 6.0)
            self.assertEqual(rep["plantar"]["matched_rows"], 60)    # 50 Hz: within 10 ms
            self.assertNotIn("imu_seq", joined[-1])                 # after the stream: unmatched
            self.assertIn("imu_ax", joined[0])


if __name__ == "__main__":
    unittest.main()
