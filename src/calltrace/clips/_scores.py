"""Read the enumerated listening scale and preserve physical record identities."""
from ..config import fields, integer, sequence
from ..records.contracts import identity
from .contracts import PANELS, SIDES, Score, Sheet


def sector(value):
    if value not in PANELS:
        raise ValueError(f"unknown listening sector {value!r}")
    return value


def score(value):
    fields(value, ("clip", "link", "sector", "stage", "value", "listener", "source"))
    if value["stage"] not in SIDES:
        raise ValueError("stage must be before or after")
    return Score(
        clip=identity(value["clip"], "clip"),
        link=identity(value["link"], "pairing label"),
        sector=sector(value["sector"]),
        stage=value["stage"],
        value=integer(value["value"], "listening score", 0, 10),
        listener=identity(value["listener"], "listener"),
        source=identity(value["source"], "recorder source"),
    )


def parse_sheet(value):
    fields(value, ("trial", "processor", "rows"))
    trial = identity(value["trial"], "trial")
    processor = identity(value["processor"], "processor")
    by_id = {}
    for item in sequence(value["rows"], "listening rows", minimum=0, maximum=20_000):
        entry = score(item)
        if entry.clip in by_id:
            raise ValueError(f"clip {entry.clip} appears twice in the sheet")
        by_id[entry.clip] = entry
    return Sheet(trial, processor, tuple(by_id[name] for name in sorted(by_id)))
