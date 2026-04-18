"""Build a Databricks WorkspaceClient from a CLI profile."""

from __future__ import annotations

from typing import Any

from databricks.sdk import WorkspaceClient


class AuthError(RuntimeError):
    pass


def build_client(profile: str | None = None) -> Any:
    try:
        client = WorkspaceClient(profile=profile) if profile else WorkspaceClient()
        # Touch the API so misconfiguration surfaces early
        client.current_user.me()
        return client
    except Exception as e:
        raise AuthError(
            f"Could not authenticate with Databricks profile {profile!r}. "
            f"Run `databricks configure` or set DATABRICKS_HOST/DATABRICKS_TOKEN. "
            f"Underlying error: {e}"
        ) from e
