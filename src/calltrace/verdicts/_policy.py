"""Evaluate one documented listening scheme against the adopter's review rule."""
from fractions import Fraction
import re

from ..config import fields, integer
from .contracts import Authorization, Rule

MODES = ("confirmed", "panel")


def from_payload(value):
    fields(value, ("minimum_pairs", "threshold"))
    minimum = integer(value["minimum_pairs"], "minimum pairs", 1, 20_000)
    text = value["threshold"]
    if not isinstance(text, str) or not re.fullmatch(r"\d{1,8}(?:/\d{1,8})?", text):
        raise ValueError("threshold must be an exact probability fraction")
    try:
        threshold = Fraction(text)
    except ZeroDivisionError as error:
        raise ValueError("threshold has zero denominator") from error
    if not 0 < threshold <= 1:
        raise ValueError("threshold must be in (0, 1]")
    return Rule(minimum, threshold)


def mode_from_payload(value):
    if value is None:
        return "confirmed"
    if not isinstance(value, str) or value not in MODES:
        raise ValueError("certify mode must be 'confirmed' or 'panel'")
    return value


def objections(result, rule):
    total = result["total"]
    status = []
    if result["unresolved"]:
        status.append("unresolved-labels")
    if total["pairs"] < rule.minimum_pairs:
        status.append("too-few-pairs")
    fraction = total["improvement_fraction"]
    if fraction is not None and Fraction(fraction) < rule.threshold:
        status.append("insufficient-improvement")
    return status


def _unwitnessed_groups(feasibility):
    return [group for group in feasibility["groups"] if not group["covered_by_witness"]]


def confirmed_objections(result, rule, assessment):
    """Option A: only fine-grained documented pairs can be authorized.

    Feasible witness matchings are retained as a conservative panel record, but
    none of their guessed scores can release a clip.  Blocking objections only
    concern the confirmed pairs themselves (and any unresolved group with no
    witness at all).  Panel-level uncertainty is returned separately as
    retention notes so the panel decision is archived without blocking the
    individually confirmed clips.
    """
    status = []
    feasibility = result.get("feasibility")
    if feasibility is None:
        if result["unresolved"]:
            status.append("unresolved-labels")
    elif _unwitnessed_groups(feasibility):
        status.append("unresolved-labels")
    total = result["total"]
    if total["pairs"] < rule.minimum_pairs:
        status.append("too-few-pairs")
    fraction = total["improvement_fraction"]
    if fraction is not None and Fraction(fraction) < rule.threshold:
        status.append("insufficient-improvement")
    return status


def panel_reservations(result, assessment):
    """Non-blocking retention record describing why the panel itself stays open."""
    notes = []
    feasibility = result.get("feasibility")
    if feasibility is None:
        if result["unresolved"]:
            notes.append("panel-undecided")
        return notes
    panel = result["panel"]
    if panel["undecided_groups"]:
        notes.append("panel-undecided")
    if panel["uncovered_clips"]:
        notes.append("panel-uncovered-clips")
    if not assessment["all_matchings_pass"]:
        notes.append("panel-threshold-not-universal")
    return notes


def panel_objections(result, rule, assessment):
    """Option B: the full panel may be adopted only if every feasible maximum
    matching clears the threshold and every clip is covered.

    Panel mode accepts that the fine identity stays undecided after a card
    swap: it adopts the whole panel rather than guessing one edge, so an
    undecided group with full coverage and a universally-passing threshold is
    not itself an objection.  The undecided state is still carried in the
    signed summary and as a non-blocking reservation record.
    """
    status = []
    feasibility = result.get("feasibility")
    if feasibility is None:
        if result["unresolved"]:
            status.append("unresolved-labels")
        total = result["total"]
        if total["pairs"] < rule.minimum_pairs:
            status.append("too-few-pairs")
        fraction = total["improvement_fraction"]
        if fraction is not None and Fraction(fraction) < rule.threshold:
            status.append("insufficient-improvement")
        return status
    if _unwitnessed_groups(feasibility):
        status.append("unresolved-labels")
    panel = result["panel"]
    if panel["maximum_pairs"] < rule.minimum_pairs:
        status.append("too-few-pairs")
    if panel["uncovered_clips"]:
        status.append("panel-uncovered-clips")
    if not assessment["all_matchings_pass"]:
        status.append("insufficient-improvement")
    return status


def authorizations(result):
    return [
        Authorization(row["before"], row["sector"], row["after"]).to_record()
        for row in result["paired"]
    ]


def panel_authorizations(result):
    """Whole-panel adoption grants every covered old-side clip.

    Confirmed pairs keep their exact contrast clip.  An old-side clip that is
    only reachable through a feasible (still undecided) witness association is
    granted with ``paired_after = null`` so no single guessed pairing is
    promoted; the downstream job still re-checks clip, sector and processor.
    """
    grants = authorizations(result)
    feasibility = result.get("feasibility")
    if feasibility is None:
        return grants
    known = {(grant["clip"], grant["sector"]) for grant in grants}
    for group in feasibility["groups"]:
        if not group["covered_by_witness"]:
            continue
        for clip in group["before"]:
            if clip in group["uncovered_clips"]["before"]:
                continue
            key = (clip, group["sector"])
            if key not in known:
                known.add(key)
                grants.append(Authorization(clip, group["sector"], None).to_record())
    grants.sort(key=lambda grant: (grant["sector"], grant["clip"]))
    return grants
