# -*- coding: utf-8 -*-
"""确认 `gbgm -a` 装完后挂了哪些中断向量（前期工作评估）。

做法：构造 Runner → 快照 IVT → 跑 `-a` → 再快照 → 比差异。
"""
import os
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'build'))
sys.path.insert(0, str(HERE.parent / 'drivers' / 'msdrv' / 'src'))

from _mfd_play import Runner                     # noqa: E402

PACK = Path(r'D:\GamedataUnpack\hoot20251231\pc98\zavas298.zip')
EXE = 'GBGM.EXE'


def ivt(uc):
    raw = bytes(uc.mem_read(0, 1024))
    return [raw[i * 4] | (raw[i * 4 + 1] << 8) | (raw[i * 4 + 2] << 16) | (raw[i * 4 + 3] << 24)
            for i in range(256)]


z = zipfile.ZipFile(PACK)
vfs = {n.upper(): z.read(n) for n in z.namelist() if not n.endswith('/')}
tmp = HERE / '_gbgm' / EXE
tmp.parent.mkdir(parents=True, exist_ok=True)
tmp.write_bytes(vfs[EXE])

L = Runner(str(tmp), vfs, b'', cmdline='-a')
L.hook_ints()
before = ivt(L.uc)
try:
    L.run(6_000_000)
except Exception as e:                           # noqa: BLE001
    print('运行异常:', str(e)[:120])
after = ivt(L.uc)

print('端口写 %d 条: %s' % (len(L.outs), sorted({hex(p) for p, _ in L.outs})))
print('DOS AH 调用:', [str(a) for a in getattr(L, 'dos', [])][:24])
print()
print('中断向量变化:')
for i in range(256):
    if before[i] != after[i]:
        b, a = before[i], after[i]
        print('  INT %02X: %04X:%04X → %04X:%04X' % (i, b >> 16, b & 0xFFFF, a >> 16, a & 0xFFFF))
