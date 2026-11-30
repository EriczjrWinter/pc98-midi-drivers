# -*- coding: utf-8 -*-
"""GBGM 标定（带 PIT 模型）。

背景：GBGM 自己写 0x77/0x71 编硬件定时器，再**读 0x71** 算时间；桩返回 0 → 时间静止
→ 曲子只走 3 个音。这里按 NP21W `io/pit.c` 的端口语义补一个最小 8253 ch0 模型：

    0x71 ch0（系统定时器）/ 0x73 ch1 / 0x75 ch2 / 0x77 控制字
    写 0x77：chnum=(d>>6)&3, RL=(d>>4)&3
    写 0x71：按 RL 装初值（低/高/字）
    读 0x71：返回当前计数值的低/高字节

计数器怎么"走"：没有真实时钟可挂，就按"每次读扣一个步长"来推进（--step），
步长按 reload 的比例给。够把驱动从静止里推出来即可，不追求 cycle-accurate。
"""
import sys
import zipfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'build'))
sys.path.insert(0, str(HERE.parent / 'drivers' / 'msdrv' / 'src'))

from _mfd_play import Runner                       # noqa: E402
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CX,   # noqa: E402
                               UC_X86_REG_DX, UC_X86_REG_SI, UC_X86_REG_DI, UC_X86_REG_DS,
                               UC_X86_REG_SS, UC_X86_REG_SP, UC_X86_REG_CS, UC_X86_REG_IP)

PACK = Path(r'D:\GamedataUnpack\hoot20251231\pc98\zavas298.zip')
PROBE = HERE.parent / 'build' / 'probe' / 'gm_probe_128.mid'
SENT = (0x7F00, 0x0100)
BUF_SEG = 0x4000
PIT_PORTS = (0x71, 0x73, 0x75)


