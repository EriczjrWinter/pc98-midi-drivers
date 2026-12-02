# -*- coding: utf-8 -*-
"""IBGM 的通道分配实测：每个 MIDI 通道单独发一个音，看它落到哪个硬件。

产出（脚本会打印成表）：
  * FM：看 0x28 的写入值（bit4-6 = FM 通道号）
  * SSG：看 0x00-0x0F 的写入
  * RHY：看 0x10-0x1F 的写入（0x10 = 鼓触发掩码）

用法：python tools/ibgm_chanmap.py
"""
import sys
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'drivers' / 'msdrv' / 'src'))

from _mfd_play import Runner                       # noqa: E402
from _pc98_env import Pc98Env                      # noqa: E402
from exe_load import lin                           # noqa: E402
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_SI, UC_X86_REG_DS,   # noqa: E402
                               UC_X86_REG_SS, UC_X86_REG_SP, UC_X86_REG_CS, UC_X86_REG_IP)

PACK = Path(r'D:\GamedataUnpack\hoot20251231\pc98\photog_98.zip')
BUF_SEG = 0x8000
RET = (0x7F00, 0x0100)


class Env(Pc98Env, Runner):
    pass


def build_probe(channels, note=60):
    """每个通道依次一个短音，间隔足够大。"""
    real = (ROOT / 'dump' / 'sunsoft' / 'photog_98' / 'PGM_36.MID').read_bytes()
    prefix = real[:0x6B]
    ev = bytearray()
    for ch in channels:
        ev += bytes([0x00, 0xC0 | ch, 0])
        ev += bytes([0x00, 0x90 | ch, note, 100])
        ev += bytes([0x00, 0x80 | ch, note, 0])
        ev += bytes([0x40])                      # 间隔
    ev += bytes([0x00, 0xFF, 0x2F, 0x00])
    p = bytearray(prefix)
    import struct
    struct.pack_into('>I', p, 0x12, len(ev))
    return bytes(p + ev)


def call_int(L, vec, ax=0, si=0, ds=None, budget=4_000_000):
    u = L.uc
    raw = bytes(u.mem_read(vec * 4, 4))
    ip, cs = raw[0] | (raw[1] << 8), raw[2] | (raw[3] << 8)
    if not (cs or ip):
        return 'vec unset'
    ss, sp = u.reg_read(UC_X86_REG_SS), u.reg_read(UC_X86_REG_SP)
    for val in (0x0202, RET[0], RET[1]):
        sp = (sp - 2) & 0xFFFF
        u.mem_write(lin(ss, sp), val.to_bytes(2, 'little'))
    u.reg_write(UC_X86_REG_SP, sp)
    u.reg_write(UC_X86_REG_AX, ax)
    u.reg_write(UC_X86_REG_SI, si)
    if ds is not None:
        u.reg_write(UC_X86_REG_DS, ds)
    u.reg_write(UC_X86_REG_CS, cs)
    u.reg_write(UC_X86_REG_IP, ip)
    try:
        u.emu_start(lin(cs, ip), lin(RET[0], RET[1]), 0, budget)
        return None
    except Exception as e:                        # noqa: BLE001
        return str(e)[:50]


def run(channels, note=60, ticks=3000):
    z = zipfile.ZipFile(PACK)
    vfs = {n.upper(): z.read(n) for n in z.namelist() if not n.endswith('/')}
    tmp = ROOT / 'build' / '_ibgm' / 'IBGM_cm.EXE'
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(vfs['IBGM.EXE'])

    L = Env(str(tmp), vfs, b'', cmdline='-J')
    L.hook_ints()
    L.run(2_000_000)

    probe = build_probe(channels, note)
    L.uc.mem_write(lin(BUF_SEG, 0), probe)
    call_int(L, 0x52, ax=0x0003)
    base = len(L.outs)
    call_int(L, 0x52, ax=0x0200, si=0, ds=BUF_SEG)
    for _ in range(ticks):
        call_int(L, 0x08, ax=0)

    sel, pairs = None, []
    for port, v in L.outs[base:]:
        if port == 0x188:
            sel = v
        elif port == 0x18A and sel is not None:
            pairs.append((sel, v)); sel = None
    return pairs


def main():
    chans = list(range(10))
    pairs = run(chans)
    keyon = [v for r, v in pairs if r == 0x28]
    fm_ch = sorted({(v >> 4) & 7 for v in keyon})
    ssg = [(r, v) for r, v in pairs if r <= 0x0F]
    rhy = [(r, v) for r, v in pairs if 0x10 <= r <= 0x1F]
    print('通道 0-9 各一个音（note 60）：')
    print('  0x28 写入 %d 次，落在 FM 通道 %s' % (len(keyon), fm_ch))
    print('  keyon 值序列:', ['%02X' % v for v in keyon[:20]])
    print('  SSG 写入 %d 条 %s' % (len(ssg), ['%02X=%02X' % x for x in ssg[:10]]))
    print('  RHY 写入 %d 条 %s' % (len(rhy), ['%02X=%02X' % x for x in rhy[:10]]))


if __name__ == '__main__':
    main()
