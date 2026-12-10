"""An adoption decision and the trial evidence it covers."""
from dataclasses import dataclass
from fractions import Fraction


CERT = "listening-certificate"
TRIAL = "listening-trial"


@dataclass(frozen=True, slots=True)
class Rule:
    minimum_pairs: int
    threshold: Fraction

    def to_record(self):
        return {
            "minimum_pairs": self.minimum_pairs,
            "threshold": str(self.threshold),
        }


@dataclass(frozen=True, slots=True)
class Authorization:
    clip: str
    sector: str
    paired_after: "str | None"

    def to_record(self):
        return {
            "clip": self.clip,
            "sector": self.sector,
            "paired_after": self.paired_after,
        }
