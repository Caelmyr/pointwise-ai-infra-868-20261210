"""Listening sheet inventory, source diversity and denoiser provenance."""
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
import json

from ._scores import parse_sheet, score, sector
from .contracts import SIDES


def checksum(sheet):
    raw = json.dumps(sheet.as_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(raw.encode()).hexdigest()


def marginal(rows):
    counter = Counter(row.value for row in rows)
    total = sum(counter.values())
    return {
        "count": total,
        "mean": str(Fraction(sum(key * n for key, n in counter.items()), total)) if total else None,
        "histogram": [{"score": key, "clips": counter[key]} for key in sorted(counter)],
    }


def inventory(sheet):
    groups = {side: [] for side in SIDES}
    sources = defaultdict(set)
    listeners = Counter()
    for row in sheet.rows:
        groups[row.stage].append(row)
        sources[row.sector].add(row.source)
        listeners[row.listener] += 1
    return {
        "trial": sheet.trial,
        "processor": sheet.processor,
        "sha256": checksum(sheet),
        "marginals": {side: marginal(rows) for side, rows in groups.items()},
        "source_by_sector": {key: sorted(value) for key, value in sorted(sources.items())},
        "listeners": dict(sorted(listeners.items())),
        "listener_breakdown": listener_breakdown(sheet),
    }


def reviewable_by_sector(sheet):
    entries = defaultdict(list)
    for row in sheet.rows:
        entries[(row.sector, row.stage)].append(row)
    return [
        {"sector": area, "stage": stage, **marginal(rows)}
        for (area, stage), rows in sorted(entries.items())
    ]


def board_difference(left, right):
    """List changed observations by persistent clip identity."""
    original = {row.clip: row.to_record() for row in left.rows}
    candidate = {row.clip: row.to_record() for row in right.rows}
    fields = []
    for key in sorted(original.keys() | candidate.keys()):
        before = original.get(key)
        after = candidate.get(key)
        if before != after:
            fields.append({
                "clip": key,
                "original": before,
                "candidate": after,
            })
    return {
        "left": left.trial,
        "right": right.trial,
        "changed_rows": fields,
    }


def listener_breakdown(sheet):
    groups = defaultdict(list)
    for row in sheet.rows:
        groups[(row.listener, row.stage)].append(row)
    return [
        {
            "listener": listener,
            "side": stage,
            **marginal(heard),
        }
        for (listener, stage), heard in sorted(groups.items())
    ]


def source_with_clips(sheet, source):
    return [
        row.to_record()
        for row in sheet.rows
        if row.source == source
    ]
