#!/usr/bin/env python3
"""
Sysadmin Automation Agent
Monitors containers, disk, RAM and takes automated actions.
"""

import os
import sys
import json
import subprocess
import psutil
import time
import base64
from datetime import datetime

LOG_FILE = os.getenv("AGENT_LOG", "/app/logs/agent.log")
CHECK_INTERVAL = int(os.getenv("AGENT_INTERVAL", "300"))  # 5 minutes
RESTART_COOLDOWN = 1800  # don't retry same container before 30 min
_restarted = {}

def log(msg: str, level="INFO"):
    line = f"{datetime.now().isoformat()} | {level:5} | {msg}"
    print(line)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")

def get_containers():
    try:
        r = subprocess.run(
            ["docker", "ps", "-a", "--format", "{{json .}}"],
            capture_output=True, text=True, timeout=15
        )
        out = []
        for line in r.stdout.strip().split("\n"):
            if line:
                out.append(json.loads(line))
        return out
    except Exception as e:
        log(f"Error reading containers: {e}", "ERROR")
        return []

def restart_container(name: str) -> bool:
    try:
        subprocess.run(["docker", "restart", name], check=True, timeout=60)
        log(f"Container restarted: {name}", "ACTION")
        return True
    except Exception as e:
        log(f"Failed to restart {name}: {e}", "ERROR")
        return False

def check_disk():
    disk = psutil.disk_usage("/")
    pct = disk.percent
    if pct > 90:
        log(f"CRITICAL ALERT: Disk at {pct}% — {disk.free // (1024**3)} GB free", "ALERT")
    elif pct > 80:
        log(f"ALERT: Disk at {pct}% — {disk.free // (1024**3)} GB free", "WARN")
    else:
        log(f"Disk OK: {pct}% used", "INFO")

def check_memory():
    mem = psutil.virtual_memory()
    if mem.percent > 90:
        log(f"CRITICAL ALERT: RAM at {mem.percent}%", "ALERT")
    elif mem.percent > 80:
        log(f"ALERT: RAM at {mem.percent}%", "WARN")
    else:
        log(f"RAM OK: {mem.percent}% used", "INFO")

def check_containers():
    containers = get_containers()
    unhealthy = []
    down = []

    for c in containers:
        name = c.get("Names") or c.get("names") or c.get("Name") or c.get("name") or "?"
        status = (c.get("Status") or c.get("State") or "").lower()

        if "unhealthy" in status:
            unhealthy.append(name)
        elif not status.startswith("up"):
            down.append(name)

    if unhealthy:
        log(f"Containers UNHEALTHY: {', '.join(unhealthy)}", "WARN")
        now = time.time()
        for name in unhealthy:
            if now - _restarted.get(name, 0) < RESTART_COOLDOWN:
                log(f"{name} unhealthy again; waiting for cooldown", "WARN")
                continue
            _restarted[name] = now
            if restart_container(name):
                notify(f"Container unhealthy, restarted: {name}")

    if down:
        log(f"Containers DOWN: {', '.join(down)}", "ALERT")

    if not unhealthy and not down:
        log("All containers OK", "INFO")

def notify(text: str) -> None:
    """Notify sysadmin bot (Telegram) via control API."""
    url = os.getenv("CONTROL_URL", "")
    token = os.getenv("CONTROL_TOKEN", "")
    if not url or not token:
        return
    try:
        import urllib.request
        req = urllib.request.Request(
            f"{url}/jobs",
            data=json.dumps({"kind": "notify", "args": {"text": text}}).encode(),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=8).read()
    except Exception as e:
        log(f"Failed to notify: {e}", "WARN")

def check_backup():
    """Alert if Duplicati hasn't generated a backup list in 26+ hours."""
    backup_dir = os.getenv("BACKUP_DIR", "/backups/home-user")
    dlists = []
    try:
        for entry in os.scandir(backup_dir):
            if entry.name.endswith(".dlist.zip.aes"):
                dlists.append(entry.stat().st_mtime)
    except OSError:
        log("Backup: volume not mounted, skipping", "WARN")
        return
    if not dlists:
        log("Backup: no backups yet", "ALERT")
        return
    hours = (time.time() - max(dlists)) / 3600
    if hours > 26:
        log(f"Backup OVERDUE: last one {hours:.1f} h ago", "ALERT")
        notify(f"💾 Duplicati backup overdue: last one {hours:.0f} h ago")
    else:
        log(f"Backup OK: last one {hours:.1f} h ago", "INFO")

def cleanup_docker():
    """Clean stopped containers, dangling images, orphan networks"""
    try:
        # Exited containers
        r = subprocess.run(
            ["docker", "ps", "-aq", "-f", "status=exited"],
            capture_output=True, text=True, timeout=10
        )
        ids = [x for x in r.stdout.strip().split("\n") if x]
        if ids:
            subprocess.run(["docker", "rm"] + ids, capture_output=True, timeout=30)
            log(f"Cleaned {len(ids)} stopped containers", "ACTION")

        # Dangling images
        r = subprocess.run(
            ["docker", "images", "-q", "-f", "dangling=true"],
            capture_output=True, text=True, timeout=10
        )
        ids = [x for x in r.stdout.strip().split("\n") if x]
        if ids:
            subprocess.run(["docker", "rmi"] + ids, capture_output=True, timeout=30)
            log(f"Cleaned {len(ids)} dangling images", "ACTION")
    except Exception as e:
        log(f"Error in cleanup: {e}", "ERROR")

def main():
    log("=" * 50)
    log("Sysadmin Agent started")
    log("=" * 50)

    iteration = 0
    while True:
        iteration += 1
        log(f"--- Cycle #{iteration} ---")

        check_disk()
        check_memory()
        check_containers()
        check_backup()

        # Cleanup every 12 cycles (~1 hour with 5 min interval)
        if iteration % 12 == 0:
            cleanup_docker()

        log(f"Next check in {CHECK_INTERVAL} seconds")
        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()
