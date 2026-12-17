#!/usr/bin/env python3
"""Rebuild all Chinese bitmap/SDF fonts with a replacement TTF font (default: LXGW WenKai).

Targets (given a localized zh-CN base data dir, e.g. the WQY-font build of this patch):
  1. IHNMAIMS_Data/StreamingAssets/disk_EN/scream/SCREAM.RES resource #2
     - 16x15 1-bit bitmap CJK font (Big5 slot layout; traditional slot -> OpenCC t2s glyph)
     - 8x15 1-bit ASCII glyphs
  2. IHNMAIMS_Data/resources.assets           TMP "ARIAL SDF" 4096x4096 Alpha8 atlas
  3. IHNMAIMS_Data/sharedassets0.assets       TMP "kimberley bl" 2048x2048 Alpha8 atlas
  4. IHNMAIMS_Data/sharedassets2.assets       TMP "kimberley bl" 2048x2048 Alpha8 atlas

Usage:
  python tools/rebuild_fonts.py --data-dir "<base>/IHNMAIMS_Data" --out-dir build/base \
         --font fonts/LXGWWenKai-Regular.ttf
"""
from __future__ import annotations

import argparse
import os
import shutil
import struct
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage
from PIL import Image, ImageDraw, ImageFont
import UnityPy
import opencc

sys.path.insert(0, str(Path(__file__).resolve().parent))
import res_tool  # noqa: E402

TMP_SEARCH_LIMIT = 200000
TMP_GLYPH_STRIDE = 52
TMP_CHAR_STRIDE = 16


# ---------------------------------------------------------------------------
# Classic 16x15 bitmap font
# ---------------------------------------------------------------------------
def build_slot_map():
    cur = 1286
    code_to_off = {}
    def add(head, tail):
        nonlocal cur
        code_to_off[(head << 8) | tail] = cur
        cur += 30
    for head in range(0xa4, 0xc6):
        for tail in range(0x40, 0x7f): add(head, tail)
        for tail in range(0xa1, 0xff): add(head, tail)
    for tail in range(0x40, 0x7f): add(0xc6, tail)
    for head in range(0xc9, 0xfa):
        for tail in range(0x40, 0x7f): add(head, tail)
        for tail in range(0xa1, 0xff): add(head, tail)
    for head in range(0xa1, 0xa3):
        for tail in range(0x40, 0x7f): add(head, tail)
        for tail in range(0xa1, 0xff): add(head, tail)
    for tail in range(0x40, 0x7f): add(0xa3, tail)
    for tail in range(0xa1, 0xc0): add(0xa3, tail)
    return code_to_off, cur


CODE_TO_OFF, START_ASCII = build_slot_map()
FONT_SIZE = START_ASCII + 256 * 15


def render_classic_bitmap(ch, font, thresh):
    img = Image.new("L", (16, 15), 0)
    ImageDraw.Draw(img).text((0, 0), ch, font=font, fill=255)
    px = img.load()
    out = bytearray()
    for y in range(15):
        b0 = b1 = 0
        for x in range(8):
            if px[x, y] >= thresh: b0 |= 1 << (7 - x)
        for x in range(8, 16):
            if px[x, y] >= thresh: b1 |= 1 << (7 - (x - 8))
        out.append(b0); out.append(b1)
    return bytes(out)


def render_ascii_bitmap(ch, font, thresh):
    img = Image.new("L", (8, 15), 0)
    ImageDraw.Draw(img).text((0, 0), ch, font=font, fill=255)
    px = img.load()
    out = bytearray()
    for y in range(15):
        b = 0
        for x in range(8):
            if px[x, y] >= thresh: b |= 1 << (7 - x)
        out.append(b)
    return bytes(out)


def build_classic_font(data_dir: Path, font_path: str, out_root: Path, thresh: int = 100):
    scream_path = data_dir / "StreamingAssets/disk_EN/scream/SCREAM.RES"
    d, tab = res_tool.parse_res(scream_path)
    off, size = tab[2]
    old_font = bytearray(d[off:off + size])
    if len(old_font) != FONT_SIZE:
        raise ValueError(f"unexpected Chinese font resource size: {len(old_font)} != {FONT_SIZE}")
    new_font = bytearray(old_font)  # keep header bytes
    pil_font = ImageFont.truetype(font_path, 15)
    cc = opencc.OpenCC("t2s")
    filled = converted = 0
    for code, goff in CODE_TO_OFF.items():
        if not any(old_font[goff:goff + 30]):
            continue
        filled += 1
        try:
            trad = bytes([code >> 8, code & 0xff]).decode("big5")
        except Exception:
            continue
        simp = cc.convert(trad)
        if len(simp) != 1:
            simp = trad
        elif simp != trad:
            converted += 1
        new_font[goff:goff + 30] = render_classic_bitmap(simp, pil_font, thresh)
    for c in range(256):
        off_a = START_ASCII + c * 15
        new_font[off_a:off_a + 15] = (render_ascii_bitmap(chr(c), pil_font, thresh)
                                      if 32 <= c < 127 else b"\0" * 15)
    print(f"classic font: filled slots {filled}, simplified remaps {converted}")
    out_res = out_root / "IHNMAIMS_Data/StreamingAssets/disk_EN/scream/SCREAM.RES"
    out_res.parent.mkdir(parents=True, exist_ok=True)
    res_tool.rebuild_res(scream_path, {2: bytes(new_font)}, out_res)
    print("wrote", out_res)


