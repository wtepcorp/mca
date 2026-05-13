from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .common import atomic_write_json, read_json, utc_now


class HistoryStore:
    def __init__(self, config: dict[str, Any], app_dir: Path):
        self.config = config.get("history", {})
        self.path = app_dir / "data" / "history.json"
        self.lock = threading.Lock()
        loaded = read_json(self.path, {"version": 1, "points": []})
        self.points: list[dict[str, Any]] = list(loaded.get("points") or [])
        self.last_epoch = self._last_epoch()
        if self._prune_points(time.time()):
            self._write()

    def _last_epoch(self) -> float:
        if not self.points:
            return 0.0
        try:
            return float(self.points[-1].get("epoch", 0) or 0)
        except Exception:
            return 0.0

    def append(self, live: dict[str, Any], snapshot: dict[str, Any], system: dict[str, Any], service: dict[str, Any] | None = None) -> None:
        if not self.config.get("enabled", True):
            return
        interval = self.interval_seconds()
        now = time.time()
        with self.lock:
            changed = self._prune_points(now)
            if now - self.last_epoch < interval:
                if changed:
                    self._write()
                return
            self.points.append(self.build_point(now, live, snapshot, system, service or {}))
            self._prune_points(now)
            self._write()

    def build_point(self, epoch: float, live: dict[str, Any], snapshot: dict[str, Any], system: dict[str, Any], service: dict[str, Any]) -> dict[str, Any]:
        tps = live.get("tps") or {}
        players = live.get("players") or {}
        requests = service.get("requests") or {}
        totals = ((snapshot.get("world") or {}).get("totals") or {}) if snapshot else {}
        disk = system.get("disk") or {}
        memory = system.get("memory") or {}
        loadavg = system.get("loadavg") or {}
        java = system.get("minecraft_process") or {}
        return {
            "epoch": round(epoch, 3),
            "time": datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec="seconds"),
            "tps_min": tps.get("min") if tps.get("available") else None,
            "tps_avg": tps.get("avg") if tps.get("available") else None,
            "mspt": self._avg_mspt(tps),
            "rcon_latency_ms": live.get("latency_ms"),
            "web_rps_60s": requests.get("rps_60s"),
            "online": players.get("online", 0),
            "max_players": players.get("max"),
            "rcon_online": bool(live.get("online")),
            "score": totals.get("score"),
            "entities": totals.get("entities"),
            "block_entities": totals.get("block_entities"),
            "items": totals.get("items"),
            "falling_blocks": totals.get("falling_blocks"),
            "create_block_entities": totals.get("create_block_entities"),
            "disk_used_percent": disk.get("used_percent"),
            "memory_used_percent": memory.get("used_percent"),
            "load_1m": loadavg.get("1m"),
            "load_5m": loadavg.get("5m"),
            "java_rss_gb": java.get("rss_gb"),
        }

    @staticmethod
    def _avg_mspt(tps: dict[str, Any]) -> float | None:
        values = [item.get("mspt") for item in (tps.get("per_dimension") or []) if item.get("mspt") is not None]
        if not values:
            return None
        return round(sum(float(item) for item in values) / len(values), 2)

    def get(self, limit: int | None = None) -> dict[str, Any]:
        with self.lock:
            points = self.points[-limit:] if limit else list(self.points)
            return {
                "version": 1,
                "updated_at": utc_now(),
                "interval_seconds": self.interval_seconds(),
                "retention_days": self.retention_days(),
                "max_points": self.max_points(),
                "points": points,
            }

    def summary(self) -> dict[str, Any]:
        with self.lock:
            return {
                "points": len(self.points),
                "latest": self.points[-1] if self.points else None,
                "interval_seconds": self.interval_seconds(),
                "retention_days": self.retention_days(),
                "max_points": self.max_points(),
            }

    def interval_seconds(self) -> int:
        return max(10, int(self.config.get("interval_seconds", 60) or 60))

    def retention_days(self) -> int:
        configured = int(self.config.get("retention_days", 30) or 30)
        return min(30, max(1, configured))

    def max_points(self) -> int:
        return max(60, int(self.config.get("max_points", 43200) or 43200))

    @staticmethod
    def _point_epoch(point: dict[str, Any]) -> float:
        try:
            return float(point.get("epoch", 0) or 0)
        except Exception:
            return 0.0

    def _prune_points(self, now: float) -> bool:
        original_count = len(self.points)
        cutoff = now - self.retention_days() * 86400
        points = [point for point in self.points if self._point_epoch(point) >= cutoff]
        max_points = self.max_points()
        if len(points) > max_points:
            points = points[-max_points:]
        changed = len(points) != original_count
        self.points = points
        self.last_epoch = self._last_epoch()
        return changed

    def _write(self) -> None:
        atomic_write_json(self.path, {
            "version": 1,
            "updated_at": utc_now(),
            "interval_seconds": self.interval_seconds(),
            "retention_days": self.retention_days(),
            "max_points": self.max_points(),
            "points": self.points,
        })
