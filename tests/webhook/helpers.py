import hashlib
import hmac
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

# The shared vectors: the same bytes as the backend's and realtime's copies.
VECTORS: list[dict[str, Any]] = json.loads(
    (Path(__file__).parent / "webhook-signing-vectors.json").read_text()
)

SECRET = "whsec_synthetic0123456789abcdefghijkl"

TIMESTAMP = 1_700_000_000

BODY = b'{"events":[{"id":"evt_1","type":"test","created_at":1700000000000,"data":{}}]}'


def sign(timestamp_text: str, body: bytes, secret: str = SECRET) -> str:
    """The expected v1, computed apart from the code under test."""
    return hmac.new(
        secret.encode(), timestamp_text.encode() + b"." + body, hashlib.sha256
    ).hexdigest()


# end function sign


def clock_at(seconds: int) -> Callable[[], int]:
    return lambda: seconds * 1000


# end function clock_at


SIGNATURE = sign(str(TIMESTAMP), BODY)

HEADER = f"t={TIMESTAMP},v1={SIGNATURE}"
