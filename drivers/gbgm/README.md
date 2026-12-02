# GBGM —— Glodia 的「MIDI → FM 转换器」

> ## ⚠ `gbgm.py` 默认不是"逐字节照抄驱动"
>
> 默认是**面向现代播放环境**的版本：修掉驱动的 bug（SSG 电平不接音量、
> 鼓包络不分档、扫频增量符号、每 tick 顺序），补上 GM 能力（CC11/CC64/CC120-123、
> 16 通道 → 3 FM + 3 SSG + 鼓的规划、可选 GM 鼓映射），tick 率按 SMF tempo 换算。
>
> 要"原始驱动"那一档（对拍、听原游戏原声）就加 **`--faithful`**：
> 关掉全部改动，寄存器流与真驱动逐字节相同（`tools/gbgm_verify.py` 用这一档）。
>
> 细节见 [docs/GBGM.md](docs/GBGM.md) §14.9 / §14.95 与开头的说明。

PC-98 上有一批**只发标准 `.MID`** 的游戏，靠一支配件在运行时把 MIDI 实时转成 OPN 的 FM/SSG。
**GBGM** 是 Glodia 自家那一支（`GBGM.EXE`，16 KB 左右），目前只确认了一部作品：**ZAVAS II**。

| | |
|---|---|
| 覆盖 | **1 部**（`zavas298`，41 个 SMF） |
| 数据 | **标准 SMF**（format 0，单轨，division **48**） |
| 音源 | **OPN**（YM2203，3 个 FM 槽；HOOT 记为 `driver=opn`） |
| 形态 | 加壳（静态不可读）+ **两段式**（`gbgm -a` 装 TSR，`gbgmp.com` 喂曲） |
| 状态 | ✅ **已完成**：128 个 program 全部采到，成品 WOPN 已出 |

## 为什么要标定

包里的 `.MID` 是标准文件，不需要"导出"；缺的是"**驱动会把它渲染成什么样**"。
所以做的是：喂探针 → 抓 OPN 寄存器写入 → 反推 `program → 音色参数`。

## 工具与产物

```bash
python tools/gbgm_vectors.py              # 看 `gbgm -a` 装了哪些向量
python tools/gbgm_cal.py 20000            # 装 → 播放 → 推 tick，打印统计
```

| 文件 | 内容 |
|---|---|
| `build/audit/gbgm_pairs.txt` | 原始寄存器写入流（`reg val` 十六进制，每行一条） |
| `build/probe/gm_probe_zv.mid` | 可复用的 128-program 探针（喂前必须先按 §5 补齐前缀） |
| `tables/GBGM_GM.WOPN` | **可直接用的 OPN2 音色库**，128 槽 = GM 号，已归一提电平 |
| `tables/GBGM_GM_raw.WOPN` | 同一份、原始电平（A/B 用） |
| `tables/gbgm_to_wopn.py` | 写入流 → WOPN |

详细逆向记录见 [`docs/GBGM.md`](docs/GBGM.md)。

## 关键结论

1. **没有加壳**：`GBGM.EXE` 里没有 `60 1e 06 fc` 那类 ISR 签名（结构不同），
   字符串里的"乱码"其实是数据表；把文件体与运行期内存 dump 逐字节对过，**完全一致**。
   （早期判成"加壳"是误判，已在 `docs/GBGM.md` §2 更正。）
2. **接口是 INT 52h**（`AH=3` 复位、`AX=0x0204` + `DS:SI` 播放、`AX=0x0408` 控制），
   `gbgmp.com` 只是把 stdin 读进内存再转交。
3. **时间不是硬件定时器**：驱动不读 PIT 计数器（端口 `0x71`），只靠自己的 tick 计数
   `[cs:0x205B]` 每 tick `dec`。所以只要喂 INT 08h 就行，**不需要定时器模型**。
