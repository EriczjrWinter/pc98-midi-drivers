# -*- coding: utf-8 -*-
"""MFD 收尾实验：初始化板子 → 直接派发 MIDI 事件 → 抓 OPNA 写入。

三步：
  1. 装 MFD.EXE（cmdline 'L'）
  2. 调 INT 42h fn1（AX=1, BX=0）初始化 FM 板；**垫一个哑字**抵消文档 §3.1 的栈泄漏
  3. 直接调事件分派器 1010:3088（远指针：先压段再压偏移），喂 note-on，抓 0xA0/0xA4/0x28

顺带验证"音色是固定映射"的猜测：看有没有 0x30–0x8F 的写入、以及是否与 program 无关。
"""
import sys
import zipfile
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'drivers' / 'msdrv' / 'src'))

from _mfd_play import Runner                         # noqa: E402
from exe_load import lin                             # noqa: E402
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CX,   # noqa: E402
                               UC_X86_REG_DX, UC_X86_REG_SI, UC_X86_REG_DI,
                               UC_X86_REG_DS, UC_X86_REG_ES, UC_X86_REG_SS,
                               UC_X86_REG_SP, UC_X86_REG_CS, UC_X86_REG_IP)

PACK = Path(r'D:\GamedataUnpack\hoot20251231\pc98\koukan2_98.zip')
CODE_SEG, DATA_SEG, DISPATCH, EV_SEG = 0x1010, 0x18A5, 0x3088, 0x8000
RET = (0x7F00, 0x0100)


def call_int(L, vec, ax=0, bx=0, pad=2, budget=4_000_000):
    """调中断处理器；pad=2 时先垫一个哑字（抵消 fn1 的栈泄漏）。"""
    u = L.uc
    raw = bytes(u.mem_read(vec * 4, 4))
    ip, cs = raw[0] | (raw[1] << 8), raw[2] | (raw[3] << 8)
    if not (cs or ip):
        return 'vec unset'
    ss, sp = u.reg_read(UC_X86_REG_SS), u.reg_read(UC_X86_REG_SP)
    for val in (0x0000,) * (pad // 2) + (RET[0], RET[1], 0x0202):
        sp = (sp - 2) & 0xFFFF
        u.mem_write(lin(ss, sp), val.to_bytes(2, 'little'))
    u.reg_write(UC_X86_REG_SP, sp)
    u.reg_write(UC_X86_REG_AX, ax)
    u.reg_write(UC_X86_REG_BX, bx)
    u.reg_write(UC_X86_REG_CS, cs)
    u.reg_write(UC_X86_REG_IP, ip)
    try:
        u.emu_start(lin(cs, ip), lin(RET[0], RET[1]), 0, budget)
        return None
    except Exception as e:                            # noqa: BLE001
        return str(e)[:60]


def call_far(L, seg, off, args=(), ds=None, budget=2_000_000):
    u = L.uc
    ss, sp = u.reg_read(UC_X86_REG_SS), u.reg_read(UC_X86_REG_SP)
    for val in reversed(args):
        sp = (sp - 2) & 0xFFFF
        u.mem_write(lin(ss, sp), val.to_bytes(2, 'little'))
    for val in (RET[0], RET[1]):
        sp = (sp - 2) & 0xFFFF
        u.mem_write(lin(ss, sp), val.to_bytes(2, 'little'))
    u.reg_write(UC_X86_REG_SP, sp)
    if ds is not None:
        u.reg_write(UC_X86_REG_DS, ds)
    u.reg_write(UC_X86_REG_CS, seg)
    u.reg_write(UC_X86_REG_IP, off)
    try:
        u.emu_start(lin(seg, off), lin(RET[0], RET[1]), 0, budget)
        return u.reg_read(UC_X86_REG_AX), None
    except Exception as e:                            # noqa: BLE001
        return None, str(e)[:60]


def pairs_of(outs):
    sel, pairs = None, []
    for port, v in outs:
        if port == 0x188:
            sel = v
        elif port == 0x18A and sel is not None:
            pairs.append((sel, v)); sel = None
    return pairs


def main():
    z = zipfile.ZipFile(PACK)
    vfs = {n.upper(): z.read(n) for n in z.namelist() if not n.endswith('/')}
    tmp = ROOT / 'build' / '_mfd_tmp' / 'MFD.EXE'
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(vfs['MFD.EXE'])

    L = Runner(str(tmp), vfs, b'', cmdline='L')
    L.hook_ints()
    try:
        L.run(3_000_000)
    except Exception as e:                            # noqa: BLE001
        print('启动:', str(e)[:80])
    print('装完端口写 %d 条' % len(L.outs))

    for bx in (0, 1, 2):
        base = len(L.outs)
        r = call_int(L, 0x42, ax=0x0100, bx=bx, pad=2)
        p = pairs_of(L.outs[base:])
        print('fn1 BX=%d → %-28s 寄存器写 %2d  %s'
              % (bx, r or 'ok', len(p), ' '.join('%02X=%02X' % x for x in p[:10])))

    print()
    for label, ev in (('ch0 n60', bytes([0x90, 60, 100])),
                      ('ch0 n64', bytes([0x90, 64, 100])),
                      ('ch1 n67', bytes([0x91, 67, 100])),
                      ('ch2 n48', bytes([0x92, 48, 100])),
                      ('ch0 off', bytes([0x80, 60, 0]))):
        L.uc.mem_write(lin(EV_SEG, 0), ev)
        base = len(L.outs)
        ax, err = call_far(L, CODE_SEG, DISPATCH, args=(0, EV_SEG), ds=DATA_SEG)
        p = pairs_of(L.outs[base:])
        print('%-8s AX=%-6s 写 %2d  %s' % (label, hex(ax) if ax is not None else (err or '?'),
                                            len(p), ' '.join('%02X=%02X' % x for x in p[:12])))


if __name__ == '__main__':
    main()
