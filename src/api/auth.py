"""Authentication: API key and JWT verification."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

from agent.core.settings import Settings, get_settings

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
bearer_scheme = HTTPBearer(auto_error=False)


async def verify_api_key(
    api_key: str | None = Security(api_key_header),
    settings: Settings = Depends(get_settings),
) -> str:
    if not settings.api_keys:
        return "dev-no-auth"
    if api_key and api_key in settings.api_keys:
        return api_key
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing API key",
    )


async def verify_bearer_or_api_key(
    api_key: str | None = Security(api_key_header),
    bearer: HTTPAuthorizationCredentials | None = Security(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> str:
    if not settings.api_keys and not settings.jwt_secret:
        return "dev-no-auth"

    if api_key and settings.api_keys and api_key in settings.api_keys:
        return api_key

    if bearer and settings.jwt_secret and settings.jwt_secret != "change-me-in-production":
        try:
            from jose import jwt as jose_jwt
            payload = jose_jwt.decode(bearer.credentials, settings.jwt_secret, algorithms=["HS256"])
            return payload.get("sub", "jwt-user")
        except Exception:
            pass

    if not settings.api_keys:
        return "dev-no-auth"

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid credentials",
    )
