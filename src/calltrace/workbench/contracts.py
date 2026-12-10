"""Shared HTTP vocabulary for the offline workbench."""
from dataclasses import dataclass
from http import HTTPStatus


LIMIT = 2 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class Operation:
    name: str
    method: str
    description: str

    @property
    def path(self):
        return f"/api/{self.name}"

    def describe(self):
        return {
            "method": self.method,
            "path": self.path,
            "description": self.description,
        }


@dataclass(frozen=True, slots=True)
class Reply:
    status: HTTPStatus
    value: dict

    @classmethod
    def error(cls, status, message):
        return cls(status, {"error": message})


def operation_index(operations):
    """A mapping used to look up available endpoints without opening state."""
    index = {operation.path: operation for operation in operations}
    if len(index) != len(operations):
        raise ValueError("an HTTP operation path is registered twice")
    return index
