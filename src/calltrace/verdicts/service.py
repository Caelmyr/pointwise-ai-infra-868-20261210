"""Store a paired review and issue an immutable adoption determination."""
from ..clips.service import checksum, inventory, parse_sheet
from ..config import fields
from ..pairing.service import paired_evidence, paired_inventory, score_segments, transition_matrix, unmatched_sources
from ..records.contracts import Conflict, identity
from ._policy import authorizations, from_payload, objections


def load(ledger, payload):
    sheet = parse_sheet(payload)
    result = {"sheet": sheet.as_dict(), "fingerprint": checksum(sheet), "inventory": inventory(sheet)}
    created = ledger.store_trial(result)
    return {**result, "created": created}


def evaluate(ledger, name):
    trial = ledger.trial(identity(name, "trial"))
    sheet = parse_sheet(trial["sheet"])
    if trial["fingerprint"] != checksum(sheet):
        raise Conflict("trial input fingerprints disagree")
    result = score_segments([sheet.rows])
    return {
        "trial": sheet.trial,
        "processor": sheet.processor,
        "fingerprint": trial["fingerprint"],
        "summary": result,
        "inventory": paired_inventory(result),
    }


def certify(ledger, payload):
    fields(payload, ("certificate", "trial", "rule"))
    identifier = identity(payload["certificate"], "certificate")
    rule = from_payload(payload["rule"])
    assessed = evaluate(ledger, payload["trial"])
    summary = assessed["summary"]
    reasons = objections(summary, rule)
    certificate = {
        "certificate": identifier,
        "trial": assessed["trial"],
        "processor": assessed["processor"],
        "fingerprint": assessed["fingerprint"],
        "rule": rule.to_record(),
        "summary": summary,
        "result": "held" if reasons else "approved",
        "objections": reasons,
        "scope": [] if reasons else authorizations(summary),
    }
    ledger.sign(certificate)
    return certificate


def evidence(ledger, name):
    examined = evaluate(ledger, name)
    stored = ledger.trial(name)
    sheet = parse_sheet(stored["sheet"])
    rows = paired_evidence(sheet.rows, examined["summary"])
    return {
        "trial": name,
        "fingerprint": examined["fingerprint"],
        "rows": rows,
        "transition_matrix": transition_matrix(rows),
        "unattached_rows": unmatched_sources(sheet.rows, examined["summary"]),
    }


def certificate_audit(ledger, name):
    stored = ledger.certificate(identity(name, "certificate"))
    judged = evaluate(ledger, stored["trial"])
    if stored["fingerprint"] != judged["fingerprint"] or stored["summary"] != judged["summary"]:
        raise Conflict("certificate does not match its archived trial")
    return {
        "certificate": stored,
        "verified_trial": {
            "trial": judged["trial"],
            "sha256": judged["fingerprint"],
            "registered_jobs": ledger.used_certificate(name),
            "verified_pairs": judged["summary"]["total"]["pairs"],
            "unresolved_groups": len(judged["summary"]["unresolved"]),
        },
    }


def compare_trials(ledger, before, after):
    from ..clips.service import board_difference
    from ..pairing.service import scope_changes

    old = evaluate(ledger, before)
    new = evaluate(ledger, after)
    source = ledger.trial(old["trial"])["sheet"]
    candidate = ledger.trial(new["trial"])["sheet"]
    return {
        "source_changes": board_difference(parse_sheet(source), parse_sheet(candidate)),
        "pair_changes": scope_changes(old["summary"], new["summary"]),
        "before": old["summary"]["total"],
        "after": new["summary"]["total"],
    }
