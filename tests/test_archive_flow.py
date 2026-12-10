import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from calltrace.__main__ import execute, parser
from calltrace.product import Application, example, row
from calltrace.records.contracts import Conflict, NotFound
from calltrace.workbench.service import dispatch


class TestArchiveFlow(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "archive.sqlite"
        self.fixtures = Path(__file__).resolve().parents[1] / "examples"
        self.commands = parser()

    def run_cli(self, action, *, payload=None, fixture=None):
        flags = [action, "--state", str(self.db)]
        if payload is not None:
            flags.extend(["--json", json.dumps(payload)])
        if fixture is not None:
            flags.extend(["--input", str(self.fixtures / fixture)])
        return execute(self.commands.parse_args(flags))

    def test_clear_process_issuance_matches_processor_handover(self):
        normal = self.run_cli("demo")
        verified = self.run_cli("handover", payload={"job": "pond-job"})
        self.assertEqual(verified, {
            "job": "pond-job",
            "input_clip": "old-p1",
            "reference_clip": "new-p1",
            "pairing_status": "confirmed",
            "sector": "pond",
            "processor": "quiet-v2",
            "trial": "clear",
            "certificate": "clear-approval",
            "evidence_sha256": normal["certificate"]["fingerprint"],
        })
        used = self.run_cli("manifest", payload={"jobs": ["pond-job"], "processor": "quiet-v2"})
        self.assertEqual(used["clip_count"], 1)
        self.assertEqual(used["jobs"], [verified])

    def test_uncertain_fixture_has_same_score_distribution_and_no_fake_grant(self):
        before = self.run_cli("demo")
        uncertain = self.run_cli("load", fixture="uncertain.json")
        clear = self.run_cli("inventory", payload={"trial": "clear"})
        self.assertEqual(uncertain["inventory"]["marginals"], clear["marginals"])
        reassess = self.run_cli("evaluate", payload={"trial": "uncertain"})
        self.assertEqual(reassess["summary"]["total"]["pairs"], 2)
        self.assertEqual([g["sector"] for g in reassess["summary"]["unresolved"]], ["shelf"])
        held = self.run_cli("certify", fixture="certify-uncertain.json")
        self.assertEqual(held["result"], "held")
        self.assertFalse(held["scope"])
        with self.assertRaisesRegex(Conflict, "no approval"):
            self.run_cli("apply", fixture="apply-uncertain.json")
        after = self.run_cli("audit", payload={"job": "pond-job"})
        self.assertEqual(after["job"], before["job"])

    def test_different_trial_workflows_honor_requested_processor(self):
        original = self.run_cli("demo")
        other = {**example("next"), "processor": "quiet-v3"}
        self.run_cli("load", payload=other)
        certificate = self.run_cli("certify", payload={
            "trial": "next",
            "certificate": "third-pass",
            "rule": {"threshold": "7/8", "minimum_pairs": 2},
        })
        self.assertEqual(certificate["processor"], "quiet-v3")
        self.assertNotEqual(certificate["fingerprint"], original["certificate"]["fingerprint"])
        plan = {
            "job": "pond-replay",
            "certificate": "third-pass",
            "clip": "old-p1",
            "sector": "pond",
            "processor": "quiet-v2",
        }
        with self.assertRaisesRegex(Conflict, "certified candidate"):
            self.run_cli("apply", payload=plan)
        fixed = self.run_cli("apply", payload={**plan, "processor": "quiet-v3"})
        self.assertEqual(fixed["trial"], "next")
        jobs = self.run_cli("usage", payload={})
        self.assertEqual(jobs["uses"], [
            {"processor": "quiet-v2", "sector": "pond", "count": 1},
            {"processor": "quiet-v3", "sector": "pond", "count": 1},
        ])

    def test_another_recorder_cannot_edit_a_frozen_trial(self):
        self.run_cli("demo")
        payload = example()
        payload["rows"][0]["source"] = "different-recorder"
        app = Application(self.db)
        conflict = dispatch(app, "POST", "/api/load", payload)
        self.assertEqual(conflict.status, 409)
        remaining = dispatch(app, "GET", "/api/source?trial=clear&source=rec-1")
        self.assertEqual(remaining.status, 200)
        self.assertEqual(len(remaining.value["rows"]), 4)
        empty = dispatch(app, "GET", "/api/source?trial=clear&source=different-recorder")
        self.assertEqual(empty.value["rows"], [])
        reconciliation = dispatch(app, "GET", "/api/proof?certificate=clear-approval")
        self.assertEqual(reconciliation.value["verified_trial"]["registered_jobs"], 1)

    def test_unbalanced_pairing_preserves_the_unpaired_source_record(self):
        self.run_cli("demo")
        value = example("interrupted")
        value["rows"] = [line for line in value["rows"] if line["clip"] != "new-p2"]
        self.run_cli("load", payload=value)
        evidence = self.run_cli("evidence", payload={"trial": "interrupted"})
        self.assertEqual(len(evidence["rows"]), 3)
        self.assertEqual(len(evidence["unattached_rows"]), 1)
        self.assertEqual(evidence["unattached_rows"][0]["clip"], "old-p2")
        self.assertEqual(evidence["unattached_rows"][0]["source"], "rec-1")
        self.assertEqual(evidence["unattached_rows"][0]["stage"], "before")

    def test_no_adoption_records_for_a_review_only_trial(self):
        self.run_cli("load", fixture="uncertain.json")
        self.run_cli("certify", fixture="certify-uncertain.json")
        scope = self.run_cli("scope", payload={"certificate": "uncertain-proof"})
        self.assertEqual(scope, {
            "certificate": "uncertain-proof",
            "trial": "uncertain",
            "result": "held",
            "processor": "quiet-v2",
            "objections": ["unresolved-labels"],
            "sector_scope": [],
        })
        self.assertEqual(self.run_cli("usage", payload={}), {"registered": 0, "uses": [], "cursor": None})
        proof = self.run_cli("proof", payload={"certificate": "uncertain-proof"})
        self.assertEqual(proof["verified_trial"]["registered_jobs"], 0)
        self.assertEqual(proof["verified_trial"]["unresolved_groups"], 1)

    def test_odd_sized_probe_keeps_unmatched_tail(self):
        options = self.commands.parse_args(["compare-cuts", "--size", "11", "1", "4", "20"])
        compared = execute(options)
        self.assertEqual(compared["observed_clips"], 11)
        self.assertEqual(compared["documented_pairs"], 5)
        self.assertEqual(compared["unresolved_sides"], 1)
        self.assertTrue(compared["accounted"])
        self.assertEqual(compared["comparisons"], [
            {"cut": 1, "ok": True, "changes": []},
            {"cut": 4, "ok": True, "changes": []},
            {"cut": 20, "ok": True, "changes": []},
        ])

    def test_missing_job_and_foreign_trial_do_not_fall_back(self):
        self.run_cli("demo")
        app = Application(self.db)
        review = dispatch(app, "GET", "/api/evaluate?trial=does-not-exist")
        unknown = dispatch(app, "GET", "/api/handover?job=does-not-exist")
        self.assertEqual(review.status, 404)
        self.assertEqual(unknown.status, 404)
        self.assertIn("listening trial", review.value["error"])
        self.assertIn("archive job", unknown.value["error"])
        with self.assertRaises(NotFound):
            self.run_cli("manifest", payload={"jobs": ["pond-job", "phantom"], "processor": "quiet-v2"})
        self.assertEqual(self.run_cli("usage", payload={})["registered"], 1)

    def test_listening_scale_reports_zero_as_a_tie(self):
        trial = {"trial": "quiet", "processor": "quiet-v2", "rows": [
            row("before-a", "click", "pond", "before", 0),
            row("after-a", "click", "pond", "after", 0),
        ]}
        self.run_cli("load", payload=trial)
        verdict = self.run_cli("evaluate", payload={"trial": "quiet"})
        self.assertEqual(verdict["summary"]["total"], {
            "degraded": 0,
            "improved": 0,
            "tied": 1,
            "pairs": 1,
            "improvement_fraction": "0",
            "mean_change": "0",
        })
        cert = self.run_cli("certify", payload={
            "certificate": "tie-only",
            "trial": "quiet",
            "rule": {"threshold": "1/4", "minimum_pairs": 1},
        })
        self.assertEqual(cert["objections"], ["insufficient-improvement"])

    def test_raw_listening_values_can_be_reconstructed_from_exact_evidence(self):
        self.run_cli("demo")
        retained = self.run_cli("evidence", payload={"trial": "clear"})
        self.assertEqual(retained["unattached_rows"], [])
        self.assertEqual(len(retained["transition_matrix"]), 4)
        for appearance in retained["rows"]:
            with self.subTest(clip=appearance["before"]["clip"]):
                before, after = appearance["before"], appearance["after"]
                self.assertEqual(appearance["pair"]["delta"], after["value"] - before["value"])
                self.assertEqual(before["source"], "rec-1")
                self.assertEqual(after["source"], "rec-2")
                self.assertEqual(appearance["pair"]["before"], before["clip"])
                self.assertEqual(appearance["pair"]["after"], after["clip"])

    def test_minimum_count_uses_only_matched_complete_pairs(self):
        self.run_cli("load", fixture="uncertain.json")
        result = self.run_cli("certify", payload={
            "certificate": "size-bound",
            "trial": "uncertain",
            "rule": {"threshold": "1/4", "minimum_pairs": 3},
        })
        self.assertEqual(result["objections"], ["unresolved-labels", "too-few-pairs"])
        self.assertEqual(result["summary"]["total"]["pairs"], 2)
        self.assertEqual(result["result"], "held")
        self.assertEqual(result["scope"], [])
        checked = self.run_cli("proof", payload={"certificate": "size-bound"})
        self.assertEqual(checked["verified_trial"]["verified_pairs"], 2)
