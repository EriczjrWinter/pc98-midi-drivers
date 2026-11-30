# IBGM —— PC-98 的「MIDI → FM/SSG 转换器」

PC-98 上有一批**只发标准 `.MID`** 的游戏，靠一支配件在运行时把 MIDI 实时转成 OPN 的 FM/SSG
发声。这类驱动里最常见的一支就叫 **IBGM**（`IBGM.EXE`，17 KB 左右），
字符串里有 `IBGM/MIDIemulator/Kuni & T.Ike`。

| | |
|---|---|
| 覆盖 | **10 部**（`photog_98` 用户已收藏、排除；其余：`ryouki2` / `ryouki` / `nzkykg_98` / `gtriangl_98` / `sinwaden_98` / `striders_98` / `bny_98` / `k-marian_98` / `krm_98`） |
| 数据 | **标准 SMF**（format 1，自带 GM System On），导出就是直接用 |
| 手法 | 逆向「GM 事件 → OPNA 寄存器」的换算规则（**标定**，不是抓包） |
| 状态 | ✅ **已完成（2026-11-30）**：218 首交付；128 行 GM→FM 表 + SSG 分配 + 鼓表；成品见 `community/pc98-gm-fm/` |

## 为什么做标定而不是抓包

这些包里的 `.MID` 本身是标准文件，**不需要"导出"**；缺的是"**驱动会把它渲染成什么样**"——
同一份 MIDI 在 FM 音源上听起来和 GS 版完全不同。所以做的是：
喂探针 → 抓 OPNA 写入 → 反推 `program → 音色参数`。

## 工具与产物

```bash
python tools/ibgm_cal.py gm_probe_128.mid --calls 30000     # 128 program
python tools/ibgm_cal.py gm_probe_drum.mid --calls 20000    # 鼓
python tools/ibgm_cal.py gm_probe_poly.mid --calls 3000     # 并发/槽分配
python tools/ibgm_cal.py gm_probe_vel.mid  --calls 3000     # 力度
```

产物：

| 文件 | 内容 |
|---|---|
| `tables/gm_patch_table.json` | **128 个 program × 24 个 FM 寄存器**（0x30–0x8F），每段互不相同 |
| ~~`tables/gm_drum_ssg_table.json`~~ | 已删除；鼓→SSG 以 `tables/drum_ssg_map.json` 为准（见 IBGM.md §8.9） |
| `tables/drum_ssg_map.json` | **鼓 → SSG 参数**（35/36/37/38/40 五面鼓；39 与 41+ 静音） |
| `tables/IBGM_GM.WOPN` | **可直接用的 OPN2 音色库**（`WOPN2-B2NK`，128 音色 + 鼓库），由 `cal_to_wopn.py` 从抓包生成 |
| `tables/IBGM_GM_raw.WOPN` | 同一份、未做电平提升的原始版（A/B 用） |

> **WOPN 这一步已经做成**：`cal_to_wopn.py` 把抓包按 key-on 切段（注意 key-off 也写 `0x28`
> 且值为 0，不能当边界）、补上 `0xB0`（alg/fb，JSON 表里没有）、按载波振幅反算电平提升（封顶 +9 dB）、
> 鼓库从 `fmmidi.wopn` 整块拷过来。**IBGM 系 5 个 build 的运行时表逐字段相同**，
> 所以成品只需要一份 `IBGM_GM.WOPN`（`--check` 可复核）。

## 关键结论

- **SSG 是鼓专用的三槽池**：只有 **MIDI 通道 9** 进 SSG（ch0 弹鼓音高照样走 FM），
  分配策略是**先空闲先用**（A → B → C，间隔 0.5 秒的两面鼓仍都落 A），
  每个槽单音 ⇒ 同 tick 的两面鼓互相覆盖；**同一时刻只有一面鼓在响是靠 `VOL`**（只给当前槽写非零音量），`MIXER`（0x07，**低有效**：1=关）只决定"纯音还是带噪声"；
- **鼓表只有 5 个音**（35/36/37/38/40）：35/36 走噪声、37/38/40 走纯音，`VOL` 恒定 `0x10`、
  `SHAPE` 恒定 `0x00`（力度与包络形状都不参与）；**39 是洞、41 以上直接静音**，不做回退；
- **鼓走 SSG，不走 RHY**：`gm_probe_drum` 只产生 `0x00–0x0F` 写入，`0x10–0x1F` 一条没有；
- 并发（`gm_probe_poly`）只多出 3 条 SSG 写入 → **不会把普通音色挤到 SSG**；
- 力度只改 TL（`0x40–0x4F`），**不改音色寄存器组**；
- **SSG 不必细标**（SSG 对 MIDI 音符响应良好）、**RHY 按 GM 标准鼓表处理**——
  核心交付就是那张 FM 音色表。

## 目录

```
docs/IBGM.md     完整记录：接口、播放器结构、卡点（三次尝试）、能力普查、§8 标定流程（含 §8.8 SSG 分配 / §8.9 鼓表）
tables/          标定产物（JSON）
```

## 状态与下一步

✅ **已完成（2026-11-30）**：218 首交付（9 部）+ 128 行音色表 + SSG 分配/鼓表 + `community/pc98-gm-fm/` 成品。
可选后续（非交付前置）：把 `gm_patch_table.json` 接进渲染——给一个 SMF，按 program 查表写 `0x30–0x8F`、
按音符写 `0xA0/0xB0/0x28`，再与 HOOT 的 OPN 抓包逐寄存器对一次。
