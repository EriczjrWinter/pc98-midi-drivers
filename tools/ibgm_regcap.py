# -*- coding: utf-8 -*-
"""抓 IBGM 驱动自己的 OPNA 寄存器写流，**带真实时间轴**。

和 ibgm_render.py 旧版的区别：不再假设固定 tick 频率。
时序按反汇编结论（docs/IBGM-CODE.md §4，模式 A）算：

    1 次 INT 08 = 1 个 MIDI tick
    每个 MIDI tick 的时长 = 8253 分频值 / 1_996_800 秒
    分频值 = (tempo24 // (0x20 × division)) × 0x41        ← 0x36F3-0x3714

另外按 60.1 Hz 插 INT 14（FM Timer A 中断，驱动用它做颤音/SSG 衰减）。

用法：
    python tools/ibgm_regcap.py <song.mid> [--out build/_ibgm/cap.json] [--max-ticks N]
产物 JSON：
    {"song": ..., "writes": [[t, port, reg, val], ...], "init": [...], "stats": {...}}
"""
import argparse
import json
import struct
import sys
import zipfile
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'drivers' / 'msdrv' / 'src'))

from _mfd_play import Runner                       # noqa: E402
from _pc98_env import Pc98Env                      # noqa: E402
from exe_load import lin                           # noqa: E402
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_SI, UC_X86_REG_DS,   # noqa: E402
                               UC_X86_REG_SS, UC_X86_REG_SP, UC_X86_REG_CS, UC_X86_REG_IP)

CS_SEG = 0x1010
BUF_SEG = 0x8000
RET = (0x7F00, 0x0100)
CLOCK_8253 = 1_996_800
INT14_HZ = 8_000_000 / ((1024 - 100) * 144)        # HOOT ssFMTimer 模型 → 60.1 Hz


class Env(Pc98Env, Runner):
    pass


class EnvNoRhy(Env):
    """没有 RHY 的机器（能力位 bit3 = 0）→ 驱动退回 SSG 鼓路径。"""
    rhyless = True

    def _on_in(self, uc, port, size, user):
        if (port & 0xFFFF) == 0x18A and getattr(self, 'last_188', 0) == 0xFF:
            self._env_note('0x18A-norhY')
            return 0                     # 读 OPNA 寄存器 0xFF 得不到 1 → 判成无 RHY
        return super()._on_in(uc, port, size, user)


def call_int(L, vec, ax=0, si=0, ds=None, budget=4_000_000):
    u = L.uc
    raw = bytes(u.mem_read(vec * 4, 4))
    ip, cs = raw[0] | (raw[1] << 8), raw[2] | (raw[3] << 8)
    if not (cs or ip):
        return 'vec unset'
    ss, sp = u.reg_read(UC_X86_REG_SS), u.reg_read(UC_X86_REG_SP)
    for val in (0x0202, RET[0], RET[1]):
        sp = (sp - 2) & 0xFFFF
        u.mem_write(lin(ss, sp), val.to_bytes(2, 'little'))
    u.reg_write(UC_X86_REG_SP, sp)
    u.reg_write(UC_X86_REG_AX, ax)
    u.reg_write(UC_X86_REG_SI, si)
    if ds is not None:
        u.reg_write(UC_X86_REG_DS, ds)
    u.reg_write(UC_X86_REG_CS, cs)
    u.reg_write(UC_X86_REG_IP, ip)
    try:
        u.emu_start(lin(cs, ip), lin(RET[0], RET[1]), 0, budget)
        return None
    except Exception as e:                        # noqa: BLE001
        return str(e)[:60]


# ---------- SMF：只用 tempo map 和 div（时间轴） ----------

def read_vlq(d, i):
    v = 0
    while True:
        b = d[i]
        i += 1
        v = (v << 7) | (b & 0x7F)
        if not b & 0x80:
            return v, i


def smf_tempo_map(data):
    """返回 (division, [(tick, tempo_us), ...])。"""
    if data[:4] != b'MThd':
        raise ValueError('不是 SMF')
    _, fmt, ntrk, div = struct.unpack_from('>IHHH', data, 4)
    pos = 8 + struct.unpack_from('>I', data, 4)[0] if False else 14
    tempos = []
    for _ in range(ntrk):
        while data[pos:pos + 4] != b'MTrk':
            pos += 1
        ln = struct.unpack_from('>I', data, pos + 4)[0]
        end = pos + 8 + ln
        i = pos + 8
        tick = 0
        run = 0
        while i < end:
            d, i = read_vlq(data, i)
            tick += d
            st = data[i]
            if st < 0x80:
                st = run
            else:
                i += 1
            if st == 0xFF:
                mt = data[i]
                i += 1
                l, i = read_vlq(data, i)
                if mt == 0x51 and l == 3:
                    tempos.append((tick, (data[i] << 16) | (data[i + 1] << 8) | data[i + 2]))
                i += l
            elif st in (0xF0, 0xF7):
                l, i = read_vlq(data, i)
                i += l
            else:
                run = st
                hi = st & 0xF0
                i += 1 if hi in (0xC0, 0xD0) else 2
        pos = end
    tempos.sort()
    if not tempos or tempos[0][0] != 0:
        tempos.insert(0, (0, 500000))
    return div & 0x7FFF, tempos


