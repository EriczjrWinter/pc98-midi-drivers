# PC-98 MIDI 驱动清单

把这个生态摸清楚，比逐个拆驱动更重要——先知道有多少东西、谁和谁共用。

## 方法：按内容哈希聚类

**不依赖文件名**，因为 HOOT 的 rom 名不可靠（同名不同构建、不同名同一驱动都常见）。

```
1. 从 xml/*.xml 取所有 midiout=1 的作品
2. 打开对应 zip，取出可执行类文件（.COM/.EXE/.DRV/.SYS）
3. 按 MD5 聚类
```

工具：`tools/driver_clusters.py`，明细在 `build/driver_clusters.json`。

## 结果

| 项 | 数量 |
|---|---|
| MIDI 作品（去重后的包） | 405 |
| 能扫到驱动的包 | 288 |
| **不同的驱动文件** | **246** |
| 被 2 个以上作品共用 | 42 |

**246 个驱动，42 个是共享的**——其余两百多个是一个作品一个专用。

## 共用最多的驱动

| hash | 作品 | 大小 | 形态 | 文件名 |
|---|---|---|---|---|
| `18f786793e80` | 12 | 760 | COM | `ARTDI_98.COM` |
| `325f08e122ed` | 12 | 774 | COM | `DOFMDX98.COM` |
| `19845ff5bcb9` | 8 | 6592 | COM-跳转 | `MMD.COM` |
| `699a8a5e19df` | 7 | 4857 | MZ | `FMD.EXE` |
| `9df4716b568d` | 6 | 7128 | COM-跳转 | `MMD.COM` |
| `da3da3a89429` | 6 | 22499 | COM-跳转 | `FMP3.COM` |
| `59e64f42f05c` | 5 | 7057 | COM-跳转 | `MMD.COM` |

> **`FMD.EXE`（风雅）这一行要单列一类**：它**必须用 MIDI 板高仿真才能跑**，不能像 MMD 那样
> 静态解析——驱动自己不算时间，节奏全靠板子的 `$C2`(timebase) / `$E0`(tempo) /
> `$E7`(时钟分割) / `$95`(时钟输出) 和每个时钟回送的 `$FD`。详见
> [`drivers/fugam/docs/FMD.md`](../drivers/fugam/docs/FMD.md) 的「〇、必须靠 MIDI 板高仿真」一节。

## 两个重要发现

### ① MMD 不止 3 个构建

按哈希分，`MMD.COM` 至少有 **6 个不同构建**：

```
6592 (8 部)   7128 (6 部)   7057 (5 部)
7071 (3 部)   7081 (3 部)   6218 (2 部)
```

之前只看实际文件，以为只有 3 个。**同名同版本号，内容不同**——这直接印证了
「同名不等于同构建」。

### ② 很多 .COM 是桩，真身在隔壁

`ARTDI_98.COM` 只有 760 字节、`DOFMDX98.COM` 只有 774 字节，
但同目录下还有 11–24 KB 的 `MDRV98` / `FMD.EXE` / `DOFMD_98.BIN`。

**HOOT 的 `code` 条目经常只是加载器**，真正的驱动是旁边那个大文件。

所以「按最大可执行文件取驱动」这条规则不可靠——**要看 rom 列表的顺序和配对关系**。

#### 命名线索：带 _98 后缀的多半就是这种前端

2026-11-28 实测的几组配对（主驱动 vs _98 前端）：

| 主驱动 | _98 前端 |
|---|---|
| MFD.COM 10424 | mfd_98.com **143**（或 400，视游戏） |
| MS.COM 6531 | ms_98.com 400 |
| MMDR.COM 3954 | mmdr_98.com 400 |
| （ARTD1 嵌在 146 KB EXE 里） | ARTDI_98.COM 760（12 部共用） |

把 mfd_98.com（143 字节）反汇编，它干的事很清楚：

`
cli
out 0x7e8,0x80          ; 板子选择/复位
AH=4A / AH=48           ; 收缩内存 + 分配 0x1000 段
INT 21 AX=257F DX=0145  ; 挂 INT 7F → 自己的处理函数
out 0x7e8,0x81
sti ; loop: int 18      ; 空闲循环
`

