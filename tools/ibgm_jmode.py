# -*- coding: utf-8 -*-
"""IBGM 的 -J（常驻）路径 —— 复刻 HOOT 的 `IBGM -J` + `IBGMP`。

依据（从 IBGMP.COM 90 字节反读）：
    设 INT 7Fh → 自己；端口 0x7E0 命令 0 时：
        int 52h AX=0003                ; fn3
        read(句柄 0) → 缓冲区
        int 52h AX=0200, SI=缓冲区      ; 播放，AL=0 = FM（IBGMPM 用 0201 = MIDI）

用法：
    python tools/ibgm_jmode.py [歌曲.MID] [tick 次数]
"""
import os
import sys
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'drivers' / 'msdrv' / 'src'))

from _mfd_play import Runner                       # noqa: E402
from exe_load import lin                           # noqa: E402
from _pc98_env import Pc98Env                      # noqa: E402
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CX,   # noqa: E402
                               UC_X86_REG_DX, UC_X86_REG_SI, UC_X86_REG_DS,
                               UC_X86_REG_SS, UC_X86_REG_SP, UC_X86_REG_CS, UC_X86_REG_IP)

PACK = Path(r'D:\GamedataUnpack\hoot20251231\pc98\photog_98.zip')
BUF_SEG = 0x8000
RET = (0x7F00, 0x0100)


class Opna(Pc98Env, Runner):
    pass


def vectors(uc):
    raw = bytes(uc.mem_read(0, 1024))
    return [(raw[i * 4] | (raw[i * 4 + 1] << 8)) | ((raw[i * 4 + 2] | (raw[i * 4 + 3] << 8)) << 16)
            for i in range(256)]


def call_int(L, vec, ax=0, si=0, ds=None, budget=4_000_000):
    u = L.uc
    raw = bytes(u.mem_read(vec * 4, 4))
    ip, cs = raw[0] | (raw[1] << 8), raw[2] | (raw[3] << 8)
    if not (cs or ip):
        return 'vec unset', None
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
        return None, u.reg_read(UC_X86_REG_AX)
    except Exception as e:                        # noqa: BLE001
        return str(e)[:60], None


def main():
    song = Path(sys.argv[1]) if len(sys.argv) > 1 else (
        ROOT / 'dump' / 'sunsoft' / 'photog_98' / 'PGM_36.MID')
    ticks = int(sys.argv[2]) if len(sys.argv) > 2 else 20000

    z = zipfile.ZipFile(PACK)
    vfs = {n.upper(): z.read(n) for n in z.namelist() if not n.endswith('/')}
    tmp = ROOT / 'build' / '_ibgm' / 'IBGM_j.EXE'
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(vfs['IBGM.EXE'])

    L = Opna(str(tmp), vfs, b'', cmdline='-J')
    L.hook_ints()
    v0 = vectors(L.uc)
    try:
        L.run(2_000_000)
    except Exception as e:                        # noqa: BLE001
        print('启动:', str(e)[:80])
    v1 = vectors(L.uc)
    print('装完: 端口写 %d 条' % len(L.outs))
    changed = [(i, v1[i]) for i in range(256) if v1[i] != v0[i]]
    print('向量变化:', [('INT %02X' % i, '%04X:%04X' % (v >> 16, v & 0xFFFF)) for i, v in changed][:8])

    data = song.read_bytes()
    L.uc.mem_write(lin(BUF_SEG, 0), data)
    print('曲: %s  %d 字节' % (song.name, len(data)))

    cap = bytes(L.uc.mem_read(lin(0x1010, 0x781), 1))[0]
    print('  环境访问计数:', L.env_hits)
    print('能力位图 cs:[0x781] = 0x%02X  (bit0=FM, bit1=MIDI, bit2=其他)' % cap)
    if os.environ.get('FORCE_BIT3'):
        v = bytes(L.uc.mem_read(lin(0x1010, 0x781), 1))[0] | 0x08
        L.uc.mem_write(lin(0x1010, 0x781), bytes([v]))
        print('  强制补 bit3 → [0x781]=0x%02X' % v)
    base = len(L.outs)
    print('fn3 →', call_int(L, 0x52, ax=0x0003))
    print('fn2 AX=0200 →', call_int(L, 0x52, ax=0x0200, si=0, ds=BUF_SEG))

    def cs_w(off):
        return int.from_bytes(bytes(L.uc.mem_read(lin(0x1010, off), 2)), 'little')

    print('  播放状态: [0x1e13]=%02X [0x1e11]=%04X [0x1e0c]=%04X [0x1e58]=%02X [0x1e35]=%04X'
          % (bytes(L.uc.mem_read(lin(0x1010, 0x1e13), 1))[0], cs_w(0x1e11), cs_w(0x1e0c),
             bytes(L.uc.mem_read(lin(0x1010, 0x1e58), 1))[0], cs_w(0x1e35)))

    v2 = vectors(L.uc)
    tickvec = [i for i in range(256) if v2[i] != v0[i] and i != 0x52]
    print('播放后新增向量:', ['INT %02X' % i for i in tickvec])

    if tickvec:
        tv = 0x08 if 0x08 in tickvec else tickvec[0]
        for _ in range(ticks):
            call_int(L, tv, ax=0)
    else:
        # 没有向量 → 直接调文档里的音乐入口
        print('无 tick 向量，改调 1010:3261')
        for _ in range(ticks):
            u = L.uc
            ss, sp = u.reg_read(UC_X86_REG_SS), u.reg_read(UC_X86_REG_SP)
            for val in (0x0202, RET[0], RET[1]):
                sp = (sp - 2) & 0xFFFF
                u.mem_write(lin(ss, sp), val.to_bytes(2, 'little'))
            u.reg_write(UC_X86_REG_SP, sp)
            u.reg_write(UC_X86_REG_CS, 0x1010)
            u.reg_write(UC_X86_REG_IP, 0x3261)
            try:
                u.emu_start(lin(0x1010, 0x3261), lin(RET[0], RET[1]), 0, 200_000)
            except Exception:
                break

    (ROOT / 'build' / '_ibgm' / 'ours_ds.bin').write_bytes(
        bytes(L.uc.mem_read(lin(0x1010, 0), 0x2000)))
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
    print('%d tick → 寄存器写 %d 条' % (ticks, len(pairs)))
    fm = Counter((v >> 4) & 7 for r, v in pairs if r == 0x28 and v)
    print('  0x28 落在 FM 槽:', dict(sorted(fm.items())))
    rhy10 = Counter(v for r, v in pairs if r == 0x10)
    print('  RHY 触发掩码 0x10:', dict(sorted(rhy10.items())))
    print('  进度: [0x1e0a]=%04X [0x1e0c]=%04X [0x1e37]=%04X [0x1e39]=%04X [0x1e13]=%02X'
          % (cs_w(0x1e0a), cs_w(0x1e0c), cs_w(0x1e37), cs_w(0x1e39),
             bytes(L.uc.mem_read(lin(0x1010, 0x1e13), 1))[0]))
    print('  分布:', dict(c))
    rhy = [(r, v) for r, v in pairs if 0x10 <= r <= 0x1F]
    print('  RHY 写入 %d 条  %s' % (len(rhy), [('%02X' % r, '%02X' % v) for r, v in rhy[:16]]))


if __name__ == '__main__':
    main()
