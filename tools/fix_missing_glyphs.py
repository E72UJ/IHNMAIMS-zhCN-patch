#!/usr/bin/env python3
"""Add missing CJK glyphs into TMP font assets by repurposing unused CJK character records."""
import os, sys, struct, json, csv, shutil
import numpy as np
import UnityPy
from PIL import Image

WORK = r"C:\Users\lenovo\ihnm_work"
PKG = r"D:\剧情单点测试\IHNMAIMS_Data"
OUT = os.path.join(WORK, "final_zh_out")
sys.path.insert(0, r"D:\IHNMAIMS-zhCN-patch\tools")
import rebuild_fonts as rf
rf.FONT_PATH_GLOBAL = os.path.join(WORK, "fonts", "LXGWWenKai-Regular.ttf")

# missing chars per asset
MISSING = {
    "resources.assets": ["屏", "官", "菜", "滚", "着", "槽", "基", "递", "据", "软"],
    "sharedassets0.assets": ["菜", "屏", "滚", "着", "槽", "基", "递", "据", "软"],
    "sharedassets2.assets": ["菜", "屏", "滚", "着", "槽", "基", "递", "据", "软"],
}
TEX_PID = {"resources.assets": 33, "sharedassets0.assets": 5, "sharedassets2.assets": 8}
AW_AH = {"resources.assets": (4096, 4096), "sharedassets0.assets": (2048, 2048), "sharedassets2.assets": (2048, 2048)}

# collect chars used in current UI+levels strings
with open(r"D:\IHNMAIMS-zhCN-patch\translations\unity_ui_resources_assets.csv", encoding="utf-8-sig") as f:
    ui_texts = [r["text"] for r in csv.DictReader(f)]
levels = json.load(open(r"D:\IHNMAIMS-zhCN-patch\translations\unity_levels.json", encoding="utf-8"))
level_texts = [h["text"] for lf in levels for h in levels[lf]]
used_chars = set()
for t in ui_texts + level_texts:
    used_chars.update(t)

def find_cjk_record(raw, info, ch):
    # returns (record_offset, glyph_index)
    u = ord(ch)
    target = struct.pack("<II", 1, u)
    # char table records are 16 bytes: type, unicode, glyph_index, scale
    # locate using known char table start? parse_tmp doesn't expose offsets; search raw for pattern with scale=1.0
    needle = struct.pack("<III", 1, u, 0)  # prefix; need glyph index
    # safer: scan all offsets where 16-byte record matches
    needle2 = struct.pack("<II", 1, u)
    positions = []
    idx = 0
    while True:
        i = raw.find(needle2, idx)
        if i < 0: break
        if i + 16 <= len(raw):
            t, uu, gi, sc = struct.unpack_from("<4I", raw, i)
            if t == 1 and uu == u and sc == 0x3F800000 and gi in info["glyphs"]:
                positions.append((i, gi))
        idx = i + 1
    if len(positions) == 1:
        return positions[0]
    return None

def process(rel):
    src = os.path.join(PKG, rel)
    env = UnityPy.load(src)
    aw, ah = AW_AH[rel]
    # find MB with TMP font
    mb_obj = None; info = None
    for o in env.objects:
        if o.type.name != "MonoBehaviour": continue
        raw = o.get_raw_data()
        if len(raw) < 3000: continue
        r = rf.find_tmp(raw, aw, ah, want_cjk_capable=True)
        if r and (info is None or len(r["chars"]) > len(info["chars"])):
            info = r; mb_obj = o; raw_mb = raw
    assert info is not None
    # chars currently in font table
    table_chars = {chr(u) for u in info["chars"]}
    missing = [c for c in MISSING[rel] if c not in table_chars]
    if not missing:
        print(rel, "already complete"); return
    # candidates: CJK chars in table not used in current texts, excluding missing chars
    unused = sorted(c for c in table_chars if 0x4E00 <= ord(c) <= 0x9FFF and c not in used_chars and c not in missing)
    print(rel, "font chars", len(table_chars), "missing", "".join(missing), "unused cjk candidates", len(unused), "".join(unused[:20]))
    assert len(unused) >= len(missing), (len(unused), missing)
    sacrifices = unused[:len(missing)]

    # map glyph indices
    ch2gi = info["chars"]
    # need raw offset of char record in file: locate raw_mb in file? use bytes search for record patterns later
    data = bytearray(open(src, "rb").read())
    # texture pixels
    tex = [o for o in env.objects if o.path_id == TEX_PID[rel]][0].read()
    old_img = tex.image_data
    tex_pos = data.find(old_img)
    assert tex_pos >= 0 and data.find(old_img, tex_pos + 1) == -1
    pix = bytearray(old_img)
    arr = np.frombuffer(bytes(pix), dtype=np.uint8).reshape(ah, aw).copy()

    def raw_to_file_offset(raw, off, length=48):
        # find raw context around off in file
        start = max(0, off - 16)
        ctx = raw[start:off + length]
        pos = bytes(data).find(ctx)
        if pos < 0 or bytes(data).find(ctx, pos + 1) != -1:
            raise RuntimeError(f"cannot uniquely locate raw offset {off} in {rel}")
        return pos + (off - start)

    for miss_ch, sac_ch in zip(missing, sacrifices):
        sac_rec = find_cjk_record(raw_mb, info, sac_ch)
        assert sac_rec is not None, sac_ch
        rec_off, gi = sac_rec
        # patch unicode character in file: record layout: type(4), unicode(4), glyph_index(4), scale(4)
        foff = raw_to_file_offset(raw_mb, rec_off, length=16)
        t, old_u, g_i, sc = struct.unpack_from("<4I", data, foff)
        assert t == 1 and old_u == ord(sac_ch) and g_i == gi and sc == 0x3F800000
        struct.pack_into("<I", data, foff + 4, ord(miss_ch))
        # patch atlas glyph rect for gi using SDF generator
        met, (x, y, w, h) = info["glyphs"][gi]
        crop = arr[y:y+h, x:x+w].copy()
        new_crop = rf.make_sdf_patch_for_rect(crop, miss_ch)
        assert new_crop is not None, miss_ch
        arr[y:y+h, x:x+w] = new_crop
        print(f"  replaced {ord(sac_ch):04x}({sac_ch}) -> {ord(miss_ch):04x}({miss_ch}) gi={gi} rect={x},{y},{w},{h}")
    # write texture data
    data[tex_pos:tex_pos + len(old_img)] = arr.tobytes()
    out_path = os.path.join(OUT, "IHNMAIMS_Data", rel)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    open(out_path, "wb").write(data)
    print("  wrote", out_path)

if __name__ == "__main__":
    for rel in MISSING:
        process(rel)
    print("DONE")
