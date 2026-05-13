from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import threading
import time
import traceback
from collections import deque
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .common import APP_VERSION, load_config, maybe_nice, utc_now
from .history import HistoryStore
from .metrics import system_metrics
from .rcon import LiveStatus
from .scanner import WorldScanner


METRIC_DEFINITIONS = {
    "tps": {"label": "TPS", "unit": "ticks/s", "description": "Тиков Minecraft в секунду. Идеал — 20; ниже 20 означает просадку server tick."},
    "mspt": {"label": "MSPT", "unit": "ms/tick", "description": "Миллисекунд на один tick. Ниже 50 ms обычно соответствует стабильным 20 TPS."},
    "web_rps": {"label": "Web RPS", "unit": "req/s", "description": "Количество HTTP-запросов в секунду к этой панели мониторинга."},
    "rcon_latency": {"label": "RCON latency", "unit": "ms", "description": "Сколько занял последний легкий опрос Minecraft через RCON."},
    "online": {"label": "Игроки онлайн", "unit": "игроки", "description": "Текущее количество игроков по команде RCON `list`."},
    "load_1m": {"label": "Load average 1m", "unit": "load", "description": "Средняя системная нагрузка Linux за 1 минуту из `/proc/loadavg`."},
    "load_5m": {"label": "Load average 5m", "unit": "load", "description": "Средняя системная нагрузка Linux за 5 минут."},
    "memory_used": {"label": "RAM занято", "unit": "%", "description": "Доля занятой оперативной памяти по `/proc/meminfo`."},
    "disk_used": {"label": "Диск занят", "unit": "%", "description": "Заполненность файловой системы, где лежит сервер."},
    "java_rss": {"label": "Java RSS", "unit": "GB", "description": "Резидентная память процесса Minecraft Java."},
    "scan_duration": {"label": "Время scan", "unit": "s", "description": "Сколько занял последний read-only scan файлов мира."},
    "cache_hit_rate": {"label": "Попадание в cache", "unit": "%", "description": "Доля файлов мира, взятых из cache по `mtime/size`, без повторного парсинга."},
    "entities": {"label": "Сущности", "unit": "шт", "description": "Количество сохраненных entities во всех просканированных измерениях."},
    "block_entities": {"label": "Block entities", "unit": "шт", "description": "Количество сохраненных block entities во всех просканированных измерениях."},
    "score": {"label": "Load score", "unit": "score", "description": "Эвристическая оценка риска нагрузки по типам entities и block entities."},
    "items": {"label": "Dropped items", "unit": "шт", "description": "Количество item entities, сохраненных в мире."},
    "falling_blocks": {"label": "Falling blocks", "unit": "шт", "description": "Количество falling_block entities, часто указывает на зависшие блоки/генерацию."},
    "create_block_entities": {"label": "Create block entities", "unit": "шт", "description": "Количество block entities мода Create, участвующих в score."},
}


class RequestStats:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.events: deque[float] = deque()

    def record(self) -> None:
        now = time.time()
        with self.lock:
            self.events.append(now)
            cutoff = now - 300
            while self.events and self.events[0] < cutoff:
                self.events.popleft()

    def snapshot(self) -> dict[str, Any]:
        now = time.time()
        with self.lock:
            events = list(self.events)
        return {
            "rps_10s": round(sum(1 for item in events if item >= now - 10) / 10, 2),
            "rps_60s": round(sum(1 for item in events if item >= now - 60) / 60, 2),
            "requests_5m": sum(1 for item in events if item >= now - 300),
        }


