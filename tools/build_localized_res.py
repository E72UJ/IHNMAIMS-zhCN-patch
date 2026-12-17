#!/usr/bin/env python3
"""Build localized zh-CN (Mainland Simplified) SCRIPTS.RES, SCREAM.RES and font resource."""
import json, os, sys, struct, shutil
from collections import Counter
from PIL import Image, ImageDraw, ImageFont

WORK = r"C:\Users\lenovo\ihnm_work"
PKG = r"D:\剧情单点测试\IHNMAIMS_Data"
OUT = os.path.join(WORK, "final_zh_out")
FONT_TTF = os.path.join(WORK, "fonts", "LXGWWenKai-Regular.ttf")
sys.path.insert(0, r"D:\IHNMAIMS-zhCN-patch\tools")
import res_tool

# Big5 slot code list in the exact order expected by loadChineseFontIHNM / DOS S.EXE
def build_slot_order():
    cur = 1286
    code_to_off = {}
    order = []
    def add(head, tail):
        nonlocal cur
        code = (head << 8) | tail
        code_to_off[code] = cur
        order.append(code)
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
    return code_to_off, order, cur

CODE_TO_OFF, CODE_ORDER, START_ASCII = build_slot_order()
FONT_SIZE = START_ASCII + 256 * 15

loc = json.load(open(os.path.join(WORK, "classic_localized.json"), encoding="utf-8"))
scene = json.load(open(os.path.join(WORK, "classic_scene_strings.json"), encoding="utf-8"))

# collect all non-ASCII chars
chars = set()
def collect(s):
    for ch in s:
        if ord(ch) >= 128:
            chars.add(ch)
for rid, arr in loc["scripts"].items():
    for t in arr: collect(t)
for t in loc["main"]: collect(t)
for ch, dd in loc["objects_actors"].items():
    for kind, arr in dd.items():
        for t in arr: collect(t)
for rid, arr in scene.items():
    for t in arr: collect(t)
chars = sorted(chars)
print("unique non-ASCII chars:", len(chars), "slots:", len(CODE_ORDER))
assert len(chars) <= len(CODE_ORDER)
char2code = {ch: CODE_ORDER[i] for i, ch in enumerate(chars)}
code2char = {v: k for k, v in char2code.items()}
json.dump({ch: code for ch, code in char2code.items()}, open(os.path.join(WORK, "zh_char_map.json"), "w", encoding="utf-8"), ensure_ascii=False)

def encode_text(t):
    out = bytearray()
    for ch in t:
        o = ord(ch)
        if o < 128:
            out.append(o)
        else:
            code = char2code[ch]
            out.append(code >> 8); out.append(code & 0xFF)
    return bytes(out)

def decode_bytes(b):
    out = []
    i = 0
    while i < len(b):
        c = b[i]
        if c & 0x80:
            code = (c << 8) | b[i+1]
            out.append(code2char.get(code, "?"))
            i += 2
        else:
            out.append(chr(c)); i += 1
    return "".join(out)

def render_cjk(ch, font, thresh=100):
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

def render_ascii(ch, font, thresh=100):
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

scream_src = os.path.join(PKG, "StreamingAssets/disk_EN/scream/SCREAM.RES")
scripts_src = os.path.join(PKG, "StreamingAssets/disk_EN/scream/SCRIPTS.RES")
sd, st = res_tool.parse_res(scream_src)
cd, ct = res_tool.parse_res(scripts_src)
old_font_off, old_font_size = st[2]
old_font = sd[old_font_off:old_font_off + old_font_size]
assert len(old_font) == FONT_SIZE

# build new font resource: keep 1286-byte header, zero all glyph slots, fill used chars + ASCII
font_data = bytearray(FONT_SIZE)
font_data[:1286] = old_font[:1286]
pil_font = ImageFont.truetype(FONT_TTF, 15)
for ch, code in char2code.items():
    off = CODE_TO_OFF[code]
    font_data[off:off+30] = render_cjk(ch, pil_font)
for c in range(256):
    off = START_ASCII + c * 15
    font_data[off:off+15] = render_ascii(chr(c), pil_font) if 32 <= c < 127 else b"\0" * 15
print("font resource built:", len(font_data))

# build SCRIPTS.RES resources
script_rids = [1, 3, 5, 7, 9, 11, 15]
script_repl = {}
for rid in script_rids:
    arr = loc["scripts"][str(rid)]
    table = res_tool.build_strings_table([encode_text(t) for t in arr])
    script_repl[rid] = table
    # verify decode
    raw = res_tool.load_strings_raw(table)
    dec = [decode_bytes(x) for x in raw]
    assert dec == arr, (rid, len(dec), len(arr))
print("scripts tables built")

# build SCREAM.RES resources
oa_meta = json.load(open(r"D:\IHNMAIMS-zhCN-patch\translations\classic_object_actor_strings.json", encoding="utf-8"))
scream_repl = {2: bytes(font_data)}
main_table = res_tool.build_strings_table([encode_text(t) for t in loc["main"]])
assert [decode_bytes(x) for x in res_tool.load_strings_raw(main_table)] == loc["main"]
scream_repl[21] = main_table
count_oa = 0
for ch, entry in oa_meta.items():
    loc_entry = loc["objects_actors"].get(ch, {})
    for kind in ("objects", "actors"):
        if kind in entry:
            rid = entry[kind]["resource_id"]
            arr = loc_entry[kind]
            table = res_tool.build_strings_table([encode_text(t) for t in arr])
            assert [decode_bytes(x) for x in res_tool.load_strings_raw(table)] == arr
            scream_repl[rid] = table
            count_oa += len(arr)
# scene hotspot strings
count_scene = 0
for rid, arr in scene.items():
    table = res_tool.build_strings_table([encode_text(t) for t in arr])
    assert [decode_bytes(x) for x in res_tool.load_strings_raw(table)] == arr
    scream_repl[int(rid)] = table
    count_scene += len(arr)
print("scream tables built; oa strings:", count_oa, "scene strings:", count_scene)

os.makedirs(os.path.join(OUT, "IHNMAIMS_Data/StreamingAssets/disk_EN/scream"), exist_ok=True)
out_scripts = os.path.join(OUT, "IHNMAIMS_Data/StreamingAssets/disk_EN/scream/SCRIPTS.RES")
out_scream = os.path.join(OUT, "IHNMAIMS_Data/StreamingAssets/disk_EN/scream/SCREAM.RES")
res_tool.rebuild_res(scripts_src, script_repl, out_scripts)
res_tool.rebuild_res(scream_src, scream_repl, out_scream)
print("written", out_scripts, os.path.getsize(out_scripts), out_scream, os.path.getsize(out_scream))
