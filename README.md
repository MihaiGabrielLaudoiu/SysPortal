# SysPortal - FastAPI Server Dashboard

[English](README.md) | [Español](README.es.md)

[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.109%2B-009688.svg)](https://fastapi.tiangolo.com)
[![HTMX](https://img.shields.io/badge/HTMX-2.0%2B-343434.svg)](https://htmx.org)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind-3.4%2B-06B6D4.svg)](https://tailwindcss.com)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED.svg)](https://docker.com)
[![AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](LICENSE)

A production-ready **FastAPI dashboard** for monitoring server metrics, Docker containers, services, and system health — with a built-in **autonomous sysadmin agent** that auto-heals unhealthy containers and alerts on resource exhaustion.

---

## 🎯 What it is

**SysPortal** runs on your server (port 3010) and gives you a single web UI to see everything that matters:

- **System metrics** — CPU, RAM, disk, network, load average, uptime
- **Docker containers** — status, stats, logs, one-click restart
- **Service health** — custom HTTP/TCP checks for your apps
- **Network I/O** — per-interface bandwidth, connections
- **Agent logs** — the autonomous sysadmin's activity feed

And in the background, **`agent.py`** watches your containers 24/7: restarts unhealthy ones (with cooldown), alerts when disk/RAM cross 80/90%, and writes a clean audit log.

---

## 🏗 Architecture

```mermaid
flowchart LR
    subgraph Browser["🌐 Browser (HTMX + Tailwind)"]
        UI["Dashboard tabs\nSystem | Containers | Services | Network | Agent"]
        WS["WebSocket / SSE\nlive metric updates"]
    end

    subgraph API["⚡ FastAPI (app.py)"]
        REST["REST endpoints\n/api/*"]
        WS_HANDLER["WebSocket handler"]
        STATIC["Static files\nTailwind + HTMX"]
    end

    subgraph Backend["🐳 Server internals"]
        DOCKER_PROXY[("Docker socket proxy\n(read-only)")]
        CONTAINERS[("Containers\n& services")]
        PSUTIL["psutil\nsystem metrics"]
        AGENT["agent.py\nsysadmin daemon"]
    end

    UI --> REST
    UI --> WS
    WS --> WS_HANDLER
    REST --> DOCKER_PROXY
    REST --> PSUTIL
    REST --> CONTAINERS
    AGENT --> DOCKER_PROXY
    AGENT --> PSUTIL
    AGENT -->|notify| REST
```

**Data flow:**
1. Browser loads dashboard → HTMX fetches `/api/metrics`, `/api/containers`, `/api/services`, `/api/network`, `/api/agent-log`
2. FastAPI queries `psutil` (system) + Docker socket proxy (containers) → returns JSON
3. WebSocket pushes live updates every 2s (CPU/RAM/disk sparklines)
4. **Agent** (`agent.py`) runs every 5 min via systemd/cron: checks containers → restarts unhealthy → checks disk/RAM → logs + notifies

---

## 📦 Tech Stack (real, from code)

| Layer | Technology | Purpose |
|-------|------------|---------|
| **Web framework** | FastAPI 0.109+ | Async REST + WebSocket |
| **Frontend** | HTMX 2.0 + Tailwind 3.4 | Zero-bundle interactive UI |
| **System metrics** | psutil 5.9+ | CPU, RAM, disk, net, processes |
| **Docker control** | Docker SDK via socket proxy | Read-only container ops |
| **DB** | PyMySQL (optional) | Service catalog persistence |
| **Async HTTP** | httpx | External health checks |
| **Templating** | Jinja2 | HTML fragments for HTMX |
| **Process mgmt** | uvicorn + gunicorn (prod) | ASGI server |
| **Automation** | Playwright (tests/screenshots) | E2E + visual regression |
| **Container** | Docker + docker-compose | Deployment |
| **License** | **AGPL-3.0** | Copyleft for network use |

---

## 🚀 Quick Start

### Docker (recommended)

```bash
# 1. Clone
git clone https://github.com/MihaiGabrielLaudoiu/SysPortal.git
cd SysPortal

# 2. Configure env
cp .env.example .env
# edit .env: SERVER_IP, CONTROL_TOKEN, DOCKER_PROXY_HOST, etc.

# 3. Launch
docker-compose up -d
# Dashboard at http://SERVER_IP:3010
```

### Local development

```bash
# Requirements: Python 3.11+, Docker running locally
pip install -r requirements.txt

# Set env vars (see .env.example)
export SERVER_IP=127.0.0.1
export DOCKER_PROXY_HOST=127.0.0.1:2375  # docker-socket-proxy
export CONTROL_URL=http://localhost:8766
export CONTROL_TOKEN=your-token

# Run
python3 app.py
# Dashboard at http://localhost:3010
```

---

## ⚙️ Configuration (`.env`)

| Variable | Default | Description |
|----------|---------|-------------|
| `SERVER_IP` | `192.168.0.250` | Public IP/hostname for service URLs |
| `DOCKER_PROXY_HOST` | — | `host:port` of read-only docker-socket-proxy |
| `CONTROL_URL` | `http://agents-control-api:8766` | Central agent control plane |
| `CONTROL_TOKEN` | — | Bearer token for control API |
| `AGENT_LOG` | `/app/logs/agent.log` | Sysadmin agent log path |
| `AGENT_INTERVAL` | `300` | Agent check interval (seconds) |
| `PORT` | `3010` | Dashboard listen port |

> **Security:** Never commit `.env`. The repo includes `.env.example` with placeholders only. All secrets (tokens, IPs, passwords) stay in your environment.

---

## 📡 API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Dashboard HTML (HTMX + Tailwind) |
| `GET` | `/api/metrics` | System metrics (CPU, RAM, disk, net, load, uptime) |
| `GET` | `/api/containers` | All Docker containers (status, stats, health) |
| `GET` | `/api/services` | Registered service health checks |
| `GET` | `/api/network` | Per-interface network I/O |
| `GET` | `/api/agent-log` | Last N lines of sysadmin agent log |
| `WS` | `/ws/metrics` | Live metric push (2s interval) |
| `POST` | `/api/containers/<name>/restart` | Restart a container (agent-only in prod) |

**Example response** (`/api/metrics`):
```json
{
  "cpu": {"percent": 12.3, "per_cpu": [10, 15, 11, 13], "load_avg": [0.45, 0.38, 0.32]},
  "memory": {"total": 32768, "available": 24512, "percent": 25.2, "used": 8256},
  "disk": {"total": 1024, "used": 312, "free": 712, "percent": 30.5},
  "network": {"eth0": {"bytes_sent": 1.2e9, "bytes_recv": 3.4e9}},
  "uptime": 1234567,
  "timestamp": "2026-12-18T14:30:00Z"
}
```

---

## 🤖 Autonomous Sysadmin Agent (`agent.py`)

Runs independently (systemd service or cron) every 5 minutes:

```mermaid
flowchart TD
    START([Agent wake]) --> CONTAINERS[Get all containers\nvia Docker proxy]
    CONTAINERS --> CHECK_HEALTH{Any unhealthy\nor down?}
    CHECK_HEALTH -- Yes --> RESTART[Restart with\n30-min cooldown]
    CHECK_HEALTH -- No --> DISK[Check disk usage]
    RESTART --> DISK
    DISK --> DISK_ALERT{>90%?}
    DISK_ALERT -- Yes --> LOG_ALERT[Log CRITICAL alert]
    DISK_ALERT -- No --> DISK_WARN{>80%?}
    DISK_WARN -- Yes --> LOG_WARN[Log WARNING]
    DISK_WARN -- No --> RAM[Check RAM usage]
    LOG_ALERT --> RAM
    LOG_WARN --> RAM
    RAM --> RAM_ALERT{>90%?}
    RAM_ALERT -- Yes --> LOG_RAM_ALERT[Log CRITICAL]
    RAM_ALERT -- No --> RAM_WARN{>80%?}
    RAM_WARN -- Yes --> LOG_RAM_WARN[Log WARNING]
    RAM_WARN -- No --> LOG_OK[Log: All OK]
    LOG_RAM_ALERT --> LOG_OK
    LOG_RAM_WARN --> LOG_OK
    LOG_OK --> NOTIFY[Notify via control API\nif configured]
    NOTIFY --> END([Sleep 5 min])
```

**Features:**
- **Auto-restart** unhealthy containers (respects 30-min cooldown per container)
- **Disk alerts** at 80% (WARN) and 90% (CRITICAL)
- **RAM alerts** at 80% (WARN) and 90% (CRITICAL)
- **Structured logging** to `/app/logs/agent.log` (JSON-friendly)
- **Notifications** via `agents-control-api` (optional)
- **Zero config** — works with just `DOCKER_PROXY_HOST` set

---

## 🖼 Screenshots (real, from production server)

| Dashboard — System metrics | Containers — Live status & controls |
|:--------------------------:|:-----------------------------------:|
| ![Dashboard](docs/screenshots/sysportal-dashboard.png) | ![Containers](docs/screenshots/sysportal-dashboard.png) |

| Services — Health checks | Network — Per-interface I/O |
|:------------------------:|:---------------------------:|
| ![Services](docs/screenshots/services.png) | ![Network](docs/screenshots/network.png) |

> Captured at 1440×900 from the live server (port 3010). See `docs/screenshots/` for full-size PNGs.

---

## 🐳 Deployment

### docker-compose (production)

```yaml
# docker-compose.yml (not in repo — uses .env)
services:
  sysportal:
    build: .
    container_name: server-dashboard
    ports:
      - "3010:3010"
    environment:
      - SERVER_IP=${SERVER_IP}
      - DOCKER_PROXY_HOST=${DOCKER_PROXY_HOST}
      - CONTROL_URL=${CONTROL_URL}
      - CONTROL_TOKEN=${CONTROL_TOKEN}
      - AGENT_LOG=/app/logs/agent.log
      - AGENT_INTERVAL=300
    volumes:
      - ./logs:/app/logs
    restart: unless-stopped
    depends_on:
      - docker-socket-proxy

  docker-socket-proxy:
    image: tecnativa/docker-socket-proxy:latest
    container_name: docker-socket-proxy
    environment:
      - CONTAINERS=1
      - CONTAINERS_NAMES=1
      - CONTAINERS_STATS=1
      - IMAGES=1
      - NETWORKS=1
      - VOLUMES=1
      - SERVICES=1
      - TASKS=1
      - PING=1
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock:ro
    restart: unless-stopped
    networks: [proxy]

networks:
  proxy:
    external: true
```

### systemd for agent (optional, runs on host)

```ini
# /etc/systemd/system/sysportal-agent.service
[Unit]
Description=SysPortal Sysadmin Agent
After=network.target docker.service
Requires=docker.service

[Service]
Type=simple
EnvironmentFile=/opt/sysportal/.env
ExecStart=/opt/sysportal/.venv/bin/python /opt/sysportal/agent.py
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

```bash
systemctl enable --now sysportal-agent
journalctl -u sysportal-agent -f
```

---

## 🔒 Security Notes

- **Read-only Docker socket** — only `docker-socket-proxy` touches `/var/run/docker.sock`; SysPortal gets a filtered, read-only API
- **No secrets in repo** — `.env.example` has placeholders; real `.env` is gitignored
- **Control token** — `CONTROL_TOKEN` protects the agent control plane
- **AGPL-3.0** — if you expose this over a network, you must offer source
- **HTMX + Tailwind via CDN** — no build step, no npm, no supply-chain risk

---

## 📄 License

**GNU Affero General Public License v3.0 (AGPL-3.0)**

See [LICENSE](LICENSE) for full text. This license requires that if you run a modified version over a network, you must offer the corresponding source code to users.

---

## 👤 Contact

Mihai Gabriel Laudoiu — mihai@laudoiu.com

---

## 📅 Origin

- **Started:** June 2026
- **Server:** 192.168.0.250 (home lab)
- **Status:** Running in production (50+ containers monitored)

---

## Selector

[English](README.md) | [Español](README.es.md)