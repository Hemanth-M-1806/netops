"""Tests for authentication, security utilities, and audit logging."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from starlette.testclient import TestClient

from app.config import Settings
from app.core.errors import AuthenticationError, ValidationError
from app.core.security import (
    create_access_token,
    decode_access_token,
    get_password_hash,
    validate_password_strength,
    verify_password,
)
from app.main import create_app
from app.models.audit import AuditLogListOut, AuditLogOut
from app.models.auth import TokenOut, UserLoginIn, UserOut, UserRegisterIn, UserRole
from app.routers.deps import get_current_active_user, get_db_pool


def test_password_strength_validation():
    # Less than 8 characters fails
    with pytest.raises(ValidationError):
        validate_password_strength("short1")

    # Empty fails
    with pytest.raises(ValidationError):
        validate_password_strength("")

    # Valid >= 8 chars succeeds
    validate_password_strength("Str0ng!Passw0rd")


def test_password_hash_and_verify():
    raw_pass = "SecureNetOps@2026!"
    hashed = get_password_hash(raw_pass)

    assert hashed.startswith("$argon2id$")
    assert verify_password(raw_pass, hashed) is True
    assert verify_password("WrongPassword!", hashed) is False


def test_jwt_create_and_decode():
    settings = Settings(jwt_secret_key="test-secret-key-32-chars-long-minimum!", app_env="test")
    token = create_access_token(
        subject="noc_admin",
        role="admin",
        expires_delta=timedelta(minutes=15),
        settings=settings,
    )

    payload = decode_access_token(token, settings=settings)
    assert payload["sub"] == "noc_admin"
    assert payload["role"] == "admin"
    assert "exp" in payload
    assert "iat" in payload


def test_jwt_expired_raises_error():
    settings = Settings(jwt_secret_key="test-secret-key-32-chars-long-minimum!", app_env="test")
    token = create_access_token(
        subject="noc_admin",
        role="admin",
        expires_delta=timedelta(seconds=-10),
        settings=settings,
    )

    with pytest.raises(AuthenticationError) as exc_info:
        decode_access_token(token, settings=settings)
    assert "expired" in str(exc_info.value).lower()


def test_auth_models():
    reg = UserRegisterIn(
        username="operator_1",
        email="operator1@netops.com",
        password="ValidPassword123!",
        full_name="NOC Operator",
        role=UserRole.OPERATOR,
    )
    assert reg.username == "operator_1"
    assert reg.role == UserRole.OPERATOR

    user = UserOut(
        id=1,
        username="operator_1",
        email="operator1@netops.com",
        full_name="NOC Operator",
        role="operator",
        is_active=True,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    token = TokenOut(
        access_token="fake.token.jwt",
        token_type="bearer",
        expires_in=3600,
        user=user,
    )
    assert token.token_type == "bearer"
    assert token.user.username == "operator_1"


def test_auth_me_endpoint_with_auth_override():
    app = create_app(Settings(app_env="test", jwt_secret_key="test-secret-key-32-chars-long-minimum!"))
    mock_user = UserOut(
        id=42,
        username="admin_test",
        email="admin@test.com",
        full_name="Test Admin",
        role="admin",
        is_active=True,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )

    app.dependency_overrides[get_current_active_user] = lambda: mock_user

    client = TestClient(app)
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 200
    data = resp.json()
    assert data["username"] == "admin_test"
    assert data["role"] == "admin"
    assert data["id"] == 42


def test_audit_logs_model():
    log_entry = AuditLogOut(
        id=101,
        user_id=1,
        username="admin",
        action="USER_LOGIN",
        resource_type="auth",
        resource_id="1",
        status="SUCCESS",
        ip_address="127.0.0.1",
        details={"browser": "chrome"},
        created_at=datetime.now(timezone.utc),
    )
    list_out = AuditLogListOut(total=1, items=[log_entry])
    assert list_out.total == 1
    assert list_out.items[0].action == "USER_LOGIN"
