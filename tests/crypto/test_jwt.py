import datetime
from collections.abc import Callable

import pytest
import time_machine

from fauth.core import AuthConfig, InvalidTokenError, TokenExpiredError
from fauth.crypto import decode_token


def test_create_token_returns_valid_jwt_when_only_sub_is_given(
    create_token_function: Callable[..., str], expected_type: str, config: AuthConfig
) -> None:
    token = create_token_function(sub="user-1", auth_config=config)
    payload = decode_token(token, auth_config=config)

    assert payload.sub == "user-1"
    assert payload.token_type == expected_type
    assert isinstance(payload.scopes, list)


def test_create_token_includes_scopes_when_scopes_are_given(
    create_token_function: Callable[..., str], config: AuthConfig
) -> None:
    token = create_token_function(
        sub="user-1", auth_config=config, scopes=["read", "write"]
    )
    payload = decode_token(token, auth_config=config)

    assert payload.scopes == ["read", "write"]


def test_create_token_includes_extra_claims_when_extra_is_given(
    create_token_function: Callable[..., str], config: AuthConfig
) -> None:
    token = create_token_function(
        sub="user-1", auth_config=config, extra={"tenant_id": "acme"}
    )
    payload = decode_token(token, auth_config=config)

    assert payload.tenant_id == "acme"  # type: ignore[attr-defined]


def test_decode_token_raises_token_expired_when_token_is_expired(
    create_token_function: Callable[..., str], config: AuthConfig
) -> None:
    token = create_token_function(sub="user-1", auth_config=config)

    with (
        time_machine.travel(datetime.datetime(2100, 1, 1, tzinfo=datetime.UTC)),
        pytest.raises(TokenExpiredError),
    ):
        decode_token(token, auth_config=config)


def test_decode_token_raises_invalid_token_when_token_is_not_a_jwt(
    config: AuthConfig,
) -> None:
    with pytest.raises(InvalidTokenError):
        decode_token("not.a.valid.jwt", auth_config=config)


def test_decode_token_raises_invalid_token_when_secret_is_wrong(
    create_token_function: Callable[..., str], config: AuthConfig
) -> None:
    token = create_token_function(sub="user-1", auth_config=config)

    wrong_config = AuthConfig(secret_key="wrong-secret", algorithm="HS256")

    with pytest.raises(InvalidTokenError):
        decode_token(token, auth_config=wrong_config)


def test_decode_token_returns_payload_when_expected_type_matches(
    create_token_function: Callable[..., str], expected_type: str, config: AuthConfig
) -> None:
    token = create_token_function(sub="user-1", auth_config=config)

    payload = decode_token(token, auth_config=config, expected_type=expected_type)
    assert payload.token_type == expected_type


def test_decode_token_raises_invalid_token_when_expected_type_differs(
    create_token_function: Callable[..., str],
    expected_type: str,
    invalid_type: str,
    config: AuthConfig,
) -> None:
    token = create_token_function(sub="user-1", auth_config=config)

    with pytest.raises(
        InvalidTokenError, match=f"Expected {invalid_type} got {expected_type}"
    ):
        decode_token(token, auth_config=config, expected_type=invalid_type)


@pytest.mark.regression
def test_decode_token_raises_invalid_token_when_claims_are_malformed(
    config: AuthConfig, malformed_token: str
) -> None:
    with pytest.raises(InvalidTokenError, match="Malformed token payload"):
        decode_token(malformed_token, auth_config=config)


@pytest.mark.regression
def test_create_token_raises_value_error_when_extra_overrides_a_reserved_claim(
    create_token_function: Callable[..., str],
    reserved_claim: str,
    config: AuthConfig,
) -> None:
    with pytest.raises(ValueError, match=reserved_claim):
        create_token_function(
            sub="user-1", auth_config=config, extra={reserved_claim: "refresh"}
        )
