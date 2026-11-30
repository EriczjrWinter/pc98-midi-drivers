# GBGM 逆向记录

> 对象：`zavas298`（ZAVAS II -メヒテの大予言-，Glodia）里的 `GBGM.EXE` 与 `gbgmp.com`。
> 目标：把它"MIDI program → OPN 音色参数"的表完整采出来，做成 WOPN。
> 完成日期：2026-11-30。

## 1. 包与调用方式

HOOT `glodia.xml`：

```xml
<driver type="opn">pc98dos</driver>
<option name="clockmul" value="8"/>
<rom type="shell" offset="0">gbgm -a</rom>
<rom type="shell" offset="0">gbgmp</rom>
```

包内只有 41 个 `.MID` + `GBGM.EXE`(16448 B) + `gbgmp.com`(99 B)。
⇒ **唯一原始材料是标准 MIDI**，所以这是真正的 "MIDI → FM" 驱动。

```bash
python tools/driver_cal.py --pack zavas298 --exe GBGM.EXE '--cmdline=-a'
```

## 2. 二进制形态：**没有**加壳（原判断已推翻）

| 观察 | 结论 |
|---|---|
| 体里搜不到 `60 1e 06 fc 2e ff 0e`（IBGM 那套 ISR 签名） | 不是 IBGM 家族，代码结构不同 |
| 字符串里出现 `;<;<;>>>@EDGEDCB5…` 这类"乱码" | 那是**数据表**（字符集一类的常量表），不是密文 |
| **文件体 `0x33B4` 与内存 `1010:33B4` 逐字节相同** | **明文，无加密/无加壳** |

⇒ 早期"加壳/加密"的判断是**误判**：当时只凭"没有签名 + 字符串乱码"就下了结论，
后来把文件体与运行期内存 dump 对了一遍，发现完全一致，推翻原判。

（`gbgm -F probe` 会 CPU 异常，纯粹因为 `-F` 是 IBGM 的选项，GBGM 用 `-a`。）

## 3. 接口

### 3.1 `gbgmp.com`（99 字节）的协议

```
cli; ds=es=cs; 设 INT 7Fh → 自己; sti; hlt 循环

INT 7Fh 处理：
  读端口 0x7E0
    0 → int 52h AH=3（复位）
        read(句柄 0) 到自己段 0x163      ← 曲数据从 stdin 读入
        读端口 0x7E4，非 0 用 AX=0x0202，否则 AX=0x0204
        int 52h  AX=0x0204/0x0202, SI=0x163
    2 → int 52h AX=0x0408
```

### 3.2 实测得到的 INT 52h 用法

```python
call_vec(L, 0x52, ax=0x0300)                      # AH=3 复位
call_vec(L, 0x52, ax=0x0204, si=0, ds=BUF_SEG)    # 播放，DS:SI = 曲数据
```

* **`SI` 是 `DS:SI`**：`gbgmp` 会先 `mov ds,cs` 再传 `SI`。漏设 `DS` 会读到垃圾指针，
  表现为"播了几个音就不动"。
* `AH=3` 之后必须从**缓冲区**读曲数据（不是文件名）；这一点和 `SS.COM` 相反
  （后者的 `AH=1` 传的是文件名字符串）。

### 3.3 装载后挂上的向量

| 时机 | 向量 |
|---|---|
| `gbgm -a` 装完 | **INT 52h → `1010:0000`** |
| `AX=0x0204` 播放后 | **INT 08h → `1010:33B4`**（tick 入口） |

`tools/gbgm_vectors.py` 就是比对 IVT 前后差异得出这个结论的。

## 4. INT 08h handler 的内部结构

从模拟器内存 dump 出来反汇编（`1010:33B4`，明文）：

