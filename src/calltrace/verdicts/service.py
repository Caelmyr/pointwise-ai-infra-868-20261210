"""Store a paired review and issue an immutable adoption determination."""
from ..clips.service import checksum, inventory, parse_sheet
from ..config import fields
from ..pairing import _witness
from ..pairing._links import indexed, resolve
from ..pairing.service import paired_evidence, paired_inventory, score_segments, transition_matrix, unmatched_sources
from ..records.contracts import Conflict, identity
from ._policy import (
    authorizations,
    confirmed_objections,
    from_payload,
    mode_from_payload,
    objections,
    panel_authorizations,
    panel_objections,
    panel_reservations,
)


def load(ledger, payload):
    sheet = parse_sheet(payload)
    result = {"sheet": sheet.as_dict(), "fingerprint": checksum(sheet), "inventory": inventory(sheet)}
    created = ledger.store_trial(result)
    return {**result, "created": created}


def register_witness(ledger, payload):
    fields(payload, ("trial", "witness", "links"))
    name = identity(payload["trial"], "trial")
    stored = ledger.trial(name)
    sheet = parse_sheet(stored["sheet"])
    if stored["fingerprint"] != checksum(sheet):
        raise Conflict("trial input fingerprints disagree")
    confirmed, missing = resolve(indexed([sheet.rows]))
    book = _witness.parse_witness(payload, sheet, missing, confirmed)
    created = ledger.store_witness(book)
    reviewed = _assess(ledger, name)
    return {
        "witness": book,
        "created": created,
        "feasibility": reviewed["summary"].get("feasibility"),
        "panel": reviewed["summary"].get("panel"),
    }


def _assess(ledger, name):
    trial = ledger.trial(identity(name, "trial"))
    sheet = parse_sheet(trial["sheet"])
    if trial["fingerprint"] != checksum(sheet):
        raise Conflict("trial input fingerprints disagree")
    books = ledger.witnesses(name)
    summary = score_segments([sheet.rows], books)
    return {"trial": sheet.trial, "processor": sheet.processor,
            "fingerprint": trial["fingerprint"], "summary": summary, "sheet": sheet}


def evaluate(ledger, name):
    assessed = _assess(ledger, name)
    return {
        "trial": assessed["trial"],
        "processor": assessed["processor"],
        "fingerprint": assessed["fingerprint"],
        "summary": assessed["summary"],
        "inventory": paired_inventory(assessed["summary"]),
    }


def certify(ledger, payload):
    fields(payload, ("certificate", "trial", "rule"), optional=("mode",))
    identifier = identity(payload["certificate"], "certificate")
    rule = from_payload(payload["rule"])
    mode = mode_from_payload(payload.get("mode"))
    assessed = evaluate(ledger, payload["trial"])
    summary = assessed["summary"]
    panel_threshold = None
    reservations = []
    if "feasibility" in summary:
        panel_threshold = _witness.threshold_assessment(summary["panel"], rule)
        if mode == "panel":
            reasons = panel_objections(summary, rule, panel_threshold)
            # Whole-panel adoption is possible only when every feasible
            # maximum matching clears the threshold and no clip is uncovered.
            scope = [] if reasons else panel_authorizations(summary)
            reservations = panel_reservations(summary, panel_threshold)
        else:
            reasons = confirmed_objections(summary, rule, panel_threshold)
            reservations = panel_reservations(summary, panel_threshold)
            # A guessed association can never release a clip: only confirmed
            # fine-grained pairs enter the authorization scope.
            scope = [] if reasons else authorizations(summary)
    else:
        reasons = objections(summary, rule)
        scope = [] if reasons else authorizations(summary)
    certificate = {
        "certificate": identifier,
        "trial": assessed["trial"],
        "processor": assessed["processor"],
        "fingerprint": assessed["fingerprint"],
        "mode": mode,
        "rule": rule.to_record(),
        "summary": summary,
        "panel_threshold": panel_threshold,
        "result": "held" if reasons else "approved",
        "objections": reasons,
        "panel_reservations": reservations,
        "scope": scope,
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
