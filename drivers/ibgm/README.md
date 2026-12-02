# IBGM —— PC-98 的「MIDI → FM/SSG/RHY 转换器」

> ## ⚠ `ibgm.py` 默认不是"逐字节照抄驱动"
>
> 它默认是**面向现代播放环境**的版本，和原始驱动**故意不同**：
>
> 1. **修掉驱动的 bug**（`docs/IBGM-CODE.md` §0 的清单）：ch3-5 的 key-on 写错芯片
>    导致那 3 个声部从来不发声、鼓 note>50 越界读表、有 RHY 的机器上 SSG A 被白封、
>    CC7/力度→TL 的曲线陡到把安静声部压没、note-off 无条件掐断新音；
> 2. **补上原驱动没有的 MIDI/GM 能力**：CC11 表情、CC64 延音、CC120/121/123、
>    GM/GS Reset 与 GS 主音量 sysex、16 通道 → 6 FM + 3 SSG + 鼓的规划；
> 3. **可选的"像 GM 音源"**：GM 鼓 27-87 → 这套 RHY 的 35-50（`--gm-drums`）。
>
> 想拿它当"原始驱动"用（对拍、听原游戏的原声），加 **`--faithful`**：那一档关掉全部改动，
> 寄存器流与真驱动逐字节相同（`tools/ibgm_verify*.py` 用这一档，photog 9 首全绿）。
>
> 换句话说：**默认 = 能用的播放器，`--faithful` = 原驱动**。

PC-98 上有一批**只发标准 `.MID`** 的游戏，靠一支配件在运行时把 MIDI 实时转成 OPNA 发声。
这类驱动里最常见的一支就叫 **IBGM**（`IBGM.EXE`，17 KB 左右），
字符串里有 `IBGM/MIDIemulator/Kuni & T.Ike`。

| | |
|---|---|
| 覆盖 | **10 部**（`photog_98` 用户已收藏、排除；其余：`ryouki2` / `ryouki` / `nzkykg_98` / `gtriangl_98` / `sinwaden_98` / `striders_98` / `bny_98` / `k-marian_98` / `krm_98`） |
| 数据 | **标准 SMF**（format 0/1，自带 GM System On） |
| 状态 | ✅ **代码级复刻完成（2026-12-01）**：全量反汇编 → 规格书 → 现代实现 → 与真驱动逐条寄存器对拍（渲染 WAV 逐采样相同） |

## 它到底怎么工作（一句话）

```
SMF 事件（INT 08 推进）→ 按 MIDI 通道固定分流：
    ch0-5 → FM 六槽 = 双虚拟实例 3+3（ch0-2 走 0x188/0x18A，ch3-5 走 0x18C/0x18E、寄存器号 −3）
    ch6-8 → SSG 三槽（ch6→0x04/05, ch7→0x02/03, ch8→0x00/01；RHY 模式下 ch8 被鼓引擎占用）
    ch9   → RHY 六面鼓（无 RHY 时退回 SSG 鼓，参数流解释）
INT 14（FM Timer A，60 Hz）→ 颤音 / SSG 电平衰减与释放 / 鼓参数扫频
```

**先把"两颗芯片"这件事搞对**：OPNA 有 6 个 FM 通道，但 CH3 是 CSM/3-slot 特殊通道，
所以 IBGM 和当年的同类驱动一样，**只用每颗芯片的 CH0-2**，用两组端口拼出 6 个声道。
渲染侧（`necopna_fmgen.dll`）一个 handle 装两颗 YM2608，`port` 的 bit0 选芯片、bit1 选扩展组；
ch3-5 的写漏掉 `port=1` 路由，现象就是这 3 个声部全哑。SSG 和 RHY 只在 chip 0。
详见 [`docs/IBGM-CODE.md`](docs/IBGM-CODE.md) §0.1。

> **ch3-5 的 key-on：默认已修（当播放器用）**。真驱动把 ch3-5 的音色写在第二颗芯片、
> 但 key-on 只写第一颗芯片，结果那 3 个声部从来不发声（实测只渲染第二颗芯片 = 数字静音）。
> 复刻默认 ix_fm2=True 把它改回第二颗芯片；要逐字节照抄驱动（对拍用）就加 --faithful。
> 详见 [docs/IBGM-CODE.md](docs/IBGM-CODE.md) §0.1。

