from collections.abc import Callable
from typing import Generic, TypeVar

import jwt as pyjwt
import pytest

from fauth.core import AuthConfig, TokenPayload
from fauth.crypto import (
    create_email_verification_token,
    create_password_reset_token,
    create_refresh_token,
)

T = TypeVar("T")


class FakeUserLoader(Generic[T]):
    def __init__(self) -> None:
        self._users: dict[str, T] = {}

    def add_user(self, user_id: str, user: T) -> None:
        self._users[user_id] = user

    async def __call__(self, token_payload: TokenPayload) -> T | None:
        return self._users.get(token_payload.sub)


class FakeIdentityLoader(Generic[T]):
    def __init__(self) -> None:
        self._users: dict[str, T] = {}

    def add_user(self, user_id: str, user: T) -> None:
        self._users[user_id] = user

    async def __call__(self, identifier: str) -> T | None:
        return self._users.get(identifier)


@pytest.fixture
def auth_config() -> AuthConfig:
    return AuthConfig(
        secret_key="test-secret",
        algorithm="HS256",
        access_token_expire_minutes=5,
        refresh_token_expire_minutes=10,
    )


@pytest.fixture(
    params=[
        create_refresh_token,
        create_password_reset_token,
        create_email_verification_token,
    ],
    ids=["refresh", "password_reset", "email_verification"],
)
def create_non_access_token(request: pytest.FixtureRequest) -> Callable[..., str]:
    create_token_function: Callable[..., str] = request.param
    return create_token_function


@pytest.fixture
def token_without_type(auth_config: AuthConfig) -> str:
    claims = {"sub": "any-user", "exp": 4102444800, "iat": 0, "jti": "token-id"}
    return pyjwt.encode(claims, auth_config.secret_key, algorithm=auth_config.algorithm)