```asm
33B4  60              pusha
33B5  1e              push ds
33B6  2e 8c 16 83 21  mov  cs:[0x2183], ss      ; 存调用方栈
33BB  8c c8           mov  ax, cs
33BD  8e d0           mov  ss, ax
33BF  2e 87 26 85 21  xchg cs:[0x2185], sp       ; 换到自己的栈
33C4  2e ff 0e 5b 20  dec  cs:[0x205B]           ; ★ 节拍分频计数器
33C9  74 03           je   33CE
33CB  e9 bc 00        jmp  348A                  ; 没到点 → 收尾（只回 EOI）
33CE  2e 8e 1e 62 20  mov  ds, cs:[0x2062]       ; ★ 曲数据段
33D3  2e 8b 36 64 20  mov  si, cs:[0x2064]       ; ★ 曲数据偏移
33D8  8a 04           mov  al, [si]
33DA  46              inc  si
33DB  3c 80           cmp  al, 0x80              ; <0x80 → running status
33DF  2e a0 5a 20     mov  al, cs:[0x205A]       ; ★ 上一个 status
33E3  4e              dec  si
33E4  3c c0           cmp  al, 0xC0
33E6  72 0d           jb   33F5                  ; 0x80-0xBF：两个 data
33E8  3c e0           cmp  al, 0xE0
33EA  72 13           jb   33FF                  ; 0xC0-0xDF：一个 data
33EC  3c f0           cmp  al, 0xF0
33EE  72 05           jb   33F5
33F0  e8 bc 05        call 39AF                  ; 0xF0+：系统/meta 处理
```

要点：

| 变量 | 含义 |
|---|---|
| `cs:[0x205B]` | **当前事件的剩余 tick 数**，每 tick `dec`，到 0 才解析下一个事件 |
| `cs:[0x205A]` | 上一个 status 字节（running status） |
| `cs:[0x2062]` / `cs:[0x2064]` | 曲数据指针的段/偏移 |

⇒ **时间来自它自己的 tick 计数，不是硬件定时器。** 只要持续喂 INT 08h 就能推进。

## 5. 探针的三条硬要求（核心结论）

拿真曲子 `Z1BG05.MID`（13998 B，format 0，1 轨，div 48）当模板：

```
前缀 = real[:0xA0]
     = MThd(format 0, ntrk 1, div 48) + MTrk 头
     + FF51 速度 + FF58 拍号 + FF01 轨道名(64 字节)   ← 事件体必须从 0x6B 开始
     + 各通道初始化 B0 64 00 / B0 65 00 / E0 00 40
事件体 = [note-on, note-off, PC p] × 128 + 尾部一个 note
```

| 要素 | 错了会怎样 |
|---|---|
| **format 0 / ntrk 1 / div 48** | 按 div=96 算 tick，全乱 |
| **事件体从 `0x6B` 开始**（64 字节轨道名） | 它从 0x6B 读，读到的是音符数据，把数据字节当 delta，解析出一个 4943 tick 的假间隔，再也不动 |
| 各通道 `B0/E0` 初始化 | 能解析，但通道没注册，**不发声** |

症状统一是：`si ≈ 0x8F`、`delay ≈ 4943`、音色写 0 条。
（判据变量就是 §4 那张表里的 `[0x205B]` / `[0x2064]`。）

**注意 `0x6B` 是可变量**：它等于"头部 meta 结束位置"。换别的曲子要先按同样方式确认。

## 6. 结果

```
20000 tick → 4,264 条寄存器写入
按 key-on 切段 → 129 段，每段 29 个寄存器（24 个音色寄存器 + 0xB0；
                                  其中 0x80-0x8C 被"先清一次再写一次"，取后值）
第 0 段 = 未收到 PC 时的默认音色
[1:129]     = program 0-127
```

| 指标 | 值 |
|---|---|
| 128 个 program 去重后 | **111 种** |
| alg 分布 | `0:28 1:9 2:27 3:12 4:26 5:18 6:4 7:4` |
| 载波 TL | 普遍 23 附近（自带 −17 dB 上限，和 IBGM 一样） |
| program 127 | 驱动返回默认音色（alg 0、TL 115），照实保留 |

抽查：钢琴 alg 2、长笛 alg 3、管风琴/弦乐 alg 4——与音乐常识一致。

