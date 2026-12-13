import io
import json
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from tests.publisher.helpers import PUBLISHER_OPTIONS, refused, stub_urlopen
from useceleris_server import HttpPublishError, create_publisher

MESSAGE: dict[str, Any] = {
    "channel": "room-42",
    "segment": "chat",
    "payload": "body-text",
}


def refusal(
    monkeypatch: pytest.MonkeyPatch,
    status: int,
    body: bytes,
    headers: dict[str, str] | None = None,
) -> HttpPublishError:
    stub_urlopen(monkeypatch, refused(status, body, headers))

    with pytest.raises(HttpPublishError) as caught:
        create_publisher(**PUBLISHER_OPTIONS).http_publish(**MESSAGE)

    return caught.value


# end function refusal


@pytest.mark.parametrize(
    ("status", "server_message"),
    [
        (400, "Body is required"),
        (403, "Invalid signature"),
        (413, "Message too large"),
        (503, "Rate limiter unavailable"),
    ],
)
def test_raises_http_publish_error_for_a_refusal(
    monkeypatch: pytest.MonkeyPatch, status: int, server_message: str
) -> None:
    error = refusal(
        monkeypatch, status, json.dumps({"message": server_message}).encode()
    )

    assert error.code == "HttpPublish"
    assert str(error) == "The server refused the HTTP publish."
    assert error.status == status
    assert error.server_message == server_message
    assert error.retry_after_seconds is None


# end function test_raises_http_publish_error_for_a_refusal


def test_reads_the_wait_time_from_the_json_of_a_429_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    error = refusal(
        monkeypatch,
        429,
        json.dumps(
            {
                "message": "Account message rate limit exceeded",
                "retry_after_seconds": 3,
            }
        ).encode(),
        {"Retry-After": "9"},
    )

    assert error.status == 429
    assert error.server_message == "Account message rate limit exceeded"
    assert error.retry_after_seconds == 3


# end function test_reads_the_wait_time_from_the_json_of_a_429_answer


def test_reads_the_wait_time_from_the_retry_after_header_when_the_json_has_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    error = refusal(monkeypatch, 429, b"Too Many Requests", {"Retry-After": "7"})

    assert error.status == 429
    assert error.server_message is None
    assert error.retry_after_seconds == 7


# end function test_reads_the_wait_time_from_the_retry_after_header_when_the_json_has_none


def test_ignores_a_retry_after_header_that_is_not_a_number_of_seconds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    error = refusal(
        monkeypatch,
        429,
        json.dumps({"message": "Rate limit exceeded"}).encode(),
        {"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"},
    )

    assert error.retry_after_seconds is None


# end function test_ignores_a_retry_after_header_that_is_not_a_number_of_seconds


def test_has_no_server_message_for_an_answer_without_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    error = refusal(monkeypatch, 502, b"<html>Bad Gateway</html>")

    assert error.status == 502
    assert error.server_message is None


# end function test_has_no_server_message_for_an_answer_without_json


def test_puts_no_secret_signature_body_hash_or_body_in_the_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent = stub_urlopen(
        monkeypatch, refused(403, json.dumps({"message": "Invalid signature"}).encode())
    )

    with pytest.raises(HttpPublishError) as caught:
        create_publisher(**PUBLISHER_OPTIONS).http_publish(**MESSAGE)

    error = caught.value
    exposed = repr(error) + str(error) + repr(vars(error))

    for sensitive in [
        PUBLISHER_OPTIONS["signing_secret"],
        sent[0].headers["x-celeris-signature"],
        sent[0].headers["x-celeris-body-sha256"],
        MESSAGE["payload"],
    ]:
        assert sensitive not in exposed

    assert error.__cause__ is None
    assert error.__context__ is None
    assert len(sent) == 1


# end function test_puts_no_secret_signature_body_hash_or_body_in_the_error


@pytest.mark.parametrize(
    "failure",
    [urllib.error.URLError("connection refused"), TimeoutError("timed out")],
)
def test_passes_a_failed_request_through_unchanged(
    monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    def fail(url: str) -> io.BytesIO:
        raise failure

    # end function fail

    stub_urlopen(monkeypatch, fail)

    with pytest.raises(type(failure)) as caught:
        create_publisher(**PUBLISHER_OPTIONS).http_publish(**MESSAGE)

    assert caught.value is failure


# end function test_passes_a_failed_request_through_unchanged


# urllib never follows a 307 or 308 for a POST by itself, but it follows a
# 301, 302 or 303 with a GET, so each one is checked.
@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_refuses_a_redirect_and_sends_nothing_to_its_location(status: int) -> None:
    paths: list[str] = []

    class RedirectingHandler(BaseHTTPRequestHandler):
        """Answers the publish route with a redirect to /elsewhere, and
        accepts anything at /elsewhere."""

        def answer(self) -> None:
            paths.append(self.path)
            self.rfile.read(int(self.headers.get("Content-Length", "0")))

            if self.path == "/elsewhere":
                body = json.dumps({"message_id": "m", "timestamp": "t"}).encode()
                self.send_response(202)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(status)
                self.send_header("Location", "/elsewhere")
                self.send_header("Content-Length", "0")
                self.end_headers()

        # end method answer

        do_GET = answer
        do_POST = answer

        def log_message(self, format: str, *args: object) -> None:
            pass

        # end method log_message

    # end class RedirectingHandler

    server = ThreadingHTTPServer(("127.0.0.1", 0), RedirectingHandler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()

    try:
        publisher = create_publisher(
            **PUBLISHER_OPTIONS, base_url=f"http://127.0.0.1:{server.server_port}"
        )

        with pytest.raises(HttpPublishError) as caught:
            publisher.http_publish(**MESSAGE)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

    assert caught.value.status == status
    assert paths == [
        "/channel/app_0123456789abcdef0123456789abcdef.room-42/segments/chat"
        "/server-messages"
    ]


# end function test_refuses_a_redirect_and_sends_nothing_to_its_location
