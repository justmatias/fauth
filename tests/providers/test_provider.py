import pytest
from fastapi import HTTPException, status
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from fauth.core import AuthConfig
from fauth.crypto import decode_token, hash_password
from fauth.providers import AuthProvider, FieldNames
from tests.conftest import FakeIdentityLoader
from tests.responses import ErrorBody

from .conftest import (
    DummyUser,
    EnumRoleUser,
    FakeUserLoader,
    Role,
    StringPermissionsUser,
    StringRoleUser,
    TenantPayload,
)


def test_require_user_returns_401_when_token_is_expired(
    client: TestClient, expired_token: str
) -> None:
    response = client.get("/user", headers={"Authorization": f"Bearer {expired_token}"})
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert ErrorBody.model_validate(response.json()).detail == "Token expired"


def test_require_user_returns_401_when_token_is_invalid(client: TestClient) -> None:
    response = client.get("/user", headers={"Authorization": "Bearer not.a.real.jwt"})
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert (
        ErrorBody.model_validate(response.json()).detail
        == "Invalid token: Failure when decoding token"
    )


@pytest.mark.usefixtures("_populate_user")
def test_require_user_returns_200_when_token_is_valid(
    client: TestClient, user_token: str
) -> None:
    response = client.get("/user", headers={"Authorization": f"Bearer {user_token}"})
    assert response.status_code == status.HTTP_200_OK


def test_require_user_returns_401_when_user_is_unknown(
    client: TestClient, user_token: str
) -> None:
    response = client.get("/user", headers={"Authorization": f"Bearer {user_token}"})
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert ErrorBody.model_validate(response.json()).detail == "User does not exist"


def test_require_user_returns_401_when_token_is_missing(client: TestClient) -> None:
    response = client.get("/user")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert ErrorBody.model_validate(response.json()).detail == "Not authenticated"


