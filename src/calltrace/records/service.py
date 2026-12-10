"""Immutable review artifacts and archive registration relationships."""
import json
from contextlib import contextmanager

from ._sqlite import connect_archive, job_record, stringify
from .contracts import CatalogItem, Conflict, NotFound


class ListeningArchive:
    def __init__(self, path):
        self.session = connect_archive(path)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.session.close()

    @contextmanager
    def write(self):
        self.session.execute("BEGIN IMMEDIATE")
        with self.session:
            yield

    def store_trial(self, record):
        sheet = record["sheet"]
        trial = sheet["trial"]
        serialized = stringify(record)
        old = self.session.execute("SELECT observations FROM listening_trial WHERE trial=?", (trial,)).fetchone()
        if old is not None:
            if old[0] != serialized:
                raise Conflict(f"trial {trial} already has different listening observations")
            return False
        self.session.execute("INSERT INTO listening_trial VALUES(?,?,?,?)",
                             (trial, sheet["processor"], record["fingerprint"], serialized))
        return True

    def trial(self, name):
        row = self.session.execute("SELECT observations FROM listening_trial WHERE trial=?", (name,)).fetchone()
        if row is None:
            raise NotFound(f"unknown listening trial {name}")
        return json.loads(row[0])

    def sign(self, review):
        identifier = review["certificate"]
        encoded = stringify(review)
        old = self.session.execute("SELECT document FROM signed_review WHERE certificate=?", (identifier,)).fetchone()
        if old is not None:
            if old[0] != encoded:
                raise Conflict(f"certificate {identifier} already binds a different review")
            return
        self.session.execute("INSERT INTO signed_review VALUES(?,?,?,?)",
                             (identifier, review["trial"], review["result"], encoded))

    def certificate(self, name):
        row = self.session.execute("SELECT document FROM signed_review WHERE certificate=?", (name,)).fetchone()
        if row is None:
            raise NotFound(f"unknown certificate {name}")
        return json.loads(row[0])

    def store_witness(self, book):
        serialized = stringify(book)
        old = self.session.execute(
            "SELECT document FROM witness_book WHERE witness=? AND trial=?",
            (book["witness"], book["trial"]),
        ).fetchone()
        if old is not None:
            if old[0] != serialized:
                raise Conflict(f"witness {book['witness']} already binds different evidence for {book['trial']}")
            return False
        self.session.execute("INSERT INTO witness_book VALUES(?,?,?)",
                             (book["witness"], book["trial"], serialized))
        return True

    def witnesses(self, trial):
        rows = self.session.execute(
            "SELECT document FROM witness_book WHERE trial=? ORDER BY witness",
            (trial,),
        ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def register_use(self, requested, evidence):
        self.session.execute(
            "INSERT INTO processing_job VALUES(?,?,?,?,?,?)",
            (requested.job, requested.certificate, requested.clip, requested.sector, requested.processor, evidence),
        )

    def find_job(self, identifier):
        query = """
        SELECT j.identifier,j.certificate,j.clip,j.sector,j.processor,j.paired_after,s.trial,t.fingerprint
        FROM processing_job AS j JOIN signed_review AS s USING(certificate)
        JOIN listening_trial AS t USING(trial) WHERE j.identifier=?
        """
        row = self.session.execute(query, (identifier,)).fetchone()
        return job_record(row) if row is not None else None

    def job(self, identifier):
        job = self.find_job(identifier)
        if job is None:
            raise NotFound(f"unknown archive job {identifier}")
        return job

    def entries(self, after, count):
        query = """
        SELECT identifier,sector,processor,certificate FROM processing_job
        WHERE identifier > ? ORDER BY identifier LIMIT ?
        """
        return [CatalogItem(*entry) for entry in self.session.execute(query, (after, count))]

    def used_certificate(self, certificate):
        statement = "SELECT count(*) FROM processing_job WHERE certificate=?"
        return self.session.execute(statement, (certificate,)).fetchone()[0]