# ---------------------------------------------------------------------------
# Unity TextMeshPro SDF font assets
# ---------------------------------------------------------------------------
def parse_tmp_at(raw: bytes, q: int, aw: int, ah: int):
    c = struct.unpack_from("<I", raw, q)[0]
    if not (10 <= c <= 20000) or q + 4 + c * TMP_GLYPH_STRIDE + 4 > len(raw):
        return None
    glyphs = {}
    prev = -1
    for i in range(c):
        r = raw[q + 4 + TMP_GLYPH_STRIDE * i: q + 4 + TMP_GLYPH_STRIDE * (i + 1)]
        idx = struct.unpack_from("<I", r, 0)[0]
        met = struct.unpack_from("<5f", r, 4)
        x, y, w, h = struct.unpack_from("<4i", r, 24)
        scale, atlas, tail = struct.unpack_from("<3I", r, 40)
        if (scale != 0x3f800000 or atlas != 0 or tail != 0 or x < 0 or y < 0 or
                w < 0 or h < 0 or x + w > aw or y + h > ah or idx <= prev):
            return None
        prev = idx
        glyphs[idx] = (met, (x, y, w, h))
    coff = q + 4 + c * TMP_GLYPH_STRIDE
    ccnt = struct.unpack_from("<I", raw, coff)[0]
    if not (10 <= ccnt <= 20000) or coff + 4 + ccnt * TMP_CHAR_STRIDE > len(raw):
        return None
    chars = {}
    for i in range(ccnt):
        t, u, gi, sc = struct.unpack_from("<4I", raw, coff + 4 + TMP_CHAR_STRIDE * i)
        if t != 1 or sc != 0x3f800000 or gi not in glyphs or u > 0x10FFFF:
            return None
        chars[u] = gi
    return {"glyphs": glyphs, "chars": chars}


def find_tmp(raw: bytes, aw: int, ah: int, want_cjk_capable: bool = True):
    best = None
    for q in range(0, min(len(raw) - 4, TMP_SEARCH_LIMIT)):
        c = struct.unpack_from("<I", raw, q)[0]
        if not (50 <= c <= 20000):
            continue
        if q + 4 + c * TMP_GLYPH_STRIDE + 4 > len(raw):
            continue
        if struct.unpack_from("<I", raw, q + 4 + 40)[0] != 0x3f800000:
            continue
        r = parse_tmp_at(raw, q, aw, ah)
        if not r:
            continue
        cjk = sum(1 for u in r["chars"] if 0x4E00 <= u <= 0x9FFF)
        if want_cjk_capable and cjk == 0:
            continue
        if best is None or len(r["chars"]) > len(best["chars"]):
            best = r
    return best


