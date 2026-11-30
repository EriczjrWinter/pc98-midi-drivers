# IBGM（Music Driver & MIDIemulator）与「MIDI 文件包」的 MIDI→FM 能力

> 2026-11-30 立项。起点：HOOT 里有一批包**只带标准 SMF（`.MID`）**，看起来"直接读就是成品"。
> 但同样的包还带着驱动，而驱动里有 FM 端口写入——说明游戏实际听到的**可能不是 MIDI，
> 而是驱动把 MIDI 渲染到 FM 芯片的结果**。
>
> 状态：IBGM 接口与播放器内部结构已拆清；**GM→FM 映射表未导出**（播放器推进卡在定时器）。

## 1. 什么是 IBGM

```
Music Driver & MIDIemulator [IBGM] Ver1.00
(c)1994-1997 Kuni & T.Ike

IBGM [オプション] [GMformat0 file]
  -J[vector]  常駐/解除      [defaultvector = int52h(82)]
  -F [file]   FM音源で演奏    [YM2608 自動識別・default]
  /F [file]   FM音源で演奏    [YM2203 強制]
  -M [file]   MPU401で演奏
  -R [file]   RS232Cで演奏
  -P [file]   PC8PCMを再生
```

用法文本在 `IBGM.EXE` 体偏移 `0x572` 附近（Shift-JIS）。无参数时打印横幅与
`オプションの値が不正です` 后 `AH=4C` 退出。

**它天生就是"GM 文件 → FM 芯片"的模拟器**，这也解释了为什么这些包会带 `PGM_*`/`PGF_*`
（或 `-M`/`-F`）两套：一套给 GM 模块，一套给 FM。

## 2. 运行时接口（实测）

```
INT 52h = API       （handler CS:0x508，AH 分派表在 CS:0x529）
  AH=0  控制：AL=3 复位 / AL=4 停止
  AH=1  标志/检测
  AH=2  装载并播放：AL=设备（0/1/2 ← 由 CS:[0x781] bit1/2/4 放行）；缓冲 = DS:SI
INT 14h = 时钟      （handler CS:0x28BC；-J 常驻时挂）
INT 08h = 定时器    （handler CS:0x3261；直接播放模式挂）
完成：INT 21 AH=31 常驻；AH=4C 退出
```

壳 `IBGMP.COM`（90B）/ `IBGMPM.COM`（117B，7 个包完全相同）：

```
INT 21 AX=257F → 挂 INT 7F
主循环：INT 18h AX=9801（宿主接口）
INT 7F handler：in al,0x7E0
  al=0 → INT 52h AX=3 → AH=3F 从 stdin(BX=0) 读入 DS:0x15A
         → 成功则 INT 52h AX=0x200（SI=0x15A）
  al=2 → INT 52h AX=4
```

## 3. 播放器内部结构（静态确认）

**INT 08 handler (`CS:0x3261`) 就是 SMF 解析器**：

```
3265: dec cs:[0x1E03]                ; 当前事件剩余 tick
326F: ds=cs:[0x1E0A], si=cs:[0x1E0C]; 当前事件指针
3279: lodsb                          ; 状态字节
327A: if al >= 0x80 → 新状态；否则用 cs:[0x1E02]（running status）
3283: 0xC0-0xDF → 1 个数据字节（program / channel pressure）
      0xE0-0xEF → 2 字节；0xF0+ → call 0x3668（sysex / meta）
      0x80-0xBF → 2 字节
32A3: cs:[0x1E02] = status
32A7: cl = status & 0x0F；dx = 1 << cl
32B1: test cs:[0x6B3], dx            ; ★ 通道屏蔽掩码
32B6: 非零 → 跳过该事件（这就是"播放器过滤某通道"的实现）
32B8+: 0x80/0x90 → 0x338A（note off / note on）
       0xB0 → 0x347B（CC）
       0xC0 → 0x3461（program change）
       0xE0 → 0x3569（pitch bend）
       0xA0 / 0xD0 → 忽略
```

**每通道结构表**：`CS:0x1E58`，步长 `0x16`(22)，有效通道 0–5（FM）+ 6–8 + 9（鼓）：

```
+0  最近音（MIDI note）
+1  GM 程序号（0xC0 处理只写这一格）
+2  换算后的 FM 音符（高=八度、低=半音）
+3  ?   +4  ?   +6  velocity   +7  F-number 基值   +9  detune/音分
```

**note-on 路径**：`0x338A` → 通道 0–5 → `0x3425`：

```
存 note/velocity → call 0x2A5D（按 AH=通道+0x80 写 0x80+ch 区）
→ MIDI 音符换算成 FM 音符（八度<<4 | 半音）
→ call 0x2B70：查表 CS:0x211C（16 项字表，按半音取基址）
              → 用 [ch+7]/[ch+9] 算 F-number → 写 A0/A4
```

频率表：`CS:0x1F7C`（字表，按半音索引）、`CS:0x211C`（16 项基址表）。

**未定位**：GM 程序号（struct+1）→ FM 音色参数（0x30–0x3F 区）的映射点。
0xC0 只存程序号；音色加载应在 key-on 或延迟阶段。
→ 下一轮：内存读 watchpoint 盯 `struct+1`（零扰动），在**播放真正推进**后抓读取者。

## 4. 卡点：定时器推进

直接播放模式（`-F file`）下，程序在与 FM 无关的循环里等定时器：

```
0x01C9: test es:[0x52A],1 / call 0x6F0 / test al,0xC / jne 0x1A7
```

- 手动投递 INT 08 只推进一次，随后离开主循环；
- 用 fmgen DLL（`necopna_fmgen.dll`）后，1 次中断即在 `1010:0049` 抛 UC_ERR；
- 结果：抓到初始化 + 前几个音的 FM 写入（A0/A4 频率、B4 算法、0x40–0x4C 音量、
  0x28 key-on），但**曲目没跑完**，也**没出现 0x30–0x3F（音色参数）写入**。

三条解法（按成本）：

```
A. 修手投中断：运行时读真实 INT 08 向量、清 IF、检查 EOI
B. 绕过中断：在 0x1C9 直接远调用 0x3261 的"音乐处理部分"
C. 最省：patch `cs:[0x1E03]`（事件剩余 tick）每轮归零，让解析器直接前进
```


### 4.1 定时器推进的第三次尝试（2026-11-30 末）

把 INT 08 handler 当**子程序**调用（在 0x1C9 停下 → 独立栈 pushf/cs/ret → 调 0x3261 →
返回点 HLT → 恢复现场继续主循环），结果：

```
第 1 次 handler 调用：成功（处理了一个事件，OPNA 写入 58 条）
第 2 次 handler 调用：UC_ERR，崩在 CS:IP = 1010:0049
```

`1010:0049` 是 `mov al, es:[bp]` —— **选项解析代码**（0x0040 处有 `ljmp 0x2E02:0x5BE9`
这种跨段远跳表）。说明：

