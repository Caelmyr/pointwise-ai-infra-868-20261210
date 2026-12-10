import unittest

from calltrace.clips._scores import parse_sheet
from calltrace.pairing import _witness
from calltrace.pairing._links import indexed, resolve
from calltrace.pairing.service import score_segments
from calltrace.product import example
from calltrace.records.contracts import Conflict


def sheet_and_groups(payload):
    sheet = parse_sheet(payload)
    confirmed, missing = resolve(indexed([sheet.rows]))
    return sheet, confirmed, missing


def book(trial, witness, links, station="edge-02", window="north-interval"):
    return {
        "trial": trial,
        "witness": witness,
        "links": [
            {"before": old, "after": new, "sector": area, "station": station, "window": window}
            for old, new, area in links
        ],
    }


class TestWitnessFeasibility(unittest.TestCase):
    def setUp(self):
        self.payload = example("uncertain", True)
        self.sheet, self.confirmed, self.missing = sheet_and_groups(self.payload)

    def register(self, links=None, witness="card-review"):
        if links is None:
            links = [
                ("old-s1", "new-s1", "shelf"),
                ("old-s1", "new-s2", "shelf"),
                ("old-s2", "new-s1", "shelf"),
                ("old-s2", "new-s2", "shelf"),
            ]
        return _witness.parse_witness(
            book("uncertain", witness, links), self.sheet, self.missing, self.confirmed
        )

    def test_example_has_improvement_bounds_three_quarters_to_one(self):
        result = score_segments([self.sheet.rows], [self.register()])
        panel = result["panel"]
        self.assertEqual(panel["confirmed_pairs"], 2)
        self.assertEqual(panel["maximum_pairs"], 4)
        self.assertEqual(panel["improved_count_support"], [3, 4])
        self.assertEqual(panel["improvement_fraction_support"], ["1", "3/4"])
        self.assertEqual(panel["improvement_bounds"], {"minimum": "3/4", "maximum": "1"})
        self.assertEqual(panel["uncovered_clips"], [])

    def test_both_maximum_matchings_are_materialized_with_strict_positive_rule(self):
        result = score_segments([self.sheet.rows], [self.register()])
        group = result["feasibility"]["groups"][0]
        self.assertEqual(group["maximum_matching_size"], 2)
        self.assertEqual(group["maximum_matchings"], 2)
        self.assertEqual(group["improved_support"], [1, 2])
        improved = sorted(matching["improved"] for matching in group["matchings"])
        self.assertEqual(improved, [1, 2])
        # The -4 pairing is a genuine non-improvement, never confused with undecided.
        statuses = {entry["status"]: 0 for entry in group["edge_status"]}
        for entry in group["edge_status"]:
            statuses[entry["status"]] = entry["edges"]
        self.assertEqual(statuses["possible-improving"], 3)
        self.assertEqual(statuses["possible-non-improving"], 1)
        self.assertTrue(group["undecided"])
        self.assertEqual(group["forced_pairs"], [])

    def test_order_batching_and_sorting_keep_bounds_identical(self):
        witness = self.register()
        rows = self.sheet.rows
        reference = score_segments([rows], [witness])
        shuffled = tuple(reversed(rows))
        batched = score_segments((shuffled[:3], (), shuffled[3:5], shuffled[5:]), [witness])
        reordered_book = {**witness, "links": list(reversed(witness["links"]))}
        reordered = score_segments([rows], [reordered_book])
        self.assertEqual(batched, reference)
        self.assertEqual(reordered, reference)

    def test_forced_edge_is_distinguished_from_an_undecided_pair(self):
        # new-s1 has only one incident witness edge; the unique maximum matching
        # therefore forces two pairs and excludes the surplus old-s2/new-s2 edge.
        witness = self.register([
            ("old-s1", "new-s2", "shelf"),
            ("old-s2", "new-s1", "shelf"),
            ("old-s2", "new-s2", "shelf"),
        ])
        group = score_segments([self.sheet.rows], [witness])["feasibility"]["groups"][0]
        self.assertEqual(sorted(group["forced_pairs"], key=lambda p: p["before"]), [
            {"before": "old-s1", "after": "new-s2", "delta": 8},
            {"before": "old-s2", "after": "new-s1", "delta": -4},
        ])
        by_pair = {(edge["before"], edge["after"]): edge for edge in group["candidate_edges"]}
        self.assertEqual(by_pair[("old-s2", "new-s1")]["participation"], "forced")
        self.assertEqual(by_pair[("old-s2", "new-s2")]["participation"], "excluded")
        self.assertEqual(group["maximum_matchings"], 1)
        self.assertEqual(group["improved_support"], [1])

    def test_each_clip_is_used_at_most_once_inside_a_matching(self):
        witness = self.register()
        for matching in score_segments([self.sheet.rows], [witness])["feasibility"]["groups"][0]["matchings"]:
            before = [pair["before"] for pair in matching["pairs"]]
            after = [pair["after"] for pair in matching["pairs"]]
            self.assertEqual(len(before), len(set(before)))
            self.assertEqual(len(after), len(set(after)))

    def test_uncovered_clips_are_reported_not_force_paired(self):
        witness = self.register([("old-s1", "new-s1", "shelf")])
        group = score_segments([self.sheet.rows], [witness])["feasibility"]["groups"][0]
        self.assertEqual(group["maximum_matching_size"], 1)
        self.assertEqual(group["uncovered_clips"], {
            "before": ["old-s2"],
            "after": ["new-s2"],
        })
        self.assertTrue(group["undecided"])

    def test_zero_delta_is_a_real_non_improvement_not_an_open_pair(self):
        payload = example("flat", True)
        for entry in payload["rows"]:
            if entry["sector"] == "shelf":
                entry["value"] = 6
        sheet, confirmed, missing = sheet_and_groups(payload)
        links = [
            ("old-s1", "new-s1", "shelf"),
            ("old-s1", "new-s2", "shelf"),
            ("old-s2", "new-s1", "shelf"),
            ("old-s2", "new-s2", "shelf"),
        ]
        witness = _witness.parse_witness(book("flat", "w", links), sheet, missing, confirmed)
        group = score_segments([sheet.rows], [witness])["feasibility"]["groups"][0]
        self.assertTrue(all(edge["delta"] == 0 for edge in group["candidate_edges"]))
        self.assertTrue(all(edge["status"] == "possible-non-improving" for edge in group["candidate_edges"]))
        self.assertEqual(group["improved_bounds"], {"minimum": 0, "maximum": 0})

    def test_witness_must_stay_in_same_sector_station_and_window(self):
        # A foreign-sector clip cannot enter a comparison.
        foreign_sector = book("uncertain", "bad-sector", [("old-p1", "new-s1", "pond")])
        with self.assertRaisesRegex(ValueError, "sector|unresolved group|documented fine-grained"):
            _witness.parse_witness(foreign_sector, self.sheet, self.missing, self.confirmed)
        # A witness in a different cell is valid as its own book; the edges it
        # contributes stay grouped under that single station/window.
        foreign = book("uncertain", "foreign", [("old-s1", "new-s1", "shelf")],
                       station="edge-99", window="other-interval")
        parsed = _witness.parse_witness(foreign, self.sheet, self.missing, self.confirmed)
        group = score_segments([self.sheet.rows], [parsed])["feasibility"]["groups"][0]
        self.assertEqual(group["cells"], [{"station": "edge-99", "window": "other-interval"}])

    def test_candidates_for_one_group_must_share_station_and_window(self):
        mixed = {
            "trial": "uncertain",
            "witness": "mixed-cell",
            "links": [
                {"before": "old-s1", "after": "new-s1", "sector": "shelf",
                 "station": "edge-02", "window": "north-interval"},
                {"before": "old-s1", "after": "new-s2", "sector": "shelf",
                 "station": "edge-03", "window": "north-interval"},
            ],
        }
        parsed = _witness.parse_witness(mixed, self.sheet, self.missing, self.confirmed)
        with self.assertRaisesRegex(ValueError, "share one station and one window"):
            score_segments([self.sheet.rows], [parsed])

    def test_witness_cannot_reopen_a_documented_fine_pair(self):
        witness = book("uncertain", "reopen", [("old-p1", "new-p1", "pond")])
        with self.assertRaisesRegex(ValueError, "documented fine-grained pair"):
            _witness.parse_witness(witness, self.sheet, self.missing, self.confirmed)

    def test_duplicate_and_unknown_links_are_rejected(self):
        witness = book("uncertain", "dup", [
            ("old-s1", "new-s1", "shelf"),
            ("old-s1", "new-s1", "shelf"),
        ])
        with self.assertRaisesRegex(ValueError, "listed twice"):
            _witness.parse_witness(witness, self.sheet, self.missing, self.confirmed)
        ghost = book("uncertain", "ghost", [("ghost", "new-s1", "shelf")])
        with self.assertRaisesRegex(ValueError, "unknown clip"):
            _witness.parse_witness(ghost, self.sheet, self.missing, self.confirmed)

    def test_witness_trial_must_match_sheet(self):
        witness = book("other-trial", "w", [("old-s1", "new-s1", "shelf")])
        with self.assertRaisesRegex(ValueError, "does not match"):
            _witness.parse_witness(witness, self.sheet, self.missing, self.confirmed)

    def test_conflicting_witness_books_raise_conflict(self):
        first = self.register([("old-s1", "new-s1", "shelf")], witness="book-a")
        second = book("uncertain", "book-b", [("old-s1", "new-s1", "shelf")],
                      station="edge-77", window="north-interval")
        second = _witness.parse_witness(second, self.sheet, self.missing, self.confirmed)
        with self.assertRaisesRegex(Conflict, "disagree"):
            score_segments([self.sheet.rows], [first, second])

    def test_group_without_witness_edges_is_marked_open(self):
        feasibility = _witness.feasible_associations(self.missing, [], self.sheet.rows)
        group = feasibility["groups"][0]
        self.assertFalse(group["covered_by_witness"])
        self.assertEqual(group["maximum_matching_size"], 0)
        self.assertEqual(group["uncovered_clips"]["before"], ["old-s1", "old-s2"])

    def test_matching_list_truncation_keeps_exact_bounds_and_flags_itself(self):
        class Record:
            def __init__(self, value):
                self.value = value

        size = 6
        before = [f"b{i}" for i in range(size)]
        after = [f"a{j}" for j in range(size)]
        scores = {clip: Record(5) for clip in before + after}
        group = {"sector": "shelf", "label": "dense", "before": before, "after": after}
        edges = {(b, a): ("shelf", "station", "window") for b in before for a in after}
        result = _witness._group_feasibility(group, edges, scores)
        # K_6,6 has 6! = 720 distinct maximum matchings.
        self.assertEqual(result["maximum_matchings"], 720)
        self.assertEqual(len(result["matchings"]), _witness.MATCHING_LIST_CAP)
        self.assertTrue(result["matchings_truncated"])
        # All deltas are zero, so the exact support is {0} despite 720 matchings.
        self.assertEqual(result["improved_support"], [0])
        self.assertEqual(result["improved_bounds"], {"minimum": 0, "maximum": 0})
        small = _witness._group_feasibility(
            {"sector": "shelf", "label": "small", "before": before[:2], "after": after[:2]},
            {(b, a): ("shelf", "station", "window") for b in before[:2] for a in after[:2]},
            scores,
        )
        self.assertFalse(small["matchings_truncated"])


