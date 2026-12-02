# `necopna_fmgen.dll` —— 双 YM2608（OPNA）渲染核心

IBGM 的"寄存器流 → 音频"这一步用这个 DLL。它是**为本项目的流水线编译的封装**：
一个 handle 里装两颗 `FM::OPNA` 实例，对应 PC-98 的**双虚拟实例 3+3** 布局。

| 文件 | 说明 |
|---|---|
| `necopna_fmgen.dll` | Windows x64 二进制（约 492 KB） |
| `necopna.h` | C ABI 声明 + 端口/混音语义的完整说明 |
| `necopna_fmgen.cpp` | 封装实现（`nopna_create` / `write` / `read` / `generate` / `set_rhythm_rom`） |
| `LICENSE-fmgen.txt` | 上游 fmgen 的许可原文（**必须随带，勿改**） |

## 端口模型

```
nopna_create(clock_hz)              → handle（内含两颗 OPNA）
nopna_write(h, port, addr, data)    port bit0 = 芯片(0/1)，bit1 = 扩展寄存器组(0x100+)
nopna_generate(h, buf, nframes)     → int16 立体声交织；两颗芯片混进同一条流
nopna_set_rhythm_rom(h, dir, len)   → 载入 2608_bd.wav 等 7 个采样（不给则鼓静音）
```

IBGM 只用 `port` 0/1（chip0 = `0x188/0x18A`、chip1 = `0x18C/0x18E`），而且只碰每颗的 CH0-2。
详见 [`../docs/IBGM-CODE.md`](../docs/IBGM-CODE.md) §0.1。

## 来源与许可

* **上游**：fmgen（FM Sound Generator）by **cisc**, 1998/2003 —— 经 **NP21/W** 的移植版本
  （同为 PC-98 模拟器谱系）。许可条款见 `LICENSE-fmgen.txt`：允许修改/嵌入/再分发，
  要求**署名、免费分发、注明改动、随带许可原文**；**商用需作者同意**。
* **本封装**：为 PC-98 FM MIDI 驱动的复刻流水线编写（先服务于 NECOPN 的复现，
  后用于 IBGM）。**改动内容**：把 fmgen 的 `FM::OPNA` 包成纯 C ABI；一个 handle 持两实例；
  按端口位选芯片/寄存器组；立体声混音按 ymfm vgmrender 的 YM2608 公式求和；可选载入 RHY 采样。
* **鼓采样不随仓库分发**：`2608_bd.wav` / `sd` / `top` / `hh` / `tom` / `rim` / `rym`
  是 YM2608 节奏 ROM 的 PCM 化数据（版权 Yamaha/NEC），请自备，
  用 `--rhy-dir` 或 `IBGM_RHYTHM_DIR` 指过去。缺了只影响鼓，其它照常。

## 重新编译

需要 fmgen 源码（`fmgen/*.cpp`，上游提供）与 MSVC 或 MinGW：

```
cl /LD /O2 /EHsc necopna_fmgen.cpp fmgen\fmgen_*.cpp /Fe:necopna_fmgen.dll
```

`nopna_sample_rate()` 返回 `clock/8`（fmgen `OPNA::SetRate` 的默认档）。
