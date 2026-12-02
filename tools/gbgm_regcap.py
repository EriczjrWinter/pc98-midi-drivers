# -*- coding: utf-8 -*-
"""抓 GBGM 真驱动的寄存器流（逐 tick），供复刻实现对拍。

    python tools/gbgm_regcap.py <song.mid> [--ticks 20000] [--out PATH] [--save-preamble]

GBGM 装三个向量：INT 52(API) / INT 08(音序器) / INT 14(鼓+扫频+每 tick 引擎)。
所以每 tick 必须同时喂 INT 14 和 INT 08，否则鼓永远不动。

输出 JSON：{preamble:[[reg,val]], writes:[[tick,reg,val]], ticks, pit_div}
"""
import argparse
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'drivers' / 'msdrv' / 'src'))
sys.path.insert(0, str(ROOT / 'tools'))

from _mfd_play import Runner                       # noqa: E402
from _pc98_env import Pc98Env                      # noqa: E402
from exe_load import lin                           # noqa: E402
from unicorn.x86_const import (                    # noqa: E402
    UC_X86_REG_AX, UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_IP,
    UC_X86_REG_SI, UC_X86_REG_SS, UC_X86_REG_SP,
)

PACK = Path(r'D:\GamedataUnpack\hoot20251231\pc98\zavas298.zip')
CS = 0x1010
BUF_SEG = 0x3000
SENT = (0xDEAD, 0x1010)


class Env(Pc98Env, Runner):
    pass


def call_vec(L, vec, ax=0, si=0, ds=None, budget=3_000_000):
    u = L.uc
    raw = bytes(u.mem_read(vec * 4, 4))
    off = raw[0] | (raw[1] << 8)
    seg = raw[2] | (raw[3] << 8)
    if not (seg or off):
        return 'unset'
    ss, sp = u.reg_read(UC_X86_REG_SS), u.reg_read(UC_X86_REG_SP)
    for val in (0x0202, SENT[0], SENT[1]):
        sp = (sp - 2) & 0xFFFF
        u.mem_write(lin(ss, sp), val.to_bytes(2, 'little'))
    u.reg_write(UC_X86_REG_SP, sp)
    u.reg_write(UC_X86_REG_AX, ax)
    u.reg_write(UC_X86_REG_SI, si)
    if ds is not None:
        u.reg_write(UC_X86_REG_DS, ds)
    u.reg_write(UC_X86_REG_CS, seg)
    u.reg_write(UC_X86_REG_IP, off)
    try:
        u.emu_start(lin(seg, off), lin(SENT[0], SENT[1]), 0, budget)
        return None
    except Exception as e:                              # noqa: BLE001
        return str(e)[:80]


def capture(song, max_ticks=20000, verbose=True):
    z = zipfile.ZipFile(PACK)
    vfs = {n.upper(): z.read(n) for n in z.namelist() if not n.endswith('/')}
    tmp = ROOT / 'build' / '_gbgm' / 'GBGM.EXE'
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(vfs['GBGM.EXE'])

    L = Env(str(tmp), vfs, b'', cmdline='-a')
    L.hook_ints()
    L.run(1_500_000)

    # 8253 分频（驱动初始化时编程一次）→ tick 时长
    pit_div = None
    outs = [o for o in L.outs if o[0] == 0x71]
    if len(outs) >= 2:
        lo = next((v for p, v in L.outs if p == 0x71), 0)
        vals = [v for p, v in L.outs if p == 0x71]
        if len(vals) >= 2:
            pit_div = vals[0] | (vals[1] << 8)

    L.uc.mem_write(BUF_SEG * 16, song)
    call_vec(L, 0x52, ax=0x0300)                     # AH=3 复位
    base = len(L.outs)
    call_vec(L, 0x52, ax=0x0204, si=0, ds=BUF_SEG)   # 播放
    def pairs_from(events):
        # outs 是端口写序列 (port, value)；0x188 选寄存器、0x18A 写数据
        cur, out = None, []
        for port, val in events:
            if port == 0x188:
                cur = val
            elif port == 0x18A and cur is not None:
                out.append([cur, val])
        return out

    preamble = pairs_from(L.outs[base:])
    if verbose:
        print('安装写 %d / 前导写 %d / PIT 分频 %s' % (base, len(preamble), pit_div))

    writes = []
    base2 = len(L.outs)
    for i in range(max_ticks):
        # GBGM 把鼓引擎/SSG 扫频挂在 INT 14 上（0x2A51），靠 OPN 状态位 bit0 轮询推进；
        # 每 tick 至少给它一次机会。
        call_vec(L, 0x14, ax=0)
        r = call_vec(L, 0x08, ax=0)
        if r:
            if verbose:
                print('  第 %d 次 INT08 异常：%s' % (i + 1, r))
            break
        for reg, val in pairs_from(L.outs[base2:]):
            writes.extend([i + 1, reg, val])
        base2 = len(L.outs)
    return {'preamble': preamble, 'writes': writes, 'ticks': max_ticks,
            'pit_div': pit_div}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('song')
    ap.add_argument('--ticks', type=int, default=20000)
    ap.add_argument('--out', default=None)
    ap.add_argument('--save-preamble', action='store_true')
    args = ap.parse_args()

    data = Path(args.song).read_bytes()
    d = capture(data, max_ticks=args.ticks)
    if args.out:
        Path(args.out).write_text(json.dumps(d), encoding='utf-8')
        print('→ %s（%d 条写）' % (args.out, len(d['writes']) // 3))
    if args.save_preamble:
        pp = ROOT / 'drivers' / 'gbgm' / 'tables' / 'gbgm_preamble.json'
        pp.write_text(json.dumps({'preamble': d['preamble'], 'pit_div': d['pit_div']},
                                 indent=1), encoding='utf-8')
        print('→ %s（前导 %d 条）' % (pp, len(d['preamble'])))


if __name__ == '__main__':
    main()