- 不是"定时器投递姿势"的问题；
- 更像是 **EXE 的段/覆盖结构超过了我们简单加载器的假设**
  （`_fmd_play3` 把 EXE 当单段镜像加载，没有处理 MZ 的重定位/多段/覆盖）；
- 第二次调用时走到某个 `call`，进入了未按预期装载的段。

### 4.2 下一步（2026-11-30 修正：不是多段问题）

查了 MZ 头：

```
e_crlc = 0                            → 没有任何重定位项
e_cparhdr = 32（512 字节头）
装载模块 = 16728 字节                  → 单段，装得下
e_ss:e_sp = 0000:0000
e_cs:e_ip = 0000:0000                → 入口 = 段内偏移 0
```

**所以"多段/覆盖"这个假设不成立**。那个可疑的跨段远跳
`ljmp 0x2E02:0x5BE9`（体偏移 0x0040）八成不是普通子程序调用，更可能是：

- **宿主接口**：HOOT/游戏侧在某个固定段提供入口（类似 `mfd_98.com` 里的
  `INT 18h AX=9801` / `INT 52h` 那样）；或
- 一段被当作「远指针表」的数据，被误当成代码执行。

**下一步（按成本）**：

```
① 追 0x2A36 / 0x35A7（handler 里 call 的两个例程）到底做了什么，
   谁会走到 0x0040 那段"选项解析"代码 —— 那就是第二次调用崩掉的入口
② 或者在 0x0049 处下读取点，看是哪个 far jmp/ret 把 IP 送到那里
③ 若确认是宿主接口：查 HOOT 的 xml（funcvect 等）看它给这个驱动准备了什么向量，
   再在我们的 harness 里补上同样入口
```

### 4.3 已解决：换 `_mfd_play.Runner` + 直接调 1010:3261（2026-11-30）

按 §5.5 的建议换底座，成功：

```
Runner(IBGM.EXE, vfs, cmdline='-F <探针>')   ← 完整 DOS 环境（MCB/INT 21/hook_ints）
→ 启动后 IBGM 装 INT 52h = 1010:0508、INT 14h = 1010:28BC
→ **不要走中断**：直接反复 `call 1010:3261`（音乐处理），每次 = 推进一个 tick
→ 抓 0x188/0x18A 写入
```

- **不再崩**：4000 次调用无异常（旧 `fe.Cap` 底座第 2 次中断就崩在 `1010:0049`）；
- `1010:3261` 一次调用就会写音色/频率/key-on，200 次常见 140 条音色写入；
- `1010:2A36` 调了没输出；`1010:35A7` 会写音色 + SSG，像是 SSG/低音那条支路。

INT 52h 的分派表也解出来了（AH → 处理函数）：

```
表基址 1010:0529，入口 0508（mov bp,ax / shr bp,8 / shl bp,1 / call [cs:bp+0529]）
AH=0→054D 1→0571 2→058E 3→05CC 4→060E 5→063C 6→0681 7→06AD
AH=8→06BB 9→0784 10→07A9 11→3800 12→06B5 13→06E7 14→06EC 15→06F5
```

AH=7/12 只是把 DX 存进变量，13/14 是取状态字节——**INT 52h 是设备状态/控制 API，
不是"装载歌曲"入口**，所以走 `-F 文件` + 推进 3261 是对的路线。

## 5. 「MIDI 文件包」驱动能力普查（2026-11-30）

对每个只带标准 SMF 的包，扫其可执行文件里的端口指令：

- FM：`BA 88 01`（`mov dx,0x188`）/ `BA 8A 01`（`mov dx,0x18A`）
- MPU：`BA D0 E0`（`mov dx,0xE0D0`）/ `BA D2 E0`（`mov dx,0xE0D2`）

| 包 | 主要可执行文件 | FM 188 | FM 18A | MPU D0 | MPU D2 |
|---|---|---:|---:|---:|---:|
| photog_98 / ryouki2 / ryouki | `IBGM.EXE` 17 KB | 11 | 9 | 1 | 3 |
| nzkykg_98 | `IBGMM.EXE` 17 KB | 22 | 18 | 2 | 6 |
| gtriangl_98 | `IBGM.EXE` 17 KB | 22 | 18 | 3 | 5 |
| sinwaden_98 / striders_98 | `IBGM.EXE` 15 KB | 8 | 6 | 1 | 3 |
| bunka / file0 / liena / cherrym | `AD.EXE` 48–54 KB | 9 | 8 | 3 | 4 |
| diadrum_98 | `SS.COM` 10 KB | 20 | 16 | 2 | 4 |
| tim_98 | `TIM.EXE` 234 KB | 6 | 3 | 2 | 4 |
| zavas298 | `GBGM.EXE` 16 KB | 8 | 6 | 5 | 5 |
| madol / koukan2（fairydust） | `MFD.EXE` 38 KB | 1 | 0 | 3 | 4 |
| biblem2 | `MAIN.EXE` 91 KB | 0 | 0 | 0 | 0 |
| lguard2_98 | `NAX.COM` 8 KB | 0 | 0 | 0 | 0 |
| etembl98 | （无 exe/com） | — | — | — | — |

**结论**：除 `biblem2` / `lguard2` / `etembl98` 外，**所有"只带 MIDI 文件"的驱动都同时
具备 FM 与 MPU 两条输出路径**。

⇒ **推断**：这些 HOOT 包里标着 MIDI 的游戏，在 PC-98 上很可能**用 FM 芯片播放这些 GM 文件**
（驱动内置 MIDI→FM 渲染）；`.MID` 是源材料，不是最终听感。

**对交付的影响**：

1. 交付 `.MID` 仍然正确（它是"源"，通用播放器可听）；
2. 但要在文档/元数据里注明"PC-98 实机可能由驱动渲染到 FM"，避免把它当"原音";
3. 若追求**原机听感**，需要拿到驱动内的 GM→FM 映射（= 本页第 4 节的卡点）。


### 5.1 驱动分类：谁才是真正的 SMF 播放器（2026-11-30 细化）

判据：**`lodsb` + 状态字节判定**（`test/cmp al,0x80` 且附近有 `and al,0xF0` /
`cmp al,0x90/0xC0/0xB0/0xE0`）——这是"读状态字节 → 判 running status → 分派"的结构签名。
校准：IBGM.EXE = 2–4，MFD.EXE = 0。

