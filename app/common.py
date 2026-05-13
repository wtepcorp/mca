from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def read_app_version() -> str:
    version_path = Path(__file__).resolve().parents[1] / "VERSION"
    try:
        raw = version_path.read_text(encoding="utf-8")
        match = re.search(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?", raw)
        return match.group(0) if match else "0.0.0"
    except Exception:
        return "0.0.0"


APP_VERSION = read_app_version()
CACHE_VERSION = "1.0.0"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
    tmp.replace(path)


def read_json(path: Path, default: Any) -> Any:
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return default


def load_properties(path: Path) -> dict[str, str]:
    props: dict[str, str] = {}
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            for raw in handle:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                props[key.strip()] = value.strip().replace("\\:", ":")
    except Exception:
        pass
    return props


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def default_config(server_root: Path) -> dict[str, Any]:
    return {
        "server_root": str(server_root),
        "world_name": "world_beyond_depth",
        "bind_host": "127.0.0.1",
        "bind_port": 8765,
        "world_scan_interval_seconds": 300,
        "rcon_interval_seconds": 15,
        "scan_pause_seconds": 0.01,
        "scan_nice_increment": 5,
        "cache_enabled": True,
        "max_top_types_per_chunk": 8,
        "history": {
            "enabled": True,
            "interval_seconds": 60,
            "retention_days": 30,
            "max_points": 43200,
        },
        "auth": {
            "enabled": False,
            "username": "admin",
            "password": None,
        },
        "rcon": {
            "enabled": True,
            "host": "127.0.0.1",
            "port": None,
            "password": None,
            "read_from_server_properties": True,
            "timeout_seconds": 3,
            "tps_commands": ["forge tps", "spark tps"],
            "fetch_player_positions": True,
        },
        "score_weights": {
            "entity_default": 2.0,
            "block_entity_default": 0.6,
            "item_stack": 1.5,
            "falling_block": 6.0,
            "villager": 8.0,
            "corpse": 4.0,
            "water_mob": 3.0,
            "create_block_entity": 8.0,
            "hopper": 6.0,
            "mob_spawner": 2.5,
            "lootr_block_entity": 0.4,
            "campfire": 0.15,
            "decorative_block_entity": 0.1,
            "known_entity_types": {
                "minecraft:item": 1.5,
                "minecraft:falling_block": 6.0,
                "minecraft:villager": 8.0,
                "corpse:corpse": 4.0,
                "born_in_chaos_v1:corpse_fish": 5.0,
                "alexsmobs:cachalot_echo": 4.0,
                "minecraft:squid": 2.5,
                "minecraft:drowned": 3.5,
                "minecraft:marker": 0.2,
            },
            "known_block_entity_types": {
                "minecraft:hopper": 6.0,
                "minecraft:mob_spawner": 2.5,
                "minecraft:campfire": 0.15,
                "minecraft:bed": 0.1,
                "minecraft:decorated_pot": 0.1,
                "lootr:lootr_chest": 0.4,
                "lootr:lootr_barrel": 0.4,
            },
        },
    }


def load_config(config_path: Path | None, app_dir: Path) -> dict[str, Any]:
    server_root = app_dir.parents[0]
    cfg = default_config(server_root)
    if config_path and config_path.exists():
        cfg = deep_merge(cfg, read_json(config_path, {}))
        local_config = config_path.with_name("config.local.json")
        if local_config.exists():
            cfg = deep_merge(cfg, read_json(local_config, {}))
    server_root_path = Path(cfg["server_root"]).expanduser()
    if not server_root_path.is_absolute():
        base = config_path.parent if config_path else Path.cwd()
        server_root_path = base / server_root_path
    cfg["server_root"] = str(server_root_path.resolve())
    return cfg


def maybe_nice(config: dict[str, Any]) -> None:
    increment = int(config.get("scan_nice_increment", 0) or 0)
    if increment <= 0:
        return
    try:
        os.nice(increment)
    except Exception:
        pass
