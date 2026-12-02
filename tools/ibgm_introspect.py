# -*- coding: utf-8 -*-
"""看 IBGM 启动时探测了哪些端口（找 YM2608 检测点）。

如果它读了某些端口却没先写测试值、或读了 0x188/0x18A 的回读，那就是板检测；
我们的桩对未知端口一律返回 0，可能让它判成「没有 2608」→ 走 OPN 分支 → 不用 RHY。
"""
import sys
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'drivers' / 'msdrv' / 'src'))

from _mfd_play import Runner                       # noqa: E402

PACK = Path(r'D:\GamedataUnpack\hoot20251231\pc98\photog_98.zip')


class Spy(Runner):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.ins = []

    def _on_in(self, uc, port, size, user):
        port &= 0xFFFF
        v = super()._on_in(uc, port, size, user)
        self.ins.append((port, v))
        return v


def main():
    z = zipfile.ZipFile(PACK)
    vfs = {n.upper(): z.read(n) for n in z.namelist() if not n.endswith('/')}
    probe = ROOT / 'build' / 'probe' / 'gm_probe_128.mid'
    vfs['GM_PROBE_128.MID'] = probe.read_bytes()
    tmp = ROOT / 'build' / '_ibgm' / 'photog_98_IBGM.EXE'
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(vfs['IBGM.EXE'])

    L = Spy(str(tmp), vfs, b'', cmdline='-F GM_PROBE_128.MID')
    L.hook_ints()
    try:
        L.run(200_000)
    except Exception as e:                          # noqa: BLE001
        print('运行:', str(e)[:80])

    print('启动阶段 IN 读取 %d 次' % len(L.ins))
    c = Counter(p for p, _ in L.ins)
    for port, n in c.most_common(12):
        vals = Counter(v for p, v in L.ins if p == port)
        print('  端口 %04X × %-5d 读回: %s' % (port, n, dict(list(vals.items())[:6])))
    print('\n端口写 %d 条: %s' % (len(L.outs), sorted({hex(p) for p, _ in L.outs})[:10]))


if __name__ == '__main__':
    main()