def divisor(tempo, div):
    """驱动的 8253 分频值（0x36C8 那段）。"""
    v = tempo // (0x20 * div) * 0x41
    return 0xFFFF if v > 0xFFFF else (v or 1)


def tick_times(div, tempos, n):
    """每个 MIDI tick 的绝对秒数（n 个）。"""
    out = [0.0] * n
    t = 0.0
    for k, (tk, tempo) in enumerate(tempos):
        end = tempos[k + 1][0] if k + 1 < len(tempos) else n
        dt = divisor(tempo, div) / CLOCK_8253
        for i in range(max(0, tk), min(end, n)):
            out[i] = t + (i - tk) * dt
        t += (min(end, n) - max(0, tk)) * dt
    return out


# ---------- 抓取 ----------

def capture(song, max_ticks=40000, pack='photog_98', out=None, verbose=True,
            save_preamble=False, rhythm=True, preamble_out=None):
    div, tempos = smf_tempo_map(song)
    times = tick_times(div, tempos, max_ticks)

    src = Path(r'D:\GamedataUnpack\hoot20251231\pc98') / (pack + '.zip')
    z = zipfile.ZipFile(src)
    vfs = {n.upper(): z.read(n) for n in z.namelist() if not n.endswith('/')}
    tmp = ROOT / 'build' / '_ibgm' / 'IBGM_c.EXE'
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(vfs['IBGM.EXE'])

    L = (Env if rhythm else EnvNoRhy)(str(tmp), vfs, b'', cmdline='-J')
    L.hook_ints()
    L.run(2_000_000)
    install = _pairs_from(L, 0)                    # -J 安装期的写（全局初始化）
    L.uc.mem_write(lin(BUF_SEG, 0), song)
    base = len(L.outs)                              # fn3 之前的写都算 preamble
    call_int(L, 0x52, ax=0x0003)                    # fn3：会做鼓引擎复位（0x1F3A=1）
    err = call_int(L, 0x52, ax=0x0200, si=0, ds=BUF_SEG)
    if err:
        raise RuntimeError('fn2 失败: %s' % err)

    sels = {0x188: None, 0x18C: None}
    data_port = {0x18A: 0, 0x18E: 1}
    writes = []          # [t, port, reg, val]
    pos = [base]

    def drain(t):
        out_ = []
        for port, v in L.outs[pos[0]:]:
            if port in sels:
                sels[port] = v
            elif port in data_port:
                src_port = 0x188 if port == 0x18A else 0x18C
                if sels[src_port] is not None:
                    out_.append([round(t, 6), data_port[port], sels[src_port], v])
                    sels[src_port] = None
        pos[0] = len(L.outs)
        writes.extend(out_)
        return out_

    # 各 build 的音序器入口不同（photog=0x3261, nzkykg=0x3108 …），所以记下
    # 播放开始那一刻的 INT08 向量，用它当"驱动是否还挂着"的判据。
    play_vec = (int.from_bytes(bytes(L.uc.mem_read(0x08 * 4, 2)), 'little'),
                int.from_bytes(bytes(L.uc.mem_read(0x08 * 4 + 2, 2)), 'little'))
    init = drain(0.0)               # fn3 + fn2 的写
    writes.clear()                  # drain 也会 append 到 writes，去掉这份重复

    next14 = 0.0
    tick = 0
    end_reason = '达到上限'
    prev_addr = None
    while tick < max_ticks:
        t = times[tick]
        # INT 14 先跑（时间戳早于本 tick 的写，保证单调）
        while next14 <= t:
            call_int(L, 0x14, ax=0)
            drain(next14)
            next14 += 1.0 / INT14_HZ
        call_int(L, 0x08, ax=0)
        drain(t)
        tick += 1
        # 停判据 1：INT 08 向量被恢复（驱动主动停）
        vec = int.from_bytes(bytes(L.uc.mem_read(0x08 * 4, 2)), 'little')
        seg = int.from_bytes(bytes(L.uc.mem_read(0x08 * 4 + 2, 2)), 'little')
        if (vec, seg) != play_vec:
            end_reason = '驱动停（向量恢复）'
            break
        # 停判据 2：曲指针回卷（循环点跳回）
        addr = _song_addr(L)
        if prev_addr is not None and addr + 0x200 < prev_addr:
            end_reason = '循环回卷'
            break
        prev_addr = addr

    if verbose:
        print('  div=%d  tempo 段 %d  抓到 %d tick（%.2f 秒）  结束: %s'
              % (div, len(tempos), tick, times[min(tick, max_ticks - 1)], end_reason))
        print('  安装期写 %d 条 / 播放初始化 %d 条 / 曲中 %d 条'
              % (len(install), len(init), len(writes)))

    preamble = install + init                      # 与歌曲无关的固定前导
    outdata = {'song': Path(getattr(song, 'name', 'song')).name if hasattr(song, 'name') else 'song',
               'pack': pack, 'division': div, 'ticks': tick, 'end': end_reason,
               'tempos': tempos, 'preamble': preamble,
               'install': install, 'init': init, 'writes': writes}
    if out:
        p = Path(out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(outdata), encoding='utf-8')
        if verbose:
            print('→ %s' % p)
    if save_preamble:
        pp = Path(preamble_out) if preamble_out else (ROOT / 'drivers' / 'ibgm' / 'tables' / 'ibgm_preamble.json')
        pp.parent.mkdir(parents=True, exist_ok=True)
        pp.write_text(json.dumps({
            '_meta': {'source': '%s / IBGM.EXE，-J 安装 + fn3 + fn2 的全部寄存器写' % pack,
                      'usage': '复刻实现在播放开始时按顺序重放这份前导（端口/寄存器/值）'},
            'preamble': [[p_, r_, v_] for _t, p_, r_, v_ in preamble],
        }, indent=1), encoding='utf-8')
        if verbose:
            print('→ %s（前导 %d 条）' % (pp, len(preamble)))
    return outdata


