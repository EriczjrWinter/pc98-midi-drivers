# -*- coding: utf-8 -*-
"""从 GBGM 活镜像导出代码级数据表 → drivers/gbgm/tables/gbgm_code_tables.json

地址来自 docs/GBGM.md §13（2026-12-01 反汇编）。用法：
    python tools/gbgm_extract_tables.py [--out PATH]
"""
import argparse
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'drivers' / 'msdrv' / 'src'))

from _mfd_play import Runner                       # noqa: E402
from _pc98_env import Pc98Env                      # noqa: E402
from exe_load import lin                           # noqa: E402

PACK = Path(r'D:\GamedataUnpack\hoot20251231\pc98\zavas298.zip')
CS = 0x1010


class Env(Pc98Env, Runner):
    pass


def live_image():
    z = zipfile.ZipFile(PACK)
    vfs = {n.upper(): z.read(n) for n in z.namelist() if not n.endswith('/')}
    tmp = ROOT / 'build' / '_gbgm' / 'GBGM.EXE'
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(vfs['GBGM.EXE'])
    L = Env(str(tmp), vfs, b'', cmdline='-a')
    L.hook_ints()
    L.run(1_500_000)
    size = L.mz['size'] - L.mz['hdr']
    return bytes(L.uc.mem_read(lin(CS, 0), size))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=None)
    args = ap.parse_args()

    d = live_image()

    def w(a):
        return d[a] | (d[a + 1] << 8)

    def words(a, n):
        return [w(a + 2 * i) for i in range(n)]

    def bytes_(a, n):
        return list(d[a:a + n])

    # 音色表：128 × 32 B @0x0DE0
    voices = [bytes_(0x0DE0 + 32 * i, 32) for i in range(128)]

    # 音高：基址表 + 一个八度的数据
    fm_base = words(0x241B, 12)
    ssg_base = words(0x227B, 12)
    fm_data_start = fm_base[0]
    ssg_data_start = ssg_base[0]

    # 鼓：16 项 × 4 B（指针 word + id + 优先级），参数流在指针处
    drums = []
    streams = {}
    for i in range(16):
        a = 0x27F5 + 4 * i
        ptr = w(a)
        ent = {'note': 35 + i, 'stream': ptr, 'id': d[a + 2], 'priority': d[a + 3]}
        drums.append(ent)
        streams[ptr] = bytes_(ptr, 64)

    out = {
        '_meta': {
            'source': 'zavas298 / GBGM.EXE（-a 装完的活镜像）',
            'generator': 'tools/gbgm_extract_tables.py',
            'spec': 'drivers/gbgm/docs/GBGM.md §13',
            'tables_at': {
                'voices': '0x0DE0', 'fm_pitch_base': '0x241B', 'fm_pitch_data': '0x%04X' % fm_data_start,
                'carrier_mask': '0x2413', 'vibrato': '0x219B', 'ssg_bitmap': '0x226B', 'ssg_pitch_base': '0x227B',
                'ssg_pitch_data': '0x%04X' % ssg_data_start, 'drums': '0x27F5',
            },
        },
        'voices': voices,
        # 音高基址存成相对数据区起点的偏移（和 IBGM 那套一致）
        'fm_pitch_base': [x - fm_data_start for x in fm_base],
        'fm_pitch': words(fm_data_start, 384),      # 0x300 B = 12 × 32 word
        'ssg_pitch_base': [x - ssg_data_start for x in ssg_base],
        'ssg_pitch': words(ssg_data_start, 192),    # 0x180 B = 12 × 16 word
        'carrier_mask': bytes_(0x2413, 8),
        'vibrato': bytes_(0x219B, 12),          # 与 IBGM 的 0x1E48 逐字节相同
        'ssg_decay_bitmap': bytes_(0x226B, 16),  # 按 program>>3 / bit 0x80>>(p&7)
        'drums': drums,
        'drum_streams': {str(k): v for k, v in streams.items()},
    }

    problems = []
    if out['carrier_mask'] != [0x08, 0x08, 0x08, 0x08, 0x0C, 0x0E, 0x0E, 0x0F]:
        problems.append('载波掩码异常：%s' % ' '.join('%02X' % b for b in out['carrier_mask']))
    if not all(out['fm_pitch'][i] <= out['fm_pitch'][i + 1] for i in range(len(out['fm_pitch']) - 1)):
        problems.append('FM 音高表不单调')
    if not all(out['ssg_pitch'][i] >= out['ssg_pitch'][i + 1] for i in range(len(out['ssg_pitch']) - 1)):
        problems.append('SSG 音高表不单调')
    if len({tuple(v) for v in voices}) < 100:
        problems.append('音色表去重后只有 %d 条' % len({tuple(v) for v in voices}))

    dst = Path(args.out) if args.out else (ROOT / 'drivers' / 'gbgm' / 'tables' / 'gbgm_code_tables.json')
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(out, indent=1), encoding='utf-8')
    print('导出 %s' % dst)
    print('  音色 %d 条（去重 %d）  FM 音高 %d 项  SSG 音高 %d 项  鼓 %d 面'
          % (len(voices), len({tuple(v) for v in voices}), len(out['fm_pitch']),
             len(out['ssg_pitch']), len(drums)))
    print('  FM 音高首值 %s   SSG 音高首值 %s'
          % (out['fm_pitch'][:3], out['ssg_pitch'][:3]))
    if problems:
        for p in problems:
            print('  [疑点] %s' % p)
    else:
        print('  自检通过')


if __name__ == '__main__':
    main()