class PitRunner(Runner):
    """在 Runner 上加一个最小 PIT 模型（只 hook in/out，不改共享文件）。"""

    def __init__(self, *a, step_div=8, **kw):
        super().__init__(*a, **kw)
        self.pit_ctrl = [0, 0, 0]
        self.pit_reload = [0x10000, 0x10000, 0x10000]
        self.pit_count = [0x10000, 0x10000, 0x10000]
        self.pit_hj = [0, 0, 0]
        self.step_div = step_div
        self.pit_reads = 0

    def _on_out(self, uc, port, size, value, user):
        port &= 0xFFFF
        v = value & 0xFF
        if port == 0x77:
            ch = (v >> 6) & 3
            if ch != 3:
                self.pit_ctrl[ch] = v
                self.pit_hj[ch] = 0
        elif port in PIT_PORTS:
            ch = (port >> 1) & 3
            rl = (self.pit_ctrl[ch] >> 4) & 3
            if rl == 1:
                self.pit_reload[ch] = v
                self.pit_count[ch] = v or 0x10000
            elif rl == 2:
                self.pit_reload[ch] = v << 8
                self.pit_count[ch] = self.pit_reload[ch] or 0x10000
            elif rl == 3:
                if self.pit_hj[ch] == 0:
                    self.pit_reload[ch] = (self.pit_reload[ch] & 0xFF00) | v
                    self.pit_hj[ch] = 1
                else:
                    self.pit_reload[ch] = (v << 8) | (self.pit_reload[ch] & 0xFF)
                    self.pit_hj[ch] = 0
                    self.pit_count[ch] = self.pit_reload[ch] or 0x10000
        super()._on_out(uc, port, size, value, user)

    def _on_in(self, uc, port, size, user):
        port &= 0xFFFF
        if port in PIT_PORTS:
            ch = (port >> 1) & 3
            self.pit_reads += 1
            step = max(1, (self.pit_reload[ch] or 0x10000) // self.step_div)
            self.pit_count[ch] = (self.pit_count[ch] - step) & 0xFFFF
            val = self.pit_count[ch]
            return (val >> 8) & 0xFF if ((self.pit_ctrl[ch] >> 4) & 3) == 2 else val & 0xFF
        if port == 0x77:
            return 0
        return super()._on_in(uc, port, size, user)


def lin(seg, off):
    return ((seg << 4) + off) & 0xFFFFF


def vectors(uc):
    raw = bytes(uc.mem_read(0, 1024))
    return [(raw[i * 4] | (raw[i * 4 + 1] << 8)) | ((raw[i * 4 + 2] | (raw[i * 4 + 3] << 8)) << 16)
            for i in range(256)]


def call_vec(L, vec, ax=0, si=0, ds=None, budget=2_000_000):
    u = L.uc
    raw = bytes(u.mem_read(vec * 4, 4))
    off = raw[0] | (raw[1] << 8)
    seg = raw[2] | (raw[3] << 8)
    if not (seg or off):
        return 'unset'
    ss, sp = u.reg_read(UC_X86_REG_SS), u.reg_read(UC_X86_REG_SP)
    for val in (0x0202, SENT[0], SENT[1]):
        sp = (sp - 2) & 0xFFFF
        u.mem_write(lin(ss, sp), val.to_bytes(2, 'little'))
    u.reg_write(UC_X86_REG_SP, sp)
    u.reg_write(UC_X86_REG_AX, ax); u.reg_write(UC_X86_REG_SI, si)
    if ds is not None:
        u.reg_write(UC_X86_REG_DS, ds)
    u.reg_write(UC_X86_REG_CS, seg); u.reg_write(UC_X86_REG_IP, off)
    try:
        u.emu_start(lin(seg, off), lin(SENT[0], SENT[1]), 0, budget)
        return None
    except Exception as e:                          # noqa: BLE001
        return str(e)[:70]


def bands(pairs):
    c = Counter()
    for r, _ in pairs:
        if 0x30 <= r <= 0x8F: c['tone'] += 1
        elif 0xA0 <= r <= 0xB7: c['freq'] += 1
        elif r == 0x28: c['keyon'] += 1
        elif r <= 0x0F: c['ssg'] += 1
        else: c['other'] += 1
    return dict(c)


def main():
    ticks = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    step_div = int(sys.argv[2]) if len(sys.argv) > 2 else 8

    z = zipfile.ZipFile(PACK)
    vfs = {n.upper(): z.read(n) for n in z.namelist() if not n.endswith('/')}
    tmp = HERE / '_gbgm' / 'GBGM.EXE'
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(vfs['GBGM.EXE'])

    L = PitRunner(str(tmp), vfs, b'', cmdline='-a', step_div=step_div)
    L.hook_ints()
    L.run(6_000_000)
    print('安装: 端口写 %d，PIT 读 %d' % (len(L.outs), L.pit_reads))

    probe = PROBE.read_bytes()
    L.uc.mem_write(lin(BUF_SEG, 0), probe)
    print('AH=3 →', call_vec(L, 0x52, ax=0x0300))
    print('AX=0204 →', call_vec(L, 0x52, ax=0x0204, si=0, ds=BUF_SEG))
    v0 = vectors(L.uc)
    hooks = [i for i in range(256) if (v0[i] >> 16) == 0x1010]
    print('挂上的向量:', ['%02X' % i for i in hooks])

    base = len(L.outs)
    for i in range(ticks):
        r = call_vec(L, 0x08, ax=0)
        if r and i == 0:
            print('  INT08 调用异常:', r)
            break
    sel, pairs = None, []
    for port, v in L.outs[base:]:
        if port == 0x188:
            sel = v
        elif port == 0x18A and sel is not None:
            pairs.append((sel, v)); sel = None
    print('%d tick → 新增 %d 条写，PIT 读累计 %d' % (ticks, len(L.outs) - base, L.pit_reads))
    print('寄存器分布:', bands(pairs))
    if pairs:
        kn = [i for i, (r, _) in enumerate(pairs) if r == 0x28]
        print('key-on 位置:', kn[:12], '…' if len(kn) > 12 else '')


if __name__ == '__main__':
    main()
