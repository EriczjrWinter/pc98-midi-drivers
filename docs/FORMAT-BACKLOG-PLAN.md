# 自定义格式逆向计划：POWER DoLLS 系 / SATYR / 官能教習（2026-12-01 指定）

> 对应 backlog：7 包 / 68 个 `.MID`，不是 SMF 也不是 RCM，之前无法交付。
> 本文是执行计划；格式指纹见 `docs/MIDI-FM-CANDIDATES.md`「剩余 10 个含 .MID 包的分类与交付」。

## 0. 目标与边界

```
目标：把 68 个 .MID 解码成标准 SMF 交付
顺带：产出 3 个 GS/MIDI 驱动的采集脚本与格式文档
边界：只做"能听的 MIDI"，不做 FM 音色（这些包 FM 侧走 .CMD/.FMM，不是 MIDI→FM）
```

**关键判断**：这些 `.MID` 在 HOOT 里走 **`midiout=1` + `midiout_type=4`（SC-55）** 配置，
即它们由包内的 **GS 驱动**读取后直接发 MPU。也就是说——**驱动本身就是解码器**，
最省事的路线不是逆向格式，而是**在 harness 里跑驱动、抓 MIDI 输出**（同 fairydust 的 midiout 抓包思路）。

## 1. 分组与依据

| 组 | 包 | 文件 | FM 侧（OPN） | GS 侧（MIDI） | GS 驱动 |
|---|---|---:|---|---|---|
| A. POWER DoLLS 系 | `pdoll_98` 9 / `pdoll2_98` 12 / `pdoll2p_98` 9 / `pdollp_98` 5 / `apdoll2_98` 11 | **46** | `EMI.COM` + `.CMD` | `NARU.COM` + `.MID` | **NARU.COM 5.5 KB**（两构建） |
| B. SATYR | `satyr_98` | **12** | `NAX.COM` + `.FMM`/`.SPB` | `MINT.COM` + `.INS`/`.TDF` + `.MID` | **MINT.COM 18.4 KB** |
| C. 官能教習 | `lesson_98` | **10** | `KASANDRA.COM` + `.CMD` | `MIDIDRV.COM` + `.MID` | **MIDIDRV.COM 11.9 KB** |

**共同点**：都是"双格式包"——FM 版用 `.CMD`/`.FMM`/`.SPB`，MIDI 版用 `.MID`，驱动按配置二选一。

## 2. 方法（四步，按成本从低到高）

### 步骤 1：动态抓包（首选，成本最低）

```
用现有 COM harness（_ss_play.py 的模式：COM 加载 + DOS VFS + 端口挂钩）
· 把单个 .MID 文件喂进驱动（按 HOOT 的 romlist 顺序准备文件）
· 驱动会读 .MID → 解码 → 往 MPU 口（0xE0D0/0xE0D2）发 MIDI 字节
· 抓下字节流 = 解码结果（本身就是 SMF 事件流，只需补 MThd/tempo）
```

**产出**：`tools/<driver>_capture.py`。

### 步骤 2：对照 HOOT（验收）

```
HOOT 的 (GS) 条目就是 midiout=1 录制 → 用它的音符数/时长做基准
判据：抽查 3 首，音符数差 ≤1%、时长一致（循环展开口径按 HOOT）
```

### 步骤 3：批量

```
按包批量跑驱动 → 每个 .MID 一个 SMF → 报告 CSV（时长/音符数/逐通道）
```

### 步骤 4（备选）：静态反汇编

```
若动态路径卡在"需要游戏状态/壳"，退回静态：
  · NARU 5.5 KB / MIDIDRV 12 KB / MINT 18.4 KB 都不大
  · 找文件读取（INT 21 AH=3F）→ 解码循环 → MPU 写出（0xE0D0）
```

## 3. 排期

| 批次 | 内容 | 文件 | 预计 | 依赖 |
|---|---|---|---:|---|
| **P1** | A 组：`NARU.COM` + POWER DoLLS 系 5 包 | 46 | 0.5–1 天 | COM harness + DOS VFS |
| **P2** | C 组：`MIDIDRV.COM` + 官能教習 | 10 | 0.5 天 | 同 P1 的模板 |
| **P3** | B 组：`MINT.COM` + SATYR | 12 | 1 天 | `.INS`/`.TDF` 音色表需一起喂 |
| **验收** | 每族 3 首与 HOOT 对照 + 报告 | — | 0.5 天 | — |

**顺序理由**：NARU 文件数最多（46/68）且驱动最小；MIDIDRV 次之；MINT 最大且依赖音色表文件，放最后。
另外 **NARU / MINT 也是长尾里的独立驱动**（`NARU.COM` 4 包、`MINT.COM` 6 包在批次 3），
做完这轮可以直接复用。

## 4. 风险与判据

```
风险 1：驱动需要游戏主程序/壳（NARU_98.COM 140B / EMIP.COM 177B / MIDIDR98.COM 144B 是壳）
        → 先跑壳，再跑驱动；壳的端口命令可从反汇编读出
风险 2：驱动输出的是"完整曲目"需要 tick 推进（像 MFD 那样）
        → harness 里补定时器/循环推进（SS.COM 的 INT 14 模式可参考）
风险 3：.MID 可能是压缩格式（不是事件流）
        → 看驱动是否走解压循环；如果压缩，先解压再谈格式
判据：交付的 SMF 能解析、音符数/时长与 HOOT 录制一致
```

## 5. 交付物