## 7. 通道分配：固定映射，没有动态分配（2026-11-30 实测）

GBGM 把 MIDI 通道**硬映射**到硬件槽：

| MIDI 通道 | 去处 | 证据（3 个同时音） |
|---|---|---|
| `ch 0–2` | **FM 三槽** | 5 次 key-on，SSG 写 0 条 |
| `ch 3–5` | **SSG 三槽** | FM 0 次，SSG 写 13 条 |
| `ch 9` | SSG（鼓） | FM 0 次，SSG 写 9 条 |
| `ch 6–15` | 基本丢弃 | ch5/6/7 一起只有 4 条 SSG 写 |

**判据实验**：把三个音放在 **ch 5,6,7** —— 此时 FM 三槽全空。若驱动有"空闲搜索/抢占"，
这三个音必然落到 FM；实测 **FM key-on = 0**。⇒ 不做动态分配、不做抢占，通道号即硬件编号。

**推论**：这些曲子是**手工按 3 FM + 3 SSG 配器**的，FM/SSG 的分工写在 MIDI 通道号里，
不是驱动现场决策。因此 GM→FM 表只需要 `program → 音色参数`，不需要分配策略那一层；
也解释了真实曲子里 SSG 写入占比很高（`Z1BG05` 20000 tick 内 6405 条 SSG 写）。

## 8. 走过的弯路（免得重踩）

1. **PIT 模型不需要**。初次观察端口集合里有 `0x02 / 0x71 / 0x77`，据此以为驱动"读定时器算时间"，
   于是照 NP21W `io/pit.c`（`0x71`=ch0、`0x73`=ch1、`0x75`=ch2、`0x77`=控制字）写了个最小模型。
   实测 **`pit_reads = 0`**——驱动从不读 `0x71`。`0x02` 是 PIC 的 EOI，`0x71/0x77` 只在初始化时编程一次。
   `tools/gbgm_cal.py` 里的 `PitRunner` 保留着，但当前用不上。
2. **自造探针全失败**：format 1 / 多轨 / div 96 / 自造 format 0，全部停在 `si≈0x8F`。
   原因是 §5 三条里的前两条——尤其是 `0x6B` 那个固定起点。
3. **漏设 `DS`**：`AX=0x0204` 的 `SI` 是 `DS:SI`，不设 `DS` 就使唤到垃圾内存。

> **WOPN 结构上的硬要求（2026-11-30 实测）**：打击乐 bank 数**不能写 0**。
> 一开始因为 GBGM 没有 FM 鼓，就把 percussion bank count 填了 0、只写一个 bank 名块，
> 结果 OPN2BE 直接报 Can't open bank file because bad file format。
> 改成「1 个旋律 bank + 1 个打击乐 bank」后即正常；该打击乐 bank 现在装的是**从 `fmmidi.wopn` 借来的一整套 FM 鼓**（32 键，与 IBGM 那份同一套）。
> 两个 bank 现在都是 17750 字节；	ools/verify_community_pack.py 的第 4 项会检查这一条。

## 9. 工具与产物

| 路径 | 作用 |
|---|---|
| `tools/gbgm_vectors.py` | 跑 `gbgm -a` 并比对 IVT，找出装了哪些向量 |
| `tools/gbgm_cal.py` | 装 → 播放 → 推 tick（含 `PitRunner`，当前用不上） |
| `tools/gbgm_fast.py` | 自造探针版（**已证伪**，保留作记录） |
| `drivers/gbgm/tables/gbgm_to_wopn.py` | `build/audit/gbgm_pairs.txt` → WOPN |
| `drivers/gbgm/tables/GBGM_GM.WOPN` | 成品：128 槽 = GM 号，已归一（+9 dB 封顶） |
| `drivers/gbgm/tables/GBGM_GM_raw.WOPN` | 原始电平 |

## 10. 未做/待确认

