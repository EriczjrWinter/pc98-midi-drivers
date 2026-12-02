# -*- coding: utf-8 -*-
"""把 HOOT 里 IBGM 驱动的数据段 dump 出来，供与本地 harness 做差分。

用法：python tools/hoot_dump_ds.py [输出文件] [长度]
"""
import ctypes
import ctypes.wintypes as wt
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
EXE = ROOT / 'build' / '_ibgm' / 'photog_98_IBGM.EXE'
ANCHOR = b'Kuni & T.Ike'
VM_READ, VM_QUERY, MEM_COMMIT = 0x0010, 0x0400, 0x1000


class MBI(ctypes.Structure):
    _fields_ = [('BaseAddress', ctypes.c_void_p), ('AllocationBase', ctypes.c_void_p),
                ('AllocationProtect', wt.DWORD), ('RegionSize', ctypes.c_size_t),
                ('State', wt.DWORD), ('Protect', wt.DWORD), ('Type', wt.DWORD)]


def main():
    out_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'build' / '_ibgm' / 'hoot_ds.bin'
    ln = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x2000

    d = EXE.read_bytes()
    body = d[struct.unpack_from('<H', d, 8)[0] * 16:]
    aoff = body.find(ANCHOR)
    print('锚点偏移 0x%X，dump 长度 0x%X' % (aoff, ln))

    taskout = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, text=True,
                             encoding='mbcs', errors='replace').stdout
    pid = None
    for line in taskout.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) >= 2 and parts[0].lower() == 'hoot.exe':
            pid = int(parts[1])
    if not pid:
        print('找不到 hoot.exe')
        return 1
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    h = k32.OpenProcess(VM_QUERY | VM_READ, False, pid)
    if not h:
        print('OpenProcess 失败', ctypes.get_last_error())
        return 1

    mbi = MBI()
    addr, bases = 0, []
    while k32.VirtualQueryEx(h, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi)):
        if mbi.State == MEM_COMMIT and mbi.RegionSize < 64 * 1024 * 1024:
            buf = ctypes.create_string_buffer(mbi.RegionSize)
            n = ctypes.c_size_t(0)
            if k32.ReadProcessMemory(h, ctypes.c_void_p(mbi.BaseAddress or 0), buf,
                                     mbi.RegionSize, ctypes.byref(n)):
                data = buf.raw[:n.value]
                i = data.find(ANCHOR)
                while i >= 0:
                    bases.append((mbi.BaseAddress or 0) + i - aoff)
                    i = data.find(ANCHOR, i + 1)
        addr = (mbi.BaseAddress or 0) + mbi.RegionSize
        if addr >= 0x80000000:
            break
    print('数据段候选:', ['0x%08X' % b for b in bases])

    best = None
    for b in bases:
        buf = ctypes.create_string_buffer(ln)
        n = ctypes.c_size_t(0)
        if k32.ReadProcessMemory(h, ctypes.c_void_p(b), buf, ln, ctypes.byref(n)) and n.value == ln:
            data = buf.raw[:ln]
            if data[0x781] not in (0, 0xFF):
                best = (b, data)
                break
            if best is None:
                best = (b, data)
    k32.CloseHandle(h)
    if not best:
        print('读不到数据段')
        return 1
    b, data = best
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(data)
    print('数据段 0x%08X → %s  [0x781]=0x%02X' % (b, out_path, data[0x781]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
