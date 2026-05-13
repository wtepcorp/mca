from __future__ import annotations

import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .common import APP_VERSION, CACHE_VERSION, atomic_write_json, read_json, utc_now
from .nbt import NbtReader, gzip_nbt, gzip_nbt_selected, iter_region_chunks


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


@dataclass
class DimensionSpec:
    id: str
    name: str
    path: Path
    region_dir: Path
    entities_dir: Path


def top_counter(counter: Counter[str], limit: int) -> dict[str, int]:
    return dict(counter.most_common(limit))


def discover_dimensions(world_path: Path) -> list[DimensionSpec]:
    dims: list[DimensionSpec] = []
    if (world_path / "region").exists() or (world_path / "entities").exists():
        dims.append(DimensionSpec("minecraft:overworld", "Overworld", world_path, world_path / "region", world_path / "entities"))
    if (world_path / "DIM-1" / "region").exists() or (world_path / "DIM-1" / "entities").exists():
        dims.append(DimensionSpec("minecraft:the_nether", "Nether", world_path / "DIM-1", world_path / "DIM-1" / "region", world_path / "DIM-1" / "entities"))
    if (world_path / "DIM1" / "region").exists() or (world_path / "DIM1" / "entities").exists():
        dims.append(DimensionSpec("minecraft:the_end", "The End", world_path / "DIM1", world_path / "DIM1" / "region", world_path / "DIM1" / "entities"))
    dimensions_dir = world_path / "dimensions"
    if dimensions_dir.exists():
        for namespace_dir in sorted(p for p in dimensions_dir.iterdir() if p.is_dir()):
            for dimension_dir in sorted(p for p in namespace_dir.iterdir() if p.is_dir()):
                if not ((dimension_dir / "region").exists() or (dimension_dir / "entities").exists()):
                    continue
                dim_id = f"{namespace_dir.name}:{dimension_dir.name}"
                dims.append(DimensionSpec(dim_id, dim_id, dimension_dir, dimension_dir / "region", dimension_dir / "entities"))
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
                        item_types[str(item.get("id") or "unknown")] += 1
                chunks[f"{chunk_x},{chunk_z}"] = {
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
                root = NbtReader(nbt_data).read_root_selected({"block_entities", "BlockEntities"}, BLOCK_ENTITY_SELECTORS)
                block_entities = root.get("block_entities") or root.get("BlockEntities") or []
                block_entity_types: Counter[str] = Counter()
                for block_entity in block_entities:
                    block_entity_types[str(block_entity.get("id") or "unknown")] += 1
                chunks[f"{chunk_x},{chunk_z}"] = {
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
                "create_block_entities": int(sum(count for entity_id, count in block_entity_types.items() if entity_id.startswith("create:"))),
                "top_entities": top_counter(entity_types, max_top),
                "top_block_entities": top_counter(block_entity_types, max_top),
                "top_items": top_counter(item_types, max_top),
            }
            chunk["score"] = self.score_chunk({"entity_types": entity_types, "block_entity_types": block_entity_types})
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
            "bounds": {"min_x": min_x, "max_x": max_x, "min_z": min_z, "max_z": max_z},
            "totals": {
                "chunks": len(api_chunks),
                "score": round(total_score, 2),
                "entities": total_entities,
                "block_entities": total_block_entities,
                "items": int(entity_totals.get("minecraft:item", 0)),
                "falling_blocks": int(entity_totals.get("minecraft:falling_block", 0)),
                "villagers": int(entity_totals.get("minecraft:villager", 0)),
                "corpses": int(entity_totals.get("corpse:corpse", 0)),
                "create_block_entities": int(sum(count for entity_id, count in block_entity_totals.items() if entity_id.startswith("create:"))),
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
                "spawn": {"x": data.get("SpawnX"), "y": data.get("SpawnY"), "z": data.get("SpawnZ")},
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
                root = gzip_nbt_selected(data_file, {"Pos", "Dimension", "Health", "foodLevel", "XpLevel", "XpTotal"}, {})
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
                player["playerdata_mtime"] = datetime.fromtimestamp(data_file.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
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
                    cached_count += 1 if cached else 0
                    scanned_count += 0 if cached else 1
                    entries.append(entry)
                    errors.extend(file_errors[:5])
                except Exception as exc:
                    errors.append(f"{path}: {exc}")
            all_dimension_results.append(self.aggregate_dimension(dimension, entries))

        if self.config.get("cache_enabled", True):
            files = self.cache.setdefault("files", {})
            for key in [key for key in files if key not in active_file_paths]:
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