def render_glyph_mask(ch: str, px_size: int, supersample: int):
    f = ImageFont.truetype(FONT_PATH_GLOBAL, px_size * supersample)
    canvas = Image.new("L", (px_size * supersample * 2, px_size * supersample * 2), 0)
    ImageDraw.Draw(canvas).text((px_size * supersample // 2, px_size * supersample // 2), ch, font=f, fill=255)
    arr = np.array(canvas) >= 128
    ys, xs = np.where(arr)
    if len(xs) == 0:
        return None
    return arr[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def make_sdf_patch_for_rect(old_crop: np.ndarray, ch: str, spread: float = 6.0):
    """Return new alpha crop (same shape) with TMP-compatible SDF, bottom-up row order."""
    # TMP atlas raw pixel rows are stored bottom-up; flip to true orientation first
    old_crop = old_crop[::-1]
    h, w = old_crop.shape
    ink = old_crop >= 128
    ys, xs = np.where(ink)
    if len(xs) == 0:
        return None
    obx0, obx1, oby0, oby1 = xs.min(), xs.max(), ys.min(), ys.max()
    obw, obh = obx1 - obx0 + 1, oby1 - oby0 + 1
    SS = 4
    px_size = 71  # em size used by the base font asset
    hi = render_glyph_mask(ch, px_size, SS)
    if hi is None:
        return None
    ih, iw = hi.shape
    scale_to_target = min(obw / (iw / SS), obh / (ih / SS))
    tw = max(1, int(round((iw / SS) * scale_to_target)))
    th = max(1, int(round((ih / SS) * scale_to_target)))
    tx0 = max(0, min(w - tw, obx0 + (obw - tw) // 2))
    ty0 = max(0, min(h - th, oby0 + (obh - th) // 2))
    GH, GW = h * SS, w * SS
    grid = np.zeros((GH, GW), dtype=bool)
    im = Image.fromarray((hi.astype(np.uint8) * 255)).resize((tw * SS, th * SS), Image.LANCZOS)
    m = np.array(im) >= 128
    grid[ty0 * SS:ty0 * SS + m.shape[0], tx0 * SS:tx0 * SS + m.shape[1]] = \
        m[:GH - ty0 * SS, :GW - tx0 * SS]
    signed_hi = ndimage.distance_transform_edt(grid) - ndimage.distance_transform_edt(~grid)
    alpha_hi = np.clip(128.0 + signed_hi * (255.0 / (2.0 * spread)) / SS, 0, 255)
    alpha = alpha_hi.reshape(h, SS, w, SS).mean(axis=(1, 3))
    alpha = np.clip(np.round(alpha), 0, 255).astype(np.uint8)
    return alpha[::-1].copy()  # back to bottom-up storage


FONT_PATH_GLOBAL = ""


def process_asset(rel: str, tex_pid: int, aw: int, ah: int, data_dir: Path, out_root: Path):
    # rel is relative to the IHNMAIMS_Data directory; output mirrors IHNMAIMS_Data/<rel>
    src_path = data_dir / rel
    env = UnityPy.load(str(src_path))
    tex = [o for o in env.objects if o.path_id == tex_pid][0].read()
    if (tex.m_Width, tex.m_Height, tex.m_TextureFormat) != (aw, ah, 1):
        raise ValueError(f"unexpected texture properties {tex.m_Name} {tex.m_Width}x{tex.m_Height} fmt={tex.m_TextureFormat}")
    pix = bytearray(tex.image_data)
    info = None
    for o in env.objects:
        if o.type.name != "MonoBehaviour":
            continue
        raw = o.get_raw_data()
        if len(raw) < 3000:
            continue
        r = find_tmp(raw, aw, ah, want_cjk_capable=True)
        if r and (info is None or len(r["chars"]) > len(info["chars"])):
            info = r
    if info is None:
        raise RuntimeError(f"no CJK-capable TMP font asset found in {rel}")
    print(f"{rel}: atlas {tex.m_Name} {aw}x{ah}, glyphs={len(info['glyphs'])}, chars={len(info['chars'])}")
    gi2u = {}
    for u, gi in info["chars"].items():
        gi2u.setdefault(gi, u)
    arr = np.frombuffer(bytes(pix), dtype=np.uint8).reshape(ah, aw).copy()
    done = 0
    for gi, u in gi2u.items():
        met, (x, y, w, h) = info["glyphs"][gi]
        if w <= 0 or h <= 0:
            continue
        crop = arr[y:y + h, x:x + w]
        if crop.max() < 128:
            continue
        new_crop = make_sdf_patch_for_rect(crop.copy(), chr(u))
        if new_crop is None:
            continue
        arr[y:y + h, x:x + w] = new_crop
        done += 1
    print(f"  regenerated {done} glyphs")
    old_img = tex.image_data
    data = bytearray(src_path.read_bytes())
    pos = data.find(old_img)
    if pos < 0 or data.find(old_img, pos + 1) != -1:
        raise RuntimeError("texture pixel block not uniquely located in asset file")
    data[pos:pos + len(old_img)] = arr.tobytes()
    out_path = out_root / "IHNMAIMS_Data" / rel
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(data)
    print("  wrote", out_path)


def main():
    global FONT_PATH_GLOBAL
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True, help="path to base IHNMAIMS_Data directory")
    ap.add_argument("--font", default=str(Path(__file__).resolve().parent.parent / "fonts/LXGWWenKai-Regular.ttf"))
    ap.add_argument("--out-dir", required=True, help="output root that will receive IHNMAIMS_Data/...")
    ap.add_argument("--thresh", type=int, default=100)
    ap.add_argument("--skip-tmp", action="store_true")
    ap.add_argument("--skip-classic", action="store_true")
    args = ap.parse_args()

    FONT_PATH_GLOBAL = args.font
    data_dir = Path(args.data_dir)
    out_root = Path(args.out_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    if not args.skip_classic:
        build_classic_font(data_dir, args.font, out_root, thresh=args.thresh)
    if not args.skip_tmp:
        process_asset("resources.assets", 33, 4096, 4096, data_dir, out_root)
        process_asset("sharedassets0.assets", 5, 2048, 2048, data_dir, out_root)
        process_asset("sharedassets2.assets", 8, 2048, 2048, data_dir, out_root)


if __name__ == "__main__":
    main()
