# pylint: disable=duplicate-code
import datetime
from collections.abc import Callable
from typing import Annotated, Any
from uuid import UUID, uuid4

import pytest
import time_machine
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from fauth.core import AuthConfig, TokenPayload
from fauth.crypto import create_access_token, hash_password
from fauth.middleware import AuthMiddleware
from fauth.providers import AuthProvider
from tests.conftest import FakeUserLoader


class DummyUser(BaseModel):
    id_: UUID = Field(default_factory=uuid4)
    hashed_password: str = Field(default=hash_password("secret_password"))
    is_active: bool = Field(default=True)


class CountingUserLoader(FakeUserLoader[DummyUser]):
    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    async def __call__(self, token_payload: TokenPayload) -> DummyUser | None:
        self.calls += 1
        return await super().__call__(token_payload)


@pytest.fixture
def user() -> DummyUser:
    return DummyUser()


@pytest.fixture
def user_loader() -> CountingUserLoader:
    return CountingUserLoader()


@pytest.fixture
def provider(
    auth_config: AuthConfig,
    user_loader: FakeUserLoader[DummyUser],
) -> AuthProvider[DummyUser]:
    return AuthProvider(config=auth_config, user_loader=user_loader)


@pytest.fixture
def app(provider: AuthProvider[DummyUser]) -> FastAPI:
    _app = FastAPI()
    _app.add_middleware(
        AuthMiddleware,
        auth_provider=provider,
    )

    @_app.get("/protected")
    async def protected(request: Request) -> dict[str, Any]:
        return {"id": str(request.state.user.id_)}

    return _app


@pytest.fixture
def app_auto_error_off(
    provider: AuthProvider[DummyUser],
) -> FastAPI:
    _app = FastAPI()
    _app.add_middleware(
        AuthMiddleware,
        auth_provider=provider,
        auto_error=False,
    )

    @_app.get("/maybe-protected")
    async def maybe_protected(request: Request) -> dict[str, Any]:
        user = getattr(request.state, "user", None)
        token = getattr(request.state, "token", None)
        return {"authenticated": user is not None, "has_token": token is not None}

    @_app.get("/me")
    async def me(
        current_user: Annotated[DummyUser, Depends(provider.require_active_user)],
    ) -> dict[str, Any]:
        return {"id": str(current_user.id_)}

    return _app


@pytest.fixture
def app_with_excludes(provider: AuthProvider[DummyUser]) -> FastAPI:
    _app = FastAPI()
    _app.add_middleware(
        AuthMiddleware,
        auth_provider=provider,
        exclude_paths=["/health"],
    )

    @_app.get("/health")
    async def health() -> dict[str, Any]:
        return {"status": "ok"}

    return _app


@pytest.fixture
def app_with_require_user(
    provider: AuthProvider[DummyUser],
) -> FastAPI:
    _app = FastAPI()
    _app.add_middleware(
        AuthMiddleware,
        auth_provider=provider,
    )

    @_app.get("/me")
    async def me(
        current_user: Annotated[DummyUser, Depends(provider.require_user)],
    ) -> dict[str, Any]:
        return {"id": str(current_user.id_)}

    return _app


@pytest.fixture
def app_with_dependencies(provider: AuthProvider[DummyUser]) -> FastAPI:
    _app = FastAPI()
    _app.add_middleware(AuthMiddleware, auth_provider=provider, auto_error=False)

    @_app.get("/me")
    async def me(
        current_user: Annotated[DummyUser, Depends(provider.require_user)],
        payload: Annotated[TokenPayload, Depends(provider.get_token_payload)],
    ) -> dict[str, Any]:
        return {"id": str(current_user.id_), "sub": payload.sub}

    return _app


@pytest.fixture
def app_with_second_provider(
    auth_config: AuthConfig, provider: AuthProvider[DummyUser]
) -> FastAPI:
    other_provider = AuthProvider(
        config=auth_config, user_loader=FakeUserLoader[DummyUser]()
    )
    _app = FastAPI()
    _app.add_middleware(AuthMiddleware, auth_provider=provider)

    @_app.get("/other")
    async def other(
        current_user: Annotated[DummyUser, Depends(other_provider.require_user)],
    ) -> dict[str, Any]:
        return {"id": str(current_user.id_)}

    return _app


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


@pytest.fixture
def user_token(auth_config: AuthConfig, user: DummyUser) -> str:
    return create_access_token(sub=str(user.id_), auth_config=auth_config)


@pytest.fixture
def expired_token(auth_config: AuthConfig) -> str:
    with time_machine.travel(datetime.datetime(2000, 1, 1, tzinfo=datetime.UTC)):
        return create_access_token(sub="any-user", auth_config=auth_config)


@pytest.fixture
def _populate_user(user_loader: FakeUserLoader[DummyUser], user: DummyUser) -> None:
    user_loader.add_user(str(user.id_), user)


@pytest.fixture
def non_access_token(
    create_non_access_token: Callable[..., str],
    auth_config: AuthConfig,
    user: DummyUser,
) -> str:
    return create_non_access_token(sub=str(user.id_), auth_config=auth_config)
