# 无声狂啸 简体中文汉化补丁 v1

字体：霞鹜文楷（LXGW WenKai）

## 汉化细节

- 菜单完全汉化
- 对话习惯尽可能靠近简体中文词汇

## 原理解析

覆盖游戏内 12 个文件：

- 经典游戏内容（`S.prg`、`SCREAM.RES`、`SCRIPTS.RES`）：中文版 DOS 程序 + 简体中文化后的文本与 16×15 点阵字库；
- 兼容适配（`DosEmu.dll`、`GameAssembly.dll`）：适配中文版游戏的内存布局与事件识别，保证剧情检测与 Steam 成就正常触发；
- Unity 资源（`resources.assets`、`sharedassets*.assets`、`level*`）：汉化新版菜单/手册文本，并内置霞鹜文楷中文字体。

## 作者

furau

## 致谢

- 霞鹜文楷（LXGW WenKai），SIL Open Font License 1.1

## 开源协议

MIT License
