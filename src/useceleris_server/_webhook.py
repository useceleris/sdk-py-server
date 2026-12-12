import hashlib
import hmac
import re
from collections.abc import Callable
from typing import Annotated, Literal, TypeAlias

from pydantic import Field, PlainValidator, TypeAdapter
from pydantic_core import PydanticCustomError
from typing_extensions import TypedDict
from useceleris_client import CelerisError

from useceleris_server._claims import WellFormedText, check_well_formed
from useceleris_server._constants import DEFAULT_WEBHOOK_TOLERANCE_SECONDS
from useceleris_server._parse_error import validate_input
from useceleris_server._signer import now_ms, read_clock_timestamp

WebhookVerificationReason: TypeAlias = Literal[
    "MalformedHeader", "SignatureMismatch", "TimestampOutsideTolerance"
]

_MESSAGES: dict[WebhookVerificationReason, str] = {
    "MalformedHeader": "The webhook signature header is malformed.",
    "SignatureMismatch": "The webhook signature does not match.",
    "TimestampOutsideTolerance": "The webhook timestamp is outside the tolerance.",
}

# [0-9] and not \d, because \d also matches digits outside ASCII.
_TIMESTAMP = re.compile("[0-9]{1,15}")

_SIGNATURE = re.compile("[0-9a-f]{64}")


def _check_body(value: object) -> str | bytes:
    if isinstance(value, str):
        return check_well_formed(value) if value else value

    if not isinstance(value, bytes):
        raise PydanticCustomError("body", "Must be str or bytes")

    return value


# end function _check_body


class _WebhookVerification(TypedDict):
    signature_header: str
    body: Annotated[str | bytes, PlainValidator(_check_body)]
    secret: WellFormedText
    tolerance_seconds: Annotated[int, Field(ge=0)]
    clock: Callable[[], int] | None


# end class _WebhookVerification


_WEBHOOK_VERIFICATION = TypeAdapter(_WebhookVerification)


class WebhookVerificationError(CelerisError):
    """The delivery is not valid. The message is fixed for each reason and
    never holds the header, the signature, the body or the secret."""

    def __init__(self, reason: WebhookVerificationReason) -> None:
        super().__init__("WebhookVerification", _MESSAGES[reason])
        self.reason = reason

    # end method __init__


# end class WebhookVerificationError


def verify_webhook(
    *,
    signature_header: str,
    body: str | bytes,
    secret: str,
    tolerance_seconds: int = DEFAULT_WEBHOOK_TOLERANCE_SECONDS,
    clock: Callable[[], int] | None = None,
) -> None:
    """Returns None when the delivery is valid. body is the exact request
    body: bytes, or str that is sent as UTF-8."""
    verification = validate_input(
        _WEBHOOK_VERIFICATION,
        {
            "signature_header": signature_header,
            "body": body,
            "secret": secret,
            "tolerance_seconds": tolerance_seconds,
            "clock": clock,
        },
        "webhook verification",
    )

    timestamps = []
    signatures = []

    for item in verification["signature_header"].split(","):
        key, separator, value = item.partition("=")

        if not separator:
            raise WebhookVerificationError("MalformedHeader")

        if key == "t":
            timestamps.append(value)
        elif key == "v1":
            signatures.append(value)

    if (
        len(timestamps) != 1
        or _TIMESTAMP.fullmatch(timestamps[0]) is None
        or not signatures
        or any(_SIGNATURE.fullmatch(signature) is None for signature in signatures)
    ):
        raise WebhookVerificationError("MalformedHeader")

    timestamp = timestamps[0]
    body_bytes = (
        verification["body"].encode()
        if isinstance(verification["body"], str)
        else verification["body"]
    )
    expected = hmac.new(
        verification["secret"].encode(),
        timestamp.encode() + b"." + body_bytes,
        hashlib.sha256,
    ).hexdigest()
    matched = False

    # Every v1 is compared, so the time taken does not show which one matched.
    for signature in signatures:
        matched |= hmac.compare_digest(signature, expected)

    if not matched:
        raise WebhookVerificationError("SignatureMismatch")

    clock_ms = now_ms if verification["clock"] is None else verification["clock"]
    now_seconds = read_clock_timestamp(clock_ms) // 1000

    if abs(now_seconds - int(timestamp)) > verification["tolerance_seconds"]:
        raise WebhookVerificationError("TimestampOutsideTolerance")


# end function verify_webhook
