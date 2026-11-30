from typing import Any, NamedTuple


class SigningVector(NamedTuple):
    name: str
    client_id: str
    signing_secret: str
    timestamp: int
    claims: dict[str, Any]
    payload_json: str
    digest_hex: str
    payload: str
    signature: str


# end class SigningVector


# The reference SDK's fixed synthetic vectors, generated independently with
# Python's json, base64, hmac and hashlib.sha256. Only the claims are spelled
# the Python way (segment_id, lookback_ms, allow_echo); every expected value
# is copied unchanged.
SIGNING_VECTORS = [
    SigningVector(
        name="scoped",
        client_id="synthetic-client",
        signing_secret="synthetic-secret",
        timestamp=123456789,
        claims={
            "channels": {"kind": "restricted", "references": ["room-1"]},
            "permissions": {
                "kind": "restricted",
                "segments": [{"segment_id": "messages", "read": True, "write": False}],
            },
        },
        payload_json=(
            '{"timestamp":123456789,"channel_references":["room-1"],'
            '"token_permission":[{"segment_id":"messages","read":true,"write":false}],'
            '"replay":false,"allow_echo":false}'
        ),
        digest_hex="ea6315e95b511dae602d89c5254f929a7f82ab089e5beadb037251403eb24972",
        payload=(
            "eyJ0aW1lc3RhbXAiOjEyMzQ1Njc4OSwiY2hhbm5lbF9yZWZlcmVuY2VzIjpbInJvb20t"
            "MSJdLCJ0b2tlbl9wZXJtaXNzaW9uIjpbeyJzZWdtZW50X2lkIjoibWVzc2FnZXMiLCJy"
            "ZWFkIjp0cnVlLCJ3cml0ZSI6ZmFsc2V9XSwicmVwbGF5IjpmYWxzZSwiYWxsb3dfZWNo"
            "byI6ZmFsc2V9"
        ),
        signature=(
            "c3ludGhldGljLWNsaWVudDplYTYzMTVlOTViNTExZGFlNjAyZDg5YzUyNTRmOTI5YTdm"
            "ODJhYjA4OWU1YmVhZGIwMzcyNTE0MDNlYjI0OTcy"
        ),
    ),
    SigningVector(
        name="all",
        client_id="synthetic-client",
        signing_secret="synthetic-secret",
        timestamp=123456789,
        claims={
            "channels": {"kind": "all"},
            "permissions": {"kind": "all", "read": True, "write": True},
            "replay": True,
            "allow_echo": True,
        },
        payload_json=(
            '{"timestamp":123456789,"channel_references":null,'
            '"token_permission":{"read":true,"write":true},"replay":true,'
            '"allow_echo":true}'
        ),
        digest_hex="b331d68df6ca8ba989ce6ad17668bda1f9a9a1346c323c0e4289f164d324b155",
        payload=(
            "eyJ0aW1lc3RhbXAiOjEyMzQ1Njc4OSwiY2hhbm5lbF9yZWZlcmVuY2VzIjpudWxsLCJ0"
            "b2tlbl9wZXJtaXNzaW9uIjp7InJlYWQiOnRydWUsIndyaXRlIjp0cnVlfSwicmVwbGF5"
            "Ijp0cnVlLCJhbGxvd19lY2hvIjp0cnVlfQ=="
        ),
        signature=(
            "c3ludGhldGljLWNsaWVudDpiMzMxZDY4ZGY2Y2E4YmE5ODljZTZhZDE3NjY4YmRhMWY5"
            "YTlhMTM0NmMzMjNjMGU0Mjg5ZjE2NGQzMjRiMTU1"
        ),
    ),
    SigningVector(
        name="deny-all",
        client_id="synthetic-client",
        signing_secret="synthetic-secret",
        timestamp=123456789,
        claims={
            "channels": {"kind": "restricted", "references": ["room-1"]},
            "permissions": {"kind": "restricted", "segments": []},
        },
        payload_json=(
            '{"timestamp":123456789,"channel_references":["room-1"],'
            '"token_permission":[],"replay":false,"allow_echo":false}'
        ),
        digest_hex="4c28e3f5b01cc7a674c77e94a65629320c2e1b663799180e1b72b5f37ad224d0",
        payload=(
            "eyJ0aW1lc3RhbXAiOjEyMzQ1Njc4OSwiY2hhbm5lbF9yZWZlcmVuY2VzIjpbInJvb20t"
            "MSJdLCJ0b2tlbl9wZXJtaXNzaW9uIjpbXSwicmVwbGF5IjpmYWxzZSwiYWxsb3dfZWNo"
            "byI6ZmFsc2V9"
        ),
        signature=(
            "c3ludGhldGljLWNsaWVudDo0YzI4ZTNmNWIwMWNjN2E2NzRjNzdlOTRhNjU2MjkzMjBj"
            "MmUxYjY2Mzc5OTE4MGUxYjcyYjVmMzdhZDIyNGQw"
        ),
    ),
    SigningVector(
        name="unicode-zero",
        client_id="client-雪",
        signing_secret="secret-雪",
        timestamp=123456789,
        claims={
            "channels": {"kind": "all"},
            "permissions": {
                "kind": "restricted",
                "segments": [{"segment_id": "雪", "read": False, "write": True}],
            },
            "reference": "身分",
            "replay": {"lookback_ms": 0},
        },
        payload_json=(
            '{"timestamp":123456789,"reference":"身分","channel_references":null,'
            '"token_permission":[{"segment_id":"雪","read":false,"write":true}],'
            '"replay":0,"allow_echo":false}'
        ),
        digest_hex="20ff9453cc6af6e4373fee67bc0cd8019dc3f29b3df484fb5e997b3048734f75",
        payload=(
            "eyJ0aW1lc3RhbXAiOjEyMzQ1Njc4OSwicmVmZXJlbmNlIjoi6Lqr5YiGIiwiY2hhbm5l"
            "bF9yZWZlcmVuY2VzIjpudWxsLCJ0b2tlbl9wZXJtaXNzaW9uIjpbeyJzZWdtZW50X2lk"
            "Ijoi6ZuqIiwicmVhZCI6ZmFsc2UsIndyaXRlIjp0cnVlfV0sInJlcGxheSI6MCwiYWxs"
            "b3dfZWNobyI6ZmFsc2V9"
        ),
        signature=(
            "Y2xpZW50LembqjoyMGZmOTQ1M2NjNmFmNmU0MzczZmVlNjdiYzBjZDgwMTlkYzNmMjli"
            "M2RmNDg0ZmI1ZTk5N2IzMDQ4NzM0Zjc1"
        ),
    ),
    SigningVector(
        name="replay-max",
        client_id="synthetic-client",
        signing_secret="synthetic-secret",
        timestamp=123456789,
        claims={
            "channels": {"kind": "all"},
            "permissions": {"kind": "all", "read": False, "write": False},
            "replay": {"lookback_ms": 4294967295},
        },
        payload_json=(
            '{"timestamp":123456789,"channel_references":null,'
            '"token_permission":{"read":false,"write":false},"replay":4294967295,'
            '"allow_echo":false}'
        ),
        digest_hex="b68fa9050eb3486bf3177d6efe4ac08aa9135259d5dac3f6c10b5fe99111ece7",
        payload=(
            "eyJ0aW1lc3RhbXAiOjEyMzQ1Njc4OSwiY2hhbm5lbF9yZWZlcmVuY2VzIjpudWxsLCJ0"
            "b2tlbl9wZXJtaXNzaW9uIjp7InJlYWQiOmZhbHNlLCJ3cml0ZSI6ZmFsc2V9LCJyZXBs"
            "YXkiOjQyOTQ5NjcyOTUsImFsbG93X2VjaG8iOmZhbHNlfQ=="
        ),
        signature=(
            "c3ludGhldGljLWNsaWVudDpiNjhmYTkwNTBlYjM0ODZiZjMxNzdkNmVmZTRhYzA4YWE5"
            "MTM1MjU5ZDVkYWMzZjZjMTBiNWZlOTkxMTFlY2U3"
        ),
    ),
    # Characters JSON escapes, and ones JSON.stringify leaves raw (DEL, NEL,
    # the line and paragraph separators, the byte order mark, an astral
    # character). Generated with the reference SDK's own signer.
    SigningVector(
        name="escapes",
        client_id="synthetic-client",
        signing_secret="synthetic-secret",
        timestamp=123456789,
        claims={
            "channels": {"kind": "all"},
            "permissions": {
                "kind": "restricted",
                "segments": [
                    {"segment_id": "s:</script>\x08\x0c", "read": True, "write": False}
                ],
            },
            "reference": 'u"\\/\t\x00\x1f\x7f\x85\u2028\u2029\ufeff\U0001f600',
        },
        payload_json=(
            '{"timestamp":123456789,"reference":"u\\"\\\\/\\t\\u0000\\u001f\x7f\x85\u2028\u2029'
            '\ufeff\U0001f600","channel_references":null,"token_permission":[{"segment_'
            'id":"s:</script>\\b\\f","read":true,"write":false}],"replay":f'
            'alse,"allow_echo":false}'
        ),
        digest_hex="035149968ea1cd393cbc341448754df8037ddbb3063bafe8f712c209ade6056c",
        payload=(
            "eyJ0aW1lc3RhbXAiOjEyMzQ1Njc4OSwicmVmZXJlbmNlIjoidVwiXFwvXHRcdTAwMDBc"
            "dTAwMWZ/woXigKjigKnvu7/wn5iAIiwiY2hhbm5lbF9yZWZlcmVuY2VzIjpudWxsLCJ0"
            "b2tlbl9wZXJtaXNzaW9uIjpbeyJzZWdtZW50X2lkIjoiczo8L3NjcmlwdD5cYlxmIiwi"
            "cmVhZCI6dHJ1ZSwid3JpdGUiOmZhbHNlfV0sInJlcGxheSI6ZmFsc2UsImFsbG93X2Vj"
            "aG8iOmZhbHNlfQ=="
        ),
        signature=(
            "c3ludGhldGljLWNsaWVudDowMzUxNDk5NjhlYTFjZDM5M2NiYzM0MTQ0ODc1NGRmODAz"
            "N2RkYmIzMDYzYmFmZThmNzEyYzIwOWFkZTYwNTZj"
        ),
    ),
]
