"""Upload files to a Unity Catalog Volume via the Databricks Files API."""

from __future__ import annotations

import io
import re
from typing import Any


class VolumeError(RuntimeError):
    pass


_PATH_RE = re.compile(r"^(?P<cat>[^.]+)\.(?P<sch>[^.]+)\.(?P<vol>[^/]+)(?:/(?P<prefix>.+))?$")


class VolumeTransport:
    def __init__(self, client: Any, volume_path: str) -> None:
        m = _PATH_RE.match(volume_path)
        if not m:
            raise VolumeError(f"Expected catalog.schema.volume[/prefix], got {volume_path!r}")
        self._client = client
        self._base = f"/Volumes/{m['cat']}/{m['sch']}/{m['vol']}"
        if m["prefix"]:
            self._base += "/" + m["prefix"].rstrip("/")

    def put(self, filename: str, blob: bytes) -> None:
        path = f"{self._base}/{filename}"
        self._client.files.upload(file_path=path, contents=io.BytesIO(blob), overwrite=True)