INT 7F 处理函数里 in al,0x7e0 读板命令，0/2 转 INT 7C，其余 call 给主驱动。
**它是常驻接口层，不是播放引擎。**

主驱动的接口就是 **INT 7Ch**（`AH=08` 给歌曲缓冲、`AH=00` 播放、`AH=FF` 初始化），
`.MFD` 的容器 / 事件 / 128 条命令 / 48 PPQ 时序已全部解出并导出了 178 个 MIDI，
见 [drivers/mfd/docs/MFD-FORMAT.md](../drivers/mfd/docs/MFD-FORMAT.md)。

例外：BR2_98.EXE 是 139 KB 的真 EXE，不是壳。

#### 线索：HOOT 的 xml option 是「已经逆向过」的产物

做 HOOT 包的人为了让驱动跑起来，必然先摸清过每部作品的集成方式；
成果就写在 romlist 的 `<option>` 里。全库统计（2026-11-28）：

| option | 出现次数 | 含义 |
|---|---|---|
| `clockmul` | 3071 | 定时器倍率（跑对速度的前提） |
| `funcvect` | 1023 | **驱动 API 用的中断向量** |
| `init_pc` | 927 | 驱动入口 PC |
| `mdata_addr` | 908 | **音乐数据在内存里的地址** |
| `midiout` / `midiout_type` | 849 | MIDI 路由方式 |
| `mdata_size` / `mfile_size` / `filesize` / `datamax` | 730 / 637 / 500 / 498 | 数据区大小 |
| `bootcs` / `bootip` | 530 | 启动入口 |
| `mfp` | 348 | MFP 定时器（X68000 系移植） |
| `ssg_mix` / `fm_mix` / `opm_mix` / `pcm_mix` | 630 / 449 / 260 / 185 | 混音比例 |

填得出 `init_pc`、`funcvect`、`mdata_addr`，就意味着有人已经反汇编找到了
**入口、中断、数据区**——这些正好是长尾 triage 最费时间的部分。

**可以这样用**：

- `funcvect` → 先挂这个中断试，别从零扫；
- `init_pc` / `bootcs:bootip` → 驱动入口；
- `mdata_addr` / `mdata_size` → 歌曲数据在内存的落点，做循环/结束检测时直接盯这块；
- `clockmul` / `mfp` → tick 换算（类似 MDRV98 的 4.9082 ms 标定）。

#### 接口文档在 `drivers.xml`，不在 `xml/*.xml`

`xml/*.xml` 只记「这一部用哪个驱动 subtype、参数填什么」；
**驱动 subtype 本身有哪些参数、各是什么语义，在 `hoot.exe -list` 生成的 `drivers.xml` 里**
（2026-11-30 实测：1.1 MB、95 个驱动、每个 option 都带英文说明）。
对 pc98 最有用的几条：

| option | 值 | 说明 |
|---|---|---|
| `funcvect` | `0x7F` | **hoot function vector** —— HOOT 固定放在 INT 7Fh 的功能向量，驱动靠它和 HOOT 交换（这也解释了 `mfd_98.com` 为什么一上来就装 INT 7Fh） |
| `initseg` / `initoff` | — | 代码初始化段:偏移（驱动入口） |
| `wstimer` | `0x1` | 用**波形合成定时器**推进驱动（fairydust 两支都开了） |
| `dummysndrom` | 0/1 | 假音源 ROM（有 PCM/节奏的板子要开） |
| `debug_mem` / `debug_mem2` | 0/1 | 内存 dump（调试） |
| `debug_io` | — | **pc98dos 没有这个选项**（只有 x1 等驱动有），所以"抓 I/O dump"在 pc98 侧不可行 |

板型 subtype 也在这里定义：**`opn` = PC-9801-26K = YM2203**（fairydust 那两支就是它）、
`86`/`opna`/`otomican` 等才是 YM2608 系。

**但要留个心眼**：HOOT 的目标是**放得对**，不是**取得全**——
有些 option 是为播放兼容调出来的补丁值（`clockmul` 尤其可疑），
只能当线索，不能当“真实硬件参数”写进结论。

