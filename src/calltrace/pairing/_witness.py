"""Trusted witness candidates and deterministic feasible one-to-one pairings.

A card swap erases the fine pairing label inside one listening sector.  The
field link recorded on the scoring rows can never be promoted back into a
confirmed pair; only a trusted witness book may supply candidate relations.
Every candidate must share sector, station and time window, and each physical
clip may be used at most once inside any feasible correspondence.

The feasible correspondences are the maximum-cardinality one-to-one matchings
of the witness bipartite graph.  They are evaluated with subset dynamic
programming over sorted clip identities, so arrival order, batching and file
sorting cannot change the reported evidence bounds.
"""
from collections import defaultdict
from fractions import Fraction

from ..config import fields, sequence
from ..records.contracts import Conflict, identity

MAX_WITNESS_SIDE = 12
MATCHING_LIST_CAP = 100


def parse_witness(payload, sheet, missing, confirmed):
    """Validate a witness book against the archived sheet and its open groups."""
    fields(payload, ("trial", "witness", "links"))
    if payload["trial"] != sheet.trial:
        raise ValueError("witness trial does not match the listening sheet")
    witness = identity(payload["witness"], "witness")
    rows = {row.clip: row for row in sheet.rows}
    open_group = {}
    for group in missing:
        for clip in group["before"] + group["after"]:
            open_group[clip] = (group["sector"], group["label"])
    settled = set()
    for pair in confirmed:
        settled.add(pair.before)
        settled.add(pair.after)
    links = []
    seen = set()
    for item in sequence(payload["links"], "witness links", minimum=1, maximum=10_000):
        fields(item, ("before", "after", "sector", "station", "window"))
        before = identity(item["before"], "before clip")
        after = identity(item["after"], "after clip")
        area = identity(item["sector"], "sector")
        station = identity(item["station"], "station")
        window = identity(item["window"], "window")
        old = rows.get(before)
        new = rows.get(after)
        if old is None or new is None:
            raise ValueError(f"witness link {before}/{after} references an unknown clip")
        if old.stage != "before" or new.stage != "after":
            raise ValueError("witness link must join a before clip to an after clip")
        if old.sector != area or new.sector != area:
            raise ValueError("witness link sector must match both scored clips")
        if before in settled or after in settled:
            raise ValueError("a witness cannot reopen a documented fine-grained pair")
        if before not in open_group or after not in open_group:
            raise ValueError("witness candidates must stay inside an unresolved group")
        if open_group[before] != open_group[after]:
            raise ValueError("witness candidates must stay within the same unresolved label group")
        key = (before, after)
        if key in seen:
            raise ValueError(f"witness link {before}/{after} is listed twice")
        seen.add(key)
        links.append({
            "before": before,
            "after": after,
            "sector": area,
            "station": station,
            "window": window,
        })
    links.sort(key=lambda item: (item["before"], item["after"], item["station"], item["window"]))
    return {"trial": sheet.trial, "witness": witness, "links": links}


def merged_edges(books):
    """Union the links of every trusted book, rejecting conflicting metadata."""
    edges = {}
    for book in books:
        for link in book["links"]:
            key = (link["before"], link["after"])
            meta = (link["sector"], link["station"], link["window"])
            previous = edges.get(key)
            if previous is not None and previous != meta:
                raise Conflict(f"witness books disagree on {key[0]}/{key[1]}")
            edges[key] = meta
    return edges


def _forward_table(adjacency, rows, columns):
    """Best cardinality, achievable improved counts and path count per mask."""
    stage = {0: (0, frozenset((0,)), 1)}
    tables = [stage]
    for i in range(rows):
        following = {}

        def offer(mask, card, counts, ways):
            current = following.get(mask)
            if current is None or card > current[0]:
                following[mask] = (card, set(counts), ways)
            elif card == current[0]:
                current[1].update(counts)
                following[mask] = (card, current[1], current[2] + ways)

        for mask, (card, counts, ways) in stage.items():
            offer(mask, card, counts, ways)
            for j, improving in adjacency.get(i, ()):
                bit = 1 << j
                if not mask & bit:
                    offer(mask | bit, card + 1, {value + improving for value in counts}, ways)
        stage = following
        tables.append(stage)
    return tables


def _backward_table(adjacency, rows, columns):
    """Maximum remaining pairs and optimal path count from each state."""
    final = {mask: (0, 1) for mask in range(1 << columns)}
    tables = [final]
    for i in range(rows - 1, -1, -1):
        earlier = {}
        for mask in range(1 << columns):
            best_card, best_ways = tables[0][mask]
            for j, _ in adjacency.get(i, ()):
                bit = 1 << j
                if not mask & bit:
                    card, ways = tables[0][mask | bit]
                    card += 1
                    if card > best_card:
                        best_card, best_ways = card, ways
                    elif card == best_card:
                        best_ways += ways
            earlier[mask] = (best_card, best_ways)
        tables.insert(0, earlier)
    return tables


