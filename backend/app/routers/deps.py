"""Router dependencies."""
from __future__ import annotations

from typing import Callable
import aiomysql
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings, get_settings
from app.core.errors import AuthenticationError, ForbiddenError
from app.core.security import decode_access_token
from app.db import acquire, fetch_one
from app.db import queries as Q
from app.models.auth import UserOut
from app.rag import BaseLLMClient, get_llm_client

bearer_scheme = HTTPBearer(auto_error=False)


def get_db_pool(request: Request) -> aiomysql.Pool:
    """Retrieve the global aiomysql pool from app.state."""
    return request.app.state.pool


def get_llm(settings: Settings = Depends(get_settings)) -> BaseLLMClient:
    """Provide configured LLM client instance."""
    return get_llm_client(settings)


async def get_current_user(
    auth: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    pool: aiomysql.Pool = Depends(get_db_pool),
    settings: Settings = Depends(get_settings),
) -> UserOut:
    """Extract and validate JWT token from Bearer authorization header."""
    if not auth or not auth.credentials:
        raise AuthenticationError("Authorization header missing or invalid.")

    payload = decode_access_token(auth.credentials, settings)
    username = payload.get("sub")
    if not username:
        raise AuthenticationError("Malformed token: subject missing.")

    async with acquire(pool) as conn:
        row = await fetch_one(conn, Q.USER_BY_USERNAME, (username,))

    if not row:
        raise AuthenticationError("User associated with token no longer exists.")

    if not row.get("is_active", True):
        raise ForbiddenError("User account is deactivated.")

    return UserOut(**row)


async def get_current_active_user(
    current_user: UserOut = Depends(get_current_user),
) -> UserOut:
    """Ensure current user is active."""
    if not current_user.is_active:
        raise ForbiddenError("User account is deactivated.")
    return current_user


def require_roles(*roles: str) -> Callable[[UserOut], UserOut]:
    """Dependency factory ensuring current user has one of the required roles."""

    def role_checker(current_user: UserOut = Depends(get_current_active_user)) -> UserOut:
        if current_user.role not in roles:
            raise ForbiddenError(
                f"Role '{current_user.role}' lacks permission. Required roles: {', '.join(roles)}"
            )
        return current_user

    return role_checker
