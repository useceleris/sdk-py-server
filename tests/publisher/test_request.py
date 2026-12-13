import hashlib
import hmac
from typing import Any

import pytest

from tests.publisher.helpers import (
    ACCEPTED_ANSWER,
    PUBLISHER_OPTIONS,
    stub_urlopen,
)
from useceleris_server import HttpPublishResult, create_publisher

MESSAGE: dict[str, Any] = {"channel": "room-42", "segment": "chat", "payload": "hello"}

ROUTE = (
    "/channel/app_0123456789abcdef0123456789abcdef.room-42/segments/chat"
    "/server-messages"
)

HELLO_SHA256 = hashlib.sha256(b"hello").hexdigest()


def expected_signature(signed_text: str) -> str:
    return hmac.new(b"synthetic-secret", signed_text.encode(), "sha256").hexdigest()


# end function expected_signature


def test_posts_to_the_production_endpoint_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent = stub_urlopen(monkeypatch)

    create_publisher(**PUBLISHER_OPTIONS).http_publish(**MESSAGE)

    assert sent[0].method == "POST"
    assert sent[0].url == f"https://realtime.useceleris.com{ROUTE}"


# end function test_posts_to_the_production_endpoint_by_default


@pytest.mark.parametrize(
    ("base_url", "expected"),
    [
        ("http://localhost:9001", f"http://localhost:9001{ROUTE}"),
        ("http://localhost:9001/", f"http://localhost:9001{ROUTE}"),
        (
            "https://realtime.example.com/celeris",
            f"https://realtime.example.com/celeris{ROUTE}",
        ),
    ],
)
def test_posts_under_the_given_base_url(
    monkeypatch: pytest.MonkeyPatch, base_url: str, expected: str
) -> None:
    sent = stub_urlopen(monkeypatch)

    create_publisher(**PUBLISHER_OPTIONS, base_url=base_url).http_publish(**MESSAGE)

    assert sent[0].url == expected


# end function test_posts_under_the_given_base_url


def test_encodes_the_segment_as_one_path_segment_and_signs_it_plain(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent = stub_urlopen(monkeypatch)

    create_publisher(**PUBLISHER_OPTIONS).http_publish(
        **{**MESSAGE, "segment": "team/a b?#%"}
    )

    assert sent[0].url == (
        "https://realtime.useceleris.com/channel/"
        "app_0123456789abcdef0123456789abcdef.room-42/segments/"
        "team%2Fa%20b%3F%23%25/server-messages"
    )
    assert sent[0].headers["x-celeris-signature"] == expected_signature(
        f"1700000000000\nroom-42\nteam/a b?#%\n\n\n{HELLO_SHA256}"
    )


# end function test_encodes_the_segment_as_one_path_segment_and_signs_it_plain


def test_sends_the_credential_headers_the_message_id_and_the_reference(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent = stub_urlopen(monkeypatch)

    create_publisher(**PUBLISHER_OPTIONS).http_publish(
        **MESSAGE, message_id="order-17", reference="billing:service"
    )

    assert sent[0].headers == {
        "content-type": "application/octet-stream",
        "x-celeris-client-id": "synthetic-client",
        "x-celeris-timestamp": "1700000000000",
        "x-celeris-body-sha256": HELLO_SHA256,
        "x-celeris-signature": expected_signature(
            f"1700000000000\nroom-42\nchat\norder-17\nbilling:service\n{HELLO_SHA256}"
        ),
        "x-celeris-message-id": "order-17",
        "x-celeris-reference": "billing:service",
    }


# end function test_sends_the_credential_headers_the_message_id_and_the_reference


def test_signs_empty_lines_and_sends_no_header_for_an_absent_message_id_and_reference(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent = stub_urlopen(monkeypatch)

    create_publisher(**PUBLISHER_OPTIONS).http_publish(**MESSAGE)

    assert sent[0].headers == {
        "content-type": "application/octet-stream",
        "x-celeris-client-id": "synthetic-client",
        "x-celeris-timestamp": "1700000000000",
        "x-celeris-body-sha256": HELLO_SHA256,
        "x-celeris-signature": expected_signature(
            f"1700000000000\nroom-42\nchat\n\n\n{HELLO_SHA256}"
        ),
    }


# end function test_signs_empty_lines_and_sends_no_header_for_an_absent_message_id_and_reference


@pytest.mark.parametrize("field", ["message_id", "reference"])
def test_changes_the_signature_with_the_field(
    monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    sent = stub_urlopen(monkeypatch)
    publisher = create_publisher(**PUBLISHER_OPTIONS)

    publisher.http_publish(**MESSAGE)
    publisher.http_publish(**{**MESSAGE, field: "value-a"})
    publisher.http_publish(**{**MESSAGE, field: "value-b"})

    assert len({request.headers["x-celeris-signature"] for request in sent}) == 3


# end function test_changes_the_signature_with_the_field


@pytest.mark.parametrize(
    ("payload", "expected_body"),
    [
        ("hello-서버", "hello-서버".encode()),
        (bytes([0, 255, 195, 40]), bytes([0, 255, 195, 40])),
    ],
)
def test_sends_the_raw_body_that_the_body_hash_hashes(
    monkeypatch: pytest.MonkeyPatch, payload: str | bytes, expected_body: bytes
) -> None:
    sent = stub_urlopen(monkeypatch)

    create_publisher(**PUBLISHER_OPTIONS).http_publish(
        **{**MESSAGE, "payload": payload}
    )

    assert sent[0].body == expected_body
    assert (
        sent[0].headers["x-celeris-body-sha256"]
        == hashlib.sha256(expected_body).hexdigest()
    )


# end function test_sends_the_raw_body_that_the_body_hash_hashes


def test_signs_with_a_fresh_timestamp_from_the_clock_for_each_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent = stub_urlopen(monkeypatch)
    timestamps = iter([1_700_000_000_000, 1_700_000_000_001])
    publisher = create_publisher(
        **{**PUBLISHER_OPTIONS, "clock": lambda: next(timestamps)}
    )

    publisher.http_publish(**MESSAGE)
    publisher.http_publish(**MESSAGE)

    assert sent[0].headers["x-celeris-timestamp"] == "1700000000000"
    assert sent[1].headers["x-celeris-timestamp"] == "1700000000001"
    assert (
        sent[0].headers["x-celeris-signature"] != sent[1].headers["x-celeris-signature"]
    )


# end function test_signs_with_a_fresh_timestamp_from_the_clock_for_each_call


def test_returns_the_message_id_and_the_timestamp_of_the_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stub_urlopen(monkeypatch)

    result = create_publisher(**PUBLISHER_OPTIONS).http_publish(**MESSAGE)

    assert result == HttpPublishResult(
        message_id=ACCEPTED_ANSWER["message_id"],
        timestamp=ACCEPTED_ANSWER["timestamp"],
    )


# end function test_returns_the_message_id_and_the_timestamp_of_the_answer


@pytest.mark.parametrize("timeout", [None, 2.5])
def test_gives_the_timeout_to_the_http_call(
    monkeypatch: pytest.MonkeyPatch, timeout: float | None
) -> None:
    sent = stub_urlopen(monkeypatch)

    create_publisher(**PUBLISHER_OPTIONS).http_publish(**MESSAGE, timeout=timeout)

    assert sent[0].timeout == timeout


# end function test_gives_the_timeout_to_the_http_call
