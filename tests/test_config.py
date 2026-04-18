from pathlib import Path

from databricks_finops_dashboard.config import load_config_file, merge_config

FIXTURES = Path(__file__).parent / "fixtures"


def test_loads_toml() -> None:
    cfg = load_config_file(FIXTURES / "config.toml")
    assert cfg["profile"] == "customer-prod"
    assert cfg["time_range"] == 30


def test_loads_yaml() -> None:
    cfg = load_config_file(FIXTURES / "config.yaml")
    assert cfg["profile"] == "customer-prod"


def test_loads_json() -> None:
    cfg = load_config_file(FIXTURES / "config.json")
    assert cfg["profile"] == "customer-prod"


def test_rejects_unknown_format(tmp_path: Path) -> None:
    import pytest

    f = tmp_path / "config.ini"
    f.write_text("nope")
    with pytest.raises(ValueError, match="(?i)unsupported"):
        load_config_file(f)


def test_merge_cli_overrides_file() -> None:
    file_cfg = {"profile": "a", "time_range": 30}
    cli = {"profile": "b", "time_range": None}
    merged = merge_config(file_cfg, cli)
    assert merged["profile"] == "b"
    assert merged["time_range"] == 30  # cli None doesn't override
