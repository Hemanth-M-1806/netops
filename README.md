# NetOps — AI-Assisted Network Operations Center & Telemetry Platform

[![Docker Compose](https://img.shields.io/badge/Docker%20Compose-Ready-blue.svg?logo=docker)](file:///d:/Projects/netops/docker-compose.yml)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI%20%7C%20aiomysql-009688.svg?logo=fastapi)](file:///d:/Projects/netops/backend)
[![React](https://img.shields.io/badge/Frontend-React%2018%20%7C%20Three.js-61DAFB.svg?logo=react)](file:///d:/Projects/netops/frontend)
[![MySQL 8.0](https://img.shields.io/badge/Database-MySQL%208.0%20(Pure%20SQL)-4479A1.svg?logo=mysql)](file:///d:/Projects/netops/database)
[![Security](https://img.shields.io/badge/Auth-Argon2id%20%2B%20JWT-critical.svg)](file:///d:/Projects/netops/backend/app/core/security.py)

**NetOps** is a full-stack, enterprise-grade Network Operations Center (NOC) and telemetry analysis platform. It features an interactive **WebGL 3D network topology visualizer**, high-throughput **telemetry streaming and ingestion**, a **dynamic multi-factor ML risk scoring engine**, a **grounded RAG AI Copilot**, **Argon2id authentication with RBAC**, and an automated **network traffic and anomaly simulator**.

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Microservices Breakdown](#microservices-breakdown)
3. [Network Ports & Service Endpoints](#network-ports--service-endpoints)
4. [Authentication & Role-Based Access Control (RBAC)](#authentication--role-based-access-control-rbac)
5. [Quick Start with Docker Compose](#quick-start-with-docker-compose)
6. [Local Development (Without Docker)](#local-development-without-docker)
7. [Environment Variables Reference](#environment-variables-reference)
8. [Telemetry Ingestion & ML Risk Scoring](#telemetry-ingestion--ml-risk-scoring)
9. [Simulator & Fault Injection Engine](#simulator--fault-injection-engine)
10. [AI Copilot (Grounded RAG)](#ai-copilot-grounded-rag)
11. [Testing & Quality Assurance](#testing--quality-assurance)
12. [Troubleshooting & FAQs](#troubleshooting--faqs)

---

## Architecture Overview

```mermaid
flowchart TB
    subgraph BrowserClient ["User Browser"]
        UI["React 18 SPA + Three.js 3D NOC Canvas\n(Port :3000)"]
    end

    subgraph EdgeNginx ["Frontend Container (Nginx)"]
        NGINX["Nginx Web Server & Reverse Proxy\n(Port :80 -> :3000)"]
    end

    subgraph CoreServices ["Backend Microservices"]
        BACKEND["FastAPI Backend Service\n(Port :8000)\n• Pure raw aiomysql (No ORM)\n• ML Risk Scoring & Anomaly Detector\n• RAG AI Copilot Engine\n• Argon2id JWT Auth & RBAC"]
        COLLECTOR["Collection Layer Service\n(Port :8100)\n• Telemetry ingestion adapter\n• Decouples data sources from storage"]
        SIMULATOR["Telemetry & Fault Simulator\n(Port :8200)\n• Traffic generators (steady, burst, drops)\n• REST Control Plane Daemon"]
    end

    subgraph Storage ["Database Layer"]
        MYSQL[("MySQL 8.0 Database\n(Port :3306)\n• Canonical Schema & Indexing\n• Users & Audit Logs\n• Time-Series Interface Metrics")]
    end

    UI -->|HTTP / SPA| NGINX
    NGINX -->|/api/*| BACKEND
    NGINX -->|/simulator-api/*| SIMULATOR
    COLLECTOR -->|POST /telemetry/ingest| BACKEND
    SIMULATOR -->|POST /ingest| COLLECTOR
    BACKEND -->|Raw Async Queries| MYSQL
```

---

## Microservices Breakdown

| Service | Technology Stack | Responsibility |
|---|---|---|
| **[frontend](file:///d:/Projects/netops/frontend)** | React 18, TypeScript, Vite, Tailwind CSS, Three.js / React Three Fiber, Zustand, TanStack Query, Nginx | 3D topology canvas, telemetry graphs, alert triage dashboard, interactive AI copilot chat terminal, and simulator control panel. |
| **[backend](file:///d:/Projects/netops/backend)** | Python 3.11, FastAPI, `aiomysql`, Pydantic v2, Argon2id, PyJWT, TikToken | REST API, raw parameterised SQL data layer, multi-factor ML link risk scoring, Z-score anomaly amplifier, and RAG Copilot context retriever. |
| **[collector](file:///d:/Projects/netops/collector)** | Python 3.11, FastAPI, Pydantic, HTTPX | Ingestion buffer isolating the backend from external data sources (SNMP, gNMI, or Simulator). Validates telemetry schemas before forwarding. |
| **[simulator](file:///d:/Projects/netops/simulator)** | Python 3.11, AsyncIO, HTTPX | Simulates synthetic router/switch metrics (steady-state, high-bandwidth bursts, packet drop congestion, error spikes) with a live REST daemon on port 8200. |
| **[database](file:///d:/Projects/netops/database)** | MySQL 8.0, InnoDB | High-performance relational database with partitioned indexing for device inventory, network interfaces, time-series metrics, alerts, and audit logs. |

---

## Network Ports & Service Endpoints

| Container Name | Internal Port | Host Port | Purpose | Health Check / Probe |
|---|---|---|---|---|
| `netops-frontend` | `80` | `3000` | Web UI & Nginx Reverse Proxy | `http://localhost:3000/health` |
| `netops-backend` | `8000` | `8000` | Backend API & Swagger Docs | `http://localhost:8000/health` |
| `netops-collector` | `8100` | `8100` | Telemetry Ingestion Gateway | `http://localhost:8100/health` |
| `netops-simulator` | `8200` | `8200` | Simulator Daemon & Scenarios API | `http://localhost:8200/health` |
| `netops-mysql` | `3306` | `3306` | Relational Storage | `mysqladmin ping` |

---

## Authentication & Role-Based Access Control (RBAC)

The platform enforces **Argon2id** password hashing and **JWT Bearer** access tokens. When logging in at `http://localhost:3000/login`, you can either type your credentials or click any of the **Quick Scenario Buttons**:

| Username | Password | Role | Permissions / Scope |
|---|---|---|---|
| `admin` | `Admin@NetOps2026!` | `admin` | Full read/write, resolve alerts, adjust simulator scenarios, view all audit logs. |
| `operator` | `Operator@NetOps2026!` | `operator` | NOC triage, monitor interfaces, resolve alerts, inspect devices in 3D. |
| `engineer` | `Engineer@NetOps2026!` | `operator` | Core networking operations, telemetry diagnostics, AI Copilot access. |
| `viewer` | `Viewer@NetOps2026!` | `viewer` | Read-only compliance auditor (cannot resolve alerts or modify simulator state). |

All authentication events (login, failed login, logout, registrations) are recorded in the immutable `audit_logs` table with IP addresses and user agents.

---

## Quick Start with Docker Compose

### Prerequisites
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running.
- At least 4 GB of free RAM.

### 1. Build and Launch the Stack

Run from the project root (`d:\Projects\netops`):

```powershell
docker compose up -d --build --force-recreate
```

### 2. Verify Service Status

Check that all 5 microservices report `healthy`:

```powershell
docker compose ps
```

*Expected output:*
```text
NAME                IMAGE               STATUS                    PORTS
netops-backend      netops-backend      Up (healthy)              0.0.0.0:8000->8000/tcp
netops-collector    netops-collector    Up (healthy)              0.0.0.0:8100->8100/tcp
netops-frontend     netops-frontend     Up (healthy)              0.0.0.0:3000->80/tcp
netops-mysql        mysql:8.0           Up (healthy)              0.0.0.0:3306->3306/tcp
netops-simulator    netops-simulator    Up (healthy)              0.0.0.0:8200->8200/tcp
```

### 3. Open in Browser

- **NOC Web Portal:** [http://localhost:3000](http://localhost:3000)
- **Interactive Backend Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **Collector Metrics:** [http://localhost:8100/metrics](http://localhost:8100/metrics)
- **Simulator Control Status:** [http://localhost:8200/status](http://localhost:8200/status)

---

## Local Development (Without Docker)

If you prefer to run services individually on your host machine for active debugging:

### 1. Start MySQL
Ensure MySQL 8.0 is running on port 3306 with database `netops`, user `netops`, and password `netops`.

Initialize tables and seed topology:
```powershell
mysql -u netops -p netops < database/schema/schema.sql
mysql -u netops -p netops < database/seeds/seed_topology.sql
```

### 2. Run Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:create_app --factory --reload --port 8000
```

### 3. Run Collector
```powershell
cd collector
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m app --port 8100
```

### 4. Run Simulator
```powershell
cd simulator
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m app --scenario mixed --interval 5
```

### 5. Run Frontend
```powershell
cd frontend
npm install
npm run dev
```
Open [http://localhost:5173](http://localhost:5173).

---

## Environment Variables Reference

Copy `.env.example` to `.env` to override configuration:

```ini
# Application Mode
APP_ENV=production
LOG_LEVEL=INFO

# MySQL Database
MYSQL_HOST=mysql
MYSQL_PORT=3306
MYSQL_USER=netops
MYSQL_PASSWORD=netops
MYSQL_DATABASE=netops

# Security & JWT
JWT_SECRET_KEY=change-this-in-production-min-32-chars-secret-key-netops
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30

# CORS & Gateway
FRONTEND_ORIGIN=http://localhost:3000

# AI Copilot Provider (mock | openai | ollama | local)
LLM_PROVIDER=mock
OPENAI_API_KEY=
OLLAMA_BASE_URL=http://localhost:11434

# Simulator Controls
SIMULATOR_INTERVAL_SECONDS=5
SIMULATOR_DEFAULT_SCENARIO=mixed
```

---

## Telemetry Ingestion & ML Risk Scoring

The backend avoids heavy ORMs and processes telemetry using raw, asynchronous `aiomysql` queries:

1. **Ingestion Loop:** Telemetry batches are sent to `/api/v1/telemetry/ingest`.
2. **Bulk Insertion:** Records are inserted into `interface_metrics` in micro-batches.
3. **Multi-Factor Risk Scoring:**
   $$\text{Score} = (0.30 \times \text{Utilisation}) + (0.40 \times \text{Drop Rate}) + (0.20 \times \text{Error Rate}) + (0.10 \times \text{Trend Slope})$$
4. **Z-Score Anomaly Amplifier:** Historical baseline calculation flags deviations where:
   $$Z = \frac{x - \mu}{\sigma} > 3.0$$
5. **De-duplicated Alerts:** When anomalies are confirmed, automated alerts (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`) are created and displayed on the 3D topology canvas in real time.

---

## Simulator & Fault Injection Engine

The simulator includes realistic pre-built scenarios to validate alerting and NOC responses:

- `steady` — Normal baseline traffic within design thresholds.
- `high_traffic` — High utilization on core uplinks without drops.
- `packet_drops` — Congestion with cascading packet drops and link degradation.
- `errors` — Cyclic CRC/frame errors simulating optical interface degradation.
- `mixed` *(Default)* — Realistic blend of healthy and degraded devices across the topology.

You can switch scenarios dynamically in real-time from the **Simulator UI** (`/simulator`) on the frontend or via the API:
```bash
curl -X POST http://localhost:8200/scenario/packet_drops
```

---

## AI Copilot (Grounded RAG)

The **AI Copilot** (`/copilot`) assists NOC operators in root-cause analysis:
- **Topology-Aware:** Dynamically retrieves connected devices, interface metrics, and alarms from MySQL to form context windows.
- **Grounding & Guardrails:** Answers are strictly grounded in active telemetry; the model does not hallucinate arbitrary router states.
- **Pluggable Architecture:** Supports `mock` (zero-API-key dev mode), `openai` (GPT-4o), `ollama` (local Llama3 / Mistral), and `local`.

---

## Testing & Quality Assurance

### Backend Unit & Security Tests
Verify authentication, password hashing, Argon2id validation, and queries:
```powershell
backend\.venv\Scripts\pytest backend/tests/test_auth.py -v
```

### Frontend TypeScript Verification & Production Build
```powershell
npm --prefix frontend run build
```

---

## Troubleshooting & FAQs

### 1. Browser shows the old dashboard without asking for login
- **Cause:** Browsers cache single-page application bundles, or `localStorage` has a previously active token.
- **Solution:** 
  1. Open DevTools (`F12`), switch to **Console**, and run: `localStorage.clear()`.
  2. Perform a hard refresh: **`Ctrl + Shift + R`** (or **`Ctrl + F5`**).
  3. Or test in an **Incognito / InPrivate** tab (`Ctrl + Shift + N`).

### 2. Docker says `host not found in upstream "simulator"`
- **Cause:** Frontend Nginx booted before the simulator was fully initialized.
- **Solution:** This has been resolved in [`frontend/nginx.conf`](file:///d:/Projects/netops/frontend/nginx.conf) using Docker's internal DNS resolver (`127.0.0.11`) and dynamic upstream variable binding.

### 3. Rebuilding Docker containers from scratch
If you ever want to discard all build caches and rebuild completely:
```powershell
docker compose build --no-cache
docker compose up -d --force-recreate
```

### 4. Resetting the MySQL Database
To wipe existing MySQL volumes and re-seed the topology and credentials fresh:
```powershell
docker compose down -v
docker compose up -d --build
```

