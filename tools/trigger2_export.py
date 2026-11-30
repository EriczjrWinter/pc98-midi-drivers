# -*- coding: utf-8 -*-
"""trigger2（DOFMD **C 变体**壳）导出：DOFMDC98.COM + IDA2.COM + 68V2 数据。

协议（详见 drivers/dofmdx/docs/C-VARIANT.md）：

    DOFMDC98.COM 启动时从 handle 5 读宿主 IDA2.COM，在镜像里扫签名把 INT 45h
    补到宿主的板子例程上；板命令走 0x7E0，命令 0 时从 handle 0 读曲子（68V2）。

所以喂法：handle 5 = IDA2.COM、handle 0 = 曲子，然后 board_cmd=0 触发 INT 7F，
再敲 Timer B（INT 12h）。抓包/写盘复用 build/hootcap/bbatch.py 那一套。

    python build/trigger2_export.py trigger2_98            # 全部 GS
    python build/trigger2_export.py trigger2_98 TRG01GS    # 单曲
"""
import argparse
import os
import sys
import zipfile

HERE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'build'))
sys.path.insert(0, os.path.join(HERE, 'hootcap'))

import bbatch                                             # noqa: E402
import broute                                             # noqa: E402
from mdrvcap import export, smf, loop                      # noqa: E402

ROOT = r'D:\GamedataUnpack\hoot20251231\pc98'
SHELL = os.path.join(HERE, 'hootcap', 'DOFMDC98.COM')
TICK_MS = bbatch.TICK_MS
PPQ = 480


def files_of(pack):
    with zipfile.ZipFile(os.path.join(ROOT, pack + '.zip')) as z:
        return {n.upper(): z.read(n) for n in z.namelist()}


def capture(sim, ticks):
    sim.board_cmd = 0
    sim.call_int(0x7F, timeout=20_000_000)
    for _ in range(ticks):
        sim.status = 2
        sim.fire_irq(0x12, timeout=5_000_000)
    return bbatch.clean(sim.midi)


def run_one(files, song, host, ticks):
    sim = broute.BSim(files, files[song], exe_name=files[host])
    sim.handles[0] = {'data': files[song], 'pos': 0, 'name': '<song>'}
    sim.load_com(SHELL)
    sim.run(budget=30_000_000)
    return smf.parse(capture(sim, ticks))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pack', nargs='?', default='trigger2_98')
    ap.add_argument('songs', nargs='*')
    ap.add_argument('--host', default='IDA2.COM')
    ap.add_argument('--suffix', default='GS')
    ap.add_argument('--ticks', type=int, default=20000)
    ap.add_argument('--no-loop', action='store_true')
    ap.add_argument('--out', default=None)
    args = ap.parse_args()
    outdir = args.out or os.path.join(HERE, 'hootcap', 'dofmdx', 'TRIGGER2')
    os.makedirs(outdir, exist_ok=True)
    files = files_of(args.pack)
    songs = [s.upper() for s in args.songs] or sorted(
        n for n in files if n.upper().endswith(args.suffix.upper()) and '.' not in n)
    print('%s: %d 首 × %d tick（%.0f 秒）壳=DOFMDC98.COM 宿主=%s'
          % (args.pack, len(songs), args.ticks, args.ticks * TICK_MS / 1000.0, args.host))
    for s in songs:
        try:
            msgs = run_one(files, s, args.host, args.ticks)
        except Exception as e:                              # noqa: BLE001
            print('  %-10s FAILED %s' % (s, e))
            continue
        # 循环长度：复用 mdrvcap.loop 的自相似估计（300 音窗口重复跨度中位数）
        note_seq = [(t, m[1]) for t, m in msgs
                    if 0x90 <= m[0] < 0xA0 and len(m) > 2 and m[2] > 0]
        period = None if args.no_loop else loop.estimate_ticks(note_seq)
        last = max([t for t, m in msgs if m and m[0] < 0xF0] or [0])
        keep = (period or last) + 2 * PPQ
        msgs = [(t, m) for t, m in msgs if t <= keep]
        notes = sum(1 for _t, m in msgs if 0x90 <= m[0] < 0xA0 and len(m) > 2 and m[2] > 0)
        chans = len({m[0] & 0x0F for _t, m in msgs if 0x80 <= m[0] < 0xF0})
        out = os.path.join(outdir, s + '.mid')
        open(out, 'wb').write(export.build(msgs, PPQ, 500000, TICK_MS))
        print('  %-10s 音符 %4d  通道 %2d  末 tick %5d  循环 %s  -> %s'
              % (s, notes, chans, last,
                 ('%d tick / %.1f s' % (period, period * TICK_MS / 1000.0)) if period else '未判',
                 os.path.basename(out)))


if __name__ == '__main__':
    main()
