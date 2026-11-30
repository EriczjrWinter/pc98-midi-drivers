# 驱动 backlog（长尾 triage 第 0 步产出，2026-11-28）

> 数据源：`build/longtail_table.csv`（298 部 HOOT MIDI 作品，来自 `build/triage.json` + `build/driver_clusters.json` + `build/rename_map.json`）。
> 这张表是**第 0 步**的产物：只做分类，不判断对错；桶的定义见 `docs/LONGTAIL-TRIAGE.md`。

## 总览

| 桶 | 含义 | 数量 |
|---|---|---|
| A | 已知家族、有导出器（可直接跑） | 129 |
| B | 已知家族、缺导出器（ARTD1 等） | 14 |
| C | FM-only（政策 PASS） | 37 |
| D | 只找到壳/桩 | 7 |
| E | 未知驱动 | 111 |

A 桶按家族：MMD 43、FMD 26、MDRV98 22、FMP 19、MSDRV4 11、MFD 6、MS 2

## B 桶：名字已知、还没解

| 驱动 | 作品 | 样本 |
|---|---|---|
| `ARTDI_98.COM` | 13 | `a1_rep_98`、`a3mv_98`、`a4_98`、`eikan3_98` |
| `A3HD_98.COM` | 1 | `a3hd_98` |

## E 桶：未知驱动（按作品数排序）

| 驱动 | 作品 | 大小 | 样本 |
|---|---|---|---|
| `(未找到驱动)` | 30 | 0 | `amiyo`、`cryswepr_21`、`dotmh_21`、`gaogao3` |
| `MINT.COM` | 9 | 19126 | `akumu_98`、`myuu_98`、`nooch3_98`、`ohkitune_98` |
| `NARU.COM` | 6 | 5698 | `apdoll2_98`、`pdoll2_98`、`pdoll2d_98`、`pdoll2p_98` |
| `MDDRV.COM` | 4 | 5703 | `38mank98`、`charm2_98`、`koukan_n_98`、`vastness_98` |
| `MUSDRV.COM` | 4 | 16913 | `cyberi_98`、`magicalp_98`、`swetdays_98`、`watashi_98` |
| `SYNUP_98.COM` | 3 | 917 | `belsavn2_98`、`ginei4_98`、`hypersec_98` |
| `MIDRV_LT.COM` | 3 | 17528 | `c_doll_98`、`seraphit_98`、`seraphita_98` |
| `HMM.COM` | 3 | 6939 | `dragoon_98`、`saintd_98`、`yuugiri_98` |
| `NC.COM` | 2 | 6521 | `3x3eyes_98`、`diadrum_98` |
| `MIDRV.COM` | 2 | 15925 | `adndcok_98`、`adnddkok_98` |
| `D98M.SYS` | 2 | 34524 | `avalon_98`、`knight2_98` |
| `MIDE.DRV` | 2 | 1696 | `gigaten_98`、`pod_98` |
| `G3M.COM` | 2 | 736 | `ginei3_98`、`ginei3sp_98` |
| `G_GAMEB.EXE` | 2 | 103984 | `present_98`、`strush_98` |
| `NATTEL.COM` | 2 | 8623 | `r_san_98`、`r_sanpb_98` |
| `MIDIDRV.EXE` | 1 | 4895 | `7colors_98` |
| `PLAY.COM` | 1 | 9432 | `amrq_98` |
| `SYNPLAY.EXE` | 1 | 8338 | `belsavn1_98` |
| `FMIDIDRV.EXE` | 1 | 3579 | `bonnou2_98` |
| `BUNKA_98.COM` | 1 | 510 | `bunka_98` |
| `CMODE_98.COM` | 1 | 510 | `cherrym_98` |
| `ARC_DRV.EXE` | 1 | 37248 | `crw2_98` |
| `AD.EXE` | 1 | 47788 | `file0_98` |
| `F_FLASHB.EXE` | 1 | 104064 | `fp1_98` |
| `SYNUPS2.COM` | 1 | 15661 | `ginei4ex_98` |
| `IP2DRV.EXE` | 1 | 133036 | `idol_p2_98` |
| `IRIUM_98.COM` | 1 | 940 | `irium_98` |
| `GAMDMT.COM` | 1 | 3605 | `jt2_98` |
| `UD_98.COM` | 1 | 400 | `khorosho_98` |
| `MIDIDRV.COM` | 1 | 12044 | `lesson_98` |
| `LIENA_98.COM` | 1 | 518 | `liena_98` |
| `MJSND.COM` | 1 | 22770 | `majoriko_98` |
| `MIDIB.COM` | 1 | 5835 | `michiyo98` |
| `MIRAG_98.COM` | 1 | 739 | `mirage_98` |
| `MIRRO_98.COM` | 1 | 566 | `mirror_98` |
| `IKDRV.EXE` | 1 | 13759 | `p_danger_98` |
| `PARA_98.COM` | 1 | 467 | `para_98` |
| `PLERI_98.COM` | 1 | 940 | `pleria_98` |
| `PRES2_98.COM` | 1 | 940 | `present2_98` |
| `AMD_MI.COM` | 1 | 31562 | `psyuki98` |
| `RED_98.COM` | 1 | 554 | `red_98` |
| `SC2_98.COM` | 1 | 448 | `sc2_98` |
| `MIDI.COM` | 1 | 17469 | `sdz_98` |
| `MMIZ3.COM` | 1 | 8418 | `solfleet_98` |
| `SWEET_98.COM` | 1 | 447 | `sweet_e_98` |
| `MMIZ3_98.COM` | 1 | 448 | `tekkaman_98` |
| `TIM.EXE` | 1 | 234754 | `tim_98` |
| `TSTAR_98.COM` | 1 | 696 | `tstar_98` |
| `END.EXE` | 1 | 33934 | `u6_98` |
| `URBAN_98.COM` | 1 | 956 | `urban_98` |

### 未找到驱动的 30 部

大概率是 **archive 改名未解析**（92 个对不上）或非 PC-98 平台。样本：

`amiyo`、`cryswepr_21`、`dotmh_21`、`gaogao3`、`gaogao4`、`gbakuten_21`、`gpc2_98`、`gpcircus_98`、`gundso_98`、`h_kioku2_21`、`haoujan_98`、`hinademo_98`