@pytest.mark.usefixtures("_populate_inactive_user")
def test_require_active_user_returns_400_when_user_is_inactive(
    client: TestClient, inactive_user_token: str
) -> None:
    response = client.get(
        "/active-user",
        headers={"Authorization": f"Bearer {inactive_user_token}"},
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert ErrorBody.model_validate(response.json()).detail == "Inactive user"


@pytest.mark.usefixtures("_populate_user")
def test_require_roles_returns_200_when_user_has_role(
    client: TestClient, user_token: str
) -> None:
    response = client.get("/admin", headers={"Authorization": f"Bearer {user_token}"})
    assert response.status_code == status.HTTP_200_OK


@pytest.mark.usefixtures("_populate_user_with_singular_role")
@pytest.mark.regression
def test_require_roles_returns_200_when_user_has_single_role(
    client: TestClient, user_with_singular_role_token: str
) -> None:
    response = client.get(
        "/admin", headers={"Authorization": f"Bearer {user_with_singular_role_token}"}
    )
    assert response.status_code == status.HTTP_200_OK


@pytest.mark.asyncio
@pytest.mark.regression
async def test_require_roles_returns_user_when_custom_roles_field_holds_string(
    auth_config: AuthConfig,
    string_role_user: StringRoleUser,
) -> None:
    loader = FakeUserLoader[StringRoleUser]()
    provider = AuthProvider(
        config=auth_config, user_loader=loader, field_names=FieldNames(roles="role")
    )
    role_checker = provider.require_roles(["admin"])
    result = await role_checker(string_role_user)
    assert result.id_ == string_role_user.id_


@pytest.mark.asyncio
@pytest.mark.regression
async def test_require_roles_returns_user_when_custom_roles_field_holds_enum(
    auth_config: AuthConfig,
    enum_role_user: EnumRoleUser,
) -> None:
    loader = FakeUserLoader[EnumRoleUser]()
    provider = AuthProvider(
        config=auth_config, user_loader=loader, field_names=FieldNames(roles="role")
    )
    role_checker = provider.require_roles([Role.ADMIN])
    result = await role_checker(enum_role_user)
    assert result.id_ == enum_role_user.id_


@pytest.mark.usefixtures("_populate_no_roles_user")
def test_require_roles_returns_403_when_role_is_missing(
    client: TestClient, no_roles_user_token: str
) -> None:
    response = client.get(
        "/admin", headers={"Authorization": f"Bearer {no_roles_user_token}"}
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert "Missing role: admin" in ErrorBody.model_validate(response.json()).detail


@pytest.mark.usefixtures("_populate_user")
def test_require_permissions_returns_200_when_user_has_permission(
    client: TestClient, user_token: str
) -> None:
    response = client.get("/writer", headers={"Authorization": f"Bearer {user_token}"})
    assert response.status_code == status.HTTP_200_OK


@pytest.mark.usefixtures("_populate_no_perms_user")
def test_require_permissions_returns_403_when_permission_is_missing(
    client: TestClient, no_perms_user_token: str
) -> None:
    response = client.get(
        "/writer", headers={"Authorization": f"Bearer {no_perms_user_token}"}
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert (
        "requires write permission" in ErrorBody.model_validate(response.json()).detail
    )


@pytest.mark.asyncio
async def test_login_returns_token_response_when_sub_is_given(
    provider: AuthProvider,
) -> None:
    result = await provider.login(sub="user-1")

    assert result.access_token
    assert result.refresh_token
    assert result.token_type == "bearer"


@pytest.mark.asyncio
@pytest.mark.usefixtures("_populate_identity_user")
async def test_authenticate_returns_user_when_password_matches(
    provider: AuthProvider[DummyUser],
    user: DummyUser,
    password: str,
) -> None:
    authenticated_user = await provider.authenticate("alice", password)

    assert authenticated_user.id_ == user.id_
    assert authenticated_user.hashed_password == user.hashed_password


@pytest.mark.asyncio
@pytest.mark.usefixtures("_populate_identity_user")
async def test_authenticate_raises_401_when_password_is_wrong(
    provider: AuthProvider[DummyUser],
) -> None:
    with pytest.raises(HTTPException) as excinfo:
        await provider.authenticate("alice", "wrong_password")

    assert excinfo.value.status_code == status.HTTP_401_UNAUTHORIZED
    assert excinfo.value.detail == "Invalid credentials"


@pytest.mark.asyncio
async def test_authenticate_raises_401_when_user_is_unknown(
    provider: AuthProvider[DummyUser],
) -> None:
    with pytest.raises(HTTPException) as excinfo:
        await provider.authenticate("unknown", "password")

    assert excinfo.value.status_code == status.HTTP_401_UNAUTHORIZED
    assert excinfo.value.detail == "Invalid credentials"


@pytest.mark.asyncio
@pytest.mark.usefixtures("_populate_identity_inactive_user")
async def test_authenticate_raises_401_when_user_is_inactive(
    provider: AuthProvider[DummyUser],
    password: str,
) -> None:
    with pytest.raises(HTTPException) as excinfo:
        await provider.authenticate("alice", password)

    assert excinfo.value.status_code == status.HTTP_401_UNAUTHORIZED
    assert excinfo.value.detail == "Inactive user"


@pytest.mark.asyncio
async def test_authenticate_returns_user_when_password_field_is_custom(
    auth_config: AuthConfig,
) -> None:
    class CustomUser(BaseModel):
        id: str
        pw: str = Field(default=hash_password("secret_password"))

    identity_loader = FakeIdentityLoader[CustomUser]()
    user_loader = FakeUserLoader[CustomUser]()

    provider = AuthProvider(
        config=auth_config,
        user_loader=user_loader,
        identity_loader=identity_loader,
        field_names=FieldNames(password="pw"),
    )

    identity_loader.add_user("alice", CustomUser(id="user-1"))

    authenticated_user = await provider.authenticate("alice", "secret_password")
    assert authenticated_user.id == "user-1"


@pytest.mark.asyncio
async def test_authenticate_raises_runtime_error_when_identity_loader_is_missing(
    auth_config: AuthConfig, user_loader: FakeUserLoader[DummyUser]
) -> None:
    provider = AuthProvider(config=auth_config, user_loader=user_loader)
    with pytest.raises(RuntimeError, match="IdentityLoader must be provided"):
        await provider.authenticate("alice", "password")


@pytest.mark.asyncio
@pytest.mark.usefixtures("_populate_user")
async def test_refresh_returns_tokens_when_refresh_token_is_valid(
    provider: AuthProvider[DummyUser], refresh_token: str
) -> None:
    result = await provider.refresh(refresh_token)
    assert result.access_token
    assert result.refresh_token
    assert result.token_type == "bearer"


@pytest.mark.asyncio
async def test_refresh_raises_401_when_token_is_access(
    provider: AuthProvider[DummyUser], user_token: str
) -> None:
    # user_token is an access token, not a refresh token
    with pytest.raises(HTTPException) as excinfo:
        await provider.refresh(user_token)
    assert excinfo.value.status_code == status.HTTP_401_UNAUTHORIZED
    assert excinfo.value.detail == "Invalid token: Expected refresh got access"


@pytest.mark.asyncio
async def test_refresh_raises_401_when_user_is_unknown(
    provider: AuthProvider[DummyUser], refresh_token: str
) -> None:
    with pytest.raises(HTTPException) as excinfo:
        await provider.refresh(refresh_token)
    assert excinfo.value.status_code == status.HTTP_401_UNAUTHORIZED
    assert excinfo.value.detail == "User does not exist"


@pytest.mark.asyncio
@pytest.mark.usefixtures("_populate_inactive_user")
async def test_refresh_raises_401_when_user_is_inactive(
    provider: AuthProvider[DummyUser], inactive_user_refresh_token: str
) -> None:
    with pytest.raises(HTTPException) as excinfo:
        await provider.refresh(inactive_user_refresh_token)
    assert excinfo.value.status_code == status.HTTP_401_UNAUTHORIZED
    assert excinfo.value.detail == "Inactive user"


@pytest.mark.asyncio
async def test_refresh_raises_401_when_token_is_expired(
    provider: AuthProvider[DummyUser], expired_refresh_token: str
) -> None:
    with pytest.raises(HTTPException) as excinfo:
        await provider.refresh(expired_refresh_token)
    assert excinfo.value.status_code == status.HTTP_401_UNAUTHORIZED
    assert excinfo.value.detail == "Token expired"


@pytest.mark.asyncio
async def test_refresh_raises_401_when_token_is_invalid(
    provider: AuthProvider[DummyUser],
) -> None:
    with pytest.raises(HTTPException) as excinfo:
        await provider.refresh("invalid.token.str")
    assert excinfo.value.status_code == status.HTTP_401_UNAUTHORIZED
    assert excinfo.value.detail == "Invalid token: Failure when decoding token"


def test_get_token_payload_returns_payload_when_token_is_valid(
    client: TestClient, user_token: str
) -> None:
    response = client.get(
        "/token-payload", headers={"Authorization": f"Bearer {user_token}"}
    )
    assert response.status_code == status.HTTP_200_OK
    assert "sub" in response.json()


def test_get_token_payload_returns_401_when_token_is_missing(
    client: TestClient,
) -> None:
    response = client.get("/token-payload")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert ErrorBody.model_validate(response.json()).detail == "Not authenticated"


@pytest.mark.regression
@pytest.mark.usefixtures("_populate_user")
def test_protected_route_returns_401_when_token_is_not_access(
    client: TestClient, protected_path: str, non_access_token: str
) -> None:
    response = client.get(
        protected_path, headers={"Authorization": f"Bearer {non_access_token}"}
    )
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert ErrorBody.model_validate(response.json()).detail.startswith(
        "Invalid token: Expected access got"
    )


@pytest.mark.usefixtures("_populate_user")
def test_protected_route_returns_200_when_token_is_access(
    client: TestClient, protected_path: str, user_token: str
) -> None:
    response = client.get(
        protected_path, headers={"Authorization": f"Bearer {user_token}"}
    )
    assert response.status_code == status.HTTP_200_OK


@pytest.mark.asyncio
@pytest.mark.usefixtures("_populate_user")
async def test_refresh_raises_401_when_token_is_not_refresh(
    provider: AuthProvider[DummyUser],
    non_refresh_token: str,
) -> None:
    with pytest.raises(HTTPException) as excinfo:
        await provider.refresh(non_refresh_token)
    assert excinfo.value.status_code == status.HTTP_401_UNAUTHORIZED
    assert excinfo.value.detail.startswith("Invalid token: Expected refresh got")


@pytest.mark.regression
def test_protected_route_returns_401_when_token_type_is_missing(
    client: TestClient, token_without_type: str
) -> None:
    response = client.get(
        "/user", headers={"Authorization": f"Bearer {token_without_type}"}
    )
    assert response.status_code == 401
    assert (
        ErrorBody.model_validate(response.json()).detail
        == "Invalid token: Malformed token payload"
    )


@pytest.mark.asyncio
@pytest.mark.regression
async def test_require_permissions_raises_403_when_string_only_contains_permission(
    provider: AuthProvider[DummyUser], string_permissions_user: StringPermissionsUser
) -> None:
    permission_checker = provider.require_permissions(["read"])

    with pytest.raises(HTTPException) as excinfo:
        await permission_checker(string_permissions_user)

    assert excinfo.value.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.asyncio
async def test_require_permissions_returns_user_when_string_is_the_permission(
    provider: AuthProvider[DummyUser], string_permissions_user: StringPermissionsUser
) -> None:
    permission_checker = provider.require_permissions(["readwrite"])

    assert await permission_checker(string_permissions_user) is string_permissions_user


@pytest.mark.asyncio
@pytest.mark.regression
@pytest.mark.usefixtures("_populate_user")
async def test_refresh_keeps_claims_when_refresh_token_has_scopes_and_extra(
    provider: AuthProvider[DummyUser], auth_config: AuthConfig, user: DummyUser
) -> None:
    tokens = await provider.login(
        sub=str(user.id_), scopes=["read"], extra={"tenant_id": "acme"}
    )

    refreshed = await provider.refresh(tokens.refresh_token)

    for token in (refreshed.access_token, refreshed.refresh_token):
        payload = decode_token(token, auth_config=auth_config)
        assert payload.scopes == ["read"]
        assert payload.model_extra == {"tenant_id": "acme"}


@pytest.mark.asyncio
@pytest.mark.regression
@pytest.mark.usefixtures("_populate_user")
async def test_refresh_returns_valid_tokens_when_payload_schema_is_custom(
    tenant_provider: AuthProvider[DummyUser], user: DummyUser
) -> None:
    tokens = await tenant_provider.login(sub=str(user.id_), extra={"tenant_id": "acme"})

    refreshed = await tenant_provider.refresh(tokens.refresh_token)

    payload = await tenant_provider.verify_token(
        refreshed.access_token, expected_type="access"
    )
    assert isinstance(payload, TenantPayload)
    assert payload.tenant_id == "acme"
