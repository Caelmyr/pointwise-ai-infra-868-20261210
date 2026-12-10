import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from calltrace.product import Application, demo, example
from calltrace.records.contracts import Conflict, NotFound


class TestVerdicts(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "calls.sqlite"
        self.app = Application(self.db)
        self.initial = demo(self.app)

    def adjudicate(self, name, trial="clear", threshold="7/8", minimum=2):
        return self.app.run("certify", {"certificate": name, "trial": trial, "rule": {
            "minimum_pairs": minimum, "threshold": threshold,
        }})

    def test_demo_uses_full_documented_scope(self):
        result = self.initial["certificate"]
        self.assertEqual(result["result"], "approved")
        self.assertEqual(result["processor"], "quiet-v2")
        self.assertEqual(result["rule"], {"minimum_pairs": 2, "threshold": "7/8"})
        self.assertEqual([entry["clip"] for entry in result["scope"]], ["old-p1", "old-p2", "old-s1", "old-s2"])
        self.assertEqual(self.initial["job"]["paired_after"], "new-p1")

    def test_unresolved_scores_hold_document_and_allow_no_new_scope(self):
        self.app.run("load", example("ambiguous", True))
        result = self.adjudicate("ambiguous-review", "ambiguous")
        self.assertEqual(result["result"], "held")
        self.assertEqual(result["scope"], [])
        self.assertEqual(result["summary"]["total"]["improvement_fraction"], "1")
        self.assertEqual(result["objections"], ["unresolved-labels"])
        self.assertEqual(Application(self.db).run("certificate", {"certificate": "ambiguous-review"}), result)

    def test_current_rule_never_replaces_older_signed_record(self):
        held = self.adjudicate("larger", minimum=5)
        self.assertEqual(held["objections"], ["too-few-pairs"])
        with self.assertRaisesRegex(Conflict, "binds a different review"):
            self.adjudicate("larger", minimum=4)
        prior = self.app.run("proof", {"certificate": "clear-approval"})
        self.assertEqual(prior["certificate"], self.initial["certificate"])
        self.assertEqual(prior["verified_trial"]["verified_pairs"], 4)
        self.assertEqual(prior["verified_trial"]["registered_jobs"], 1)

    def test_invalid_threshold_does_not_write_a_certificate(self):
        for threshold in ("1/0", "0", "9/8", "nan", "0.875"):
            with self.subTest(threshold=threshold), self.assertRaises(ValueError):
                self.adjudicate("invalid", threshold=threshold)
        with self.assertRaises(NotFound):
            self.app.run("certificate", {"certificate": "invalid"})

    def test_empty_trial_is_insufficient_even_at_low_threshold(self):
        self.app.run("load", {"trial": "empty", "processor": "quiet-v2", "rows": []})
        result = self.adjudicate("missing", "empty", "1/8")
        self.assertEqual(result["result"], "held")
        self.assertEqual(result["objections"], ["too-few-pairs"])
        self.assertIsNone(result["summary"]["total"]["improvement_fraction"])

    def test_exact_boundary_passes_and_next_fraction_fails(self):
        sheet = example("almost")
        for view in sheet["rows"]:
            if view["clip"] == "new-s2":
                view["value"] = 8
        self.app.run("load", sheet)
        exact = self.adjudicate("three-quarters", "almost", "3/4")
        higher = self.adjudicate("next", "almost", "75000001/99999999")
        self.assertEqual(exact["result"], "approved")
        self.assertEqual(higher["objections"], ["insufficient-improvement"])

    def test_diff_includes_lost_physical_pair_while_marginal_means_agree(self):
        original = self.app.run("inventory", {"trial": "clear"})
        newer = self.app.run("load", example("ambiguous", True))["inventory"]
        self.assertEqual(original["marginals"], newer["marginals"])
        result = self.app.run("diff", {"before": "clear", "after": "ambiguous"})
        self.assertEqual(len(result["pair_changes"]["lost"]), 2)
        self.assertEqual(result["before"]["mean_change"], result["after"]["mean_change"])
