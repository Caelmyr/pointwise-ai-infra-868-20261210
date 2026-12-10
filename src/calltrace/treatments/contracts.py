"""Adoption requests for the archive processing catalog."""
from dataclasses import dataclass


JOB = "denoising-job"


@dataclass(frozen=True, slots=True)
class ApplicationRequest:
    job: str
    certificate: str
    clip: str
    sector: str
    processor: str

    def to_record(self):
        return {
            "job": self.job,
            "certificate": self.certificate,
            "clip": self.clip,
            "sector": self.sector,
            "processor": self.processor,
        }
