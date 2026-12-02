# -*- coding: utf-8 -*-
"""GBGM 复刻 vs 真驱动：逐条比对寄存器流。

    python tools/gbgm_verify.py <song.mid> [--ticks 3000] [--show 10]
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'drivers' / 'gbgm'))

import gbgm_regcap as regcap                        # noqa: E402
import gbgm as impl                                 # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('song')
    ap.add_argument('--ticks', type=int, default=3000)
    ap.add_argument('--show', type=int, default=8)
    args = ap.parse_args()

    data = Path(args.song).read_bytes()
    print('== 真驱动 ==')
    cap = regcap.capture(data, max_ticks=args.ticks, verbose=True)
    drv = [(cap['writes'][i], cap['writes'][i + 1], cap['writes'][i + 2])
           for i in range(0, len(cap['writes']), 3)]
    # 驱动的前导是在"播放"调用里写的，抓包时单独记了；按顺序补回去
    drv = [(0, r, v) for r, v in cap['preamble']] + drv
    print('== 复刻实现 ==')
    p = impl.GbgmPlayer(remap_channels=False, fix_drum_map=False, gm_extras=False,
                     fix_retrigger=False)   # 对拍=照抄驱动
    our = [(t, reg, val) for t, _port, reg, val in p.render(data, max_ticks=args.ticks)]

    n = min(len(drv), len(our))
    first = None
    for i in range(n):
        if (drv[i][1], drv[i][2]) != (our[i][1], our[i][2]):
            first = i
            break
    if first is None:
        bad = [i for i in range(n) if drv[i][0] != our[i][0]]
        print('\nOK: 公共前缀 %d 条完全一致（寄存器/值/顺序）' % n)
        print('   时间戳（tick）不一致 %d 处' % len(bad))
        if len(drv) != len(our):
            print('   条数：驱动 %d / 实现 %d' % (len(drv), len(our)))
        return
    print('\nMISMATCH @%d（驱动 %d 条 / 实现 %d 条）' % (first, len(drv), len(our)))
    for i in range(max(0, first - 4), min(n, first + args.show)):
        mark = '   <<<' if i == first else ''
        print('  [%5d] drv t%-5d %02X=%02X | impl t%-5d %02X=%02X%s'
              % (i, drv[i][0], drv[i][1], drv[i][2], our[i][0], our[i][1], our[i][2], mark))
    # 前几处不一致的类型统计
    from collections import Counter
    c = Counter()
    for i in range(first, min(n, first + 200)):
        c['%02X->%02X' % (drv[i][1], drv[i][2])] += 1
    print('   前 200 条里驱动写的寄存器:', dict(list(c.items())[:12]))


if __name__ == '__main__':
    main()