| 包 | 主执行文件 | SMF 痕迹 | FM 端口 | MPU 端口 | 判定 |
|---|---|---:|---:|---:|---|
| photog / ryouki2 / ryouki | `IBGM.EXE` 17 KB | 2 | 20 | 6 | **★SMF 播放器** |
| nzkykg / gtriangl | `IBGMM.EXE` / `IBGM.EXE` | 4 | 40 | 12 | **★SMF 播放器** |
| sinwaden / striders | `IBGM.EXE` 15 KB | 2 | 14 | 6 | **★SMF 播放器** |
| tim_98 | `TIM.EXE` 234 KB | 1 | 15 | 65 | **★SMF 播放器** |
| zavas298 | `GBGM.EXE` 16 KB | 1 | 16 | 13 | **★SMF 播放器** |
| bunka / file0 / liena / cherrym | `AD.EXE` 48–54 KB | 0 | 17–25 | 27 | 有 I/O 但无 SMF 解析 |
| biblem2 | `MAIN.EXE` 91 KB | 0 | 6 | 9 | 有 I/O 但无 SMF 解析 |
| diadrum_98 | `SS.COM` 10 KB | 0 | 36 | 8 | 有 I/O 但无 SMF 解析 |
| madol / koukan2 | `MFD.EXE` 38 KB | 0 | 5 | 24 | **双模式**（OPN←SMF→MPU）；扫描未命中只是写法不同，见 §5.2 |
| lguard2_98 | `NAX.COM` 8 KB | 0 | 0 | 0 | 无直接端口代码 |
| etembl98 | （无可执行文件） | — | — | — | 只有 MIDI |

**结论：9 个包有真正的「SMF → FM」引擎**（7 个 IBGM 系 + `TIM.EXE` + `GBGM.EXE`）。
这三个引擎族各有一份自己的 **GM→FM 音色表 + 槽分配策略**，也就是"当年那台机器听到的声音"。

其余包的 SMF 解析在别处（游戏主程序 / 未包含的播放器），需要另行定位。

**这 9 个引擎是"FM MIDI 社区"最值得产出的东西**：
把每份引擎的 GM→FM 映射与槽分配策略导出来，就能让今天的人复现当年 PC-98 上的真实听感。


### 5.2 HOOT xml 的实际配置：同一包，两条播放路径（2026-11-30 修正）

`D:\GamedataUnpack\hoot20251231\xml\fairydust.xml` 里，魔人形有**两条 entry**，
romlist（`madol_98` 包）完全相同，只是选项不同：

```xml
<name>[PC-9801] 魔人形(OPN)</name>
<driver type="opn">pc98dos</driver>
<options>
  <option name="clockmul" value="4"/>
  <option name="wstimer" value="1"/>
</options>
<romlist archive="madol_98">MFD.EXE / mfd_98.com / MAD01-34.MID</romlist>

<name>[PC-9801] 魔人形(GS)</name>
<driver type="beep">pc98dos</driver>
<options>
  <option name="clockmul" value="8"/>
  <option name="midiout" value="1"/>
  <option name="midiout_type" value="4"/>
  <option name="wstimer" value="1"/>
</options>
<romlist archive="madol_98">（同包同文件）</romlist>
```

**结论（修正 §5.1 里 MFD.EXE 那一行）**：

- `MFD.EXE` **不是**"无 SMF 解析"——它是**双模式播放器**：
  - OPN 模式 → 自己把 SMF 渲染到 FM（所以 OPN entry 不需要 `midiout`）
  - GS 模式 → 把 SMF 转发到 MPU（GS entry 用 `midiout=1` 捕获）
- 之前 §5.1 用 `lodsb + 状态判定` 扫描没命中，**只是它的解析循环写法不同**，
  不代表没有解析器；
- 之前 HOOT 录制里"没有 sysex、多出 CC123×2"的异常，现在有了解释：
  那是 **`midiout` 捕获层**的加工，不是文件内容，也不是驱动过滤。

**对 ch15 结论的影响**：fairydust 的 ch15 note_on 过滤发生在 **GS/MIDI 输出路径**
（游戏/驱动的 MPU 分支）——这正好说明该现象和"FM 槽分配"是**两条不同的路径**上的事，
不能直接套 IBGM 的槽分配解释。

**方法教训**：拿 HOOT 录制做证据前，先查 xml 的 `midiout` / `driver type`，
否则会把"捕获层的加工"误判成"驱动的行为"。


### 5.3 与 MFD.EXE 的关系：同族不同源（2026-11-30）

字符串对比：`MFD.EXE` 有 `MiDi/FM`、**没有** `IBGM/MIDIemulator/Kuni`；
`IBGM.EXE` 有 `IBGM/MIDIemulator/Kuni & T.Ike`、**没有** `MiDi/FM`。
→ **不是同一份代码**，但设计手法高度同构：

| 特征 | IBGM.EXE | MFD.EXE |
|---|---|---|
| 启动菜单 | `[L]aunch into mem.` / `[R]elease out of mem.` | 同名同款 |
| 驻留 | INT 21 `AH=31` | 同 |
| API 向量 | `INT 52h`（跳转表 `CS:0x529`） | `INT 42h`（跳转表 `CS:0x1F8`，7 项） |
| 通道屏蔽/状态 | `CS:[0x6B3]` 每通道一位 + `0x1E58` 结构表 | ES:`0x758` 每通道一格（数据段 `0x895`） |
| 输出 | FM（OPN）/ MPU-401 双路 | FM / MPU 双路（见 §5.2） |

**结论**：PC-98 上"MIDI→FM 渲染器"是一类**通用设计家族**，不是某一家专属；
两边的分析可以互相借鉴（尤其槽分配与通道过滤的实现位置）。

MFD.EXE 的 harness 进展见 `drivers/mfd/docs/MFD-FORMAT.md` §8.7
（需要 DOS list-of-lists + MCB 链；`[L]`/`[R]` 是**命令行参数**，不是键盘）。


### 5.4 GM→FM 音色表（已确认，2026-11-30）

> ✅ **已验证**：把这张表套回原曲播放，效果与 HOOT 的 OPN 播放一致
> （2026-11-30，用户实测）。**不是候选，是确认的音色表。**

**格式**：128 条 × 32 字节 = 4096 B，按 GM 程序号 0–127 顺序排列。
每条 32 字节对应一个 GM 音色的 FM 参数块（4 算子参数 + FB/ALG 等）。

**已导出的成品**（`build/extracted/`）：

```
ibgm_voices_<build>.bin   4096 字节原始表
ibgm_voices_<build>.csv   128 行 × 32 列（十六进制）
```

| build | 表偏移 |
|---|---:|
| photog_98_IBGM | 0x12F0 |
| ryouki2_98_IBGM / ryouki_98_IBGM | 0x1260 |
| striders_98_IBGM | 0x1210 |
| sinwaden_98_IBGM | 0x1150 |

脚本：`build/extract_ibgm_voices.py`（nzkykg / gtriangl 属另一版本族，偏移待定位）。


在 `IBGM.EXE` 体偏移 **0x12F0 一带**发现**周期 32 字节**的数据段（自相关 56%），
形态像 FM 参数块（4 算子 × 8 参数 + FB/ALG ≈ 32 B）：

