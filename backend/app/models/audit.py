"""Audit logging Pydantic models."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class AuditStatus(str, Enum):
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    WARNING = "WARNING"


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None = None
    username: str | None = None
    action: str
    resource_type: str | None = None
    resource_id: str | None = None
    status: str
    ip_address: str | None = None
    details: Any | None = None
    created_at: datetime


class AuditLogListOut(BaseModel):
    total: int = Field(..., ge=0)
    items: list[AuditLogOut]
