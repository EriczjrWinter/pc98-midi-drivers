fmgen のライセンス（`LICENSE-fmgen.txt`）の要点 —— 为了不必读 Shift-JIS 原文
=========================================================================

原文是 fmgen（Copyright (C) by cisc 1998, 2003）的 `readme.txt`，随仓库原样附在
`LICENSE-fmgen.txt`（SJIS 编码，勿转码、勿修改）。本文件只是中文摘要，**不替代原文**。

## 允许

作者明确允许对源码进行**修改、嵌入、再分发、利用**，只要满足以下四条：

1. **明记出处**（名称与著作权）——本项目在 `README.md` 与仓库根 README 里署名 cisc / fmgen；
2. 分发时**作为自由软件**（不得收费分发本软件本体）；
3. 分发**修改过的源码**时，须**注明修改内容**；
4. 分发**源码**时，须**原样附带**这份许可文本（即 `LICENSE-fmgen.txt`）。

另外：再分发时"联系作者会更高兴"（非强制）；**把它的一部分或全部嵌入商用软件
（shareware / freeware 均算）之前，必须先取得作者同意**。

## 本仓库的改动声明（对应第 3 条）

`necopna_fmgen.cpp` / `necopna.h` 是相对 fmgen 的**新增封装层**，不是对 fmgen 内部的修改：

* 把 `FM::OPNA` 包成纯 C ABI（`nopna_create/write/read/generate/set_rhythm_rom/destroy`）；
* 一个 handle 持有**两个** `FM::OPNA` 实例，`port` 的 bit0 选芯片、bit1 选扩展寄存器组；
* 立体声混音按 ymfm vgmrender 对 YM2608 的求和方式（FM 左右 + SSG 单声道）；
* 增加从目录载入 7 个 `2608_*.wav` 节奏采样的入口。

## 上游来源

fmgen 本体取自 **NP21/W**（PC-98 模拟器）所用的移植版本；本仓库不包含 fmgen 的源码，
只包含编译产物与本封装层。**鼓采样（`2608_*.wav`）不随仓库分发**（版权 Yamaha/NEC）。
