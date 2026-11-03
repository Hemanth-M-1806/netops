"""Authentication and Audit Log endpoints."""
from __future__ import annotations

import json
import aiomysql
from fastapi import APIRouter, Depends, Query, Request, status

from app.config import Settings, get_settings
from app.core.errors import AuthenticationError, ConflictError, ForbiddenError
from app.core.logging import get_logger
from app.core.security import create_access_token, get_password_hash, verify_password
from app.db import acquire, execute, fetch_one
from app.db import queries as Q
from app.models.audit import AuditLogListOut, AuditLogOut
from app.models.auth import TokenOut, UserLoginIn, UserOut, UserRegisterIn, UserRole
from app.routers.deps import get_current_active_user, get_db_pool, require_roles
from app.services.audit import fetch_audit_logs, record_audit_event

logger = get_logger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


def _extract_ip(request: Request) -> str:
    """Extract real client IP address handling proxies safely."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
async def register(
    payload: UserRegisterIn,
    request: Request,
    pool: aiomysql.Pool = Depends(get_db_pool),
    settings: Settings = Depends(get_settings),
) -> TokenOut:
    """
    Register a new user account.
    Hashes password with Argon2id and writes an audit log event.
    """
    client_ip = _extract_ip(request)

    async with acquire(pool) as conn:
        existing_username = await fetch_one(conn, Q.USER_BY_USERNAME, (payload.username,))
        if existing_username:
            raise ConflictError("A user with this username already exists.")

        existing_email = await fetch_one(conn, Q.USER_BY_EMAIL, (str(payload.email),))
        if existing_email:
            raise ConflictError("A user with this email address already exists.")

        pwd_hash = get_password_hash(payload.password)
        user_id = await execute(
            conn,
            Q.USER_INSERT,
            (
                payload.username,
                str(payload.email),
                pwd_hash,
                payload.full_name,
                payload.role.value,
                1,
            ),
        )

        user_row = await fetch_one(conn, Q.USER_BY_ID, (user_id,))
        if not user_row:
            raise AuthenticationError("Failed to create user account.")

        user_out = UserOut(**user_row)

        await record_audit_event(
            conn,
            action="USER_REGISTER",
            user_id=user_out.id,
            username=user_out.username,
            resource_type="auth",
            resource_id=str(user_out.id),
            status="SUCCESS",
            ip_address=client_ip,
            details={"username": user_out.username, "role": user_out.role},
        )

    token = create_access_token(
        subject=user_out.username,
        role=user_out.role,
        settings=settings,
    )

    return TokenOut(
        access_token=token,
        token_type="bearer",
        expires_in=settings.jwt_access_token_expire_minutes * 60,
        user=user_out,
    )


@router.post("/login", response_model=TokenOut)
async def login(
    payload: UserLoginIn,
    request: Request,
    pool: aiomysql.Pool = Depends(get_db_pool),
    settings: Settings = Depends(get_settings),
) -> TokenOut:
    """
    Authenticate a user with username/email and password.
    Returns a signed JWT bearer token and records audit log.
    """
    client_ip = _extract_ip(request)

    async with acquire(pool) as conn:
        user_row = await fetch_one(
            conn,
            Q.USER_BY_USERNAME_OR_EMAIL,
            (payload.username_or_email, payload.username_or_email),
        )

        if not user_row or not verify_password(payload.password, user_row.get("password_hash", "")):
            await record_audit_event(
                conn,
                action="LOGIN_FAILED",
                username=payload.username_or_email,
                resource_type="auth",
                status="FAILURE",
                ip_address=client_ip,
                details={"identifier": payload.username_or_email, "reason": "invalid_credentials"},
            )
            raise AuthenticationError("Invalid username or password.")

        if not user_row.get("is_active", True):
            await record_audit_event(
                conn,
                action="LOGIN_FAILED",
                user_id=user_row["id"],
                username=user_row["username"],
                resource_type="auth",
                status="FAILURE",
                ip_address=client_ip,
                details={"reason": "account_deactivated"},
            )
            raise ForbiddenError("This account has been deactivated.")

        user_out = UserOut(**user_row)

        await record_audit_event(
            conn,
            action="USER_LOGIN",
            user_id=user_out.id,
            username=user_out.username,
            resource_type="auth",
            resource_id=str(user_out.id),
            status="SUCCESS",
            ip_address=client_ip,
        )

    token = create_access_token(
        subject=user_out.username,
        role=user_out.role,
        settings=settings,
    )

    return TokenOut(
        access_token=token,
        token_type="bearer",
        expires_in=settings.jwt_access_token_expire_minutes * 60,
        user=user_out,
    )


@router.get("/me", response_model=UserOut)
async def get_current_user_profile(
    current_user: UserOut = Depends(get_current_active_user),
) -> UserOut:
    """Return the currently authenticated user's profile."""
    return current_user


@router.post("/logout")
async def logout(
    request: Request,
    current_user: UserOut = Depends(get_current_active_user),
    pool: aiomysql.Pool = Depends(get_db_pool),
) -> dict[str, object]:
    """
    Log out the current session and record an audit log event.
    """
    client_ip = _extract_ip(request)
    async with acquire(pool) as conn:
        await record_audit_event(
            conn,
            action="USER_LOGOUT",
            user_id=current_user.id,
            username=current_user.username,
            resource_type="auth",
            resource_id=str(current_user.id),
            status="SUCCESS",
            ip_address=client_ip,
        )

    return {"ok": True, "message": "Successfully logged out."}


@router.get("/audit-logs", response_model=AuditLogListOut)
async def list_audit_logs(
    action: str | None = Query(default=None, description="Filter by action name"),
    status: str | None = Query(default=None, description="Filter by status (SUCCESS, FAILURE, WARNING)"),
    user_id: int | None = Query(default=None, description="Filter by user ID"),
    resource_type: str | None = Query(default=None, description="Filter by resource type"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: UserOut = Depends(get_current_active_user),
    pool: aiomysql.Pool = Depends(get_db_pool),
) -> AuditLogListOut:
    """
    Retrieve audit logs.
    Admins can view all logs; non-admins can view their own activity.
    """
    effective_user_id = user_id
    if current_user.role != UserRole.ADMIN.value:
        effective_user_id = current_user.id

    async with acquire(pool) as conn:
        total, rows = await fetch_audit_logs(
            conn,
            action=action,
            status=status,
            user_id=effective_user_id,
            resource_type=resource_type,
            limit=limit,
            offset=offset,
        )

    # Convert details from JSON string if needed
    items = []
    for r in rows:
        details_val = r.get("details")
        if isinstance(details_val, str):
            try:
                r["details"] = json.loads(details_val)
            except Exception:
                pass
        items.append(AuditLogOut(**r))

    return AuditLogListOut(total=total, items=items)
