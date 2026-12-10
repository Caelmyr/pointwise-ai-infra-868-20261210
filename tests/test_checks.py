from random import Random
import unittest

from calltrace.checks.contracts import Workload
from calltrace.checks.service import bench, compare_cuts, compare_sizes, discrepancy, fuzz
from calltrace.product import build_inputs, engine, reorder


class TestChecks(unittest.TestCase):
    def test_deterministic_replay_on_real_processing_path(self):
        load = Workload(13, 4, 31, 8)
        first = fuzz(load, build_inputs, engine, reorder=reorder)
        second = fuzz(load, build_inputs, engine, reorder=reorder)
        self.assertEqual(first, second)
        self.assertEqual(first, {"ok": True, "repeats": 8, "seed": 31, "items": 13})

    def test_benchmark_counts_tail_segment(self):
        result = bench(Workload(17, 6), build_inputs, engine)
        self.assertEqual(result["items"], 17)
        self.assertEqual(result["segments"], 3)
        self.assertEqual(result["average_segment_items"], 5.667)
        self.assertGreater(result["segments_per_second"], 0)
        self.assertGreater(result["p95_segment_ms"], 0)
        self.assertGreater(result["peak_bytes"], 0)
        expected = engine((list(build_inputs(17, Random(37))),))
        self.assertEqual(result["result"], expected)

    def test_cut_one_and_overlarge_cut_preserve_results(self):
        replayed = compare_cuts(Workload(11, 3), build_inputs, engine, [1, 3, 32])
        self.assertEqual(replayed["comparisons"], [
            {"cut": 1, "ok": True, "changes": []},
            {"cut": 3, "ok": True, "changes": []},
            {"cut": 32, "ok": True, "changes": []},
        ])

    def test_difference_keeps_missing_keys_distinct_from_null(self):
        difference = discrepancy({"null-left": None, "both": 3}, {"null-right": None, "both": 3})
        self.assertEqual(difference, [
            {"field": "null-left", "baseline": None, "candidate": None, "present_in_baseline": True, "present_in_candidate": False},
            {"field": "null-right", "baseline": None, "candidate": None, "present_in_baseline": False, "present_in_candidate": True},
        ])

    def test_replay_returns_reproducible_mismatch_evidence(self):
        def count_segments(segments):
            return {"segments": sum(1 for _ in segments)}

        result = fuzz(Workload(10, 1, 5, 5), build_inputs, count_segments, reorder=reorder)
        self.assertFalse(result["ok"])
        self.assertEqual(result["expected"], {"segments": 1})
        self.assertEqual(result["actual"], {"segments": 10})
        self.assertEqual((result["attempt"], result["seed"]), (1, 5))

    def test_sizes_retain_structural_metrics_without_evidence_payloads(self):
        result = compare_sizes(Workload(24, 4), build_inputs, engine, [3, 7, 15])
        runs = result["runs"]
        self.assertEqual([run["items"] for run in runs], [3, 7, 15])
        self.assertEqual([run["segments"] for run in runs], [1, 2, 4])
        self.assertTrue(all("result" not in run for run in runs))

    def test_size_and_cut_errors_have_specific_messages(self):
        with self.assertRaisesRegex(ValueError, "size must be"):
            Workload(0)
        with self.assertRaisesRegex(ValueError, "cut size must be a positive integer"):
            compare_cuts(Workload(3, 2), build_inputs, engine, [0])
