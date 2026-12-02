# -*- coding: utf-8 -*-
"""临时诊断：逐 tick 看 IBGM 的状态（倒计数/指针/0x1E13）。"""
import sys
import zipfile
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'drivers' / 'msdrv' / 'src'))
sys.path.insert(0, str(ROOT / 'tools'))

import ibgm_regcap as R                             # noqa: E402
from exe_load import lin                            # noqa: E402


def main():
    song = Path(sys.argv[1] if len(sys.argv) > 1 else
                r'D:\gf\pc98-midi-drivers\dump\sunsoft\photog_98\PGM_36.MID').read_bytes()
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    src = Path(r'D:\GamedataUnpack\hoot20251231\pc98\photog_98.zip')
    z = zipfile.ZipFile(src)
    vfs = {k.upper(): z.read(k) for k in z.namelist() if not k.endswith('/')}
    tmp = ROOT / 'build' / '_ibgm' / 'IBGM_dbg.EXE'
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(vfs['IBGM.EXE'])
    L = R.Env(str(tmp), vfs, b'', cmdline='-J')
    L.hook_ints()
    L.run(2_000_000)
    L.uc.mem_write(lin(R.BUF_SEG, 0), song)
    R.call_int(L, 0x52, ax=3)
    R.call_int(L, 0x52, ax=0x0200, si=0, ds=R.BUF_SEG)

    def rd(off, sz=2):
        return int.from_bytes(bytes(L.uc.mem_read(lin(0x1010, off), sz)), 'little')

    print('t  cd     ptr   1E13  writes')
    base = len(L.outs)
    for i in range(n):
        R.call_int(L, 0x08, ax=0)
        w = len(L.outs) - base
        base = len(L.outs)
        print('%3d %04X %04X  %02X   %d' % (i, rd(0x1E03), rd(0x1E0C), rd(0x1E13, 1), w))
        if rd(0x1E13, 1) == 0:
            print('  → 0x1E13 变 0，停')
            break


if __name__ == '__main__':
    main()
