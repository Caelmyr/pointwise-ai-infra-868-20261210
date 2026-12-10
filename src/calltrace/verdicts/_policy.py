"""Evaluate one documented listening scheme against the adopter's review rule."""
from fractions import Fraction
import re

from ..config import fields, integer
from .contracts import Authorization, Rule


def from_payload(value):
    fields(value, ("minimum_pairs", "threshold"))
    minimum = integer(value["minimum_pairs"], "minimum pairs", 1, 20_000)
    text = value["threshold"]
    if not isinstance(text, str) or not re.fullmatch(r"\d{1,8}(?:/\d{1,8})?", text):
        raise ValueError("threshold must be an exact probability fraction")
    try:
        threshold = Fraction(text)
    except ZeroDivisionError as error:
        raise ValueError("threshold has zero denominator") from error
    if not 0 < threshold <= 1:
        raise ValueError("threshold must be in (0, 1]")
    return Rule(minimum, threshold)


def objections(result, rule):
    total = result["total"]
    status = []
    if result["unresolved"]:
        status.append("unresolved-labels")
    if total["pairs"] < rule.minimum_pairs:
        status.append("too-few-pairs")
    fraction = total["improvement_fraction"]
    if fraction is not None and Fraction(fraction) < rule.threshold:
        status.append("insufficient-improvement")
    return status


def authorizations(result):
    return [
        Authorization(row["before"], row["sector"], row["after"]).to_record()
        for row in result["paired"]
    ]
