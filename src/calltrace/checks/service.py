"""Replay reductions and capture timing without changing live state."""
from random import Random

from ._segments import blocks, measure, variant


def bench(workload, build, engine):
    items = build(workload.size, Random(workload.seed))
    result, metric = measure(engine, blocks(items, workload.chunk))
    return {**metric.as_dict(), "result": result}


def fuzz(workload, build, engine, *, reorder):
    items = tuple(build(workload.size, Random(workload.seed)))
    expected = engine((items,))
    rng = Random(workload.seed + 1)
    for attempt in range(1, workload.repeat + 1):
        candidate = engine(variant(items, rng, workload.chunk, reorder))
        if candidate != expected:
            return {
                "ok": False,
                "attempt": attempt,
                "seed": workload.seed,
                "expected": expected,
                "actual": candidate,
            }
    return {
        "ok": True,
        "repeats": workload.repeat,
        "seed": workload.seed,
        "items": len(items),
    }


def discrepancy(left, right):
    """Compare named result fields in a form operators can replay."""
    result = []
    for field in sorted(left.keys() | right.keys()):
        has_left = field in left
        has_right = field in right
        if not has_left or not has_right or left[field] != right[field]:
            result.append({
                "field": field,
                "baseline": left.get(field),
                "candidate": right.get(field),
                "present_in_baseline": has_left,
                "present_in_candidate": has_right,
            })
    return result


def compare_cuts(workload, build, engine, cuts):
    """Replay the exact reported partition sizes from an incident."""
    items = tuple(build(workload.size, Random(workload.seed)))
    reference = engine((items,))
    comparisons = []
    for cut in cuts:
        if type(cut) is not int or cut <= 0:
            raise ValueError("cut size must be a positive integer")
        actual = engine(blocks(items, cut))
        changes = discrepancy(reference, actual)
        comparisons.append({
            "cut": cut,
            "ok": not changes,
            "changes": changes,
        })
    return {"seed": workload.seed, "size": workload.size, "comparisons": comparisons}


def compare_sizes(workload, build, engine, sizes):
    results = []
    for size in sizes:
        load = type(workload)(size, workload.chunk, workload.seed, workload.repeat)
        measured = bench(load, build, engine)
        results.append({key: value for key, value in measured.items() if key != "result"})
    return {"seed": workload.seed, "runs": results}


def pairing_checks(workload, inputs, engine, cuts):
    items = tuple(inputs(workload.size, Random(workload.seed)))
    result = engine((items,))
    raw_clips = len(items)
    matched = result["total"]["pairs"]
    missing_sides = sum(len(row["before"]) + len(row["after"]) for row in result["unresolved"])
    summary = compare_cuts(workload, inputs, engine, cuts)
    return {
        **summary,
        "observed_clips": raw_clips,
        "documented_pairs": matched,
        "unresolved_sides": missing_sides,
        "accounted": matched * 2 + missing_sides == raw_clips,
    }
