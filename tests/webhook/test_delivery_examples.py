import base64
import json
from pathlib import Path
from typing import Any

import pytest

from tests.webhook.helpers import clock_at
from useceleris_server import WebhookVerificationError, verify_webhook

# The shared example deliveries: the same bytes as the copies in the other SDKs.
EXAMPLES: list[dict[str, Any]] = json.loads(
    (Path(__file__).parent / "webhook-delivery-examples.json").read_text()
)

EXPECTED_REASONS = {
    "malformed_header": "MalformedHeader",
    "signature_mismatch": "SignatureMismatch",
    "timestamp_outside_tolerance": "TimestampOutsideTolerance",
}


def test_the_example_file_is_whole() -> None:
    assert len(EXAMPLES) == 31
    assert {example["expect"] for example in EXAMPLES} == {"valid", *EXPECTED_REASONS}


# end function test_the_example_file_is_whole


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda example: example["name"])
def test_every_example_delivery_gives_its_expected_result(
    example: dict[str, Any],
) -> None:
    def verify() -> None:
        verify_webhook(
            signature_header=example["signature_header"],
            body=base64.b64decode(example["body_base64"], validate=True),
            secret=example["secret"],
            clock=clock_at(example["now"]),
        )

    # end function verify

    if example["expect"] == "valid":
        verify()

        return

    with pytest.raises(WebhookVerificationError) as caught:
        verify()

    assert caught.value.reason == EXPECTED_REASONS[example["expect"]], example["name"]


# end function test_every_example_delivery_gives_its_expected_result
