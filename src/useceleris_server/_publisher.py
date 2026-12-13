import contextlib
import hashlib
import hmac
import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from http.client import HTTPMessage
from typing import IO, Annotated, TypeAlias
from urllib.parse import SplitResult, quote, urlsplit

from pydantic import AfterValidator, Field, PlainValidator, TypeAdapter
from pydantic_core import PydanticCustomError
from typing_extensions import TypedDict
from useceleris_client import CelerisError, ConfigurationError

from useceleris_server._claims import (
    ChannelReference,
    Identifier,
    SignerOptions,
    check_well_formed,
)
from useceleris_server._constants import (
    DEFAULT_BASE_URL,
    MAXIMUM_PUBLISH_HEADER_LENGTH,
)
from useceleris_server._parse_error import validate_input
from useceleris_server._signer import now_ms, read_clock_timestamp

_APP_ID = re.compile("[A-Za-z0-9_]+")

_VISIBLE_ASCII = re.compile("[!-~]+")

_DIGITS = re.compile("[0-9]+")


def _check_app_id(value: str) -> str:
    if not value:
        raise PydanticCustomError("app_id", "Must not be empty")

    if _APP_ID.fullmatch(value) is None:
        raise PydanticCustomError(
            "app_id",
            "Must contain only ASCII letters, digits or underscores (_)",
        )

    return value


# end function _check_app_id


def _check_base_url(value: str) -> str:
    url: SplitResult | None

    try:
        url = urlsplit(value)
        # Reading the port parses it, so an invalid one fails here.
        url.port  # noqa: B018
    except ValueError:
        url = None

    if url is None or url.scheme not in ("http", "https") or not url.hostname:
        raise PydanticCustomError("base_url", "Must be an absolute http or https URL")

    # The path is appended to the base URL, so a query string or a fragment
    # would end up in the middle of the request URL.
    if (
        url.username is not None
        or url.password is not None
        or "?" in value
        or "#" in value
    ):
        raise PydanticCustomError(
            "base_url",
            "Must not contain a username, a password, a query string or a fragment",
        )

    return value


# end function _check_base_url


def _check_publish_header_value(value: str) -> str:
    if not value:
        raise PydanticCustomError("publish_header", "Must not be empty")

    if len(value) > MAXIMUM_PUBLISH_HEADER_LENGTH:
        raise PydanticCustomError(
            "publish_header",
            f"Must be at most {MAXIMUM_PUBLISH_HEADER_LENGTH} characters",
        )

    if _VISIBLE_ASCII.fullmatch(value) is None:
        raise PydanticCustomError(
            "publish_header", "Must contain only visible ASCII characters"
        )

    return value


# end function _check_publish_header_value


def _check_payload(value: object) -> str | bytes:
    if isinstance(value, str):
        return check_well_formed(value)

    if not isinstance(value, bytes):
        raise PydanticCustomError("payload", "Must be str or bytes")

    if not value:
        raise PydanticCustomError("payload", "Must not be empty")

    return value


# end function _check_payload


def _check_publish_segment(value: str) -> str:
    if any(0 <= ord(ch) <= 0x1F or 0x7F <= ord(ch) <= 0x9F for ch in value):
        raise PydanticCustomError("segment", "Must not contain control characters")

    return value


# end function _check_publish_segment


PublishSegment: TypeAlias = Annotated[
    Identifier, AfterValidator(_check_publish_segment)
]

PublishHeaderValue: TypeAlias = Annotated[
    str, AfterValidator(_check_publish_header_value)
]


class _PublisherOptions(SignerOptions):
    app_id: Annotated[str, AfterValidator(_check_app_id)]
    base_url: Annotated[str, AfterValidator(_check_base_url)]


# end class _PublisherOptions


class _HttpPublishRequest(TypedDict):
    channel: ChannelReference
    segment: PublishSegment
    payload: Annotated[str | bytes, PlainValidator(_check_payload)]
    message_id: PublishHeaderValue | None
    reference: PublishHeaderValue | None
    timeout: Annotated[float, Field(gt=0)] | None


# end class _HttpPublishRequest


class _RedirectRefusal(urllib.request.HTTPRedirectHandler):
    # The signed headers go only to the host of the base URL, so a 3xx answer
    # stays an HTTPError and becomes a refusal.
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> None:
        return None

    # end method redirect_request


# end class _RedirectRefusal


_OPENER = urllib.request.build_opener(_RedirectRefusal)

_PUBLISHER_OPTIONS = TypeAdapter(_PublisherOptions)

_HTTP_PUBLISH_REQUEST = TypeAdapter(_HttpPublishRequest)


@dataclass(frozen=True)
class HttpPublishResult:
    message_id: str
    # RFC 3339, as the server wrote it.
    timestamp: str


# end class HttpPublishResult


class HttpPublishError(CelerisError):
    """The server answered with a status other than 2xx. The server's text
    stays in server_message and out of the error message."""

    def __init__(
        self,
        *,
        status: int,
        server_message: str | None,
        retry_after_seconds: int | None,
    ) -> None:
        super().__init__("HttpPublish", "The server refused the HTTP publish.")
        self.status = status
        self.server_message = server_message
        self.retry_after_seconds = retry_after_seconds

    # end method __init__


