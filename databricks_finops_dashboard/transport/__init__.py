"""Transport: where exported files go."""

from __future__ import annotations

from typing import Protocol


class Transport(Protocol):
    def put(self, filename: str, blob: bytes) -> None: ...
