"""Unit tests for M2 binding benchmark harness (T-010)."""
from __future__ import annotations

import unittest

from experiments.e1.benchmark import run_planted_case


class TestBindingBenchmark(unittest.TestCase):
    def test_planted_benchmark_24_and_96_report_all_fields(self) -> None:
        r24 = run_planted_case(24, copies=1, width=50)
        self.assertEqual(r24["status"], "completed")
        self.assertEqual(r24["planted_visit_recovery"], 1.0)
        self.assertEqual(r24["overflow_person_bins"], 0)
        self.assertEqual(r24["incorrect_colocation"], 0)
        self.assertIsNotNone(r24["peak_rss_mb"])
        self.assertGreater(r24["peak_rss_mb"], 0.0)

        r96 = run_planted_case(96, copies=2, width=50)
        self.assertEqual(r96["status"], "completed")
        self.assertEqual(r96["planted_visit_recovery"], 1.0)
        self.assertEqual(r96["overflow_person_bins"], 0)


if __name__ == "__main__":
    unittest.main()
