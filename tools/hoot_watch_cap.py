# -*- coding: utf-8 -*-
"""盯 HOOT 里 IBGM 的能力位 [0x781]，看它什么时候被置位。

用途：先在 HOOT 里停在菜单，然后运行本脚本，再进曲目——脚本会打印这个字节的变化时刻，
由此判断"装载/初始化"和"播放"各置了哪几位。

用法：
    python tools/hoot_watch_cap.py             # 默认盯 120 秒
    python tools/hoot_watch_cap.py 300 0.05    # 300 秒，50ms 一次
"""
import ctypes
import ctypes.wintypes as wt
import struct
import subprocess
import sys
import time
from pathlib import Path

PROCESS_VM_READ = 0x0010
PROCESS_QUERY_INFORMATION = 0x0400
MEM_COMMIT = 0x1000

ROOT = Path(r'D:\gf\pc98-midi-drivers')
EXE = ROOT / 'build' / '_ibgm' / 'photog_98_IBGM.EXE'
ANCHOR = b'Kuni & T.Ike'
CAP = 0x781


class MBI(ctypes.Structure):
    _fields_ = [('BaseAddress', ctypes.c_void_p), ('AllocationBase', ctypes.c_void_p),
                ('AllocationProtect', wt.DWORD), ('RegionSize', ctypes.c_size_t),
                ('State', wt.DWORD), ('Protect', wt.DWORD), ('Type', wt.DWORD)]


def anchor_offset():
    d = EXE.read_bytes()
    body = d[struct.unpack_from('<H', d, 8)[0] * 16:]
    return body.find(ANCHOR)


def find_pid(name='hoot.exe'):
    out = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, text=True,
                         encoding='mbcs', errors='replace').stdout
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) >= 2 and parts[0].lower() == name.lower():
            return int(parts[1])
    return None


def locate(k32, h, off):
    """扫一遍内存，返回所有数据段基址。"""
    mbi = MBI()
    addr, bases = 0, []
    while k32.VirtualQueryEx(h, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi)):
        if mbi.State == MEM_COMMIT and mbi.RegionSize < 64 * 1024 * 1024:
            buf = ctypes.create_string_buffer(mbi.RegionSize)
            n = ctypes.c_size_t(0)
            if k32.ReadProcessMemory(h, ctypes.c_void_p(mbi.BaseAddress or 0), buf,
                                     mbi.RegionSize, ctypes.byref(n)):
                d = buf.raw[:n.value]
                i = d.find(ANCHOR)
                while i >= 0:
                    bases.append((mbi.BaseAddress or 0) + i - off)
                    i = d.find(ANCHOR, i + 1)
        addr = (mbi.BaseAddress or 0) + mbi.RegionSize
        if addr >= 0x80000000:
            break
    return bases


def read_byte(k32, h, addr):
    buf = ctypes.create_string_buffer(16)
    n = ctypes.c_size_t(0)
    if k32.ReadProcessMemory(h, ctypes.c_void_p(addr), buf, 16, ctypes.byref(n)):
        return buf.raw[:n.value]
    return None


def main():
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 120
    interval = float(sys.argv[2]) if len(sys.argv) > 2 else 0.05
    off = anchor_offset()
    print('锚点偏移 0x%X；每秒轮询 %.0f 次，共 %.0f 秒' % (off, 1 / interval, secs))

    pid = find_pid()
    if not pid:
        print('找不到 hoot.exe'); return 1
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    h = k32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
    if not h:
        print('OpenProcess 失败 err=%d' % ctypes.get_last_error()); return 1
    print('PID %d，定位数据段…' % pid)
    bases = locate(k32, h, off)
    print('数据段基址:', ['0x%08X' % b for b in bases])

    t0 = time.time()
    last = {}
    while time.time() - t0 < secs:
        for b in bases:
            data = read_byte(k32, h, b + CAP)
            if not data:
                continue
            v = data[0]
            if last.get(b) != v:
                last[b] = v
                el = time.time() - t0
                print('  [%6.2fs] 基址 0x%08X  [0x781]=0x%02X  (bit0=%d bit1=%d bit2=%d bit3=%d bit4=%d)  %s'
                      % (el, b, v, v & 1, (v >> 1) & 1, (v >> 2) & 1, (v >> 3) & 1, (v >> 4) & 1,
                         data[:8].hex(' ')))
        time.sleep(interval)
    k32.CloseHandle(h)
    print('结束。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
