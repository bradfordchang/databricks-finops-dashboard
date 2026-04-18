from unittest.mock import MagicMock

from databricks_finops_dashboard.transport.slack import SlackTransport


def test_uploads_file_to_channel() -> None:
    webclient = MagicMock()
    t = SlackTransport(webclient, channel="C123", message="run complete")
    t.put("r.pdf", b"%PDF-")
    webclient.files_upload_v2.assert_called_once()
    kwargs = webclient.files_upload_v2.call_args.kwargs
    assert kwargs["channel"] == "C123"
    assert kwargs["filename"] == "r.pdf"
    assert kwargs["initial_comment"] == "run complete"