class DashboardState:
    def __init__(self, config: dict[str, Any], app_dir: Path):
        self.config = config
        self.app_dir = app_dir
        self.server_root = Path(config["server_root"]).resolve()
        self.scanner = WorldScanner(config, app_dir)
        self.live = LiveStatus(config, self.server_root)
        self.history = HistoryStore(config, app_dir)
        self.request_stats = RequestStats()
        self.snapshot: dict[str, Any] = self.load_snapshot()
        self.lock = threading.Lock()
        self.stop_event = threading.Event()

    def load_snapshot(self) -> dict[str, Any]:
        from .common import read_json

        return read_json(self.scanner.snapshot_path, {})

    def start(self) -> None:
        threading.Thread(target=self.scan_loop, daemon=True, name="world-scan-loop").start()
        threading.Thread(target=self.rcon_loop, daemon=True, name="rcon-loop").start()

    def scan_once(self) -> dict[str, Any]:
        snapshot = self.scanner.scan()
        with self.lock:
            self.snapshot = snapshot
        self.record_history()
        return snapshot

    def scan_loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                self.scan_once()
            except Exception:
                traceback.print_exc()
            interval = int(self.config.get("world_scan_interval_seconds", 300) or 300)
            self.stop_event.wait(max(interval, 30))

    def rcon_loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                self.live.update_once()
                self.record_history()
            except Exception:
                traceback.print_exc()
            interval = int(self.config.get("rcon_interval_seconds", 15) or 15)
            self.stop_event.wait(max(interval, 5))

    def build_state(self) -> dict[str, Any]:
        with self.lock:
            snapshot = json.loads(json.dumps(self.snapshot)) if self.snapshot else {}
        snapshot.setdefault("app", {"name": "MC Admin Heatmap", "version": APP_VERSION})
        snapshot["live"] = self.live.get()
        snapshot["system"] = system_metrics(self.server_root)
        snapshot["service"] = {
            "requests": self.request_stats.snapshot(),
        }
        snapshot["metric_definitions"] = METRIC_DEFINITIONS
        snapshot["history"] = self.history.summary()
        snapshot["served_at"] = utc_now()
        return snapshot

    def build_summary(self) -> dict[str, Any]:
        full = self.build_state()
        dimensions = []
        for dimension in full.get("dimensions", []) or []:
            dimensions.append({
                "id": dimension.get("id"),
                "name": dimension.get("name"),
                "bounds": dimension.get("bounds"),
                "totals": dimension.get("totals"),
                "top_entities": dimension.get("top_entities"),
                "top_block_entities": dimension.get("top_block_entities"),
                "top_items": dimension.get("top_items"),
                "hottest_chunks": dimension.get("hottest_chunks", [])[:20],
            })
        return {
            "app": full.get("app"),
            "served_at": full.get("served_at"),
            "generated_at": full.get("generated_at"),
            "scan": full.get("scan"),
            "world": full.get("world"),
            "dimensions": dimensions,
            "live": full.get("live"),
            "system": full.get("system"),
            "service": full.get("service"),
            "metric_definitions": full.get("metric_definitions"),
            "history": full.get("history"),
        }

    def record_history(self) -> None:
        with self.lock:
            snapshot = json.loads(json.dumps(self.snapshot)) if self.snapshot else {}
        service = {"requests": self.request_stats.snapshot()}
        self.history.append(self.live.get(), snapshot, system_metrics(self.server_root), service)

    def history_response(self, limit: int | None = None) -> dict[str, Any]:
        return self.history.get(limit)


class DashboardHandler(SimpleHTTPRequestHandler):
    state: DashboardState | None = None
    static_root: Path | None = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(self.static_root), **kwargs)

    def log_message(self, fmt: str, *args: Any) -> None:
        sys.stderr.write("[%s] %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), fmt % args))

    def do_GET(self) -> None:
        if self.state:
            self.state.request_stats.record()
        if not self.check_auth():
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="MC Admin Heatmap"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path in ("/api/state", "/api/summary"):
            self.send_json(self.state.build_summary() if self.state else {"error": "state not ready"})
            return
        if self.path == "/api/map":
            self.send_json(self.state.build_state() if self.state else {"error": "state not ready"})
            return
        if self.path.startswith("/api/history"):
            limit = None
            match = re.search(r"(?:\?|&)limit=(\d+)", self.path)
            if match:
                limit = max(1, min(50000, int(match.group(1))))
            self.send_json(self.state.history_response(limit) if self.state else {"error": "state not ready"})
            return
        if self.path == "/api/health":
            self.send_json({"ok": True, "time": utc_now(), "version": APP_VERSION})
            return
        if self.path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def send_json(self, data: Any, status: int = 200) -> None:
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def check_auth(self) -> bool:
        if not self.state:
            return True
        auth_cfg = self.state.config.get("auth", {})
        if not auth_cfg.get("enabled", False):
            return True
        username = str(auth_cfg.get("username") or "")
        password = str(auth_cfg.get("password") or "")
        if not username or not password:
            return False
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            decoded = base64.b64decode(header.split(" ", 1)[1]).decode("utf-8")
        except Exception:
            return False
        return decoded == f"{username}:{password}"

    def list_directory(self, path: str):
        self.send_error(403, "Directory listing disabled")
        return None


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> int:
    script_path = Path(__file__).resolve()
    app_dir = script_path.parents[1]
    parser = argparse.ArgumentParser(description="Minecraft admin heatmap dashboard")
    parser.add_argument("--config", default=str(app_dir / "config.json"), help="Path to config JSON")
    parser.add_argument("--once", action="store_true", help="Run one scan and exit")
    args = parser.parse_args()

    config_path = Path(args.config).expanduser().resolve() if args.config else None
    config = load_config(config_path, app_dir)
    maybe_nice(config)

    state = DashboardState(config, app_dir)
    if args.once:
        snapshot = state.scan_once()
        print(json.dumps({"ok": True, "scan": snapshot.get("scan"), "totals": snapshot.get("world", {}).get("totals")}, ensure_ascii=False, indent=2))
        return 0

    DashboardHandler.state = state
    DashboardHandler.static_root = app_dir / "web"
    host = str(config.get("bind_host") or "127.0.0.1")
    port = int(config.get("bind_port") or 8765)
    state.start()
    server = ReusableThreadingHTTPServer((host, port), DashboardHandler)
    print(f"MC Admin Heatmap {APP_VERSION} listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        state.stop_event.set()
        server.server_close()
    return 0
