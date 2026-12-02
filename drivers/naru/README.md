# NARU —— POWER DoLLS 系的 GM 驱动（PC-98）

「POWER DoLLS」系列（工画堂）在 PC-98 上带一支配件驱动，把**私有格式的 `.MID`**
实时翻成 GM 输出。文件名叫 `.MID` 但不是 SMF，解码器就是驱动本身。

| | |
|---|---|
| 覆盖 | **5 包 / 46 个文件**（39 不重复）：`pdoll_98`(9) / `pdoll2_98`(12) / `pdoll2p_98`(9) / `pdollp_98`(5) / `apdoll2_98`(11) |
| 驱动 | `NARU.COM`（三个构建：5489 / 5698 / 5493 字节）+ 壳 `NARU_98.COM`(140，三包相同) |
| 状态 | ✅ **跑通并批量导出**：45 首带循环点（整段验证 100%），129 207 音符 / 93.9 分钟；另 1 首特殊（见下） |
| 交付 | `build/hootcap/smf/<作品名>/`（POWER DoLLS / POWER DoLLS 2 / POWER DoLLS 2 Premium Disk / POWER DoLLS S-Premium Disk / ADVANCED POWER DoLLS 2） + `report.csv` + `_meta/<作品名>/<曲>.json` + `README.md` |

## 它怎么工作

壳 `NARU_98.COM` 只做三件事：`out 0x7E8,0x80/0x81` 通知 HOOT、`AH=48` 申请缓冲、
把 stdin 读进缓冲后用 **INT 70** 交给驱动并启动。真正的驱动是 `NARU.COM`：

```
jmp 0x1194 → 打印版权 → 装 INT 08（定时器）与 INT 70（接口）
INT 70 命令：AH=0 给歌曲缓冲(DX=段,SI=偏移)｜AH=1 播放｜AH=2 停止｜AH=6 收尾
```

播放靠 **INT 08 每个 tick 推进一次**；1 tick = 1/166.4 秒（8253 分频 12000 @ 1.9968 MHz）。

## 端口协议（实测，和 MFD 那套不一样）

```
[0x21F]！=0 → 禁止发送（开机用 0xFF/0x3F 握手，两次都失败就置 1）
in  0xE0D2   状态：bit6=忙 / bit7=就绪；命令口
out 0xE0D0, byte        ← ★ MIDI 数据写这里
in  0xE0D0   == 0xFE 才是有效回读
```

harness 的桩要**有状态**：写完命令后连续两次读 `0xE0D2` 返回 0x00（忙两拍），
否则握手探测必败、`[0x21F]` 被置 1，整首一个音都发不出来。

端口变量地址**每个构建不同**（`0x10E4/6`、`0x10FD/FF`、`0x10E8/EA`），
harness 靠扫 COM 里 `mov dx,[imm]` 自动识别。

## 循环点

见 [docs/NARU-FORMAT.md](docs/NARU-FORMAT.md)。一句话：**16 条轨的当前指针
（`cs:0x25E`）整表状态重复 + 整段逐 tick 验证 ≥95%**，取通过的最大周期。

## 工具

```bash
python build/naru_export.py  pdoll_98 PDEND_05.MID 200000   # 单曲：跑驱动 → SMF
python build/naru_batch_resume.py                            # 批量（可续跑）
python build/naru_ptrscan.py apdoll2_98 ADPD_60M.MID 46000   # 轨指针轨迹
python build/naru_final.py                                   # 由产物重生成 report/README
python build/_audit_loop_dup.py                              # 离线双遍审计
python build/_audit_v2.py                                    # 交付一致性（ticks≈L+P / special 不混入 / 侧车齐全）
```

## 特殊曲目

`ADPD_90M` **没有「一个循环点」**：每轨独立循环，组合起来是无限循环。
按 **98304 tick（590.8 秒）整段**导出，放 `_special/ADVANCED POWER DoLLS 2/`，
侧车 `loop_rule = "per-track"`、`loop_period_tick = null`，不进 45 首统计。
（不必为它做格式逆向——592 秒一轮就是最合理的交付单位。）

## 待办

1. 与 HOOT 实机录制对照（缺素材）；
2. 若 HOOT 里有听感差异，以 HOOT 为准复核 `L`。
