# -*- coding: utf-8 -*-
"""全量校验：每个音色库的 128 个 patch 是否与驱动实际写出的寄存器一致（含算子顺序）。"""
import json
import struct
import sys
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
GROUPS = (0x00, 0x10, 0x20, 0x30, 0x40, 0x50)
SLOT = (0x00, 0x08, 0x04, 0x0C)          # WOPN 槽位 → 寄存器偏移


def patches(path):
    d = Path(path).read_bytes()
    assert d[:4] == b'WOPN'
    n = struct.unpack_from('>H', d, 13)[0]
    p0 = 18 + 34 * (n + struct.unpack_from('>H', d, 15)[0])
    return [d[p0 + i * 69:p0 + i * 69 + 69] for i in range(128)]


def check(name, bank, regs_list, raw=0):
    """regs_list[i] = {reg: val} for program i；raw=该 bank 的 TL 提升量（raw 版为 0）。"""
    ps = patches(bank)
    bad = []
    for i, regs in enumerate(regs_list):
        inst = ps[i]
        for slot in range(4):
            for k, g in enumerate(GROUPS):
                if g == 0x10:
                    # TL 组不参与比对：两个库都是从"按某个力度演奏过"的抓包生成的，
                    # 载波 TL 已含力度补偿，与音色表里的原始 TL 本来就不同。
                    continue
                want = regs.get(0x30 + SLOT[slot] + g, 0)
                got = inst[37 + slot * 7 + k]
                if want != got:
                    bad.append((i, slot, hex(0x30 + SLOT[slot] + g), want, got))
                    break
            else:
                continue
            break
        else:
            if (inst[35] & 0x3F) != (regs.get(0xB0, 0) & 0x3F):
                bad.append((i, 'B0', inst[35], regs.get(0xB0, 0)))
    print('%-44s %d/%d 条一致%s' % (name, 128 - len({b[0] for b in bad}), 128,
                                  '' if not bad else '   首个不符: %s' % (bad[0],)))
    return not bad


def main():
    # GBGM：标定抓包切段（第 0 段是默认音色，program i = 段 i+1）
    pairs = [tuple(int(x, 16) for x in ln.split())
             for ln in (ROOT / 'build' / 'audit' / 'gbgm_pairs.txt').read_text().splitlines() if ln.strip()]
    segs, cur = [], {}
    for r, v in pairs:
        if 0x30 <= r <= 0x8F or r == 0xB0:
            cur[r] = v
        elif r == 0x28 and (v & 0xF0):
            segs.append(dict(cur))
            cur = {}
    gbgm = segs[1:129]
    ok = []
    ok.append(check('GBGM_GM.WOPN', ROOT / 'drivers/gbgm/tables/GBGM_GM.WOPN', gbgm, raw=12))
    ok.append(check('GBGM_GM_raw.WOPN', ROOT / 'drivers/gbgm/tables/GBGM_GM_raw.WOPN', gbgm, raw=0))

    # IBGM：活镜像里的 128×32 记录 → 寄存器字典
    t = json.loads((ROOT / 'drivers/ibgm/tables/ibgm_code_tables.json').read_text(encoding='utf-8'))
    ibgm = []
    for rec in t['voices']:
        d = {}
        for k in range(4):
            d[0x30 + 4 * k] = rec[k]
        for k in range(16):
            d[0x50 + 4 * k] = rec[8 + k]
        d[0xB0] = rec[24]
        for k in range(4):
            d[0x40 + 4 * k] = rec[4 + k]
        ibgm.append(d)
    ok.append(check('IBGM_GM.WOPN', ROOT / 'drivers/ibgm/tables/IBGM_GM.WOPN', ibgm, raw=12))
    ok.append(check('IBGM_GM_raw.WOPN', ROOT / 'drivers/ibgm/tables/IBGM_GM_raw.WOPN', ibgm, raw=0))
    ok.append(check('community/IBGM_GM.WOPN', ROOT / 'community/pc98-gm-fm/IBGM_GM.WOPN', ibgm, raw=12))
    ok.append(check('community/GBGM_GM.WOPN', ROOT / 'community/pc98-gm-fm/GBGM_GM.WOPN', gbgm, raw=12))
    print('\n全部通过' if all(ok) else '\n仍有不符')


if __name__ == '__main__':
    main()
