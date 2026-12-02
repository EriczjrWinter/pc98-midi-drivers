# -*- coding: utf-8 -*-
"""校验：把驱动实际写出的音色（按 note-on 切段）与导出的 voices 表逐条对齐比对。

    python tools/gbgm_check_voices.py
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'drivers' / 'gbgm'))

import gbgm_regcap as regcap
import gbgm as impl

PAIRS = ROOT / 'build' / 'audit' / 'gbgm_pairs.txt'
VOICE_REGS = list(range(0x30, 0x40)) + list(range(0x50, 0x90)) + [0xB0]


def segments_from_pairs():
    """把 4264 行 (reg val) 按 note-on（0x28 且高半字节 F）切段。"""
    segs, cur = [], []
    for line in PAIRS.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        r, v = line.split()
        reg, val = int(r, 16), int(v, 16)
        if reg == 0x28 and (val & 0xF0) == 0xF0:
            if cur:
                segs.append(cur)
            cur = []
        else:
            cur.append((reg, val))
    if cur:
        segs.append(cur)
    return segs


def main():
    segs = segments_from_pairs()
    print('切出 %d 段（第 0 段 = 没收到 PC 时的默认音色）' % len(segs))

    t = json.loads((ROOT / 'drivers' / 'gbgm' / 'tables' / 'gbgm_code_tables.json')
                   .read_text(encoding='utf-8'))
    voices = t['voices']

    def regs_of(rec):
        out = {}
        for k in range(4):
            out[0x30 + 4 * k] = rec[k]
        for k in range(16):
            out[0x50 + 4 * k] = rec[8 + k]
        out[0xB0] = rec[24] & 0x3F
        return out

    # 用"是否与表里某条完全相同"来定位这段属于哪个 program
    by_rec = {}
    for i, rec in enumerate(voices):
        key = tuple(sorted(regs_of(rec).items()))
        by_rec.setdefault(key, []).append(i)

    hit = miss = 0
    unknown = []
    for idx, seg in enumerate(segs[:130]):
        got = {r: v for r, v in seg if r in VOICE_REGS}
        # 去掉驱动对载波做的力度补偿：只比 0x30-0x3C / 0x50-0x7C / 0xB0（TL 区 0x40-0x4C 不比）
        sub = {r: v for r, v in got.items() if not (0x40 <= r <= 0x4C)}
        key = tuple(sorted(sub.items()))
        cand = by_rec.get(key)
        if cand:
            hit += 1
            if idx < 4 or idx > 126:
                print('  seg %3d → program %s' % (idx, cand))
        else:
            miss += 1
            if len(unknown) < 3:
                unknown.append((idx, sub))
    print('完全命中 %d 段 / 未命中 %d 段' % (hit, miss))
    for idx, sub in unknown:
        print('  未命中 seg %d：%s' % (idx, ' '.join('%02X=%02X' % kv for kv in sorted(sub.items())[:8])))


if __name__ == '__main__':
    main()
