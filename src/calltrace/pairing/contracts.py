"""One documented listening interval on both sides of the processing change."""
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True, slots=True)
class Pair:
    key: str
    sector: str
    before: str
    after: str
    delta: int

    def to_record(self):
        return {
            "key": self.key,
            "sector": self.sector,
            "before": self.before,
            "after": self.after,
            "delta": self.delta,
            "improved": self.delta > 0,
        }


@dataclass(frozen=True, slots=True)
class PairedCounts:
    improved: int = 0
    tied: int = 0
    degraded: int = 0
    change: int = 0

    @property
    def size(self):
        return (
            self.improved
            + self.tied
            + self.degraded
        )

    def to_record(self):
        count = self.size
        return {
            "improved": self.improved,
            "tied": self.tied,
            "degraded": self.degraded,
            "pairs": count,
            "improvement_fraction": str(Fraction(self.improved, count)) if count else None,
            "mean_change": str(Fraction(self.change, count)) if count else None,
        }