def _reconstruct(adjacency, forward, backward, rows, columns, maximum):
    """List concrete maximum matchings while their count stays reviewable.

    Returns the listed matchings and whether the list was truncated because
    more than ``MATCHING_LIST_CAP`` distinct maximum matchings exist.  The
    exact count and the improvement support are always computed independently
    by the dynamic program, so truncation never weakens the reported bounds.
    """
    matchings = []
    truncated = False

    def walk(i, mask, chosen):
        nonlocal truncated
        if len(matchings) >= MATCHING_LIST_CAP:
            truncated = total_ways > MATCHING_LIST_CAP
            return
        if i == rows:
            if forward[rows][mask][0] == maximum:
                matchings.append(list(chosen))
            return
        if forward[i][mask][0] + backward[i + 1][mask][0] == maximum:
            walk(i + 1, mask, chosen)
        for j, _improving in adjacency.get(i, ()):
            bit = 1 << j
            if mask & bit:
                continue
            rest = backward[i + 1][mask | bit]
            if forward[i][mask][0] + 1 + rest[0] == maximum:
                walk(i + 1, mask | bit, chosen + [(i, j)])

    total_ways = sum(
        ways for mask, (card, _, ways) in forward[rows].items() if card == maximum
    )
    walk(0, 0, [])
    return matchings, truncated or total_ways > MATCHING_LIST_CAP


def _group_feasibility(group, edges, scores):
    before = sorted(group["before"])
    after = sorted(group["after"])
    rows, columns = len(before), len(after)
    if max(rows, columns) > MAX_WITNESS_SIDE:
        raise ValueError(
            f"unresolved group {group['label']} exceeds {MAX_WITNESS_SIDE} clips per side; "
            "narrow the witness station or window"
        )
    b_index = {clip: i for i, clip in enumerate(before)}
    a_index = {clip: j for j, clip in enumerate(after)}
    adjacency = defaultdict(list)
    group_edges = []
    cells = set()
    for (old, new), (area, station, window) in sorted(edges.items()):
        if old not in b_index or new not in a_index:
            continue
        cells.add((station, window))
        if len(cells) > 1:
            raise ValueError(
                f"witness candidates for unresolved group {group['label']} must share "
                "one station and one window"
            )
        delta = scores[new].value - scores[old].value
        i, j = b_index[old], a_index[new]
        adjacency[i].append((j, int(delta > 0)))
        group_edges.append({
            "before": old,
            "after": new,
            "station": station,
            "window": window,
            "delta": delta,
            "improved": delta > 0,
        })
    for i in adjacency:
        adjacency[i].sort()
    if not group_edges:
        return {
            "sector": group["sector"],
            "label": group["label"],
            "covered_by_witness": False,
            "cells": [],
            "before": before,
            "after": after,
            "candidate_edges": [],
            "maximum_matching_size": 0,
            "maximum_matchings": 0,
            "matchings": [],
            "matchings_truncated": False,
            "improved_bounds": None,
            "improved_support": [],
            "forced_pairs": [],
            "undecided": True,
            "edge_status": [],
            "uncovered_clips": {"before": before, "after": after},
        }
    forward = _forward_table(adjacency, rows, columns)
    backward = _backward_table(adjacency, rows, columns)
    maximum = max(card for card, _, _ in forward[rows].values())
    total_ways = sum(ways for card, _, ways in forward[rows].values() if card == maximum)
    support = set()
    maximum_masks = set()
    for mask, (card, counts, ways) in forward[rows].items():
        if card == maximum:
            support.update(counts)
            maximum_masks.add(mask)
    covered_after = {j for mask in maximum_masks for j in range(columns) if mask & (1 << j)}
    candidate_edges = []
    forced_pairs = []
    status_counts = defaultdict(int)
    covered_before = set()
    for edge in group_edges:
        i, j = b_index[edge["before"]], a_index[edge["after"]]
        uses = 0
        bit = 1 << j
        for mask, (card, _, ways) in forward[i].items():
            if mask & bit:
                continue
            remaining = backward[i + 1].get(mask | bit)
            if remaining is not None and card + 1 + remaining[0] == maximum:
                uses += ways * remaining[1]
        if uses == 0:
            participation = "excluded"
        elif uses == total_ways:
            participation = "forced"
        else:
            participation = "possible"
        if participation != "excluded":
            covered_before.add(i)
        outcome = "improving" if edge["improved"] else "non-improving"
        edge["participation"] = participation
        edge["status"] = f"{participation}-{outcome}"
        status_counts[edge["status"]] += 1
        if participation == "forced":
            forced_pairs.append({"before": edge["before"], "after": edge["after"], "delta": edge["delta"]})
        candidate_edges.append(edge)
    uncovered = {
        "before": [clip for i, clip in enumerate(before) if i not in covered_before],
        "after": [clip for j, clip in enumerate(after) if j not in covered_after],
    }
    concrete, truncated = _reconstruct(adjacency, forward + [forward[-1]], backward, rows, columns, maximum)
    matchings = []
    for chosen in concrete:
        pairs = []
        improved = 0
        for i, j in chosen:
            old, new = before[i], after[j]
            delta = scores[new].value - scores[old].value
            improved += delta > 0
            pairs.append({"before": old, "after": new, "delta": delta, "improved": delta > 0})
        matchings.append({"pairs": pairs, "size": len(pairs), "improved": improved})
    undecided = any(edge["participation"] != "forced" for edge in candidate_edges) or bool(uncovered["before"] or uncovered["after"])
    return {
        "sector": group["sector"],
        "label": group["label"],
        "covered_by_witness": True,
        "cells": [{"station": station, "window": window} for station, window in sorted(cells)],
        "before": before,
        "after": after,
        "candidate_edges": candidate_edges,
        "maximum_matching_size": maximum,
        "maximum_matchings": total_ways,
        "matchings": matchings,
        "matchings_truncated": truncated,
        "improved_bounds": {"minimum": min(support), "maximum": max(support)},
        "improved_support": sorted(support),
        "forced_pairs": forced_pairs,
        "undecided": undecided,
        "edge_status": [{"status": key, "edges": value} for key, value in sorted(status_counts.items())],
        "uncovered_clips": uncovered,
    }


