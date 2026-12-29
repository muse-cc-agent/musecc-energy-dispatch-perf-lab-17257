import unittest

from gridguard import bench


class BenchTests(unittest.TestCase):
    def test_bench_accepts_all_seeded_orders(self):
        result = bench(records=4000, seed=17257)
        self.assertEqual(result["accepted"], 4000)
        self.assertEqual(result["rejected"], 0)
        self.assertLess(result["seconds"], 5)
        self.assertLess(result["peak_rss_mb"], 128)

    def test_bench_is_deterministic_for_a_seed(self):
        first = bench(records=800, seed=42)
        second = bench(records=800, seed=42)
        self.assertEqual(first["checksum"], second["checksum"])
        other = bench(records=800, seed=43)
        self.assertNotEqual(first["checksum"], other["checksum"])

    def test_bench_rejects_non_positive_records(self):
        with self.assertRaises(ValueError):
            bench(records=0)
        with self.assertRaises(ValueError):
            bench(records=-5)


if __name__ == "__main__":
    unittest.main()
