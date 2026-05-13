#!/usr/bin/env python3
"""Read-only Minecraft world heatmap and admin dashboard.

No third-party Python packages are required. The scanner reads .mca/.dat files
directly and the web UI is served by the standard library HTTP server.
"""

from __future__ import annotations

import argparse
import base64
import gzip
import json
import os
import re
import shutil
import socket
import struct
import sys
import threading
import time
import traceback
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


APP_VERSION = "1.0.0"
CACHE_VERSION = "1.0.0"
TAG_END = 0
TAG_BYTE = 1
TAG_SHORT = 2
TAG_INT = 3
TAG_LONG = 4
TAG_FLOAT = 5
TAG_DOUBLE = 6
TAG_BYTE_ARRAY = 7
TAG_STRING = 8
TAG_LIST = 9
TAG_COMPOUND = 10
TAG_INT_ARRAY = 11
TAG_LONG_ARRAY = 12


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


class NbtError(Exception):
    pass


class NbtReader:
    def __init__(self, data: bytes):
        self.data = data
        self.offset = 0
        self.length = len(data)

    def ensure(self, count: int) -> None:
        if self.offset + count > self.length:
            raise NbtError("Unexpected end of NBT payload")

    def read_u8(self) -> int:
        self.ensure(1)
        value = self.data[self.offset]
        self.offset += 1
        return value

    def read_i8(self) -> int:
        self.ensure(1)
        value = struct.unpack_from(">b", self.data, self.offset)[0]
        self.offset += 1
        return value

    def read_u16(self) -> int:
        self.ensure(2)
        value = struct.unpack_from(">H", self.data, self.offset)[0]
        self.offset += 2
        return value

    def read_i16(self) -> int:
        self.ensure(2)
        value = struct.unpack_from(">h", self.data, self.offset)[0]
        self.offset += 2
        return value

    def read_i32(self) -> int:
        self.ensure(4)
        value = struct.unpack_from(">i", self.data, self.offset)[0]
        self.offset += 4
        return value

    def read_i64(self) -> int:
        self.ensure(8)
        value = struct.unpack_from(">q", self.data, self.offset)[0]
        self.offset += 8
        return value

    def read_f32(self) -> float:
        self.ensure(4)
        value = struct.unpack_from(">f", self.data, self.offset)[0]
        self.offset += 4
        return value

    def read_f64(self) -> float:
        self.ensure(8)
        value = struct.unpack_from(">d", self.data, self.offset)[0]
        self.offset += 8
        return value

    def read_string(self) -> str:
        size = self.read_u16()
        self.ensure(size)
        raw = self.data[self.offset : self.offset + size]
        self.offset += size
        return raw.decode("utf-8", errors="replace")

    def skip(self, count: int) -> None:
        self.ensure(count)
        self.offset += count

    def skip_payload(self, tag_type: int) -> None:
        if tag_type == TAG_BYTE:
            self.skip(1)
        elif tag_type == TAG_SHORT:
            self.skip(2)
        elif tag_type == TAG_INT:
            self.skip(4)
        elif tag_type == TAG_LONG:
            self.skip(8)
        elif tag_type == TAG_FLOAT:
            self.skip(4)
        elif tag_type == TAG_DOUBLE:
            self.skip(8)
        elif tag_type == TAG_BYTE_ARRAY:
            size = self.read_i32()
            if size > 0:
                self.skip(size)
        elif tag_type == TAG_STRING:
            size = self.read_u16()
            self.skip(size)
        elif tag_type == TAG_LIST:
            item_type = self.read_u8()
            size = self.read_i32()
            if size <= 0:
                return
            for _ in range(size):
                self.skip_payload(item_type)
        elif tag_type == TAG_COMPOUND:
            while True:
                child_type = self.read_u8()
                if child_type == TAG_END:
                    return
                _ = self.read_string()
                self.skip_payload(child_type)
        elif tag_type == TAG_INT_ARRAY:
            size = self.read_i32()
            if size > 0:
                self.skip(size * 4)
        elif tag_type == TAG_LONG_ARRAY:
            size = self.read_i32()
            if size > 0:
                self.skip(size * 8)
        elif tag_type == TAG_END:
            return
        else:
            raise NbtError(f"Unknown NBT tag type {tag_type}")

    def read_payload(self, tag_type: int) -> Any:
        if tag_type == TAG_BYTE:
            return self.read_i8()
        if tag_type == TAG_SHORT:
            return self.read_i16()
        if tag_type == TAG_INT:
            return self.read_i32()
        if tag_type == TAG_LONG:
            return self.read_i64()
        if tag_type == TAG_FLOAT:
            return self.read_f32()
        if tag_type == TAG_DOUBLE:
            return self.read_f64()
        if tag_type == TAG_BYTE_ARRAY:
            size = self.read_i32()
            if size <= 0:
                return []
            self.ensure(size)
            raw = self.data[self.offset : self.offset + size]
            self.offset += size
            return list(raw)
        if tag_type == TAG_STRING:
            return self.read_string()
        if tag_type == TAG_LIST:
            item_type = self.read_u8()
            size = self.read_i32()
            if size <= 0:
                return []
            return [self.read_payload(item_type) for _ in range(size)]
        if tag_type == TAG_COMPOUND:
            value: dict[str, Any] = {}
            while True:
                child_type = self.read_u8()
                if child_type == TAG_END:
                    break
                name = self.read_string()
                value[name] = self.read_payload(child_type)
            return value
        if tag_type == TAG_INT_ARRAY:
            size = self.read_i32()
            return [self.read_i32() for _ in range(max(size, 0))]
        if tag_type == TAG_LONG_ARRAY:
            size = self.read_i32()
            return [self.read_i64() for _ in range(max(size, 0))]
        if tag_type == TAG_END:
            return None
        raise NbtError(f"Unknown NBT tag type {tag_type}")

    def read_root(self) -> Any:
        root_type = self.read_u8()
        if root_type != TAG_COMPOUND:
            raise NbtError("NBT root is not a compound")
        _ = self.read_string()
        return self.read_payload(root_type)

    def read_root_selected(self, fields: set[str], selectors: dict[str, Any] | None = None) -> dict[str, Any]:
        root_type = self.read_u8()
        if root_type != TAG_COMPOUND:
            raise NbtError("NBT root is not a compound")
        _ = self.read_string()
        return self.read_compound_selected(fields, selectors or {})

    def read_compound_selected(self, fields: set[str], selectors: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        while True:
            tag_type = self.read_u8()
            if tag_type == TAG_END:
                break
            name = self.read_string()
            if name not in fields:
                self.skip_payload(tag_type)
                continue
            selector = selectors.get(name)
            if tag_type == TAG_COMPOUND and isinstance(selector, dict):
                nested_fields = set(selector.get("fields", []))
                nested_selectors = selector.get("selectors", {})
                result[name] = self.read_compound_selected(nested_fields, nested_selectors)
            elif tag_type == TAG_LIST and isinstance(selector, dict) and selector.get("list_compound"):
                result[name] = self.read_list_selected_compounds(selector)
            else:
                result[name] = self.read_payload(tag_type)
        return result

    def read_list_selected_compounds(self, selector: dict[str, Any]) -> list[dict[str, Any]]:
        item_type = self.read_u8()
        size = self.read_i32()
        if size <= 0:
            return []
        if item_type != TAG_COMPOUND:
            values = []
            for _ in range(size):
                self.skip_payload(item_type)
            return values
        fields = set(selector.get("fields", []))
        selectors = selector.get("selectors", {})
        return [self.read_compound_selected(fields, selectors) for _ in range(size)]


def gzip_nbt(path: Path) -> Any:
    with gzip.open(path, "rb") as handle:
        return NbtReader(handle.read()).read_root()


def gzip_nbt_selected(path: Path, fields: set[str], selectors: dict[str, Any] | None = None) -> dict[str, Any]:
    with gzip.open(path, "rb") as handle:
        return NbtReader(handle.read()).read_root_selected(fields, selectors)


def parse_region_filename(path: Path) -> tuple[int, int] | None:
    match = re.match(r"r\.(-?\d+)\.(-?\d+)\.mca$", path.name)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def iter_region_chunks(path: Path):
    coords = parse_region_filename(path)
    if not coords:
        return
    region_x, region_z = coords
    size = path.stat().st_size
    with path.open("rb") as handle:
        header = handle.read(8192)
        if len(header) < 8192:
            return
        for index in range(1024):
            location = header[index * 4 : index * 4 + 4]
            offset = (location[0] << 16) | (location[1] << 8) | location[2]
            sectors = location[3]
            if offset == 0 or sectors == 0:
                continue
            chunk_pos = offset * 4096
            if chunk_pos + 5 > size:
                continue
            local_x = index % 32
            local_z = index // 32
            chunk_x = region_x * 32 + local_x
            chunk_z = region_z * 32 + local_z
            try:
                handle.seek(chunk_pos)
                length_raw = handle.read(4)
                if len(length_raw) != 4:
                    continue
                length = struct.unpack(">I", length_raw)[0]
                if length <= 1 or length > sectors * 4096:
                    continue
                compression_raw = handle.read(1)
                if not compression_raw:
                    continue
                compression = compression_raw[0]
                payload = handle.read(length - 1)
                if len(payload) != length - 1:
                    continue
                if compression == 1:
                    decompressed = gzip.decompress(payload)
                elif compression == 2:
                    decompressed = zlib.decompress(payload)
                elif compression == 3:
                    decompressed = payload
                else:
                    continue
                yield chunk_x, chunk_z, decompressed
            except Exception:
                continue


ENTITY_SELECTORS = {
    "Entities": {
        "list_compound": True,
        "fields": ["id", "Pos", "Item"],
        "selectors": {
            "Item": {"fields": ["id", "Count"], "selectors": {}},
        },
    }
}

BLOCK_ENTITY_SELECTORS = {
    "block_entities": {
        "list_compound": True,
        "fields": ["id", "x", "y", "z"],
        "selectors": {},
    },
    "BlockEntities": {
        "list_compound": True,
        "fields": ["id", "x", "y", "z"],
        "selectors": {},
    },
}


def top_counter(counter: Counter[str], limit: int) -> dict[str, int]:
    return dict(counter.most_common(limit))


@dataclass
class DimensionSpec:
    id: str
    name: str
    path: Path
    region_dir: Path
    entities_dir: Path


def discover_dimensions(world_path: Path) -> list[DimensionSpec]:
    dims: list[DimensionSpec] = []
    if (world_path / "region").exists() or (world_path / "entities").exists():
        dims.append(
            DimensionSpec(
                "minecraft:overworld",
                "Overworld",
                world_path,
                world_path / "region",
                world_path / "entities",
            )
        )
    if (world_path / "DIM-1" / "region").exists() or (world_path / "DIM-1" / "entities").exists():
        dims.append(
            DimensionSpec(
                "minecraft:the_nether",
                "Nether",
                world_path / "DIM-1",
                world_path / "DIM-1" / "region",
                world_path / "DIM-1" / "entities",
            )
        )
    if (world_path / "DIM1" / "region").exists() or (world_path / "DIM1" / "entities").exists():
        dims.append(
            DimensionSpec(
                "minecraft:the_end",
                "The End",
                world_path / "DIM1",
                world_path / "DIM1" / "region",
                world_path / "DIM1" / "entities",
            )
        )
    dimensions_dir = world_path / "dimensions"
    if dimensions_dir.exists():
        for namespace_dir in sorted(p for p in dimensions_dir.iterdir() if p.is_dir()):
            for dimension_dir in sorted(p for p in namespace_dir.iterdir() if p.is_dir()):
                if not ((dimension_dir / "region").exists() or (dimension_dir / "entities").exists()):
                    continue
                dim_id = f"{namespace_dir.name}:{dimension_dir.name}"
                dims.append(
                    DimensionSpec(
                        dim_id,
                        dim_id,
                        dimension_dir,
                        dimension_dir / "region",
                        dimension_dir / "entities",
                    )
                )
    return dims


class WorldScanner:
    def __init__(self, config: dict[str, Any], app_dir: Path):
        self.config = config
        self.app_dir = app_dir
        self.server_root = Path(config["server_root"]).resolve()
        self.world_path = self.server_root / config["world_name"]
        self.data_dir = app_dir / "data"
        self.cache_path = self.data_dir / "scan_cache.json"
        self.snapshot_path = self.data_dir / "world_load.json"
        self.cache = read_json(self.cache_path, {"version": CACHE_VERSION, "files": {}})
        if self.cache.get("version") != CACHE_VERSION:
            self.cache = {"version": CACHE_VERSION, "files": {}}

    def load_cache_entry(self, path: Path, kind: str, dimension_id: str) -> dict[str, Any] | None:
        if not self.config.get("cache_enabled", True):
            return None
        try:
            stat = path.stat()
        except OSError:
            return None
        key = str(path.resolve())
        entry = self.cache.get("files", {}).get(key)
        if not entry:
            return None
        if (
            entry.get("mtime_ns") == stat.st_mtime_ns
            and entry.get("size") == stat.st_size
            and entry.get("kind") == kind
            and entry.get("dimension_id") == dimension_id
        ):
            return entry
        return None

    def store_cache_entry(self, path: Path, kind: str, dimension_id: str, chunks: dict[str, Any], errors: list[str]) -> dict[str, Any]:
        stat = path.stat()
        entry = {
            "mtime_ns": stat.st_mtime_ns,
            "size": stat.st_size,
            "kind": kind,
            "dimension_id": dimension_id,
            "chunks": chunks,
            "errors": errors[:20],
        }
        self.cache.setdefault("files", {})[str(path.resolve())] = entry
        return entry

    def scan_entity_region_file(self, path: Path, dimension_id: str) -> tuple[dict[str, Any], list[str]]:
        chunks: dict[str, Any] = {}
        errors: list[str] = []
        for chunk_x, chunk_z, nbt_data in iter_region_chunks(path) or []:
            try:
                root = NbtReader(nbt_data).read_root_selected({"Entities"}, ENTITY_SELECTORS)
                entities = root.get("Entities", []) or []
                entity_types: Counter[str] = Counter()
                item_types: Counter[str] = Counter()
                for entity in entities:
                    entity_id = str(entity.get("id") or "unknown")
                    entity_types[entity_id] += 1
                    if entity_id == "minecraft:item":
                        item = entity.get("Item") or {}
                        item_id = str(item.get("id") or "unknown")
                        item_types[item_id] += 1
                key = f"{chunk_x},{chunk_z}"
                chunks[key] = {
                    "entities": int(sum(entity_types.values())),
                    "entity_types": dict(entity_types),
                    "item_types": dict(item_types),
                }
            except Exception as exc:
                errors.append(f"{path.name} chunk {chunk_x},{chunk_z}: {exc}")
        return chunks, errors

    def scan_block_region_file(self, path: Path, dimension_id: str) -> tuple[dict[str, Any], list[str]]:
        chunks: dict[str, Any] = {}
        errors: list[str] = []
        for chunk_x, chunk_z, nbt_data in iter_region_chunks(path) or []:
            try:
                root = NbtReader(nbt_data).read_root_selected(
                    {"block_entities", "BlockEntities"}, BLOCK_ENTITY_SELECTORS
                )
                block_entities = root.get("block_entities") or root.get("BlockEntities") or []
                block_entity_types: Counter[str] = Counter()
                for block_entity in block_entities:
                    block_entity_id = str(block_entity.get("id") or "unknown")
                    block_entity_types[block_entity_id] += 1
                key = f"{chunk_x},{chunk_z}"
                chunks[key] = {
                    "block_entities": int(sum(block_entity_types.values())),
                    "block_entity_types": dict(block_entity_types),
                }
            except Exception as exc:
                errors.append(f"{path.name} chunk {chunk_x},{chunk_z}: {exc}")
        return chunks, errors

    def file_entries_for_dimension(self, dimension: DimensionSpec) -> list[tuple[Path, str]]:
        entries: list[tuple[Path, str]] = []
        if dimension.entities_dir.exists():
            entries.extend((path, "entities") for path in sorted(dimension.entities_dir.glob("*.mca")))
        if dimension.region_dir.exists():
            entries.extend((path, "region") for path in sorted(dimension.region_dir.glob("*.mca")))
        return entries

    def scan_file(self, path: Path, kind: str, dimension_id: str) -> tuple[dict[str, Any], bool, list[str]]:
        cached = self.load_cache_entry(path, kind, dimension_id)
        if cached is not None:
            return cached, True, cached.get("errors", [])
        if kind == "entities":
            chunks, errors = self.scan_entity_region_file(path, dimension_id)
        else:
            chunks, errors = self.scan_block_region_file(path, dimension_id)
        entry = self.store_cache_entry(path, kind, dimension_id, chunks, errors)
        pause = float(self.config.get("scan_pause_seconds", 0) or 0)
        if pause > 0:
            time.sleep(pause)
        return entry, False, errors

    def score_chunk(self, chunk: dict[str, Any]) -> float:
        weights = self.config.get("score_weights", {})
        known_entities = weights.get("known_entity_types", {})
        known_block_entities = weights.get("known_block_entity_types", {})
        entity_default = float(weights.get("entity_default", 2.0))
        block_entity_default = float(weights.get("block_entity_default", 0.6))
        create_weight = float(weights.get("create_block_entity", 8.0))
        score = 0.0
        for entity_id, count in (chunk.get("entity_types") or {}).items():
            score += int(count) * float(known_entities.get(entity_id, entity_default))
        for block_entity_id, count in (chunk.get("block_entity_types") or {}).items():
            if block_entity_id.startswith("create:"):
                score += int(count) * create_weight
            else:
                score += int(count) * float(known_block_entities.get(block_entity_id, block_entity_default))
        return round(score, 2)

    def aggregate_dimension(self, dimension: DimensionSpec, file_entries: list[dict[str, Any]]) -> dict[str, Any]:
        chunks: dict[str, dict[str, Any]] = defaultdict(
            lambda: {
                "entities": 0,
                "block_entities": 0,
                "entity_types": Counter(),
                "block_entity_types": Counter(),
                "item_types": Counter(),
            }
        )
        for entry in file_entries:
            for key, raw_chunk in (entry.get("chunks") or {}).items():
                chunk = chunks[key]
                chunk["entities"] += int(raw_chunk.get("entities", 0) or 0)
                chunk["block_entities"] += int(raw_chunk.get("block_entities", 0) or 0)
                chunk["entity_types"].update(raw_chunk.get("entity_types") or {})
                chunk["block_entity_types"].update(raw_chunk.get("block_entity_types") or {})
                chunk["item_types"].update(raw_chunk.get("item_types") or {})

        max_top = int(self.config.get("max_top_types_per_chunk", 8) or 8)
        api_chunks: list[dict[str, Any]] = []
        entity_totals: Counter[str] = Counter()
        block_entity_totals: Counter[str] = Counter()
        item_totals: Counter[str] = Counter()
        total_entities = 0
        total_block_entities = 0
        total_score = 0.0
        min_x = min_z = max_x = max_z = None

        for key, raw in chunks.items():
            chunk_x, chunk_z = [int(part) for part in key.split(",", 1)]
            entity_types = raw["entity_types"]
            block_entity_types = raw["block_entity_types"]
            item_types = raw["item_types"]
            entity_totals.update(entity_types)
            block_entity_totals.update(block_entity_types)
            item_totals.update(item_types)
            chunk = {
                "x": chunk_x,
                "z": chunk_z,
                "block_min_x": chunk_x * 16,
                "block_min_z": chunk_z * 16,
                "entities": int(raw["entities"]),
                "block_entities": int(raw["block_entities"]),
                "items": int(entity_types.get("minecraft:item", 0)),
                "falling_blocks": int(entity_types.get("minecraft:falling_block", 0)),
                "villagers": int(entity_types.get("minecraft:villager", 0)),
                "corpses": int(entity_types.get("corpse:corpse", 0)),
                "create_block_entities": int(
                    sum(count for entity_id, count in block_entity_types.items() if entity_id.startswith("create:"))
                ),
                "top_entities": top_counter(entity_types, max_top),
                "top_block_entities": top_counter(block_entity_types, max_top),
                "top_items": top_counter(item_types, max_top),
            }
            chunk["score"] = self.score_chunk({
                "entity_types": entity_types,
                "block_entity_types": block_entity_types,
            })
            total_score += float(chunk["score"])
            total_entities += chunk["entities"]
            total_block_entities += chunk["block_entities"]
            min_x = chunk_x if min_x is None else min(min_x, chunk_x)
            max_x = chunk_x if max_x is None else max(max_x, chunk_x)
            min_z = chunk_z if min_z is None else min(min_z, chunk_z)
            max_z = chunk_z if max_z is None else max(max_z, chunk_z)
            api_chunks.append(chunk)

        api_chunks.sort(key=lambda item: item["score"], reverse=True)
        hottest = api_chunks[:50]
        api_chunks.sort(key=lambda item: (item["z"], item["x"]))
        return {
            "id": dimension.id,
            "name": dimension.name,
            "path": str(dimension.path),
            "bounds": {
                "min_x": min_x,
                "max_x": max_x,
                "min_z": min_z,
                "max_z": max_z,
            },
            "totals": {
                "chunks": len(api_chunks),
                "score": round(total_score, 2),
                "entities": total_entities,
                "block_entities": total_block_entities,
                "items": int(entity_totals.get("minecraft:item", 0)),
                "falling_blocks": int(entity_totals.get("minecraft:falling_block", 0)),
                "villagers": int(entity_totals.get("minecraft:villager", 0)),
                "corpses": int(entity_totals.get("corpse:corpse", 0)),
                "create_block_entities": int(
                    sum(count for entity_id, count in block_entity_totals.items() if entity_id.startswith("create:"))
                ),
            },
            "top_entities": top_counter(entity_totals, 20),
            "top_block_entities": top_counter(block_entity_totals, 20),
            "top_items": top_counter(item_totals, 20),
            "hottest_chunks": hottest,
            "chunks": api_chunks,
        }

    def read_level_dat(self) -> dict[str, Any]:
        level_path = self.world_path / "level.dat"
        result: dict[str, Any] = {"available": False}
        if not level_path.exists():
            return result
        try:
            root = gzip_nbt(level_path)
            data = root.get("Data", root) if isinstance(root, dict) else {}
            result = {
                "available": True,
                "level_name": data.get("LevelName"),
                "data_version": data.get("DataVersion"),
                "spawn": {
                    "x": data.get("SpawnX"),
                    "y": data.get("SpawnY"),
                    "z": data.get("SpawnZ"),
                },
                "time": data.get("Time"),
                "day_time": data.get("DayTime"),
                "raining": bool(data.get("raining", 0)),
                "thundering": bool(data.get("thundering", 0)),
            }
        except Exception as exc:
            result = {"available": False, "error": str(exc)}
        return result

    def read_players(self) -> list[dict[str, Any]]:
        usercache = read_json(self.server_root / "usercache.json", [])
        names_by_uuid = {str(item.get("uuid")): item.get("name") for item in usercache if isinstance(item, dict)}
        stats_dir = self.world_path / "stats"
        playerdata_dir = self.world_path / "playerdata"
        players: dict[str, dict[str, Any]] = {}
        for stats_file in sorted(stats_dir.glob("*.json")) if stats_dir.exists() else []:
            uuid = stats_file.stem
            stats = read_json(stats_file, {})
            custom = ((stats.get("stats") or {}).get("minecraft:custom") or {}) if isinstance(stats, dict) else {}
            player = players.setdefault(uuid, {"uuid": uuid, "name": names_by_uuid.get(uuid) or uuid[:8]})
            play_ticks = int(custom.get("minecraft:play_time", custom.get("minecraft:play_one_minute", 0)) or 0)
            player["stats"] = {
                "play_hours": round(play_ticks / 20 / 3600, 1),
                "deaths": int(custom.get("minecraft:deaths", 0) or 0),
                "mob_kills": int(custom.get("minecraft:mob_kills", 0) or 0),
                "player_kills": int(custom.get("minecraft:player_kills", 0) or 0),
                "damage_dealt": round(float(custom.get("minecraft:damage_dealt", 0) or 0) / 10, 1),
                "damage_taken": round(float(custom.get("minecraft:damage_taken", 0) or 0) / 10, 1),
            }
            try:
                player["stats_mtime"] = datetime.fromtimestamp(stats_file.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
            except OSError:
                pass
        for data_file in sorted(playerdata_dir.glob("*.dat")) if playerdata_dir.exists() else []:
            uuid = data_file.stem
            player = players.setdefault(uuid, {"uuid": uuid, "name": names_by_uuid.get(uuid) or uuid[:8]})
            try:
                root = gzip_nbt_selected(
                    data_file,
                    {"Pos", "Dimension", "Health", "foodLevel", "XpLevel", "XpTotal"},
                    {},
                )
                pos = root.get("Pos") or []
                player["saved"] = {
                    "dimension": root.get("Dimension"),
                    "x": round(float(pos[0]), 1) if len(pos) > 0 else None,
                    "y": round(float(pos[1]), 1) if len(pos) > 1 else None,
                    "z": round(float(pos[2]), 1) if len(pos) > 2 else None,
                    "health": round(float(root.get("Health", 0) or 0), 1),
                    "food": int(root.get("foodLevel", 0) or 0),
                    "xp_level": int(root.get("XpLevel", 0) or 0),
                    "xp_total": int(root.get("XpTotal", 0) or 0),
                }
                player["playerdata_mtime"] = datetime.fromtimestamp(
                    data_file.stat().st_mtime, timezone.utc
                ).isoformat(timespec="seconds")
            except Exception as exc:
                player["saved_error"] = str(exc)
        return sorted(players.values(), key=lambda item: str(item.get("name", "")).lower())

    def read_log_stats(self) -> dict[str, Any]:
        log_path = self.server_root / "logs" / "latest.log"
        stats = {"available": False}
        if not log_path.exists():
            return stats
        try:
            size = log_path.stat().st_size
            with log_path.open("rb") as handle:
                if size > 2_000_000:
                    handle.seek(size - 2_000_000)
                raw = handle.read().decode("utf-8", errors="replace")
            keep_ups = re.findall(r"Running (\d+)ms or (\d+) ticks behind", raw)
            max_ms = max((int(ms) for ms, _ in keep_ups), default=0)
            stats = {
                "available": True,
                "latest_log_size": size,
                "cant_keep_up_count_tail": len(keep_ups),
                "max_ms_behind_tail": max_ms,
                "lootr_warning": "over 100 entries in the conversion list" in raw,
                "memory_warning": "more memory allocated" in raw,
            }
        except Exception as exc:
            stats = {"available": False, "error": str(exc)}
        return stats

    def scan(self) -> dict[str, Any]:
        started = time.time()
        dimensions = discover_dimensions(self.world_path)
        all_dimension_results: list[dict[str, Any]] = []
        file_count = cached_count = scanned_count = 0
        errors: list[str] = []
        active_file_paths: set[str] = set()

        for dimension in dimensions:
            entries: list[dict[str, Any]] = []
            for path, kind in self.file_entries_for_dimension(dimension):
                file_count += 1
                active_file_paths.add(str(path.resolve()))
                try:
                    entry, cached, file_errors = self.scan_file(path, kind, dimension.id)
                    if cached:
                        cached_count += 1
                    else:
                        scanned_count += 1
                    entries.append(entry)
                    errors.extend(file_errors[:5])
                except Exception as exc:
                    errors.append(f"{path}: {exc}")
            all_dimension_results.append(self.aggregate_dimension(dimension, entries))

        if self.config.get("cache_enabled", True):
            files = self.cache.setdefault("files", {})
            stale = [key for key in files if key not in active_file_paths]
            for key in stale:
                files.pop(key, None)
            atomic_write_json(self.cache_path, self.cache)

        totals = {
            "dimensions": len(all_dimension_results),
            "chunks": sum(dim["totals"]["chunks"] for dim in all_dimension_results),
            "score": round(sum(dim["totals"]["score"] for dim in all_dimension_results), 2),
            "entities": sum(dim["totals"]["entities"] for dim in all_dimension_results),
            "block_entities": sum(dim["totals"]["block_entities"] for dim in all_dimension_results),
            "items": sum(dim["totals"]["items"] for dim in all_dimension_results),
            "falling_blocks": sum(dim["totals"]["falling_blocks"] for dim in all_dimension_results),
            "villagers": sum(dim["totals"]["villagers"] for dim in all_dimension_results),
            "corpses": sum(dim["totals"]["corpses"] for dim in all_dimension_results),
            "create_block_entities": sum(dim["totals"]["create_block_entities"] for dim in all_dimension_results),
        }
        hottest = []
        for dim in all_dimension_results:
            for chunk in dim["hottest_chunks"][:20]:
                item = dict(chunk)
                item["dimension"] = dim["id"]
                item["dimension_name"] = dim["name"]
                hottest.append(item)
        hottest.sort(key=lambda item: item["score"], reverse=True)

        snapshot = {
            "app": {"name": "MC Admin Heatmap", "version": APP_VERSION},
            "generated_at": utc_now(),
            "scan": {
                "started_at": datetime.fromtimestamp(started, timezone.utc).isoformat(timespec="seconds"),
                "finished_at": utc_now(),
                "duration_seconds": round(time.time() - started, 2),
                "interval_seconds": int(self.config.get("world_scan_interval_seconds", 300) or 300),
                "files_total": file_count,
                "files_scanned": scanned_count,
                "files_cached": cached_count,
                "errors": errors[:100],
            },
            "world": {
                "path": str(self.world_path),
                "level": self.read_level_dat(),
                "totals": totals,
                "hottest_chunks": hottest[:50],
                "players": self.read_players(),
                "log": self.read_log_stats(),
            },
            "dimensions": all_dimension_results,
        }
        atomic_write_json(self.snapshot_path, snapshot)
        return snapshot


class RconError(Exception):
    pass


class RconClient:
    SERVERDATA_AUTH = 3
    SERVERDATA_EXECCOMMAND = 2
    SERVERDATA_RESPONSE_VALUE = 0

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
        length_raw = self.recv_exact(4)
        length = struct.unpack("<i", length_raw)[0]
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
            "players": {"online": 0, "max": None, "names": []},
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
            "players": {"online": 0, "max": None, "names": [], "positions": []},
            "tps": {"available": False, "min": None, "per_dimension": [], "raw": None, "command": None},
        }
        if not enabled:
            state["error"] = "RCON disabled"
            with self.lock:
                self.state = state
            return state
        if not port or not password:
            state["error"] = "RCON port/password not configured"
            with self.lock:
                self.state = state
            return state
        try:
            with RconClient(host, port, password, timeout) as rcon:
                state["online"] = True
                list_raw = rcon.command("list")
                state["players"] = self.parse_player_list(list_raw)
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
        except Exception as exc:
            state["error"] = str(exc)
        with self.lock:
            self.state = state
        return state

    def get(self) -> dict[str, Any]:
        with self.lock:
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


class DashboardState:
    def __init__(self, config: dict[str, Any], app_dir: Path):
        self.config = config
        self.app_dir = app_dir
        self.server_root = Path(config["server_root"]).resolve()
        self.scanner = WorldScanner(config, app_dir)
        self.live = LiveStatus(config, self.server_root)
        self.snapshot: dict[str, Any] = read_json(self.scanner.snapshot_path, {})
        self.lock = threading.Lock()
        self.stop_event = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self.scan_loop, daemon=True, name="world-scan-loop").start()
        threading.Thread(target=self.rcon_loop, daemon=True, name="rcon-loop").start()

    def scan_once(self) -> dict[str, Any]:
        snapshot = self.scanner.scan()
        with self.lock:
            self.snapshot = snapshot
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
        snapshot["served_at"] = utc_now()
        return snapshot


class DashboardHandler(SimpleHTTPRequestHandler):
    state: DashboardState | None = None
    static_root: Path | None = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(self.static_root), **kwargs)

    def log_message(self, fmt: str, *args: Any) -> None:
        sys.stderr.write("[%s] %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), fmt % args))

    def do_GET(self) -> None:
        if not self.check_auth():
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="MC Admin Heatmap"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path == "/api/state":
            self.send_json(self.state.build_state() if self.state else {"error": "state not ready"})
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


def load_config(config_path: Path | None, app_dir: Path) -> dict[str, Any]:
    server_root = app_dir.parents[0]
    cfg = default_config(server_root)
    if config_path and config_path.exists():
        cfg = deep_merge(cfg, read_json(config_path, {}))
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


if __name__ == "__main__":
    raise SystemExit(main())
