# -*- coding: utf-8 -*-
"""IBGM GM 标定底座（可重跑）。

用法：
    python tools/ibgm_cal.py gm_probe_128.mid --calls 4000
    python tools/ibgm_cal.py gm_probe_drum.mid --calls 4000

原理：
    _mfd_play.Runner 起 IBGM.EXE（-F 探针）→ 反复调 1010:3261（音乐处理）推进 tick
    → 抓 OPNA 0x188/0x18A 写入 → 按 program change 切段 → 每段 = 该 GM 程序的 FM 参数。

产物：
    build/_ibgm/cal_<探针>.json   {writes:[[reg,val]...], segs:[{program, params:{reg:val}}...]}
"""
import argparse
import collections
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'build'))
sys.path.insert(0, os.path.join(HERE, '..', 'drivers', 'msdrv', 'src'))

import exe_load                                        # noqa: E402
from _mfd_play import Runner                           # noqa: E402
from unicorn.x86_const import *                        # noqa: E402,F403

ROOT = os.environ.get('HOOT_PC98', r'D:\GamedataUnpack\hoot20251231\pc98')
PACK = os.environ.get('IBGM_PACK', 'photog_98')
ENTRY = 0x3261


def call(L, seg, off, budget=120_000):
    u = L.uc
    ss = u.reg_read(UC_X86_REG_SS)
    sp = u.reg_read(UC_X86_REG_SP)
    ret = 0x7E00
    for val in (0x0202, seg, ret):
        sp = (sp - 2) & 0xFFFF
        u.mem_write(exe_load.lin(ss, sp), val.to_bytes(2, 'little'))
    u.reg_write(UC_X86_REG_SP, sp)
    u.reg_write(UC_X86_REG_CS, seg)
    u.reg_write(UC_X86_REG_IP, off)
    try:
        u.emu_start(exe_load.lin(seg, off), exe_load.lin(ss, ret), 0, budget)
        return None
    except Exception as e:                               # noqa: BLE001
        return str(e)[:70]


def pairs_since(L, since):
    out = []
    sel = None
    for port, v in L.outs[since:]:
        if port == 0x188:
            sel = v
        elif port == 0x18A and sel is not None:
            out.append((sel, v))
            sel = None
    return out


def bands(pairs):
    c = collections.Counter()
    for r, _v in pairs:
        if 0x30 <= r <= 0x8F:
            c['tone'] += 1
        elif 0xA0 <= r <= 0xB7:
            c['freq'] += 1
        elif r == 0x28:
            c['keyon'] += 1
        elif r <= 0x0F:
            c['ssg'] += 1
        elif 0x10 <= r <= 0x1F:
            c['rhy'] += 1
        else:
            c['other'] += 1
    return dict(c)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('probe')
    ap.add_argument('--calls', type=int, default=4000)
    ap.add_argument('--pack', default=PACK)
    ap.add_argument('--entry', default=None, help='音乐处理入口（各 build 不同）')
    ap.add_argument('--out', default=None, help='输出 json 路径')
    args = ap.parse_args()
    entry = int(args.entry, 0) if args.entry else ENTRY

    probe_path = args.probe if os.path.exists(args.probe) else os.path.join(HERE, '..', 'build',
                                                                            'probe', args.probe)
    probe = open(probe_path, 'rb').read()
    probe_name = os.path.basename(probe_path).upper()
    with zipfile.ZipFile(os.path.join(ROOT, args.pack + '.zip')) as z:
        vfs = {n.upper(): z.read(n) for n in z.namelist() if not n.endswith('/')}
    vfs[probe_name] = probe
    tmp = os.path.join(HERE, '..', 'build', '_ibgm')
    os.makedirs(tmp, exist_ok=True)
    exe = os.path.join(tmp, 'IBGM.EXE')
    open(exe, 'wb').write(vfs['IBGM.EXE'])

    L = Runner(exe, vfs, b'', cmdline='-F ' + probe_name)
    L.hook_ints()
    try:
        L.run(4_000_000)
    except Exception as e:                               # noqa: BLE001
        print('启动异常:', str(e)[:90])
    base = len(L.outs)
    calls = 0
    for i in range(args.calls):
        if call(L, 0x1010, entry):
            print('第 %d 次调用崩' % (i + 1))
            break
        calls += 1
    pr = pairs_since(L, base)
    print('%s: 调用 %d 次，写入 %d 条 %s' % (probe_name, calls, len(pr), bands(pr)))

    # 按 key-on 切段，记录每段之前的音色写入
    segs = []
    cur = {}
    for r, v in pr:
        if 0x30 <= r <= 0x8F:
            cur[r] = v
        elif r == 0x28:
            segs.append({'tone': dict(sorted(cur.items())), 'keyon': v})
            cur = {}
    out = args.out or os.path.join(tmp, 'cal_%s.json' % probe_name.replace('.MID', '').lower())
    # 注意：以前这里把 writes 截断到 60000 条、segs 截断到 400 段，导致鼓多的曲子
    # （写入能到 6 万+）统计不全——RHY 写入被截掉过。现在全量落盘。
    json.dump({'probe': probe_name, 'calls': calls, 'writes': pr,
               'segs': segs, 'bands': bands(pr)},
              open(out, 'w', encoding='utf-8'), ensure_ascii=False)
    if len(pr) > 60000:
        print('注意：本次写入 %d 条，已全量落盘（旧版会截断到 60000）' % len(pr))
    print('段数（按 key-on 切）: %d，写入 %s' % (len(segs), out))
    if segs:
        s = segs[0]
        print('第 1 段音色寄存器 %d 个，例: %s' % (len(s['tone']),
                                              list(s['tone'].items())[:6]))


if __name__ == '__main__':
    main()
