"""Return paired listening statistics, unresolved physical labels and witness feasibility."""
from collections import defaultdict

from . import _witness
from ._links import counts, indexed, resolve


def score_segments(segments, witness_books=()):
    confirmed, missing = resolve(indexed(segments))
    sectors = defaultdict(list)
    for pair in confirmed:
        sectors[pair.sector].append(pair)
    result = {
        "paired": [pair.to_record() for pair in confirmed],
        "unresolved": missing,
        "total": counts(confirmed).to_record(),
        "sectors": {area: counts(pairs).to_record() for area, pairs in sorted(sectors.items())},
    }
    if witness_books:
        feasibility = _witness.feasible_associations(missing, witness_books, tuple(clip for segment in segments for clip in segment))
        result["feasibility"] = feasibility
        result["panel"] = _witness.panel_bounds(confirmed, feasibility)
    return result


def paired_inventory(result):
    sectors = defaultdict(set)
    for record in result["paired"]:
        sectors[record["sector"]].add(record["before"])
        sectors[record["sector"]].add(record["after"])
    return [
        {"sector": area, "clip_ids": sorted(clips)}
        for area, clips in sorted(sectors.items())
    ]


def paired_evidence(rows, summary):
    by_id = {row.clip: row for row in rows}
    return [
        {
            "pair": record,
            "before": by_id[record["before"]].to_record(),
            "after": by_id[record["after"]].to_record(),
        }
        for record in summary["paired"]
    ]


def transition_matrix(evidence):
    """Map observed moves on the ordinal scale using only documented pairs."""
    bins = defaultdict(int)
    for item in evidence:
        pair = item["pair"]
        before = item["before"]["value"]
        after = item["after"]["value"]
        bins[(pair["sector"], before, after)] += 1
    return [
        {
            "sector": area,
            "before": old,
            "after": new,
            "pairs": count,
        }
        for (area, old, new), count in sorted(bins.items())
    ]


def scope_changes(earlier, later):
    old_keys = {(row["sector"], row["before"], row["after"]) for row in earlier["paired"]}
    new_keys = {(row["sector"], row["before"], row["after"]) for row in later["paired"]}
    def describe(keys):
        return [
            {"sector": area, "before": before, "after": after}
            for area, before, after in sorted(keys)
        ]
    return {
        "retained": describe(old_keys & new_keys),
        "new": describe(new_keys - old_keys),
        "lost": describe(old_keys - new_keys),
        "unresolved_before": len(earlier["unresolved"]),
        "unresolved_after": len(later["unresolved"]),
    }


def unmatched_sources(rows, result):
    missing = {clip for group in result["unresolved"] for side in ("before", "after") for clip in group[side]}
    return [row.to_record() for row in rows if row.clip in missing]
