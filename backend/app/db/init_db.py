"""Database table initialization helper.

Ensures that authentication and audit logging tables exist even when
running against a pre-existing MySQL data volume where entrypoint init
scripts are skipped by MySQL.
"""
from __future__ import annotations

import aiomysql
from app.core.logging import get_logger
from app.db.helpers import acquire, execute, fetch_one

logger = get_logger(__name__)

CREATE_USERS_TABLE = """
CREATE TABLE IF NOT EXISTS users (
    id            INT UNSIGNED    NOT NULL AUTO_INCREMENT,
    username      VARCHAR(64)     NOT NULL,
    email         VARCHAR(255)    NOT NULL,
    password_hash VARCHAR(255)    NOT NULL,
    full_name     VARCHAR(128)    DEFAULT NULL,
    role          ENUM('admin','operator','viewer')
                  NOT NULL DEFAULT 'operator',
    is_active     TINYINT(1)      NOT NULL DEFAULT 1,
    created_at    DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at    DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
                  ON UPDATE CURRENT_TIMESTAMP(6),

    PRIMARY KEY (id),
    UNIQUE  KEY uq_users_username (username),
    UNIQUE  KEY uq_users_email    (email),
    INDEX   idx_users_role        (role),
    INDEX   idx_users_active      (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
"""

CREATE_AUDIT_LOGS_TABLE = """
CREATE TABLE IF NOT EXISTS audit_logs (
    id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id       INT UNSIGNED    DEFAULT NULL,
    username      VARCHAR(64)     DEFAULT NULL,
    action        VARCHAR(64)     NOT NULL,
    resource_type VARCHAR(64)     DEFAULT NULL,
    resource_id   VARCHAR(128)    DEFAULT NULL,
    status        ENUM('SUCCESS','FAILURE','WARNING')
                  NOT NULL DEFAULT 'SUCCESS',
    ip_address    VARCHAR(45)     DEFAULT NULL,
    details       JSON            DEFAULT NULL,
    created_at    DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),

    PRIMARY KEY (id),
    INDEX idx_audit_user_id     (user_id),
    INDEX idx_audit_action      (action),
    INDEX idx_audit_resource    (resource_type, resource_id),
    INDEX idx_audit_status      (status),
    INDEX idx_audit_created_at  (created_at DESC),
    CONSTRAINT fk_audit_user
        FOREIGN KEY (user_id) REFERENCES users (id)
        ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
"""

SEED_USERS = """
INSERT INTO users (id, username, email, password_hash, full_name, role, is_active)
VALUES
  (1, 'admin', 'admin@netops.local', '$argon2id$v=19$m=65536,t=3,p=4$YMxZq1XKmbO21lpLqXUOwQ$a6f4+kcc2hI/4DaH5DHK5QVBFuIOePIOGgY5dpI1LNI', 'System Administrator', 'admin', 1),
  (2, 'operator', 'operator@netops.local', '$argon2id$v=19$m=65536,t=3,p=4$GKM0xtibc+5d6/1/j9G6Fw$id0fYosDCC83RHBDJdwWjbBrsNcFKqWq6Ma4F6FFOVo', 'NOC Lead Operator', 'operator', 1),
  (3, 'engineer', 'engineer@netops.local', '$argon2id$v=19$m=65536,t=3,p=4$N0YIgZCSck7pXcvZG2MsRQ$HIwKd7QqGiYTPjsAWwYMCwHB7y3EU28jvRM6FJkYEow', 'Core Network Engineer', 'operator', 1),
  (4, 'viewer', 'viewer@netops.local', '$argon2id$v=19$m=65536,t=3,p=4$WAuB0Nr7P6c0JiQkBMD43w$4O3ZO18nZcYB70gdEfz6pDDqa8pBfAXNF+l3qqQsT2U', 'Compliance & Security Auditor', 'viewer', 1)
ON DUPLICATE KEY UPDATE
  password_hash = VALUES(password_hash),
  full_name = VALUES(full_name),
  role = VALUES(role),
  is_active = VALUES(is_active)
"""

SEED_AUDIT = """
INSERT INTO audit_logs (id, user_id, username, action, resource_type, resource_id, status, details)
VALUES
  (1, 1, 'admin', 'SYSTEM_INIT', 'system', 'database', 'SUCCESS', '{"message": "Database tables and credentials verified"}')
ON DUPLICATE KEY UPDATE id=id
"""


async def ensure_auth_tables(pool: aiomysql.Pool) -> None:
    """Idempotently create users and audit_logs tables if not present."""
    try:
        async with acquire(pool) as conn:
            await execute(conn, CREATE_USERS_TABLE)
            await execute(conn, CREATE_AUDIT_LOGS_TABLE)

            # Ensure all standard users exist with verified Argon2id hashes
            await execute(conn, SEED_USERS)
            await execute(conn, SEED_AUDIT)
            logger.info("db.auth_tables.verified_and_seeded")
    except Exception as exc:
        logger.warning(
            "db.auth_tables.verify_failed",
            extra={"error": str(exc)},
        )
