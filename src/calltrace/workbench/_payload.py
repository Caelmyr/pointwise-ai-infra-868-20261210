"""Validate HTTP shapes before opening the application's state file."""
import json
from urllib.parse import parse_qsl, urlsplit

from .contracts import LIMIT


def parse_target(target):
    url = urlsplit(target)
    query = {}
    for name, value in parse_qsl(url.query, keep_blank_values=True, max_num_fields=20):
        if name in query:
            raise ValueError(f"query parameter {name} appears multiple times")
        query[name] = value
    return url.path, query


def require_object(value):
    if not isinstance(value, dict):
        raise ValueError("request must carry a JSON object")
    return value


def decode_body(headers, stream):
    if headers.get_content_type() != "application/json":
        raise ValueError("Content-Type must be application/json")
    size = parse_lengths(headers)
    if size > LIMIT:
        raise OverflowError("request exceeds workbench payload limit")
    body = stream.read(size)
    if len(body) != size:
        raise ValueError("request ended before Content-Length")
    return require_object(json.loads(body.decode("utf-8")))


def parse_lengths(headers):
    """Require a single fixed-length body to keep request boundaries unambiguous."""
    if headers.get("Transfer-Encoding") is not None:
        raise ValueError("request transfer encodings are unsupported")
    fields = headers.get_all("Content-Length", [])
    if len(fields) != 1:
        raise ValueError("one Content-Length header is required")
    field = fields[0]
    if not field or len(field) > 12 or not field.isascii() or not field.isdigit():
        raise ValueError("invalid Content-Length")
    return int(field)
