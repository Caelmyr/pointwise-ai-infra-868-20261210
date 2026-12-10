"""Field-workbench command inputs shared by the public entry points."""
from collections.abc import Mapping


def fields(payload, required=(), optional=()):
    if not isinstance(payload, Mapping):
        raise ValueError("expected a field mapping")
    keys = payload.keys()
    if missing := set(required) - keys:
        raise ValueError(f"missing fields: {', '.join(sorted(missing))}")
    if extra := keys - set(required) - set(optional):
        raise ValueError(f"unexpected fields: {', '.join(sorted(extra))}")
    return payload


def integer(value, field, minimum=0, maximum=2**53 - 1):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{field} must be an integer between {minimum} and {maximum}")
    return value


def sequence(value, field, minimum=1, maximum=200_000):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise ValueError(f"{field} must have between {minimum} and {maximum} elements")
    return value


def limit(value):
    if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) <= 4:
        value = int(value)
    return integer(value, "limit", 1, 1000)
