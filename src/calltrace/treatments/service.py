"""Register a denoised clip for archive use and inspect the pinned authorization."""
from collections import Counter

from ..config import fields, limit
from ..records.contracts import Conflict, identity
from ._authorize import grounding, request, validate


def apply(ledger, payload):
    proposed = request(payload)
    before = ledger.find_job(proposed.job)
    if before:
        if before["request"] != proposed.to_record():
            raise Conflict("job identifier already belongs to another adoption request")
        return before
    certificate = ledger.certificate(proposed.certificate)
    grant = validate(certificate, proposed)
    ledger.register_use(proposed, grant["paired_after"])
    return ledger.job(proposed.job)


def status(ledger, identifier):
    return ledger.job(identity(identifier, "job"))


def audit(ledger, identifier):
    job = status(ledger, identifier)
    certificate = ledger.certificate(job["request"]["certificate"])
    return {
        "job": job,
        "evidence": grounding(job, certificate),
    }


def usage(ledger, payload):
    fields(payload, optional=("after", "limit"))
    rows = ledger.entries(payload.get("after", ""), limit(payload.get("limit", 100)))
    counts = Counter(
        (row.processor, row.sector)
        for row in rows
    )
    return {
        "registered": len(rows),
        "uses": [
            {"processor": processor, "sector": sector, "count": count}
            for (processor, sector), count in sorted(counts.items())
        ],
        "cursor": rows[-1].number if rows else None,
    }


def handover(ledger, identifier):
    """Produce the archived public input selector for an approved downstream job."""
    verified = audit(ledger, identifier)
    job = verified["job"]
    evidence = verified["evidence"]
    grant = evidence["grant"]
    return {
        "job": identifier,
        "input_clip": grant["clip"],
        "reference_clip": grant["paired_after"],
        "pairing_status": "confirmed" if grant["paired_after"] is not None else "panel-feasible",
        "sector": grant["sector"],
        "processor": evidence["processor"],
        "trial": evidence["trial"],
        "certificate": job["request"]["certificate"],
        "evidence_sha256": evidence["fingerprint"],
    }


def review_scope(ledger, name):
    certificate = ledger.certificate(identity(name, "certificate"))
    groups = {}
    for grant in certificate["scope"]:
        groups.setdefault(grant["sector"], []).append(grant["clip"])
    return {
        "certificate": name,
        "trial": certificate["trial"],
        "result": certificate["result"],
        "processor": certificate["processor"],
        "objections": certificate["objections"],
        "sector_scope": [
            {"sector": area, "permitted_clips": sorted(clips)}
            for area, clips in sorted(groups.items())
        ],
    }


def archive_manifest(ledger, payload):
    """Select already-registered clips that can actually enter a processor run."""
    from ..config import sequence

    fields(payload, ("processor", "jobs"))
    processor = identity(payload["processor"], "processor")
    requested = sequence(payload["jobs"], "jobs", maximum=1000)
    seen = set()
    manifests = []
    for identifier in requested:
        identifier = identity(identifier, "job")
        if identifier in seen:
            raise Conflict(f"job {identifier} was requested twice")
        seen.add(identifier)
        item = handover(ledger, identifier)
        if item["processor"] != processor:
            raise Conflict(f"job {identifier} is assigned to {item['processor']}")
        manifests.append(item)
    return {
        "processor": processor,
        "jobs": manifests,
        "clip_count": len({item["input_clip"] for item in manifests}),
    }
