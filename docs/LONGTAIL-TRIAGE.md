# 长尾 triage 交接（2026-11-28）

> **目标**：把 316 部已导出的 MIDI 作品，变成一张**有分类、有哈希、有产物**的表；
> 能跑的家族直接跑完，剩下的按驱动分组成 backlog，供后续驱动会话挑。
>
> **当前执行顺序见 [LONGTAIL-PLAN.md](LONGTAIL-PLAN.md)（2026-11-30 指定，剩余 172 包）；本文档是 2026-11-28 的 triage 方法记录。**

## 0. 第 0 步状态：已完成（2026-11-28）

- 工具：`tools/longtail_map.py`（可重跑）→ `build/longtail_table.csv`（298 行，build/ 不入库）；
- 结果：**A 129 / B 14 / C 37 / D 7 / E 111**；
- A 桶按家族：MMD 43、FMD 26、MDRV98 22、FMP 19、MSDRV4 11、MFD 6、MS 2；
- B 桶：`ARTDI_98.COM` 13 部 + `A3HD_98.COM` 1 部；
- E 桶 50 组，清单在 [`DRIVER-BACKLOG.md`](DRIVER-BACKLOG.md)；其中 30 部**没找到驱动**
  （archive 改名未解析：`build/rename_map.json` 只自动解了 25 个，还剩 92 个对不上）；
- **注意**：这一步只按名字/哈希分类，**没有验证构建是否真的被导出器覆盖**——
  第 1 步跑的时候再确认，对不上的从 A 挪到 B。

## 1. 现状与输入

| 项 | 数字 |
|---|---|
| HOOT pc98 的 MIDI 作品（去重包） | 405 |
| 能扫到驱动的包 | 288 |
| 不同驱动（主口径） | **246**（42 个被多部共用） |
| 已原样解出的作品 | 316（17037 文件 / 90.1 MB），清单 `build/dump_manifest.json` |

**已解家族**（哈希命中即可直接跑）：MMD、PMD/MMD 变体（KAJA）、MMDR / MS（leaf）、
MDRV98（D.O.）、MSDRV4（黒パッケージ）、FMP（TGL / 戯画 / 夢幻）、FMD（風雅）、
MFD（melody / fairydust）、AMUS（Alice Soft）。

## 2. 目标产物

1. `build/longtail_table.csv`：每部作品一行——包名、会社、驱动哈希、驱动文件名、家族、分类桶、产物路径；
2. `docs/DRIVER-BACKLOG.md`：未解驱动按「作品数」降序，每条给样本包名与驱动形态；
3. 各家族的导出目录（按 `<家族>/<作品>/` 归档）；
4. `docs/DRIVER-INVENTORY.md` 的「已解 vs 未解」表、`docs/NEXT.md` 的数字刷新。

## 3. 流程（五步）

### 第 0 步：建家族映射

- 数据源：`build/driver_clusters.json`（哈希 → 名称/大小/作品）+ `build/dump_manifest.json`；
- **同哈希即同驱动**；同名不同哈希必须分开（MMD 至少有 6 个构建）。

### 第 1 步：分类（每部只能进一个桶）

| 桶 | 判据 |
|---|---|
| **A 已知家族 + 有导出器** | 哈希命中已解家族 |
| **B 已知家族 + 缺导出器** | 家族对，但缺该构建的地址/壳流程 |
| **C FM-only** | HOOT 无 `midiout`，或驱动是 PMD / USMD / FMX 等 FM 系 |
| **D 壳/桩** | 只找到 `_98.COM` 之类小文件（去同包找大文件或 EXE 内嵌） |
| **E 未知** | 以上都不是 |

### 第 2 步：批量跑 A 桶

- 按家族分批；每批记录：文件数、音符数、失败包；
- 产物按 `<家族>/<作品>/` 归档；
- 每家族抽查 3–5 首（音符数、时长、通道分布）。

### 第 3 步：处理 C / D

- C：记 PASS，**写明依据**（HOOT 无 `midiout` / 驱动是 FM 系），不再投入；
- D：找真驱动（同包大文件、EXE 内嵌 → `find_embedded_driver.py`），找到后重新分类。

### 第 4 步：E 桶 → backlog

- 按哈希分组，统计作品数；
- 每组给：样本包名、驱动大小与形态（COM / MZ / BIN）、已知线索（HOOT option、vgmrips 条目）；
- 写入 `docs/DRIVER-BACKLOG.md`，按作品数降序——**下一个驱动会话从这里挑**。

## 3.6 第 1 步结果：A 桶去重完成（2026-11-28）

工具：`tools/longtail_dedupe.py` → `build/dedupe_status.csv`（build/ 不入库）。

