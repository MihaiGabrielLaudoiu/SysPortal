# SysPortal - Panel de control FastAPI para servidores

[English](README.md) | [Español](README.es.md)

[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.109%2B-009688.svg)](https://fastapi.tiangolo.com)
[![HTMX](https://img.shields.io/badge/HTMX-2.0%2B-343434.svg)](https://htmx.org)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind-3.4%2B-06B6D4.svg)](https://tailwindcss.com)
[![Docker](https://img.shields.io/badge/Docker-listo-2496ED.svg)](https://docker.com)
[![AGPL-3.0](https://img.shields.io/badge/Licencia-AGPL--3.0-blue.svg)](LICENSE)

Un **dashboard FastAPI listo para producción** para monitorizar métricas del servidor, contenedores Docker, servicios y salud del sistema — con un **agente sysadmin autónomo** integrado que auto-repara contenedores no saludables y alerta ante agotamiento de recursos.

---

## 🎯 Qué es

**SysPortal** se ejecuta en tu servidor (puerto 3010) y te da una única interfaz web para ver todo lo que importa:

- **Métricas del sistema** — CPU, RAM, disco, red, load average, uptime
- **Contenedores Docker** — estado, estadísticas, logs, reinicio con un clic
- **Salud de servicios** — checks HTTP/TCP personalizados para tus apps
- **E/S de red** — ancho de banda por interfaz, conexiones
- **Logs del agente** — feed de actividad del sysadmin autónomo

Y en segundo plano, **`agent.py`** vigila tus contenedores 24/7: reinicia los *unhealthy* (con cooldown), alerta cuando disco/RAM cruzan 80/90%, y escribe un log de auditoría limpio.

---

## 🏗 Arquitectura

```mermaid
flowchart LR
    subgraph Browser["🌐 Navegador (HTMX + Tailwind)"]
        UI["Pestañas del dashboard\nSistema | Contenedores | Servicios | Red | Agente"]
        WS["WebSocket / SSE\nactualizaciones métricas en vivo"]
    end

    subgraph API["⚡ FastAPI (app.py)"]
        REST["Endpoints REST\n/api/*"]
        WS_HANDLER["Manejador WebSocket"]
        STATIC["Archivos estáticos\nTailwind + HTMX"]
    end

    subgraph Backend["🐳 Internos del servidor"]
        DOCKER_PROXY[("Proxy socket Docker\n(solo lectura)")]
        CONTAINERS[("Contenedores\n& servicios")]
        PSUTIL["psutil\nmétricas sistema"]
        AGENT["agent.py\ndaemon sysadmin"]
    end

    UI --> REST
    UI --> WS
    WS --> WS_HANDLER
    REST --> DOCKER_PROXY
    REST --> PSUTIL
    REST --> CONTAINERS
    AGENT --> DOCKER_PROXY
    AGENT --> PSUTIL
    AGENT -->|notificar| REST
```

**Flujo de datos:**
1. Navegador carga dashboard → HTMX obtiene `/api/metrics`, `/api/containers`, `/api/services`, `/api/network`, `/api/agent-log`
2. FastAPI consulta `psutil` (sistema) + proxy socket Docker (contenedores) → devuelve JSON
3. WebSocket empuja actualizaciones en vivo cada 2s (sparklines CPU/RAM/disco)
4. **Agente** (`agent.py`) se ejecuta cada 5 min vía systemd/cron: revisa contenedores → reinicia unhealthy → revisa disco/RAM → loguea + notifica

---

## 📦 Stack Tecnológico (real, desde el código)

| Capa | Tecnología | Propósito |
|------|------------|-----------|
| **Framework web** | FastAPI 0.109+ | REST asíncrono + WebSocket |
| **Frontend** | HTMX 2.0 + Tailwind 3.4 | UI interactiva sin bundle JS |
| **Métricas sistema** | psutil 5.9+ | CPU, RAM, disco, red, procesos |
| **Control Docker** | Docker SDK via socket proxy | Operaciones contenedores solo lectura |
| **BD** | PyMySQL (opcional) | Persistencia catálogo servicios |
| **HTTP asíncrono** | httpx | Health checks externos |
| **Templating** | Jinja2 | Fragmentos HTML para HTMX |
| **Gestión procesos** | uvicorn + gunicorn (prod) | Servidor ASGI |
| **Automatización** | Playwright (tests/capturas) | E2E + regresión visual |
| **Contenedor** | Docker + docker-compose | Despliegue |
| **Licencia** | **AGPL-3.0** | Copyleft para uso en red |

---

## 🚀 Inicio Rápido

### Docker (recomendado)

```bash
# 1. Clonar
git clone https://github.com/MihaiGabrielLaudoiu/SysPortal.git
cd SysPortal

# 2. Configurar entorno
cp .env.example .env
# editar .env: SERVER_IP, CONTROL_TOKEN, DOCKER_PROXY_HOST, etc.

# 3. Lanzar
docker-compose up -d
# Dashboard en http://SERVER_IP:3010
```

### Desarrollo local

```bash
# Requisitos: Python 3.11+, Docker corriendo localmente
pip install -r requirements.txt

# Variables de entorno (ver .env.example)
export SERVER_IP=127.0.0.1
export DOCKER_PROXY_HOST=127.0.0.1:2375  # docker-socket-proxy
export CONTROL_URL=http://localhost:8766
export CONTROL_TOKEN=tu-token

# Ejecutar
python3 app.py
# Dashboard en http://localhost:3010
```

---

## ⚙️ Configuración (`.env`)

| Variable | Default | Descripción |
|----------|---------|-------------|
| `SERVER_IP` | `192.168.0.250` | IP/hostname público para URLs de servicios |
| `DOCKER_PROXY_HOST` | — | `host:puerto` del proxy socket Docker solo-lectura |
| `CONTROL_URL` | `http://agents-control-api:8766` | Plano de control central de agentes |
| `CONTROL_TOKEN` | — | Token Bearer para API de control |
| `AGENT_LOG` | `/app/logs/agent.log` | Ruta log del agente sysadmin |
| `AGENT_INTERVAL` | `300` | Intervalo de chequeo del agente (segundos) |
| `PORT` | `3010` | Puerto de escucha del dashboard |

> **Seguridad:** Nunca commitees `.env`. El repo incluye `.env.example` solo con placeholders. Todos los secretos (tokens, IPs, contraseñas) se quedan en tu entorno.

---

## 📡 Endpoints API

| Método | Ruta | Descripción |
|--------|------|-------------|
| `GET` | `/` | Dashboard HTML (HTMX + Tailwind) |
| `GET` | `/api/metrics` | Métricas sistema (CPU, RAM, disco, red, load, uptime) |
| `GET` | `/api/containers` | Todos los contenedores Docker (estado, stats, health) |
| `GET` | `/api/services` | Health checks de servicios registrados |
| `GET` | `/api/network` | I/O de red por interfaz |
| `GET` | `/api/agent-log` | Últimas N líneas del log del agente sysadmin |
| `WS` | `/ws/metrics` | Push métricas en vivo (intervalo 2s) |
| `POST` | `/api/containers/<name>/restart` | Reiniciar contenedor (solo agente en prod) |

**Ejemplo respuesta** (`/api/metrics`):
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

## 🤖 Agente Sysadmin Autónomo (`agent.py`)

Se ejecuta independientemente (servicio systemd o cron) cada 5 minutos:

```mermaid
flowchart TD
    START([Despertar agente]) --> CONTAINERS[Obtener todos contenedores\nvia proxy Docker]
    CONTAINERS --> CHECK_HEALTH{Alguno unhealthy\no down?}
    CHECK_HEALTH -- Sí --> RESTART[Reiniciar con\ncooldown 30 min]
    CHECK_HEALTH -- No --> DISK[Revisar uso disco]
    RESTART --> DISK
    DISK --> DISK_ALERT{>90%?}
    DISK_ALERT -- Sí --> LOG_ALERT[Log ALERTA CRÍTICA]
    DISK_ALERT -- No --> DISK_WARN{>80%?}
    DISK_WARN -- Sí --> LOG_WARN[Log WARNING]
    DISK_WARN -- No --> RAM[Revisar uso RAM]
    LOG_ALERT --> RAM
    LOG_WARN --> RAM
    RAM --> RAM_ALERT{>90%?}
    RAM_ALERT -- Sí --> LOG_RAM_ALERT[Log CRÍTICO]
    RAM_ALERT -- No --> RAM_WARN{>80%?}
    RAM_WARN -- Sí --> LOG_RAM_WARN[Log WARNING]
    RAM_WARN -- No --> LOG_OK[Log: Todo OK]
    LOG_RAM_ALERT --> LOG_OK
    LOG_RAM_WARN --> LOG_OK
    LOG_OK --> NOTIFY[Notificar via control API\nsi configurado]
    NOTIFY --> END([Dormir 5 min])
```

**Características:**
- **Auto-reinicio** contenedores unhealthy (respeta cooldown 30 min por contenedor)
- **Alertas disco** al 80% (WARN) y 90% (CRITICAL)
- **Alertas RAM** al 80% (WARN) y 90% (CRITICAL)
- **Logging estructurado** a `/app/logs/agent.log` (JSON-friendly)
- **Notificaciones** via `agents-control-api` (opcional)
- **Cero config** — funciona solo con `DOCKER_PROXY_HOST` seteado

---

## 🖼 Capturas (reales, desde servidor en producción)

| Dashboard — Métricas sistema | Contenedores — Estado vivo y controles |
|:--------------------------:|:-----------------------------------:|
| ![Dashboard](docs/screenshots/sysportal-dashboard.png) | ![Contenedores](docs/screenshots/sysportal-dashboard.png) |

| Servicios — Health checks | Red — I/O por interfaz |
|:------------------------:|:---------------------------:|
| ![Servicios](docs/screenshots/services.png) | ![Red](docs/screenshots/network.png) |

> Capturadas a 1440×900 desde el servidor real (puerto 3010). Ver `docs/screenshots/` para PNGs a tamaño completo.

---

## 🐳 Despliegue

### docker-compose (producción)

```yaml
# docker-compose.yml (no en repo — usa .env)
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

### systemd para agente (opcional, corre en host)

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

## 🔒 Notas de Seguridad

- **Socket Docker solo-lectura** — solo `docker-socket-proxy` toca `/var/run/docker.sock`; SysPortal obtiene una API filtrada, solo-lectura
- **Sin secretos en repo** — `.env.example` tiene placeholders; `.env` real está en gitignore
- **Token de control** — `CONTROL_TOKEN` protege el plano de control de agentes
- **AGPL-3.0** — si expones esto en red, debes ofrecer el código fuente
- **HTMX + Tailwind vía CDN** — sin build step, sin npm, sin riesgo supply-chain

---

## 📄 Licencia

**GNU Affero General Public License v3.0 (AGPL-3.0)**

Ver [LICENSE](LICENSE) para texto completo. Esta licencia exige que si ejecutas una versión modificada en red, ofrezcas el código fuente correspondiente a los usuarios.

---

## 👤 Contacto

Mihai Gabriel Laudoiu — mihai@laudoiu.com

---

## 📅 Origen

- **Inicio:** Junio 2026
- **Servidor:** 192.168.0.250 (home lab)
- **Estado:** Corriendo en producción (50+ contenedores monitorizados)

---

## Selector

[English](README.md) | [Español](README.es.md)