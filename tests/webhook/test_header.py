import pytest

from tests.webhook.helpers import BODY, SECRET, SIGNATURE, TIMESTAMP, clock_at
from useceleris_server import WebhookVerificationError, verify_webhook

T = f"t={TIMESTAMP}"

V1 = f"v1={SIGNATURE}"


@pytest.mark.parametrize(
    "header",
    [
        "",
        V1,
        T,
        f"t=17000000a0,{V1}",
        f"t={'1' * 16},{V1}",
        f"t=,{V1}",
        f"{T},{T},{V1}",
        f"{T},v1={SIGNATURE[:63]}",
        f"{T},v1={SIGNATURE}0",
        f"{T},v1={SIGNATURE.upper()}",
        f"{T},v1={SIGNATURE[:63]}g",
        f"{T},{V1},flag",
        f"{T}, {V1}",
        f"t=+{TIMESTAMP},{V1}",
        f"t=-{TIMESTAMP},{V1}",
        f"t={TIMESTAMP}.0,{V1}",
        "t=\u0661\u0667" + "\u0660" * 8 + f",{V1}",
    ],
    ids=[
        "empty",
        "no t",
        "no v1",
        "t with a letter",
        "t of 16 digits",
        "empty t",
        "two t",
        "v1 of 63 characters",
        "v1 of 65 characters",
        "uppercase v1",
        "v1 with a non-hex character",
        "item with no equals sign",
        "space after the comma",
        "t with a plus sign",
        "t with a minus sign",
        "t with a decimal point",
        "t with non-ASCII digits",
    ],
)
def test_a_malformed_header_is_refused(header: str) -> None:
    with pytest.raises(WebhookVerificationError) as caught:
        verify_webhook(
            signature_header=header, body=BODY, secret=SECRET, clock=clock_at(TIMESTAMP)
        )

    assert caught.value.reason == "MalformedHeader"
    assert caught.value.code == "WebhookVerification"


# end function test_a_malformed_header_is_refused


@pytest.mark.parametrize(
    "header",
    [
        f"v0=old,foo=bar,{T},{V1}",
        f"{T},v2=,{V1}",
        f"{T},{V1},v2=NOT-HEX,foo=bar=baz",
    ],
    ids=["before", "between", "after"],
)
def test_items_with_other_keys_are_ignored(header: str) -> None:
    verify_webhook(
        signature_header=header, body=BODY, secret=SECRET, clock=clock_at(TIMESTAMP)
    )


# end function test_items_with_other_keys_are_ignored
