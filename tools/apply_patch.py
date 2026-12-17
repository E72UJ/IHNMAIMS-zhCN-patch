#!/usr/bin/env python3
"""Apply (or restore) the IHNMAIMS Simplified Chinese patch to a Steam game dir.

Usage:
  python tools/apply_patch.py --game-dir "D:\\SteamLibrary\\steamapps\\common\\IHNMAIMS"
  python tools/apply_patch.py --game-dir ... --verify
  python tools/apply_patch.py --game-dir ... --restore
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

try:
    import bsdiff4
except ImportError:
    print("Please install dependencies first: pip install -r requirements.txt")
    raise

REPO = Path(__file__).resolve().parent.parent
BACKUP_DIR_NAME = "_ihnm_zh_patch_backup"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest():
    return json.loads((REPO / "manifest.json").read_text(encoding="utf-8"))


def apply_patch(game_dir: Path, verify_only: bool = False) -> int:
    manifest = load_manifest()
    backup_root = game_dir / BACKUP_DIR_NAME
    ok = True
    for item in manifest["files"]:
        rel = item["path"]
        dst = game_dir / rel
        if not dst.exists():
            print(f"[MISSING] {rel}")
            ok = False
            continue
        cur_hash = sha256_file(dst)
        if cur_hash == item["localized_sha256"]:
            print(f"[OK already] {rel}")
            continue
        if cur_hash != item["original_sha256"]:
            print(f"[UNKNOWN VERSION] {rel} sha256={cur_hash}")
            print("  -> your game files differ from the supported version; run Steam 'Verify integrity' first")
            ok = False
            continue
        if verify_only:
            print(f"[NEEDS PATCH] {rel}")
            ok = False
            continue
        old = dst.read_bytes()
        patch = (REPO / item["patch"]).read_bytes()
        new = bsdiff4.patch(old, patch)
        if sha256_bytes(new) != item["localized_sha256"]:
            print(f"[PATCH VERIFY FAILED] {rel}")
            ok = False
            continue
        # backup original
        bkp = backup_root / rel
        bkp.parent.mkdir(parents=True, exist_ok=True)
        if not bkp.exists():
            shutil.copy2(dst, bkp)
        tmp = dst.with_suffix(dst.suffix + ".zh_tmp")
        tmp.write_bytes(new)
        tmp.replace(dst)
        print(f"[PATCHED] {rel} ({len(old)} -> {len(new)} bytes)")
    if verify_only and ok:
        print("All files match the localized version.")
    return 0 if ok else 2


def restore(game_dir: Path) -> int:
    manifest = load_manifest()
    backup_root = game_dir / BACKUP_DIR_NAME
    ok = True
    for item in manifest["files"]:
        rel = item["path"]
        bkp = backup_root / rel
        dst = game_dir / rel
        if not bkp.exists():
            print(f"[NO BACKUP] {rel}")
            ok = False
            continue
        if sha256_file(bkp) != item["original_sha256"]:
            print(f"[BACKUP MISMATCH] {rel}")
            ok = False
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(bkp, dst)
        print(f"[RESTORED] {rel}")
    return 0 if ok else 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game-dir", required=True)
    ap.add_argument("--verify", action="store_true", help="only check status")
    ap.add_argument("--restore", action="store_true", help="restore originals from backup")
    args = ap.parse_args()
    game_dir = Path(args.game_dir)
    if not (game_dir / "IHNMAIMS.exe").exists():
        print(f"Not a valid IHNMAIMS game dir: {game_dir}")
        sys.exit(1)
    if args.restore:
        sys.exit(restore(game_dir))
    sys.exit(apply_patch(game_dir, verify_only=args.verify))


if __name__ == "__main__":
    main()
