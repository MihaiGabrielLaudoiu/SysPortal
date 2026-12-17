#!/usr/bin/env python3
import os
if os.path.isdir("/host_proc"):
    import psutil
    psutil.PROCFS_PATH = "/host_proc"
"""
SysPortal — Server Control Dashboard
FastAPI Backend v3.0
"""
import os
import json
import subprocess
import psutil
import time
import socket
import re
import base64
import pathlib
import pymysql
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from fastapi import FastAPI, Request, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse

app = FastAPI(title="SysPortal")

LOG_AGENT = os.environ.get("AGENT_LOG_PATH", "/app/logs/agent.log")
LOG_DASH = os.environ.get("PORTAL_LOG_PATH", "/app/logs/portal.log")
# Default SERVER_IP is a documentation placeholder (TEST-NET-1, RFC 5737)
SERVER_IP = os.environ.get("SERVER_IP", "192.0.2.10")

# Docker via read-only socket proxy (no raw socket exposure)
DOCKER_ENV = dict(os.environ)
if os.environ.get("DOCKER_PROXY_HOST"):
    DOCKER_ENV["DOCKER_HOST"] = "tcp://" + os.environ["DOCKER_PROXY_HOST"]

CONTROL_URL = os.environ.get("CONTROL_URL", "http://control-api:8766")
CONTROL_TOKEN = os.environ.get("CONTROL_TOKEN", "")

# ──────────────── service catalog ────────────────


def _public(host, name, icon, group, container, path="/"):
    return {"name": name, "icon": icon, "group": group, "container": container,
            "url": f"https://{host}{path}", "health": {"type": "url", "url": f"https://{host}{path}"}}


def _local(port, name, icon, group, container, url=None):
    return {"name": name, "icon": icon, "group": group, "container": container,
            "url": url or f"http://{SERVER_IP}:{port}", "health": {"type": "tcp", "port": port}}


def _loopback(port, name, icon, group, container, cport=None):
    """Published only on 127.0.0.1 of host: checked via server IP.
    cport: actual port inside container, if different from host-published port
    (needed for direct check by container name)."""
    return {"name": name, "icon": icon, "group": group, "container": container,
            "url": None, "health": {"type": "tcp", "port": port, "cport": cport or port}}


def _container_only(name, icon, group, container):
    return {"name": name, "icon": icon, "group": group, "container": container,
            "url": None, "health": {"type": "container"}}


# Example catalog — replace with your own services via environment or config file
CATALOG = [
    # Public web (Cloudflare Tunnel) — replace with your domains
    _public("app.example.com", "Main App", "🏢", "web", "main-app"),
    _public("cloud.example.com", "Nextcloud", "☁️", "web", "nextcloud"),
    _public("media.example.com", "Media Server", "📚", "web", "media-proxy"),
    # Control panel
    _local(3010, "SysPortal", "⚡", "control", "sysportal", url=f"http://{SERVER_IP}:3010"),
    _local(3080, "Home Dashboard", "🏠", "control", "home-dashboard"),
    _local(3131, "Uptime Kuma", "📈", "control", "uptime-kuma"),
    _local(8200, "Duplicati", "💾", "control", "duplicati"),
    # Agents
    {"name": "Control API", "icon": "🎛️", "group": "agents", "container": "control-api",
     "url": None, "health": {"type": "http401", "port": 8766}},
    _loopback(3002, "OpenHands", "🤝", "agents", "openhands"),
    _loopback(5678, "n8n", "🔀", "agents", "n8n"),
    _loopback(6080, "Browser (noVNC)", "🌐", "agents", "browser"),
    _local(7456, "Open Design", "🎨", "agents", "open-design"),
    {"name": "Paperclip", "icon": "📎", "group": "agents", "container": "paperclip",
     "url": f"http://{SERVER_IP}:3100", "health": {"type": "tcp", "port": 3100, "host": "paperclip"}},
    _container_only("Agent 1", "🤖", "agents", "agent-1"),
    _container_only("Agent 2", "💰", "agents", "agent-2"),
    _container_only("Agent 3", "🛠️", "agents", "agent-3"),
    # Finance
    _loopback(8080, "Firefly III", "🔥", "finance", "firefly"),
    _container_only("Firefly Importer", "📥", "finance", "firefly-importer"),
    _container_only("Firefly DB", "🗄️", "finance", "firefly-db"),
    # Media
    _local(8085, "qBittorrent", "⬇️", "media", "qbittorrent"),
    _local(9696, "Prowlarr", "🔍", "media", "prowlarr"),
    _local(8787, "Readarr", "📖", "media", "readarr"),
    _loopback(8086, "Komf", "🏷️", "media", "komf", cport=8085),
    # Network & infra
    _local(8585, "AdGuard", "🛡️", "infra", "adguard"),
    _container_only("Cloudflare Tunnel", "🌍", "infra", "cloudflared"),
    _container_only("Tailscale", "🔗", "infra", "tailscale"),
    _container_only("Watchtower", "🔁", "infra", "watchtower"),
    _container_only("Socket Proxy", "🔌", "infra", "docker-socket-proxy"),
    _container_only("MariaDB", "🗄️", "infra", "mariadb"),
    _container_only("Redis", "⚡", "infra", "redis"),
]

GROUP_LABELS = {
    "web": "🌐 Public Web",
    "control": "🎛️ Control Panel",
    "agents": "🤖 Agents & AI",
    "finance": "💰 Finance",
    "media": "📥 Media",
    "infra": "🛡️ Network & Infra",
}


def log(msg):
    line = f"{datetime.now().isoformat()} | {msg}"
    with open(LOG_DASH, "a") as f:
        f.write(line + "\n")


