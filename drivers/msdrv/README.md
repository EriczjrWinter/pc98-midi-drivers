# MSDRV4（黒パッケージ 的 MIDI 驱动）

`MSDRV4.EXE`（83290 B）是黒パッケージ（Kuro Package）系的 MIDI 驱动，
PC-98 上以 GS / SC-88 为主，也有 MT-32 变体。

| | |
|---|---|
| 覆盖 | **7 / 9 包**，**129 个 MIDI**（82 首 × GS/SC-88 变体） |
| 手法 | 运行驱动 + 抓包（`src/exe_load.py` 装 EXE、`src/ms_parser.py` 解析） |
| 剩余 | `stjan2`（取 `.BM2`）、`rekiai`（取 `.MF` 末段）两个容器已解，待补时长/循环 |
| 文档 | [`docs/MS-FORMAT.md`](docs/MS-FORMAT.md) |

## 目录

```
src/exe_load.py    16 位实模式装载器（MZ/COM、重定位、DOS 调用）
src/ms_parser.py   记录流解析
src/MSDRV4.EXE     驱动原样（不进仓库时用包内那份）
docs/MS-FORMAT.md  格式与安装流程
```

## 要点

- **同名不同构建**要按哈希区分（见 `tools/check_mdrv_builds.py` 的对照）；
- 时长按 **OPNA Timer B** 校准，不是固定 BPM 换算；
- 曲尾按「驱动自己停」或参考件长度判，不用固定 tick 截断。
