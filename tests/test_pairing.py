import unittest

from calltrace.clips.service import parse_sheet, score
from calltrace.pairing.service import paired_evidence, scope_changes, score_segments, transition_matrix, unmatched_sources
from calltrace.product import example, row


class TestPairing(unittest.TestCase):
    def setUp(self):
        self.clear = parse_sheet(example())
        self.swap = parse_sheet(example("ambiguous", True))

    def test_documented_pairs_are_exact_and_improve(self):
        assessed = score_segments([self.clear.rows])
        self.assertEqual(assessed["unresolved"], [])
        self.assertEqual(assessed["total"], {"improved": 4, "tied": 0, "degraded": 0, "pairs": 4,
                         "improvement_fraction": "1", "mean_change": "2"})

    def test_ambiguous_group_never_double_counts_an_after_clip(self):
        result = score_segments([self.swap.rows])
        self.assertEqual(result["total"]["pairs"], 2)
        self.assertEqual(result["unresolved"], [{"sector": "shelf", "label": "swap", "reason": "ambiguous-label",
                                                "before": ["old-s1", "old-s2"], "after": ["new-s1", "new-s2"]}])
        ambiguous = unmatched_sources(self.swap.rows, result)
        self.assertEqual(len(ambiguous), 4)
        self.assertEqual({row["sector"] for row in ambiguous}, {"shelf"})

    def test_equal_labels_do_not_match_across_sectors(self):
        samples = [score(row("p-old", "link", "pond", "before", 3)), score(row("s-new", "link", "shelf", "after", 5))]
        result = score_segments([samples])
        self.assertEqual(result["total"]["pairs"], 0)
        self.assertIsNone(result["total"]["improvement_fraction"])
        self.assertEqual([r["reason"] for r in result["unresolved"]], ["unpaired", "unpaired"])

    def test_batch_cut_and_permutation_produce_exact_equal_results(self):
        full = score_segments([self.clear.rows])
        shuffled = list(reversed(self.clear.rows))
        cut = score_segments(([shuffled[0]], [], shuffled[1:6], shuffled[6:]))
        self.assertEqual(cut, full)
        self.assertEqual([row["delta"] for row in cut["paired"]], [2, 2, 2, 2])

    def test_ties_and_degradation_have_explicit_counts(self):
        payload = example()
        for line in payload["rows"]:
            if line["clip"] == "new-s1":
                line["value"] = 2
            elif line["clip"] == "new-s2":
                line["value"] = 4
        current = score_segments([parse_sheet(payload).rows])["total"]
        self.assertEqual(current["mean_change"], "0")
        self.assertEqual(current["improvement_fraction"], "1/2")
        self.assertEqual((current["tied"], current["degraded"]), (1, 1))

    def test_transition_matrix_retains_original_ordinal_scores(self):
        result = score_segments([self.clear.rows])
        evidence = paired_evidence(self.clear.rows, result)
        matrix = transition_matrix(evidence)
        self.assertEqual(matrix[0], {"sector": "pond", "before": 3, "after": 5, "pairs": 1})
        self.assertEqual(matrix[-1], {"sector": "shelf", "before": 8, "after": 10, "pairs": 1})
        self.assertEqual(sum(row["pairs"] for row in matrix), 4)

    def test_remapped_rows_do_not_count_as_changed_pairs_in_pond(self):
        old, new = (score_segments([sheet.rows]) for sheet in (self.clear, self.swap))
        change = scope_changes(old, new)
        self.assertEqual({r["sector"] for r in change["retained"]}, {"pond"})
        self.assertEqual({r["sector"] for r in change["lost"]}, {"shelf"})
        self.assertEqual(change["new"], [])
        self.assertEqual((change["unresolved_before"], change["unresolved_after"]), (0, 1))
