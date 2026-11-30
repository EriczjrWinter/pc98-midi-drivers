# -*- coding: utf-8 -*-
"""GBGM 标定：用"快探针"（每个 GM program 只占 2 tick）一次跑完 128 个音色。

之前用 gm_probe_128.mid，每个事件要 60 tick，6000 tick 只走了 4 个字节。
这里自造探针：TPQ=96，每个 program 发 PC + 极短音符，事件间 delta=1。
"""
import sys
import zipfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'drivers' / 'msdrv' / 'src'))
sys.path.insert(0, str(ROOT / 'companies' / 'alicesoft' / 'src'))

import importlib.util
spec = importlib.util.spec_from_file_location('g', str(HERE / 'gbgm_cal.py'))
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

from smfio import Track, write_smf                   # noqa: E402

PACK = g.PACK
FAST = ROOT / 'build' / 'probe' / 'gm_probe_fast.mid'


def make_probe():
    t = Track()
    tick = 0
    for p in range(128):
        t.add(tick, bytes([0xC0, p]))                # program change
        t.add(tick, bytes([0x90, 60, 100]))          # note on
        tick += 1
        t.add(tick, bytes([0x80, 60, 0]))            # note off（显式 0x80）
        tick += 1
    t.add(tick, bytes([0xC0, 0]))
    write_smf(str(FAST), [t], tpq=96, tempo_us=500000)
    return FAST.read_bytes()


def main():
    ticks = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
    probe = make_probe()
    print('快探针 %d 字节（128 program × 2 tick）' % len(probe))

    z = zipfile.ZipFile(PACK)
    vfs = {n.upper(): z.read(n) for n in z.namelist() if not n.endswith('/')}
    tmp = HERE / '_gbgm' / 'GBGM.EXE'
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(vfs['GBGM.EXE'])

    L = g.PitRunner(str(tmp), vfs, b'', cmdline='-a', step_div=8)
    L.hook_ints()
    L.run(6_000_000)
    L.uc.mem_write(g.lin(g.BUF_SEG, 0), probe)
    print('AH=3 →', g.call_vec(L, 0x52, ax=0x0300))
    print('播放 →', g.call_vec(L, 0x52, ax=0x0204, si=0, ds=g.BUF_SEG))
    base = len(L.outs)
    for _ in range(ticks):
        g.call_vec(L, 0x08, ax=0)

    sel, pairs = None, []
    for port, v in L.outs[base:]:
        if port == 0x188:
            sel = v
        elif port == 0x18A and sel is not None:
            pairs.append((sel, v)); sel = None

    def w(off):
        return int.from_bytes(bytes(L.uc.mem_read(g.lin(0x1010, off), 2)), 'little')

    print('%d tick: 新增写 %d，si=%04X，delay=%d' % (ticks, len(L.outs) - base, w(0x2064), w(0x205b)))
    print('寄存器分布:', g.bands(pairs))
    kn = sum(1 for r, _ in pairs if r == 0x28)
    tone = sum(1 for r, _ in pairs if 0x30 <= r <= 0x8F)
    print('key-on %d 次，音色写 %d 条' % (kn, tone))
    if pairs:
        (ROOT / 'build' / 'audit').mkdir(exist_ok=True)
        (ROOT / 'build' / 'audit' / 'gbgm_writes.txt').write_text(
            '\n'.join('%02X %02X' % (r, v) for r, v in pairs), encoding='utf-8')
        print('写入流 → build/audit/gbgm_writes.txt')


if __name__ == '__main__':
    main()
