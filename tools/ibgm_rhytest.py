# -*- coding: utf-8 -*-
"""让 IBGM 认出 OPNA（YM2608），看它怎么用 RHY。

背景：IBGM 的板检测是「写测试值到 0x18A → 读 0x18A 比较」：

    02799  mov dx,0x18A ; out dx,al      ; 写 0xAA
    027B3  mov dx,0x18A ; in  al,dx
    027B7  cmp al,0xAA / jne 失败         ; 读不回就判成非 OPNA

我们原来的桩对 0x18A 的 in 返回 0 → 检测失败 → 退回 OPN 路径（SSG 打鼓）。
这里给 0x18A 加一个「回读最后写入值」的模型（YM2608 的寄存器回读行为）。
"""
import sys
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'drivers' / 'msdrv' / 'src'))

from _mfd_play import Runner                       # noqa: E402
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_SS, UC_X86_REG_SP,   # noqa: E402
                               UC_X86_REG_CS, UC_X86_REG_IP)
from exe_load import lin                           # noqa: E402

PACK = Path(r'D:\GamedataUnpack\hoot20251231\pc98\photog_98.zip')
SENT = (0x7F00, 0x0100)


class OpnaSpy(Runner):
    """0x18A 支持回读：返回最后一次写入值（YM2608 的寄存器回读）。"""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.reg_data = 0
        self.reg_sel = 0

    def _on_out(self, uc, port, size, value, user):
        port &= 0xFFFF
        v = value & 0xFF
        if port == 0x188:
            self.reg_sel = v
        elif port == 0x18A:
            self.reg_data = v
        return super()._on_out(uc, port, size, value, user)

    def _on_in(self, uc, port, size, user):
        port &= 0xFFFF
        if port == 0x18A:
            return self.reg_data            # 回读刚才写进去的值
        if port == 0xE0D2:
            return 0x80                     # ★ bit7=就绪（原来是 0x40=未就绪）
        if port == 0xE0D0:
            return 0xFE
        return super()._on_in(uc, port, size, user)


def call_entry(L, seg, off, budget=200_000):
    u = L.uc
    ss, sp = u.reg_read(UC_X86_REG_SS), u.reg_read(UC_X86_REG_SP)
    for val in (0x0202, SENT[0], SENT[1]):
        sp = (sp - 2) & 0xFFFF
        u.mem_write(lin(ss, sp), val.to_bytes(2, 'little'))
    u.reg_write(UC_X86_REG_SP, sp)
    u.reg_write(UC_X86_REG_CS, seg)
    u.reg_write(UC_X86_REG_IP, off)
    try:
        u.emu_start(lin(seg, off), lin(SENT[0], SENT[1]), 0, budget)
        return None
    except Exception as e:                            # noqa: BLE001
        return str(e)[:60]


def main():
    probe_name = sys.argv[1] if len(sys.argv) > 1 else 'gm_probe_drum.mid'
    calls = int(sys.argv[2]) if len(sys.argv) > 2 else 6000

    z = zipfile.ZipFile(PACK)
    vfs = {n.upper(): z.read(n) for n in z.namelist() if not n.endswith('/')}
    p = Path(probe_name)
    if not p.exists():
        p = ROOT / 'build' / 'probe' / probe_name
    vfs[p.name.upper()] = p.read_bytes()
    tmp = ROOT / 'build' / '_ibgm' / 'photog_98_IBGM.EXE'
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(vfs['IBGM.EXE'])

    L = OpnaSpy(str(tmp), vfs, b'', cmdline='-F ' + p.name.upper())
    L.hook_ints()
    try:
        L.run(4_000_000)
    except Exception as e:                            # noqa: BLE001
        print('启动:', str(e)[:80])

    base = len(L.outs)
    n = 0
    for _ in range(calls):
        if call_entry(L, 0x1010, 0x3261):
            print('第 %d 次调用崩' % n)
            break
        n += 1

    sel, pairs = None, []
    for port, v in L.outs[base:]:
        if port == 0x188:
            sel = v
        elif port == 0x18A and sel is not None:
            pairs.append((sel, v)); sel = None
    c = Counter()
    for r, v in pairs:
        if r <= 0x0F: c['SSG'] += 1
        elif 0x10 <= r <= 0x1F: c['RHY'] += 1
        elif 0x30 <= r <= 0x8F: c['tone'] += 1
        elif 0xA0 <= r <= 0xB7: c['freq'] += 1
        elif r == 0x28: c['keyon'] += 1
        else: c['other'] += 1
    print('%s  %d 次调用  寄存器写 %d 条' % (p.name, n, len(pairs)))
    print('  分布:', dict(c))
    rhy = [(r, v) for r, v in pairs if 0x10 <= r <= 0x1F]
    print('  RHY 写入 %d 条，样例: %s' % (len(rhy), [('%02X' % r, '%02X' % v) for r, v in rhy[:16]]))


if __name__ == '__main__':
    main()