#### HOOT 做的比想象的多：它还替你解了压

拿原盘和 HOOT 包对同一首（雫 `SZ_GS00.MD`，2026-11-28 实测）：

```
原盘 MUS\SZ_GS00.MD   350 字节，开头 = BC 01 00 00 …
  → u16 解压长度 0x01BC = 444，u16 0，之后是压缩流
HOOT 包 sz_gs00.md     473 字节（≈ 声明长度）
```

多首对照，HOOT 文件大小始终贴着「声明的解压长度」（差 +4～+39，应是它补的头/尾）：

| 曲 | 原盘 | 声明解压长度 | HOOT | 差 |
|---|---|---|---|---|
| GS00 | 350 | 444 | 473 | +29 |
| GS01 | 1259 | 3080 | 3084 | +4 |
| GS05 | 681 | 1311 | 1334 | +23 |
| GS07 | 2960 | 6871 | 6892 | +21 |

**结论**：HOOT 包里放的是**解压后**的歌曲数据；这正好解释了
`_98` 加载器为什么要从 stdin 读——HOOT 把解压好的数据喂给它，
用「原始驱动 + 自制加载器 + 解压数据」这套组合把游戏跑起来。

**对逆向的意义**：

- 有 HOOT 包的作品：**直接拿解压后的数据**，省掉写解压器；
- 没被收录的作品：得自己解叶子系的压缩（线索就是开头「`u16` 长度 + `u16` 0」）；
- 也因此，vgmrips 表里标 `[C]`（压缩存储）的文件，到了 HOOT 包里通常已经是解压版。

## 已解 vs 未解

| 驱动 | 作品 | 状态 |
|---|---|---|
| `MMDR` / `MS.COM` | 4 | ✅ 仿真跑通，173 首 |
| `MMD` | 94 | ✅ 静态解析（14 个构建，756 首；`valkzr98` 的 5967 构建 2026-11-28 补跑 16 曲 × GS/MT-32 = 32 文件） |
| `MDRV98`（D.O./ZyX） | 79 | ✅ A 117 / B 766 / C 50 / `.MDT` 507；另：`sayonara_21` 68V2 走 B 路线（10 曲，9 loop + 1 idle）、`trigger2` 第四种壳 `DOFMDC98.COM`（21 曲 × GS/LA = 42 文件，**7min-fallback / unverified**） |
| `MSDRV4` | 9 包 | ✅ 7 包 / 129 个 MIDI（`stjan2`、`rekiai` 待补） |
| `FMP` / `FFMP` | 21 包 | ✅ 573 个 MIDI |
| `NARU`（POWER DoLLS 系） | 5 包 | ✅ 46 个 `.MID` / 39 不重复；45 首带循环点（整段验证 100%），129 207 音符 / 93.9 分钟；1 首（`ADPD_90M`）每轨独立循环、按 590.8 秒整段放 `_special/`（见 `drivers/naru/`） |
| `FMD` / `FUGAM` | 53 | ✅ 420 首（8 个分支；`bonnou3_98` 1.61 构建 2026-11-28 补跑 10 曲） |
| `MFD` / `USMD` | 6 包 | ✅ 178 个 MIDI（`MFD.COM` 10416/10424 已全解）；`MFD.EXE`（fairydust 两支）**研究结案**：能解析（fn3，`[0xAF]=1`）、能启动（写 8253/PPI）、板 2 = FM（三通道，`0x307F` 只放行 ch0–2）、**无 GM→FM 音色表**（`0xC0` 只推进指针）；**起播缺"事件流"**——`[0x26D1]=0`、`[0xA7]/[0xA9]` 是静态初值，事件流由调用方（游戏/HOOT DOS 层）准备。ch15 的丢弃由此有了硬证据。见 [MFD-EXE.md](../drivers/mfd/docs/MFD-EXE.md)（正式参考）与 [MFD-EXE-SESSIONS.md](../drivers/mfd/docs/MFD-EXE-SESSIONS.md)（工作日志） |
| `AMUS`（Alice Soft） | 1 | ✅ 21 首（Win 侧） |
| `IBGM`（PC-98 的 MIDI→FM/SSG/RHY 转换器） | 10 | ✅ **已完成交付（2026-11-30）**：**218 首**（9 部；photog 用户已收藏排除）+ 128 行 GM→FM 表 + `IBGM_GM.WOPN`；成品 `community/pc98-gm-fm/`。✅ **代码级复刻（2026-12-01）**：全量反汇编 → 规格书 [IBGM-CODE.md](../drivers/ibgm/docs/IBGM-CODE.md) → 实现 `drivers/ibgm/ibgm.py`；photog 78/78 首寄存器流与真驱动逐条一致、渲染 WAV 逐采样相同。⚠ 旧结论"SSG 鼓专用三槽池 / 6FM 满了溢出"已否证：**ch0-5→FM、ch6-8→SSG、ch9→RHY 按通道固定映射**，鼓是 RHY 硬件鼓（`drum_ssg_map.json` 只是无 RHY 的兜底） |
| `GBGM`（Glodia 的 MIDI→FM，OPN） | 1 | ✅ **已完成**：`zavas298`（ZAVAS II）的 128 个 program 全采到，去重 111 种音色 → `drivers/gbgm/tables/GBGM_GM.WOPN`。**没有加壳**（早期误判，已实测更正）；接口 INT 52h（`AH=3` 复位 / `AX=0x0204` + `DS:SI` 播放），时间靠自身 tick 计数不走 PIT。探针有三条硬要求（format 0/单轨/div 48、事件体从 `0x6B` 起、带通道 `B0/E0` 初始化）。见 [drivers/gbgm/README.md](../drivers/gbgm/README.md) |
| `ARTDI_98` / `A3HD_98` | 14 | ⬜ B 桶（缺壳流程） |
| `RCM`（COME ON MUSIC / Roland Recomposer） | 7 部 | ✅ **收档**：`tools/rcm2smf.py` 导出 **168 个 MIDI**（按包内实际音源：`ic_98` MT-32 / `xak3_98` CM-64+GS / `psyuki98` GM / 其余 GS），260 193 音符 / 225.6 分钟；判据 `f8-loop` / `fcfd-cycle` / `source-end`；GSD 已嵌入、CM6 留档；**HOOT 实测对照通过**，文件名/目录名用 HOOT 曲名与作品名。详见 [drivers/rcm/docs/RCM.md](../drivers/rcm/docs/RCM.md) |
| 其余 **172** | — | ⬜ 见 [LONGTAIL-PLAN.md](LONGTAIL-PLAN.md)（2026-11-30 更新；含外部交付库剔除） |