```
tools/naru_capture.py      / mitm 输出 → SMF
tools/mididrv_capture.py
tools/mint_capture.py
drivers/naru/docs/FORMAT.md       （含文件格式 + 驱动接口）
drivers/mint/docs/FORMAT.md
drivers/mididrv/docs/FORMAT.md
build/hootcap/smf/<作品>/          （68 个 MIDI，按作品分目录）
build/audit/backlog_delivery.csv   （逐首时长/音符数）
```

## 6. 立即可做的第一步

```
1. 从 pdoll_98 取 NARU.COM + PDOLL_98.COM?（壳名待查）+ PDL002GS.MID + CHORUS/REVERB/RHYTHM.DAT
2. 套 _ss_play.py 的 COM harness：装壳/驱动 → 喂 .MID → 挂 0xE0D0 抓字节
3. 若抓到 MIDI 流：直接按 SMF 组装并对照 HOOT 的 (GS) 录制
```

**这一轮不需要先逆向格式本身**——先证明"驱动能跑、能吐 MIDI"，格式自然就解了。

## 7. 执行层任务单（可直接转发）

**任务**：P1 —— 解出 POWER DoLLS 系 5 包的 46 个 `.MID`。

**输入**

```
D:\GamedataUnpack\hoot20251231\pc98\pdoll_98.zip
    NARU.COM(5489) NARU_98.COM(140) EMI.COM(9017) EMIP.COM(177)
    CHORUS.DAT REVERB.DAT RHYTHM.DAT  +  PDL002GS.MID 等 9 个 .MID
D:\GamedataUnpack\hoot20251231\pc98\pdoll2_98.zip       (12 个 .MID)
D:\GamedataUnpack\hoot20251231\pc98\pdoll2p_98.zip      ( 9 个 .MID)
D:\GamedataUnpack\hoot20251231\pc98\pdollp_98.zip       ( 5 个 .MID)
D:\GamedataUnpack\hoot20251231\pc98\apdoll2_98.zip      (11 个 .MID)
```

**参考实现（照抄结构即可）**

```
build/_ss_play.py       COM 加载 + DOS VFS + 端口挂钩 + INT 定时器（本任务的核心模板）
build/_mfd_play.py      Runner：DOS list-of-lists / MCB / INT21 文件服务
build/export_remaining2.py  越界字节修复 + SMF 组装（抓到 MIDI 流后可直接复用）
```

**步骤**

```
1. 用 _ss_play.py 的模式装 NARU_98.COM（壳）+ NARU.COM，按 HOOT romlist 顺序准备文件
2. 把 .MID 文件内容喂进去（hook INT21 AH=3F 读文件，或用内存直接放置）
3. 挂 IN/OUT 0xE0D0/0xE0D2（MPU 口），把驱动吐出的字节流存下来
4. 字节流 = SMF 事件流（补 MThd/tempo/End-of-Track），先人工看一首是否合理
5. 通过后批量 46 首 → build/hootcap/smf/<作品>/ + 每包 report.csv
6. 验收：随机 3 首与 HOOT 的 (GS) 录制对照（音符数差 ≤1%、时长一致）
```

**判据**

```
· 输出 SMF 能被 mido 解析
· 逐通道音符数与 HOOT 录制一致（允许 ±1）
· 时长与 HOOT 一致（循环展开口径同 HOOT）
```

**边界**

```
· 产物只写 build/；报告写 build/audit/backlog_delivery.csv
· 不改交付目录、不碰其他会话的产物
· 若动态抓包 2 天内不通：停止并记档（退回静态反汇编要另开任务）
```

**可能卡点（提前排）**

```
1. 壳 NARU_98.COM 需要端口命令驱动 → 参考 SS.COM 的 0x7E0/0x7E8 协议
2. tick 推进：参考 SS.COM 的 INT 14 模式；这些驱动可能靠 INT 08
3. .MID 若是压缩格式：先看 NARU 里有没有解压循环（文件读入后立刻变形）
```


## 8. 进展：P1 已完成（2026-12-02）

NARU.COM 走「驱动即解码器」抓包路线，POWER DoLLS 系已交付 **45/46**：

```
判据（最终版）：
  · 每 tick 采样 cs:0x25E 的 16 个轨指针，整表状态重复得到候选周期 P
  · 整段验证：逐 tick 对比事件，匹配率 ≥95%（P<15s 时要求 ≥99.9%）
  · 取验证通过的最大 P；L 由「[0,4096) 与 [P,P+4096) 字节自相似 ≥99%」判定
导出：每首 = 引子(L) + 一遍循环(P)，时长 = L+P
```

已修复的两处（本轮）：
`ADPD_10M`（P=16896, L=145）、`ADPD_C0M`（P=13824, L=385）。

**唯一特例 `ADPD_90M`（POPPOBOOV/作戦成功）**：

```
结构：每轨独立循环（INT08 内的 0x6A0 逐轨倒计时/指针），不是整曲统一循环
实测：伴奏轨按 4 cell(36.9s) 循环；ch1/ch8 持续变奏；
      最大相似周期 98304 tick（= 64 cell ≈ 590.8 秒），事件匹配 82%
HOOT 行为：无限循环（用户实测）
处置：按 98304 tick 导出一轮 = 特殊项（不参与 45 首的 loop 统计），
      播放器循环整段；不做格式逆向来求"循环点"——这首没有单点循环
```

结论：**P1 的交付目标已达成**。NARU 私有格式的完整逆向（每轨跳转命令）
从「P1 必需」降为「可选」——它现在的价值只剩：给 90M/类似曲目一个权威结构解释。
`P2（MIDIDRV/官能教習 10 首）`、`P3（MINT/SATYR 12 首）` 仍按原计划进行。
