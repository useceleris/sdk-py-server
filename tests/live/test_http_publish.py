import asyncio

import pytest

from tests.live.helpers import (
    all_permission_claims,
    app_id,
    client_id,
    connected_channel,
    http_base_url,
    next_message,
    signing_secret,
    unique_channel_reference,
)
from useceleris_server import HttpPublishError, create_publisher

pytestmark = pytest.mark.live


async def test_delivers_an_http_publish_message_to_a_subscribed_client() -> None:
    reference = unique_channel_reference("http")
    receiver = await connected_channel(reference, all_permission_claims(reference))

    try:
        receiver.segment("chat").subscribe()
        # A subscription has no readiness signal, so give the join time.
        await asyncio.sleep(1.5)

        delivery = asyncio.create_task(
            next_message(
                receiver.segment("chat"), lambda message: True, "the HTTP publish"
            )
        )
        message_id = f"{reference}_http"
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
            payload="hello over HTTP-서버",
            message_id=message_id,
            reference="http-publisher",
        )
        message = await delivery

        assert result.message_id == message_id
        assert message.metadata.message_id == message_id
        assert message.metadata.token_reference == "http-publisher"
        assert message.payload == "hello over HTTP-서버".encode()
    finally:
        await receiver.close()


# end function test_delivers_an_http_publish_message_to_a_subscribed_client


def test_refuses_an_app_id_that_is_not_the_app_of_the_api_key() -> None:
    publisher = create_publisher(
        app_id="app_00000000000000000000000000000000",
        client_id=client_id(),
        signing_secret=signing_secret(),
        base_url=http_base_url(),
    )

    with pytest.raises(HttpPublishError) as caught:
        publisher.http_publish(
            channel=unique_channel_reference("http-app"),
            segment="chat",
            payload="refused",
        )

    assert caught.value.status == 403
    assert caught.value.server_message == "API key is not for this app id"


# end function test_refuses_an_app_id_that_is_not_the_app_of_the_api_key