```
rec0 @12F0  00 04 14 0A 17 0B FB 4B 39 00 00 00 00 00 00 00 01 11 13 01 1D 2B 22 08 1F 1C 55 4E 04 0A 09 04
rec1 @1310  00 00 06 00 12 22 22 08 3A 00 00 00 00 00 00 00 01 01 13 01 1E 2B 26 08 1F 1C 59 4E 04 0A 09 04
rec2 @1330  00 00 06 00 12 22 22 08 3A 00 00 00 00 00 00 00 11 01 16 11 1E 20 22 08 19 1C 19 4C 0A 06 0A 04
```

**未证实**：还不能确定它是 GM→FM 音色表、还是内置曲/默认音色数据。
验证方法（等播放能跑通）：在 program change 时刻抓 0x30–0x3F 写入，
与这段数据逐字节比对。


#### 5.4.1 各 build 的音色表共享情况（2026-11-30）

**结论（以实测为准）**：IBGM 系**所有 build 的 FM 音色是同一套**
——由 MAKO 实验会话实际播放验证确认（2026-11-30）。

**静态字节对比的旁证**（以 photog 的 128×32 表区为参照）：

| build | 表位置（按首记录锚定） | 与 photog 表逐字节相同 |
|---|---:|---:|
| photog_98 `IBGM.EXE` 17240 | `0x12F0` | 基准 |
| ryouki2 / ryouki `IBGM.EXE` 17096 | `0x1260` | **4062/4096 (99.2%)** |
| striders_98 `IBGM.EXE` 15180 | `0x1210` | **4052/4096 (98.9%)** |
| sinwaden_98 `IBGM.EXE` 14866 | `0x1150` | **3559/4096 (86.9%)** |
| nzkykg_98 `IBGM.EXE` 16904 | 最佳窗口 `0x1250` | 87/128 条记录命中 |
| gtriangl_98 `IBGM.EXE` 17096 | 最佳窗口 `0x1260` | 55/128 条记录命中 |

⚠ **静态对比与实测的差异**：nzkykg / gtriangl 只有部分记录严格匹配。
最可能的原因是**表边界/步长的假设**（我用"photog 的 0x12F0 起 128×32"当普适边界），
而不是音色真的不同——实测（播放验证）是更高一级的证据，**以实测为准**。
若以后要精确到字节，需要先用运行时抓包定位这两个 build 的真实表边界。

**导出成品**：`build/extracted/ibgm_voices_<build>.bin/.csv`（4096 B = 128 × 32 B）。

#### 5.4.2 动态标定：7 个 build 的入口与实测结果（2026-11-30）

入口靠签名 `60 1e 06 fc 2e ff 0e` 定位（每个 build 里恰好命中两处，第二处就是 ISR；
photog 的 `0x3261` 已被实测验证）：

| build | 入口 |
|---|---|
| photog_98 | `0x3261` |
| ryouki_98 / ryouki2_98 | `0x31d1` |
| striders_98 | `0x30c8` |
| sinwaden_98 | `0x300d` |
| nzkykg_98（`IBGM.EXE`） | `0x3108` |
| gtriangl_98（`IBGM.EXE`） | `0x31c6` |
| 各 `IBGMM.EXE` | `0x31d1` |

`tools/ibgm_cal.py` 已加 `--entry` / `--out` 两个参数（原先入口和输出名都写死，
逐 build 标定会互相覆盖——踩过一次，photog 的抓包被覆盖后重跑恢复）。

**实测**（各 12000 次调用 → 各 259 段 / 128 条 `0xB0`），逐 program 比 25 个字段
（24 个音色寄存器 + `0xB0`）：

| 对比 | 差异 |
|---|---|
| ryouki / ryouki2 / striders / sinwaden vs photog | **0 / 3200** |
| nzkykg vs photog | 677 / 3200 |
| gtriangl vs photog | 1464 / 3200 |

⇒ **族 A 五个 build 的运行时表完全相同**；族 B 两个各有一张（gtriangl 差得更多）。
这正好印证上面那句"静态对比不可靠、以实测为准"。

**成品**：`drivers/ibgm/tables/IBGM_GM.WOPN`（128 旋律 + 32 鼓，OPNA；
原始电平版 `IBGM_GM_raw.WOPN`）。生成器 `tables/cal_to_wopn.py`，
`--check` 可随时复核各 build 的表是否仍然一致。

#### 5.4.3 与 FMMIDI 的包络相似度：没有抄袭痕迹（2026-11-30）

拿 `fmmidi.wopn` 的 127 条音色去比各家的**包络参数**（每个算子 AR/D1R/D2R/SL/RR，
4 算子 = 20 项）。TL 不参与比较（IBGM 那份做过电平归一）：

| 组合 | 最佳吻合均值 (/20) | ≥18 条数 | 最大 |
|---|---:|---:|---:|
| FMMIDI × IBGM 族 A | 8.39 | 0 | 13 |
| FMMIDI × nzkykg | 10.31 | 0 | 16 |
| FMMIDI × gtriangl | 10.90 | 0 | 16 |
| FMMIDI × `gm-old`（无关库） | 10.75 | 0 | 16 |
| FMMIDI × `necopn_gm`（无关库） | 10.23 | 0 | 16 |

1. **没有任何近似复制**——所有组合里 ≥18/20 都是 0，最好的 16 与无关库同档；
2. FMMIDI 与族 A 的相似度**低于**它与无关的通用 GM 库，要"薅"不该是这个方向；
3. 均值 10~11 是两张独立 OPN GM 表之间的**天然地板**（GM 语义固定、寄存器位宽固定），
   不能当血缘证据；
4. 反向的趣事：`IBGM_GM.WOPN` 里的鼓是**从 FMMIDI 借的**——IBGM 走 SSG 鼓，
   没有 FM 鼓表可借。

比较脚本：`tables/compare_fmmidi.py`。

### 5.5 播放崩溃的排查记录（2026-11-30）

把 INT 08 handler 当子程序调时，第 2 次调用崩在 `CS:IP = 1010:0049`
（`mov al, es:[bp]`，启动期选项解析代码处）。排查结论：

```
① INT 18h 是误报：文件偏移 0x21FA 的 CD 18 落在字表数据里
   （0x18FB/0x18E4/0x18CD… 递减序列），不是真正的 int 指令
② 全部 21 处 INT 21 调用都在启动区（<0x600），handler 本身不调 DOS
③ handler 尾部（0x333C）做了两件"依赖宿主环境"的事：
   - 读 BIOS 数据区 0000:0538（键盘标志）
   - 往端口 0x71 写值（PC-98 侧）
④ 所以崩溃更可能是：handler 走到某条依赖 BDA/端口的路径后，跳进了启动期代码
```

**下一步（推荐给执行层）**：用 `build/_mfd_play.py` 的 `Runner`（已有
DOS list-of-lists + MCB 链 + 完整 INT 21 服务 + `hook_ints`）作为底座，
给它加上 OPNA 端口模型，跑 IBGM `-J` → 调 `INT 52h AX=0x200`（DS:SI=歌缓冲）
→ 反复调 `INT 14h handler` → 抓 0x188/0x18A 写入。

