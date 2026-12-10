"""Stable identifiers for audio reviews and archive jobs."""
from dataclasses import dataclass
import re


_TOKEN = re.compile(r"[A-Z0-9][A-Z0-9._-]{0,63}\Z", re.IGNORECASE | re.ASCII)


class Conflict(ValueError):
    pass


class NotFound(ValueError):
    pass


def identity(value, label):
    if isinstance(value, str) and _TOKEN.fullmatch(value):
        return value
    raise ValueError(f"{label} must be a nonempty ASCII archive identifier")


@dataclass(frozen=True, slots=True)
class CatalogItem:
    number: str
    sector: str
    processor: str
    certificate: str
