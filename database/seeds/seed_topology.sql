-- ============================================================
-- Seed data — demo network topology
-- Matches simulator/app/topology/blueprint.py exactly so the
-- simulator's resolver always finds real device & interface IDs.
-- ============================================================
-- Run after schema.sql:
--   mysql -u netops -p netops < database/seeds/seed_topology.sql
-- ============================================================

-- Disable FK checks so we can truncate in any order.
SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE TABLE audit_logs;
TRUNCATE TABLE users;
TRUNCATE TABLE interface_metrics;
TRUNCATE TABLE alerts;
TRUNCATE TABLE interfaces;
TRUNCATE TABLE devices;
SET FOREIGN_KEY_CHECKS = 1;

-- ------------------------------------------------------------
-- DEVICES
-- ------------------------------------------------------------
INSERT INTO devices (id, hostname, ip_address, device_type, status, description) VALUES
  (1,  'R1',        '10.0.0.1',  'router',       'UP', 'Core router 1'),
  (2,  'R2',        '10.0.0.2',  'router',       'UP', 'Core router 2'),
  (3,  'CORE-SW1',  '10.0.0.10', 'switch',       'UP', 'Core switch 1'),
  (4,  'CORE-SW2',  '10.0.0.11', 'switch',       'UP', 'Core switch 2'),
  (5,  'FW1',       '10.0.0.20', 'firewall',     'UP', 'Edge firewall'),
  (6,  'AP1',       '10.0.0.30', 'access_point', 'UP', 'Wireless AP');

-- ------------------------------------------------------------
-- INTERFACES
-- id ordering: device_id * 10 + local_idx (keeps IDs predictable)
-- ------------------------------------------------------------

-- R1
INSERT INTO interfaces (id, device_id, name, interface_type, status, speed_bps, description) VALUES
  (10, 1, 'Gi0/0',    'ethernet', 'UP', 10000000000, 'Uplink to CORE-SW1'),
  (11, 1, 'Gi0/1',    'ethernet', 'UP', 10000000000, 'Uplink to CORE-SW2'),
  (12, 1, 'Lo0',      'loopback', 'UP', 1000000000,  'Management loopback'),
  (13, 1, 'Gi0/2',    'ethernet', 'UP', 1000000000,  'Local branch uplink');

-- R2
INSERT INTO interfaces (id, device_id, name, interface_type, status, speed_bps, description) VALUES
  (20, 2, 'Gi0/0',    'ethernet', 'UP', 10000000000, 'Uplink to CORE-SW1'),
  (21, 2, 'Gi0/1',    'ethernet', 'UP', 10000000000, 'Uplink to CORE-SW2'),
  (22, 2, 'Lo0',      'loopback', 'UP', 1000000000,  'Management loopback');

-- CORE-SW1
INSERT INTO interfaces (id, device_id, name, interface_type, status, speed_bps, description) VALUES
  (30, 3, 'Gi1/0/1',  'ethernet', 'UP', 10000000000, 'Access port 1'),
  (31, 3, 'Gi1/0/2',  'ethernet', 'UP', 10000000000, 'Access port 2'),
  (32, 3, 'Gi1/0/3',  'ethernet', 'UP', 1000000000,  'Access port 3'),
  (33, 3, 'Gi1/0/4',  'ethernet', 'UP', 1000000000,  'Access port 4'),
  (34, 3, 'Vlan10',   'vlan',     'UP', 10000000000, 'User VLAN 10');

-- CORE-SW2
INSERT INTO interfaces (id, device_id, name, interface_type, status, speed_bps, description) VALUES
  (40, 4, 'Gi1/0/1',  'ethernet', 'UP', 10000000000, 'Access port 1'),
  (41, 4, 'Gi1/0/2',  'ethernet', 'UP', 10000000000, 'Access port 2'),
  (42, 4, 'Vlan10',   'vlan',     'UP', 10000000000, 'User VLAN 10'),
  (43, 4, 'Vlan20',   'vlan',     'UP', 10000000000, 'Server VLAN 20');

-- FW1
INSERT INTO interfaces (id, device_id, name, interface_type, status, speed_bps, description) VALUES
  (50, 5, 'eth0',     'ethernet', 'UP', 10000000000, 'Outside (WAN)'),
  (51, 5, 'eth1',     'ethernet', 'UP', 10000000000, 'Inside (LAN)');

-- AP1
INSERT INTO interfaces (id, device_id, name, interface_type, status, speed_bps, description) VALUES
  (60, 6, 'eth0',     'ethernet', 'UP', 1000000000,  'Wired uplink'),
  (61, 6, 'wlan0',    'ethernet', 'UP', 1000000000,  'Wireless radio 2.4/5GHz'),
  (62, 6, 'wlan1',    'ethernet', 'UP', 1200000000,  'Wireless radio 5GHz');

-- ------------------------------------------------------------
-- USERS (Standard Roles & Scenario Logins)
-- 1. admin    / Admin@NetOps2026!    (Role: admin)
-- 2. operator / Operator@NetOps2026! (Role: operator)
-- 3. engineer / Engineer@NetOps2026! (Role: operator)
-- 4. viewer   / Viewer@NetOps2026!   (Role: viewer)
-- ------------------------------------------------------------
INSERT INTO users (id, username, email, password_hash, full_name, role, is_active) VALUES
  (1, 'admin', 'admin@netops.local', '$argon2id$v=19$m=65536,t=3,p=4$YMxZq1XKmbO21lpLqXUOwQ$a6f4+kcc2hI/4DaH5DHK5QVBFuIOePIOGgY5dpI1LNI', 'System Administrator', 'admin', 1),
  (2, 'operator', 'operator@netops.local', '$argon2id$v=19$m=65536,t=3,p=4$GKM0xtibc+5d6/1/j9G6Fw$id0fYosDCC83RHBDJdwWjbBrsNcFKqWq6Ma4F6FFOVo', 'NOC Lead Operator', 'operator', 1),
  (3, 'engineer', 'engineer@netops.local', '$argon2id$v=19$m=65536,t=3,p=4$N0YIgZCSck7pXcvZG2MsRQ$HIwKd7QqGiYTPjsAWwYMCwHB7y3EU28jvRM6FJkYEow', 'Core Network Engineer', 'operator', 1),
  (4, 'viewer', 'viewer@netops.local', '$argon2id$v=19$m=65536,t=3,p=4$WAuB0Nr7P6c0JiQkBMD43w$4O3ZO18nZcYB70gdEfz6pDDqa8pBfAXNF+l3qqQsT2U', 'Compliance & Security Auditor', 'viewer', 1)
ON DUPLICATE KEY UPDATE
  password_hash = VALUES(password_hash),
  full_name = VALUES(full_name),
  role = VALUES(role),
  is_active = VALUES(is_active);

-- ------------------------------------------------------------
-- AUDIT_LOGS
-- Initial system provisioning event
-- ------------------------------------------------------------
INSERT INTO audit_logs (id, user_id, username, action, resource_type, resource_id, status, details) VALUES
  (1, 1, 'admin', 'SYSTEM_INIT', 'system', 'database', 'SUCCESS', '{"message": "Database topology and initial credentials seeded"}');