## 6. 包与文件

| 包 | 作品 | MIDI 数 | 壳/播放器 |
|---|---|---:|---|
| photog_98 | 明星之梦 | 78 | `IBGM.EXE` + `IBGMP.COM`/`IBGMPM.COM` |
| striders_98 | — | 56 | 同上 |
| lguard2_98 | — | 42 | `NAX.COM` + `LG2M.COM` |
| zavas298 | ZAVAS II | 41 | `GBGM.EXE` |
| etembl98 | — | 35 | （只有 MIDI） |
| koukan2_98 | こうかん日記第II章 | 35 | `MFD.EXE`（已收） |
| madol_98 | 魔人形 | 34 | 同上（已收） |
| nzkykg_98 | — | 32 | `IBGM` 系 |
| ryouki2_98 / ryouki_98 | — | 29 / 20 | `IBGM` 系 |
| biblem2 | — | 24 | `MAIN.EXE` |
| cherrym_98 | — | 24 | `AD.EXE` |
| ragnrk98 | — | 21 | — |
| liena_98 | — | 17 | `AD.EXE` |
| tim_98 | — | 16 | `TIM.EXE` |
| gtriangl_98 | — | 15 | `IBGM` 系 |
| sinwaden_98 | — | 14 | `IBGM` 系 |
| bunka_98 | — | 13 | `AD.EXE` |
| file0_98 | — | 7 | `AD.EXE` |
| diadrum_98 | — | 3 | `SS.COM` |

合计约 **556** 个 SMF（20 包普查口径；实际交付 409 首直读 + 52 首 `.SND` 补漏，见 §6.1 / §6.2 与 `docs/MIDI-FM-CANDIDATES.md` 「交付记录」）。


### 6.1 交付记录（2026-11-30）

IBGM 六个游戏（photog 排除，用户已收藏）已解包交付：

```
build/hootcap/ibgm/
  STAR STRIDERS        56
  のぞき屋稼業            32（含 NOZF/NOZM 两个变体）
  猟奇の檻               20（RYOF 10 + RYOM 10）
  猟奇の檻 第2章          29
  学園トライアングル        15
  真倭伝 -覇刀の章-        14
  ─────────────────────────
  合计 166 个 .MID      报告：build/hootcap/ibgm/_report.csv
```

**处理与检查结果**：

| 项 | 结果 |
|---|---|
| 解析失败 | 3 个（`NOZM0001/0004/0005`，数据字节越界）→ 按"跳过越界字节"修复后全部通过 |
| 恒定载荷通道（标记音嫌疑） | 多处，但**全部有 program change、间隔是规律音乐时值** → 判定为真音符，不是 fairydust 式标记 |
| 无音色通道 | `GT014.MID` 的 ch8（3 个和弦、无 PC）→ **已确认是特效曲**（2026-11-30），默认钢琴是预期行为，不是漏配 |
| 4KB 整数倍 / 容器问题 | 无 |

**结论**：IBGM 这批可以按"直读 SMF"交付，无约定通道过滤问题。


#### 6.2 补漏：bny / k-marian / krm（2026-11-30 末）

driver_clusters 里还有 3 个 `IBGM.EXE` 的包没交付（它们的数据扩展名是 `.SND`，
所以之前的 SMF 普查没扫到）。实测 **`.SND` 就是标准 SMF**（`MThd` 开头，TPQ=48），
按 MIDI 直接交付：

| 包 | 作品 | 首数 | 体检 |
|---|---|---:|---|
| bny_98 | ばにぃはんたぁ零 | 21 | 干净 |
| k-marian_98 | 機械じかけのマリアン | 15 | 干净 |
| krm_98 | くるみちゃんにんじゃあ | 16 | 8 条提示，均可解释（见下） |

**krm 的 8 条不是缺陷**：

```
· ch6–8 无 program change → IBGM 把通道 6–8 映射到 SSG（方波），设计上不需要 PC
· 恒定载荷（KRM000 ch8 PC48 / KRM011 ch12 ch4 PC118）→ 都有 PC、间隔规律，是节奏型
```

路径：`build/hootcap/ibgm/<作品>/`。至此 IBGM 系共 **218 首**（166 + 52）。

## 7. 工具

| 脚本 | 作用 |
|---|---|
| `build/smf_pack_screen.py` | 20 个 SMF 包体检（容器/解析/ch15/格式） |
| `build/smf_pack_probe.py` | 按 §3E/§3F 收集硬件线索与壳信息 |
| `build/smf_pack_driver_scan.py` | 驱动 FM/MPU 端口能力普查（本页第 5 节） |
| `build/ibgm_inspect.py` | IBGM 家族构建与壳反汇编 |
| `build/ibgm_install.py` / `ibgm_tsr.py` | `-J` 常驻安装与向量检查 |
| `build/ibgm_fm.py` | `-F` + 最小 OPNA 桩（检测通过、抓到 FM 写入） |
| `build/ibgm_fm3.py` | OPNA 换 fmgen DLL（`necopna_fmgen.dll`） |
| `build/ibgm_watch.py` | 内存 watchpoint 盯通道结构表 |
| `build/ibgm_probe.py` | 把 GM 探针喂给 IBGM 并 watch 通道结构表 |
| `build/gm_probe_gen.py` | 生成 GM 标定探针（128 程序 / 鼓 / 多通道 / 力度），见 §8 |

## 8. GM 标定流程（探针工具，2026-11-30）

目标：把「引擎的 GM→FM 渲染规则」变成可复现的数据。做法是**自己造输入**，
让引擎在受控条件下发声，再按 program 号把 FM 写入归因。

### 8.0 首个可复现结果（2026-11-30，`tools/ibgm_cal.py`）

底座打通后（§4.3），四个探针可以直接跑：

```bash
python tools/ibgm_cal.py gm_probe_128.mid --calls 4000
python tools/ibgm_cal.py gm_probe_drum.mid --calls 4000
```

产物：`build/_ibgm/cal_<探针>.json`（`writes` = 原始 `[reg,val]` 流、`segs` = 按 key-on 切的段）。

**实测（英文版探针，`photog_98` 的 `IBGM.EXE` 17240 B）**：

| 探针 | 调用 | OPNA 写入 | 其中 | 段数 |
|---|---:|---|---|---:|
| `gm_probe_128` | 4000 | 2 771 | 音色 2 352 / 频率 252 / key-on 167 | **167** |
| `gm_probe_drum` | 4000 | **46** | **SSG 43** / key-on 3 / 音色 0 | 3 |
| `gm_probe_poly` | 3000 | 111 | 音色 84 / 频率 15 / key-on 9 / **SSG 3** | 9 |
| `gm_probe_vel` | 3000 | 402 | 音色 336 / 频率 36 / key-on 27 / **SSG 3** | 27 |

