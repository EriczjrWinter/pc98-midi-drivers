# -*- coding: utf-8 -*-
"""对比「真驱动抓包」与「复刻实现」的寄存器写流。

用法：
    python tools/ibgm_verify.py <song.mid> [--ticks N] [--show 12]
流程：
    1. 用 tools/ibgm_regcap.py 跑真驱动（-J + INT08 + INT14），得到 (t,port,reg,val) 序列
    2. 用 drivers/ibgm/ibgm.py 跑复刻实现，得到同格式序列
    3. 逐条对比：先比 (port,reg,val) 顺序，再比时间戳（按 tick 量化）
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'drivers' / 'ibgm'))

import ibgm_regcap as regcap                          # noqa: E402
import ibgm as impl                                  # noqa: E402


def cap_stream(song, max_ticks=40000, pack='photog_98', verbose=True, preamble_out=None):
    d = regcap.capture(song, max_ticks=max_ticks, pack=pack, out=None, verbose=verbose,
                       save_preamble=bool(preamble_out), preamble_out=preamble_out)
    pre = [[0.0, p, r, v] for _t, p, r, v in d['preamble']]
    return pre + d['writes'], d['ticks'], d['division'], d['end']


def impl_stream(song, max_seconds=600.0, max_loops=1, tables=None, preamble=None):
    t = None
    if tables:
        import json
        t = json.loads(Path(tables).read_text(encoding='utf-8'))
    pre = None
    if preamble:
        import json
        pre = json.loads(Path(preamble).read_text(encoding='utf-8'))['preamble']
    p = impl.IbgmPlayer(tables=t, preamble=pre, fix_fm2=False, fix_rhy_oob=False,
                      fix_ssg_a=False, fix_volume=False,
                      fix_noteoff=False,
                      remap_channels=False, fix_drum_map=False,
                      gm_extras=False, fix_retrigger=False)  # 对拍=照抄驱动
    out = p.render(song, max_seconds=max_seconds, max_loops=max_loops)
    return [[t_, port, reg, val] for t_, port, reg, val in out]


def cmp_streams(a, b, show=10, quant=1e-4):
    n = min(len(a), len(b))
    first = None
    for i in range(n):
        if (a[i][1], a[i][2], a[i][3]) != (b[i][1], b[i][2], b[i][3]):
            first = i
            break
    if first is None:
        # 公共前缀完全一致：比较时间戳 + 报告长度差
        bad = [(i, a[i][0], b[i][0]) for i in range(n) if abs(a[i][0] - b[i][0]) > quant]
        tail = []
        if len(a) > len(b):
            tail = ['  drv[%d] p%d %02X=%02X @%.4f' % (i, a[i][1], a[i][2], a[i][3], a[i][0])
                    for i in range(len(b), min(len(a), len(b) + show))]
        return True, len(a), len(b), (bad[:show], tail)
    lo = max(0, first - 4)
    ctx = []
    for i in range(lo, min(n, first + show)):
        ctx.append('  [%d] drv p%d %02X=%02X @%.4f | impl p%d %02X=%02X @%.4f%s'
                   % (i, a[i][1], a[i][2], a[i][3], a[i][0],
                      b[i][1], b[i][2], b[i][3], b[i][0],
                      '   <<<' if i == first else ''))
    return False, len(a), len(b), ctx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('song')
    ap.add_argument('--ticks', type=int, default=40000)
    ap.add_argument('--show', type=int, default=10)
    ap.add_argument('--pack', default='photog_98', help='用哪个包的 IBGM.EXE 跑真驱动')
    ap.add_argument('--tables', default=None, help='复刻实现用的数据表 JSON（换 build 时给）')
    ap.add_argument('--preamble', default=None, help='复刻实现用的前导 JSON（换 build 时给）')
    args = ap.parse_args()
    song = Path(args.song).read_bytes()

    print('== 真驱动抓包（%s）==' % args.pack)
    drv, ticks, div, end = cap_stream(song, max_ticks=args.ticks, pack=args.pack)
    print('== 复刻实现 ==')
    our = impl_stream(song, max_seconds=10_000.0, max_loops=1,
                      tables=args.tables, preamble=args.preamble)
    ok, na, nb, detail = cmp_streams(drv, our, show=args.show)
    print()
    print('驱动 %d 条 / 实现 %d 条 / 驱动 tick %d（%s）' % (na, nb, ticks, end))
    if ok:
        bad, tail = detail
        print('OK: 公共前缀 %d 条完全一致（寄存器/值/顺序）' % min(na, nb))
        if bad:
            print('   时间戳偏差超阈值 %d 处，样例:' % len(bad), bad[:5])
        else:
            print('   时间戳逐条一致（阈值 1e-4 秒）')
        if tail:
            print('   驱动多出的尾部（循环回跳后的第一拍，复刻实现在循环点停止）:')
            print('\n'.join(tail))
    else:
        print('MISMATCH: 见下')
        print('\n'.join(detail))


if __name__ == '__main__':
    main()
