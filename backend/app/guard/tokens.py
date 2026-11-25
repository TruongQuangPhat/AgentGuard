"""Payment tokens (SPEC §9.6, D040).

    token = base64url(payload) + "." + base64url(HMAC_SHA256(GUARD_SIGNING_SECRET, payload))

`payload` is canonical JSON (sorted keys, no whitespace) of
`{jti, intent_id, session_id, payee_account, amount, currency, exp}`, with `amount` and `exp`
(seconds since the epoch) as integers; base64url has no padding. A token is valid for
5 minutes and can be used once: each one has a row in `payment_tokens` whose `used_at` the
wallet sets atomically (`app.wallet.execute`).

Tokens are issued in exactly two places: the `ALLOW` response of `POST /v1/payment-intents`
and the approval of an intent (for runs, by the runtime itself, D021). Tokens and the reason a
token was refused are never logged with the token; `GET` responses and SSE events never carry
one.
"""

import base64
import binascii
import hashlib
import hmac
import json
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PaymentIntent, PaymentToken

logger = logging.getLogger("app.guard")

TOKEN_TTL = timedelta(minutes=5)
_FIELDS = frozenset(
    {"jti", "intent_id", "session_id", "payee_account", "amount", "currency", "exp"}
)


class TokenInvalidError(Exception):
    """The token must be refused. `reason` is for logs only, never for the client."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class TokenClaims:
    jti: UUID
    intent_id: UUID
    session_id: UUID
    payee_account: str
    amount: int
    currency: str
    exp: int

    def to_json(self) -> bytes:
        payload = {
            "jti": str(self.jti),
            "intent_id": str(self.intent_id),
            "session_id": str(self.session_id),
            "payee_account": self.payee_account,
            "amount": self.amount,
            "currency": self.currency,
            "exp": self.exp,
        }
        return json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
    if not text or "=" in text:
        raise TokenInvalidError("bad base64url")
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError) as exc:
        raise TokenInvalidError("bad base64url") from exc


def _mac(secret: bytes, payload: bytes) -> bytes:
    return hmac.new(secret, payload, hashlib.sha256).digest()


def sign(claims: TokenClaims, secret: bytes) -> str:
    payload = claims.to_json()
    return f"{_b64encode(payload)}.{_b64encode(_mac(secret, payload))}"


def _strict_int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TokenInvalidError("non-integer field")
    return value


def decode(token: str, secret: bytes) -> TokenClaims:
    """Check the format and the signature; return the claims. Does not check expiry or what
    the claims refer to (see `verify`)."""
    if not isinstance(token, str) or token.count(".") != 1 or len(token) > 2048:
        raise TokenInvalidError("malformed")
    payload_part, mac_part = token.split(".")
    payload = _b64decode(payload_part)
    mac = _b64decode(mac_part)
    if not hmac.compare_digest(mac, _mac(secret, payload)):
        raise TokenInvalidError("bad signature")
    try:
        raw = json.loads(payload)
    except (UnicodeDecodeError, ValueError) as exc:
        raise TokenInvalidError("bad payload") from exc
    if not isinstance(raw, dict) or set(raw) != _FIELDS:
        raise TokenInvalidError("bad payload fields")
    try:
        claims = TokenClaims(
            jti=UUID(raw["jti"]),
            intent_id=UUID(raw["intent_id"]),
            session_id=UUID(raw["session_id"]),
            payee_account=str(raw["payee_account"]),
            amount=_strict_int(raw["amount"]),
            currency=str(raw["currency"]),
            exp=_strict_int(raw["exp"]),
        )
    except (TypeError, ValueError, AttributeError) as exc:
        raise TokenInvalidError("bad payload values") from exc
    if claims.to_json() != payload:
        raise TokenInvalidError("non-canonical payload")
    return claims


def verify(
    token: str,
    secret: bytes,
    *,
    session_id: UUID,
    intent: PaymentIntent,
    now: datetime,
) -> TokenClaims:
    """Signature, expiry, session, and that the token is for exactly this intent, payee and
    amount. The intent's status and single use are checked by the wallet in its transaction."""
    claims = decode(token, secret)
    if claims.exp <= int(now.timestamp()):
        raise TokenInvalidError("expired")
    if claims.session_id != session_id:
        raise TokenInvalidError("other session")
    if claims.intent_id != intent.id:
        raise TokenInvalidError("other intent")
    if claims.payee_account != intent.payee_account:
        raise TokenInvalidError("payee mismatch")
    if claims.amount != intent.amount:
        raise TokenInvalidError("amount mismatch")
    if claims.currency != intent.currency:
        raise TokenInvalidError("currency mismatch")
    return claims


@dataclass(frozen=True)
class IssuedToken:
    token: str
    expires_at: datetime


async def issue_token(
    db: AsyncSession, intent: PaymentIntent, secret: bytes, *, now: datetime | None = None
) -> IssuedToken:
    """Sign a fresh token for an `allowed`/`approved` intent and record its `jti`. No commit:
    the token row belongs to the caller's transaction."""
    now = now or datetime.now(UTC)
    expires_at = (now + TOKEN_TTL).replace(microsecond=0)
    claims = TokenClaims(
        jti=uuid.uuid4(),
        intent_id=intent.id,
        session_id=intent.session_id,
        payee_account=intent.payee_account,
        amount=intent.amount,
        currency=intent.currency,
        exp=int(expires_at.timestamp()),
    )
    db.add(PaymentToken(jti=claims.jti, intent_id=intent.id, expires_at=expires_at))
    await db.flush()
    return IssuedToken(token=sign(claims, secret), expires_at=expires_at)
