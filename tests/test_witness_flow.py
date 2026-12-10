import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from calltrace.product import Application, demo
from calltrace.records.contracts import Conflict, NotFound

FIXTURES = Path(__file__).resolve().parents[1] / "examples"
RULE = {"minimum_pairs": 2, "threshold": "7/8"}


class TestWitnessedWorkbench(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "witness.sqlite"
        self.uncertain = json.loads((FIXTURES / "uncertain.json").read_text())
        self.witness = json.loads((FIXTURES / "witness.json").read_text())

    def open(self):
        return Application(self.db)

    def seed(self):
        app = self.open()
        app.run("load", self.uncertain)
        return app.run("witness", self.witness)

    def test_witness_review_reports_reachable_bounds_and_open_pairs(self):
        reviewed = self.seed()
        panel = reviewed["panel"]
        self.assertEqual(panel["improvement_bounds"], {"minimum": "3/4", "maximum": "1"})
        self.assertEqual(panel["improved_count_support"], [3, 4])
        self.assertEqual(panel["maximum_pairs"], 4)
        self.assertEqual(panel["uncovered_clips"], [])
        group = reviewed["feasibility"]["groups"][0]
        self.assertTrue(group["undecided"])
        self.assertEqual([edge for entry in group["edge_status"]
                          for edge in [entry["status"]] if entry["status"] == "possible-non-improving"],
                         ["possible-non-improving"])

    def test_default_license_certifies_pond_only_and_keeps_panel_record(self):
        self.seed()
        app = self.open()
        certificate = app.run("certify", {
            "certificate": "uncertain-proof", "trial": "uncertain", "rule": RULE,
        })
        self.assertEqual(certificate["mode"], "confirmed")
        self.assertEqual(certificate["result"], "approved")
        self.assertEqual(certificate["objections"], [])
        self.assertIn("panel-undecided", certificate["panel_reservations"])
        self.assertIn("panel-threshold-not-universal", certificate["panel_reservations"])
        self.assertEqual(
            sorted(grant["clip"] for grant in certificate["scope"]),
            ["old-p1", "old-p2"],
        )
        self.assertTrue(all(grant["sector"] == "pond" for grant in certificate["scope"]))

    def test_panel_mode_is_held_until_every_feasible_matching_passes(self):
        self.seed()
        app = self.open()
        panel_cert = app.run("certify", {
            "certificate": "uncertain-panel", "trial": "uncertain", "mode": "panel", "rule": RULE,
        })
        self.assertEqual(panel_cert["result"], "held")
        self.assertEqual(panel_cert["scope"], [])
        self.assertIn("insufficient-improvement", panel_cert["objections"])
        # The undecided identity is retained as a non-blocking reservation.
        self.assertIn("panel-undecided", panel_cert["panel_reservations"])
        with self.assertRaisesRegex(Conflict, "no approval"):
            app.run("apply", {
                "job": "panel-job", "certificate": "uncertain-panel",
                "clip": "old-p1", "sector": "pond", "processor": "quiet-v2",
            })

    def test_panel_adoption_grants_whole_panel_only_when_all_matchings_pass(self):
        from calltrace.product import example

        trial_name = "all-improving"
        payload = example(trial_name, True)
        for line in payload["rows"]:
            if line["sector"] == "shelf":
                line["value"] = 9 if line["stage"] == "after" else 1
        witness = {**self.witness, "trial": trial_name}
        app = self.open()
        app.run("load", payload)
        app.run("witness", witness)
        cert = app.run("certify", {
            "certificate": "panel-adopt", "trial": trial_name,
            "mode": "panel", "rule": RULE,
        })
        self.assertEqual(cert["result"], "approved")
        self.assertEqual(cert["objections"], [])
        grants = {(g["clip"], g["sector"]): g["paired_after"] for g in cert["scope"]}
        # Confirmed pond pairs keep their contrast; feasible shelf pairs do not.
        self.assertEqual(grants[("old-p1", "pond")], "new-p1")
        self.assertIsNone(grants[("old-s1", "shelf")])
        self.assertIsNone(grants[("old-s2", "shelf")])
        job = app.run("apply", {
            "job": "panel-shelf", "certificate": "panel-adopt",
            "clip": "old-s1", "sector": "shelf", "processor": "quiet-v2",
        })
        self.assertIsNone(job["paired_after"])
        handover = app.run("handover", {"job": "panel-shelf"})
        self.assertEqual(handover["pairing_status"], "panel-feasible")
        self.assertIsNone(handover["reference_clip"])
        manifest = app.run("manifest", {"jobs": ["panel-shelf"], "processor": "quiet-v2"})
        self.assertEqual(manifest["jobs"][0]["pairing_status"], "panel-feasible")
        # A foreign processor is still refused on the panel-granted job.
        with self.assertRaisesRegex(Conflict, "certified candidate"):
            app.run("apply", {
                "job": "panel-wrong", "certificate": "panel-adopt",
                "clip": "old-s2", "sector": "shelf", "processor": "quiet-v3",
            })

    def test_shelf_clip_can_never_be_authorized_from_guessed_associations(self):
        self.seed()
        app = self.open()
        app.run("certify", {
            "certificate": "uncertain-proof", "trial": "uncertain", "rule": RULE,
        })
        for clip in ("old-s1", "old-s2"):
            with self.subTest(clip=clip):
                with self.assertRaisesRegex(Conflict, "outside the certificate scope"):
                    app.run("apply", {
                        "job": f"sneak-{clip}", "certificate": "uncertain-proof",
                        "clip": clip, "sector": "shelf", "processor": "quiet-v2",
                    })
        with self.assertRaises(NotFound):
            app.run("audit", {"job": "sneak-old-s1"})

    def test_pond_jobs_flow_through_apply_and_manifest_with_real_checks(self):
        self.seed()
        app = self.open()
        app.run("certify", {
            "certificate": "uncertain-proof", "trial": "uncertain", "rule": RULE,
        })
        job = app.run("apply", {
            "job": "pond-p2", "certificate": "uncertain-proof",
            "clip": "old-p2", "sector": "pond", "processor": "quiet-v2",
        })
        self.assertEqual(job["paired_after"], "new-p2")
        self.assertEqual(job["trial"], "uncertain")
        # Sector, processor and clip identity are all re-checked downstream.
        with self.assertRaisesRegex(Conflict, "outside the certificate scope"):
            app.run("apply", {
                "job": "wrong-sector", "certificate": "uncertain-proof",
                "clip": "old-p2", "sector": "shelf", "processor": "quiet-v2",
            })
        with self.assertRaisesRegex(Conflict, "assigned to quiet-v2"):
            app.run("manifest", {"jobs": ["pond-p2"], "processor": "quiet-v3"})
        manifest = app.run("manifest", {"jobs": ["pond-p2"], "processor": "quiet-v2"})
        self.assertEqual(manifest["clip_count"], 1)
        handover = manifest["jobs"][0]
        self.assertEqual((handover["input_clip"], handover["reference_clip"]), ("old-p2", "new-p2"))

    def test_restart_cannot_register_out_of_scope_shelf_with_a_new_certificate(self):
        self.seed()
        first = self.open()
        first.run("certify", {
            "certificate": "uncertain-proof", "trial": "uncertain", "rule": RULE,
        })
        first.run("apply", {
            "job": "pond-p1", "certificate": "uncertain-proof",
            "clip": "old-p1", "sector": "pond", "processor": "quiet-v2",
        })
        # Simulate a fresh process reopening the same state file.
        reopened = self.open()
        with self.assertRaisesRegex(Conflict, "outside the certificate scope"):
            reopened.run("apply", {
                "job": "shelf-try", "certificate": "uncertain-proof",
                "clip": "old-s1", "sector": "shelf", "processor": "quiet-v2",
            })
        # An unauthorized clip and a foreign processor are both refused.
        with self.assertRaisesRegex(Conflict, "outside the certificate scope"):
            reopened.run("apply", {
                "job": "stranger", "certificate": "uncertain-proof",
                "clip": "old-ghost", "sector": "pond", "processor": "quiet-v2",
            })
        with self.assertRaisesRegex(Conflict, "certified candidate"):
            reopened.run("apply", {
                "job": "wrong-processor", "certificate": "uncertain-proof",
                "clip": "old-p2", "sector": "pond", "processor": "quiet-v9",
            })
        # The previously registered job keeps its original basis.
        earlier = reopened.run("audit", {"job": "pond-p1"})
        self.assertEqual(earlier["job"]["request"]["clip"], "old-p1")
        self.assertEqual(earlier["evidence"]["grant"]["paired_after"], "new-p1")
        proof = reopened.run("proof", {"certificate": "uncertain-proof"})
        self.assertEqual(proof["verified_trial"]["registered_jobs"], 1)

    def test_witness_registration_is_idempotent_and_immutable(self):
        self.seed()
        app = self.open()
        again = app.run("witness", self.witness)
        self.assertFalse(again["created"])
        tampered = {**self.witness, "links": [self.witness["links"][0]]}
        with self.assertRaisesRegex(Conflict, "different evidence"):
            app.run("witness", tampered)

    def test_certificate_without_witness_still_holds_the_panel(self):
        app = self.open()
        app.run("load", self.uncertain)
        held = app.run("certify", {
            "certificate": "no-witness", "trial": "uncertain", "rule": RULE,
        })
        self.assertEqual(held["result"], "held")
        self.assertEqual(held["objections"], ["unresolved-labels"])
        self.assertEqual(held["scope"], [])
        self.assertIsNone(held["panel_threshold"])

    def test_second_witness_book_merges_into_the_same_evidence_bounds(self):
        self.seed()
        app = self.open()
        second = {
            "trial": "uncertain",
            "witness": "card-review-2",
            "links": [
                {"before": "old-s1", "after": "new-s1", "sector": "shelf",
                 "station": "edge-02", "window": "north-interval"},
            ],
        }
        merged = app.run("witness", second)
        self.assertTrue(merged["created"])
        group = merged["feasibility"]["groups"][0]
        self.assertEqual(group["maximum_matching_size"], 2)
        self.assertEqual(sorted(group["cells"][0].items()), [("station", "edge-02"), ("window", "north-interval")])

    def test_evaluating_without_a_witness_keeps_the_classic_unresolved_report(self):
        app = self.open()
        app.run("load", self.uncertain)
        assessed = app.run("evaluate", {"trial": "uncertain"})
        self.assertNotIn("feasibility", assessed["summary"])
        self.assertEqual(assessed["summary"]["total"]["pairs"], 2)
        self.assertEqual(assessed["summary"]["unresolved"][0]["reason"], "ambiguous-label")

    def test_uncovered_clip_blocks_panel_adoption_but_not_confirmed_pond(self):
        sparse = {
            "trial": "uncertain",
            "witness": "sparse",
            "links": [
                {"before": "old-s1", "after": "new-s1", "sector": "shelf",
                 "station": "edge-02", "window": "north-interval"},
            ],
        }
        app = self.open()
        app.run("load", self.uncertain)
        reviewed = app.run("witness", sparse)
        group = reviewed["feasibility"]["groups"][0]
        self.assertEqual(group["uncovered_clips"], {"before": ["old-s2"], "after": ["new-s2"]})
        panel_cert = app.run("certify", {
            "certificate": "sparse-panel", "trial": "uncertain", "mode": "panel", "rule": RULE,
        })
        self.assertEqual(panel_cert["result"], "held")
        self.assertIn("panel-uncovered-clips", panel_cert["objections"])
        confirmed_cert = app.run("certify", {
            "certificate": "sparse-confirmed", "trial": "uncertain", "rule": RULE,
        })
        self.assertEqual(confirmed_cert["result"], "approved")
        self.assertIn("panel-uncovered-clips", confirmed_cert["panel_reservations"])

    def test_demo_certificate_and_pond_job_survive_the_uncertain_review_book(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "mixed.sqlite"
        baseline = demo(Application(path))
        app = Application(path)
        app.run("load", self.uncertain)
        app.run("witness", self.witness)
        app.run("certify", {
            "certificate": "uncertain-proof", "trial": "uncertain", "rule": RULE,
        })
        reopened = Application(path)
        handover = reopened.run("handover", {"job": "pond-job"})
        self.assertEqual(handover["input_clip"], "old-p1")
        self.assertEqual(handover["certificate"], "clear-approval")
        self.assertEqual(handover["evidence_sha256"], baseline["certificate"]["fingerprint"])
        manifest = reopened.run("manifest", {"jobs": ["pond-job"], "processor": "quiet-v2"})
        self.assertEqual(manifest["jobs"], [handover])


if __name__ == "__main__":
    unittest.main()
