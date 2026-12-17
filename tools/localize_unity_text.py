#!/usr/bin/env python3
"""Same-length Mainland-Simplified localisation of Unity UI CSV + level texts."""
import json, os, struct, sys, shutil

WORK = r"C:\Users\lenovo\ihnm_work"
PKG = r"D:\剧情单点测试\IHNMAIMS_Data"
OUT = os.path.join(WORK, "final_zh_out")
LEVELS_JSON = r"C:\Users\lenovo\ihnm_work\unity_levels_snapshot.json"

REPL = [
    # longer phrases first
    ("另一支控制器", "另一个控制器"),
    ("感测资料库", "传感数据库"),
    ("麻省里工学院", "麻省理工学院"),
    ("控制器按键设定", "控制器按键设置"),
    ("磁碟片", "软磁盘"),
    ("卷动列", "滚动条"),
    ("游标灵敏度", "光标灵敏度"),
    ("离幵游戏", "退出游戏"),
    ("离开游戏", "退出游戏"),
    ("制作名单", "制作人员"),
    ("适合画面", "适应画面"),
    ("超级强权", "超级大国"),
    ("限缩", "收缩"),
    ("全萤幕", "全屏幕"),
    ("载入中", "加载中"),
    ("储存进度", "保存进度"),
    ("开启选项", "打开选项"),
    ("行动画面", "游戏画面"),
    ("指令列", "指令栏"),
    ("磁碟", "磁盘"),
    ("设定", "设置"),
    ("载入", "加载"),
    ("游标", "光标"),
    ("萤幕", "屏幕"),
    ("图示", "图标"),
    ("视窗", "窗口"),
    ("选单", "菜单"),
    ("透过", "通过"),
    ("目前", "当前"),
    ("选取", "选择"),
    ("新增", "新建"),
    ("栏位", "槽位"),
    ("卷动", "滚动"),
    ("智慧", "智能"),
    ("感测", "传感"),
    ("资料库", "数据库"),
    ("程式", "程序"),
    ("邮务员", "邮递员"),
    ("洛矶山脉", "落基山脉"),
    ("俐落", "利落"),
    ("字词", "词语"),
    ("物件", "物品"),
    ("连线", "连接"),
    ("离开", "退出"),
    ("执行长", "执行官"),
    ("营运长", "运营官"),
    ("专案经理", "项目经理"),
    ("专案协调", "项目协调"),
    ("社群经理", "社区经理"),
    ("著", "着"),
]

def localize(t: str) -> str:
    for a, b in REPL:
        t = t.replace(a, b)
    return t

def check_and_apply(entries):
    """entries: list of (path, offset, old_text). Returns list of modifications and mismatches."""
    mods = []
    mismatches = []
    for path, off, old in entries:
        new = localize(old)
        if new == old:
            continue
        ob = old.encode("utf-8")
        nb = new.encode("utf-8")
        if len(ob) != len(nb):
            mismatches.append((path, off, old, new, len(ob), len(nb)))
        else:
            mods.append((path, off, ob, nb, old, new))
    return mods, mismatches

def main():
    # snapshot levels from current package: use previously exported unity_levels.json (same offsets)
    levels = json.load(open(r"C:\Users\lenovo\ihnm_work\unity_levels.json", encoding="utf-8"))
    entries = []
    for lf, arr in levels.items():
        for h in arr:
            entries.append((lf, h["offset"], h["text"]))
    # UI csv entries: read ENGLISH block from resources.assets in package
    assets_path = os.path.join(PKG, "resources.assets")
    adata = bytearray(open(assets_path, "rb").read())
    label = b"ENGLISH"
    i = adata.find(label)
    assert i > 0
    size_off = (i + len(label) + 1 + 3) & ~3
    size = struct.unpack_from("<I", adata, size_off)[0]
    block_start = size_off + 4
    block = bytes(adata[block_start:block_start + size]).decode("utf-8")
    lines = block.split("\r\n")
    # entries for ui: (key, old_line)
    ui_mods = []
    for line in lines:
        if not line or line.startswith("ID,TEXT"):
            continue
        # naive split on first two commas; values may contain quoted commas — keep simple: compare full line replacement
        newline = localize(line)
        if newline != line:
            if len(newline.encode("utf-8")) != len(line.encode("utf-8")):
                print("UI LENGTH MISMATCH:", repr(line), "->", repr(newline))
            else:
                ui_mods.append((line, newline))
    # apply UI edits inside block bytes (replace expanded quoted lines)
    new_block_text = block
    for old, new in ui_mods:
        new_block_text = new_block_text.replace(old, new)
    nb = new_block_text.encode("utf-8")
    print("UI changes:", len(ui_mods), "block len", len(block.encode()), "->", len(nb))
    assert len(nb) == len(block.encode("utf-8")), (len(nb), len(block.encode()))

    # levels length validation
    lvl_mods, mismatches = check_and_apply(entries)
    print("level changes:", len(lvl_mods), "mismatches:", len(mismatches))
    for m in mismatches[:20]:
        print("  MISMATCH", m[0], m[1], repr(m[2]), "->", repr(m[3]), m[4], m[5])

    # output files to OUT (copy from package then patch)
    out_data = os.path.join(OUT, "IHNMAIMS_Data")
    os.makedirs(out_data, exist_ok=True)
    # apply UI block to resources.assets copy
    # write resources.assets with replaced block
    if len(nb) == size:
        pos = block_start
        adata[pos:pos + size] = nb
        open(os.path.join(out_data, "resources.assets"), "wb").write(adata)
        print("wrote resources.assets")
    # levels: copy original file and apply mods per file
    for lf in levels:
        src = os.path.join(PKG, lf)
        data = bytearray(open(src, "rb").read())
        for path, off, ob, nby, old, new in lvl_mods:
            if path != lf: continue
            assert data[off:off + len(ob)] == ob, (lf, off, old)
            data[off:off + len(ob)] = nby
        open(os.path.join(out_data, lf), "wb").write(data)
    print("wrote levels")
    # persist changed examples
    ex = []
    for old, new in ui_mods:
        ex.append(f"UI: {old} -> {new}")
    for path, off, ob, nby, old, new in lvl_mods[:80]:
        ex.append(f"{path}@{off}: {old} -> {new}")
    open(os.path.join(WORK, "unity_localized_examples.txt"), "w", encoding="utf-8").write("\n".join(ex))
    print("examples written")

if __name__ == "__main__":
    main()