def _pairs_from(L, since):
    """从 L.outs[since:] 里剥出 (port, reg, val) 对（不需要时间）。"""
    sels = {0x188: None, 0x18C: None}
    data_port = {0x18A: 0, 0x18E: 1}
    out = []
    for port, v in L.outs[since:]:
        if port in sels:
            sels[port] = v
        elif port in data_port:
            src_port = 0x188 if port == 0x18A else 0x18C
            if sels[src_port] is not None:
                out.append([0, data_port[port], sels[src_port], v])
                sels[src_port] = None
    return out


def _song_addr(L):
    """曲指针的线性地址（段:偏移）。"""
    seg = int.from_bytes(bytes(L.uc.mem_read(lin(CS_SEG, 0x1E0A), 2)), 'little')
    off = int.from_bytes(bytes(L.uc.mem_read(lin(CS_SEG, 0x1E0C), 2)), 'little')
    return (seg << 4) + off


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('song')
    ap.add_argument('--out', default=None)
    ap.add_argument('--max-ticks', type=int, default=40000)
    ap.add_argument('--pack', default='photog_98')
    ap.add_argument('--no-rhy', action='store_true', help='模拟没有 RHY 的机器（走 SSG 鼓兜底）')
    ap.add_argument('--save-preamble', action='store_true', help='把固定前导写进 tables/ibgm_preamble.json')
    ap.add_argument('--preamble-out', default=None, help='前导 JSON 路径（配合 --save-preamble）')
    args = ap.parse_args()
    data = Path(args.song).read_bytes()
    out = args.out or str(ROOT / 'build' / '_ibgm' / ('cap_%s.json' % Path(args.song).stem.lower()))
    cap = capture(data, max_ticks=args.max_ticks, pack=args.pack, out=out,
                   save_preamble=args.save_preamble, rhythm=not args.no_rhy,
                   preamble_out=args.preamble_out)
    # 统计
    from collections import Counter
    c = Counter()
    for t, port, reg, val in cap['writes']:
        if reg <= 0x0F:
            c['SSG'] += 1
        elif 0x10 <= reg <= 0x1F:
            c['RHY'] += 1
        elif 0x30 <= reg <= 0x8F:
            c['tone'] += 1
        elif 0xA0 <= reg <= 0xB7:
            c['freq'] += 1
        elif reg == 0x28:
            c['keyon'] += 1
        else:
            c['other'] += 1
    print('  分布:', dict(c))
    print('  初始化写:', [('%02X' % r, '%02X' % v) for _t, _p, r, v in cap['init']][:24])


if __name__ == '__main__':
    main()
