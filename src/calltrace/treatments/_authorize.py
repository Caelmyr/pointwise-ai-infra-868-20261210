"""Check the archive job against its certificate instead of current trial state."""
from ..clips.service import sector
from ..config import fields
from ..records.contracts import Conflict, identity
from .contracts import ApplicationRequest


def request(payload):
    fields(payload, ("job", "certificate", "clip", "sector", "processor"))
    return ApplicationRequest(
        job=identity(payload["job"], "archive job"),
        certificate=identity(payload["certificate"], "certificate"),
        clip=identity(payload["clip"], "clip"),
        sector=sector(payload["sector"]),
        processor=identity(payload["processor"], "processor"),
    )


def validate(certificate, proposed):
    if certificate["certificate"] != proposed.certificate:
        raise Conflict("request references another certificate")
    if certificate["result"] != "approved":
        raise Conflict("certificate has no approval for adoption")
    if proposed.processor != certificate["processor"]:
        raise Conflict("requested processor differs from the certified candidate")
    for grant in certificate["scope"]:
        if grant["clip"] == proposed.clip and grant["sector"] == proposed.sector:
            return grant
    raise Conflict("clip and sector are outside the certificate scope")


def grounding(job, certificate):
    grant = validate(certificate, request(job["request"]))
    if job["fingerprint"] != certificate["fingerprint"] or job["paired_after"] != grant["paired_after"]:
        raise Conflict("stored job is inconsistent with trial provenance")
    return {
        "trial": certificate["trial"],
        "processor": certificate["processor"],
        "grant": grant,
        "fingerprint": certificate["fingerprint"],
    }
