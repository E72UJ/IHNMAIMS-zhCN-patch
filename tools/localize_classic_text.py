#!/usr/bin/env python3
"""Convert official Traditional-Chinese (Taiwan wording) texts to Mainland Simplified Chinese."""
import json, os, re, sys

WORK = r"C:\Users\lenovo\ihnm_work"
raw = json.load(open(os.path.join(WORK, "classic_simp_raw.json"), encoding="utf-8"))

# phrase-level fixes first (traditional habits / typos)
PHRASES = [
    ("干嘛把我的绳子浪费在这个地方？", "为什么要把我的绳子浪费在这个地方？"),
    ("干嘛要把他们修好", "为什么要把他们修好"),
    ("再跟你聊啰！", "再聊吧！"),
    ("你一定知道山的那边是什么啰？", "你一定知道山的那边是什么吧？"),
    ("很重耶！", "很重啊！"),
    ("实在有够非常不明显", "实在太不明显"),
    ("只影一个", "只有一个"),
    ("莫名奇妙", "莫名其妙"),
    ("强列", "强烈"),
    ("说的到作的到", "说到做到"),
    ("印像", "印象"),
    ("一昧", "一味"),
    ("必需要", "必须"),
    ("嗨！长官", "嘿！长官"),
    ("它妈的", "他妈的"),
    ("跳出资料库", "退出数据库"),
    ("跳出游戏", "退出游戏"),
    ("西元", "公元"),
    ("中古时代", "中世纪"),
    ("麻省里工学院", "麻省理工学院"),
    ("英革赛", "英格赛"),
    ("英革马", "英格马"),
    ("礼拜", "星期"),
    ("必需要使用者", "需要用户"),
    ("电脑必须使用者", "电脑需要用户"),
    ("国小学生", "小学生"),
    ("大专院校", "高等院校"),
    ("塑胶", "塑料"),
    ("讯号", "信号"),
    ("瓦斯炉", "燃气灶"),
    ("瓦斯", "燃气"),
    ("智慧高低", "智力高低"),
    ("真是白痴", "真是蠢"),
]

WORDS = [
    ("程式", "程序"),
    ("资讯", "信息"),
    ("网路", "网络"),
    ("档案", "文件"),
    ("萤幕", "屏幕"),
    ("软体", "软件"),
    ("硬体", "硬件"),
    ("设定", "设置"),
    ("预设", "默认"),
    ("载入", "加载"),
    ("视窗", "窗口"),
    ("滑鼠", "鼠标"),
    ("硬碟", "硬盘"),
    ("磁碟片", "软盘"),
    ("磁碟", "磁盘"),
    ("记忆体", "内存"),
    ("晶片", "芯片"),
    ("惟读", "只读"),
    ("光碟机", "光驱"),
    ("光碟", "光盘"),
    ("雷射", "激光"),
    ("讯息", "信息"),
    ("连结", "连接"),
    ("搜寻", "搜索"),
    ("资料库", "数据库"),
    ("感测", "传感"),
    ("演算法", "算法"),
    ("选单", "菜单"),
    ("存取", "访问"),
    ("二进位", "二进制"),
    ("矽", "硅"),
    ("蛮", "挺"),
    ("有够", "太"),
    ("干嘛", "干什么"),
    ("它妈", "他妈"),
    ("嗨", "嘿"),
    ("哎唷", "哎哟"),
    ("唷", "哟"),
    ("啦", "了"),
    ("喔", "哦"),
    ("啰", "了"),
]

# specific traditional words still present in phrase-converted text
MAINLANDS = {
    "主选单": "主菜单",
    "功能选单": "功能菜单",
    "游戏功能选单": "游戏功能菜单",
    "跳出游戏": "退出游戏",
    "跳出资料库": "退出数据库",
    "观看": "查看",
    "谈话": "交谈",
    "吞咽": "吞下",
    "辅助功能": "帮助",
    "Demo": "演示",
    "按下": "点击",
    "提取进度": "读取进度",
    "存下进度": "保存进度",
    "字幕": "文字",
    "两者皆有": "两者都有",
    "关闭Audio ": "关闭音频",
    "打开Audio ": "打开音频",
    "离开": "退出",
    "OK": "确定",
    "任何键": "任意键",
}

ZHE_EXCEPTIONS = ["著名", "著作", "显著", "名著", "土著", "编著", "著述", "卓著", "昭著", "巨著", "论著", "执著", "著书", "著者", "著称"]

def convert_text(t: str):
    for a, b in PHRASES:
        t = t.replace(a, b)
    for a, b in WORDS:
        t = t.replace(a, b)
    t = t.replace("牠", "它").replace("妳", "你")
    # 著 -> 着 except in fixed words
    if "著" in t:
        # protect exceptions
        for w in ZHE_EXCEPTIONS:
            t = t.replace(w, "\ue000" + w[1:])
        t = t.replace("著", "着")
        t = t.replace("\ue000", "著")
    return t

def convert_main(t: str):
    t = convert_text(t)
    for a, b in MAINLANDS.items():
        t = t.replace(a, b)
    return t

def convert_objects(t: str):
    return convert_text(t)

out = {"scripts": {}, "main": [], "objects_actors": {}}
changes = 0
total = 0
examples = []
for rid, arr in raw["scripts"].items():
    out["scripts"][rid] = []
    for i, t in enumerate(arr):
        nt = convert_text(t)
        out["scripts"][rid].append(nt)
        total += 1
        if nt != t:
            changes += 1
            if len(examples) < 60:
                examples.append(f"S{rid}[{i}]  {t}  ->  {nt}")
out["main"] = []
for i, t in enumerate(raw["main"]):
    nt = convert_main(t)
    if i == 30:
        nt = "音频"  # Audio (duplicate wording of index 28 "Voices" in Traditional text)
    out["main"].append(nt)
    total += 1
    if nt != t:
        changes += 1
for ch, dd in raw["objects_actors"].items():
    out["objects_actors"][ch] = {}
    for kind, arr in dd.items():
        out["objects_actors"][ch][kind] = []
        for i, t in enumerate(arr):
            nt = convert_objects(t)
            out["objects_actors"][ch][kind].append(nt)
            total += 1
            if nt != t:
                changes += 1

json.dump(out, open(os.path.join(WORK, "classic_localized.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# residual checks
residual_terms = ["程式", "资讯", "网路", "档案", "萤幕", "软体", "设定", "记忆体", "晶片", "光碟", "雷射", "讯息", "连结", "搜寻", "选单", "资料库", "感测", "演算法", "干嘛", "有够", "啰", "喔", "啦", "它妈", "妳", "牠", "著"]
res = {k: 0 for k in residual_terms}
for rid, arr in out["scripts"].items():
    for t in arr:
        for k in residual_terms:
            res[k] += t.count(k)
for t in out["main"]:
    for k in residual_terms:
        res[k] += t.count(k)
for ch, dd in out["objects_actors"].items():
    for kind, arr in dd.items():
        for t in arr:
            for k in residual_terms:
                res[k] += t.count(k)

rep = []
rep.append(f"total={total} changed={changes}")
rep.append("residual: " + json.dumps(res, ensure_ascii=False))
rep.append("=== MAIN ===")
for i, t in enumerate(out["main"]):
    rep.append(f"{i}: {t}")
rep.append("=== EXAMPLES (first 60 changed) ===")
rep.extend(examples)
open(os.path.join(WORK, "localization_report.txt"), "w", encoding="utf-8").write("\n".join(rep))
print("done", total, changes)
