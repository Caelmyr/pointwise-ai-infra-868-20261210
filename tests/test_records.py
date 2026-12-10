import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from calltrace.product import Application, demo, example
from calltrace.records.contracts import Conflict, NotFound
from calltrace.records.service import ListeningArchive
from calltrace.treatments._authorize import request


class TestArchive(unittest.TestCase):
    def setUp(self):
        home = TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.path = Path(home.name) / "registry.sqlite"
        self.app = Application(self.path)
        self.saved = demo(self.app)
        self.archive = self.enterContext(ListeningArchive(self.path))

    def test_lookup_uses_exact_issuer_and_trial(self):
        job = self.archive.job("pond-job")
        trial = self.archive.trial(job["trial"])
        document = self.archive.certificate(job["request"]["certificate"])
        self.assertEqual(job, self.saved["job"])
        self.assertEqual(trial["fingerprint"], document["fingerprint"])
        self.assertEqual(document["trial"], trial["sheet"]["trial"])

    def test_new_trial_and_certificate_can_rollback_together(self):
        from calltrace.verdicts.service import certify, load

        with self.assertRaisesRegex(RuntimeError, "rollback archive"):
            with self.archive.write():
                load(self.archive, example("staging"))
                certify(self.archive, {"certificate": "stage", "trial": "staging", "rule": {"minimum_pairs": 2, "threshold": "7/8"}})
                raise RuntimeError("rollback archive")
        with self.assertRaises(NotFound):
            self.archive.trial("staging")
        with self.assertRaises(NotFound):
            self.archive.certificate("stage")

    def test_foreign_key_protects_jobs_from_missing_certificates(self):
        planned = request({"job": "unknown-certificate", "certificate": "missing", "clip": "old-p1", "sector": "pond", "processor": "quiet-v2"})
        with self.assertRaises(sqlite3.IntegrityError):
            with self.archive.write():
                self.archive.register_use(planned, "new-p1")
        self.assertIsNone(self.archive.find_job(planned.job))
        self.assertEqual(self.archive.used_certificate("clear-approval"), 1)

    def test_archived_trial_conflict_and_idempotency(self):
        first = self.app.run("load", example())
        self.assertFalse(first["created"])
        self.assertEqual(self.archive.trial("clear"), {k: v for k, v in first.items() if k != "created"})
        with self.assertRaisesRegex(Conflict, "different listening observations"):
            self.app.run("load", example("clear", True))
        self.assertEqual(self.archive.trial("clear")["sheet"], first["sheet"])

    def test_job_index_respects_cursor_and_count(self):
        self.app.run("apply", {"job": "shelf-next", "certificate": "clear-approval", "clip": "old-s2", "sector": "shelf", "processor": "quiet-v2"})
        self.assertEqual(self.archive.entries("", 1)[0].sector, "pond")
        next_page = self.archive.entries("pond-job", 1)
        self.assertEqual(len(next_page), 1)
        self.assertEqual(next_page[0].processor, "quiet-v2")
        self.assertEqual(next_page[0].number, "shelf-next")
        self.assertEqual(self.archive.used_certificate("clear-approval"), 2)