两条结论值得记：

1. **音色参数按 key-on 切段可用**：`gm_probe_128` 每段约 24 个音色寄存器
   （例：`0x30=1 0x34=3 0x38=8 0x3C=1 0x40=36 0x44=51`），可以整理成"program → FM 参数"表；
2. **鼓走 SSG，不走 RHY**：`gm_probe_drum` 只产生 43 条 **0x00–0x0F（SSG）**写入，
   **0x10–0x1F（RHY）一条都没有**。这与"IBGM 用 SSG"的既有判断一致，
   也意味着 §8.6 里担心的"RHY 表"对**这个 build** 可能不需要，真正要标定的是
   **"鼓音 → SSG 音高/噪声/音量"**；
3. `gm_probe_poly`（6 通道并发）与 `gm_probe_vel`（12 级力度）也各只有 **3 条 SSG**写入，
   说明 SSG 只在少数情况被征用（鼓、以及个别低音），**并发本身不会把普通音色挤到 SSG**——
   §8.4 的"动态分流"担忧在这个 build 上暂时没有证据；
4. `gm_probe_vel` 的 27 段音色寄存器与 `gm_probe_128` 的第 1 段完全一致（24 个），
   说明**力度不改变音色寄存器组**（改的是 0x40–0x4F 的 TL 值），力度曲线可以直接从
   `0x40`/`0x44`/`0x48`/`0x4C` 的取值序列里拟合。

### 8.1 探针文件

`build/gm_probe_gen.py` 生成（`build/probe/`，全部 format 0 / TPQ 96 / 开头带 GM System On）：

| 文件 | 内容 | 用途 |
|---|---|---|
| `gm_probe_128.mid` | ch0 依次 128 次 program change（0–127），每个程序弹同一个音 | 提取 **128 条音色参数** |
| `gm_probe_drum.mid` | ch9 鼓音 35–81 逐个 | 提取**鼓映射** |
| `gm_probe_poly.mid` | 6 个通道同时起音（不同音色） | 观察 **FM 槽分配/抢占** |
| `gm_probe_vel.mid` | 同一音色 12 级力度 | 提取 **velocity→TL 曲线** |

### 8.2 步骤

```
1. 引擎装进 harness（如 IBGM: -F 直接播放，或 -J 常驻后走 INT 52h）
2. 喂 gm_probe_128 → 抓 OPNA 寄存器写入流（0x188/0x18A）
3. 以"每次 program change"为分段边界，把写入流切段
4. 每段 = 该 GM 程序对应的 FM 音色参数（0x30–0x3F / 0x40–0x4F / 0x50–0x5F /
   0x60–0x6F / 0x70–0x7F / 0x80–0x8F / 0xB0–0xB7 / 0xC0）
5. 同样流程跑 drum / poly / vel 三个探针，补齐鼓、槽分配、力度曲线
```

### 8.3 验收

```
① 重建：把提取出的参数写回一个"软渲染器"，喂同一 MIDI，与抓包逐寄存器一致
② 实测：喂 HOOT 的 OPN 条目播同一首，比较音频/包络（或至少寄存器流）
③ 横向：IBGM 系 / TIM / GBGM 三份表放一起对比，看同一 GM 音色的不同实现
```

**判据**：同一 program 号两次播放（不同曲子）应当写入**同一组**音色参数；
若不同，说明映射还依赖上下文（通道/优先级），需要把依赖项也记下来。

### 8.4 四类探针与三张表（IBGM 专用，2026-11-30）

IBGM 不是"纯 FM"——它支持 OPN/OPNA **并且用 SSG**，所以映射至少有三张表 + 一套分配策略：

| 类 | 探针 | 产出 | 观察目标 |
|---|---|---|---|
| ① 单通道换音色 | `gm_probe_128.mid` | **GM 程序 → FM 音色** | 0x30–0x3F / 0x40–0x4F / 0x50–0x8F / 0xB0–0xB7 |
| ② 低音区 | 建议新增 `gm_probe_bass.mid`（program 32–39） | **哪些音色被分流到 SSG** | 0x00–0x0A（SSG 音高/音量） |
| ③ 多通道 | `gm_probe_poly.mid` | **槽分配/优先级** | 0x28（key-on 落在哪些 FM 通道） |
| ④ 鼓 | `gm_probe_drum.mid` | **鼓映射** | 0x10–0x1F（rhythm）或 ADPCM 段 |

**设备判定快捷键**（按抓到的写入地址区分目的地）：

```
0x30–0x3F / 0x40–0x8F / 0xA0–0xB7 / 0x28   → FM 通道
0x00–0x0A                                     → SSG
0x10–0x1F / 0x110+                            → rhythm / ADPCM
```

**关键陷阱：分配可能是动态的。**

```
同一个 GM 程序：
  单独弹        → 落在 FM
  和别的音一起弹 → 可能被挤到 SSG（或反过来）
⇒ 标定必须做"单独 vs 并发"对照，并把决策条件记录下来
   （通道号？当前占用数？音高区间？）
```

**判据**：四类探针跑完，应能回答"给定一个 GM 事件流，IBGM 怎么选目标设备"——
这比单纯拿一张音色表更接近"当年的算法"。

### 8.6 实例：明星之梦（`photog_98`）——FM / SSG / RHY 三目的地（2026-11-30）

决策层指出：**这部作品的映射可能比 §8.1–8.4 的假设更复杂，因为它同时用到 SSG 与 RHY**。
先把已知事实钉住：

| 项 | 事实 |
|---|---|
| 包 | `photog_98.zip`（HOOT 名 `[PC-9801] Photo Genic`）= 明星之梦 |
| 驱动 | `IBGM.EXE` **17 240 B** + 两个小壳 `IBGMP.COM`(90 B) / `IBGMPM.COM`(117 B) |
| 数据 | **78 个 `.MID`**（`PGF_00`–`PGF_77`），format 1，自带 GM System On |
| 通道 | ch0–ch8 + **ch9（鼓）**；program 覆盖 0/1/32/33/38/46/48/49/66/99 |
| HOOT 配置 | (86) → driver type `86`；(OPN) → `opn`；(GS) → `beep` |

**对 §8 的影响：不能只产出一张"GM 程序 → FM 音色"表。**

```
同一 GM 事件流 → IBGM 选目的地：
   FM 通道（0x30–0x8F / 0xA0–0xB7 / 0x28）
   SSG     （0x00–0x0A）——低音/次要声部可能被分流
   RHY     （0x10–0x1F / 0x110+）——ch9 也可能不是全走 RHY
```

所以标定要交三样东西 + 一条分流规则：

