# -*- coding: utf-8 -*-
"""批量对比：真驱动抓包 vs 复刻实现，多首曲子。

用法：
    python tools/ibgm_verify_all.py [--limit N] [--glob PGM_*.MID]
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'drivers' / 'ibgm'))

import ibgm_verify as V                                # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--glob', default='*.MID')
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--max-ticks', type=int, default=20000)
    ap.add_argument('--dir', default=r'D:\gf\pc98-midi-drivers\dump\sunsoft\photog_98')
    args = ap.parse_args()

    songs = sorted(Path(args.dir).glob(args.glob))
    if args.limit:
        songs = songs[:args.limit]
    ok_n = 0
    rows = []
    for p in songs:
        try:
            drv, ticks, div, end = V.cap_stream(p.read_bytes(), max_ticks=args.max_ticks,
                                                verbose=False)
            our = V.impl_stream(p.read_bytes(), max_seconds=1e4, max_loops=1)
            ok, na, nb, detail = V.cmp_streams(drv, our, show=4)
            bad, tail = detail if ok else ([], [])
            status = 'OK' if ok else 'MISMATCH'
            if ok:
                ok_n += 1
            rows.append((p.name, status, na, nb, ticks, end,
                         len(bad), len(tail)))
            print('%-12s %-8s drv=%-6d impl=%-6d tick=%-6d %s  时间戳异常=%d 尾部=%d'
                  % (p.name, status, na, nb, ticks, end, len(bad), len(tail)), flush=True)
            if not ok:
                print('\n'.join(detail))
        except Exception as e:                          # noqa: BLE001
            print('%-12s ERROR %s' % (p.name, str(e)[:80]), flush=True)
            rows.append((p.name, 'ERROR', 0, 0, 0, '', 0, 0))
    print('\n合计 %d 首，%d 首一致' % (len(songs), ok_n))


if __name__ == '__main__':
    main()
