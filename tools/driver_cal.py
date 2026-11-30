# -*- coding: utf-8 -*-
"""通用驱动标定：把探针喂给任意 PC-98 MIDI 驱动，抓 OPNA 端口写入。

和 tools/ibgm_cal.py 的区别：
  * --exe 指定驱动文件名（IBGM 系是 IBGM.EXE，GBGM 是 GBGM.EXE）
  * --cmdline 自定义命令行（各驱动的播放选项不同）
  * --entry 可选：给了就反复调该入口推动 tick；不给就靠它自己跑

用法：
  python driver_cal.py --pack zavas298 --exe GBGM.EXE --cmdline "-F GM_PROBE_128.MID" --steps 4000000
"""
import argparse
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'build'))
sys.path.insert(0, os.path.join(HERE, '..', 'drivers', 'msdrv', 'src'))
sys.path.insert(0, os.path.join(HERE, '..', 'tools'))

import exe_load                                     # noqa: E402
from _mfd_play import Runner                        # noqa: E402
from unicorn.x86_const import UC_X86_REG_SS, UC_X86_REG_SP, UC_X86_REG_CS, UC_X86_REG_IP  # noqa: E402

ROOT = os.environ.get('HOOT_PC98', r'D:\GamedataUnpack\hoot20251231\pc98')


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
    except Exception as e:                          # noqa: BLE001
        return str(e)[:80]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pack', required=True)
    ap.add_argument('--exe', required=True)
    ap.add_argument('--probe', default='gm_probe_128.mid')
    ap.add_argument('--cmdline', default=None)
    ap.add_argument('--steps', type=int, default=4_000_000)
    ap.add_argument('--entry', default=None)
    ap.add_argument('--calls', type=int, default=4000)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()

    probe = os.path.join(HERE, '..', 'build', 'probe', a.probe)
    pdata = open(probe, 'rb').read()
    pname = os.path.basename(probe).upper()

    with zipfile.ZipFile(os.path.join(ROOT, a.pack + '.zip')) as z:
        vfs = {n.upper(): z.read(n) for n in z.namelist() if not n.endswith('/')}
    vfs[pname] = pdata
    if a.exe.upper() not in vfs:
        print('包里没有 %s，只有: %s' % (a.exe, sorted(vfs)[:12]))
        return 2

    tmp = os.path.join(HERE, '..', 'build', '_ibgm')
    os.makedirs(tmp, exist_ok=True)
    exe = os.path.join(tmp, a.exe)
    open(exe, 'wb').write(vfs[a.exe.upper()])

    cmdline = a.cmdline if a.cmdline is not None else ('-F ' + pname)
    cmdline = cmdline.replace('$PROBE', pname)
    L = Runner(exe, vfs, b'', cmdline=cmdline)
    L.hook_ints()
    try:
        L.run(a.steps)
    except Exception as e:                          # noqa: BLE001
        print('启动/运行异常:', str(e)[:120])
    base = len(L.outs)
    print('命令行 %r → 已抓 %d 条端口写入' % (cmdline, base))

    if a.entry:
        seg, off = a.entry.split(':')
        n = 0
        for i in range(a.calls):
            if call(L, int(seg, 16), int(off, 16)):
                print('第 %d 次调用崩' % (i + 1))
                break
            n += 1
        print('入口调用 %d 次' % n)

    pairs, sel = [], None
    for port, v in L.outs:
        if port == 0x188:
            sel = v
        elif port == 0x18A and sel is not None:
            pairs.append((sel, v)); sel = None
    from collections import Counter
    c = Counter()
    for r, _ in pairs:
        if 0x30 <= r <= 0x8F: c['tone'] += 1
        elif 0xA0 <= r <= 0xB7: c['freq'] += 1
        elif r == 0x28: c['keyon'] += 1
        elif r <= 0x0F: c['ssg'] += 1
        elif 0x10 <= r <= 0x1F: c['rhy'] += 1
        else: c['other'] += 1
    print('寄存器分布:', dict(c))
    json.dump({'cmdline': cmdline, 'writes': pairs[:60000], 'bands': dict(c)},
              open(a.out, 'w', encoding='utf-8'), ensure_ascii=False)
    print('写入', a.out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
