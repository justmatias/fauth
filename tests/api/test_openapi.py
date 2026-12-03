from fastapi import FastAPI
from fastapi.security import OAuth2PasswordBearer

from fauth.providers import AuthProvider


def test_openapi_lists_security_scheme_when_router_is_secure(app: FastAPI) -> None:
    openapi_schema = app.openapi()
    assert "components" in openapi_schema
    assert "securitySchemes" in openapi_schema["components"]
    assert "OAuth2PasswordBearer" in openapi_schema["components"]["securitySchemes"]

    assert "/secure" in openapi_schema["paths"]
    assert "get" in openapi_schema["paths"]["/secure"]
    assert "security" in openapi_schema["paths"]["/secure"]["get"]
    assert {"OAuth2PasswordBearer": []} in openapi_schema["paths"]["/secure"]["get"][
        "security"
    ]


def test_get_security_scheme_returns_oauth2_bearer_when_transport_is_default(
    provider: AuthProvider,
) -> None:
    scheme = provider.get_security_scheme()
    assert isinstance(scheme, OAuth2PasswordBearer)
