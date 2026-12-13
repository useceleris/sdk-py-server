import io
import json
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from http.client import HTTPMessage
from typing import Any

import pytest

from useceleris_server import _publisher

PUBLISHER_OPTIONS: dict[str, Any] = {
    "app_id": "app_0123456789abcdef0123456789abcdef",
    "client_id": "synthetic-client",
    "signing_secret": "synthetic-secret",
    "clock": lambda: 1_700_000_000_000,
}

ACCEPTED_ANSWER = {
    "message_id": "message-1",
    "timestamp": "2026-11-14T12:00:00.123456789+00:00",
}


@dataclass(frozen=True)
class SentRequest:
    url: str
    method: str
    # Names in lower case: urllib.request.Request changes their case.
    headers: dict[str, str]
    body: bytes
    timeout: float | None


# end class SentRequest


def accepted(url: str) -> io.BytesIO:
    return io.BytesIO(json.dumps(ACCEPTED_ANSWER).encode())


# end function accepted


def refused(
    status: int, body: bytes, headers: dict[str, str] | None = None
) -> Callable[[str], io.BytesIO]:
    def respond(url: str) -> io.BytesIO:
        message = HTTPMessage()

        for name, value in (headers or {}).items():
            message[name] = value

        raise urllib.error.HTTPError(url, status, "refused", message, io.BytesIO(body))

    # end function respond

    return respond


# end function refused


def stub_urlopen(
    monkeypatch: pytest.MonkeyPatch,
    respond: Callable[[str], io.BytesIO] = accepted,
) -> list[SentRequest]:
    """Replaces the publisher's urllib opener, so no request leaves the
    process, and records each request."""
    sent: list[SentRequest] = []

    def urlopen(
        request: urllib.request.Request, timeout: float | None = None
    ) -> io.BytesIO:
        assert isinstance(request.data, bytes)
        sent.append(
            SentRequest(
                url=request.full_url,
                method=request.get_method(),
                headers={name.lower(): value for name, value in request.header_items()},
                body=request.data,
                timeout=timeout,
            )
        )

        return respond(request.full_url)

    # end function urlopen

    monkeypatch.setattr(_publisher._OPENER, "open", urlopen)

    return sent


# end function stub_urlopen