**A 桶 129 部：已有 109 + 外置 6 + 人工确认 6 + 新增 8。**

| 状态 | 数量 | 说明 |
|---|---|---|
| 已有 | 109 | 在 `build/hootcap/*` 或 `build/mmd_archive` 里找到对应产物 |
| 已有(外置) | 6 | MMDR 4（`companies/leaf` 记录 51 首）、MS 2（`D:\music\MSCOM_TEST` 61 首） |
| 已有(人工) | 6 | 标题罗马字/乱码或目录名不一致，人工核对为已交付 |
| **新增** | **8** | 见下 |

### 新增的 8 部（第 2、3 步的实际工作）

| 包 | 家族 | 作品 |
|---|---|---|
| `bonnou3_98` | FMD 1.61（`.LA` = MT-32） | ✅ 导出 | **A+P**（`BON3_01/08` 无周期 → runtime stop） | `build/hootcap/fmd/[PC-9801] 煩悩予備校3(MT-32)/` | 10 曲 / 32 164 音符 / 14.9 分 |
| `hiiragi98` | FMD 1.72（`.GS`） | ✅ 旧批次已交付 | A+P（FMD 管线默认） | `build/hootcap/fmd-collection/B/hiragi_98/` | 10 曲 |
| `ic_98` | **RCM（COME ON MUSIC）**：`MMD.SYS` 是字符设备驱动，数据是 38 个 `RCM-PC98V2.0` + `IC98.CM6` | → B 桶（新家族，交接已就绪） | — | [drivers/rcm](../drivers/rcm/) | — |
| `valkzr98` | **MMD 已知构建**（`ac474a8791` 5967，`.MM1`/`.MM2`） | ✅ 导出（静态解析） | MMD 解析器曲末（含 2 个音效：`AME` 雨 / `KAMI` 雷；`VAL07` FM PASS） | `build/hootcap/mmd/機甲装神ヴァルカイザー/` | 16 曲 × MT-32+GS = 32 文件 / 28 352 音符 |
| `xak3_98` | **RCM**：27 个 `.RCP` + `XRKIII.CM6`/`XAK3.GSD`（`MMD.EXE` 11 KB 与 KAJA MMD 无关） | → B 桶（同上） | — | [drivers/rcm](../drivers/rcm/) | — |
| `sayonara_21` | **MDRV98 系 68V2**（`.MMD` 只是扩展名） | ✅ 重导（不再固定 30000） | **9 首 loop(A+P) + 1 首 idle**，逐首写在 json 里 | `build/hootcap/dofmdx/さよならの向こう側/` | 10 曲 / 21 225 音符 / 21.9 分（时长 54–194 s） |
| `trigger2_21` | 同上（和 `trigger2_98` 是**同一个 zip**，`.MDT` 只是 HOOT 侧命名） | ⚠ 同一批产物 | 同上 | 同上 | 共用 |
| `trigger2_98` | **MDRV98 第四种壳**：`DOFMDC98.COM`(404B) + 宿主 `IDA2.COM` + 68V2 | ⚠ 兜底交付 | 类型 **fallback**；判据 **7min-fallback（85570 tick）**；循环判不出来（第 2–3 圈命中率掉到 0.5 且无 idle） | `build/hootcap/dofmdx/TRIGGER2/` | 21 首 × GS/LA = 42 文件 / 435 596 音符 / 293.9 分 |

> 结论：长尾 A 桶**只剩 8 部要新导**——比预想的“129 部”小得多。
> 下一步就是拿这 8 部做冒烟，通过后批量，然后回填表。
> 注意 `ic_98` / `valkzr98` / `xak3_98` 在 `mmd_archive` 里查不到同名目录，
> 但家族判定是 MMD，跑之前先确认它们用的是不是 MMD 的已知构建。

### 3.7 第 2/3/4 步结果：8 部跑完（2026-11-28）

冒烟（每家族 1 部）→ 批量 → 抽查，结果如下。**5 部出片，3 部挪 B 桶。**