class TestPanelThreshold(unittest.TestCase):
    def test_threshold_separation_when_only_some_matchings_pass(self):
        from fractions import Fraction
        from calltrace.verdicts._policy import Rule

        payload = example("uncertain", True)
        sheet, _, missing = sheet_and_groups(payload)
        links = [
            ("old-s1", "new-s1", "shelf"),
            ("old-s1", "new-s2", "shelf"),
            ("old-s2", "new-s1", "shelf"),
            ("old-s2", "new-s2", "shelf"),
        ]
        witness = _witness.parse_witness(book("uncertain", "w", links), sheet, missing, [])
        summary = score_segments([sheet.rows], [witness])
        assessment = _witness.threshold_assessment(summary["panel"], Rule(2, Fraction("7/8")))
        self.assertEqual(assessment, {"all_matchings_pass": False, "some_matching_passes": True})
        easy = _witness.threshold_assessment(summary["panel"], Rule(2, Fraction("3/4")))
        self.assertEqual(easy, {"all_matchings_pass": True, "some_matching_passes": True})
        impossible = _witness.threshold_assessment(summary["panel"], Rule(2, Fraction("11/10")))
        self.assertEqual(impossible, {"all_matchings_pass": False, "some_matching_passes": False})
        boundary = _witness.threshold_assessment(summary["panel"], Rule(2, Fraction("3/4")))
        self.assertEqual(boundary, {"all_matchings_pass": True, "some_matching_passes": True})


if __name__ == "__main__":
    unittest.main()
