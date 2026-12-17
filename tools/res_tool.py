#!/usr/bin/env python3
"""SAGA engine RES resource tool for I Have No Mouth, and I Must Scream.

Handles:
  * parsing the RES container (resource table at end of file)
  * parsing/rebuilding the 16-bit-offset string tables used by SCRIPTS.RES and
    SCREAM.RES
  * Big5 decoding/encoding of classic in-game text

Layout references (ScummVM engines/saga/resource.cpp + saga.cpp loadStrings):
  RES file:  ... resources ... | table[count] (offset u32, size u32) | table_off u32 | count u32
  String table: u16 offsets (offsets are relative to start of the resource,
                with 64K wrap handled by ScummVM), NUL terminated strings.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path
from typing import Dict, List, Tuple


def parse_res(path: str | Path) -> Tuple[bytes, List[Tuple[int, int]]]:
    data = Path(path).read_bytes()
    table_off, count = struct.unpack_from("<II", data, len(data) - 8)
    if table_off != len(data) - 8 - 8 * count:
        raise ValueError(f"Invalid RES table offset in {path}: {table_off:#x}")
    table = [struct.unpack_from("<II", data, table_off + i * 8) for i in range(count)]
    return data, table


def get_resource(data: bytes, table: List[Tuple[int, int]], rid: int) -> bytes:
    off, size = table[rid]
    return data[off:off + size]


def rebuild_res(original_path: str | Path, replacements: Dict[int, bytes], out_path: str | Path) -> None:
    """Copy a RES file replacing selected resources and rewriting the table."""
    data, table = parse_res(original_path)
    out = bytearray()
    new_table: List[Tuple[int, int]] = []
    for rid, (off, size) in enumerate(table):
        blob = replacements.get(rid, data[off:off + size])
        new_off = len(out)
        out += blob
        new_table.append((new_off, len(blob)))
    table_off = len(out)
    for off, size in new_table:
        out += struct.pack("<II", off, size)
    out += struct.pack("<II", table_off, len(table))
    Path(out_path).write_bytes(out)


def load_strings_raw(buf: bytes) -> List[bytes]:
    """Replicate ScummVM SagaEngine::loadStrings() and return raw byte strings."""
    if not buf:
        return []
    count = struct.unpack_from("<H", buf, 0)[0] // 2
    pos = 0
    prev = 0
    offsets: List[int] = []
    ui = 0
    while ui < count and pos + 2 <= len(buf):
        off = struct.unpack_from("<H", buf, pos)[0]
        pos += 2
        if prev > off:
            off += 65536
        prev = off
        if off == len(buf):
            break
        if off > len(buf):
            break
        offsets.append(off)
        ui += 1
    base = pos
    result: List[bytes] = []
    for off in offsets:
        start = off - base
        if start < 0 or base + start >= len(buf):
            result.append(b"")
            continue
        end = buf.find(b"\0", base + start)
        result.append(buf[base + start:end if end >= 0 else len(buf)])
    return result


def build_strings_table(strings: List[bytes]) -> bytes:
    """Build a string table accepted by SagaEngine::loadStrings()."""
    n = len(strings)
    header_len = (n + 1) * 2
    body = bytearray()
    offsets: List[int] = []
    cur = header_len
    for s in strings:
        offsets.append(cur)
        body += s + b"\0"
        cur += len(s) + 1
    offsets.append(cur)
    if cur >= 131072:
        raise ValueError(f"string table too large for 16-bit offset scheme: {cur}")
    header = bytearray()
    for off in offsets:
        header += struct.pack("<H", off & 0xFFFF)
    return bytes(header + body)


def decode_big5(raw: bytes) -> str:
    return raw.decode("big5", errors="replace")


def encode_big5(text: str) -> bytes:
    return text.encode("big5")


# Meta resources per chapter (ScummVM Resource_RES::metaResourceTable)
CHAPTER_META_RIDS = [0, 326, 517, 677, 805, 968, 1165, 0, 1271]


def parse_meta_resource(blob: bytes) -> dict:
    (scene_index, object_count) = struct.unpack_from("<hh", blob, 0)
    objects_strings_rid = struct.unpack_from("<i", blob, 4)[0]
    (actor_count,) = struct.unpack_from("<h", blob, 20)
    actors_strings_rid = struct.unpack_from("<i", blob, 22)[0]
    return {
        "scene_index": scene_index,
        "object_count": object_count,
        "objects_strings_rid": objects_strings_rid,
        "actor_count": actor_count,
        "actors_strings_rid": actors_strings_rid,
    }


if __name__ == "__main__":
    if len(sys.argv) >= 2:
        d, t = parse_res(sys.argv[1])
        print(f"{sys.argv[1]}: {len(t)} resources, file size {len(d)}")
        for rid, (off, size) in enumerate(t[:min(40, len(t))]):
            print(f"  #{rid}: off={off:#x} size={size}")
