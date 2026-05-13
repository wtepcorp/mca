from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from .common import utc_now


def system_metrics(server_root: Path) -> dict[str, Any]:
    metrics: dict[str, Any] = {"updated_at": utc_now()}
    try:
        total, used, free = shutil.disk_usage(server_root)
        metrics["disk"] = {
            "total_gb": round(total / 1024**3, 1),
            "used_gb": round(used / 1024**3, 1),
            "free_gb": round(free / 1024**3, 1),
            "used_percent": round(used / total * 100, 1) if total else None,
        }
    except Exception:
        pass
    try:
        with open("/proc/loadavg", "r", encoding="utf-8") as handle:
            parts = handle.read().split()
            metrics["loadavg"] = {"1m": float(parts[0]), "5m": float(parts[1]), "15m": float(parts[2])}
    except Exception:
        pass
    try:
        with open("/proc/uptime", "r", encoding="utf-8") as handle:
            metrics["uptime_seconds"] = round(float(handle.read().split()[0]))
    except Exception:
        pass
    try:
        meminfo: dict[str, int] = {}
        with open("/proc/meminfo", "r", encoding="utf-8") as handle:
            for line in handle:
                key, value = line.split(":", 1)
                meminfo[key] = int(value.strip().split()[0])
        total = meminfo.get("MemTotal", 0)
        available = meminfo.get("MemAvailable", 0)
        metrics["memory"] = {
            "total_gb": round(total / 1024**2, 1),
            "available_gb": round(available / 1024**2, 1),
            "used_percent": round((total - available) / total * 100, 1) if total else None,
        }
    except Exception:
        pass
    java = find_java_process(server_root)
    if java:
        metrics["minecraft_process"] = java
    return metrics


def find_java_process(server_root: Path) -> dict[str, Any] | None:
    proc = Path("/proc")
    root_text = str(server_root)
    for pid_dir in proc.iterdir() if proc.exists() else []:
        if not pid_dir.name.isdigit():
            continue
        try:
            cmdline = (pid_dir / "cmdline").read_bytes().decode("utf-8", errors="replace").replace("\x00", " ")
            if "java" not in cmdline or root_text not in cmdline:
                continue
            status = {}
            with (pid_dir / "status").open("r", encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    if ":" not in line:
                        continue
                    key, value = line.split(":", 1)
                    status[key] = value.strip()
            vmrss_kb = int((status.get("VmRSS", "0 kB").split() or [0])[0])
            return {
                "pid": int(pid_dir.name),
                "rss_gb": round(vmrss_kb / 1024**2, 2),
                "threads": int(status.get("Threads", "0") or 0),
            }
        except Exception:
            continue
    return None
