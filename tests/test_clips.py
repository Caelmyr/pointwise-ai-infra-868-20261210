import unittest

from calltrace.clips.service import board_difference, checksum, inventory, marginal, parse_sheet, reviewable_by_sector, score, source_with_clips
from calltrace.product import example, row


class TestClips(unittest.TestCase):
    def setUp(self):
        self.sheet = parse_sheet(example())

    def test_canonical_identity_is_order_independent(self):
        second = parse_sheet({**example(), "rows": list(reversed(example()["rows"]))})
        self.assertEqual(self.sheet, second)
        self.assertEqual(checksum(self.sheet), checksum(second))
        self.assertEqual(inventory(self.sheet), inventory(second))

    def test_marginal_histogram_does_not_erase_raw_scores(self):
        original = inventory(self.sheet)
        replaced = inventory(parse_sheet(example("ambiguous", True)))
        self.assertEqual(original["marginals"], replaced["marginals"])
        self.assertEqual(original["marginals"]["before"]["mean"], "9/2")
        self.assertEqual(original["marginals"]["after"]["mean"], "13/2")
        self.assertNotEqual(original["sha256"], replaced["sha256"])

    def test_scores_must_be_finite_bounded_integers(self):
        for value in (False, -1, 11, float('nan'), "0"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "listening score"):
                    score(row("a", "k", "pond", "before", value))

    def test_duplicate_clip_identity_never_reaches_pairing(self):
        payload = example()
        first = payload["rows"][0]
        payload["rows"].append({**first, "value": 7})
        with self.assertRaisesRegex(ValueError, "old-p1 appears twice"):
            parse_sheet(payload)

    def test_source_inventory_uses_immutable_observation_ids(self):
        rows = source_with_clips(self.sheet, "rec-1")
        self.assertEqual([entry["clip"] for entry in rows], ["old-p1", "old-p2", "old-s1", "old-s2"])
        self.assertEqual({entry["stage"] for entry in rows}, {"before"})
        origin = inventory(self.sheet)
        self.assertEqual(origin["source_by_sector"], {"pond": ["rec-1", "rec-2"], "shelf": ["rec-1", "rec-2"]})
        self.assertEqual(origin["listeners"], {"listen-new": 4, "listen-old": 4})

    def test_clip_identity_with_leading_zero_does_not_collide(self):
        data = {"trial": "window", "processor": "p2", "rows": [
            row("01", "w", "pond", "before", 4), row("1", "w", "pond", "after", 4),
        ]}
        names = [value.clip for value in parse_sheet(data).rows]
        self.assertEqual(names, ["01", "1"])

    def test_changed_pair_label_is_observable_without_score_change(self):
        changed = board_difference(self.sheet, parse_sheet(example("ambiguous", True)))
        self.assertEqual(len(changed["changed_rows"]), 4)
        self.assertTrue(all(r["original"]["value"] == r["candidate"]["value"] for r in changed["changed_rows"]))
        self.assertTrue(all(r["candidate"]["link"] == "swap" for r in changed["changed_rows"]))

    def test_missing_population_has_no_mean(self):
        self.assertEqual(marginal([]), {"count": 0, "mean": None, "histogram": []})
        self.assertEqual(len(reviewable_by_sector(self.sheet)), 4)