4. **探针必须长成它自己曲子的样子**：format 0 / 单轨 / div 48、事件体从 `0x6B` 开始、
   带每通道 `B0 64 00 / B0 65 00 / E0 00 40` 初始化。缺一条就静默卡死。
5. **表是 127 条 + 1 个默认音色**：program 127 返回的是"未收到 program change 时"的初始 patch
   （TL 全 115、alg 0），成品里照实保留。
6. **没有 FM 鼓，但 SSG 鼓表已经拆出来了**：ch9 → SSG 通道 A，**15 面鼓**（35–38、40–50），39 与 51+ 静音。见 `tables/drum_ssg_map.json` 与 docs/GBGM.md §12；WOPN 里仍不带打击乐（那是 SSG，不是 FM）。
7. **通道分配是固定映射**：`ch0–2 → FM 三槽`、`ch3–5 → SSG 三槽`、`ch9 → SSG 鼓`，
   其余通道基本丢弃。判据实验：把三个音放在 `ch5,6,7`（此时 FM 全空），驱动**一个都不给 FM**。
   ⇒ 曲子是**手工按 3 FM + 3 SSG 配器**的，FM/SSG 分工写在 MIDI 通道号里。
   （代码级补充：设备级固定没错，但 **FM 三槽内部还有个小池子** `0x218B` + 抢占，见 §13.3。）

## 代码级结构（2026-12-01）

反汇编 `-a` 装完的活镜像，把结构钉到了地址：`INT 52h` 分派表 `0x4D`、音序器 `0x33B4`、
note 分派 `0x353D`（`ch<3` → FM / `3-5` → SSG / `9` → 鼓）、通道状态表 **`0x21CF`（6×0x16）**、
**音色表 `CS:0x0DE0 + program*32`**、音高表 `0x241B`（FM）/ `0x227B`（SSG）、
载波掩码 `0x2413`。**结构和 IBGM 是同一套代码家族**（0x16 步长、32 字节记录、同一张
`08 08 08 08 0C 0E 0E 0F` 掩码、同一套 ±0x180/±0x300 归一），只是目标硬件与音色库不同。
逐条对照见 [`docs/GBGM.md`](docs/GBGM.md) §13。

## 复刻（2026-12-01）

```bash
python drivers/gbgm/gbgm.py song.mid out.wav            # SMF → 寄存器流 → WAV
python drivers/gbgm/gbgm.py song.mid --dump-regs r.json # 只要寄存器流
```

- `tables/gbgm_code_tables.json`：128 条音色（32B/条）、FM/SSG 音高表、载波掩码、
  颤音表、SSG 衰减位图、16 面鼓的参数流 —— `tools/gbgm_extract_tables.py` 从活镜像逐字节导出
- 对拍：`tools/gbgm_verify.py`（真驱动抓包 `tools/gbgm_regcap.py`，**每 tick 要同时喂
  INT 14 和 INT 08**，否则鼓不动）

**三个向量**：`INT 52`(API) / `INT 08`(音序器) / **`INT 14`(鼓 + 扫频 + 每 tick 引擎)**。
`INT 14` 里靠 OPN 状态位 bit0（Timer A）决定鼓推进，最后写 `0x27=0x3F`。

**和 IBGM 的关系**：不只是数据结构同源——颤音表（12 字节三角波）、SSG 衰减位图（16 字节）、
衰减常量（`0x3000`/`0x280`/`0xB0`）、音符字节的 `sub ah,0xC` 循环、载波掩码，**全部逐字节相同**。
区别只在目标硬件（3 FM + SSG 鼓 vs 6 FM + RHY）和音色库。

对拍现状：`Z1BG05` 前 **339 条**寄存器写逐条一致（含前导、FM 音色/音高、鼓参数流、
INT14 的 SSG 音量与 `0x27`）；之后只剩“空闲 FM 槽的颤音轮询”这类无声差异。细节见
[`docs/GBGM.md`](docs/GBGM.md) §15。
