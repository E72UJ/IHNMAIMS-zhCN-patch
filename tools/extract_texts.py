#!/usr/bin/env python3
"""Extract all translatable text from the localized (zh-CN) IHNMAIMS data files.

Outputs to ../translations:
  unity_ui_resources_assets.json   - localization CSV blocks stored in resources.assets
  unity_ui_resources_assets.csv    - English/zh-CN block as CSV
  unity_levels.json                - human-readable CJK strings in level0/2/3/5
  classic_scripts.json/.csv        - 7 dialogue string tables from SCRIPTS.RES
  classic_main_strings.json        - 55 verb/menu strings from SCREAM.RES #21
  classic_object_actor_strings.json- chapter object/actor names from SCREAM.RES

Usage:
  python tools/extract_texts.py [--data-dir <IHNMAIMS_Data>] [--out-dir <translations>]
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import res_tool  # noqa: E402

DEFAULT_DATA_DIR = r"D:\剧情单点测试\IHNMAIMS_Data"

CJK_RE = re.compile(rb"(?:[\xe4-\xe9][\x80-\xbf]{2}|[\xe3\xef][\x80-\xbf]{2}|[\xe2][\x80-\xbf]{2}|[\x20-\x7e]|\r|\n){2,}")


def extract_ui_blocks(assets_path: Path):
    d = assets_path.read_bytes()
    langs = [b"ENGLISH", b"FRENCH", b"GERMAN", b"SPANISH", b"ITALIAN"]
    blocks = []
    for name in langs:
        i = d.find(name)
        if i < 0:
            continue
        # length-prefixed UTF-8 string (NUL terminated), padded so the following
        # u32 size field is 4-byte aligned
        size_off = (i + len(name) + 1 + 3) & ~3
        size = struct.unpack_from("<I", d, size_off)[0]
        start = size_off + 4
        raw = d[start:start + size]
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("utf-8", errors="replace")
        rows = []
        reader = csv.reader(io.StringIO(text, newline=""))
        for row in reader:
            if not row or row[0] in ("ID", "TEXT") or len(row) < 2:
                continue
            rows.append({"key": row[0], "text": row[1], "flag": row[2] if len(row) > 2 else ""})
        blocks.append({"language_block": name.decode(), "offset": start, "byte_length": size, "entries": rows})
    return blocks


def extract_level_texts(level_path: Path):
    d = level_path.read_bytes()
    hits = []
    for m in CJK_RE.finditer(d):
        seg = m.group()
        try:
            t = seg.decode("utf-8")
        except UnicodeDecodeError:
            continue
        if not any("\u4e00" <= c <= "\u9fff" for c in t):
            continue
        # filter obvious binary garbage: tiny strings mixing CJK with random ascii letters/digits
        if len(t) <= 3 and re.search(r"[A-Za-z0-9]", t):
            continue
        # strip surrounding control/newline noise
        t = t.strip("\r\n")
        if not t:
            continue
        hits.append({"offset": m.start(), "byte_length": len(seg), "text": t})
    return hits


def extract_classic(data_dir: Path, out_dir: Path):
    scream_path = data_dir / "StreamingAssets/disk_EN/scream/SCREAM.RES"
    scripts_path = data_dir / "StreamingAssets/disk_EN/scream/SCRIPTS.RES"
    sd, st = res_tool.parse_res(scream_path)
    cd, ct = res_tool.parse_res(scripts_path)

    scripts = {}
    all_rows = []
    for rid in (1, 3, 5, 7, 9, 11, 15):
        buf = res_tool.get_resource(cd, ct, rid)
        raw_strings = res_tool.load_strings_raw(buf)
        decoded = [res_tool.decode_big5(x) for x in raw_strings]
        scripts[str(rid)] = decoded
        for idx, text in enumerate(decoded):
            all_rows.append((rid, idx, text))
    with open(out_dir / "classic_scripts.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["resource_id", "index", "text_big5_traditional"])
        for rid, idx, text in all_rows:
            w.writerow([rid, idx, text])
    (out_dir / "classic_scripts.json").write_text(
        json.dumps(scripts, ensure_ascii=False, indent=1), encoding="utf-8")

    main_buf = res_tool.get_resource(sd, st, 21)
    main_strings = [res_tool.decode_big5(x) for x in res_tool.load_strings_raw(main_buf)]
    (out_dir / "classic_main_strings.json").write_text(
        json.dumps(main_strings, ensure_ascii=False, indent=1), encoding="utf-8")

    chapter_strings = {}
    for chapter, rid in enumerate(res_tool.CHAPTER_META_RIDS):
        if rid == 0:
            continue
        meta = res_tool.parse_meta_resource(res_tool.get_resource(sd, st, rid))
        entry = {"meta_resource_id": rid}
        for label, srid in (("objects", meta["objects_strings_rid"]),
                            ("actors", meta["actors_strings_rid"])):
            if srid <= 0:
                continue
            buf = res_tool.get_resource(sd, st, srid)
            raw_strings = res_tool.load_strings_raw(buf)
            entry[label] = {
                "resource_id": srid,
                "strings": [res_tool.decode_big5(x) for x in raw_strings],
            }
        chapter_strings[str(chapter)] = entry
    (out_dir / "classic_object_actor_strings.json").write_text(
        json.dumps(chapter_strings, ensure_ascii=False, indent=1), encoding="utf-8")

    return len(all_rows), len(main_strings), chapter_strings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=DEFAULT_DATA_DIR)
    ap.add_argument("--out-dir", default=str(Path(__file__).resolve().parent.parent / "translations"))
    args = ap.parse_args()
    data_dir = Path(args.data_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    blocks = extract_ui_blocks(data_dir / "resources.assets")
    (out_dir / "unity_ui_resources_assets.json").write_text(
        json.dumps(blocks, ensure_ascii=False, indent=1), encoding="utf-8")
    en = next((b for b in blocks if b["language_block"] == "ENGLISH"), None)
    if en:
        with open(out_dir / "unity_ui_resources_assets.csv", "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["key", "text", "flag"])
            for row in en["entries"]:
                w.writerow([row["key"], row["text"], row["flag"]])
    print("UI resource blocks:", [(b["language_block"], len(b["entries"])) for b in blocks])

    levels = {}
    for name in ("level0", "level2", "level3", "level5"):
        hits = extract_level_texts(data_dir / name)
        levels[name] = hits
        print(f"{name}: {len(hits)} CJK strings")
    (out_dir / "unity_levels.json").write_text(
        json.dumps(levels, ensure_ascii=False, indent=1), encoding="utf-8")

    n_scripts, n_main, chapters = extract_classic(data_dir, out_dir)
    print("classic scripts strings:", n_scripts, "main strings:", n_main,
          "chapters:", {k: {kk: len(vv.get('strings', [])) for kk, vv in v.items() if isinstance(vv, dict)}
                        for k, v in chapters.items()})


if __name__ == "__main__":
    main()
