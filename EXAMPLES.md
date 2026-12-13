# useceleris-server: consumer examples

> Every snippet below is checked with `mypy --strict` against the public surface on every `nox` run ([drift test](tests/test_examples.py)). The signing secret lives only on trusted servers, never in a browser, mobile or desktop app.

## Sign credentials

```python
import os

from useceleris_server import create_signer

signer = create_signer(
    client_id=os.environ["CELERIS_CLIENT_ID"],
    signing_secret=os.environ["CELERIS_SIGNING_SECRET"],
)

# Least privilege: one channel, explicit segment permissions.
credentials = signer.sign(
    {
        "channels": {"kind": "restricted", "references": ["room-42"]},
        "permissions": {
            "kind": "restricted",
            "segments": [{"segment_id": "chat", "read": True, "write": True}],
        },
        "reference": "user-8317",  # your app's identity for this user (no colons)
        "replay": {"lookback_ms": 30_000},  # or False (the default)
        "allow_echo": False,  # the default
    }
)
# Credentials(payload=..., signature=...): opaque, pass both through unchanged.
```

Unrestricted access needs the explicit opt-in, never an empty list:

```python
broad = signer.sign(
    {
        "channels": {"kind": "all"},
        "permissions": {"kind": "all", "read": True, "write": False},
    }
)
```

Signing is synchronous and deterministic for fixed inputs; the `clock` option exists for tests.

## A credential endpoint

The application authenticates its own user, derives the authorized claims server-side, and signs. Never trust permissions the client asks for. The shape below is framework-neutral; [examples/credential_endpoint.py](examples/credential_endpoint.py) runs it on the standard library's `http.server`.

```python
from useceleris_server import SigningClaims


def credentials_for(
    user: User, channel_reference: str, lookback_ms: int | None
) -> dict[str, str]:
    if not user.may_access(channel_reference):
        raise PermissionError(channel_reference)

    claims: SigningClaims = {
        "channels": {"kind": "restricted", "references": [channel_reference]},
        "permissions": permissions_for(user, channel_reference),  # the server decides
        "reference": user.reference,
        "replay": {"lookback_ms": lookback_ms} if lookback_ms is not None else False,
    }
    credentials = signer.sign(claims)

    return {"payload": credentials.payload, "signature": credentials.signature}
```

Credentials are short-lived: sign fresh per request, never cache or backdate.

## A trusted server consuming realtime

When a trusted server itself consumes realtime, `create_credential_provider` bridges the signer to the client's credential provider: fresh claims and a fresh timestamp per connection attempt.

```python
import os

from useceleris_client import create_client

from useceleris_server import (
    CredentialRequest,
    SigningClaims,
    create_credential_provider,
)


def claims_for(request: CredentialRequest) -> SigningClaims:
    # request.reason is "initial" or "reconnect"; on reconnect,
    # request.replay_lookback_ms covers the outage.
    return {
        "channels": {"kind": "restricted", "references": [request.channel_reference]},
        "permissions": {"kind": "all", "read": True, "write": True},
        "reference": "service-worker-1",
        "replay": (
            {"lookback_ms": request.replay_lookback_ms}
            if request.replay_lookback_ms is not None
            else False
        ),
    }


client = create_client(
    app_id=os.environ["CELERIS_APP_ID"],
    credential_provider=create_credential_provider(signer=signer, claims=claims_for),
)
channel = client.channel("room-42")
await channel.connect()
```

`claims_for` is authoritative: nothing from the request can widen scope beyond what it returns. If it returns invalid claims, the connection attempt fails with the client's generic `Transport` error, which never repeats what went wrong; check a claims function by signing its result directly, `signer.sign(claims_for(request))`, which raises a `ConfigurationError` naming the claim and the rule. It may also be an `async def`, for claims that need a database lookup; cancelling the connection attempt while it runs cancels it, and nothing is signed.

## A backend that publishes over HTTP

A backend that only sends messages uses a publisher, with no WebSocket. The publisher takes the signer's options and the app id. Each call signs its own request with a fresh timestamp. The SDK does not retry.

```python
import asyncio
import os

from useceleris_server import HttpPublishError, create_publisher

publisher = create_publisher(
    app_id=os.environ["CELERIS_APP_ID"],
    client_id=os.environ["CELERIS_CLIENT_ID"],
    signing_secret=os.environ["CELERIS_SIGNING_SECRET"],
)

try:
    # http_publish is synchronous, so an asyncio application runs it on a
    # worker thread.
    result = await asyncio.to_thread(
        publisher.http_publish,
        channel="room-42",
        segment="chat",
        payload='{"order": 17, "state": "ready"}',
        # The server sends a message id only once in 120 seconds, so a retry
        # with the same id is safe.
        message_id="order-17-ready",
        reference="billing-service",
    )
    print(result.message_id, result.timestamp)
except HttpPublishError as error:
    # The status, the server's message and the wait time, if the server gave one.
    print(error.status, error.server_message, error.retry_after_seconds)
```

A subscriber of `chat` on `room-42` receives the exact payload bytes, with `order-17-ready` as the message id and `billing-service` as the token reference.

## A webhook receiver

A backend that receives webhooks checks each delivery before it uses the body. It gives the raw body bytes to `verify_webhook` and answers 400 to a delivery that is not valid.

```python
import json
import os

from useceleris_server import WebhookVerificationError, verify_webhook


def receive_webhook(signature_header: str, body: bytes) -> int:
    try:
        verify_webhook(
            signature_header=signature_header,  # the Celeris-Signature header
            body=body,  # the raw bytes, not parsed
            secret=os.environ["CELERIS_WEBHOOK_SECRET"],
        )
    except WebhookVerificationError as error:
        # MalformedHeader, SignatureMismatch or TimestampOutsideTolerance.
        print(error.reason)
        return 400

    for event in json.loads(body)["events"]:
        print(event["type"], event["data"])

    return 200
```

The function refuses a delivery that is more than 300 seconds old or early. Set `tolerance_seconds` to change this limit.

## Errors

```python
from useceleris_client import ConfigurationError

try:
    signer.sign(
        {
            "channels": {"kind": "restricted", "references": []},
            "permissions": {"kind": "all", "read": True, "write": True},
        }
    )
except ConfigurationError as error:
    # Invalid claims. channels.references: Must list at least one channel reference.
    print(error.code, error)
```

Errors name the option, claim or field that failed and the rule it broke, never the secret, the claims or the input.

## What never appears here

Signing in a browser, secrets in client code, a WebSocket transport or reconnect implementation, credential caching, a retry of a refused HTTP publish, or a dependency from the client on this package: the dependency runs server to client only.
