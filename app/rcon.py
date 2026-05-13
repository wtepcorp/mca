from __future__ import annotations

import re
import socket
import struct
import threading
import time
from pathlib import Path
from typing import Any

from .common import load_properties, utc_now


class RconError(Exception):
    pass


class RconClient:
    SERVERDATA_AUTH = 3
    SERVERDATA_EXECCOMMAND = 2

    def __init__(self, host: str, port: int, password: str, timeout: float):
        self.host = host
        self.port = port
        self.password = password
        self.timeout = timeout
        self.sock: socket.socket | None = None
        self.request_id = 100

    def __enter__(self):
        self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        self.sock.settimeout(self.timeout)
        response_id, _, _ = self.request(self.SERVERDATA_AUTH, self.password)
        if response_id == -1:
            raise RconError("RCON authentication failed")
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass

    def request(self, packet_type: int, payload: str) -> tuple[int, int, str]:
        if not self.sock:
            raise RconError("RCON socket is not connected")
        self.request_id += 1
        body = struct.pack("<ii", self.request_id, packet_type) + payload.encode("utf-8") + b"\x00\x00"
        self.sock.sendall(struct.pack("<i", len(body)) + body)
        return self.read_packet()

    def read_packet(self) -> tuple[int, int, str]:
        if not self.sock:
            raise RconError("RCON socket is not connected")
        length = struct.unpack("<i", self.recv_exact(4))[0]
        if length < 10 or length > 1_000_000:
            raise RconError(f"Invalid RCON packet length {length}")
        body = self.recv_exact(length)
        request_id, packet_type = struct.unpack("<ii", body[:8])
        payload = body[8:-2].decode("utf-8", errors="replace")
        return request_id, packet_type, payload

    def recv_exact(self, count: int) -> bytes:
        if not self.sock:
            raise RconError("RCON socket is not connected")
        chunks = []
        remaining = count
        while remaining:
            chunk = self.sock.recv(remaining)
            if not chunk:
                raise RconError("RCON connection closed")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def command(self, command: str) -> str:
        _, _, payload = self.request(self.SERVERDATA_EXECCOMMAND, command)
        return payload