**没有动态槽位分配**——`docs/IBGM.md` §8.8b 里"6 FM 满了溢出到 SSG"的说法是把
ch6-8（本来就固定走 SSG）当成旋律通道的误读。实测阈值"7 个音开始出现 SSG 写入"
正好是第 7 个音落在 ch6 上。

## 交付物

```bash
# 1) 复刻实现：SMF → 寄存器流 → WAV
python drivers/ibgm/ibgm.py song.mid out.wav

# 2) 用真驱动渲染（对照/验收）
python tools/ibgm_render.py song.mid out.wav

# 3) 批量：整个目录 → WAV
python tools/ibgm_batch.py <输入目录> <输出目录>

# 4) 逐条对拍（真驱动 vs 复刻实现）
python tools/ibgm_verify.py   song.mid
python tools/ibgm_verify_all.py --glob 'P*.MID'

# 5) 看驱动本体（活镜像反汇编）
python tools/ibgm_disasm.py
```

### 依赖与路径（都可覆盖）

渲染要两样外部资源。**核心 DLL 已随仓库带上**，鼓采样仍需自备：

| 资源 | 命令行 | 环境变量 | 默认值 |
|---|---|---|---|
| `necopna_fmgen.dll`（YM2608 核心） | `--opna-core` | `IBGM_OPNA_CORE` | **[`core/`](core/)（仓库自带）**，其次 `D:\gf\necopn-drv-reverse-main\core`、`build/_render` |
| RHY 鼓采样（`2608_bd.wav` 等 7 个） | `--rhy-dir` | `IBGM_RHYTHM_DIR` | `<仓库>/build/_render`（**不随仓库分发**，见下） |
| 主时钟 / 输出采样率 | `--clock` / `--rate` | `IBGM_OPNA_CLOCK` / `IBGM_OPNA_RATE` | 8000000 / 44100 |

> `core/` 里这个 DLL 是**为本流水线编译的双 OPNA 封装**（一个 handle 两颗 YM2608，
> `port` 的 bit0 选芯片、bit1 选扩展寄存器组）。IBGM 的 ch3-5 就靠 `port=1` 进第二颗——
> **这条映射不搞对，那 3 个声部就是哑的**。
> 上游是 fmgen（© cisc，经 NP21/W 移植），许可与改动声明见 `core/LICENSE-fmgen*.txt/md`，
> 仓库根 README 的「致谢」也署了名。商用前需取得 cisc 同意。
>
> 鼓采样（`2608_*.wav`）是 YM2608 节奏 ROM 的 PCM 化数据（版权 Yamaha/NEC），
> **不随仓库分发**；缺了只影响鼓，FM/SSG 照常。

```bash
python drivers/ibgm/ibgm.py song.mid out.wav --rhy-dir D:\samples\2608
```

* **DLL 找不到** → 直接报错并打印该设哪个变量；
* **鼓采样缺失** → 只警告，WAV 照出，**鼓声部静音**（FM/SSG 正常）。

`ibgm.py` 本体（SMF → 寄存器流）只依赖 `tables/*.json`，不需要 DLL 也不需要模拟器；
DLL 只在"寄存器流 → 音频"这一步用。

### 换 build（族 A / 族 B 的表不一样）

仓库里带 **3 份数据表**，都在 `tables/` 下（上传版会包含）：

| 文件 | 用于 | 说明 |
|---|---|---|
| `tables/ibgm_code_tables.json` | **族 A**：photog / ryouki / ryouki2 / striders / sinwaden | 默认；这 5 个 build 的运行时表逐字节相同 |
| `tables/ibgm_code_tables_nzkykg_98.json` | 族 B：nzkykg | 音色表 735 字节不同 |
| `tables/ibgm_code_tables_gtriangl_98.json` | 族 B：gtriangl | 1586 字节不同，鼓表也有差异 |

