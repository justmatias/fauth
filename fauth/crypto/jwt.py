import datetime
import uuid
from typing import Any

import jwt as pyjwt
from pydantic import ValidationError

from fauth.core import AuthConfig, InvalidTokenError, TokenExpiredError, TokenPayload

# Claims FAuth sets itself. ``extra`` may not override them.
RESERVED_CLAIMS = frozenset({"sub", "exp", "iat", "jti", "token_type", "scopes"})


def create_token(  # pylint: disable=too-many-arguments, too-many-positional-arguments
    sub: str,
    token_type: str,
    expire_minutes: int,
    config: AuthConfig,
    scopes: list[str] | None = None,
    extra: dict[str, Any] | None = None,
) -> str:
    if reserved := RESERVED_CLAIMS.intersection(extra or {}):
        raise ValueError(
            f"extra cannot set reserved claims: {', '.join(sorted(reserved))}"
        )

    now = datetime.datetime.now(datetime.UTC)
    exp = now + datetime.timedelta(minutes=expire_minutes)

    payload = {
        "sub": sub,
        "exp": int(exp.timestamp()),
        "iat": int(now.timestamp()),
        "jti": str(uuid.uuid4()),
        "token_type": token_type,
        "scopes": scopes or [],
        **(extra or {}),
    }

    return pyjwt.encode(payload, config.secret_key, algorithm=config.algorithm)


def create_access_token(
    *,
    sub: str,
    auth_config: AuthConfig,
    scopes: list[str] | None = None,
    extra: dict[str, Any] | None = None,
) -> str:
    return create_token(
        sub=sub,
        token_type="access",
        expire_minutes=auth_config.access_token_expire_minutes,
        config=auth_config,
        scopes=scopes,
        extra=extra,
    )


def create_refresh_token(
    *,
    sub: str,
    auth_config: AuthConfig,
    scopes: list[str] | None = None,
    extra: dict[str, Any] | None = None,
) -> str:
    return create_token(
        sub=sub,
        token_type="refresh",
        expire_minutes=auth_config.refresh_token_expire_minutes,
        config=auth_config,
        scopes=scopes,
        extra=extra,
    )


def create_password_reset_token(
    *,
    sub: str,
    auth_config: AuthConfig,
    scopes: list[str] | None = None,
    extra: dict[str, Any] | None = None,
) -> str:
    return create_token(
        sub=sub,
        token_type="password_reset",
        expire_minutes=auth_config.password_reset_token_expire_minutes,
        config=auth_config,
        scopes=scopes,
        extra=extra,
    )


def create_email_verification_token(
    *,
    sub: str,
    auth_config: AuthConfig,
    scopes: list[str] | None = None,
    extra: dict[str, Any] | None = None,
) -> str:
    return create_token(
        sub=sub,
        token_type="email_verification",
        expire_minutes=auth_config.email_verification_token_expire_minutes,
        config=auth_config,
        scopes=scopes,
        extra=extra,
    )


def decode_claims(
    token: str,
    *,
    auth_config: AuthConfig,
    token_payload_schema: type[TokenPayload] = TokenPayload,
    expected_type: str | None = None,
) -> tuple[TokenPayload, dict[str, Any]]:
    """Like ``decode_token``, but also returns the claims exactly as signed."""
    try:
        claims = pyjwt.decode(
            token,
            auth_config.secret_key,
            algorithms=[auth_config.algorithm],
        )
        payload = token_payload_schema(**claims)
        if expected_type and payload.token_type != expected_type:
            raise InvalidTokenError(
                f"Expected {expected_type} got {payload.token_type}"
            )
        return payload, claims
    except pyjwt.ExpiredSignatureError as e:
        raise TokenExpiredError("Token has expired") from e
    except pyjwt.InvalidTokenError as e:
        raise InvalidTokenError("Failure when decoding token") from e
    except ValidationError as e:
        raise InvalidTokenError("Malformed token payload") from e


def decode_token(
    token: str,
    *,
    auth_config: AuthConfig,
    token_payload_schema: type[TokenPayload] = TokenPayload,
    expected_type: str | None = None,
) -> TokenPayload:
    payload, _ = decode_claims(
        token,
        auth_config=auth_config,
        token_payload_schema=token_payload_schema,
        expected_type=expected_type,
    )
    return payload