class LiveStatus:
    def __init__(self, config: dict[str, Any], server_root: Path):
        self.config = config
        self.server_root = server_root
        self.state: dict[str, Any] = {
            "updated_at": None,
            "online": False,
            "error": None,
            "players": {"online": 0, "max": None, "names": [], "positions": []},
            "tps": {"available": False, "min": None, "per_dimension": [], "raw": None},
        }
        self.lock = threading.Lock()

    def resolve_rcon_settings(self) -> tuple[bool, str, int | None, str | None, float, list[str], bool]:
        rcon_cfg = self.config.get("rcon", {})
        enabled = bool(rcon_cfg.get("enabled", True))
        host = str(rcon_cfg.get("host") or "127.0.0.1")
        port = rcon_cfg.get("port")
        password = rcon_cfg.get("password")
        if rcon_cfg.get("read_from_server_properties", True):
            props = load_properties(self.server_root / "server.properties")
            if props.get("enable-rcon", "false").lower() != "true":
                enabled = False
            port = port or int(props.get("rcon.port", "25575") or 25575)
            password = password or props.get("rcon.password")
        timeout = float(rcon_cfg.get("timeout_seconds", 3) or 3)
        commands = list(rcon_cfg.get("tps_commands") or ["forge tps", "spark tps"])
        positions = bool(rcon_cfg.get("fetch_player_positions", True))
        return enabled, host, int(port) if port else None, str(password) if password else None, timeout, commands, positions

    def update_once(self) -> dict[str, Any]:
        enabled, host, port, password, timeout, tps_commands, fetch_positions = self.resolve_rcon_settings()
        state = {
            "updated_at": utc_now(),
            "online": False,
            "error": None,
            "latency_ms": None,
            "players": {"online": 0, "max": None, "names": [], "positions": []},
            "tps": {"available": False, "min": None, "per_dimension": [], "raw": None, "command": None},
        }
        if not enabled:
            state["error"] = "RCON disabled"
            return self.store(state)
        if not port or not password:
            state["error"] = "RCON port/password not configured"
            return self.store(state)
        try:
            started = time.time()
            with RconClient(host, port, password, timeout) as rcon:
                state["online"] = True
                state["players"] = self.parse_player_list(rcon.command("list"))
                if fetch_positions:
                    state["players"]["positions"] = self.fetch_player_positions(rcon, state["players"].get("names", []))
                for command in tps_commands:
                    raw = rcon.command(command)
                    parsed = self.parse_tps(raw)
                    if parsed.get("available"):
                        parsed["raw"] = raw
                        parsed["command"] = command
                        state["tps"] = parsed
                        break
                    if not state["tps"].get("raw"):
                        state["tps"]["raw"] = raw
                        state["tps"]["command"] = command
                state["latency_ms"] = round((time.time() - started) * 1000, 1)
        except Exception as exc:
            state["error"] = str(exc)
        return self.store(state)

    def store(self, state: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            self.state = state
        return state

    def get(self) -> dict[str, Any]:
        with self.lock:
            import json

            return json.loads(json.dumps(self.state))

    @staticmethod
    def parse_player_list(raw: str) -> dict[str, Any]:
        result = {"online": 0, "max": None, "names": [], "raw": raw, "positions": []}
        match = re.search(r"There are (\d+) of a max of (\d+) players online(?::\s*(.*))?", raw, re.I | re.S)
        if not match:
            return result
        result["online"] = int(match.group(1))
        result["max"] = int(match.group(2))
        names_raw = (match.group(3) or "").strip()
        if names_raw:
            result["names"] = [name.strip() for name in names_raw.split(",") if name.strip()]
        return result

    @staticmethod
    def parse_tps(raw: str) -> dict[str, Any]:
        tps_values: list[float] = []
        per_dimension: list[dict[str, Any]] = []
        spark_match = re.search(r"TPS[^:\n]*:\s*([^\n\r]+)", raw, re.I)
        if spark_match:
            spark_values = [
                min(float(value), 20.0)
                for value in re.findall(r"\b([0-9]+(?:\.[0-9]+)?)\b", spark_match.group(1))
                if 0 <= float(value) <= 20
            ]
            if spark_values:
                return {
                    "available": True,
                    "min": round(min(spark_values), 2),
                    "avg": round(sum(spark_values) / len(spark_values), 2),
                    "per_dimension": [{"line": spark_match.group(0).strip(), "tps": spark_values[0], "mspt": None}],
                    "raw": raw,
                }
        for line in raw.splitlines():
            line_tps = re.findall(r"([0-9]+(?:\.[0-9]+)?)\s*TPS", line, re.I)
            if not line_tps:
                line_tps = re.findall(r"TPS[^0-9]*([0-9]+(?:\.[0-9]+)?)", line, re.I)
            mspt = re.findall(r"([0-9]+(?:\.[0-9]+)?)\s*ms", line, re.I)
            if line_tps:
                values = [min(float(value), 20.0) for value in line_tps]
                tps_values.extend(values)
                per_dimension.append({"line": line.strip(), "tps": values[0], "mspt": float(mspt[0]) if mspt else None})
        if not tps_values:
            numbers = re.findall(r"\b([0-9]+(?:\.[0-9]+)?)\b", raw)
            likely = [float(value) for value in numbers if 0 <= float(value) <= 20]
            if likely and ("tps" in raw.lower() or "tick" in raw.lower()):
                tps_values = likely[:5]
        return {
            "available": bool(tps_values),
            "min": round(min(tps_values), 2) if tps_values else None,
            "avg": round(sum(tps_values) / len(tps_values), 2) if tps_values else None,
            "per_dimension": per_dimension[:10],
            "raw": raw,
        }

    @staticmethod
    def fetch_player_positions(rcon: RconClient, names: list[str]) -> list[dict[str, Any]]:
        positions: list[dict[str, Any]] = []
        safe_name = re.compile(r"^[A-Za-z0-9_]{1,32}$")
        for name in names[:20]:
            if not safe_name.match(name):
                continue
            entry: dict[str, Any] = {"name": name}
            try:
                pos_raw = rcon.command(f"data get entity {name} Pos")
                values = [float(value) for value in re.findall(r"(-?\d+(?:\.\d+)?)d?", pos_raw)[:3]]
                if len(values) == 3:
                    entry.update({"x": round(values[0], 1), "y": round(values[1], 1), "z": round(values[2], 1)})
            except Exception as exc:
                entry["position_error"] = str(exc)
            try:
                dim_raw = rcon.command(f"data get entity {name} Dimension")
                dim_match = re.search(r"([a-z0-9_.-]+:[a-z0-9_./-]+)", dim_raw, re.I)
                if dim_match:
                    entry["dimension"] = dim_match.group(1)
            except Exception:
                pass
            positions.append(entry)
        return positions
