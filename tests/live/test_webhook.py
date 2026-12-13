import asyncio
import base64
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from tests.live.helpers import (
    app_id,
    client_id,
    http_base_url,
    signing_secret,
    unique_channel_reference,
    webhook_port,
    webhook_secret,
)
from useceleris_server import WebhookVerificationError, create_publisher, verify_webhook

pytestmark = pytest.mark.live

Delivery = tuple[bytes, str]


def find_message_event(
    deliveries: list[Delivery], message_id: str
) -> tuple[bytes, str, dict[str, Any]] | None:
    for body, signature_header in list(deliveries):
        for event in json.loads(body)["events"]:
            if event["type"] == "message" and event["data"]["event_id"] == message_id:
                return body, signature_header, event

    return None


# end function find_message_event


async def test_receives_a_signed_message_delivery_for_an_http_publish() -> None:
    deliveries: list[Delivery] = []

    class Receiver(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            deliveries.append((body, self.headers.get("Celeris-Signature", "")))
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

        # end method do_POST

        def log_message(self, format: str, *arguments: Any) -> None:
            pass

        # end method log_message

    # end class Receiver

    server = ThreadingHTTPServer(("0.0.0.0", webhook_port()), Receiver)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    try:
        reference = unique_channel_reference("webhook")
        message_id = f"{reference}_webhook"
        payload = "héllo wörld ✓".encode()
        publisher = create_publisher(
            app_id=app_id(),
            client_id=client_id(),
            signing_secret=signing_secret(),
            base_url=http_base_url(),
        )
        result = await asyncio.to_thread(
            publisher.http_publish,
            channel=reference,
            segment="chat",
            payload=payload,
            message_id=message_id,
            reference="sdk-live-webhook",
        )

        assert result.message_id == message_id

        deadline = time.monotonic() + 15
        found = find_message_event(deliveries, message_id)

        while found is None and time.monotonic() < deadline:
            await asyncio.sleep(0.1)
            found = find_message_event(deliveries, message_id)

        assert found is not None, (
            f"No message delivery arrived in 15 s ({len(deliveries)} requests)."
        )

        body, signature_header, event = found

        verify_webhook(
            signature_header=signature_header, body=body, secret=webhook_secret()
        )

        with pytest.raises(WebhookVerificationError) as caught:
            verify_webhook(
                signature_header=signature_header,
                body=body[:-1] + bytes([body[-1] ^ 1]),
                secret=webhook_secret(),
            )

        assert caught.value.reason == "SignatureMismatch"
        assert event["data"]["channel"] == reference
        assert event["data"]["segment"] == "chat"
        assert event["data"]["token_reference"] == "sdk-live-webhook"
        assert base64.b64decode(event["data"]["payload_base64"]) == payload
    finally:
        server.shutdown()
        server.server_close()


# end function test_receives_a_signed_message_delivery_for_an_http_publish