# end class HttpPublishError


class Publisher:
    """Sends messages to a segment over HTTP. It holds the signing secret, so
    it belongs on a trusted server only."""

    def __init__(
        self,
        *,
        app_id: str,
        client_id: str,
        signing_secret: str,
        clock: Callable[[], int] | None = None,
        base_url: str = DEFAULT_BASE_URL,
    ) -> None:
        options = validate_input(
            _PUBLISHER_OPTIONS,
            {
                "app_id": app_id,
                "client_id": client_id,
                "signing_secret": signing_secret,
                "clock": clock,
                "base_url": base_url,
            },
            "publisher options",
        )
        self._app_id = options["app_id"]
        self._client_id = options["client_id"]
        self._signing_secret = options["signing_secret"]
        self._clock = now_ms if options["clock"] is None else options["clock"]
        self._base_url = options["base_url"].rstrip("/")

    # end method __init__

    def http_publish(
        self,
        *,
        channel: str,
        segment: str,
        payload: str | bytes,
        message_id: str | None = None,
        reference: str | None = None,
        timeout: float | None = None,
    ) -> HttpPublishResult:
        """Synchronous: signs with a fresh timestamp, sends one request and
        never retries. It does not follow a redirect: a 3xx answer is a
        refusal. timeout is in seconds; None waits without a limit."""
        request = validate_input(
            _HTTP_PUBLISH_REQUEST,
            {
                "channel": channel,
                "segment": segment,
                "payload": payload,
                "message_id": message_id,
                "reference": reference,
                "timeout": timeout,
            },
            "HTTP publish request",
        )

        # urllib.request has HTTPSHandler only when Python has the ssl module.
        if urlsplit(self._base_url).scheme == "https" and not hasattr(
            urllib.request, "HTTPSHandler"
        ):
            raise ConfigurationError(
                "HTTP publish to an https base URL requires the ssl module, "
                "which this Python does not provide."
            )

        timestamp = str(read_clock_timestamp(self._clock))
        body = (
            request["payload"].encode()
            if isinstance(request["payload"], str)
            else request["payload"]
        )
        body_sha256 = hashlib.sha256(body).hexdigest()
        # No value can hold a line feed, so the signed text has one reading.
        signed_text = "\n".join(
            [
                timestamp,
                request["channel"],
                request["segment"],
                request["message_id"] or "",
                request["reference"] or "",
                body_sha256,
            ]
        )
        signature = hmac.new(
            self._signing_secret.encode(), signed_text.encode(), hashlib.sha256
        ).hexdigest()
        headers = {
            # Without it, urllib adds a form Content-Type to the raw body.
            "Content-Type": "application/octet-stream",
            "X-Celeris-Client-Id": self._client_id,
            "X-Celeris-Timestamp": timestamp,
            "X-Celeris-Body-Sha256": body_sha256,
            "X-Celeris-Signature": signature,
        }

        if request["message_id"] is not None:
            headers["X-Celeris-Message-Id"] = request["message_id"]

        if request["reference"] is not None:
            headers["X-Celeris-Reference"] = request["reference"]

        url = (
            f"{self._base_url}/channel/{self._app_id}.{request['channel']}"
            f"/segments/{quote(request['segment'], safe='')}/server-messages"
        )

        try:
            with _OPENER.open(
                urllib.request.Request(url, data=body, headers=headers, method="POST"),
                timeout=request["timeout"],
            ) as response:
                answer = json.loads(response.read())
        except urllib.error.HTTPError as refused:
            refusal = _read_refusal(refused)
        else:
            return HttpPublishResult(
                message_id=answer["message_id"], timestamp=answer["timestamp"]
            )

        # Raised outside the handler, so the HTTPError, which holds the
        # server's answer, is not chained to it as context.
        raise refusal

    # end method http_publish


# end class Publisher


def create_publisher(
    *,
    app_id: str,
    client_id: str,
    signing_secret: str,
    clock: Callable[[], int] | None = None,
    base_url: str = DEFAULT_BASE_URL,
) -> Publisher:
    return Publisher(
        app_id=app_id,
        client_id=client_id,
        signing_secret=signing_secret,
        clock=clock,
        base_url=base_url,
    )


# end function create_publisher


# The server answers a refusal with JSON that has a message, and a refused
# message rate also with retry_after_seconds and a Retry-After header.
def _read_refusal(response: urllib.error.HTTPError) -> HttpPublishError:
    with response:
        body = response.read()

    answer: object = None

    with contextlib.suppress(ValueError):
        answer = json.loads(body)

    fields = answer if isinstance(answer, dict) else {}
    server_message = fields.get("message")
    retry_after = fields.get("retry_after_seconds")
    retry_after_header = response.headers.get("Retry-After")
    retry_after_seconds: int | None = None

    if isinstance(retry_after, int) and not isinstance(retry_after, bool):
        retry_after_seconds = retry_after
    elif retry_after_header is not None and _DIGITS.fullmatch(retry_after_header):
        retry_after_seconds = int(retry_after_header)

    return HttpPublishError(
        status=response.code,
        server_message=server_message if isinstance(server_message, str) else None,
        retry_after_seconds=retry_after_seconds,
    )


# end function _read_refusal
