from unittest.mock import MagicMock

import pytest

from databricks_finops_dashboard.transport.volume import VolumeError, VolumeTransport


def test_put_calls_files_upload() -> None:
    client = MagicMock()
    t = VolumeTransport(client, "main.finops.reports/monthly")
    t.put("a.csv", b"hello")
    client.files.upload.assert_called_once()
    kwargs = client.files.upload.call_args.kwargs
    assert kwargs["file_path"].endswith("/Volumes/main/finops/reports/monthly/a.csv")
    assert kwargs["overwrite"] is True


def test_rejects_bad_path() -> None:
    client = MagicMock()
    with pytest.raises(VolumeError):
        VolumeTransport(client, "not-a-volume-path")
