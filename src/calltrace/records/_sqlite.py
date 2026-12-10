"""Listening archive schema: a certificate always has a trial and a job has a certificate."""
import json
import sqlite3


TABLES = """
CREATE TABLE IF NOT EXISTS listening_trial (
    trial TEXT PRIMARY KEY,
    processor TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    observations TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS signed_review (
    certificate TEXT PRIMARY KEY,
    trial TEXT NOT NULL REFERENCES listening_trial(trial),
    decision TEXT NOT NULL CHECK(decision IN ('approved','held')),
    document TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS processing_job (
    identifier TEXT PRIMARY KEY,
    certificate TEXT NOT NULL REFERENCES signed_review(certificate),
    clip TEXT NOT NULL,
    sector TEXT NOT NULL,
    processor TEXT NOT NULL,
    paired_after TEXT
);
CREATE INDEX IF NOT EXISTS processing_job_certificate ON processing_job(certificate);
CREATE TABLE IF NOT EXISTS witness_book (
    witness TEXT NOT NULL,
    trial TEXT NOT NULL REFERENCES listening_trial(trial),
    document TEXT NOT NULL,
    PRIMARY KEY (witness, trial)
);
"""


def connect_archive(path):
    session = sqlite3.connect(path)
    session.execute("PRAGMA foreign_keys=ON")
    session.execute("PRAGMA journal_mode=WAL")
    session.executescript(TABLES)
    return session


def stringify(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def job_record(row):
    identifier, certificate, clip, sector, processor, paired_after, trial, fingerprint = row
    return {
        "request": {
            "job": identifier,
            "certificate": certificate,
            "clip": clip,
            "sector": sector,
            "processor": processor,
        },
        "trial": trial,
        "fingerprint": fingerprint,
        "paired_after": paired_after,
        "status": "registered",
    }