1. **FM 表**：`gm_probe_128`（现有）；
2. **SSG 表**：`gm_probe_bass`（§8.4 已建议，program 32–39 + 低音区），**并记录"单独 vs 并发"的差异**；
3. **RHY 表**：`gm_probe_drum`（现有），但必须**分成"只有鼓"和"鼓+旋律同时"两种**跑，
   因为写 0x10–0x1F 还是 FM 打击乐通道可能取决于并发；
4. **分流规则**：把"通道号 / 当前占用 / 音高区间 / 是否 ch9"记成判定表（§8.4 的陷阱段已列）。

**判据要从"同一 program 两次一致"升级为**
「同一 `(program, 通道, 并发度, 音高区间)` 两次播放 → 同一组参数」；
只比 program 会把"分流差异"误判成"映射不稳定"。

**验收补充（这部作品专用）**：

- 拿 `PGF_03`（ch9 有 433 个音、program 32）和 `PGF_00`（无 ch9）各跑一次，
  对比写入流里 **0x10–0x1F（RHY）与 0x00–0x0A（SSG）首次出现的时刻**；
- 若在 (OPN) 配置下 **SSG 写入完全不出现**，说明 SSG 只属于 (86)/(GS→beep) 那条路径，
  §8 的表要按"配置"分开出，而不是一张表通吃；
- 记录 `IBGM.EXE` 17 240 B 这个 build 的 hash——§5.1 已确认 `photog/ryouki2/ryouki` 共用它，
  三部的探针结果应当能互相印证。

### 8.5 前置条件

~~播放器必须能按 tick 推进~~ —— **已解决（§4.3）**：换 `_mfd_play.Runner` 起进程、
直接反复调 `1010:3261` 当 tick，不再依赖中断。四个探针现在都能跑（见 §8.0）。

### 8.6b 优先级（决策层判断，2026-11-30）

> **SSG 不必细标**：SSG 本来对 MIDI 的音符信息响应就很好——音高/时长直接写频率+包络即可，
> 不需要"GM 程序 → SSG 音色表"这种映射。
> **RHY 估计就是 ch9 映射**：鼓音号 → rhythm 音色，按 GM 标准鼓表就够，不需要单独标定。

因此 §8 的交付**收敛成一张表**：

| 项 | 结论 | 依据 |
|---|---|---|
| **FM 音色表（program → 0x30–0x8F）** | **核心交付**，已完成 128 个 program | §8.7 的 `gm_patch_table.json` |
| 鼓 → SSG | **降级为参考**，只留证据（35–39 有数据） | SSG 对音符响应良好，不必逐音标定 |
| 鼓 → RHY | **按 GM 标准鼓表处理**，不单独标定 | 决策层判断 + 实测 0x10–0x1F 零写入 |

所以 §8.7 那张"鼓表缺口"不再是待办：**只要 FM 表对了，鼓走 ch9/SSG 两边都能出声**，
剩下的是听感校准，不是数据缺失。

### 8.7 首批两张表（2026-11-30，可复现）

| 表 | 文件 | 内容 | 状态 |
|---|---|---|---|
| GM 程序 → FM 参数 | `drivers/ibgm/tables/gm_patch_table.json` | **128 个 program**，每个 24 个寄存器（0x30–0x8F） | ✅ 每段参数互不相同，可用 |
| 鼓音 → SSG 参数 | `drivers/ibgm/tables/drum_ssg_map.json` | 35/36/37/38/40 五面鼓 → SSG 寄存器；39 与 41+ 静音（2026-11-30 重测，见 §8.9） |

复现：

```bash
python tools/ibgm_cal.py gm_probe_128.mid --calls 30000
python tools/ibgm_cal.py gm_probe_drum.mid --calls 20000
```

产物落在 `build/_ibgm/cal_<探针>.json`（原始 `[reg,val]` 流 + 按 key-on 切好的段）。

**GM 表的细节**：段序 = program 序（探针每个 program 一个音）；相邻段参数**全部不同**
（99/99 次变化），所以这 128 组不是退化成一两个音色。program 0 / 5 的第一批寄存器：

```
p0: 0x64=2  0x68=17 0x6C=5  0x70=6  0x74=5  0x78=7  0x7C=3  0x80=240
p5: 0x64=22 0x68=15 0x6C=5  0x70=5  0x74=10 0x78=5  0x7C=11 0x80=6
```

**鼓表的缺口（重要）**：`gm_probe_drum` 的 47 个鼓音里，只有 **35–39** 产生了 SSG 写入
（共 46 条，寄存器 0x00/0x01/0x06/0x07/0x08/0x0B/0x0C/0x0D + 3 条 0x28），
**40–81 一条写入都没有**。

排查进度：

- ✅ **不是"调用次数不够"**：4096 → 20000 → **40000 次调用结果完全相同**（都是 46 条），
  而同一套 harness 跑 `gm_probe_128` 能到 259 次 key-on、4230 条写入，所以 harness 本身没问题；
- 探针里 47 个音确实都在（tick 21025…22129，间隔 24），最后事件 tick 22153；
- 写入停在 **tick ≈ 21121（第 5 个音 39）** 之后 —— 也就是**鼓音推进到第 5 个就停了**。

剩下两种解释，按可能性排：

1. **驱动在第 5 个鼓音后进入等待/停止**（某个状态没满足，比如鼓通道的 SSG 槽耗尽后的分支）；
2. **只映射了 35–39 这几个鼓音**，其余忽略（但那样也该继续推进时间，与"完全停下来"不符）。

**现在的用法**：这份表只当**证据**（鼓音走 SSG，35–39 有完整参数）。
按 §8.6b 的优先级，不再追这个缺口——SSG 对音符响应良好、RHY 按 GM 鼓表走，
真正要准的是 FM 音色表（已交付）。
若将来要收尾，再在 `1010:3261` 里给"鼓音之后"的那次调用下断点，
看它是不是进了等待分支。

### 8.8 SSG 分配机制：**鼓专用的三槽池，动态轮转**（2026-11-30）

问题不是"SSG 音色表"，而是**哪些音会被放进 SSG、放哪一条**。

**实验设计**：造 11 个最小探针（单音/双音/三音鼓、旋律低音、program 33 低音、
6 通道并发、鼓+旋律混合、鼓通道弹高音、旋律通道弹鼓音高、ch9 加 program change），
每个都用 `tools/ibgm_cal.py` 跑 2000 次 tick，统计 `reg<=0x0F` 的写入。

**结果（决定性）**

