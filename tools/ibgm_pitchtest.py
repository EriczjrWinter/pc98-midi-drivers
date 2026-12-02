# -*- coding: utf-8 -*-
"""实测：用 fmgen 渲染「IBGM 对 MIDI note 60 写的那组寄存器」，量出真实频率。

目的：确认 FM 与 SSG 在同一个 MIDI 音符上是否同度高八度（关系到我的换算公式）。

FM（ch0，音色 program 0，block/fnum 用驱动对 note 60 的算法：block = note/12-1 = 4，fnum = 617）
SSG（通道 A，tone = 7632 >> (5-1) = 477，音量 15）
"""
import ctypes
import math
import os
import struct
import sys
from pathlib import Path

CORE = Path(r'D:\music\necopn-drv-reverse-main\core')
CLK = 8_000_000
RATE = 48000


def open_core():
    if hasattr(os, 'add_dll_directory'):
        os.add_dll_directory(str(CORE))
    dll = ctypes.CDLL(str(CORE / 'necopna_fmgen.dll'))
    dll.nopna_create.restype = ctypes.c_void_p
    dll.nopna_create.argtypes = [ctypes.c_uint32]
    dll.nopna_reset.argtypes = [ctypes.c_void_p]
    dll.nopna_destroy.argtypes = [ctypes.c_void_p]
    dll.nopna_write.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32]
    dll.nopna_generate.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int16), ctypes.c_uint32]
    dll.nopna_sample_rate.restype = ctypes.c_uint32
    dll.nopna_sample_rate.argtypes = [ctypes.c_void_p]
    return dll


def measure(samples, rate):
    """过零率估频（取右声道，加一点去直流/滞回）。"""
    # 取右声道
    xs = [samples[i] for i in range(1, len(samples), 2)]
    if not xs:
        return 0.0
    mean = sum(xs) / len(xs)
    xs = [x - mean for x in xs]
    peak = max(abs(x) for x in xs) or 1
    th = peak * 0.15
    sign = 0
    zc = 0
    for x in xs:
        s = 1 if x > th else (-1 if x < -th else 0)
        if s and sign and s != sign:
            zc += 1
        if s:
            sign = s
    return zc * rate / (2 * len(xs))


def render_case(dll, writes, seconds=1.0):
    h = ctypes.c_void_p(dll.nopna_create(CLK))
    dll.nopna_reset(h)
    for port, reg, val in writes:
        dll.nopna_write(h, port, reg, val)
    n = int(dll.nopna_sample_rate(h) * seconds)
    buf = (ctypes.c_int16 * (2 * n))()
    dll.nopna_generate(h, buf, n)
    dll.nopna_destroy(h)
    return list(buf)


def fm_case(block, fnum, alg=2):
    import json
    t = json.loads((Path(r'D:\gf\pc98-midi-drivers\drivers\ibgm\tables\ibgm_code_tables.json')
                    ).read_text(encoding='utf-8'))
    rec = t['voices'][0]
    w = []
    for i in range(4):
        w.append((0, 0x30 + i * 4, rec[i]))
    for i, tl in enumerate(rec[4:8]):
        w.append((0, 0x40 + i * 4, tl))
    for i in range(16):
        w.append((0, 0x50 + i * 4, rec[8 + i]))
    w.append((0, 0xB0, rec[24] & 0x3F))
    w.append((0, 0xA4, ((fnum >> 8) & 7) | (block << 3)))
    w.append((0, 0xA0, fnum & 0xFF))
    w.append((0, 0x28, 0xF0))
    return w


def ssg_case(tone, vol=15):
    return [(0, 0x00, tone & 0xFF), (0, 0x01, (tone >> 8) & 0x0F),
            (0, 0x08, vol), (0, 0x07, 0xBE)]


def main():
    dll = open_core()
    print('核心采样率: %d Hz' % dll.nopna_sample_rate(ctypes.c_void_p(dll.nopna_create(CLK))))

    for note in (36, 48, 60, 72):
        block = note // 12 - 1
        print('\nMIDI note %d → FM block=%d（驱动算法），fnum=617' % (note, block))
        buf = render_case(dll, fm_case(block, 617))
        f = measure(buf, RATE)
        print('   实测 FM 基频 ≈ %.1f Hz（理论 C4=261.6 的 2^n：%s）'
              % (f, ', '.join('%d× %.1f' % (m, f / m) for m in (1, 2))))

    for note in (60,):
        octv = note // 12
        tone = 7632 >> (octv - 1)
        print('\nMIDI note %d → SSG tone=%d（驱动算法）' % (note, tone))
        buf = render_case(dll, ssg_case(tone))
        f = measure(buf, RATE)
        print('   实测 SSG 基频 ≈ %.1f Hz' % f)


if __name__ == '__main__':
    main()
