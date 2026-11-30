# MDRV98 / DOFMDX98（D.O. / ZyX 的 MIDI 驱动族）

PC-98 私有 MIDI 驱动里复用度第二高的一族（79 部作品）。**同一个名字下有五套装载形态**，
数据格式也有三种，混在一起会错——按壳分路线认。

| 路线 | 壳 / 驱动 | 数据 | 覆盖 | 文档 |
|---|---|---|---|---|
| A 独立驱动 | `DOFMD_98.BIN`(206) + `MDRV98` | `.FMD`（`68V2`） | 6 包 / **117 首** | [docs/MDRV98.md](docs/MDRV98.md) |
| B 装载器 | `DOFMDX98.COM`(774) + 游戏 EXE | `.GS` / `.BM2`（`68V2`） | 11 包 / **766 个文件** | 同上「B 路线」 |
| C 常驻 + 小壳 | `BGMDRV.COM` + `BGMDRV98.COM` | `.MUS` / `.MDT` | **64 文件 / 50 首** | 同上「C 路线」 |
| D FM | `MV21/22` 等 | 老 MDRV2 | ⛔ 纯 FM，PASS | 同上「D 路线」 |
| 第四种壳 | `DOFMDC98.COM`(404) + 宿主 `IDA2.COM` | `68V2`（无扩展名） | **21 曲 × GS/LA = 42 文件** | 同上「第四个壳」 |

## 曲尾判据（2026-11-28）

| 路线 | 判据 | 备注 |
|---|---|---|
| A / C | 与参考件对齐的 7 分钟截断（历史口径） | `.MDT` 那批是静态转录 |
| B（`sayonara_21`） | **loop(A+P) / idle**（note 级自相似，命中率 ≥ 0.9） | 10 首：9 loop + 1 idle，54–194 s |
| 第四壳（`trigger2`） | **7min-fallback / unverified**（`cap=85570 tick=420 s`） | 循环判不出来：第 2–3 圈命中率就掉到 0.5，且无 idle |

判据写在每首的 `.json` 里（`cut` / `kind` / `source` / `unverified`），
成品汇总在 `build/hootcap/longtail/{sayonara_21,trigger2}/`。

## 关键点（都是踩出来的）

1. **`68V2` 是容器头**，不是扩展名——`sayonara_21` 的曲子叫 `.MMD`，内容却是 68V2；
2. **C 壳（`DOFMDC98`）的曲子从 stdin 读**（handle 0），句柄 5 读失败才会跳过 `AX=0201`
   ——喂错入口会把 INT D3 重挂成垃圾；
3. **Unicorn 16 位不按 IVT 派发 `INT`**：拦截 `CD xx` 时必须自己 push FLAGS/CS/IP，
   否则壳里的 `int 0xd3` 被吞掉，驱动装载根本不会执行；
4. **C 壳没有轨表**，循环只能 note 级自相似估计，估不出就退回 7 分钟兜底。

## 目录

```
docs/MDRV98.md      格式、装载模型、五套壳、切点口径、抓包导出
src/mdrvcap/        A 路线抓包器（model/capture/smf/export/batch/loop/calib）
src/mdt/            `.MDT` 静态转录器
```

## 状态

ARM: A 117 首 / B 766 文件 / C 50 首 / `.MDT` 507 首 / 第四壳 42 文件。
长尾 A 桶里属于本族的两部（`sayonara_21`、`trigger2`）已交付，
`trigger2` 标 unverified（循环判据缺失）。
