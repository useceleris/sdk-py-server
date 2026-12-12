# useceleris-server

[![PyPI](https://img.shields.io/pypi/v/useceleris-server)](https://pypi.org/project/useceleris-server/)
[![Python versions](https://img.shields.io/pypi/pyversions/useceleris-server)](https://pypi.org/project/useceleris-server/)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](https://github.com/useceleris/sdk-py-server/blob/main/LICENSE)

Credential signing and HTTP publish for Celeris on trusted servers, plus the bridge from the signer to [`useceleris-client`](https://pypi.org/project/useceleris-client/)'s credential provider.

## How it fits

Your server authenticates the user, decides what they may do (which channels, which segments, read or write, replay, echo), and signs those claims with your signing secret. The client connects with the resulting opaque credentials, which it fetches fresh for every connection attempt:

```text
app --(your session)--> your credential endpoint --signer.sign()--> {payload, signature}
app --(payload, signature)--> Celeris
```

A backend that only sends messages uses `http_publish`, with no WebSocket. A backend that receives uses `useceleris-client` like any other application, and signs its own credentials in-process.

## Install

```sh
pip install useceleris-server
```

Python 3.10 to 3.14, with type information (`py.typed`). It installs `useceleris-client`, whose `Credentials`, `CredentialRequest` and `ConfigurationError` it uses; the client never depends on this package. Install it only where the signing secret may live.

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
        "reference": "user-8317",  # the identity peers see
    }
)
# credentials.payload and credentials.signature go to the client unchanged.
```

`create_signer` validates its options at once. `sign(claims)` is synchronous: it validates the claims, stamps the current time in Unix milliseconds, and returns `Credentials(payload, signature)`, opaque strings that `repr()` never shows. Sign fresh for every request; never cache or backdate. A signer holds no resources and needs no disposal, and its `repr()` never shows the secret. The optional `clock`, returning Unix milliseconds, exists for tests.

Unrestricted access is an explicit opt-in, never an empty list:

```python
broad = signer.sign(
    {
        "channels": {"kind": "all"},
        "permissions": {"kind": "all", "read": True, "write": False},
    }
)
```

## Claims reference

| Claim         | Values                                                                                                                                                                                           | Default  |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------- |
| `channels`    | `{"kind": "all"}`, or `{"kind": "restricted", "references": [...]}`: at least one reference, no repeats, each 1 to 128 ASCII letters, digits, hyphens or underscores                              | Required |
| `permissions` | `{"kind": "all", "read": bool, "write": bool}`, or `{"kind": "restricted", "segments": [{"segment_id": str, "read": bool, "write": bool}, ...]}`: segment ids non-empty, without CR or LF, no repeats; an empty list grants nothing | Required |
| `reference`   | The identity peers see in message metadata and presence: non-empty, without a colon, CR or LF                                                                                                     | Not set  |
| `replay`      | `False`, `True` for the server's default replay window, or `{"lookback_ms": int}` from 0 to 4294967295                                                                                            | `False`  |
| `allow_echo`  | `True` lets a connection receive its own publishes                                                                                                                                               | `False`  |

Validation is strict: `1` is not a `bool`, a tuple is not a list, and text with unpaired surrogates is refused. Keys beyond these are ignored, so never rely on one to grant or restrict anything. A subscription needs `read` and a publish needs `write`: a write-only token publishes and cannot subscribe, and a read-only token subscribes and cannot publish. The server refuses the subscription of a write-only token with a `PermissionDeniedError`. `SigningClaims` and its parts (`ChannelScope`, `SegmentPermissions`, `SegmentClaim`, `ReplayLookback`, and the `All*` / `Restricted*` shapes) are exported for annotations.

## A credential endpoint

Every application you ship to users (browser, mobile, desktop, CLI) fetches credentials from an endpoint like this one. It runs behind your own authentication, authorizes the requested channel, decides the claims server-side, and signs fresh for each request:

```python
from useceleris_server import SigningClaims


def credentials_for(
    user: User, channel_reference: str, replay_lookback_ms: int | None
) -> dict[str, str]:
    # `user` is the caller your framework authenticated (a session or bearer
    # token), never something read from the request body.
    if not user.may_access(channel_reference):
        raise PermissionError("forbidden")  # answer 403

    claims: SigningClaims = {
        "channels": {"kind": "restricted", "references": [channel_reference]},
        "permissions": permissions_for(user, channel_reference),  # your decision
        "reference": user.reference,
        # A reconnect asks to replay its outage; cap it by your own policy.
        "replay": (
            {"lookback_ms": min(replay_lookback_ms, 30_000)}
            if replay_lookback_ms is not None
            else False
        ),
    }
    credentials = signer.sign(claims)

    return {"payload": credentials.payload, "signature": credentials.signature}
```

Return the dictionary as JSON from any framework's authenticated route (Django, Flask, FastAPI, a serverless function). Never sign permissions the caller asked for. [examples/credential_endpoint.py](https://github.com/useceleris/sdk-py-server/blob/main/examples/credential_endpoint.py) serves the same pattern on the standard library's `http.server`, answering 401 and 403 itself.

## A backend that consumes realtime

A trusted backend that connects with `useceleris-client` signs its own credentials. `create_credential_provider` turns a signer and a claims function into the client's credential provider:

```python
import os

from useceleris_client import create_client

from useceleris_server import (
    CredentialRequest,
    SigningClaims,
    create_credential_provider,
)


def claims_for(request: CredentialRequest) -> SigningClaims:
    if request.channel_reference != "room-42":
        raise PermissionError("this worker serves room-42 only")

    return {
        "channels": {"kind": "restricted", "references": ["room-42"]},
        "permissions": {
            "kind": "restricted",
            "segments": [{"segment_id": "chat", "read": True, "write": True}],
        },
        "reference": "worker-1",
        # request.reason is "initial" or "reconnect"; on reconnect,
        # request.replay_lookback_ms covers the outage.
        "replay": (
            {"lookback_ms": min(request.replay_lookback_ms, 30_000)}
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

The provider calls `claims(request)` for every connection attempt, awaits it if it is an `async def` (for a database lookup, say), and signs the result with a fresh timestamp. The claims function is authoritative: nothing from the request widens scope beyond what it returns. Cancelling the attempt while it is awaited cancels it, and nothing is signed. An error it raises, or invalid claims it returns, fails the attempt with the client's generic `Transport` error, which never repeats what went wrong; to see which claim and rule failed, sign its result directly with `signer.sign(claims_for(request))`.

[examples/quickstart.py](https://github.com/useceleris/sdk-py-server/blob/main/examples/quickstart.py) is a complete worker that connects, subscribes, publishes and lists presence.

## Publish over HTTP

A backend that only sends messages does not need a WebSocket. `create_publisher` takes the signer's options and your app id. `http_publish` sends one message to one segment:

```python
import os

from useceleris_server import create_publisher

publisher = create_publisher(
    app_id=os.environ["CELERIS_APP_ID"],
    client_id=os.environ["CELERIS_CLIENT_ID"],
    signing_secret=os.environ["CELERIS_SIGNING_SECRET"],
)

result = publisher.http_publish(
    channel="room-42",
    segment="chat",
    payload="Order 17 is ready.",  # str is sent as UTF-8; bytes are sent unchanged
    message_id="order-17-ready",  # optional
    reference="billing-service",  # optional
    timeout=10,  # optional, in seconds
)
print(result.message_id, result.timestamp)
```

`http_publish` is synchronous. In an asyncio application, run it on a worker thread:

```python
import asyncio

result = await asyncio.to_thread(
    publisher.http_publish, channel="room-42", segment="chat", payload=b"\x00\x01"
)
```

Each call signs its request with a fresh timestamp and sends one `POST`. The request has `Content-Type: application/octet-stream`. The SDK does not retry. It does not follow a redirect: a 3xx answer is a refusal. Subscribers of the segment receive the exact payload bytes.

- `payload` is a `str` or `bytes` of at least 1 byte.
- `message_id` and `reference` each have 1 to 128 visible ASCII characters (`!` to `~`). When the server got the same message id on the channel in the last 120 seconds, it accepts the call and does not send the message again. Thus, a retry with the same id is safe. Subscribers see `reference` as the token reference of the message. Without them, the server makes them.
- `base_url` is `https://realtime.useceleris.com` by default. Set it only for a local or self-hosted stack. It is an absolute `http` or `https` URL with no user name, password, query string or fragment. A path prefix is kept.
- The result has `message_id` and `timestamp` (RFC 3339) from the server.

A status other than 2xx raises `HttpPublishError`, with `code` `"HttpPublish"`. It has `status`, `server_message` (the server's `message`, or `None`) and `retry_after_seconds` (`None` when the server gives no wait time). Its text is always "The server refused the HTTP publish." and never holds the server's text, the secret, the signature or the body:

```python
from useceleris_server import HttpPublishError

try:
    publisher.http_publish(channel="room-42", segment="chat", payload="hello")
except HttpPublishError as error:
    # For example: 429 Account message rate limit exceeded 3
    print(error.status, error.server_message, error.retry_after_seconds)
```

A request that does not complete raises the error of `urllib.request` unchanged, such as `urllib.error.URLError` or `TimeoutError`.

## Verify a webhook

Celeris signs each webhook delivery with the secret of the endpoint. `verify_webhook` checks one delivery. Give it the value of the `Celeris-Signature` header, the body that you received and the endpoint secret:

```python
import json
import os
from typing import Any

from useceleris_server import WebhookVerificationError, verify_webhook


def handle_webhook(signature_header: str, body: bytes) -> int:
    try:
        verify_webhook(
            signature_header=signature_header,
            body=body,
            secret=os.environ["CELERIS_WEBHOOK_SECRET"],
        )
    except WebhookVerificationError as error:
        print(error.reason)
        return 400  # the delivery is not valid

    events: list[dict[str, Any]] = json.loads(body)["events"]

    for event in events:
        print(event["id"], event["type"], event["data"])

    return 200
```

- `body` is `bytes`, or a `str` that the function encodes as UTF-8. The signature is for the exact bytes. Do not parse and serialize the body before the check.
- `tolerance_seconds` is 300 by default. The function refuses a delivery when its timestamp and the clock have a larger difference in seconds.
- `clock` is optional. It is the same millisecond clock that `create_signer` takes.
- The function returns `None` when the delivery is valid. It does not parse the body.

An invalid delivery raises `WebhookVerificationError`, with `code` `"WebhookVerification"`. Its `reason` is `"MalformedHeader"`, `"SignatureMismatch"` or `"TimestampOutsideTolerance"`. Its text is fixed for each reason. It never holds the header, the signature, the body or the secret.

## Errors

Every invalid option, claim or request raises `ConfigurationError` from `useceleris_client`, with `code` `"Configuration"`, before any network work. Its message names each option, claim or field that failed and the rule it broke, never the value, the secret or the claims:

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

| Raised by                      | When                                                                                                                      |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------------- |
| `create_signer()`              | `client_id` is empty or contains a colon, CR or LF; `signing_secret` is empty; either holds unpaired surrogates; `clock` is not callable |
| `Signer.sign()`                | The claims are invalid, or `clock()` raised or returned something other than an `int` from 1 to 253402300799999            |
| `create_credential_provider()` | `signer` has no callable `sign`, or `claims` is not callable                                                              |
| `create_publisher()`           | An option of `create_signer()` is invalid; `app_id` is empty or has a character other than an ASCII letter, a digit or an underscore; `base_url` is not an absolute `http` or `https` URL, or has a user name, a password, a query string or a fragment |
| `Publisher.http_publish()`     | `channel` breaks the claims rule; `segment` is empty or has CR or LF; `payload` is not `str` or `bytes`, is empty or holds unpaired surrogates; `message_id` or `reference` is not 1 to 128 visible ASCII characters; `timeout` is not a number above 0; `clock()` fails as for `sign()`; the base URL is `https` and Python has no `ssl` module |
| `verify_webhook()`             | `signature_header` is not a `str`; `body` is not `str` or `bytes`, or holds unpaired surrogates; `secret` is empty or holds unpaired surrogates; `tolerance_seconds` is not an `int` of 0 or more; `clock()` fails as for `sign()` |

An unknown keyword argument is Python's own `TypeError`.

## Trust boundary and keeping the secret

- The signing secret belongs to a trusted server process: never a browser, a mobile or desktop app, a CLI you distribute, or anything else on a user's device. Anyone holding it can sign any claims for your application.
- Read it from the environment or a secret manager; never commit it. This package never logs, prints or `repr()`s it, a credential or your claims, and its errors never repeat them.
- Credentials are short-lived and opaque: sign per request or per connection attempt, never cache or backdate, and scope each to the narrowest channels and segments the user needs.
- The dependency runs server to client only: the client package never depends on this one, and its package check asserts that it carries no signing facility.

## Further documentation

- Server-side usage guide: <https://useceleris.com/docs/sdks/python/server>
- API reference: <https://useceleris.com/docs/api-reference/python-server>
- More walkthroughs: [EXAMPLES.md](https://github.com/useceleris/sdk-py-server/blob/main/EXAMPLES.md)

## Development

The code of this repository gives `app_id` to each client that it makes. The released `useceleris-client` does not have that option, so link the local client checkout until the client release. Clone `sdk-py-client` beside this repository, then:

```sh
uv sync --frozen
uv pip install -e ../sdk-py-client
CELERIS_CLIENT_SOURCE=../sdk-py-client uv run --no-sync nox
```

`uv sync --frozen` creates `.venv` with the package and its development tools at the versions in `uv.lock`. `uv pip install -e ../sdk-py-client` replaces the released client in `.venv` with the checkout. Use `uv run --no-sync` for each command, because a sync (`uv run` without `--no-sync`, or `uv sync`) puts the released client back in `.venv`. The nox command runs the whole check: lint, `mypy --strict`, the unit suites on every supported Python (which also type-check every Python snippet in this README and in EXAMPLES.md), and the package check (build, install the wheel, verify its contents and dependencies, and sign every shared vector with it). `CELERIS_CLIENT_SOURCE=../sdk-py-client uv run --no-sync nox -s live` runs the acceptance suites against a real Celeris stack, reading `CELERIS_WS_URL`, `CELERIS_APP_ID`, `CELERIS_CLIENT_ID`, `CELERIS_SIGNING_SECRET`, `CELERIS_WEBHOOK_SECRET` and `CELERIS_WEBHOOK_PORT` from a gitignored `.env` or the environment. The HTTP publish test sends to the `http` or `https` form of `CELERIS_WS_URL`. `CELERIS_WEBHOOK_SECRET` is the signing secret of a webhook endpoint of the app. `CELERIS_WEBHOOK_PORT` is the local port of that endpoint. The app needs a webhook endpoint with the URL `http://host.docker.internal:{port}/celeris-webhooks` and the `message` event. `celeris-sdk-specs/docs/dev-stack.md` shows how to make one on the local dev stack. The webhook test listens on that port, publishes one message and verifies the delivery.

`pyproject.toml` and `uv.lock` name the released `useceleris-client` from PyPI, so a client release precedes the server release that requires it. `CELERIS_CLIENT_SOURCE` makes nox install the client from its checkout in each session. Without the link, the check fails where the code gives `app_id` to a client. `make release` runs the check, builds, and uploads to PyPI from a clean git tree; `make release-test` rehearses on TestPyPI, and `make smoke` installs the published version in a fresh environment. Both release targets check against the client on PyPI, even when `CELERIS_CLIENT_SOURCE` is set.

Give a runtime dependency a range (`uv add "httpx>=0.28,<1"`) and pin a development tool exactly (`uv add --group dev "coverage==7.10.0"`). Read [CONVENTIONS.md](https://github.com/useceleris/sdk-py-server/blob/main/CONVENTIONS.md) before contributing, and [SECURITY.md](https://github.com/useceleris/sdk-py-server/blob/main/SECURITY.md) before reporting a vulnerability.

## License

[Apache 2.0](https://github.com/useceleris/sdk-py-server/blob/main/LICENSE).
