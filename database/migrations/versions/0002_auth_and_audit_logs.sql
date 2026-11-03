-- ============================================================
-- Migration 0002 — Auth and Audit Logs
-- Adds `users` for authentication & RBAC, and `audit_logs`
-- for security and compliance activity auditing.
-- ============================================================

-- UP
CREATE TABLE IF NOT EXISTS users (
    id            INT UNSIGNED    NOT NULL AUTO_INCREMENT,
    username      VARCHAR(64)     NOT NULL,
    email         VARCHAR(255)    NOT NULL,
    password_hash VARCHAR(255)    NOT NULL,
    full_name     VARCHAR(128)    DEFAULT NULL,
    role          ENUM('admin','operator','viewer') NOT NULL DEFAULT 'operator',
    is_active     TINYINT(1)      NOT NULL DEFAULT 1,
    created_at    DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at    DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uq_users_username (username),
    UNIQUE KEY uq_users_email    (email),
    INDEX idx_users_role         (role),
    INDEX idx_users_active       (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS audit_logs (
    id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id       INT UNSIGNED    DEFAULT NULL,
    username      VARCHAR(64)     DEFAULT NULL,
    action        VARCHAR(64)     NOT NULL,
    resource_type VARCHAR(64)     DEFAULT NULL,
    resource_id   VARCHAR(128)    DEFAULT NULL,
    status        ENUM('SUCCESS','FAILURE','WARNING') NOT NULL DEFAULT 'SUCCESS',
    ip_address    VARCHAR(45)     DEFAULT NULL,
    details       JSON            DEFAULT NULL,
    created_at    DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    INDEX idx_audit_user_id    (user_id),
    INDEX idx_audit_action     (action),
    INDEX idx_audit_resource   (resource_type, resource_id),
    INDEX idx_audit_status     (status),
    INDEX idx_audit_created_at (created_at DESC),
    CONSTRAINT fk_audit_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- DOWN
-- DROP TABLE IF EXISTS audit_logs;
-- DROP TABLE IF EXISTS users;
