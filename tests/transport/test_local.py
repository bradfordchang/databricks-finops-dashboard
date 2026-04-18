from pathlib import Path

from databricks_finops_dashboard.transport.local import LocalTransport


def test_writes_file(tmp_path: Path) -> None:
    t = LocalTransport(str(tmp_path))
    t.put("report.csv", b"hello")
    assert (tmp_path / "report.csv").read_bytes() == b"hello"


def test_creates_parent_dirs(tmp_path: Path) -> None:
    t = LocalTransport(str(tmp_path / "nested"))
    t.put("a.json", b"{}")
    assert (tmp_path / "nested" / "a.json").read_bytes() == b"{}"
