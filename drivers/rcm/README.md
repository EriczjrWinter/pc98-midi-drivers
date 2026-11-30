# RCM / CM-64（Roland Recomposer）

CM-64 系作品的 MIDI 数据是 **Roland RCP** 格式——**公开文档化**的格式，不需要拆驱动。

| 项 | 内容 |
|---|---|
| 作品 | **已扫全库，7 部有 RCP 曲目**：`ic_98`(38) `psyuki98`(35) `xak3_98`(27) `crw2_98`(21，扩展名是 `.MID`) `c_doll_98`(10) `seraphit_98`(10) `idol_p2_98`(2，`.dat`)；`tools/rcm_scan.py` 可复跑 |
| 签名 | `RCM-PC98V2.0(C)COME ON MUSIC`（v2）；`M1/MC`（v1）；`COME ON MUSIC RECOMPOSER RCP3.0`（v3） |
| 数据 | 18 条轨，四字节事件；`F9/F8` 循环、`FC/FD` 压缩跳转、`FE` 停轨 |
| 音源 | CM-64（`.CM6`）/ GS（`.GSD`）初始化包 |
| 时基 | 48 ticks per quarter（又一次 48） |
| 变体 | **只导实际存在的音源**：`ic_98` MT-32 / `xak3_98` CM-64 + GS / `psyuki98` GM / 其余 GS；8 个目录 **168 个 MIDI**（判定见 docs §4E） |
| 命名 | 成品按 **HOOT 的曲名**命名（117 / 140 首；`crw2_98`、`idol_p2_98` 因 HOOT 无曲名保留原名），映射见各包 `_meta/_rename_map.json` |
| 现状 | **已收档**（2026-11-30）：`tools/rcm2smf.py`，7 包 **140 首 / 229 292 音符 / 202.7 分钟** → `build/hootcap/rcm/<包>/`（`.mid` + `_meta/*.json`）；判据 = F9/F8 无限环（f8-loop）/ FC 调用表绕回（fcfd-cycle）/ 有限曲（source-end），runaway 0；GSD 已嵌入、CM6 留档；**HOOT 实测对照通过**，重跑产物与交付字节一致（幂等） |

详细格式、事件码表、实施步骤见 **[docs/RCM.md](docs/RCM.md)**。

> 顺带：**风雅的 MMD/GMD 就是这个格式的变体**（整文件 XOR 0xA5 + 6 字节头），
> 所以 RCP 解析器和风雅静态音序器的循环语义同源。
