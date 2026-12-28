from collections.abc import Callable
from typing import Any

import jwt as pyjwt
import pytest

from fauth.core import AuthConfig
from fauth.crypto import (
    create_access_token,
    create_email_verification_token,
    create_password_reset_token,
    create_refresh_token,
)


@pytest.fixture
def config() -> AuthConfig:
    return AuthConfig(
        secret_key="test-jwt-secret",
        algorithm="HS256",
        access_token_expire_minutes=5,
        refresh_token_expire_minutes=10,
    )


@pytest.fixture(
    params=[
        {"token_type": None},
        {"token_type": "unknown"},
        {"sub": None},
        {"exp": None},
        {"iat": None},
        {"jti": None},
        {"scopes": "read"},
    ],
    ids=lambda overrides: "-".join(f"{k}={v}" for k, v in overrides.items()),
)
def malformed_token(request: pytest.FixtureRequest, config: AuthConfig) -> str:
    """Correctly signed token with a claim removed (None) or set to a bad value."""
    claims: dict[str, Any] = {
        "sub": "user-1",
        "exp": 4102444800,
        "iat": 0,
        "jti": "token-id",
        "scopes": [],
        "token_type": "access",
        **request.param,
    }
    present_claims = {
        name: value for name, value in claims.items() if value is not None
    }
    return pyjwt.encode(present_claims, config.secret_key, algorithm=config.algorithm)


@pytest.fixture(params=["access", "refresh", "password_reset", "email_verification"])
def expected_type(request: pytest.FixtureRequest) -> str:
    token_type: str = request.param
    return token_type


@pytest.fixture
def invalid_type(expected_type: str) -> str:
    return "refresh" if expected_type == "access" else "access"


@pytest.fixture
def create_token_function(expected_type: str) -> Callable[..., str]:
    return {
        "access": create_access_token,
        "refresh": create_refresh_token,
        "password_reset": create_password_reset_token,
        "email_verification": create_email_verification_token,
    }[expected_type]


@pytest.fixture(params=["sub", "exp", "iat", "jti", "token_type", "scopes"])
def reserved_claim(request: pytest.FixtureRequest) -> str:
    claim: str = request.param
    return claim
