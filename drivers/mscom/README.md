# MS.COM（LEAF 的 MIDI 驱动）

LEAF 的 PC-98 MIDI 驱动，`ms_98.com`（400 B）是前端壳，真正的驱动在 `MS.COM`（6531 B）里。
用仿真跑通，**61 首**已交付（`雀鬼` / `Filsnown`；`雫` / `痕` 那两部的 51 首走 MMDR）。

| | |
|---|---|
| 覆盖 | 4 部 / **61 首**（外置交付在 `D:\music\MSCOM_TEST`） |
| 手法 | 运行驱动（`src/mscom_emu.py`） |
| 数据 | `.M`（记录流） |
| 文档 | [`docs/MSCOM.md`](docs/MSCOM.md) |

## 目录

```
src/mscom_emu.py   仿真器（装载壳 + 驱动、跑中断、抓 0xE0D0）
src/probe_api.py   API 探测
src/ms_98.com      前端壳（400 B，原样）
docs/MSCOM.md      格式、安装流程、坑
```

## 要点

- 壳 `ms_98.com` 只做「收缩内存 + 装载 + 挂中断」，和 MFD/DOFMD 那几个壳是同一套路；
- 驱动的 MIDI 出口同样是 `0xE0D0` / `0xE0D2`；
- 曲尾按「驱动自己停」判，没有固定 tick 截断。
