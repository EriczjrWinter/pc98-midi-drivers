# MFD / USMD —— melody 系「MFD Multi Music Driver Ver1.8」

PC-98 上 melody（メロディー）系游戏用的双驱动套装：

- `MFD.COM`（10416 B，PIYO 自解包）→ **`.MFD`**：MIDI 音乐
- `USMD.EXE` / `USMD_98.COM` → **`.USO`**：OPN（FM）音乐，按政策 PASS

> **⚠ 有两个不同的 MFD，别混**
>
> | 驱动 | 大小 | 数据 | 状态 |
> |---|---|---|---|
> | `MFD.COM` | 10416（`es95_98` 是 10424） | `.MFD` 容器 | **已完全解析**（本文件的全部格式结论都只针对它） |
> | `MFD.EXE` | 38608 / 38432（fairydust 两支） | **标准 `.MID`**（`MThd` format 0，TPQ 96） | **未解析**：`koukan2_98` / `madol_98` 只是把文件里的 `MTrk` 截出来，没解这个 build |
>
> 两者**不是同一支的版本差**：连后缀都不一样（`.COM` vs `.EXE`），
> `MFD.EXE` 是 38 KB 的 TSR 启动器 + 私有 SMF 解析器（0x367F），
> 和 `MFD.COM` 的命令表/容器格式没有对应关系。
> 见 [docs/MFD-FORMAT.md](docs/MFD-FORMAT.md) §7 与 §8.5。

运行时自报：

```
MFD Multi Music Driver for PC-9801 Ver1.8 Dec. 1,1994
Copyright (c) 1994,1995 U.Kakenasi.
```

## 现状

**已导出**（2026-11-28）：178 个 MIDI、291 373 音符、288.8 分钟，
在 `build/hootcap/mfd/<作品名>/`（gitignore）。其中 **109 个来自 `MFD.COM`**（`.MFD`：49+32+17+11），
**69 个来自 fairydust 的 `.MID`**（`koukan2_98` 35 + `madol_98` 34）。
驱动后来也解析过一轮（见下节"研究结案"），但**不作为导出依据**——交付用的是原始 `.MID`。

- `MFD.COM` 的格式全部解出（容器 / 轨记录 / 块链表 / 事件 / **128 条命令** / 48 PPQ + BPM）；
  四条特殊命令也定了：`0xE1` 带等待的 tempo、`0xE2`/`0xE3` 换本轨通道、
  `0xFC` 的 `0xDD`/`0xDE`/`0xDF` 子码 = GS DT1 SysEx（设备/地址/校验和，抓包里逐字节对上）；
- 运行时抓包与静态解码、以及同作品的饭制 MIDI **三方对齐**
  （NSC01：132/132 音符、逐通道计数一致、TPQ 48 / 116.0 BPM 一致）；
- 导出走运行驱动（`build/mfd_export.py`），SMF 是 48 PPQ 带 tempo 事件；
- fairydust 的 `koukan2_98` / `madol_98` 数据本身是 `.MID`，按 MTrk 截断后直接收。

详见 [docs/MFD-FORMAT.md](docs/MFD-FORMAT.md)；立项背景与优先级见
`docs/NEXT.md` 的「待开工：MFD」。

## 覆盖

| 包 | 数据 | 驱动 | 驱动是否解析 | 导出 |
|---|---|---|---|---|
| `night_s_98` | `.MFD` ×50 / `.USO` ×130 | `MFD.COM` 10416 | ✅ | 49（`OFF` 空） |
| `kurayami_98` | `.MFD` ×49 / `.USO` ×49 | 同上 | ✅ | 32 |
| `mesuneko_98` | `.MFD` ×18 / `.USO` ×39 | 同上 | ✅ | 17 |
| `es95_98` | `.MFD` ×12 / `.USO` ×24 | `MFD.COM` 10424 | ✅（同族另一版） | 11 |
| `koukan2_98` | **`.MID` ×35** | `MFD.EXE` 38608 | 🟡 **研究结案**（能解析、起播需调用方） | 35（截 MTrk） |
| `madol_98` | **`.MID` ×34** | `MFD.EXE` 38432 | 🟡 **研究结案**（同上） | 34（截 MTrk） |

## fairydust 那支（`MFD.EXE`）的进展（2026-11-30）

`MFD.COM` 那 6 包早已交付；剩下的 `MFD.EXE`（`madol_98` / `koukan2_98`）这轮推进到：

| 项 | 状态 |
|---|---|
| ch15 标记音为什么不出声 | ✅ **定案**：不是过滤器，是 MIDI 侧**复用 FM 的丢音路径**；标记音在 tick 0，天然无效 |
| 前端（`mfd_98.com` → INT 7Fh → INT 42h） | 🟡 **打通到"解析成功"**：fn3 传**文件名** → 打开/读/解析通过（`[0xAF]=1`） |
| 起播 | ❌ 未找到（所有已知功能组合都不产生 OPNA 写入） |
| FM 音色表 | ⬜ 依赖上一条；且听感显示音色确实不同，但仍未找到表（可能是"算出来的"） |

细节全在 [`docs/MFD-EXE-HANDOFF.md`](docs/MFD-EXE-HANDOFF.md)（§12 ch15、§13 前端）。

## 未解（fairydust 那支）

- **ch15 的 NOTE-ON 在哪一步被过滤**：文件里每个 `.MID` 都带一个 ch15 音符
  （note 72 / vel 86 / 86 tick，位置 = 循环点 − 1），HOOT 录制显示播放器**不发它的
  note_on、但 note_off 照发**。规则（丢弃整条 ch15）已在导出里执行，但**过滤发生在
  哪一层**还没定位：是 `mfd_98.com` 的 400 B 壳、`MFD.EXE` 的私有 SMF 解析器（0x367F），
  还是引擎的通道初始化——目前只有行为证据，没有代码证据。
- 这直接决定"其他会话"卡住的那个问题：CH15 既然约定为标记通道，
  过滤点必须落在**解析后、送 MIDI 前**；找它等于找 `MFD.EXE` 里把 ch15 的 0x9n 丢弃的分支。
- 该 build 与 `MFD.COM` 无关（连扩展名都不同），`.MFD` 的格式结论**不能套用**。