def feasible_associations(missing, books, sheet_rows):
    """Build the full feasibility record over every unresolved label group."""
    scores = {row.clip: row for row in sheet_rows}
    edges = merged_edges(books)
    groups = [_group_feasibility(group, edges, scores) for group in missing]
    groups.sort(key=lambda group: (group["sector"], group["label"]))
    return {"witness_books": sorted(book["witness"] for book in books), "groups": groups}


def panel_bounds(confirmed, feasibility):
    """Aggregate confirmed pairs and feasible groups into panel-wide bounds."""
    confirmed_pairs = len(confirmed)
    confirmed_improved = sum(pair.delta > 0 for pair in confirmed)
    support = {0}
    maximum_pairs = confirmed_pairs
    uncovered = []
    undecided_groups = []
    for group in feasibility["groups"]:
        maximum_pairs += group["maximum_matching_size"]
        if group["covered_by_witness"]:
            support = {
                total + extra
                for total in support
                for extra in group["improved_support"]
            }
        for clip in group["uncovered_clips"]["before"]:
            uncovered.append({"clip": clip, "stage": "before", "sector": group["sector"]})
        for clip in group["uncovered_clips"]["after"]:
            uncovered.append({"clip": clip, "stage": "after", "sector": group["sector"]})
        if group["undecided"]:
            undecided_groups.append({"sector": group["sector"], "label": group["label"]})
    improved_support = sorted(confirmed_improved + total for total in support)
    fractions = sorted({
        str(Fraction(total, maximum_pairs)) for total in improved_support
    }) if maximum_pairs else []
    return {
        "confirmed_pairs": confirmed_pairs,
        "confirmed_improved": confirmed_improved,
        "maximum_pairs": maximum_pairs,
        "improved_count_support": improved_support,
        "improvement_fraction_support": fractions,
        "improvement_bounds": {
            "minimum": str(Fraction(min(improved_support), maximum_pairs)) if maximum_pairs else None,
            "maximum": str(Fraction(max(improved_support), maximum_pairs)) if maximum_pairs else None,
        },
        "uncovered_clips": sorted(uncovered, key=lambda item: (item["sector"], item["stage"], item["clip"])),
        "undecided_groups": undecided_groups,
    }


def threshold_assessment(panel, rule):
    """Which feasible maximum matchings satisfy the adoption threshold."""
    if panel["maximum_pairs"] == 0:
        return {"all_matchings_pass": False, "some_matching_passes": False}
    threshold = rule.threshold
    fractions = {Fraction(value) for value in panel["improvement_fraction_support"]}
    return {
        "all_matchings_pass": min(fractions) >= threshold,
        "some_matching_passes": max(fractions) >= threshold,
    }