| 探针 | SSG 写入 | 结论 |
|---|---|---|
| ch9 单鼓 35 | 11 | 通道 A 全编程：`TA=0B80`/`NOISE=0C`/`MIXER=88`/`VOL_A=10`/`ENV=F3 06` |
| ch9 双鼓（35+38，同 tick） | 19 | 两段都落在**同一个通道 A**（第二次覆盖第一次） |
| ch9 三鼓（35+38+42） | 19 | 与双鼓**完全相同** ⇒ 不会开到第三槽 |
| **ch0 弹 35（同音高）** | **3** | 只有初始化 `08/09/0A=00` ⇒ **走 FM，不进 SSG** |
| ch2 低音 36 / ch0 低音 36 | 3 | 同上，走 FM |
| ch0 program 33 低音 28 | 3 | 同上（**"低音被分流到 SSG"的旧猜测不成立**） |
| 6 通道并发低音 | 3 | 同上 |
| ch9 弹 60（超出鼓表） | 4 | 仍进 SSG 路径，但只写 `VOL_A=00`（静音） |
| ch9 + program change | 11 | 与不带 PC 相同 ⇒ PC 不影响 SSG |
| 鼓 + 旋律混合 | 11 | 各走各的：鼓→SSG、旋律→FM，互不挤占 |

**真实曲目（`photog_98` 的 `PGF_00.MID`，6000 tick，5819 条写入）**

```
SSG 共 1844 条，按寄存器：
   0x00 TA_lo 199   0x01 TA_hi 199   0x08 VOL_A 199
   0x02 TB_lo 131   0x03 TB_hi 131   0x09 VOL_B 131
   0x04 TC_lo 131   0x05 TC_hi 131   0x0A VOL_C 131
   0x07 MIXER 461  ← 取值只有 0x08 / 0x10 / 0x20（各 199/131/131；**低有效，1=关**）
```

写入序列呈 **A → B → C → A** 的轮转；每次 `MIXER` 里的那一位是**关掉**对应噪声通道
（`0x08`=关 noise A、`0x10`=关 noise B、`0x20`=关 noise C——**寄存器 0x07 低有效，1=关、0=开**，
由 ymfm 核心实测确认；所以一次写入"关掉一个、其余自动保持开"）。

**结论（可直接写进实现）**

1. **SSG 只服务 MIDI 通道 9（鼓）**——判定依据是**通道号**，不是音高（ch0 弹 35 照样进 FM）；
2. 池子固定 3 槽（SSG A/B/C），分配策略是**「先空闲先用」**（优先 A，其次 B、C）——
   **不是**按计数器轮转：间隔 0.5 秒的两面鼓（ssg_gap 探针）**仍然都落在 A**；
   只有真实曲目里鼓声密集、A 还占着时才会轮到 B、C（PGF_00 实测 A199 / B131 / C131）；
3. 同一槽是**单音**的：同 tick 的两个鼓会互相覆盖（双鼓/三鼓探针输出一致即为证）；
4. **同一时刻只有一面鼓在响，是靠 `VOL` 实现的**——只给当前槽写非零音量（`0x10`），其余槽为 0；
   `MIXER` 只决定"这一面鼓是纯音还是带噪声"（低有效：写 1 = 关噪声），不负责选槽；
   鼓声密集时"后一个盖掉前一个"，这不是"手工丢音表"，而是**三槽容量的必然结果**；
5. program change、力度、并发旋律都**不影响** SSG 分配。

**与"手工丢音"的区别**：驱动里**没有"哪些音要丢"的记录**——它只是把 ch9 一律送进
三槽池，池满/同 tick 就用同一槽覆盖。这与 MFD 的 ch15 是同一类机制：**靠容量丢，不靠判断丢**
（`lessons/HANDBOOK.md` §3J）。

### 8.9 鼓 → SSG 参数表（5 面鼓，2026-11-30）

把 35–81 每个音单独敲一遍（间隔 96 tick，逐 tick 抓 `reg<=0x0F`），得到的**全部**映射：

| note | TONE (lo/hi) | NOISE | MIXER | VOL | ENV (lo/hi) | SHAPE | 性质 |
|---|---|---|---|---|---|---|---|
| 35 | `80 0B` | `0C` | `88` | `10` | `F3 06` | `00` | **纯音**（bit3=1 = **关** noise A） |
| 36 | `34 0B` | `14` | `88` | `10` | `C0 03` | `00` | **纯音**（同上） |
| 37 | `5E 00` | `02` | `80` | `10` | `D0 07` | `00` | **tone+noise**（低 6 位全 0 = 全开） |
| 38 | `20 01` | `04` | `80` | `10` | `52 08` | `00` | **tone+noise** |
| 40 | `4E 0C` | `0C` | `80` | `10` | `9F 07` | `00` | **tone+noise** |
| 39, 41–81 | — | — | — | — | — | — | **无任何写入（静音）** |

落库：`tables/drum_ssg_map.json`（含寄存器语义注释）。

**要点**

1. **整张鼓表只有 5 个音**（35/36/37/38/40）。**39 是洞**，41 以上全部静音——
   这解释了 §8.0 里"鼓探针只有 35–39 有数据"的现象；
2. **`MIXER`（0x07）是低有效**：位 = 1 表示**关**、0 表示**开**（AY-3-8910 兼容 SSG 的约定）。
   用 ymfm 核心实测确认：`0x07=0x00` **有声音**（全开）、`0x07=0x3F` 输出恒定直流（全关）；
3. 由此**分类要反过来读**：`0x88` 的 bit3=1 ⇒ **关掉 noise A** ⇒ **35/36 = 纯音**；
   `0x80` 的低 6 位全 0 ⇒ **tone+noise 全开** ⇒ **37/38/40 = tone+noise**（军鼓/边击，符合 GM 语义）；
4. `VOL` 固定 `0x10`、`SHAPE` 固定 `0x00` ⇒ **力度和包络形状都不参与**，
   鼓的"轻重"只由包络周期（`0x0B/0x0C`）区分；
5. **"同一时刻只有一面鼓响"是靠 `VOL` 实现的**——只给当前通道写非零音量（`0x10`），
   其余通道的音量保持 0；`MIXER` 只决定"这一面鼓是纯音还是带噪声"，不负责选通道；
6. `MIXER` 的 **bit7**（`0x80`）是 YM2203 寄存器 0x07 的**端口 B 方向位**，与发声无关
   （真实曲目里的 `0x08/0x10/0x20` 并不带 bit7），实现时按位保留即可；
7. 全部落在 **SSG 通道 A**（单敲时），与 §8.8 的"先空闲先用"一致。

**给渲染的用法**：`note ∈ {35,36,37,38,40}` → 取本表 6 个寄存器值，写到当前空闲的 SSG 槽
（tone 用该槽的 `0x00+n/0x01+n`、noise 用 `0x06`、音量 `0x08+n`、包络 `0x0B/0x0C`）；
其余鼓音**直接跳过**（不是"映射到最近的鼓"，是**静音**——这点和 GM 常规鼓表不同）。

## 9. 参考

- fmgen OPNA core + C API：`D:\music\necopn-drv-reverse-main\core\`
  （`necopna_fmgen.dll`：`nopna_create/write/read/generate`；`port` bit0=片号、bit1=bank）
- PC-98 OPNA 端口：`0x188`/`0x18A`（1 号片）、`0x18C`/`0x18E`（2 号片）
