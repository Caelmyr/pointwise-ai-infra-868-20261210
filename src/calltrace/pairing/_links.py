"""Find exact pairs in a manifest with one unique documented label on either side."""
from collections import defaultdict

from .contracts import Pair, PairedCounts


def indexed(segments):
    grouped = defaultdict(lambda: defaultdict(list))
    for segment in segments:
        for row in segment:
            grouped[(row.sector, row.link)][row.stage].append(row)
    return grouped


def resolve(grouped):
    confirmed = []
    missing = []
    for (sector, label), sides in sorted(grouped.items()):
        before = sides.get("before", ())
        after = sides.get("after", ())
        if len(before) == len(after) == 1:
            old, new = before[0], after[0]
            confirmed.append(Pair(label, sector, old.clip, new.clip, new.value - old.value))
        else:
            missing.append({
                "sector": sector,
                "label": label,
                "before": sorted(row.clip for row in before),
                "after": sorted(row.clip for row in after),
                "reason": "unpaired" if not before or not after else "ambiguous-label",
            })
    return confirmed, missing


def counts(pairs):
    gain = loss = tie = change = 0
    for p in pairs:
        gain += p.delta > 0
        loss += p.delta < 0
        tie += p.delta == 0
        change += p.delta
    return PairedCounts(gain, tie, loss, change)
