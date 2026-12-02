# -*- coding: utf-8 -*-
"""用 IBGM 驱动**本身**渲染 WAV（驱动怎么弹就怎么渲染）。

2026-12-01 重写：时序不再是"固定 Hz 猜一个"，而是按反汇编结论
（`drivers/ibgm/docs/IBGM-CODE.md` §4，模式 A）算出来的：

    1 次 INT 08 = 1 个 MIDI tick
    tick 时长 = 8253 分频 / 1_996_800 秒
    分频 = (tempo24 // (0x20 × division)) × 0x41      ← 驱动 0x36F3-0x3714
    另外按 60.1 Hz 插 INT 14（FM Timer A），驱动用它做颤音/SSG 衰减

也就是说：曲子的时间轴 = SMF 的 tick 轴 × 驱动自己的（略慢 1.7% 的）分频换算，
与 HOOT 实机同一套时钟，不需要"猜频率"。

流程：
    tools/ibgm_regcap.py 抓 (t, port, reg, val) 流
    → tools/_opna_render.py 喂 fmgen（双 YM2608 + RHY 采样）→ WAV

用法：
    python tools/ibgm_render.py <song.mid> [out.wav] [最大 tick]
    python tools/ibgm_render.py --impl <song.mid> [out.wav]     # 用复刻实现渲染
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'drivers' / 'msdrv' / 'src'))
sys.path.insert(0, str(ROOT / 'drivers' / 'ibgm'))

import ibgm_regcap as regcap                        # noqa: E402
from _opna_render import render as render_events     # noqa: E402


def main():
    ap = argparse.ArgumentParser(
        description='用 IBGM 驱动（或复刻实现）把 SMF 渲染成 WAV')
    ap.add_argument('song')
    ap.add_argument('out', nargs='?', default=None)
    ap.add_argument('max_ticks', nargs='?', type=int, default=40000)
    ap.add_argument('--impl', action='store_true', help='用 drivers/ibgm/ibgm.py 复刻实现渲染')
    ap.add_argument('--pack', default='photog_98')
    ap.add_argument('--rhy-dir', default=None,
                    help='RHY 鼓采样目录（默认 build/_render，也可设 IBGM_RHYTHM_DIR）')
    ap.add_argument('--opna-core', default=None,
                    help='necopna_fmgen.dll 所在目录（也可设 IBGM_OPNA_CORE）')
    ap.add_argument('--clock', type=int, default=None)
    ap.add_argument('--rate', type=int, default=None)
    args = ap.parse_args()

    src = Path(args.song)
    out = Path(args.out) if args.out else src.with_name(src.stem + ' [IBGM].wav')

    if args.impl:
        import ibgm as impl
        p = impl.IbgmPlayer()
        events = p.render(src.read_bytes(), max_seconds=3600.0, max_loops=1)
        n_ticks = '复刻实现'
    else:
        cap = regcap.capture(src.read_bytes(), max_ticks=args.max_ticks,
                             pack=args.pack, out=None, verbose=True)
        events = [tuple(x) for x in cap['preamble']] + [tuple(x) for x in cap['writes']]
        n_ticks = '%d tick' % cap['ticks']

    print('曲: %s  %s  寄存器写 %d 条  时长 %.2f 秒'
          % (src.name, n_ticks, len(events), events[-1][0] if events else 0))
    kw = {}
    if args.rhy_dir:
        kw['rhythm_dir'] = args.rhy_dir
    if args.opna_core:
        kw['core_dir'] = args.opna_core
    if args.clock:
        kw['clock'] = args.clock
    if args.rate:
        kw['rate'] = args.rate
    path, r = render_events(events, out, **kw)
    print('→ %s  %.1f 秒  %d Hz  RHY 采样: %s'
          % (path, len(r.pcm) / 4 / r.rate, r.rate,
             '已载入' if r.rhythm_loaded else '未载入 → 鼓静音'))


if __name__ == '__main__':
    main()
