"""Tests for edge_receiver (SCRUM-303/304/305, 375/376/377, clock part of SCRUM-192).
Run from the repo root: python3 -B -m unittest discover -s nxp-edge/ble_receiver/tests -v"""
import filecmp, json, os, shutil, socket, struct, subprocess, sys, tempfile, threading, time, unittest, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import gait_packets as gp  # noqa: E402
import receiver as rcv  # noqa: E402
import replay  # noqa: E402


class Packets(unittest.TestCase):
    def test_round_trip(self):
        p = gp.encode("imu", 7, 123456, [1.234, -9.81, 0.0, 0.5, -0.25, 3.0])
        self.assertEqual(len(p), 18)
        s, r = gp.decode("imu", p)
        self.assertIsNone(r)
        self.assertEqual((s["seq"], s["t_ms"]), (7, 123456))
        self.assertAlmostEqual(s["acc"][1], -9.81, places=3)
        q, r = gp.decode("plantar", gp.encode("plantar", 1, 2, [0, 1, 2, 3, 4, 4095]))
        self.assertIsNone(r)
        self.assertEqual(q["fsr"], [0, 1, 2, 3, 4, 4095])

    def test_framing_and_ranges(self):
        p = gp.encode("imu", 1, 1, [0] * 6)
        self.assertEqual(gp.decode("imu", p[:17])[1], gp.R_LENGTH)
        self.assertEqual(gp.decode("imu", p + b"\0")[1], gp.R_LENGTH)
        self.assertEqual(gp.decode("bogus", p)[1], gp.R_KIND)
        self.assertEqual(gp.decode("imu", gp.encode("imu", 1, 1, [25, 0, 0, 0, 0, 0]))[1], gp.R_RANGE)
        self.assertEqual(gp.decode("imu", gp.encode("imu", 1, 1, [0, 0, 0, 10, 0, 0]))[1], gp.R_RANGE)
        self.assertEqual(gp.decode("plantar", gp.encode("plantar", 1, 1, [4096, 0, 0, 0, 0, 0]))[1], gp.R_RANGE)
        self.assertEqual(gp.decode("plantar", gp.encode("plantar", 1, 1, [-1, 0, 0, 0, 0, 0]))[1], gp.R_RANGE)

    def test_stream_order(self):
        c = gp.StreamChecker(10)
        mk = lambda seq, t: {"seq": seq, "t_ms": t}
        self.assertIsNone(c.check(mk(65534, 1000)))
        self.assertIsNone(c.check(mk(65535, 1010)))
        self.assertIsNone(c.check(mk(2, 1040)))          # wrap + 2 lost
        self.assertEqual(c.lost, 2)
        self.assertEqual(c.check(mk(2, 1040)), gp.R_DUPLICATE)
        self.assertEqual(c.check(mk(65000, 900)), gp.R_STALE)
        self.assertEqual(c.check(mk(3, 900)), gp.R_TIME_BACK)
        self.assertEqual(c.check(mk(3, 60000)), gp.R_TIME_JUMP)  # restart-like jump: new reference
        self.assertIsNone(c.check(mk(4, 60010)))
        d = gp.StreamChecker(10)
        self.assertIsNone(d.check(mk(1, 2**32 - 5)))
        self.assertIsNone(d.check(mk(2, 5)))              # t_ms wrap at 2^32


class Sessions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        subprocess.run([sys.executable, "-B", os.path.join(ROOT, "make_fixtures.py")],
                       check=True, capture_output=True)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_fixture(self, name, out):
        rcv.main(["--fixture", os.path.join(ROOT, "fixtures", name + ".txt"), "--out", out])
        return replay.main([out, "--expect", os.path.join(ROOT, "fixtures", "expected", name + ".json")])

    def test_expected_results(self):
        for name in ("stream_valid", "stream_faults"):
            with self.subTest(name=name):
                self.assertEqual(self.run_fixture(name, os.path.join(self.tmp, name)), 0)

    def test_every_packet_accounted_for(self):
        out = os.path.join(self.tmp, "f")
        self.run_fixture("stream_faults", out)
        s = json.load(open(os.path.join(out, "summary.json")))
        rejected = sum(1 for _ in open(os.path.join(out, "rejected.jsonl")))
        self.assertEqual(sum(s["received"].values()), sum(s["accepted"].values()) + rejected)

    def test_clock_estimate(self):
        out = os.path.join(self.tmp, "v")
        self.run_fixture("stream_valid", out)
        m = json.load(open(os.path.join(out, "summary.json")))["clock"]
        # make_fixtures: true offset 995000 ms + 7 ms, delay >= 2 ms; drift -50 ppm
        self.assertLess(abs(m["offset_ms"] - 995009.0), 1.0)
        self.assertLess(abs(m["drift_ppm"] - (-50.0)), 10.0)

    def test_replay_is_deterministic(self):
        a, b = os.path.join(self.tmp, "a"), os.path.join(self.tmp, "b")
        self.run_fixture("stream_faults", a)
        self.run_fixture("stream_faults", b)
        for f in ("accepted_imu.csv", "accepted_plantar.csv", "rejected.jsonl", "summary.json",
                  "replay_metrics.json"):
            self.assertTrue(filecmp.cmp(os.path.join(a, f), os.path.join(b, f), shallow=False), f)

    def test_udp_loopback(self):
        out = os.path.join(self.tmp, "udp")
        port = 47000 + os.getpid() % 1000
        t = threading.Thread(target=rcv.main, args=(["--udp", f"127.0.0.1:{port}", "--out", out,
                                                     "--max-packets", "6", "--seconds", "10"],))
        t.start()
        time.sleep(0.5)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        def send(kind_byte, payload, crc=None):
            c = zlib.crc32(payload) & 0xFFFFFFFF if crc is None else crc
            s.sendto(bytes([kind_byte]) + payload + struct.pack("<I", c), ("127.0.0.1", port))
        for i in range(3):
            send(1, gp.encode("imu", i, 1000 + 10 * i, [0, 9.8, 0, 0, 0, 0]))
        send(2, gp.encode("plantar", 0, 1000, [100] * 6))
        p = gp.encode("plantar", 1, 1020, [100] * 6)
        send(2, p, crc=1234)                                 # damaged
        send(9, p)                                           # unknown kind byte
        t.join(15)
        self.assertFalse(t.is_alive())
        summ = json.load(open(os.path.join(out, "summary.json")))
        self.assertEqual(summ["accepted"], {"imu": 3, "plantar": 1})
        self.assertEqual(summ["rejected_by_reason"].get(gp.R_CRC), 1)
        self.assertEqual(summ["rejected_by_reason"].get(gp.R_KIND), 1)


if __name__ == "__main__":
    unittest.main()
