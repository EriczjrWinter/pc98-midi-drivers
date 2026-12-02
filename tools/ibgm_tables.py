# -*- coding: utf-8 -*-
"""从 IBGM 活镜像里读出各个数据表，按用途打印。

表的位置来自反汇编（tools/ibgm_disasm.py 的产物 + 代码里的立即数）：
  0x0E00  128 × 32B 音色表（program → FM 参数；0x2A97 处 si = 0xE00 + prog*32）
  0x1E58  9 × 0x16B 通道状态表（运行时，不在文件里）
  0x1F4C  RHY 鼓映射表（note 0x23+ → word: bh&0x3F=触发掩码, bl=音量寄存器）
  0x1F7C  16 word：SSG 音高基址表（按半音）
  0x2114  8B：载波/调制算子掩码表（按 0xB0&7 索引）
  0x211C  16 word：FM 音高基址表（按半音）
  0x24F6  SSG 鼓兜底表（note 35-50，4B/项）
"""
import sys
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
IMG = ROOT / 'build' / '_ibgm' / 'ibgm_live.bin'


def main():
    d = IMG.read_bytes()
    print('镜像 %d 字节' % len(d))

    def w(a):
        return d[a] | (d[a + 1] << 8)

    def dump(label, a, n, fmt='%02X'):
        print('\n=== %s @%04X (%d) ===' % (label, a, n))
        vals = [d[a + i] for i in range(n)]
        for i in range(0, n, 16):
            print('%04X: %s' % (a + i, ' '.join('%02X' % v for v in vals[i:i + 16])))

    print('\n=== 音色表 0xE00 前 3 条（32B/条） ===')
    for prog in (0, 1, 5):
        rec = d[0xE00 + prog * 32: 0xE00 + prog * 32 + 32]
        print('prog %3d: %s' % (prog, ' '.join('%02X' % b for b in rec)))

    print('\n=== 0x10F0（文档说的静态表偏移）前 2 条 ===')
    for prog in (0, 1):
        rec = d[0x10F0 + prog * 32: 0x10F0 + prog * 32 + 32]
        print('@%04X: %s' % (0x10F0 + prog * 32, ' '.join('%02X' % b for b in rec)))

    print('\n=== 0x2114 算子掩码（8 字节）===')
    print(' '.join('%02X' % d[0x2114 + i] for i in range(8)))

    print('\n=== 0x211C FM 音高基址（16 word）===')
    print(' '.join('%04X' % w(0x211C + 2 * i) for i in range(16)))

    print('\n=== 0x1F7C SSG 音高基址（16 word）===')
    print(' '.join('%04X' % w(0x1F7C + 2 * i) for i in range(16)))

    print('\n=== 0x1F4C RHY 鼓映射：note 35..50（字）===')
    for n in range(35, 51):
        addr = 0x1F4C + (n - 35) * 2
        v = w(addr)
        print('  note %2d @%04X = %04X  bh&0x3F=%02X  reg(bl)=%02X  bh&0xC0=%02X'
              % (n, addr, v, (v >> 8) & 0x3F, v & 0xFF, (v >> 8) & 0xC0))

    print('\n=== 0x24F6 SSG 鼓兜底表：note 35..50（4B/项: 指针 word + al/ah）===')
    for n in range(35, 51):
        a = 0x24F6 + (n - 35) * 4
        ptr, b2, b3 = w(a), d[a + 2], d[a + 3]
        print('  note %2d @%04X ptr=%04X id=%02X prio=%02X' % (n, a, ptr, b2, b3))

    print('\n=== 0x21B4 FM 音高表前 40 word ===')
    print(' '.join('%04X' % w(0x21B4 + 2 * i) for i in range(40)))

    print('\n=== 0x1F94 SSG 音高表前 40 word ===')
    print(' '.join('%04X' % w(0x1F94 + 2 * i) for i in range(40)))


if __name__ == '__main__':
    main()