def run_cmd(cmd, timeout=15, retries=1):
    # After a full stack reboot, Docker's embedded DNS resolution for container
    # hostnames (e.g. docker-socket-proxy) may take nearly the timeout on first
    # attempt; an immediate retry hits warm cache and prevents dashboard hangs.
    for attempt in range(retries + 1):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=DOCKER_ENV)
            return r.stdout.strip(), r.stderr.strip(), r.returncode
        except subprocess.TimeoutExpired as e:
            if attempt == retries:
                return "", str(e), 1
        except Exception as e:
            return "", str(e), 1


def _two_results(fn_a, fn_b):
    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(fn_a)
        b = fn_b()
    return a.result(), b

# ──────────────── service health ────────────────


def _tcp_check(port, host=None, timeout=1.5):
    host = host or SERVER_IP
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _http_check(url, timeout=4.0):
    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "SysPortal/3.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status < 500
    except urllib.error.HTTPError as e:
        return e.code < 500
    except Exception:
        return False


def _check(svc):
    h = svc.get("health", {})
    if h.get("type") == "http401":
        try:
            _http_check(f"http://{SERVER_IP}:{h['port']}/jobs/ping", timeout=3)
            return True  # 401 also counts as alive
        except Exception:
            return False
    if h.get("type") == "tcp":
        container = svc.get("container")
        if container and not h.get("host"):
            if _tcp_check(h.get("cport", h["port"]), container, timeout=1.0):
                return True
        return _tcp_check(h["port"], h.get("host"))
    if h.get("type") == "url":
        return _http_check(h["url"])
    return None  # health only by container


def _services_payload():
    containers = _containers_by_name()
    with ThreadPoolExecutor(max_workers=16) as pool:
        futures = {i: pool.submit(_check, s) for i, s in enumerate(CATALOG)}
        health = {i: f.result() for i, f in futures.items()}

    services = []
    for i, s in enumerate(CATALOG):
        c = containers.get(s["container"])
        running = bool(c) and c["running"]
        up = running and health[i] is not False
        services.append({**s, "up": up, "running": running,
                         "state": c["state"] if c else "missing",
                         "status": c["status"] if c else "not found"})
    return {"services": services, "groups": GROUP_LABELS}


def _containers_by_name():
    out, err, code = run_cmd(["docker", "ps", "-a", "--format", "{{json .}}"])
    if code != 0:
        return {}
    by = {}
    for line in out.split("\n"):
        line = line.strip()
        if not line:
            continue
        try:
            c = json.loads(line)
        except ValueError:
            continue
        name = c.get("Names") or c.get("Name") or "?"
        status = c.get("Status") or c.get("State") or ""
        by[name] = {"name": name, "status": status, "running": status.lower().startswith("up"),
                    "state": c.get("State") or ("running" if status.lower().startswith("up") else "exited")}
    return by


# Ports that are expected to be open on LAN (excluded from warning)
LAN_OK_PORTS = {
    53, 3010, 3080, 3131, 7575, 8085, 8200, 8585, 8787, 9696, 25600, 4443,
    18789, 8766, 8, 3030,
    # Add your expected ports here via environment if needed
}

# ──────────────── API: system ────────────────


@app.get("/api/health")
def health():
    return {"status": "ok", "time": datetime.now().isoformat(), "version": "3.0"}


