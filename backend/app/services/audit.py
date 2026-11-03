"""Audit logging service."""
from __future__ import annotations

import json
from typing import Any
import aiomysql

from app.core.logging import get_logger
from app.db import execute, fetch_many, fetch_one
from app.db import queries as Q

logger = get_logger(__name__)


async def record_audit_event(
    conn: aiomysql.Connection,
    action: str,
    *,
    user_id: int | None = None,
    username: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    status: str = "SUCCESS",
    ip_address: str | None = None,
    details: dict[str, Any] | str | None = None,
) -> int:
    """Record an audit event to the audit_logs table."""
    details_str: str | None = None
    if details is not None:
        if isinstance(details, dict):
            # Sanitize to prevent accidental secret logging
            sanitized = {
                k: ("***" if "password" in k.lower() or "token" in k.lower() or "secret" in k.lower() else v)
                for k, v in details.items()
            }
            details_str = json.dumps(sanitized)
        else:
            details_str = str(details)

    log_id = await execute(
        conn,
        Q.AUDIT_LOG_INSERT,
        (
            user_id,
            username,
            action,
            resource_type,
            resource_id,
            status,
            ip_address,
            details_str,
        ),
    )
    logger.info(
        "audit.event_recorded",
        extra={
            "action": action,
            "user": username,
            "status": status,
            "resource": f"{resource_type}:{resource_id}",
        },
    )
    return log_id


async def fetch_audit_logs(
    conn: aiomysql.Connection,
    *,
    action: str | None = None,
    status: str | None = None,
    user_id: int | None = None,
    resource_type: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[dict[str, Any]]]:
    """Fetch paginated audit logs with optional filtering."""
    count_row = await fetch_one(
        conn,
        Q.AUDIT_LOGS_COUNT,
        (action, action, status, status, user_id, user_id, resource_type, resource_type),
    )
    total = count_row["total"] if count_row else 0

    rows = await fetch_many(
        conn,
        Q.AUDIT_LOGS_LIST_FILTERED,
        (action, action, status, status, user_id, user_id, resource_type, resource_type, limit, offset),
    )
    return total, rows
