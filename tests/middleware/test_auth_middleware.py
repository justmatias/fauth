import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.responses import AuthStateBody, ErrorBody, StatusBody, UserBody

from .conftest import CountingUserLoader, DummyUser


def test_middleware_returns_401_when_token_is_missing(client: TestClient) -> None:
    response = client.get("/protected")
    assert response.status_code == 401
    assert ErrorBody.model_validate(response.json()).detail == "Not authenticated"


def test_middleware_returns_401_when_token_is_malformed(client: TestClient) -> None:
    response = client.get(
        "/protected", headers={"Authorization": "Bearer not-a-valid-jwt"}
    )
    assert response.status_code == 401
    assert (
        ErrorBody.model_validate(response.json()).detail
        == "Invalid token: Failure when decoding token"
    )


def test_middleware_returns_401_when_token_is_expired(
    client: TestClient, expired_token: str
) -> None:
    response = client.get(
        "/protected", headers={"Authorization": f"Bearer {expired_token}"}
    )
    assert response.status_code == 401
    assert ErrorBody.model_validate(response.json()).detail == "Token expired"


@pytest.mark.usefixtures("_populate_user")
def test_middleware_populates_state_when_token_is_valid(
    client: TestClient, user: DummyUser, user_token: str
) -> None:
    response = client.get(
        "/protected", headers={"Authorization": f"Bearer {user_token}"}
    )
    assert response.status_code == 200
    assert UserBody.model_validate(response.json()).id == user.id_


def test_middleware_returns_401_when_user_is_unknown(
    client: TestClient, user_token: str
) -> None:
    # user_loader is empty — token is valid but user does not exist
    response = client.get(
        "/protected", headers={"Authorization": f"Bearer {user_token}"}
    )
    assert response.status_code == 401
    assert ErrorBody.model_validate(response.json()).detail == "User does not exist"


def test_auto_error_off_passes_request_when_token_is_missing(
    app_auto_error_off: FastAPI,
) -> None:
    client = TestClient(app_auto_error_off)
    response = client.get("/maybe-protected")
    assert response.status_code == 200
    assert AuthStateBody.model_validate(response.json()) == AuthStateBody(
        authenticated=False, has_token=False
    )


@pytest.mark.usefixtures("_populate_user")
def test_auto_error_off_populates_state_when_token_valid(
    app_auto_error_off: FastAPI, user_token: str
) -> None:
    client = TestClient(app_auto_error_off)
    response = client.get(
        "/maybe-protected", headers={"Authorization": f"Bearer {user_token}"}
    )
    assert response.status_code == 200
    assert AuthStateBody.model_validate(response.json()) == AuthStateBody(
        authenticated=True, has_token=True
    )


def test_raw_token_stored_on_state_even_when_decode_fails(
    app_auto_error_off: FastAPI,
) -> None:
    client = TestClient(app_auto_error_off)
    response = client.get(
        "/maybe-protected", headers={"Authorization": "Bearer not-a-valid-jwt"}
    )
    assert response.status_code == 200
    assert AuthStateBody.model_validate(response.json()) == AuthStateBody(
        authenticated=False, has_token=True
    )


def test_middleware_skips_enforcement_when_path_is_excluded(
    app_with_excludes: FastAPI,
) -> None:
    client = TestClient(app_with_excludes)
    response = client.get("/health")
    assert response.status_code == 200
    assert StatusBody.model_validate(response.json()).status == "ok"


def test_middleware_returns_401_when_path_is_not_excluded(
    app_with_excludes: FastAPI,
) -> None:
    client = TestClient(app_with_excludes)
    response = client.get("/protected")
    assert response.status_code == 401


@pytest.mark.usefixtures("_populate_user")
def test_require_user_reads_from_state_when_middleware_set(
    app_with_require_user: FastAPI, user: DummyUser, user_token: str
) -> None:
    client = TestClient(app_with_require_user)
    response = client.get("/me", headers={"Authorization": f"Bearer {user_token}"})
    assert response.status_code == 200
    assert UserBody.model_validate(response.json()).id == user.id_


@pytest.mark.regression
@pytest.mark.usefixtures("_populate_user")
def test_middleware_returns_401_when_token_is_not_access(
    client: TestClient, non_access_token: str
) -> None:
    response = client.get(
        "/protected", headers={"Authorization": f"Bearer {non_access_token}"}
    )
    assert response.status_code == 401
    assert ErrorBody.model_validate(response.json()).detail.startswith(
        "Invalid token: Expected access got"
    )


@pytest.mark.regression
@pytest.mark.usefixtures("_populate_user")
def test_auto_error_off_leaves_user_unset_when_token_is_not_access(
    app_auto_error_off: FastAPI, non_access_token: str
) -> None:
    client = TestClient(app_auto_error_off)
    response = client.get(
        "/maybe-protected", headers={"Authorization": f"Bearer {non_access_token}"}
    )
    assert response.status_code == 200
    assert not AuthStateBody.model_validate(response.json()).authenticated


@pytest.mark.regression
@pytest.mark.usefixtures("_populate_user")
def test_auto_error_off_protected_route_returns_401_when_token_is_not_access(
    app_auto_error_off: FastAPI, non_access_token: str
) -> None:
    client = TestClient(app_auto_error_off)
    response = client.get(
        "/me", headers={"Authorization": f"Bearer {non_access_token}"}
    )
    assert response.status_code == 401


@pytest.mark.usefixtures("_populate_user")
def test_auto_error_off_protected_route_returns_200_when_token_is_access(
    app_auto_error_off: FastAPI, user: DummyUser, user_token: str
) -> None:
    client = TestClient(app_auto_error_off)
    response = client.get("/me", headers={"Authorization": f"Bearer {user_token}"})
    assert response.status_code == 200
    assert UserBody.model_validate(response.json()).id == user.id_


@pytest.mark.regression
def test_protected_route_returns_401_when_token_type_is_missing(
    client: TestClient, token_without_type: str
) -> None:
    response = client.get(
        "/protected", headers={"Authorization": f"Bearer {token_without_type}"}
    )
    assert response.status_code == 401
    assert (
        ErrorBody.model_validate(response.json()).detail
        == "Invalid token: Malformed token payload"
    )


@pytest.mark.regression
@pytest.mark.usefixtures("_populate_user")
def test_user_is_loaded_once_when_dependencies_follow_the_middleware(
    app_with_dependencies: FastAPI,
    user_loader: CountingUserLoader,
    user_token: str,
) -> None:
    client = TestClient(app_with_dependencies)

    response = client.get("/me", headers={"Authorization": f"Bearer {user_token}"})

    assert response.status_code == 200
    assert user_loader.calls == 1


@pytest.mark.regression
def test_unknown_user_is_loaded_once_when_auto_error_is_off(
    app_with_dependencies: FastAPI,
    user_loader: CountingUserLoader,
    user_token: str,
) -> None:
    client = TestClient(app_with_dependencies)

    response = client.get("/me", headers={"Authorization": f"Bearer {user_token}"})

    assert response.status_code == 401
    assert ErrorBody.model_validate(response.json()).detail == "User does not exist"
    assert user_loader.calls == 1


@pytest.mark.usefixtures("_populate_user")
def test_require_user_returns_401_when_another_provider_authenticated(
    app_with_second_provider: FastAPI, user_token: str
) -> None:
    client = TestClient(app_with_second_provider)

    response = client.get("/other", headers={"Authorization": f"Bearer {user_token}"})

    assert response.status_code == 401
    assert ErrorBody.model_validate(response.json()).detail == "User does not exist"
