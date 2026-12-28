import datetime
import enum
from collections.abc import Callable
from typing import Annotated, Any
from uuid import UUID, uuid4

import pytest
import time_machine
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from fauth.core import AuthConfig, TokenPayload
from fauth.crypto import (
    create_access_token,
    create_email_verification_token,
    create_password_reset_token,
    create_refresh_token,
    hash_password,
)
from fauth.providers import AuthProvider
from tests.conftest import FakeIdentityLoader, FakeUserLoader


class Role(enum.Enum):
    ADMIN = "admin"
    USER = "user"


class StringRoleUser(BaseModel):
    id_: UUID = Field(default_factory=uuid4)
    is_active: bool = Field(default=True)
    role: str = "admin"


class EnumRoleUser(BaseModel):
    id_: UUID = Field(default_factory=uuid4)
    is_active: bool = Field(default=True)
    role: Role = Role.ADMIN


class CombinedRolesUser(BaseModel):
    id_: UUID = Field(default_factory=uuid4)
    is_active: bool = Field(default=True)
    roles: list[str] = Field(default_factory=lambda: ["user"])
    role: str = "admin"


class StringPermissionsUser(BaseModel):
    permissions: str = "readwrite"


class TenantPayload(TokenPayload):
    tenant_id: str


class DummyUser(BaseModel):
    id_: UUID = Field(default_factory=uuid4)
    hashed_password: str = Field(
        default_factory=lambda: hash_password("secret_password")
    )
    is_active: bool = Field(default=True)
    roles: list[str] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)


@pytest.fixture
def user() -> DummyUser:
    return DummyUser(roles=["admin"], permissions=["read", "write"])


@pytest.fixture
def inactive_user() -> DummyUser:
    return DummyUser(is_active=False)


@pytest.fixture
def string_role_user() -> StringRoleUser:
    return StringRoleUser()


@pytest.fixture
def enum_role_user() -> EnumRoleUser:
    return EnumRoleUser()


@pytest.fixture
def string_permissions_user() -> StringPermissionsUser:
    return StringPermissionsUser()


@pytest.fixture
def user_loader() -> FakeUserLoader[DummyUser]:
    return FakeUserLoader()


@pytest.fixture
def identity_loader() -> FakeIdentityLoader[DummyUser]:
    return FakeIdentityLoader()


@pytest.fixture
def provider(
    auth_config: AuthConfig,
    user_loader: FakeUserLoader[DummyUser],
    identity_loader: FakeIdentityLoader[DummyUser],
) -> AuthProvider[DummyUser]:
    return AuthProvider(
        config=auth_config,
        user_loader=user_loader,
        identity_loader=identity_loader,
    )


@pytest.fixture
def tenant_provider(
    auth_config: AuthConfig, user_loader: FakeUserLoader[DummyUser]
) -> AuthProvider[DummyUser]:
    return AuthProvider(
        config=auth_config,
        user_loader=user_loader,
        token_payload_schema=TenantPayload,
    )


@pytest.fixture
def fastapi_app(provider: AuthProvider[DummyUser]) -> FastAPI:
    app = FastAPI()

    @app.get("/user")
    def get_user(
        user: Annotated[DummyUser, Depends(provider.require_user)],
    ) -> dict[str, Any]:
        return {"id": str(user.id_)}

    @app.get("/admin")
    def get_admin(
        user: Annotated[DummyUser, Depends(provider.require_roles(["admin"]))],
    ) -> dict[str, Any]:
        return {"id": str(user.id_)}

    @app.get("/writer")
    def get_writer(
        user: Annotated[DummyUser, Depends(provider.require_permissions(["write"]))],
    ) -> dict[str, Any]:
        return {"id": str(user.id_)}

    @app.get("/active-user")
    def get_active_user(
        user: Annotated[DummyUser, Depends(provider.require_active_user)],
    ) -> dict[str, Any]:
        return {"id": str(user.id_)}

    @app.get("/token-payload")
    def get_token_payload(
        payload: Annotated[TokenPayload, Depends(provider.get_token_payload)],
    ) -> dict[str, Any]:
        return {"sub": payload.sub}

    return app


@pytest.fixture
def client(fastapi_app: FastAPI) -> TestClient:
    return TestClient(fastapi_app)


@pytest.fixture
def user_token(auth_config: AuthConfig, user: DummyUser) -> str:
    return create_access_token(sub=str(user.id_), auth_config=auth_config)


