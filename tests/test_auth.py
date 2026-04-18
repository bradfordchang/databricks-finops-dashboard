from unittest.mock import patch

import pytest

from databricks_finops_dashboard.auth import AuthError, build_client


def test_builds_client_for_profile() -> None:
    with patch("databricks_finops_dashboard.auth.WorkspaceClient") as mock:
        mock.return_value.current_user.me.return_value.user_name = "u@example.com"
        client = build_client(profile="prod")
        mock.assert_called_once_with(profile="prod")
        assert client is mock.return_value


def test_raises_on_missing_profile() -> None:
    with (
        patch(
            "databricks_finops_dashboard.auth.WorkspaceClient",
            side_effect=Exception("no profile"),
        ),
        pytest.raises(AuthError),
    ):
        build_client(profile="missing")
