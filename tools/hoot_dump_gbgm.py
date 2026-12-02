# -*- coding: utf-8 -*-
"""从 HOOT 进程内存里把 GBGM 驱动的映像抓出来，和本地导出比对音高表。

用法：python tools/hoot_dump_gbgm.py [输出文件]
HOOT 必须在播放那首曲子（驱动已加载）。

做法：HOOT 把 x86 机器的内存放在宿主进程的缓冲区里，所以直接扫 hoot.exe 的
可读区域，用"FM 音高表前 16 字节"当锚点定位驱动映像。
"""
import ctypes
import ctypes.wintypes as wt
import json
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
TABLES = ROOT / 'drivers' / 'gbgm' / 'tables' / 'gbgm_code_tables.json'
LOCAL_IMG = ROOT / 'build' / '_gbgm' / 'gbgm_play.bin'

VM_READ, VM_QUERY, MEM_COMMIT = 0x0010, 0x0400, 0x1000


class MBI(ctypes.Structure):
    _fields_ = [('BaseAddress', ctypes.c_void_p), ('AllocationBase', ctypes.c_void_p),
                ('AllocationProtect', wt.DWORD), ('RegionSize', ctypes.c_size_t),
                ('State', wt.DWORD), ('Protect', wt.DWORD), ('Type', wt.DWORD)]


def find_pid(name='hoot.exe'):
    out = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, text=True,
                         encoding='mbcs', errors='replace').stdout
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) >= 2 and parts[0].lower() == name:
            return int(parts[1])
    return None


def main():
    out_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'build' / '_gbgm' / 'hoot_gbgm.bin'
    t = json.loads(TABLES.read_text(encoding='utf-8'))
    anchor = b''.join(struct.pack('<H', w) for w in t['fm_pitch'][:16])
    print('锚点（fm_pitch 前 16 word）:', ' '.join('%02X' % b for b in anchor))

    pid = find_pid()
    if not pid:
        print('找不到 hoot.exe')
        return 1
    print('hoot.exe pid =', pid)
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    h = k32.OpenProcess(VM_QUERY | VM_READ, False, pid)
    if not h:
        print('OpenProcess 失败，错误', ctypes.get_last_error())
        return 1

    mbi = MBI()
    addr = 0
    hits = []
    total = 0
    while k32.VirtualQueryEx(h, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi)):
        if mbi.State == MEM_COMMIT and mbi.RegionSize < 64 * 1024 * 1024:
            buf = ctypes.create_string_buffer(mbi.RegionSize)
            n = ctypes.c_size_t(0)
            if k32.ReadProcessMemory(h, ctypes.c_void_p(mbi.BaseAddress or 0), buf,
                                     mbi.RegionSize, ctypes.byref(n)):
                data = buf.raw[:n.value]
                total += len(data)
                i = data.find(anchor)
                while i >= 0:
                    hits.append((mbi.BaseAddress or 0) + i)
                    i = data.find(anchor, i + 1)
        addr = (mbi.BaseAddress or 0) + mbi.RegionSize
        if addr >= 0x7FFF0000:
            break
    print('扫过 %.1f MB，锚点命中 %d 处' % (total / 1048576.0, len(hits)))
    if not hits:
        k32.CloseHandle(h)
        print('没找到驱动映像（HOOT 里可能还没加载 GBGM，或它的表与本地不同）')
        return 1

    # 用本地镜像里 fm_pitch 的偏移推算映像基址
    local = LOCAL_IMG.read_bytes() if LOCAL_IMG.exists() else b''
    off = local.find(anchor) if local else -1
    print('本地镜像里 fm_pitch 偏移 = 0x%04X' % off)

    for a in hits[:4]:
        base = a - off if off >= 0 else a - 0x24B3
        ln = 0x4000
        buf = ctypes.create_string_buffer(ln)
        n = ctypes.c_size_t(0)
        if k32.ReadProcessMemory(h, ctypes.c_void_p(base), buf, ln, ctypes.byref(n)) and n.value > 0:
            data = buf.raw[:n.value]
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(data)
            print('命中 0x%08X → 基址 0x%08X，dump %d 字节 → %s' % (a, base, len(data), out_path))
            # 立刻比对音高表
            fm_off = data.find(anchor)
            if fm_off >= 0:
                words = struct.unpack_from('<384H', data, fm_off)
                same = sum(1 for i, w in enumerate(words) if w == t['fm_pitch'][i])
                print('  fm_pitch: %d/384 相同%s' % (same, '' if same == 384 else '  ← 不一样！'))
                if same != 384:
                    for i in range(384):
                        if words[i] != t['fm_pitch'][i]:
                            print('    第一个不同: 第 %d 个 word，HOOT=%d 本地=%d'
                                  % (i, words[i], t['fm_pitch'][i]))
                            break
            vb = b'\x01\x04\x07\x08\x07\x04\xff\xfc\xf9\xf8\xf9\xfc'
            print('  vibrato 表在 dump 里: %s' % ('找到 0x%04X' % data.find(vb)
                                                  if data.find(vb) >= 0 else '没找到'))
            k32.CloseHandle(h)
            return 0
    k32.CloseHandle(h)
    print('命中处都读不出来')
    return 1


if __name__ == '__main__':
    sys.exit(main())
