# -*- coding: utf-8 -*-
"""拆 GBGM 的 ch9（SSG 鼓）参数表。

关键：**必须逐音独立跑**。把多个鼓音塞进同一个 probe 会让驱动的 SMF 解析错位
（每加一个音就崩一次 delta，读到 6 万多的假间隔）。

做法：每个 drum note 单独一次「装 TSR → 放一个音 → 推 tick」，
抓 SSG 寄存器（reg<=0x0F），丢掉曲终后每 tick 刷的 `0A=00`。

输出：drivers/gbgm/tables/drum_ssg_map.json
"""
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'build'))

import importlib.util                                   # noqa: E402
spec = importlib.util.spec_from_file_location('g', str(HERE / 'gbgm_cal.py'))
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

import json                                             # noqa: E402
import struct                                           # noqa: E402

NOTES = list(range(35, 82))
TICKS = 1200


def one(note):
    real = Path(r'D:\gf\pc98-midi-drivers\dump\glodia\zavas298\Z1BG05.MID').read_bytes()
    prefix = real[:0xA0]
    ev = bytearray([0x00, 0x99, note, 100, 0x00, 0x89, note, 0x00, 0x60,
                    0x00, 0xFF, 0x2F, 0x00])
    probe = bytearray(prefix)
    struct.pack_into('>I', probe, 0x12, len(ev))
    probe += ev

    z = zipfile.ZipFile(g.PACK)
    vfs = {n.upper(): z.read(n) for n in z.namelist() if not n.endswith('/')}
    tmp = HERE / '_gbgm' / 'GBGM.EXE'
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(vfs['GBGM.EXE'])
    L = g.PitRunner(str(tmp), vfs, b'', cmdline='-a', step_div=8)
    L.hook_ints()
    L.run(6_000_000)
    L.uc.mem_write(g.lin(g.BUF_SEG, 0), bytes(probe))
    g.call_vec(L, 0x52, ax=0x0300)
    g.call_vec(L, 0x52, ax=0x0204, si=0, ds=g.BUF_SEG)
    base = len(L.outs)
    for _ in range(TICKS):
        g.call_vec(L, 0x08, ax=0)

    sel, pairs = None, []
    for port, v in L.outs[base:]:
        if port == 0x188:
            sel = v
        elif port == 0x18A and sel is not None:
            if sel <= 0x0F:
                pairs.append((sel, v))
            sel = None
    # 曲终后每 tick 刷 0x0A=00；去掉尾部重复的 0x0A
    while pairs and pairs[-1][0] == 0x0A:
        pairs.pop()
    return pairs


def main():
    out = {'_meta': {
        'source': 'zavas298 / GBGM.EXE，INT 52h 播放 + INT 08h 推进，ch9 逐音**独立进程**敲击',
        'method': 'tools/gbgm_drum_table.py（每音一次独立运行，%d tick；多个音塞进同一 probe 会让解析错位）' % TICKS,
        'notes_probed': [NOTES[0], NOTES[-1]],
        'regs': {
            'tone': '0x00/0x01（lo/hi，SSG 通道 A 音高）',
            'noise': '0x06（噪声频率）',
            'mixer': '0x07（低有效：位 1=关 / 0=开；bit3=noise A，bit0-2=tone A/B/C）',
            'vol': '0x08（通道 A 音量）',
            'env': '0x0B/0x0C（包络周期）',
            'shape': '0x0D（包络形状）',
        },
    }}
    silent, got = [], 0
    for n in NOTES:
        p = one(n)
        if not any(r in (0x00, 0x01, 0x07) for r, _ in p):
            out[str(n)] = None
            silent.append(n)
            print('note %2d: 无输出' % n)
            continue
        entry = {}
        for r, v in p:
            entry['%02X' % r] = v
        out[str(n)] = entry
        got += 1
        print('note %2d: %s' % (n, ' '.join('%02X=%02X' % x for x in p)))

    out['_meta']['mapped'] = got
    out['_meta']['silent'] = silent
    dst = ROOT / 'drivers' / 'gbgm' / 'tables' / 'drum_ssg_map.json'
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    print('\n%d / %d 个音有参数 → %s' % (got, len(NOTES), dst.name))
    if silent:
        print('静音:', silent)


if __name__ == '__main__':
    main()
