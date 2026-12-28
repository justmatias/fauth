from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from fauth.providers import AuthProvider


class AuthMiddleware(BaseHTTPMiddleware):
    """
    ASGI middleware that authenticates each request with an ``AuthProvider``,
    then stores the loaded user in ``request.state.user`` and the decoded
    payload in ``request.state.token_payload``.

    When ``auto_error=True`` (default), any missing, expired, invalid, or
    non-access token produces a 401 JSON response before the route handler is reached.  Set
    ``auto_error=False`` to let unauthenticated requests pass through so that
    route-level dependencies can decide how to handle them.

    Use ``exclude_paths`` to bypass middleware enforcement for specific paths
    such as ``/login`` or ``/health``.
    """

    def __init__(
        self,
        app: ASGIApp,
        auth_provider: AuthProvider[Any],
        auto_error: bool = True,
        exclude_paths: list[str] | None = None,
    ):
        super().__init__(app)
        self.auth_provider = auth_provider
        self.auto_error = auto_error
        self.exclude_paths = set(exclude_paths or [])

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path in self.exclude_paths:
            return await call_next(request)

        request.state.token = await self.auth_provider.transport(request)
        # Anonymous requests are expected when auto_error is off: don't log them.
        if not request.state.token and not self.auto_error:
            return await call_next(request)

        try:
            authenticated = await self.auth_provider.authenticate_request(request)
        except HTTPException as e:
            if self.auto_error:
                return JSONResponse(
                    {"detail": e.detail}, status_code=e.status_code, headers=e.headers
                )
            return await call_next(request)

        request.state.user = authenticated.user
        request.state.token_payload = authenticated.payload
        return await call_next(request)
