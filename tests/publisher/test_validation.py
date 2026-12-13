import urllib.request
from typing import Any

import pytest
from useceleris_client import ConfigurationError

from tests.publisher.helpers import PUBLISHER_OPTIONS, stub_urlopen
from useceleris_server import create_publisher

MESSAGE: dict[str, Any] = {"channel": "room-42", "segment": "chat", "payload": "hello"}

ABSOLUTE_URL_RULE = "base_url: Must be an absolute http or https URL."

PLAIN_URL_RULE = (
    "base_url: Must not contain a username, a password, a query string or a fragment."
)


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ({"client_id": ""}, "client_id: Must not be empty."),
        ({"client_id": "client:one"}, "client_id: Must not contain a colon, CR or LF."),
        (
            {"client_id": "c" * 129},
            "client_id: Must be at most 128 UTF-8 bytes.",
        ),
        ({"signing_secret": ""}, "signing_secret: Must not be empty."),
        ({"clock": 1}, "clock: Input should be callable."),
        ({"base_url": "wss://realtime.example.com"}, ABSOLUTE_URL_RULE),
        ({"base_url": "/celeris"}, ABSOLUTE_URL_RULE),
        ({"base_url": "https://realtime.example.com:port"}, ABSOLUTE_URL_RULE),
        (
            {"base_url": "https://user:password-value@realtime.example.com"},
            PLAIN_URL_RULE,
        ),
        ({"base_url": "https://realtime.example.com/?region=eu"}, PLAIN_URL_RULE),
        ({"base_url": "https://realtime.example.com/#top"}, PLAIN_URL_RULE),
        ({"app_id": ""}, "app_id: Must not be empty."),
        ({"app_id": None}, "app_id: Input should be a valid string."),
        *(
            (
                {"app_id": app_id},
                "app_id: Must contain only ASCII letters, digits or underscores (_).",
            )
            for app_id in ["app.1", "app-1", "app/1", "app 1", "appé1"]
        ),
    ],
)
def test_refuses_invalid_options_at_construction(
    options: dict[str, Any], expected: str
) -> None:
    with pytest.raises(ConfigurationError) as caught:
        create_publisher(**{**PUBLISHER_OPTIONS, **options})

    assert str(caught.value) == f"Invalid publisher options. {expected}"
    assert caught.value.code == "Configuration"


# end function test_refuses_invalid_options_at_construction


def test_refuses_an_unknown_option_and_a_missing_app_id() -> None:
    options: dict[str, Any] = {**PUBLISHER_OPTIONS, "fetch": object()}

    with pytest.raises(TypeError, match="fetch"):
        create_publisher(**options)

    options = {**PUBLISHER_OPTIONS}
    del options["app_id"]

    with pytest.raises(TypeError, match="app_id"):
        create_publisher(**options)


# end function test_refuses_an_unknown_option_and_a_missing_app_id


@pytest.mark.parametrize(
    ("request_fields", "expected"),
    [
        (
            {"channel": "room 42"},
            "channel: Must contain only ASCII letters, digits, hyphens (-) or "
            "underscores (_).",
        ),
        ({"channel": "c" * 129}, "channel: Must be at most 128 characters."),
        ({"segment": ""}, "segment: Must not be empty."),
        ({"segment": "chat\nroom"}, "segment: Must not contain CR or LF."),
        (
            {"segment": "chat\troom"},
            "segment: Must not contain control characters.",
        ),
        ({"payload": ""}, "payload: Must not be empty."),
        ({"payload": b""}, "payload: Must not be empty."),
        ({"payload": 42}, "payload: Must be str or bytes."),
        ({"payload": bytearray(b"hello")}, "payload: Must be str or bytes."),
        (
            {"payload": "\ud800"},
            "payload: Must not contain unpaired UTF-16 surrogates.",
        ),
        *(
            (
                {field: value},
                f"{field}: {rule}.",
            )
            for field in ["message_id", "reference"]
            for value, rule in [
                ("", "Must not be empty"),
                ("value 17", "Must contain only visible ASCII characters"),
                ("заказ", "Must contain only visible ASCII characters"),
                ("m" * 129, "Must be at most 128 characters"),
            ]
        ),
        ({"timeout": 0}, "timeout: Input should be greater than 0."),
        ({"timeout": True}, "timeout: Input should be a valid number."),
    ],
)
def test_refuses_an_invalid_request_before_any_request(
    monkeypatch: pytest.MonkeyPatch, request_fields: dict[str, Any], expected: str
) -> None:
    sent = stub_urlopen(monkeypatch)

    with pytest.raises(ConfigurationError) as caught:
        create_publisher(**PUBLISHER_OPTIONS).http_publish(
            **{**MESSAGE, **request_fields}
        )

    assert str(caught.value) == f"Invalid HTTP publish request. {expected}"
    assert caught.value.code == "Configuration"
    assert sent == []


# end function test_refuses_an_invalid_request_before_any_request


def test_refuses_an_unknown_key_before_any_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent = stub_urlopen(monkeypatch)
    request: dict[str, Any] = {**MESSAGE, "replay": True}

    with pytest.raises(TypeError, match="replay"):
        create_publisher(**PUBLISHER_OPTIONS).http_publish(**request)

    assert sent == []


# end function test_refuses_an_unknown_key_before_any_request


@pytest.mark.parametrize(
    "request_fields",
    [
        {"channel": "c" * 128},
        {"message_id": f"!{'m' * 126}~"},
        {"reference": f"!{'r' * 126}~"},
    ],
)
def test_accepts_the_longest_values(
    monkeypatch: pytest.MonkeyPatch, request_fields: dict[str, Any]
) -> None:
    sent = stub_urlopen(monkeypatch)

    create_publisher(**PUBLISHER_OPTIONS).http_publish(**{**MESSAGE, **request_fields})

    assert len(sent) == 1


# end function test_accepts_the_longest_values


def test_refuses_an_https_publish_at_the_call_in_a_python_without_ssl(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent = stub_urlopen(monkeypatch)
    monkeypatch.delattr(urllib.request, "HTTPSHandler")
    publisher = create_publisher(**PUBLISHER_OPTIONS)

    with pytest.raises(ConfigurationError) as caught:
        publisher.http_publish(**MESSAGE)

    assert str(caught.value) == (
        "HTTP publish to an https base URL requires the ssl module, which this "
        "Python does not provide."
    )
    assert sent == []

    create_publisher(
        **PUBLISHER_OPTIONS, base_url="http://127.0.0.1:9001"
    ).http_publish(**MESSAGE)

    assert len(sent) == 1


# end function test_refuses_an_https_publish_at_the_call_in_a_python_without_ssl
