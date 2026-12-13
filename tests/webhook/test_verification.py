from typing import Any

import pytest

from tests.webhook.helpers import (
    BODY,
    HEADER,
    SECRET,
    SIGNATURE,
    TIMESTAMP,
    VECTORS,
    clock_at,
    sign,
)
from useceleris_server import WebhookVerificationError, verify_webhook


@pytest.mark.parametrize("vector", VECTORS, ids=lambda vector: vector["name"])
def test_every_shared_vector_verifies(vector: dict[str, Any]) -> None:
    for body in (vector["body"], vector["body"].encode()):
        verify_webhook(
            signature_header=vector["signature_header"],
            body=body,
            secret=vector["secret"],
            clock=clock_at(vector["timestamp"]),
        )


# end function test_every_shared_vector_verifies


def test_text_and_bytes_of_the_same_body_give_the_same_result() -> None:
    text = "héllo wörld 世界 🚀"
    header = f"t={TIMESTAMP},v1={sign(str(TIMESTAMP), text.encode())}"

    for body in (text, text.encode()):
        verify_webhook(
            signature_header=header, body=body, secret=SECRET, clock=clock_at(TIMESTAMP)
        )

    for body in (text + "!", (text + "!").encode()):
        with pytest.raises(WebhookVerificationError) as caught:
            verify_webhook(
                signature_header=header,
                body=body,
                secret=SECRET,
                clock=clock_at(TIMESTAMP),
            )

        assert caught.value.reason == "SignatureMismatch"


# end function test_text_and_bytes_of_the_same_body_give_the_same_result


@pytest.mark.parametrize(
    ("header", "body", "secret"),
    [
        (HEADER, BODY, "whsec_another"),
        (HEADER, BODY[:-1] + b"]", SECRET),
        (f"t={TIMESTAMP + 1},v1={SIGNATURE}", BODY, SECRET),
    ],
    ids=["wrong secret", "changed body byte", "changed t"],
)
def test_a_changed_input_is_a_signature_mismatch(
    header: str, body: bytes, secret: str
) -> None:
    with pytest.raises(WebhookVerificationError) as caught:
        verify_webhook(
            signature_header=header, body=body, secret=secret, clock=clock_at(TIMESTAMP)
        )

    assert caught.value.reason == "SignatureMismatch"
    assert caught.value.code == "WebhookVerification"


# end function test_a_changed_input_is_a_signature_mismatch


def test_a_wrong_signature_outside_the_tolerance_is_a_signature_mismatch() -> None:
    with pytest.raises(WebhookVerificationError) as caught:
        verify_webhook(
            signature_header=HEADER,
            body=BODY,
            secret="whsec_another",
            clock=clock_at(TIMESTAMP + 10_000),
        )

    assert caught.value.reason == "SignatureMismatch"


# end function test_a_wrong_signature_outside_the_tolerance_is_a_signature_mismatch


@pytest.mark.parametrize("position", [0, 1, 2])
def test_one_matching_v1_in_any_position_verifies(position: int) -> None:
    signatures = [sign(str(TIMESTAMP), BODY, "whsec_old")] * 3
    signatures[position] = SIGNATURE
    header = f"t={TIMESTAMP}," + ",".join(f"v1={value}" for value in signatures)

    verify_webhook(
        signature_header=header, body=BODY, secret=SECRET, clock=clock_at(TIMESTAMP)
    )


# end function test_one_matching_v1_in_any_position_verifies


def test_several_v1_with_no_match_are_a_signature_mismatch() -> None:
    header = (
        f"t={TIMESTAMP},v1={sign(str(TIMESTAMP), BODY, 'whsec_old')},"
        f"v1={sign(str(TIMESTAMP), BODY, 'whsec_older')}"
    )

    with pytest.raises(WebhookVerificationError) as caught:
        verify_webhook(
            signature_header=header, body=BODY, secret=SECRET, clock=clock_at(TIMESTAMP)
        )

    assert caught.value.reason == "SignatureMismatch"


# end function test_several_v1_with_no_match_are_a_signature_mismatch


def test_a_timestamp_with_leading_zeros_is_signed_as_sent() -> None:
    sent = "0001700000000"
    verify_webhook(
        signature_header=f"t={sent},v1={sign(sent, BODY)}",
        body=BODY,
        secret=SECRET,
        clock=clock_at(TIMESTAMP),
    )

    with pytest.raises(WebhookVerificationError) as caught:
        verify_webhook(
            signature_header=f"t={sent},v1={sign(str(TIMESTAMP), BODY)}",
            body=BODY,
            secret=SECRET,
            clock=clock_at(TIMESTAMP),
        )

    assert caught.value.reason == "SignatureMismatch"


# end function test_a_timestamp_with_leading_zeros_is_signed_as_sent


@pytest.mark.parametrize("body", ["", b""])
def test_an_empty_body_verifies_over_the_timestamp_and_the_dot(
    body: str | bytes,
) -> None:
    verify_webhook(
        signature_header=f"t={TIMESTAMP},v1={sign(str(TIMESTAMP), b'')}",
        body=body,
        secret=SECRET,
        clock=clock_at(TIMESTAMP),
    )


# end function test_an_empty_body_verifies_over_the_timestamp_and_the_dot
