"""Probe inputs and performance measurements."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Workload:
    size: int = 120
    chunk: int = 13
    seed: int = 37
    repeat: int = 10

    def __post_init__(self):
        fields = (
            ("size", self.size, 1, 100_000),
            ("chunk", self.chunk, 1, 100_000),
            ("repeat", self.repeat, 1, 200),
            ("seed", self.seed, 0, 2**32 - 1),
        )
        for label, value, minimum, maximum in fields:
            if type(value) is not int or not minimum <= value <= maximum:
                raise ValueError(f"{label} must be in {minimum}..{maximum}")


@dataclass(frozen=True, slots=True)
class Measurement:
    items: int
    segments: int
    items_per_second: float
    p95_segment_ms: float
    peak_bytes: int

    def as_dict(self):
        return {
            "items": self.items,
            "segments": self.segments,
            "items_per_second": self.items_per_second,
            "p95_segment_ms": self.p95_segment_ms,
            "peak_bytes": self.peak_bytes,
            "segments_per_second": round(self.segment_rate, 2),
            "average_segment_items": round(self.average_segment_items, 3),
        }

    @property
    def segment_rate(self):
        return self.items_per_second * self.segments / max(1, self.items)

    @property
    def average_segment_items(self):
        return self.items / max(1, self.segments)
