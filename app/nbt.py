from __future__ import annotations

import gzip
import re
import struct
import zlib
from pathlib import Path
from typing import Any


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
        elif tag_type in (TAG_FLOAT,):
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
            for _ in range(max(size, 0)):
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
            return [self.read_payload(item_type) for _ in range(max(size, 0))]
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
                result[name] = self.read_compound_selected(set(selector.get("fields", [])), selector.get("selectors", {}))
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
            for _ in range(size):
                self.skip_payload(item_type)
            return []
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
