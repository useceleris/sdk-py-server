import pytest

from tests.webhook.helpers import BODY, HEADER, SECRET, TIMESTAMP, clock_at
from useceleris_server import WebhookVerificationError, verify_webhook


@pytest.mark.parametrize("offset", [-300, 0, 300])
def test_the_default_tolerance_accepts_300_seconds_each_way(offset: int) -> None:
    verify_webhook(
        signature_header=HEADER,
        body=BODY,
        secret=SECRET,
        clock=clock_at(TIMESTAMP + offset),
    )


# end function test_the_default_tolerance_accepts_300_seconds_each_way


@pytest.mark.parametrize("offset", [-301, 301])
def test_the_default_tolerance_refuses_301_seconds_each_way(offset: int) -> None:
    with pytest.raises(WebhookVerificationError) as caught:
        verify_webhook(
            signature_header=HEADER,
            body=BODY,
            secret=SECRET,
            clock=clock_at(TIMESTAMP + offset),
        )

    assert caught.value.reason == "TimestampOutsideTolerance"


# end function test_the_default_tolerance_refuses_301_seconds_each_way


def test_the_clock_is_read_as_whole_seconds() -> None:
    verify_webhook(
        signature_header=HEADER,
        body=BODY,
        secret=SECRET,
        tolerance_seconds=0,
        clock=lambda: TIMESTAMP * 1000 + 999,
    )


# end function test_the_clock_is_read_as_whole_seconds


@pytest.mark.parametrize(
    ("tolerance_seconds", "offset", "accepted"),
    [
        (10, 10, True),
        (10, -10, True),
        (10, 11, False),
        (10, -11, False),
        (1000, 1000, True),
        (0, 0, True),
        (0, 1, False),
        (0, -1, False),
    ],
)
def test_a_custom_tolerance_replaces_the_default(
    tolerance_seconds: int, offset: int, accepted: bool
) -> None:
    def verify() -> None:
        verify_webhook(
            signature_header=HEADER,
            body=BODY,
            secret=SECRET,
            tolerance_seconds=tolerance_seconds,
            clock=clock_at(TIMESTAMP + offset),
        )

    # end function verify

    if accepted:
        verify()
        return

    with pytest.raises(WebhookVerificationError) as caught:
        verify()

    assert caught.value.reason == "TimestampOutsideTolerance"


# end function test_a_custom_tolerance_replaces_the_default


def test_the_default_clock_is_the_current_time() -> None:
    with pytest.raises(WebhookVerificationError) as caught:
        verify_webhook(signature_header=HEADER, body=BODY, secret=SECRET)

    assert caught.value.reason == "TimestampOutsideTolerance"


# end function test_the_default_clock_is_the_current_time