| 包 | 家族/实际 | 结果 | **切点判据** | 产物 | 曲数 × 音符 |
|---|---|---|---|---|---|
| `bonnou3_98` | FMD 1.61（`.LA` = MT-32） | ✅ 导出 | **A+P**（`BON3_01/08` 无周期 → runtime stop） | `build/hootcap/fmd/[PC-9801] 煩悩予備校3(MT-32)/` | 10 曲 / 32 164 音符 / 14.9 分 |
| `hiiragi98` | FMD 1.72（`.GS`） | ✅ 旧批次已交付 | A+P（FMD 管线默认） | `build/hootcap/fmd-collection/B/hiragi_98/` | 10 曲 |
| `valkzr98` | **MMD 已知构建**（`ac474a8791` 5967，`.MM1`/`.MM2`） | ✅ 导出（静态解析） | MMD 解析器曲末（含 2 个音效：`AME` 雨 / `KAMI` 雷；`VAL07` FM PASS） | `build/hootcap/mmd/機甲装神ヴァルカイザー/` | 16 曲 × MT-32+GS = 32 文件 / 28 352 音符 |
| `sayonara_21` | **MDRV98 系 68V2**（`.MMD` 只是扩展名） | ✅ 重导（不再固定 30000） | loop(A+P) / idle / cap7m 三档，逐首写在 json 里 | `build/hootcap/dofmdx/さよならの向こう側/` | 10 曲（GS） |
| `ic_98` | ❌ **不是 MMD**：`MMD.SYS` 是字符设备驱动，数据是 `RCM-PC98V2.0(COME ON MUSIC)` + `.CM6` | → B 桶 | — | — | — |
| `xak3_98` | ❌ 同上（`MMD.EXE` 11 KB，不是已知 MMD 构建；数据 `.RCP` = RCM + `.CM6`/`.GSD`） | → B 桶 | — | — | — |
| `trigger2_98` | **MDRV98 第四种壳**：`DOFMDC98.COM`(404B) + 宿主 `IDA2.COM` + 68V2 | ⚠ 条件通过 | `estimate_ticks`；**外层验证 TRG01GS 未通过**（见 FMD-BUILD-MAP） | `build/hootcap/dofmdx/TRIGGER2/` | 21 曲 × 2 = 42 文件 / 29 937 音符（GS） |
| `trigger2_21` | 同上（和 `trigger2_98` 是**同一个 zip**，`.MDT` 只是 HOOT 侧命名） | ⚠ 同一批产物 | 同上 | 同上 | 共用 |

> **判据说明**：`ic_98` / `xak3_98` 的 `.RCP` 头是 ASCII `RCM-PC98V2.0(C)COME ON MUSIC`，
> 和 KAJA MMD（头部 `+0x00 bpm` / `+0x04 "MMD"`）毫无关系——triage 的“按驱动名前缀 MMD”
> 在这里判错了家族。`sayonara_21` 反过来：扩展名 `.MMD`，内容却是 `36 38 56 32`（"68V2"，
> MDRV98/DOFMD 的容器头），所以走的是 B 路线而不是 MMD 解析。

**抽查**（3–5 首，看音符/时长/通道）：

- `VAL01_GS` 960 音 / 183.8 s / ch 1-5,9；`VAL03_GS` 2068 音 / 732.8 s / 8 轨 —— 与 `.MM1` 版
  逐音一致（同曲双变体，音符数相同，只有音色/弯音不同）；
- `BON3_00.LA` 3388 音 / 35.5 s / ch 1-9；`BON3_03.LA` 9254 字节流 / 19 s；
- `TT04G` 7786 音 / 147.2 s / 9 通道；`TT01G` 2179 音 / 147.2 s。

**已知限制**：`sayonara_21` 的 10 首统一截在 30 000 tick（147 s，B 路线定的 TICK_MS=4.9082），
**没有做循环截断**——曲长是“抓满”而不是“一遍”，标 unverified；FMD 那 10 首按驱动自己报的
loop/static 切点截断（`BON3_05` 只有 7.1 s，需要人工复核）。

**回填**：`build/dedupe_status.csv` 的 8 行已改（5 行 `已有`、3 行 `failed(build)`）；
`failed(build)` 的 3 部按 §3.5 第 4 步挪 B 桶，缺的东西写在各行备注里。

**另外两件顺手记的**：

- `build/hootcap/mdrv98` 是个**文件**（11 519 B，等于 MDRV98 驱动本体，11-20 留下的），
  不是目录——所以 MDRV98 的产物落在 `build/hootcap/dofmdx/` 下；那个文件没敢删，谁放的谁清；
- MMD 的 32 个文件是「16 曲 × MT-32/GS」，命名 `<曲名>_MT32.mid` / `_GS.mid`。

## 3.5 执行顺序：先去重，再冒烟，最后批量

**不要一上来就跑 A 桶 129 部**——已交付 1913 首，大半可能已经做过。

### 第 1 步：给表加一列「是否已有产物」

- 已有输出区：`build/mmd_archive`（756）、`build/hootcap/fmd-collection`（420）、
  `build/hootcap/*`（抓包 5274）、`build/msdrv*` 等；
- 判据：作品名 / 包名 → 已有目录名（两边命名不一定一致，要人工对一遍）；
- 产出：A 桶每部标成 **已交付 / 新增 / 不确定**。

预期：MMD 那 43 部多半已在 `mmd_archive` 里；真正的新增集中在 FMD/MFD/MDRV98 之外。

