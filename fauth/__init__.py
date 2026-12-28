# pylint: disable=duplicate-code
from importlib.metadata import version

from .api import SecureAPIRouter
from .core import (
    AuthConfig,
    FAuthError,
    InvalidTokenError,
    TokenExpiredError,
    TokenPayload,
    TokenResponse,
)
from .crypto import (
    create_access_token,
    create_email_verification_token,
    create_password_reset_token,
    create_refresh_token,
    create_token,
    decode_token,
    hash_password,
    verify_password,
)
from .middleware import AuthMiddleware
from .providers import Authenticated, AuthProvider, FieldNames, UserLoader
from .transports import BearerTransport, Transport

__version__ = version("fauth")

__all__ = [
    "AuthConfig",
    "AuthMiddleware",
    "AuthProvider",
    "Authenticated",
    "BearerTransport",
    "FAuthError",
    "FieldNames",
    "InvalidTokenError",
    "SecureAPIRouter",
    "TokenExpiredError",
    "TokenPayload",
    "TokenResponse",
    "Transport",
    "UserLoader",
    "create_access_token",
    "create_email_verification_token",
    "create_password_reset_token",
    "create_refresh_token",
    "create_token",
    "decode_token",
    "hash_password",
    "verify_password",
]