@pytest.fixture
def expired_token(auth_config: AuthConfig) -> str:
    with time_machine.travel(datetime.datetime(2000, 1, 1, tzinfo=datetime.UTC)):
        return create_access_token(sub="any-user", auth_config=auth_config)


@pytest.fixture
def inactive_user_token(auth_config: AuthConfig, inactive_user: DummyUser) -> str:
    return create_access_token(sub=str(inactive_user.id_), auth_config=auth_config)


@pytest.fixture
def refresh_token(auth_config: AuthConfig, user: DummyUser) -> str:
    return create_refresh_token(sub=str(user.id_), auth_config=auth_config)


@pytest.fixture
def expired_refresh_token(auth_config: AuthConfig) -> str:
    with time_machine.travel(datetime.datetime(2000, 1, 1, tzinfo=datetime.UTC)):
        return create_refresh_token(sub="any-user", auth_config=auth_config)


@pytest.fixture
def inactive_user_refresh_token(
    auth_config: AuthConfig, inactive_user: DummyUser
) -> str:
    return create_refresh_token(sub=str(inactive_user.id_), auth_config=auth_config)


@pytest.fixture
def _populate_user(user_loader: FakeUserLoader[DummyUser], user: DummyUser) -> None:
    user_loader.add_user(str(user.id_), user)


@pytest.fixture
def _populate_inactive_user(
    user_loader: FakeUserLoader[DummyUser], inactive_user: DummyUser
) -> None:
    user_loader.add_user(str(inactive_user.id_), inactive_user)


@pytest.fixture
def no_roles_user() -> DummyUser:
    return DummyUser(roles=[])


@pytest.fixture
def no_perms_user() -> DummyUser:
    return DummyUser(permissions=[])


@pytest.fixture
def _populate_no_roles_user(
    user_loader: FakeUserLoader[DummyUser], no_roles_user: DummyUser
) -> None:
    user_loader.add_user(str(no_roles_user.id_), no_roles_user)


@pytest.fixture
def no_roles_user_token(auth_config: AuthConfig, no_roles_user: DummyUser) -> str:
    return create_access_token(sub=str(no_roles_user.id_), auth_config=auth_config)


@pytest.fixture
def _populate_no_perms_user(
    user_loader: FakeUserLoader[DummyUser], no_perms_user: DummyUser
) -> None:
    user_loader.add_user(str(no_perms_user.id_), no_perms_user)


@pytest.fixture
def no_perms_user_token(auth_config: AuthConfig, no_perms_user: DummyUser) -> str:
    return create_access_token(sub=str(no_perms_user.id_), auth_config=auth_config)


@pytest.fixture
def _populate_identity_user(
    identity_loader: FakeIdentityLoader[DummyUser], user: DummyUser
) -> None:
    identity_loader.add_user("alice", user)


@pytest.fixture
def _populate_identity_inactive_user(
    identity_loader: FakeIdentityLoader[DummyUser], inactive_user: DummyUser
) -> None:
    identity_loader.add_user("alice", inactive_user)


@pytest.fixture
def user_with_singular_role() -> DummyUser:
    return DummyUser(roles=["admin"])


@pytest.fixture
def _populate_user_with_singular_role(
    user_loader: FakeUserLoader[DummyUser], user_with_singular_role: DummyUser
) -> None:
    user_loader.add_user(str(user_with_singular_role.id_), user_with_singular_role)


@pytest.fixture
def user_with_singular_role_token(
    auth_config: AuthConfig, user_with_singular_role: DummyUser
) -> str:
    return create_access_token(
        sub=str(user_with_singular_role.id_), auth_config=auth_config
    )


@pytest.fixture
def password() -> str:
    return "secret_password"


@pytest.fixture
def non_access_token(
    create_non_access_token: Callable[..., str],
    auth_config: AuthConfig,
    user: DummyUser,
) -> str:
    return create_non_access_token(sub=str(user.id_), auth_config=auth_config)


@pytest.fixture(
    params=["/user", "/active-user", "/admin", "/writer", "/token-payload"],
)
def protected_path(request: pytest.FixtureRequest) -> str:
    path: str = request.param
    return path


@pytest.fixture(
    params=[
        create_access_token,
        create_password_reset_token,
        create_email_verification_token,
    ],
    ids=["access", "password_reset", "email_verification"],
)
def non_refresh_token(
    request: pytest.FixtureRequest, auth_config: AuthConfig, user: DummyUser
) -> str:
    create_token_function: Callable[..., str] = request.param
    return create_token_function(sub=str(user.id_), auth_config=auth_config)
