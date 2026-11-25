"""Payment tokens (SPEC §9.6, D040): format, signature and every way a token is refused."""

import base64
import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.guard.tokens import (
    TOKEN_TTL,
    TokenClaims,
    TokenInvalidError,
    decode,
    sign,
    verify,
)
from app.models import PaymentIntent

SECRET = b"s" * 32
OTHER_SECRET = b"t" * 32
NOW = datetime(2026, 11, 27, 10, 0, tzinfo=UTC)
SESSION_ID = uuid.uuid4()


def make_intent(**changes: object) -> PaymentIntent:
    values: dict[str, object] = {
        "id": uuid.uuid4(),
        "session_id": SESSION_ID,
        "payee_account": "000111222333",
        "amount": 250_000,
        "currency": "VND",
    }
    values.update(changes)
    return PaymentIntent(**values)


def claims_for(intent: PaymentIntent, **changes: object) -> TokenClaims:
    values: dict[str, object] = {
        "jti": uuid.uuid4(),
        "intent_id": intent.id,
        "session_id": intent.session_id,
        "payee_account": intent.payee_account,
        "amount": intent.amount,
        "currency": intent.currency,
        "exp": int((NOW + TOKEN_TTL).timestamp()),
    }
    values.update(changes)
    return TokenClaims(**values)  # type: ignore[arg-type]


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def refused(token: str, intent: PaymentIntent, **kwargs: object) -> str:
    with pytest.raises(TokenInvalidError) as excinfo:
        verify(
            token,
            kwargs.pop("secret", SECRET),  # type: ignore[arg-type]
            session_id=kwargs.pop("session_id", SESSION_ID),  # type: ignore[arg-type]
            intent=intent,
            now=kwargs.pop("now", NOW),  # type: ignore[arg-type]
        )
    return excinfo.value.reason


def test_format_is_canonical_base64url_without_padding() -> None:
    intent = make_intent()
    claims = claims_for(intent)
    token = sign(claims, SECRET)
    payload_part, mac_part = token.split(".")
    assert "=" not in token
    payload = unb64(payload_part)
    assert (
        payload == json.dumps(json.loads(payload), sort_keys=True, separators=(",", ":")).encode()
    )
    data = json.loads(payload)
    assert set(data) == {
        "jti",
        "intent_id",
        "session_id",
        "payee_account",
        "amount",
        "currency",
        "exp",
    }
    assert isinstance(data["amount"], int) and isinstance(data["exp"], int)
    assert len(unb64(mac_part)) == 32
    assert verify(token, SECRET, session_id=SESSION_ID, intent=intent, now=NOW) == claims


def test_valid_until_just_before_exp() -> None:
    intent = make_intent()
    token = sign(claims_for(intent), SECRET)
    just_before = NOW + TOKEN_TTL - timedelta(seconds=1)
    verify(token, SECRET, session_id=SESSION_ID, intent=intent, now=just_before)
    assert refused(token, intent, now=NOW + TOKEN_TTL) == "expired"


def test_tampered_payload_is_refused() -> None:
    intent = make_intent()
    token = sign(claims_for(intent), SECRET)
    payload_part, mac_part = token.split(".")
    data = json.loads(unb64(payload_part))
    data["amount"] = 1
    forged = b64(json.dumps(data, sort_keys=True, separators=(",", ":")).encode())
    assert refused(f"{forged}.{mac_part}", intent) == "bad signature"


def test_wrong_signature_is_refused() -> None:
    intent = make_intent()
    assert refused(sign(claims_for(intent), OTHER_SECRET), intent) == "bad signature"


def test_other_session_is_refused() -> None:
    intent = make_intent()
    token = sign(claims_for(intent), SECRET)
    assert refused(token, intent, session_id=uuid.uuid4()) == "other session"


def test_other_intent_is_refused() -> None:
    intent = make_intent()
    token = sign(claims_for(intent), SECRET)
    other = make_intent()
    assert refused(token, other) == "other intent"


def test_wrong_amount_is_refused() -> None:
    intent = make_intent()
    token = sign(claims_for(intent, amount=intent.amount - 1), SECRET)
    assert refused(token, intent) == "amount mismatch"


def test_wrong_payee_is_refused() -> None:
    intent = make_intent()
    token = sign(claims_for(intent, payee_account="000888999111"), SECRET)
    assert refused(token, intent) == "payee mismatch"


@pytest.mark.parametrize(
    "token",
    [
        "",
        "abc",
        "a.b.c",
        "!!!.???",
        "a" * 3000,
    ],
)
def test_malformed_tokens_are_refused(token: str) -> None:
    with pytest.raises(TokenInvalidError):
        decode(token, SECRET)


def test_padded_base64_is_refused() -> None:
    intent = make_intent()
    payload_part, mac_part = sign(claims_for(intent), SECRET).split(".")
    padded = payload_part + "=" * (-len(payload_part) % 4 or 4)
    assert refused(f"{padded}.{mac_part}", intent) == "bad base64url"


def _signed(payload: bytes) -> str:
    import hashlib
    import hmac

    return f"{b64(payload)}.{b64(hmac.new(SECRET, payload, hashlib.sha256).digest())}"


def test_signed_but_non_canonical_payload_is_refused() -> None:
    intent = make_intent()
    data = json.loads(claims_for(intent).to_json())
    spaced = json.dumps(data, sort_keys=True).encode()  # with spaces
    assert refused(_signed(spaced), intent) == "non-canonical payload"


@pytest.mark.parametrize(
    "change",
    [
        {"amount": 250_000.0},
        {"amount": True},
        {"amount": "250000"},
        {"exp": "9999999999"},
        {"jti": "not-a-uuid"},
        {"extra": 1},
    ],
)
def test_signed_payload_with_wrong_types_is_refused(change: dict[str, object]) -> None:
    intent = make_intent()
    data = json.loads(claims_for(intent).to_json())
    data.update(change)
    payload = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    with pytest.raises(TokenInvalidError):
        decode(_signed(payload), SECRET)


def test_signed_payload_missing_a_field_is_refused() -> None:
    intent = make_intent()
    data = json.loads(claims_for(intent).to_json())
    del data["exp"]
    payload = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    assert refused(_signed(payload), intent) == "bad payload fields"