## 保底导出（第一期，已完成）

`tools/dump_all.py` 把每个 MIDI 作品的文件**原样解出来**，按会社/作品归档：

```
dump\<会社>\<档案名>\...      ← 原始文件，一个不少
build\dump_manifest.json      ← 清单：每个作品的文件列表 + 主驱动哈希
```

结果：

| 项 | 数量 |
|---|---|
| 导出的作品 | **316** |
| 文件总数 | 17037 |
| 总体积 | 90.1 MB |
| 识别出主驱动 | 280 |
| 不同驱动（哈希） | **193** |
| 被多部共用 | 48 |

**即使驱动还没解开，数据已经不会丢了。**

> ⚠ **这个 193 和前面的 246 不是一回事，别混用。**
>
> | 口径 | 数字 | 依据 | 可靠度 |
> |---|---|---|---|
> | **主口径** | **246** | 按 XML 的 rom 列表取可执行文件 | ✅ 可靠 |
> | 导出统计 | 193 | 每个包取「体积最大的可执行文件」 | ⚠ 不可靠 |
>
> 后者会**挑错**：同时带 FM 和 MIDI 两套的作品，可能挑中 FM 驱动
> （例如 `OPNDRV.COM` 会被当成主驱动）。它只用于导出归档，**不能用来判断驱动数量**。
>
> 引用数字时请用 **246 / 42**。

### 改名问题

XML 里的 archive 名是旧版 HOOT 的，117 个对不上现名。
`tools/resolve_renames.py` 按编辑距离自动解析了 28 个：

```
gaogao3        → gao3_98
karanonaka_98  → karanon_98
eime_21        → eime_98
zatuon_21      → zatuon_98
```