* **只有一部作品**：GBGM 目前只在 `zavas298` 里见过。若别的 Glodia 包也用同一支驱动，
  表是否相同尚未验证（对比方法：`cal_*.json` 逐字段比，见 IBGM.md §5.4）。
* **没有 FM 鼓表**：OPN 三槽，打击乐走 SSG，故 bank 不带打击乐。
* **未做 FMMIDI 比对**：用户暂时只需要能试听的 bank。

## 11. 与 IBGM 的关系：名字像，表无关（2026-11-30）

`GBGM` / `IBGM` 都以 **"BGM"** 结尾，都是"吃 GM MIDI、吐 OPN 音色"的驱动，看起来像一家人。
实测两边的 128 行表：

| 组合 | 包络最佳吻合均值（满分 20） | 最大 |
|---|---:|---:|
| GBGM × IBGM | 8.78 | 16 |
| GBGM × `gm-old`（无关库） | **9.63** | 16 |
| GBGM × `necopn_gm`（无关库） | 8.91 | 16 |
| IBGM × `gm-old` | 8.12 | 18 |

* **同 program 号直接比：完全相同的音色 0 条**，包络平均吻合仅 3.92/16；
* GBGM 与 IBGM 的距离**不比它与无关通用库更近** ⇒ **两张表各写各的**；
* 命名上的共性更可能只是"**?BGM 驱动**"这个叫法（BGM = 背景音乐），
  而不是"同属一套 GM 驱动"。

**IBGM 的自述**（文件内明文）：

```
Music Driver & MIDIemulator [ ] Ver1.00  (c)1994-1997 Kuni & T.Ike
$IBGM [ ] [GMformat0file]
```

GBGM 里**找不到**类似的署名/版本串，所以也没有作者层面的证据把它们绑在一起。
更极端的是：`GBGM.EXE` 体里 **`BGM` / `GM` / `Ver` / `(c)` / `Kuni` 一个都搜不到**——
它是一支**完全没有字符串**的纯代码驱动（连自己名字都没写，`GBGM` 只是文件名）。

真正共通的只有**协议约定**：两者都要求 **GM 的 format 0 文件**
（IBGM 直接把 `[GMformat0file]` 印在 banner 上；GBGM 实测也是 format 0 / 单轨 / div 48）。
这条约定解释了 §5 里那个"必须 format 0"的现象——不是 GBGM 的怪癖，而是这类驱动时代的通行规格。

## 12. ch9 的 SSG 鼓表（2026-11-30）

GBGM 的打击乐走 **SSG 通道 A**（不是 FM）。逐音独立跑一遍（35–81），结果：

| | |
|---|---|
| 有参数 | **15 面**：35–38、40–50 |
| 静音 | 39、51–81（无任何写入） |

每面鼓 8 个寄存器：

`
0x00/0x01  tone（SSG-A 音高低/高）
0x06       noise（噪声频率）
0x07       mixer（低有效：位 1=关；bit3=noise A，bit0-2=tone A/B/C）
0x08       vol（通道 A 音量）
0x0B/0x0C  env（包络周期）
0x0D       shape（包络形状）
`

抽样：

| note | tone | noise | mixer | vol | env | shape |
|---|---|---|---|---|---|---|
| 35  | B0/07 | 1E  | 80 | 10 | E8/03 | 00 |
| 36  | 1F/08 | 1A  | 88 | 10 | E8/03 | 00 |
| 37  | 5E/00 | 00  | 80 | 10 | BC/02 | **09** |
| 49  | DD/01 | 00  | 88 | **00** | 10/27 | 00 |

**方法上的关键坑**：把多个鼓音塞进同一个 probe，驱动每加一个音就崩一次 SMF 解析
（读到 6 万多的假 delta）。必须**每个音单独一次运行**（装 TSR → 放一个音 → 推 tick）。
脚本：	ools/gbgm_drum_table.py，产物 	ables/drum_ssg_map.json。

对比 IBGM：IBGM 只有 5 面（35/36/37/38/40），GBGM 有 15 面，覆盖面大得多。
