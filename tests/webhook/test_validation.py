from typing import Any

import pytest
from useceleris_client import ConfigurationError

from tests.webhook.helpers import (
    BODY,
    HEADER,
    SECRET,
    SIGNATURE,
    TIMESTAMP,
    clock_at,
)
from useceleris_server import WebhookVerificationError, verify_webhook

VERIFICATION: dict[str, Any] = {
    "signature_header": HEADER,
    "body": BODY,
    "secret": SECRET,
    "clock": clock_at(TIMESTAMP),
}


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"secret": ""}, "secret: Must not be empty."),
        ({"secret": None}, "secret: Input should be a valid string."),
        (
            {"secret": "whsec_\ud800"},
            "secret: Must not contain unpaired UTF-16 surrogates.",
        ),
        (
            {"signature_header": None},
            "signature_header: Input should be a valid string.",
        ),
        (
            {"signature_header": HEADER.encode()},
            "signature_header: Input should be a valid string.",
        ),
        ({"body": None}, "body: Must be str or bytes."),
        ({"body": bytearray(BODY)}, "body: Must be str or bytes."),
        ({"body": memoryview(BODY)}, "body: Must be str or bytes."),
        ({"body": {"events": []}}, "body: Must be str or bytes."),
        ({"body": "\udc80"}, "body: Must not contain unpaired UTF-16 surrogates."),
        (
            {"tolerance_seconds": -1},
            "tolerance_seconds: Input should be greater than or equal to 0.",
        ),
        (
            {"tolerance_seconds": 1.5},
            "tolerance_seconds: Input should be a valid integer.",
        ),
        (
            {"tolerance_seconds": 300.0},
            "tolerance_seconds: Input should be a valid integer.",
        ),
        (
            {"tolerance_seconds": True},
            "tolerance_seconds: Input should be a valid integer.",
        ),
        (
            {"tolerance_seconds": "300"},
            "tolerance_seconds: Input should be a valid integer.",
        ),
        (
            {"tolerance_seconds": None},
            "tolerance_seconds: Input should be a valid integer.",
        ),
        ({"clock": 1}, "clock: Input should be callable."),
    ],
)
def test_invalid_options_name_their_field(
    fields: dict[str, Any], expected: str
) -> None:
    with pytest.raises(ConfigurationError) as caught:
        verify_webhook(**{**VERIFICATION, **fields})

    assert str(caught.value) == f"Invalid webhook verification. {expected}"
    assert caught.value.__context__ is None


# end function test_invalid_options_name_their_field


@pytest.mark.parametrize("value", [float("nan"), 1.7e12, None, True])
def test_a_clock_value_that_is_not_an_integer_refuses(value: object) -> None:
    with pytest.raises(ConfigurationError) as caught:
        verify_webhook(**{**VERIFICATION, "clock": lambda: value})

    assert str(caught.value).startswith("Invalid timestamp from clock().")


# end function test_a_clock_value_that_is_not_an_integer_refuses


def test_an_unknown_option_is_a_type_error() -> None:
    with pytest.raises(TypeError, match="tolerance"):
        verify_webhook(**{**VERIFICATION, "tolerance": 10})


# end function test_an_unknown_option_is_a_type_error


@pytest.mark.parametrize(
    ("fields", "reason"),
    [
        ({"signature_header": f"t=1,v1={SIGNATURE},v1=X"}, "MalformedHeader"),
        ({"secret": "whsec_another"}, "SignatureMismatch"),
        ({"clock": clock_at(TIMESTAMP + 301)}, "TimestampOutsideTolerance"),
    ],
)
def test_the_error_holds_no_secret_signature_header_or_body(
    fields: dict[str, Any], reason: str
) -> None:
    verification = {**VERIFICATION, **fields}

    with pytest.raises(WebhookVerificationError) as caught:
        verify_webhook(**verification)

    error = caught.value
    assert error.reason == reason
    assert error.__context__ is None
    shown = " ".join([str(error), repr(error), repr(vars(error)), repr(error.args)])

    for secret_text in [
        verification["secret"],
        SIGNATURE,
        verification["signature_header"],
        BODY.decode(),
        "evt_1",
        str(TIMESTAMP),
    ]:
        assert secret_text not in shown


# end function test_the_error_holds_no_secret_signature_header_or_body
