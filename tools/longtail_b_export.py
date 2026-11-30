# -*- coding: utf-8 -*-
"""长尾 A 桶里 MDRV98/68V2 三部的 B/C 路线导出。

复用 build/hootcap/bbatch.py 的抓包 + 导出逻辑（TICK_MS 已用 Win95 参考校准），
只是把「壳 + 宿主 EXE」做成参数：

    python build/longtail_b_export.py sayonara_21 GS build/hootcap/mdrv98/さよならの向こう側
    python build/longtail_b_export.py trigger2_98 GS ... --exe IDA2.COM --shell DOFMDC98.COM

曲目筛选：--like G 只取名字里带 G 的（GS/LA 变体），默认取后缀匹配的全部。
"""
import argparse
import os
import sys
import zipfile

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'build')
HERE = os.path.normpath(HERE)
sys.path.insert(0, os.path.join(HERE, 'hootcap'))
sys.path.insert(0, os.path.join(HERE, '..', 'drivers', 'dofmdx', 'src'))

import bbatch                                             # noqa: E402
import broute                                             # noqa: E402
from mdrvcap import export, smf                            # noqa: E402

ROOT = r'D:\GamedataUnpack\hoot20251231\pc98'


def run_one(files, song, ticks, exe, shell):
    sim = broute.BSim(files, files[song], exe_name=exe.encode())
    sim.load_com(os.path.join(HERE, 'hootcap', shell))
    sim.run()
    sim.call_int(0x7F, timeout=5_000_000)
    for _ in range(ticks):
        sim.status = 2
        sim.fire_irq(0x12, timeout=2_000_000)
    return smf.parse(bbatch.clean(sim.midi))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pack')
    ap.add_argument('suffix')
    ap.add_argument('outdir')
    ap.add_argument('--exe', default='BR2_98.EXE')
    ap.add_argument('--shell', default='DOFMDX98.COM')
    ap.add_argument('--ticks', type=int, default=12000)
    ap.add_argument('--like', default=None)
    args = ap.parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    with zipfile.ZipFile(os.path.join(ROOT, args.pack + '.zip')) as z:
        files = {n.upper(): z.read(n) for n in z.namelist()}
    s = args.suffix.upper()
    names = sorted(n for n in files
                   if n.upper().endswith('.' + s)
                   or (n.upper().endswith(s) and '.' not in n))
    if args.like:
        names = [n for n in names if args.like.upper() in n.upper()]
    print('%s: %d 首 × %d tick（%.0f 秒）壳=%s 宿主=%s'
          % (args.pack, len(names), args.ticks, args.ticks * bbatch.TICK_MS / 1000.0,
             args.shell, args.exe))
    ok = 0
    for name in names:
        try:
            msgs = run_one(files, name, args.ticks, args.exe, args.shell)
        except Exception as e:                             # noqa: BLE001
            print('  %-14s FAILED %s' % (name, e))
            continue
        # 截掉尾巴：最后一个「音乐事件」（非板子级）之后留 2 拍
        last = max([_t for _t, m in msgs if m and m[0] < 0xF0] or [0])
        keep = last + 2 * 480
        msgs = [(_t, m) for _t, m in msgs if _t <= keep]
        notes = sum(1 for _t, m in msgs if 0x90 <= m[0] < 0xA0 and len(m) > 2 and m[2] > 0)
        chans = len({m[0] & 0x0F for _t, m in msgs if 0x80 <= m[0] < 0xF0})
        out = os.path.join(args.outdir, os.path.splitext(name)[0] + '.mid')
        open(out, 'wb').write(export.build(msgs, 480, 500000, bbatch.TICK_MS))
        ok += 1
        print('  %-14s 音符 %5d  通道 %2d  -> %s' % (name, notes, chans, os.path.basename(out)))
    print('完成 %d/%d' % (ok, len(names)))


if __name__ == '__main__':
    main()
