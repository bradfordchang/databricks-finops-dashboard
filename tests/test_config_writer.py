from pathlib import Path

from databricks_finops_dashboard.config_writer import write_warehouse_id


def test_creates_new_toml(tmp_path: Path) -> None:
    p = tmp_path / "finops.toml"
    write_warehouse_id(p, "wh-xyz")
    assert 'warehouse_id = "wh-xyz"' in p.read_text()


def test_preserves_existing_keys(tmp_path: Path) -> None:
    p = tmp_path / "finops.toml"
    p.write_text('profile = "p"\nwarehouse_id = "old"\n')
    write_warehouse_id(p, "new")
    text = p.read_text()
    assert 'profile = "p"' in text
    assert 'warehouse_id = "new"' in text
    assert 'warehouse_id = "old"' not in text
