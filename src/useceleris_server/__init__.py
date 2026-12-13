"""Celeris credential signing and HTTP publish for trusted servers."""

from useceleris_client import CredentialRequest, Credentials

from useceleris_server._claims import (
    AllChannels,
    AllSegments,
    ChannelScope,
    ReplayLookback,
    RestrictedChannels,
    RestrictedSegments,
    SegmentClaim,
    SegmentPermissions,
    SigningClaims,
)
from useceleris_server._credential_provider import (
    ClaimsCallback,
    SupportsSign,
    create_credential_provider,
)
from useceleris_server._publisher import (
    HttpPublishError,
    HttpPublishResult,
    Publisher,
    create_publisher,
)
from useceleris_server._signer import Signer, create_signer
from useceleris_server._webhook import WebhookVerificationError, verify_webhook

__all__ = [
    "AllChannels",
    "AllSegments",
    "ChannelScope",
    "ClaimsCallback",
    "CredentialRequest",
    "Credentials",
    "HttpPublishError",
    "HttpPublishResult",
    "Publisher",
    "ReplayLookback",
    "RestrictedChannels",
    "RestrictedSegments",
    "SegmentClaim",
    "SegmentPermissions",
    "Signer",
    "SigningClaims",
    "SupportsSign",
    "WebhookVerificationError",
    "create_credential_provider",
    "create_publisher",
    "create_signer",
    "verify_webhook",
]