剩下的对不上的，**171 个是 X68000**（别的机种），只有几十个是 PC-98 真正缺的。

### 一个已知的缺陷

「主驱动 = 体积最大的可执行文件」这条规则**会挑错**：
同时带 FM 和 MIDI 两套的作品，可能挑中 FM 驱动（比如 `OPNDRV.COM` 排到了第一）。

所以清单里的「主驱动」只作参考，**准确的配对要看 rom 列表**（还没做）。

## 下一步

**优先做共用度高的**，而不是随便挑：

1. `ARTDI_98`（12 部，Artdink）—— 桩 + 大 BIN
2. `DOFMDX98`（12 个包 → 79 部作品）—— `.FMD` 明文
3. `FMD.EXE`（7 部，FUGAM）—— A 代已交付 70 文件；B 代 2026-11-25 打通并批量导出 237/255 首，
   11 首 `end=cap` 待修，TLOVE_02/08 与 FMD5 未收口；B 代产物仍 unverified，见
   [`FMD.md`](../drivers/fugam/docs/FMD.md)、[`FMD-BUILDS.md`](../drivers/fugam/docs/FMD-BUILDS.md)
   - **ayayo2_98 / sematte_98 已移出风雅**：分别是
     [`EMD-98`](../drivers/emd98/README.md) + `.EMI`、
     [`ABIKO-98`](../drivers/abiko98/README.md) + `.MUS/.ONS`
4. `FMP3.COM`（6 部）

**`DOFMDX98` 仍然是首选**：79 部作品、数据是明文 `.FMD`（有 `68V2` 签名和偏移表）、
驱动是 11.5 KB 的 COM 式 TSR。

## 外部资料索引（2026-11-28 整理）

社区文档的价值和**边界**要写清楚，不然容易误以为“有文档就不用逆向”。

| 资料 | 能解决什么 | 不能解决什么 |
|---|---|---|
| supersakura `doc/developers/leaf.md` | **叶子系解压**：每字节 XOR 0xFF + LZSS；flag 位 **MSB→LSB**（0x80→0x01）；repeat 命令**先距离后长度**；`.DAT` 的 20 字节头 + 双块结构 | 音乐命令语义（仍要自己拆） |
| supersakura `doc/developers/panda-melody-catspro.md` | 引擎/格式**名录**：Panda House / Melody / Cat's Pro 用过 `USO`、`MFD`、`PCK` | 格式细节——一句都没有 |
| ValleyBell `PC98VNResearch/panda_max` | `PCK-Format.txt`、脚本格式（MDR / CMF）、工具（`pck_packer.py`、`maxpack.py`、`ns-mdr-tool.py`） | **MFD 音乐格式**没碰 |
| vgmrips `PC-98 Sound Drivers` | 驱动名/版本/作者、文件角色标注（`[A]` 归档内、`[C]` 压缩存储）、目标音源（SC-55/MT-32） | 数据结构 |
| HOOT `xml/*.xml` | 每部作品的 option（见上节）——入口、中断、数据地址 | 驱动语义 |
| **HOOT `drivers.xml`**（`hoot.exe -list` 生成，1.1 MB / 95 个驱动） | **HOOT 自带的驱动接口文档**：每个 subtype 的 `<file>` 槽（`code`/`binary`/`file`/`conin`/`shell`…）与全部 `<option>` 都带英文说明。pc98 侧关键项：`funcvect=0x7F`（**hoot function vector**，驱动与 HOOT 交换的固定接口）、`initseg`/`initoff`（入口）、`dummysndrom`、`clockmul`、`wstimer`（用波形合成定时器驱动驱动）、`debug_mem`/`debug_mem2` | 具体驱动内部的命令语义 |
| archive.org `nslaveostsc88pro` | Night Slave 的饭制 MIDI 转换（可作音符级参照；`_xN` 是失败尝试） | 不是权威数据源 |

**结论**：社区能帮到的，基本停在「容器 / 解压 / 脚本」这一层；
**音乐驱动的命令语义，仍然只能我们自己跑、自己拆**——
非 AI 时代没人有耐心把每个驱动都拆到字节级，这活只能现在做。

