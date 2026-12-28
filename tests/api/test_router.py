import pytest
from fastapi.testclient import TestClient

from tests.responses import ErrorBody, MessageBody


def test_secure_router_returns_401_when_token_is_missing(client: TestClient) -> None:
    response = client.get("/secure")
    assert response.status_code == 401
    assert ErrorBody.model_validate(response.json()).detail == "Not authenticated"


@pytest.mark.usefixtures("_populate_dummy_user")
def test_secure_router_returns_200_when_user_is_active(
    client: TestClient,
    user_access_token: str,
) -> None:
    response = client.get(
        "/secure", headers={"Authorization": f"Bearer {user_access_token}"}
    )
    assert response.status_code == 200
    assert MessageBody.model_validate(response.json()).msg == "secret"


@pytest.mark.usefixtures("_populate_inactive_dummy_user")
def test_secure_router_returns_400_when_user_is_inactive(
    client: TestClient,
    inactive_user_access_token: str,
) -> None:
    response = client.get(
        "/secure", headers={"Authorization": f"Bearer {inactive_user_access_token}"}
    )
    assert response.status_code == 400
    assert ErrorBody.model_validate(response.json()).detail == "Inactive user"


@pytest.mark.regression
@pytest.mark.usefixtures("_populate_dummy_user")
def test_secure_router_returns_401_when_token_is_not_access(
    client: TestClient, non_access_token: str
) -> None:
    response = client.get(
        "/secure", headers={"Authorization": f"Bearer {non_access_token}"}
    )
    assert response.status_code == 401
    assert ErrorBody.model_validate(response.json()).detail.startswith(
        "Invalid token: Expected access got"
    )
