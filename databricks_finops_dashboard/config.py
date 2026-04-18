"""Load config from TOML/YAML/JSON and merge with CLI overrides."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, TypedDict

import yaml

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib  # type: ignore[import-not-found]


class Config(TypedDict, total=False):
    profile: str
    warehouse_id: str
    pricing: str
    workspaces: list[str]
    time_range: int | str
    tag: list[str]
    report_name: str
    report_type: list[str]
    dir: str
    volume: str
    slack: str
    group_by: str
    checks: list[str]
    spike_threshold: float
    idle_threshold: float


def load_config_file(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    suffix = p.suffix.lower()
    text = p.read_text()
    if suffix == ".toml":
        return tomllib.loads(text)  # type: ignore[no-any-return]
    if suffix in (".yaml", ".yml"):
        result = yaml.safe_load(text)
        return result or {}
    if suffix == ".json":
        return json.loads(text)  # type: ignore[no-any-return]
    raise ValueError(f"Unsupported config format: {suffix}")


def merge_config(file_cfg: dict[str, Any], cli_cfg: dict[str, Any]) -> dict[str, Any]:
    """CLI overrides file, but only when CLI value is not None."""
    merged = dict(file_cfg)
    for k, v in cli_cfg.items():
        if v is not None:
            merged[k] = v
    return merged