### 第 2 步：每家族冒烟一首

每个家族只挑 **1 部代表作**跑通，再谈批量：

| 家族 | 冒烟检查 |
|---|---|
| MMD | 音符数 > 0、时长合理、与已有产物不重复 |
| FMD / MFD | 同上（静态音序器，看首尾截断是否正确） |
| MDRV98 / FMP / MSDRV4 / MS | 驱动能装、有字节输出、tick 正常推进 |

冒烟失败 → 优先怀疑**构建变体**（地址/壳不同），不是流程错；记下来放进 B 桶。

### 第 3 步：批量，按“便宜到贵”

```
MMD（静态，最快）→ FMD / MFD（静态音序）→ MDRV98 → FMP → MSDRV4 → MS（跑驱动，最慢）
```

- 每批跑完抽查 3–5 首；
- 产物按 `<家族>/<作品>/` 归档，**不覆盖旧产物**；
- 新产物一律先标 `unverified`，抽查通过再改。

### 第 4 步：回填表

- 每部写 status：`exported` / `skipped(FM)` / `failed(build)`；
- `failed(build)` 从 A 挪到 B，备注缺什么（地址？壳？命令？）；
- 回填完再跑下一批，别攒到最后。

**成品汇总（2026-11-28）**：六部作品的最终成品集中放在
`build/hootcap/longtail/<包名>/`（113 个 MIDI + 71 个切点 `.json`，只读汇总，原目录不动），
里面的 `_CUT-REPORT.md` 逐作品写了切点判据与来源目录——要"一眼区分哪些是长尾 A/B 的最新成品"就看这里。

### 3.8 遗留（2026-11-28，不阻塞）

1. **30 部作品没找到驱动**：`build/rename_map.json` 只自动解了 25/117 个旧 archive 名，
   其余要按作品名人工对齐（工具 `tools/resolve_renames.py`，人工表还没建）；
2. **`docs/DRIVER-INVENTORY.md` 的「已解 vs 未解」表已刷新**（2026-11-28，本回一起改的），
   但「其余 200 上下」那行仍要靠 `DRIVER-BACKLOG.md` 的清单撑着；
3. **`build/hootcap/mdrv98` 是个 11 519 字节的文件**（内容 = MDRV98 驱动本体，11-20 留下），
   不是目录；MDRV98 的产物因此落在 `build/hootcap/dofmdx/`；
4. `sayonara_21` 的导出是「抓满 30 000 tick」而非一遍循环；要做循环截断可以用
   `mdrvcap.export.export_loop()`（已有实现，只是没有参考件定长度）；
5. `trigger2` 的 21 首里有 5 首（TRG12/13/15/23/24）循环估不出来，按抓满 20 000 tick 计，
   时长明显偏长（≈98 s）。

## 4. 判据（验收）

- 316 部作品**每部都有归属**，不允许“不知道为啥”；
- A 桶：文件数 > 0、音符数 > 0；
- C 桶：PASS 必须带理由；
- backlog：每组都有**可复现的样本包名**；
- 文档数字与产物目录一致（别再出现 448 / 420 那种对不上）。

## 5. 已知的坑

1. **`_98` 是壳，不是驱动**——去同包找无后缀大文件或 EXE 内嵌；
2. **同名不同构建**——按哈希分类，别按文件名；
3. **别按“最大可执行文件”挑驱动**——会挑中 FM 驱动（`triage2.py` 就偏在这）；
4. **HOOT 包里是解压版数据**，原盘是压缩的（leaf 系 LZSS+XOR）；
5. **FM PASS 是政策**——`.PAI` / `.MV` / FM 版 `.MUS` 直接过；
6. **archive 名对不上**——171 个是 X68000，`tools/resolve_renames.py` 已解 28 个。

## 6. 现成工具

| 工具 | 用途 |
|---|---|
| `tools/dump_all.py` | 把每部作品的文件原样解出 |
| `tools/driver_clusters.py` → `build/driver_clusters.json` | 驱动哈希聚类（主口径） |
| `tools/triage2.py` | 找每包的真驱动（有偏，仅参考） |
| `tools/list_unknown_drivers.py` | 列未分析驱动 |
| `tools/find_embedded_driver.py` | 找 EXE 内嵌驱动 |
| `tools/survey_drivers.py` / `driver_stats.py` | 驱动统计 |
| `tools/resolve_renames.py` | archive 名对齐 |

## 7. 纪律

- **只加不删**：`dump/` 与导出归档只增不改；
- **每个结论带证据**：哈希、包名、驱动大小、地址；
- **别覆盖别人正在改的文件**：动手前先 `git status`；
- 每完成一个桶就更新 `longtail_table.csv`，别攒到最后。