## 已知的坑

- XML 里的 `archive` 名是**旧版 HOOT** 的，117 个包对不上现名
  （`gaogao3` → `gao3_98`、`karanonaka_98` → `karanon_98`）
  → 所以下载时**不靠映射，直接全下**
- HOOT 的 rom 名有时是内部编号（`000_BOOT`、`MT32_ROM`），不是真实文件名
- 同名驱动的不同构建必须按哈希区分

## 长尾的分层（2026-11-24 重跑 triage）

`tools/triage.py` → `triage2.py` → `driver_clusters.py` 重跑后（`build/driver_clusters.json`），
把 204 个「一对一驱动」按形态和大小分了层：

| 层 | 数量 | 例子 |
|---|---|---|
| **已知家族名** | 69 | `FMD.EXE`、`FMD13.EXE`、`MMD.COM`、`MSDRV.EXE`、`FMP3.COM`、`MUSIC.COM`、`PMD`、`MDRV`、`FMX.COM`、`IBGM.EXE` |
| **小壳（<2KB）** | 34 | `7COLM_98.COM`(400B)、`INT7C.COM`(1188B)、`BUNKA_98.COM`(510B)、`G3M.COM`(736B) |
| **中等未知（2–100KB）** | 71 | `MOTV21.EXE`(89KB)、`HTRON.EXE`(86KB)、`NADL.EXE`(82KB)、`AD.EXE`×3、`MIRAGE.EXE` |
| **疑似游戏 EXE（>100KB）** | 30 | `A1.EXE`、`A4.EXE`、`LUNA.EXE`、`BR2_98.EXE`、`HSB3.EXE` |

**结论**：真正“从零逆向”的核心约 **100 个**（71 中等 + 30 游戏 EXE），不是 204。
其中：

- 69 个已知家族大概率可**复用现有解析器**（MMD/FMD/MSDRV/FMP 系），只需小适配；
- 34 个小壳**跑一下看它调哪个驱动**即可分类；
- 30 个游戏 EXE 是驱动嵌在游戏里，最费劲，**压到最后**。

**建议顺序**：先跑 69 个已知家族（复用现有解析器，最便宜），再扫 34 个小壳（看它调谁），

**更新（2026-11-30）**：已交付作品剔除后剩余 **172 包**（`build/hootcap` 标题 + `build/mmd_out*` 包名 + `D:\music\90S Galgame music\` 外部库，三路合并），执行顺序见 [`LONGTAIL-PLAN.md`](LONGTAIL-PLAN.md)（批次 0 ✅、批次 1 已交付；本节 204 是 2026-11-24 口径）。
71 个中等未知按 HOOT 标签里有没有 `GS`/`GM`/`MT-32` 过滤（FM 一律 PASS），最后动 30 个游戏 EXE。
**先建共用 `loop_detect`**，否则每个驱动都要重写一遍循环判定。

## 未做作品清单（按音源过滤，2026-11-26）

见 **[`WORKS-TARGETS.md`](WORKS-TARGETS.md)**。由 `build/driver_clusters.json` 生成，
已排除交付目录（mmd / fmd / fmd_b / cmidi7 / msdrv / fmp）里的包。

**口径**：

| 类别 | 包数 |
|---|---|
| 未做且音源明确为 MIDI（GS / GM / MT-32 / SC-55 / SC-88 / CM-64） | **306** |
| 未做但无音源标签（需人工判断） | 19 |
| 纯 FM（不列，直接 PASS） | 4 |
| 驱动家族 | 234 |

**音源标签取自作品标题里的括号**（如 `…(MT-32)`），不是 `driver_clusters.json` 的第三个字段——
那个字段是**厂商**（ARTDINK / WOLFTEAM / TGL…），别搞混。

**便宜优先**：38 个家族的驱动我们已经写过解析器（MMD / FMP / DOFMDX / MSDRV / FMD 系），
共 **88 个包**——多数只需适配容器，不是从零逆向。

**复现**：`python tools/triage.py && python tools/triage2.py && python tools/driver_clusters.py`，
分层统计脚本见 `build/_lead_triage_layers.py`（临时脚本，未入库）。

