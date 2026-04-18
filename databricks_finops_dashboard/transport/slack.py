"""Push files to a Slack channel. Token provided via WebClient passed in."""

from __future__ import annotations

from typing import Any


class SlackTransport:
    def __init__(self, client: Any, channel: str, message: str = "") -> None:
        self._client = client
        self._channel = channel
        self._message = message

    def put(self, filename: str, blob: bytes) -> None:
        self._client.files_upload_v2(
            channel=self._channel,
            filename=filename,
            content=blob,
            initial_comment=self._message or None,
        )