**前导只有一份**（`tables/ibgm_preamble.json`）：实测 photog / ryouki2 / gtriangl 的 31 条完全相同，
nzkykg 只差 `0x27` 一条 —— 而那条等于 `tables JSON` 里的 `timer_ctrl`
（0x7F / 0x3F），实现会自动用它覆盖，所以不需要按 build 存多份。

```bash
# 直接用另一族的表渲染
python drivers/ibgm/ibgm.py song.mid out.wav --tables drivers/ibgm/tables/ibgm_code_tables_nzkykg_98.json

# 要对拍
python tools/ibgm_verify.py song.mid --pack nzkykg_98 \
       --tables drivers/ibgm/tables/ibgm_code_tables_nzkykg_98.json
```

已验证：nzkykg（83032 条）与 gtriangl（1076 条）的公共前缀与真驱动**逐条一致**。

**要给别的 build 新导一份**（需要本地的游戏包 + unicorn，仓库不含）：

```bash
# 1) 从那个 build 的活镜像导出数据表（自动用内容锚点定位各表）
python tools/ibgm_extract_tables.py --pack nzkykg_98 --out drivers/ibgm/tables/ibgm_code_tables_nzkykg_98.json

# 2) 如果要更新固定前导（探测/初始化写）：
python tools/ibgm_regcap.py <该包的任意一首歌.MID> --pack nzkykg_98 --max-ticks 400 --save-preamble
```

JSON 里带两个 build 级开关，都是从代码里扫出来的：`timer_ctrl`（INT14 尾部写的 `0x27`）与
`csm_ch2`（ch2 有没有 CSM 分支）。音高表与鼓流指针存的是**相对偏移**，与 build 的绝对地址无关。

| 文件 | 内容 |
|---|---|
| `docs/IBGM-CODE.md` | **代码级规格**（全量反汇编结论 + 所有表 + 怪癖清单） |
| `docs/IBGM.md` | 早期日志（逆向过程记录，结论以 `IBGM-CODE.md` 为准） |
| `docs/IBGM-PLAYBACK.md` | 面向"自己写播放器"的速查 |
| `ibgm.py` | 现代复刻实现（只依赖下面两个 JSON） |
| `tables/ibgm_code_tables.json` | 从活镜像导出的全部数据表（音色/音高/RHY/颤音/鼓兜底流） |
| `tables/ibgm_preamble.json` | -J 安装 + fn3 + fn2 的固定 31 条寄存器前导 |
| `tables/IBGM_GM.WOPN` | 可直接导入的 OPN2 音色库（128 音色 + 鼓库） |
| `tables/gm_patch_table.json` | 标定抓包（128 program × 24 寄存器） |
| `tables/drum_ssg_map.json` | **无 RHY 时**的 5 面鼓 SSG 参数（降级路径） |

## 验证结果（2026-12-01）

* 寄存器流：photog 全曲目与真驱动**逐条相同**（端口/寄存器/值/顺序/时间戳）。
* 渲染音频：同一首曲子，驱动抓包与复刻实现喂 fmgen，**前 52 秒逐采样相同**
  （唯一差异是循环点之后的尾巴，实现选择在循环点停）。
* 音高：`tools/ibgm_pitchtest.py` 实测 note 60 → FM block 4 / SSG block 5，
  两者渲染都是 ~C4。

## 关键结论（替代旧版）

- **FM ch0-5 / SSG ch6-8 / RHY ch9**，按 MIDI 通道固定映射；
- **力度 → 载波 TL**：`max(0, 100 − volume×velocity/128)`；调制算子的 TL 来自音色表；
- **RHY 映射**：note 35-50 → 六面鼓（BD/SD/TOP/HH/TOM/RIM），力度 → 该面鼓音量 `vel>>2`；
  note>50 驱动越界读表（PGF_07 会撞上），复刻照抄；
- **时序**：`-J` 模式下 1 INT 08 = 1 MIDI tick，tick 时长 = 驱动自己编程的 8253 分频
  （比 MIDI 规格慢 1.7%）；INT 14 = 60.1 Hz；
- **SSG 的 `0x07` 是读-改-写**，仿真器必须按寄存器回读，否则 mixer 使能位算错。
