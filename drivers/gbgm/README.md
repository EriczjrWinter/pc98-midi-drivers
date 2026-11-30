# GBGM —— Glodia 的「MIDI → FM 转换器」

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
6. **没有 FM 鼓，但 SSG 鼓表已经拆出来了**：ch9 → SSG 通道 A，**15 面鼓**（35–38、40–50），39 与 51+ 静音。见 	ables/drum_ssg_map.json 与 docs/GBGM.md §12；WOPN 里仍不带打击乐（那是 SSG，不是 FM）。
7. **通道分配是固定映射，不做动态分配**：`ch0–2 → FM 三槽`、`ch3–5 → SSG 三槽`、`ch9 → SSG 鼓`，
   其余通道基本丢弃。判据实验：把三个音放在 `ch5,6,7`（此时 FM 全空），驱动**一个都不给 FM**。
   ⇒ 曲子是**手工按 3 FM + 3 SSG 配器**的，FM/SSG 分工写在 MIDI 通道号里。
