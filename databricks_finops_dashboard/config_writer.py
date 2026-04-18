"""Minimal TOML writer for warehouse_id persistence. Preserves other keys."""

from __future__ import annotations

import sys
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib  # type: ignore[import-not-found]


def write_warehouse_id(path: Path, warehouse_id: str) -> None:
    data: dict[str, object] = {}
    if path.exists():
        data = dict(tomllib.loads(path.read_text()))
    data["warehouse_id"] = warehouse_id
    lines = []
    for k, v in data.items():
        if isinstance(v, str):
            lines.append(f'{k} = "{v}"')
        elif isinstance(v, list):
            inner = ", ".join(f'"{x}"' if isinstance(x, str) else str(x) for x in v)
            lines.append(f"{k} = [{inner}]")
        else:
            lines.append(f"{k} = {v}")
    path.write_text("\n".join(lines) + "\n")
