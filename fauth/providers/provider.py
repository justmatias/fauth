import enum
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, Generic, TypeVar

from fastapi import Depends, HTTPException, Request, status
from fastapi.security.base import SecurityBase

from fauth.core import (
    AuthConfig,
    InvalidTokenError,
    TokenExpiredError,
    TokenPayload,
    TokenResponse,
)
from fauth.crypto import (
    create_access_token,
    create_refresh_token,
    verify_password,
)
from fauth.crypto.jwt import RESERVED_CLAIMS, decode_claims
from fauth.transports import BearerTransport, Transport
from fauth.utils import logger

from .field_names import FieldNames
from .protocols import IdentityLoader, UserLoader

T = TypeVar("T")


@dataclass(frozen=True)
class Authenticated(Generic[T]):
    """The user behind a request and the access token payload that named them."""

    user: T
    payload: TokenPayload


def _outcomes(request: Request) -> dict[Any, Any]:
    """Per-request authentication outcomes, keyed by the provider that made them."""
    if not hasattr(request.state, "fauth_outcomes"):
        request.state.fauth_outcomes = {}
    outcomes: dict[Any, Any] = request.state.fauth_outcomes
    return outcomes


class AuthProvider(Generic[T]):
    """
    Main authentication API. Creates tokens, checks user roles,
    and returns dependencies for routes.
    """

    def __init__(  # pylint: disable=too-many-positional-arguments, too-many-arguments
        self,
        config: AuthConfig,
        user_loader: UserLoader[T],
        identity_loader: IdentityLoader[T] | None = None,
        transport: Transport | None = None,
        token_payload_schema: type[TokenPayload] = TokenPayload,
        field_names: FieldNames | None = None,
    ):
        self.config = config
        self.user_loader = user_loader
        self.identity_loader = identity_loader
        self.token_payload_schema = token_payload_schema
        self.field_names = field_names or FieldNames()

        if not transport:
            transport = BearerTransport()
        self.transport = transport

    async def authenticate_request(self, request: Request) -> Authenticated[T]:
        """Authenticates the request's access token and loads its user.

        The outcome, success or ``HTTPException``, is remembered for the request,
        so ``AuthMiddleware`` and the dependencies share one user lookup.
        """
        outcomes = _outcomes(request)
        if self not in outcomes:
            try:
                outcomes[self] = await self._authenticate_token(request)
            except HTTPException as e:
                outcomes[self] = e

        outcome: Authenticated[T] | HTTPException = outcomes[self]
        if isinstance(outcome, HTTPException):
            raise outcome
        return outcome

    async def _authenticate_token(self, request: Request) -> Authenticated[T]:
        token = await self.transport(request)
        if not token:
            await logger.error("Authentication failed", reason="Missing token")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated",
            )

        payload = await self.verify_token(token, expected_type="access")

        await logger.debug(
            "Token decoded", sub=payload.sub, token_type=payload.token_type
        )

        user = await self.user_loader(payload)
        if not user:
            await logger.warning(
                "Authentication failed", reason="User not found", sub=payload.sub
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User does not exist",
            )

        await logger.debug("User authenticated", sub=payload.sub)
        return Authenticated(user=user, payload=payload)

    async def require_user(self, request: Request) -> T:
        """Utility to get the currently authenticated user."""
        authenticated = await self.authenticate_request(request)
        return authenticated.user

    async def require_active_user(self, request: Request) -> T:
        """Utility to get the currently authenticated active user."""
        user = await self.require_user(request)
        active = getattr(user, self.field_names.active_status, True)
        if not active:
            await logger.warning("Authorization failed", reason="Inactive user")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Inactive user",
            )
        return user

    def require_roles(self, required_roles: list[str | enum.Enum]) -> Callable:
        """Dependency demanding the current user has all specified roles."""

        async def role_checker(
            user: Annotated[T, Depends(self.require_active_user)],
        ) -> T:
            raw = getattr(user, self.field_names.roles, [])
            if isinstance(raw, (str, enum.Enum)):
                roles = [raw]
            else:
                roles = list(raw)

            required_roles_set = set(required_roles)
            for role in required_roles_set:
                if role not in roles:
                    await logger.error(
                        "Authorization failed",
                        reason="Missing role",
                        required_role=role,
                    )
                    raise HTTPException(status_code=403, detail=f"Missing role: {role}")
            return user

        return role_checker

    def require_permissions(self, permissions: list[str]) -> Callable:
        """Dependency demanding the current user has all specified permissions."""

        async def permission_checker(
            user: Annotated[T, Depends(self.require_active_user)],
        ) -> T:
            user_permissions = getattr(user, self.field_names.permissions, [])
            # A lone string would otherwise be searched by substring.
            if isinstance(user_permissions, (str, enum.Enum)):
                user_permissions = [user_permissions]
            required_permissions = set(permissions)
            for permission in required_permissions:
                if permission not in user_permissions:
                    await logger.error(
                        "Authorization failed",
                        reason="Missing permission",
                        required_permission=permission,
                    )
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=f"Insufficient permissions: requires {permission} permission",
                    )
            return user

        return permission_checker

    async def authenticate(self, identifier: str, password: str) -> T:
        """
        Authenticates a user by their identifier and password.
        Returns the user if valid and active, otherwise raises HTTPException.
        """
        if not self.identity_loader:
            raise RuntimeError("IdentityLoader must be provided to use authenticate()")

        user = await self.identity_loader(identifier)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials",
            )

        hashed = getattr(user, self.field_names.password, None)
        if not hashed or not verify_password(password, hashed):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials",
            )

        active = getattr(user, self.field_names.active_status, True)
        if not active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Inactive user",
            )

        return user

    async def login(
        self,
        sub: str,
        scopes: list[str] | None = None,
        extra: dict[str, Any] | None = None,
    ) -> TokenResponse:
        """Generates access and refresh tokens, bypassing actual pw check (done elsewhere)."""
        await logger.info("Login token issued", sub=sub)
        access_token = create_access_token(
            sub=sub,
            auth_config=self.config,
            scopes=scopes,
            extra=extra,
        )
        refresh_token = create_refresh_token(
            sub=sub,
            auth_config=self.config,
            scopes=scopes,
            extra=extra,
        )
        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type=self.config.token_type,
        )

    async def get_token_payload(self, request: Request) -> TokenPayload:
        """Dependency returning the current access token's payload."""
        outcome = _outcomes(request).get(self)
        if isinstance(outcome, Authenticated):
            return outcome.payload

        token = await self.transport(request)
        if not token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated",
            )
        return await self.verify_token(token, expected_type="access")

    async def verify_token(
        self, token: str, expected_type: str | None = None
    ) -> TokenPayload:
        """Validates a JWT and handles converting potential exceptions into HTTPExceptions."""
        payload, _ = await self._verify_claims(token, expected_type)
        return payload

    async def _verify_claims(
        self, token: str, expected_type: str | None
    ) -> tuple[TokenPayload, dict[str, Any]]:
        try:
            return decode_claims(
                token,
                auth_config=self.config,
                token_payload_schema=self.token_payload_schema,
                expected_type=expected_type,
            )
        except TokenExpiredError as e:
            await logger.warning("Token validation failed", reason="Token expired")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token expired",
            ) from e
        except InvalidTokenError as e:
            await logger.warning("Token validation failed", reason=e.message)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=e.message,
            ) from e

    async def refresh(self, refresh_token: str) -> TokenResponse:
        """Validates a refresh token and generates new access and refresh tokens.

        The new tokens keep the scopes and extra claims of the refresh token.
        """
        await logger.info("Refreshing user token...")
        payload, claims = await self._verify_claims(
            refresh_token, expected_type="refresh"
        )

        user = await self.user_loader(payload)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User does not exist",
            )

        active = getattr(user, self.field_names.active_status, True)
        if not active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Inactive user",
            )

        extra = {
            name: value for name, value in claims.items() if name not in RESERVED_CLAIMS
        }
        token_response = await self.login(
            sub=payload.sub, scopes=payload.scopes, extra=extra
        )
        await logger.info("Token refreshed", sub=payload.sub)
        return token_response

    def get_security_scheme(self) -> SecurityBase:
        """Returns the security scheme for FastAPI OpenAPI documentation."""
        return self.transport.get_security_scheme()
