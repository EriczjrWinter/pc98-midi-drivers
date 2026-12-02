# -*- coding: utf-8 -*-
"""实测 ymfm 核心的 YM2608 Timer A 周期（= IBGM 的 INT 14 中断频率）。

IBGM 在 0x271A 处这样编程（dx = 0x64 = 100）：
    reg 0x24 = period>>2 ; reg 0x25 = period&3 ; reg 0x26 = 1 ; reg 0x27 = 0x7F
所以这里照抄，然后数状态位 bit0 两次置位之间的样本数。
"""
import ctypes
import os
import sys
from pathlib import Path

CORE = Path(r'D:\music\necopn-drv-reverse-main\core')
sys.path.insert(0, str(CORE))


def main():
    if hasattr(os, 'add_dll_directory'):
        os.add_dll_directory(str(CORE))
    dll = ctypes.CDLL(str(CORE / 'necopna_fmgen.dll'))
    dll.nopna_create.restype = ctypes.c_void_p
    dll.nopna_create.argtypes = [ctypes.c_uint32]
    dll.nopna_sample_rate.restype = ctypes.c_uint32
    dll.nopna_sample_rate.argtypes = [ctypes.c_void_p]
    dll.nopna_generate.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int16), ctypes.c_uint32]
    dll.nopna_write.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32]
    dll.nopna_read.restype = ctypes.c_uint8
    dll.nopna_read.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
    dll.nopna_destroy.argtypes = [ctypes.c_void_p]
    dll.nopna_reset.argtypes = [ctypes.c_void_p]

    CLK = 8_000_000
    h = ctypes.c_void_p(dll.nopna_create(CLK))
    dll.nopna_reset(h)
    print('原生采样率 = %d Hz (clock/8 = %d)' % (dll.nopna_sample_rate(h), CLK // 8))

    period = 100
    for reg, val in ((0x24, (period >> 2) & 0xFF), (0x25, period & 3),
                     (0x26, 1), (0x27, 0x7F)):
        dll.nopna_write(h, 0, reg, val)
    # 读状态：addr>=0x10 返回状态寄存器
    print('状态初值 = 0x%02X' % dll.nopna_read(h, 0, 0x18))

    BUF = 256
    seen = {}
    buf = (ctypes.c_int16 * (2 * BUF))()
    total = 0
    edges = []
    prev = dll.nopna_read(h, 0, 0x18) & 1
    for _ in range(2000):
        dll.nopna_generate(h, buf, BUF)
        total += BUF
        st = dll.nopna_read(h, 0, 0x18) & 1
        if st and not prev:
            edges.append(total)
        prev = st
        if len(edges) >= 8:
            break
    dll.nopna_destroy(h)

    print('bit0 上升沿样本位置:', edges[:8])
    if len(edges) >= 2:
        d = [edges[i + 1] - edges[i] for i in range(len(edges) - 1)]
        rate_native = CLK / 8
        print('周期(原生样本) =', d)
        print('Timer A 频率 = %.3f Hz  (周期 %.3f ms)'
              % (rate_native / (sum(d) / len(d)), 1000 * (sum(d) / len(d)) / rate_native))
        print('理论 (1024-%d)/ (clock/72) = %.3f Hz' % (period, CLK / 72 / (1024 - period)))


if __name__ == '__main__':
    main()