def _read_text(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


@app.get("/api/metrics")
def metrics():
    cpu_val, mem = _two_results(
        lambda: psutil.cpu_percent(interval=0.5),
        lambda: psutil.virtual_memory()._asdict(),
    )
    disk = psutil.disk_usage("/")._asdict()
    net = psutil.net_io_counters()
    temp = None
    try:
        for _, entries in psutil.sensors_temperatures().items():
            for e in entries:
                if e.current:
                    temp = round(e.current, 1)
                    break
            if temp:
                break
    except Exception:
        pass
    # Uptime and load from real host (container in own PID namespace)
    uptime = load = None
    up = _read_text("/host_proc/uptime")
    if up:
        try:
            secs = float(up.split()[0])
            uptime = time.time() - secs
        except (ValueError, IndexError):
            pass
    dmesg = os.access("/host_proc/kmsg", os.R_OK)
    la = _read_text("/host_proc/loadavg")
    if la:
        load = [float(x) for x in la.split()[:3]]
    if load is None:
        load = list(os.getloadavg())
    if uptime is None:
        uptime = time.time() - psutil.boot_time()
    return {
        "cpu": cpu_val,
        "memory": {k: v for k, v in mem.items() if k != "percent"},
        "memory_percent": mem.get("percent", 0),
        "disk": disk,
        "net": {"bytes_sent": net.bytes_sent, "bytes_recv": net.bytes_recv},
        "temp": temp,
        "load": load,
        "boot": uptime,
        "processes": len(psutil.pids()),
        "conntrack": _conntrack(),
        "kmsg": dmesg,
    }


def _lan_ports():
    """Ports in LISTEN on host, to warn about services accessible from LAN."""
    ports = set()
    try:
        with open("/host_proc/net/tcp") as f:
            for line in f.read().splitlines()[1:]:
                parts = line.split()
                if len(parts) < 4 or parts[3] != "0A":
                    continue
                local = parts[1]
                port = int(local.split(":")[1], 16)
                if _bind_all(local):
                    ports.add(port)
    except OSError:
        return None
    return sorted(ports)


def _bind_all(local):
    ip = local.split(":")[0].upper()
    if ip in ("00000000", "0100007F"):
        return ip == "00000000"
    # IPv6: 32 hex chars, :: = 0000...0
    if len(ip) == 32:
        try:
            addr = bytes.fromhex(ip)
        except ValueError:
            return False
        # ::1 = loopback
        if addr == b"\x00" * 15 + b"\x01":
            return False
        return addr == b"\x00" * 16
    return False


def _conntrack():
    cur = _read_text("/host_proc/sys/net/netfilter/nf_conntrack_count")
    maxc = _read_text("/host_proc/sys/net/netfilter/nf_conntrack_max")
    try:
        return {"used": int(cur), "max": int(maxc)} if cur and maxc else None
    except ValueError:
        return None


@app.get("/api/network")
def network():
    c = psutil.net_io_counters()
    return {"bytes_sent": c.bytes_sent, "bytes_recv": c.bytes_recv,
            "packets_sent": c.packets_sent, "packets_recv": c.packets_recv,
            "errin": c.errin, "errout": c.errout}


@app.get("/api/processes")
def processes():
    procs = []
    for p in psutil.process_iter(['pid', 'name', 'cpu_percent', 'memory_percent', 'memory_info', 'username']):
        try:
            procs.append({
                "pid": p.info['pid'],
                "name": (p.info['name'] or "?")[:24],
                "cpu": p.info['cpu_percent'] or 0.0,
                "mem_pct": p.info['memory_percent'] or 0.0,
                "mem_rss": p.info['memory_info'].rss if p.info['memory_info'] else 0,
                "user": p.info['username'] or '-',
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    procs.sort(key=lambda x: x["cpu"], reverse=True)
    return {"processes": procs[:20]}

# ──────────────── API: services & alerts ────────────────


@app.get("/api/services")
def services():
    return _services_payload()


@app.get("/api/alerts")
def alerts():
    """All checks in one call (header badge + home panel)."""
    svc = _services_payload()
    bad = [s for s in svc["services"] if not s["up"]]
    m = metrics()
    warnings = []
    if m["disk"]["percent"] > 85:
        warnings.append(f"Disk at {m['disk']['percent']}%")
    if m["memory_percent"] > 90:
        warnings.append(f"RAM at {m['memory_percent']:.0f}%")
    if m["conntrack"] and m["conntrack"]["max"] and m["conntrack"]["used"] / m["conntrack"]["max"] > 0.9:
        warnings.append(f"Conntrack at {100 * m['conntrack']['used'] / m['conntrack']['max']:.0f}%")
    exposed = _lan_ports()
    if exposed is not None:
        for port in exposed:
            if port not in LAN_OK_PORTS:
                warnings.append(f"Port {port} exposed on LAN without UFW rule")
    c = _containers_by_name()
    unhealthy = [n for n, v in c.items() if "unhealthy" in v["status"].lower()]
    down = [n for n, v in c.items() if not v["running"]]
    return {"metrics": m, "services_down": bad, "warnings": warnings, "lan_exposed": exposed or [],
            "containers_unhealthy": unhealthy, "containers_down": down,
            "containers_total": len(c), "containers_up": len(c) - len(down)}

# ──────────────── API: containers ────────────────


def _container_full(name):
    out, err, code = run_cmd(["docker", "inspect", name])
    if code != 0:
        return None
    try:
        data = json.loads(out)
        return data[0] if data else None
    except ValueError:
        return None


def _rule_texts(rule):
    """Translate a ufw rule `-j` to readable target/action/source."""
    def grab(flag):
        m = re.search(rf"-{flag} ([^\s]+(?:/[^\s]+)?)", rule)
        return m.group(1) if m else ""
    proto = grab("p")
    to = grab("d") or "any"
    if proto and not to.endswith(tuple("/:")) and ":" not in to:
        to += "/" + proto
    return to, ("ALLOW" if grab("j") == "ACCEPT" else grab("j").upper() or "?"), grab("s") or "any"


def _forward_labels(container):
    labels = (container or {}).get("Config", {}).get("Labels") or {}
    project = labels.get("com.docker.compose.project")
    service = labels.get("com.docker.compose.service")
    return {"project": project, "service": service}


@app.get("/api/containers")
def containers():
    out, err, code = run_cmd(["docker", "ps", "-a", "--format", "{{json .}}"])
    if code != 0:
        return JSONResponse({"error": err or "docker not responding"}, 500)
    items = []
    for line in out.split("\n"):
        line = line.strip()
        if not line:
            continue
        try:
            items.append(json.loads(line))
        except ValueError:
            continue
    return {"containers": items}


def _known_container(name):
    return name in _containers_by_name()


def _guard(name):
    if not _known_container(name):
        raise HTTPException(404, f"container {name} not found")


@app.get("/api/container/{name}")
def container_info(name: str):
    _guard(name)
    c = _container_full(name)
    if not c:
        raise HTTPException(404, "no data")

    mounts = [
        {"source": m.get("Source"), "dest": m.get("Destination"), "rw": m.get("RW")}
        for m in (c.get("Mounts") or [])
    ]
    nets = {n: v.get("IPAddress") for n, v in ((c.get("NetworkSettings") or {}).get("Networks") or {}).items()}
    return {
        "name": name,
        "image": (c.get("Config") or {}).get("Image"),
        "state": (c.get("State") or {}).get("Status"),
        "health": ((c.get("State") or {}).get("Health") or {}).get("Status"),
        "started": (c.get("State") or {}).get("StartedAt"),
        "restart": (c.get("State") or {}).get("RestartCount"),
        "restart_policy": (c.get("HostConfig") or {}).get("RestartPolicy", {}).get("Name"),
        "env": [e for e in ((c.get("Config") or {}).get("Env") or []) if not any(
            k in e.split("=")[0].upper() for k in ("TOKEN", "PASSWORD", "SECRET", "KEY"))],
        "labels": _forward_labels(c),
        "networks": nets,
        "mounts": mounts,
        "ports": (c.get("NetworkSettings") or {}).get("Ports"),
        **_forward_labels(c),
    }


def _action(name, cmd, timeout=45):
    _guard(name)
    out, err, code = run_cmd(cmd, timeout=timeout)
    log(f"{cmd[1].upper()} {name} | code={code} {err[:200]}".strip())
    if code == 0:
        return {"status": "ok", "message": f"{name} {cmd[1]}"}
    return JSONResponse({"status": "error", "message": err or "Error"}, 500)


@app.post("/api/container/{name}/stop")
def container_stop(name: str):
    return _action(name, ["docker", "stop", name], 30)


@app.post("/api/container/{name}/start")
def container_start(name: str):
    return _action(name, ["docker", "start", name], 45)


@app.post("/api/container/{name}/restart")
def container_restart(name: str):
    return _action(name, ["docker", "restart", name], 60)


@app.post("/api/container/{name}/remove")
def container_remove(name: str):
    """Remove only stopped containers: compose scripts can recreate them."""
    info = _container_full(name)
    if info and (info.get("State") or {}).get("Running"):
        raise HTTPException(409, "Stop container before removing")
    body = _forward_labels(info)
    out, err, code = run_cmd(["docker", "rm", name], timeout=30)
    log(f"REMOVE {name} ({body.get('project')}/{body.get('service')}) | code={code} {err[:200]}".strip())
    if code == 0:
        return {"status": "ok", "message": f"{name} removed", **body}
    return JSONResponse({"status": "error", "message": err or "Error"}, 500)


@app.get("/api/container/{name}/stats")
def container_stats(name: str):
    _guard(name)
    out, err, code = run_cmd(["docker", "stats", "--no-stream", "--format", "{{json .}}", name], timeout=20)
    if code == 0 and out:
        try:
            return json.loads(out.splitlines()[0])
        except ValueError:
            pass
    return {"error": err or "no stats"}


@app.get("/api/container/{name}/logs")
def container_logs(name: str, lines: int = 100):
    _guard(name)
    out, err, code = run_cmd(["docker", "logs", "--tail", str(min(max(lines, 1), 2000)), name], 20)
    text = "\n".join(x for x in (out, err) if x)
    return {"name": name, "logs": text.split("\n") if text else ["(no output)"]}


@app.get("/api/container/{name}/logs/stream")
def container_logs_stream(name: str, lines: int = 100):
    _guard(name)
    return StreamingResponse(_log_generator(name, lines), media_type="text/event-stream")


def _log_generator(name, lines):
    cmd = ["docker", "logs", "--follow", "--tail", str(min(max(lines, 1), 2000)), name]
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, bufsize=1, env=DOCKER_ENV)
    except Exception as e:
        yield f"data: ERROR: {e}\n\n"
        return
    try:
        while True:
            line = proc.stdout.readline()
            if not line:
                if proc.poll() is not None:
                    break
                time.sleep(0.3)
                continue
            yield "data: " + line.rstrip("\n").replace("\n", " ") + "\n\n"
    finally:
        proc.kill()

# ──────────────── API: system logs ────────────────


@app.get("/api/system/logs")
def system_logs(lines: int = 50):
    """journalctl only exists on host (via SSH if key); if not, clear notice."""
    target = os.environ.get("HOST_SSH_TARGET")
    key = os.environ.get("HOST_SSH_KEY")
    if not target:
        return {"logs": ["(host journalctl not configured: set HOST_SSH_TARGET/HOST_SSH_KEY)"]}
    n = str(min(max(lines, 1), 2000))
    cmd = ["ssh", "-o", "BatchMode=yes"]
    if key:
        cmd += ["-i", key]
    if os.environ.get("HOST_SSH_KNOWN_HOSTS"):
        cmd += ["-o", "UserKnownHostsFile=" + os.environ["HOST_SSH_KNOWN_HOSTS"]]
    cmd += [target, "journalctl --no-pager -n " + n]
    out, err, code = run_cmd(cmd, timeout=20)
    return {"logs": (out or err or "no output").split("\n")}


@app.get("/api/agent/logs")
def agent_logs(lines: int = 50):
    try:
        with open(LOG_AGENT) as f:
            return {"logs": [line.rstrip("\n") for line in f.readlines()[-lines:]]}
    except FileNotFoundError:
        return {"logs": []}

# ──────────────── API: agents ────────────────


def control_get(path, timeout=5):
    req = urllib.request.Request(f"{CONTROL_URL}{path}",
                                 headers={"Authorization": f"Bearer {CONTROL_TOKEN}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read().decode()
        return json.loads(body) if body else {}


AGENT_ACTIONS = {
    "status":     {"label": "Status",    "args": []},
    "notify":     {"label": "Notify",    "args": ["text"]},
    "screenshot": {"label": "Screenshot", "args": []},
    "systemd":    {"label": "Systemd",   "args": ["command"]},
}


@app.get("/api/agents")
def agents():
    containers = _containers_by_name()
    api_ok, api_err = True, None
    try:
        control_get("/jobs/ping", timeout=3)
    except urllib.error.HTTPError as e:
        # 404 = API responds and authenticates; 401 = token mismatch
        api_ok = e.code == 404
        api_err = None if api_ok else f"HTTP {e.code}: CONTROL_TOKEN mismatch between portal and control API"
    except Exception as e:
        api_ok, api_err = False, f"{type(e).__name__}: {e}"
    pending = None
    try:
        pending = control_get("/jobs/next", timeout=3) or None
    except Exception:
        pass
    return {"control_api": {"up": api_ok, "url": CONTROL_URL, "error": api_err},
            "actions": AGENT_ACTIONS, "containers": containers, "pending_job": pending}


@app.post("/api/agents/run")
async def agents_run(request: Request):
    body = await request.json()
    kind = body.get("kind", "")
    args = body.get("args", {}) or {}
    if kind not in AGENT_ACTIONS:
        raise HTTPException(400, "kind not allowed")
    req = urllib.request.Request(
        f"{CONTROL_URL}/jobs",
        data=json.dumps({"kind": kind, "args": args}).encode(),
        headers={"Authorization": f"Bearer {CONTROL_TOKEN}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            job = json.loads(r.read().decode())
    except Exception as e:
        log(f"AGENT {kind} | error: {e}")
        return JSONResponse({"status": "error", "message": f"Control API not responding: {e}"}, 502)
    log(f"AGENT {kind} | job={job.get('id')}")
    return {"status": "ok", "job": job}


@app.get("/api/agents/jobs/{job_id}")
def agent_job(job_id: str):
    if not job_id.isalnum():
        raise HTTPException(400, "invalid id")
    try:
        return control_get(f"/jobs/{job_id}")
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e)}, 502)

# ──────────────── API: backups (Duplicati) ────────────────


BACKUP_DIR = os.environ.get("BACKUP_DIR", "/backups/home-user")


@app.get("/api/backups")
def backups():
    if not os.path.isdir(BACKUP_DIR):
        return {"available": False, "error": "backup volume not mounted"}
    files = []
    total = 0
    try:
        for entry in os.scandir(BACKUP_DIR):
            if not entry.is_file():
                continue
            st = entry.stat()
            total += st.st_size
            files.append({"name": entry.name, "size": st.st_size, "mtime": st.st_mtime})
    except OSError as e:
        return {"available": False, "error": str(e)}
    dlists = sorted((f for f in files if f["name"].endswith(".dlist.zip.aes")), key=lambda f: f["mtime"])
    last = max((f["mtime"] for f in files), default=None)
    chain = []
    for idx, d in enumerate(dlists[-14:]):
        prev = dlists[idx - 1]["mtime"] if idx else 0
        size = sum(f["size"] for f in files if prev < f["mtime"] <= d["mtime"]) or d["size"]
        chain.append({"time": d["mtime"], "size": size})
    age_h = (time.time() - last) / 3600 if last else None
    return {
        "available": True,
        "total_files": len(files),
        "total_size": total,
        "last_backup": last,
        "last_age_hours": age_h,
        "dlist_count": len(dlists),
        "history": chain[::-1],
        "stale": bool(age_h is None or age_h > 26),
    }

# ──────────────── API: diagnostics (container/net/tunnel) ────────────────


def _port_matcher():
    """Ports published in this container and those seen by portal."""
    me = os.environ.get("SELF_CONTAINER_NAME", "sysportal")
    out, _, code = run_cmd(["docker", "inspect", me], timeout=10)
    own = set()
    if code == 0:
        try:
            data = json.loads(out)[0]
            for cport, binds in ((data.get("NetworkSettings") or {}).get("Ports") or {}).items():
                for b in binds or []:
                    own.add(int(b.get("HostPort")))
        except (ValueError, IndexError, TypeError):
            pass
    return own


def _listening_ports():
    ports = {}
    try:
        with open("/host_proc/net/tcp") as f:
            for line in f.read().splitlines()[1:]:
                parts = line.split()
                if len(parts) < 4 or parts[3] != "0A":
                    continue
                ports.setdefault(int(parts[1].split(":")[1], 16), _bind_all(parts[1]))
    except OSError:
        return None
    return ports


def _ufw_snapshot():
    try:
        with open(FIREWALL_SNAPSHOT) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _docker_context():
    out, err, code = run_cmd(["docker", "context", "ls"], timeout=10)
    current = None
    if code == 0:
        for line in out.splitlines():
            if "*" in line:
                current = line.replace("*", "").split()[0]
    return {"ok": code == 0, "current": current, "error": err or None}


def _tunnel_hosts():
    """Hostnames the tunnel will serve per local config (and if on remote hop)."""
    path = os.environ.get("PROXY_CONFIG", "/etc/cloudflared/config/config.yml")
    result = {"config": path, "local": [], "remote": [], "missing_remote": [], "error": None}
    try:
        with open(path) as f:
            text = f.read()
    except OSError:
        result["error"] = "tunnel config not mounted"
        return result
    current = None
    for line in text.splitlines():
        line = line.split("#", 1)[0].rstrip()
        if line.startswith("  - hostname:"):
            current = {"hostname": line.split(":", 1)[1].strip(), "service": None}
            result["local"].append(current)
        elif line.startswith("    service:") and current is not None:
            current["service"] = line.split(":", 1)[1].strip()
            current = None
    return result


def _tunnel_remote():
    """Hostnames the remote tunnel has active (cloudflared logs, latest config)."""
    out, _, code = run_cmd(["docker", "logs", "cloudflared", "--tail", "200"], timeout=10)
    if code != 0:
        return None, "no access to cloudflared logs"
    last = None
    for line in out.splitlines():
        if "Updated to new configuration config=" in line:
            dump = line.split("config=", 1)[1]
            dump = dump.split(' version=')[0]
            try:
                last = json.loads(json.loads(dump))
            except ValueError:
                continue
    if last is None:
        return None, "no remote config in logs"
    names = [r.get("hostname") for r in last.get("ingress", []) if r.get("hostname")]
    return names, None


def _compose_stacks():
    containers = _containers_by_name()
    projects = {}
    for name in containers:
        info = _container_full(name)
        labels = _forward_labels(info)
        proj = labels.get("project")
        if proj:
            projects.setdefault(proj, {"project": proj, "service": labels.get("service"), "running": 0, "total": 0})
            projects[proj]["total"] += 1
            if containers[name]["running"]:
                projects[proj]["running"] += 1
    return sorted(projects.values(), key=lambda x: x["project"])


def _backup_age():
    try:
        mtimes = [e.stat().st_mtime for e in os.scandir(BACKUP_DIR) if e.name.endswith(".dlist.zip.aes")]
    except OSError:
        return None
    return round((time.time() - max(mtimes)) / 3600, 1) if mtimes else None


@app.get("/api/system-diagnostics")
def system_diagnostics():
    docker_ctx = _docker_context()
    listening = _listening_ports()
    own = _port_matcher()
    snapshot = _ufw_snapshot()
    allowed = set()
    for rule in (snapshot or {}).get("rules", []):
        m = re.match(r"^(\d+)", rule.get("to", ""))
        if m:
            allowed.add(int(m.group(1)))
    exposed = []
    if listening is not None:
        for port, public in sorted(listening.items()):
            if not public or port in own:
                continue
            if snapshot and port in allowed:
                continue
            exposed.append({"port": port, "ufw": False, "self": False})
    tunnel = _tunnel_hosts()
    remote, remote_err = _tunnel_remote()
    if remote is not None:
        tunnel["remote"] = remote
        local_names = [h["hostname"] for h in tunnel["local"]]
        tunnel["missing_remote"] = [h for h in local_names if h not in remote]
    else:
        tunnel["error"] = remote_err
    return {
        "docker": docker_ctx,
        "conntrack": _conntrack(),
        "exposed_ports": exposed,
        "tunnel": tunnel,
        "stacks": _compose_stacks(),
        "backups_volume": os.path.isdir(BACKUP_DIR),
        "journal_ssh": os.path.exists("/usr/bin/ssh"),
        "backup_age_hours": _backup_age(),
    }

# ──────────────── API: firewall (host snapshot) ────────────────


FIREWALL_SNAPSHOT = os.environ.get("FIREWALL_SNAPSHOT_PATH", "/app/data/firewall.json")


@app.get("/api/firewall")
def firewall():
    """UFW needs root; host dumps it via bin/portal-firewall-snapshot.sh (cron every 10 min)."""
    try:
        with open(FIREWALL_SNAPSHOT) as f:
            snap = json.load(f)
    except (OSError, ValueError):
        return {"available": False, "error": "no snapshot: bin/portal-firewall-snapshot.sh hasn't run"}
    snap["age_minutes"] = (time.time() - snap.get("ts", 0)) / 60
    return snap

# ──────────────── API: pisos (daily search) ────────────────


@app.get("/api/pisos")
def pisos():
    try:
        with open(os.environ.get("PISOS_DATA_PATH", "/app/data/pisos.json")) as f:
            return json.load(f)
    except Exception:
        return {"updated": None, "pisos": [], "habitaciones": []}

# ──────────────── Widget: Media & Downloads ────────────────

# === Widget "Media & Downloads" — drop-in for app.py ===
# No new imports needed: uses urllib.request / json already imported in app.py.
# Paste below where other @app.get routes are.


QBIT_URL = os.environ.get("QBIT_URL", "http://qbittorrent:8085")
PROWLARR_URL = os.environ.get("PROWLARR_URL", "http://prowlarr:9696")
PROWLARR_KEY = os.environ.get("PROWLARR_KEY", "")
READARR_URL = os.environ.get("READARR_URL", "http://readarr:8787")
READARR_KEY = os.environ.get("READARR_KEY", "")
KOMGA_URL = os.environ.get("KOMGA_URL", "http://komga:25600")
KOMGA_API_KEY = os.environ.get("KOMGA_API_KEY", "")
KOMGA_USER = os.environ.get("KOMGA_USER", "")
KOMGA_PASS = os.environ.get("KOMGA_PASS", "")


def _media_fetch_json(url, headers=None, timeout=4):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _media_downloads():
    try:
        info = _media_fetch_json(f"{QBIT_URL}/api/v2/transfer/info")
        raw_torrents = _media_fetch_json(f"{QBIT_URL}/api/v2/torrents/info")
        active_states = {
            "downloading", "stalledDL", "metaDL", "forcedDL", "checkingDL",
            "uploading", "stalledUP", "forcedUP", "checkingUP",
        }
        active = [t for t in raw_torrents if t.get("state") in active_states]
        torrents = [
            {
                "name": t.get("name", ""),
                "progress": t.get("progress", 0),
                "state": t.get("state", ""),
                "dlspeed": t.get("dlspeed", 0),
                "upspeed": t.get("upspeed", 0),
                "ratio": t.get("ratio", 0),
            }
            for t in sorted(active, key=lambda t: t.get("dlspeed", 0), reverse=True)[:25]
        ]
        return {
            "available": True,
            "dl_speed": info.get("dl_info_speed", 0),
            "up_speed": info.get("up_info_speed", 0),
            "dl_total": info.get("dl_info_data", 0),
            "up_total": info.get("up_info_data", 0),
            "torrents_total": len(raw_torrents),
            "torrents_active": len(active),
            "torrents": torrents,
        }
    except Exception as e:
        return {"available": False, "error": str(e)}


def _media_prowlarr():
    try:
        headers = {"X-Api-Key": PROWLARR_KEY}
        indexers = _media_fetch_json(f"{PROWLARR_URL}/api/v1/indexer", headers)
        try:
            health = _media_fetch_json(f"{PROWLARR_URL}/api/v1/health", headers)
        except Exception:
            health = []
        enabled = sum(1 for i in indexers if i.get("enable"))
        return {
            "available": True,
            "indexers_enabled": enabled,
            "indexers_total": len(indexers),
            "health_issues": len(health),
        }
    except Exception as e:
        return {"available": False, "error": str(e)}


def _media_readarr():
    try:
        headers = {"X-Api-Key": READARR_KEY}
        queue = _media_fetch_json(f"{READARR_URL}/api/v1/queue", headers)
        missing = _media_fetch_json(f"{READARR_URL}/api/v1/wanted/missing?pageSize=1", headers)
        books = _media_fetch_json(f"{READARR_URL}/api/v1/book", headers)
        return {
            "available": True,
            "queue": queue.get("totalRecords", 0),
            "missing": missing.get("totalRecords", 0),
            "library": len(books) if isinstance(books, list) else 0,
        }
    except Exception as e:
        return {"available": False, "error": str(e)}


def _media_komga():
    try:
        headers = {}
        if KOMGA_API_KEY:
            headers["X-API-Key"] = KOMGA_API_KEY
        elif KOMGA_USER and KOMGA_PASS:
            basic = base64.b64encode(f"{KOMGA_USER}:{KOMGA_PASS}".encode()).decode()
            headers["Authorization"] = "Basic " + basic
        series = _media_fetch_json(f"{KOMGA_URL}/api/v1/series?size=1", headers)
        books = _media_fetch_json(f"{KOMGA_URL}/api/v1/books?size=1", headers)
        return {
            "available": True,
            "series": series.get("totalElements", 0),
            "books": books.get("totalElements", 0),
        }
    except Exception as e:
        # Komga may require auth we don't have (401/403) or redirect (301);
        # degrade without breaking rest of widget.
        return {"available": False, "error": str(e)}


@app.get("/api/media")
def media():
    return {
        "downloads": _media_downloads(),
        "prowlarr": _media_prowlarr(),
        "readarr": _media_readarr(),
        "komga": _media_komga(),
    }

# ──────────────── Widget: Health & Updates ────────────────

# Drop-in for app.py. No new imports: uses re, json, subprocess
# (already imported above) and existing helpers run_cmd, DOCKER_ENV,
# _container_full, _two_results.
#
# Paste alongside other @app.get(...) routes. Does not replace anything.


_SALUD_HEALTH_RE = re.compile(r"\((unhealthy|healthy|health: starting)\)", re.I)
_SALUD_WT_DISABLE_RE = re.compile(r"not named one of (.+?), using enable label")
_SALUD_WT_SESSION_RE = re.compile(r"Session done.*Updated=(\d+).*Failed=(\d+)", re.I)
_SALUD_WT_NEXTRUN_RE = re.compile(r"Scheduling first run:\s*([0-9T:+\- ]+?)(?:\s+[A-Z]{2,5})?\"?\s*$")
_SALUD_WT_TIME_RE = re.compile(r'time="([^"]+)"')


def _salud_containers():
    """Containers that are down (exited) or unhealthy. Does not distinguish
    one-shot jobs (no reliable way to detect via `docker ps`); any
    non-running container is reported as potential problem."""
    try:
        out, err, code = run_cmd(["docker", "ps", "-a", "--format", "{{json .}}"], timeout=15)
        if code != 0:
            return {"available": False, "error": err or "docker not responding"}
        total = running = stopped = unhealthy = 0
        problems = []
        for line in out.split("\n"):
            line = line.strip()
            if not line:
                continue
            try:
                c = json.loads(line)
            except ValueError:
                continue
            name = c.get("Names") or c.get("Name") or "?"
            state = (c.get("State") or "").lower()
            status = c.get("Status") or ""
            is_running = state == "running"
            total += 1
            if is_running:
                running += 1
            else:
                stopped += 1
            m = _SALUD_HEALTH_RE.search(status)
            health = m.group(1).lower() if m else None
            if health == "unhealthy":
                unhealthy += 1
                problems.append({"name": name, "state": state, "health": health, "status": status})
            elif not is_running:
                problems.append({"name": name, "state": state, "health": health, "status": status})
        return {"available": True, "total": total, "running": running, "stopped": stopped,
                "unhealthy": unhealthy, "problems": problems}
    except Exception as e:
        return {"available": False, "error": str(e)}


def _salud_watchtower():
    """Watchtower state: last completed session (if any), next scheduled run,
    monitor-only mode, and list of containers excluded from auto-update
    (WATCHTOWER_DISABLE_CONTAINERS, or log line equivalent if env unavailable)."""
    try:
        out, err, code = run_cmd(["docker", "logs", "--tail", "500", "watchtower"], timeout=15)
        if code != 0:
            return {"available": False, "error": err or "no watchtower logs"}
        lines = (out + "\n" + err).strip().split("\n")

        last_run = None
        updated_last = 0
        for line in lines:
            m = _SALUD_WT_SESSION_RE.search(line)
            if m:
                tmatch = _SALUD_WT_TIME_RE.match(line)
                last_run = tmatch.group(1) if tmatch else None
                updated_last = int(m.group(1))

        next_run = None
        for line in reversed(lines):
            m = _SALUD_WT_NEXTRUN_RE.search(line)
            if m:
                next_run = m.group(1).strip()
                break

        monitor_only = None
        excluded = []
        c = _container_full("watchtower")
        if c:
            env = (c.get("Config") or {}).get("Env") or []
            for e in env:
                if e.startswith("WATCHTOWER_DISABLE_CONTAINERS="):
                    excluded = [x for x in e.split("=", 1)[1].split(",") if x]
                if e.startswith("WATCHTOWER_MONITOR_ONLY="):
                    monitor_only = e.split("=", 1)[1].strip().lower() == "true"

        if not excluded:
            for line in lines:
                m = _SALUD_WT_DISABLE_RE.search(line)
                if m:
                    excluded = re.findall(r'"([^"]+)"', m.group(1))
                    break

        all_containers = _containers_by_name()
        monitored = max(len(all_containers) - len(excluded), 0) if all_containers else None

        return {
            "available": True,
            "last_run": last_run,
            "updated_last": updated_last,
            "monitor_only": monitor_only,
            "next_run": next_run,
            "monitored": monitored,
            "excluded": excluded,
        }
    except Exception as e:
        return {"available": False, "error": str(e)}


@app.get("/api/salud")
def salud():
    containers, watchtower = _two_results(_salud_containers, _salud_watchtower)
    return {"containers": containers, "watchtower": watchtower}

# ──────────────── Widget: AdGuard DNS ────────────────

# Extra imports needed (add at top of app.py if not already):
# import base64


_ADGUARD_URL = os.environ.get("ADGUARD_URL", "http://adguard:80")
_ADGUARD_USER = os.environ.get("ADGUARD_USER", "dashboard")
_ADGUARD_PASS = os.environ.get("ADGUARD_PASS", "")


def _adguard_get(path):
    token = base64.b64encode(f"{_ADGUARD_USER}:{_ADGUARD_PASS}".encode()).decode()
    req = urllib.request.Request(
        _ADGUARD_URL + path,
        headers={"Authorization": f"Basic {token}"},
    )
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read().decode())


def _dns_top(lst, key_name, limit):
    """AdGuard returns lists of single-pair dicts {domain/ip: count}."""
    out = []
    for item in (lst or [])[:limit]:
        if isinstance(item, dict):
            for k, v in item.items():
                out.append({key_name: k, "count": v})
    return out[:limit]


def _dns_payload():
    try:
        stats = _adguard_get("/control/stats")
        status = _adguard_get("/control/status")

        queries = stats.get("num_dns_queries", 0) or 0
        blocked = stats.get("num_blocked_filtering", 0) or 0
        blocked_pct = round(blocked / queries * 100, 1) if queries else 0.0

        return {
            "available": True,
            "protection_enabled": bool(status.get("protection_enabled")),
            "queries": queries,
            "blocked": blocked,
            "blocked_pct": blocked_pct,
            "avg_ms": round(float(stats.get("avg_processing_time", 0) or 0) * 1000, 2),
            "top_blocked": _dns_top(stats.get("top_blocked_domains"), "domain", 8),
            "top_queried": _dns_top(stats.get("top_queried_domains"), "domain", 8),
            "top_clients": _dns_top(stats.get("top_clients"), "ip", 5),
        }
    except Exception as e:
        return {"available": False, "error": str(e)}


@app.get("/api/dns")
def dns():
    return _dns_payload()

# ──────────────── Widget: Finance (Firefly III) ────────────────


def _firefly_db_conn():
    return pymysql.connect(
        host=os.environ.get("FIREFLY_DB_HOST", "firefly-db"),
        port=int(os.environ.get("FIREFLY_DB_PORT", "3306")),
        user=os.environ.get("FIREFLY_DB_USER", "firefly"),
        password=os.environ.get("FIREFLY_DB_PASS", ""),
        database=os.environ.get("FIREFLY_DB_NAME", "firefly"),
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=5,
    )


def _finance_payload():
    try:
        conn = _firefly_db_conn()
    except Exception as e:
        return {"available": False, "error": f"connect: {e}"}

    try:
        with conn.cursor() as cur:
            # Net worth by asset account. Each journal has 2 rows in
            # `transactions` (source/dest); filtering by account_id=a.id
            # each journal contributes only ONE row for that account, so no
            # double counting here (verified against real data).
            cur.execute(
                """
                SELECT a.id AS id, a.name AS name,
                       COALESCE(SUM(t.amount), 0) AS balance
                FROM accounts a
                JOIN account_types at ON a.account_type_id = at.id
                LEFT JOIN transactions t
                       ON t.account_id = a.id AND t.deleted_at IS NULL
                LEFT JOIN transaction_journals tj
                       ON t.transaction_journal_id = tj.id AND tj.deleted_at IS NULL
                WHERE at.type = 'Asset account' AND a.deleted_at IS NULL
                GROUP BY a.id, a.name
                ORDER BY a.id
                """
            )
            accounts = [
                {"name": row["name"], "balance": float(row["balance"])}
                for row in cur.fetchall()
            ]
            net_worth = sum(acc["balance"] for acc in accounts)

            # Month expense: each Withdrawal journal has 2 rows in
            # transactions (one negative in source asset account, one
            # positive in expense destination). Summing without filtering
            # amount cancels to 0 (double count verified with real data:
            # Oct 2026 gave 0.00 without filter vs 621.08 filtering t.amount<0).
            # Use SUM(ABS(amount)) filtering t.amount<0 to keep only the
            # asset-account leg (one row per journal).
            cur.execute(
                """
                SELECT COALESCE(SUM(ABS(t.amount)), 0) AS total
                FROM transactions t
                JOIN transaction_journals tj ON t.transaction_journal_id = tj.id
                JOIN transaction_types tt ON tj.transaction_type_id = tt.id
                WHERE tt.type = 'Withdrawal'
                  AND tj.date >= DATE_FORMAT(NOW(), '%Y-%m-01')
                  AND t.amount < 0
                  AND t.deleted_at IS NULL
                  AND tj.deleted_at IS NULL
                """
            )
            month_expense = float(cur.fetchone()["total"])

            # Month income: same logic but for Deposit, keeping the positive
            # leg (destination asset account) to avoid double counting.
            cur.execute(
                """
                SELECT COALESCE(SUM(t.amount), 0) AS total
                FROM transactions t
                JOIN transaction_journals tj ON t.transaction_journal_id = tj.id
                JOIN transaction_types tt ON tj.transaction_type_id = tt.id
                WHERE tt.type = 'Deposit'
                  AND tj.date >= DATE_FORMAT(NOW(), '%Y-%m-01')
                  AND t.amount > 0
                  AND t.deleted_at IS NULL
                  AND tj.deleted_at IS NULL
                """
            )
            month_income = float(cur.fetchone()["total"])

            # Last 10 movements. Take the positive row of each journal
            # (only one, no double count) as representative amount.
            cur.execute(
                """
                SELECT tj.id AS id, tj.description AS description,
                       tj.date AS date, tt.type AS type,
                       (SELECT t2.amount FROM transactions t2
                         WHERE t2.transaction_journal_id = tj.id
                           AND t2.amount > 0 AND t2.deleted_at IS NULL
                         LIMIT 1) AS amount
                FROM transaction_journals tj
                JOIN transaction_types tt ON tj.transaction_type_id = tt.id
                WHERE tj.deleted_at IS NULL
                ORDER BY tj.date DESC, tj.id DESC
                LIMIT 10
                """
            )
            recent = [
                {
                    "desc": row["description"],
                    "date": row["date"].isoformat() if row["date"] else None,
                    "amount": float(row["amount"]) if row["amount"] is not None else 0.0,
                    "type": row["type"],
                }
                for row in cur.fetchall()
            ]

        return {
            "available": True,
            "net_worth": net_worth,
            "accounts": accounts,
            "month_expense": month_expense,
            "month_income": month_income,
            "currency": "EUR",
            "recent": recent,
        }
    except Exception as e:
        return {"available": False, "error": str(e)}
    finally:
        try:
            conn.close()
        except Exception:
            pass


@app.get("/api/finance")
def finance():
    return _finance_payload()

# ──────────────── static ────────────────


app.mount("/static", StaticFiles(directory=str(pathlib.Path(__file__).parent / "static")), name="static")


@app.get("/", response_class=HTMLResponse)
def index():
    with open(str(pathlib.Path(__file__).parent / "static" / "index.html")) as f:
        return f.read()


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "0.0.0.0")
    uvicorn.run(app, host=host, port=port)
