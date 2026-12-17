#!/usr/bin/env python3
"""Build binary patches + manifest from original English files and localized files.

Usage:
  python tools/build_patches.py --original <dir> --localized <dir>

The original dir must contain the 12 original files with the game-relative layout:
  GameAssembly.dll
  IHNMAIMS_Data/level0
  IHNMAIMS_Data/level2
  IHNMAIMS_Data/level3
  IHNMAIMS_Data/level5
  IHNMAIMS_Data/resources.assets
  IHNMAIMS_Data/sharedassets0.assets
  IHNMAIMS_Data/sharedassets2.assets
  IHNMAIMS_Data/Plugins/x86_64/DosEmu.dll
  IHNMAIMS_Data/StreamingAssets/disk_EN/scream/S.prg
  IHNMAIMS_Data/StreamingAssets/disk_EN/scream/SCREAM.RES
  IHNMAIMS_Data/StreamingAssets/disk_EN/scream/SCRIPTS.RES
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import bsdiff4

FILES = [
    "GameAssembly.dll",
    "IHNMAIMS_Data/level0",
    "IHNMAIMS_Data/level2",
    "IHNMAIMS_Data/level3",
    "IHNMAIMS_Data/level5",
    "IHNMAIMS_Data/resources.assets",
    "IHNMAIMS_Data/sharedassets0.assets",
    "IHNMAIMS_Data/sharedassets2.assets",
    "IHNMAIMS_Data/Plugins/x86_64/DosEmu.dll",
    "IHNMAIMS_Data/StreamingAssets/disk_EN/scream/S.prg",
    "IHNMAIMS_Data/StreamingAssets/disk_EN/scream/SCREAM.RES",
    "IHNMAIMS_Data/StreamingAssets/disk_EN/scream/SCRIPTS.RES",
]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def byte_diff_ranges(old: bytes, new: bytes):
    n = min(len(old), len(new))
    ranges = []
    i = 0
    while i < n:
        if old[i] != new[i]:
            s = i
            while i < n and old[i] != new[i]:
                i += 1
            ranges.append({
                "offset": s,
                "length": i - s,
                "old_hex": old[s:i].hex(),
                "new_hex": new[s:i].hex(),
            })
        else:
            i += 1
    if len(old) != len(new):
        ranges.append({"offset": n, "length": len(new) - n,
                       "old_hex": old[n:].hex(), "new_hex": new[n:].hex()})
    return ranges


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--original", required=True)
    ap.add_argument("--localized", required=True)
    ap.add_argument("--repo", default=str(Path(__file__).resolve().parent.parent))
    args = ap.parse_args()
    orig_root = Path(args.original)
    loc_root = Path(args.localized)
    repo = Path(args.repo)
    patch_dir = repo / "patches"
    patch_dir.mkdir(parents=True, exist_ok=True)

    manifest = {"files": []}
    for rel in FILES:
        op = orig_root / rel
        lp = loc_root / rel
        if not op.exists() or not lp.exists():
            raise SystemExit(f"missing file: {op if not op.exists() else lp}")
        old = op.read_bytes()
        new = lp.read_bytes()
        patch_rel = "patches/" + rel + ".bsdiff"
        patch_path = repo / patch_rel
        patch_path.parent.mkdir(parents=True, exist_ok=True)
        diff = bsdiff4.diff(old, new)
        patch_path.write_bytes(diff)
        entry = {
            "path": rel,
            "original_size": len(old),
            "original_sha256": hashlib.sha256(old).hexdigest(),
            "localized_size": len(new),
            "localized_sha256": hashlib.sha256(new).hexdigest(),
            "patch": patch_rel,
            "patch_size": len(diff),
            "patch_sha256": hashlib.sha256(diff).hexdigest(),
        }
        manifest["files"].append(entry)
        print(f"{rel}: {len(old)} -> {len(new)}, patch {len(diff)} bytes")
        if rel == "GameAssembly.dll":
            (patch_dir / "GameAssembly.dll.bytes.json").write_text(
                json.dumps(byte_diff_ranges(old, new), indent=1), encoding="utf-8")
    (repo / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print("manifest written")


if __name__ == "__main__":
    main()
