# -*- coding: utf-8 -*-
"""读 HOOT 进程内存，找 IBGM 镜像里的能力位 [[0x781]]。

思路：
  * 用 IBGM.EXE 里一段特征码（INT 52h 分派的开头）在 HOOT 内存里定位镜像基址；
  * 驱动的数据段 = 装载段 + 0x895 段，所以 [0x781] 在线性地址 image_base + 0x895*16 + 0x781；
  * 在真机上它应该是「FM/OPNA 可用」的那一位被置起来的样子。

用法：python tools/hoot_mem.py [进程名]
"""
import ctypes
import ctypes.wintypes as wt
import sys

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
MEM_COMMIT = 0x1000

SIG = bytes.fromhex('8be8c1ed08d1e581c529052eff56')   # 0x511 起的 INT 52h 分派
SIG_OFF = 0x511
CAP_OFF = 0x895 * 16 + 0x781                            # [0x781] 相对镜像基址


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [('BaseAddress', ctypes.c_void_p),
                ('AllocationBase', ctypes.c_void_p),
                ('AllocationProtect', wt.DWORD),
                ('RegionSize', ctypes.c_size_t),
                ('State', wt.DWORD),
                ('Protect', wt.DWORD),
                ('Type', wt.DWORD)]


def find_pid(name):
    import subprocess
    out = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, text=True,
                         encoding='mbcs', errors='replace').stdout
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) >= 2 and parts[0].lower() == name.lower():
            return int(parts[1])
    return None


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else 'hoot.exe'
    pid = find_pid(name)
    if not pid:
        print('找不到进程', name)
        return 1
    print('PID =', pid)

    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    h = k32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
    if not h:
        print('OpenProcess 失败，err =', ctypes.get_last_error())
        return 1

    addr = 0
    mbi = MEMORY_BASIC_INFORMATION()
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
                i = data.find(SIG)
                while i >= 0:
                    hits.append((mbi.BaseAddress or 0) + i - SIG_OFF)
                    i = data.find(SIG, i + 1)
        addr = (mbi.BaseAddress or 0) + mbi.RegionSize
        if addr >= 0x80000000:
            break
    k32.CloseHandle(h)
    print('扫描 %.0f MB，命中 %d 处' % (total / 1048576, len(hits)))

    for base in hits[:4]:
        print('  镜像基址 = 0x%08X' % base)
        # 重新打开读少量字节
        h = k32.OpenProcess(PROCESS_VM_READ, False, pid)
        buf = ctypes.create_string_buffer(16)
        n = ctypes.c_size_t(0)
        ok = k32.ReadProcessMemory(h, ctypes.c_void_p(base + CAP_OFF), buf, 16, ctypes.byref(n))
        if ok:
            b = buf.raw[:n.value]
            print('    [0x781] = 0x%02X   (bit0=FM, bit1=MIDI, bit2=…)' % b[0])
            print('    附近 16 字节:', b.hex(' '))
        else:
            print('    读不到 [0x781] @0x%08X' % (base + CAP_OFF))
        k32.CloseHandle(h)
    return 0


if __name__ == '__main__':
    sys.exit(main())
