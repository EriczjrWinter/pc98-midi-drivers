# -*- coding: utf-8 -*-
"""IBGM 标定抓包 → WOPN。

用法：
    python cal_to_wopn.py                          # 用 photog_98 的标定 → IBGM_GM.WOPN
    python cal_to_wopn.py --pack ryouki_98 --out x.wopn
    python cal_to_wopn.py --check                  # 只比对 5 个 build 的标定是否一致

流程：
  1. 按 key-on（0x28 且高 4 位非零）切段 → 每段 = 一个 GM program 的 FM 参数
     （注意：key-off 也写 0x28 且值为 0x00，不能当分段边界）
  2. 收 0x30-0x8F 与 0xB0（alg/fb）。gm_patch_table.json 里没有 0xB0，只能用原始抓包。
  3. 电平：按载波振幅之和反算提升量，封顶 +9 dB；四算子等量位移（调制深度不变）
  4. 打击乐：整块拷 fmmidi.wopn 的鼓库（WOPN 之间可直接字节对拷）

注：IBGM 系这 5 个 build 的运行时表逐字段完全相同（--check 可复核），
所以成品只有一份 IBGM_GM.WOPN。
"""
import argparse
import json
import math
import struct
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
CAL_DIR = ROOT / 'build' / '_ibgm'
OUT_DIR = ROOT / 'drivers' / 'ibgm' / 'tables'
DRUMS = Path(r'D:\Foobar2000\soundfont\fmmidi.wopn')

TARGET_SUM = 0.90
MAX_BOOST_DB = 9.0
PACKS = ['photog_98', 'ryouki_98', 'ryouki2_98', 'striders_98', 'sinwaden_98']
REGS = [0x30 + o for o in (0, 4, 8, 12)] + [0x40 + o for o in (0, 4, 8, 12)] + \
       [0x50 + o for o in (0, 4, 8, 12)] + [0x60 + o for o in (0, 4, 8, 12)] + \
       [0x70 + o for o in (0, 4, 8, 12)] + [0x80 + o for o in (0, 4, 8, 12)] + [0xB0]


def carriers(alg):
    if alg <= 3:
        return [3]                      # 串行：只有 OP4
    if alg == 4:
        return [2, 3]                   # 两个 2-op 堆
    if alg in (5, 6):
        return [1, 2, 3]
    return [0, 1, 2, 3]                 # alg 7 全加


def segments(pack):
    j = json.loads((CAL_DIR / ('cal_%s.json' % pack)).read_text(encoding='utf-8'))
    segs, cur = [], {}
    for r, v in j['writes']:
        if 0x30 <= r <= 0x8F or 0xB0 <= r <= 0xB7:
            cur[r] = v
        elif r == 0x28 and (v & 0xF0):
            segs.append(dict(cur))
            cur = {}
    return segs


def perc_off(d):
    mel = struct.unpack_from('>H', d, 13)[0]
    return 18 + 34 * (mel + struct.unpack_from('>H', d, 15)[0]) + 69 * 128 * mel


def build_inst(p, s):
    b = bytearray(69)
    nm = ('%d' % p).encode('ascii')
    b[0:len(nm)] = nm
    struct.pack_into('>h', b, 32, 0)
    b[34] = 0
    b[35] = s.get(0xB0, 0)
    b[36] = 0
    # ★ 算子顺序：驱动的寄存器顺序是 0x30,0x34,0x38,0x3C = **OP1,OP3,OP2,OP4**，
    #   而 WOPN 的槽位顺序是 OP1,OP2,OP3,OP4 —— 必须把 OP2/OP3 换回来。
    #   （2026-12-01 修：之前按寄存器序直接写，两个中间算子被对调，音色是错的。）
    for slot, off in enumerate((0x00, 0x08, 0x04, 0x0C)):
        base = 0x30 + off
        for k, delta in enumerate((0x00, 0x10, 0x20, 0x30, 0x40, 0x50)):
            b[37 + slot * 7 + k] = s.get(base + delta, 0)
        b[37 + slot * 7 + 6] = 0                               # SSG-EG（抓不到）
    struct.pack_into('>H', b, 65, 1)     # 必须非零，否则 v2 判为空乐器
    struct.pack_into('>H', b, 67, 1)
    return b


def check():
    base = segments(PACKS[0])[:128]
    print('以 %s 为基准，逐字段比对（%d 字段）:' % (PACKS[0], 128 * len(REGS)))
    for pack in PACKS[1:]:
        segs = segments(pack)[:128]
        diff = sum(1 for p in range(128) for r in REGS
                   if base[p].get(r, 0) != segs[p].get(r, 0))
        print('  %-12s %4d 处不同' % (pack, diff))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pack', default='photog_98', help='用哪个 build 的标定（默认 photog_98）')
    ap.add_argument('--out', default='IBGM_GM.WOPN')
    ap.add_argument('--check', action='store_true', help='只比对各 build 标定是否一致')
    ap.add_argument('--raw', action='store_true', help='不做电平归一（生成 *_raw 版）')
    a = ap.parse_args()
    if a.check:
        check()
        return

    segs = segments(a.pack)
    if len(segs) < 128:
        raise SystemExit('%s 只切出 %d 段，不够 128' % (a.pack, len(segs)))

    out = bytearray()
    out += b'WOPN2-B2NK\x00'
    out += struct.pack('<H', 2)
    out += struct.pack('>H', 1)
    out += struct.pack('>H', 1)
    out += bytes([(1 << 4) | 0])                     # chip = OPNA, lfo = 0
    out += b'IBGM GM (OPNA)'.ljust(32, b'\x00') + bytes([0, 0])
    out += b'(fmmidi drums)'.ljust(32, b'\x00') + bytes([0, 0])

    boosts = {}
    for p in range(128):
        s = dict(segs[p])
        alg = s.get(0xB0, 0) & 7
        tl = [s.get(0x40 + o, 0) for o in (0, 4, 8, 12)]
        amp = sum(10 ** (-tl[c] * 0.75 / 20.0) for c in carriers(alg))
        shift = 0 if a.raw else (
            max(0, int(round(min(MAX_BOOST_DB, 20 * math.log10(TARGET_SUM / amp)) / 0.75)))
            if amp else 0)
        for o in (0, 4, 8, 12):
            if 0x40 + o in s:
                s[0x40 + o] = max(0, s[0x40 + o] - shift)
        boosts[shift] = boosts.get(shift, 0) + 1
        out += build_inst(p, s)

    drums = DRUMS.read_bytes()
    dp = perc_off(drums)
    for i in range(128):
        q = dp + i * 69
        inst = bytearray(drums[q:q + 69])
        don, doff = struct.unpack_from('>H', inst, 65)[0], struct.unpack_from('>H', inst, 67)[0]
        if don == 0 and doff == 0:
            inst = bytearray(69)
        else:
            inst[0:32] = ('DR%d' % i).encode('ascii').ljust(32, b'\x00')
        out += inst

    dst = OUT_DIR / a.out
    dst.write_bytes(bytes(out))
    print('%s → %s  %d 字节（TL 提升分布 %s）'
          % (a.pack, dst.name, len(out), dict(sorted(boosts.items()))))


if __name__ == '__main__':
    main()
