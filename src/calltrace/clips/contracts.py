"""Finite scores and identities in a before-and-after listening sheet."""
from dataclasses import dataclass


PANELS = ("pond", "shelf")
SIDES = ("before", "after")


@dataclass(frozen=True, slots=True)
class Score:
    clip: str
    link: str
    sector: str
    stage: str
    value: int
    listener: str
    source: str

    def to_record(self):
        return {
            "clip": self.clip,
            "link": self.link,
            "sector": self.sector,
            "stage": self.stage,
            "value": self.value,
            "listener": self.listener,
            "source": self.source,
        }


@dataclass(frozen=True, slots=True)
class Sheet:
    trial: str
    processor: str
    rows: tuple[Score, ...]

    def as_dict(self):
        return {
            "trial": self.trial,
            "processor": self.processor,
            "rows": [row.to_record() for row in self.rows],
        }
