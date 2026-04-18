"""Write files to a local directory."""

from __future__ import annotations

from pathlib import Path


class LocalTransport:
    def __init__(self, directory: str) -> None:
        self._dir = Path(directory)

    def put(self, filename: str, blob: bytes) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        (self._dir / filename).write_bytes(blob)
