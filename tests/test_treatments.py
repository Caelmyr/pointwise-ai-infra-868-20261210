import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from calltrace.product import Application, demo, example
from calltrace.records.contracts import Conflict, NotFound
from calltrace.workbench.service import dispatch


class TestTreatments(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "adoptions.sqlite"
        self.app = Application(self.db)
        self.baseline = demo(self.app)
        self.request = {"job": "job-shelf-2", "certificate": "clear-approval", "clip": "old-s2", "sector": "shelf", "processor": "quiet-v2"}

    def test_shelf_clip_can_go_into_explicit_processor_manifest(self):
        registered = self.app.run("apply", self.request)
        later = Application(self.db)
        manifest = later.run("manifest", {"jobs": [self.request["job"], "pond-job"], "processor": "quiet-v2"})
        self.assertEqual(manifest["clip_count"], 2)
        left, right = manifest["jobs"]
        self.assertEqual((left["input_clip"], left["reference_clip"]), ("old-s2", "new-s2"))
        self.assertEqual((right["input_clip"], right["reference_clip"]), ("old-p1", "new-p1"))
        self.assertEqual(registered["status"], "registered")
        self.assertEqual(left["evidence_sha256"], registered["fingerprint"])

    def test_clip_identity_and_sector_must_both_match(self):
        for override in ({"clip": "new-s2"}, {"sector": "pond"}, {"clip": "random"}):
            with self.subTest(override=override), self.assertRaisesRegex(Conflict, "outside the certificate scope"):
                self.app.run("apply", {**self.request, **override})
        with self.assertRaises(NotFound):
            self.app.run("audit", {"job": self.request["job"]})
        with self.assertRaisesRegex(Conflict, "certified candidate"):
            self.app.run("apply", {**self.request, "processor": "quiet-v3"})

    def test_later_held_certificate_never_reclassifies_earlier_job(self):
        record = self.app.run("apply", self.request)
        self.app.run("load", example("ambiguous", True))
        held = self.app.run("certify", {"certificate": "new-hold", "trial": "ambiguous", "rule": {"minimum_pairs": 2, "threshold": "7/8"}})
        self.assertEqual(held["result"], "held")
        reopened = Application(self.db)
        self.assertEqual(reopened.run("apply", self.request), record)
        newer = {**self.request, "job": "second-job", "certificate": "new-hold"}
        with self.assertRaisesRegex(Conflict, "no approval"):
            reopened.run("apply", newer)
        with self.assertRaises(NotFound):
            reopened.run("audit", {"job": "second-job"})
        self.assertEqual(reopened.run("audit", {"job": self.request["job"]})["job"], record)

    def test_current_job_identifier_cannot_be_reused_for_different_clip(self):
        outcome = self.app.run("apply", self.request)
        duplicate = {**self.request, "clip": "old-s1"}
        refused = dispatch(self.app, "POST", "/api/apply", duplicate)
        self.assertEqual(refused.status, 409)
        self.assertIn("another adoption", refused.value["error"])
        fetched = dispatch(self.app, "GET", f"/api/audit?job={self.request['job']}")
        self.assertEqual(fetched.value["job"], outcome)
        self.assertEqual(fetched.value["evidence"]["grant"]["clip"], "old-s2")

    def test_manifest_requires_compatible_processor_and_unique_jobs(self):
        with self.assertRaisesRegex(Conflict, "appears|requested twice"):
            self.app.run("manifest", {"processor": "quiet-v2", "jobs": ["pond-job", "pond-job"]})
        with self.assertRaisesRegex(Conflict, "assigned to quiet-v2"):
            self.app.run("manifest", {"processor": "quiet-v3", "jobs": ["pond-job"]})
        self.assertEqual(self.app.run("usage", {})["registered"], 1)

    def test_scope_report_and_usage_describe_different_evidence(self):
        result = self.app.run("scope", {"certificate": "clear-approval"})
        self.assertEqual(result["sector_scope"], [
            {"sector": "pond", "permitted_clips": ["old-p1", "old-p2"]},
            {"sector": "shelf", "permitted_clips": ["old-s1", "old-s2"]},
        ])
        used = self.app.run("usage", {"limit": 1})
        self.assertEqual(used["uses"], [{"processor": "quiet-v2", "sector": "pond", "count": 1}])
        self.assertEqual(used["cursor"], "pond-job")
        self.assertEqual(self.app.run("usage", {"after": used["cursor"]})["registered"], 0)
