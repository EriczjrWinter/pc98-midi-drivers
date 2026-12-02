# -*- coding: utf-8 -*-
"""IBGM / GBGM 复刻模型的合成自测。

用最小 MIDI 触发各种边界情况，检查：
  * 指定时刻该有声（或该没声）
  * 该时刻的基频对得上 MIDI 音高（容差 60 音分）
  * 结尾该收干净（不留下挂住的音）
  * 不抛异常

跑法：
    python tools/model_selftest.py            # 两个模型都跑
    python tools/model_selftest.py ibgm
"""
import struct
import sys
import traceback
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'drivers' / 'ibgm'))
sys.path.insert(0, str(ROOT / 'drivers' / 'gbgm'))

import _opna_render as rt          # noqa: E402
import ibgm                        # noqa: E402
import gbgm                        # noqa: E402

DIV = 48
TEMPO = 500000
TICK_SEC = TEMPO / 1e6 / DIV       # 10.42 ms


def vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


class Smf:
    def __init__(self, div=DIV, tempo=TEMPO):
        self.ev, self.tick, self.div = [], 0, div
        if tempo:
            self.ev.append((0, b'\xff\x51\x03' + tempo.to_bytes(3, 'big')))

    def wait(self, t):
        self.tick += t
        return self

    def raw(self, p):
        self.ev.append((self.tick, p))
        return self

    def on(self, ch, note, vel=100):
        return self.raw(bytes([0x90 | ch, note, vel]))

    def off(self, ch, note, t=0):
        return self.wait(t).raw(bytes([0x80 | ch, note, 0]))

    def cc(self, ch, num, val, t=0):
        return self.wait(t).raw(bytes([0xB0 | ch, num, val]))

    def pc(self, ch, prog, t=0):
        return self.wait(t).raw(bytes([0xC0 | ch, prog]))

    def bend(self, ch, value, t=0):
        v = value + 0x2000
        return self.wait(t).raw(bytes([0xE0 | ch, v & 0x7F, (v >> 7) & 0x7F]))

    def build(self):
        trk, prev = bytearray(), 0
        for tick, payload in sorted(self.ev, key=lambda x: x[0]):
            trk += vlq(tick - prev) + payload
            prev = tick
        trk += b'\x00\xff\x2f\x00'
        return (b'MThd' + struct.pack('>IHHH', 6, 0, 1, self.div) +
                b'MTrk' + struct.pack('>I', len(trk)) + bytes(trk))


def render(player, data, seconds, is_gbgm=False):
    if is_gbgm:
        out = player.render(data, max_ticks=int(seconds / TICK_SEC))
    else:
        out = player.render(data, max_seconds=seconds, max_loops=1)
    wav = ROOT / 'build' / '_selftest.wav'
    if is_gbgm:
        ev = [(t * TICK_SEC, pt, r, v) for t, pt, r, v in out]
    else:
        ev = [(t, pt, r, v) for t, pt, r, v in out]
    rt.render(ev, wav, verbose=False)
    import wave
    w = wave.open(str(wav))
    sr, n, chn = w.getframerate(), w.getnframes(), w.getnchannels()
    d = w.readframes(n)
    w.close()
    wav.unlink()
    return np.frombuffer(d, dtype='<i2').astype(np.float64).reshape(-1, chn).mean(axis=1), sr


def rms_db(x):
    return -120.0 if len(x) == 0 else 20 * np.log10(max(np.sqrt((x ** 2).mean()), 1) / 32768)


def pitch(x, sr):
    seg = x[:min(len(x), 1 << 15)]
    if len(seg) < 2048 or np.abs(seg).max() < 200:
        return 0.0
    seg = (seg - seg.mean()) * np.hanning(len(seg))
    sp = np.abs(np.fft.rfft(seg, n=1 << 16))
    f = np.fft.rfftfreq(1 << 16, 1 / sr)
    lo, hi = np.searchsorted(f, 25), np.searchsorted(f, 3000)
    return float(f[lo + int(np.argmax(sp[lo:hi]))])


def cents(f, note):
    return 999 if f <= 0 else 1200 * np.log2(f / (440.0 * 2 ** ((note - 69) / 12)))


# ---------------------------------------------------------------------------
# 用例：返回 (smf, spec)
#   spec: at     测量时刻（秒）
#         note   期望音高（None = 不查音高）
#         loud   该时刻应否有声
#         quiet  结尾应否收干净
# ---------------------------------------------------------------------------

def cases_common(high_note_muted=False):
    C = {}

    def case(name):
        def deco(fn):
            C[name] = fn
            return fn
        return deco

    @case('单音基本')
    def _(mk):
        s = mk(); s.pc(0, 0).cc(0, 7, 127).on(0, 60).wait(96).off(0, 60)
        return s, dict(at=0.3, note=60, loud=True, quiet=True)

    @case('同音重触发 x8')
    def _(mk):
        s = mk(); s.pc(0, 0).cc(0, 7, 127)
        for _ in range(8):
            s.on(0, 64).wait(24).off(0, 64)
        return s, dict(at=0.1, note=64, loud=True, quiet=True)

    @case('重触发后段仍要有声')
    def _(mk):
        s = mk(); s.pc(0, 0).cc(0, 7, 127)
        for _ in range(40):
            s.on(0, 72).wait(24).off(0, 72)
        return s, dict(at=9.0, note=72, loud=True, quiet=True)

    @case('重叠：先 on 新音再 off 旧音')
    def _(mk):
        s = mk(); s.pc(0, 0).cc(0, 7, 127)
        s.on(0, 60).wait(48).on(0, 62).raw(bytes([0x80, 60, 0])).wait(96).off(0, 62)
        return s, dict(at=0.7, note=62, loud=True, quiet=True)

    @case('和弦（同通道三音）')
    def _(mk):
        s = mk(); s.pc(0, 0).cc(0, 7, 127)
        for n in (60, 64, 67):
            s.on(0, n)
        s.wait(96)
        for n in (60, 64, 67):
            s.off(0, n)
        return s, dict(at=0.4, note=None, loud=True, quiet=True)

    @case('无 note-on 的孤立 note-off')
    def _(mk):
        s = mk(); s.pc(0, 0).cc(0, 7, 127)
        s.raw(bytes([0x80, 60, 0])).wait(24).on(0, 60).wait(96).off(0, 60)
        return s, dict(at=0.5, note=60, loud=True, quiet=True)

    @case('音符中途换音色')
    def _(mk):
        s = mk(); s.pc(0, 0).cc(0, 7, 127).on(0, 60).wait(48).pc(0, 48).wait(96).off(0, 60)
        return s, dict(at=0.8, note=60, loud=True, quiet=False)

    @case('低音 12')
    def _(mk):
        s = mk(); s.pc(0, 0).cc(0, 7, 127).on(0, 12).wait(96).off(0, 12)
        return s, dict(at=0.4, note=24, loud=True, quiet=True)   # C0 太低，按二次谐波判

    @case('高音 108')
    def _(mk):
        s = mk(); s.pc(0, 0).cc(0, 7, 127).on(0, 108).wait(96).off(0, 108)
        if high_note_muted:
            # IBGM 驱动：block>=8 → 直接 key off（静音）
            return s, dict(at=0.4, note=None, loud=False, quiet=True)
        return s, dict(at=0.4, note=108, loud=True, quiet=True,
                      octave_tolerant=True)   # 超出 block 7 的音降八度发声

    @case('力度 1')
    def _(mk):
        s = mk(); s.pc(0, 0).cc(0, 7, 127).on(0, 60, 1).wait(96).off(0, 60)
        return s, dict(at=0.4, note=60, loud=True, min_db=-85, quiet=True)

    @case('CC7=0 应无声')
    def _(mk):
        s = mk(); s.pc(0, 0).cc(0, 7, 0).on(0, 60).wait(96).off(0, 60)
        return s, dict(at=0.4, note=None, loud=False, quiet=True)

    @case('延音踏板：踏板抬起后收干净')
    def _(mk):
        s = mk(); s.pc(0, 0).cc(0, 7, 127).cc(0, 64, 127)
        s.on(0, 60).wait(24).off(0, 60).wait(24).cc(0, 64, 0).wait(96)
        return s, dict(at=0.2, note=60, loud=True, quiet=True)

    @case('CC123 之后应无声')
    def _(mk):
        s = mk(); s.pc(0, 0).cc(0, 7, 127).on(0, 60).wait(24).cc(0, 123, 0).wait(96).off(0, 60)
        return s, dict(at=0.9, note=None, loud=False, quiet=True)

    @case('弯音 -8192（应降 2 半音）')
    def _(mk):
        s = mk(); s.pc(0, 0).cc(0, 7, 127).cc(0, 101, 0).cc(0, 100, 0).cc(0, 6, 2)
        s.bend(0, -8192).on(0, 60).wait(96).off(0, 60)
        return s, dict(at=0.4, note=58, loud=True, quiet=True)

    @case('鼓 35-50 全打一遍')
    def _(mk):
        s = mk(); s.pc(9, 0)
        for n in range(35, 51):
            s.on(9, n, 100).wait(12).off(9, n)
        return s, dict(at=0.1, note=None, loud=True, quiet=True)

    @case('鼓 note 51（越界应静音）')
    def _(mk):
        s = mk(); s.pc(9, 0).on(9, 51, 100).wait(24).off(9, 51)
        return s, dict(at=0.1, note=None, loud=False, quiet=False)

    return C


def cases_ssg():
    C = {}

    def case(name):
        def deco(fn):
            C[name] = fn
            return fn
        return deco

    @case('SSG 基本（音高）')
    def _(mk):
        s = mk(); s.pc(7, 0).cc(7, 7, 127).on(7, 60).wait(120).off(7, 60)
        return s, dict(at=0.5, note=60, loud=True, quiet=True)

    @case('SSG 长音（驱动本来就让它衰减）')
    def _(mk):
        s = mk(); s.pc(7, 0).cc(7, 7, 127).on(7, 60).wait(240).off(7, 60)
        # SSG 的电平每 tick 减 0x280，长音会自己衰减到无声——这是驱动行为，不是 bug
        return s, dict(at=0.4, note=60, loud=True, quiet=True)

    return C


def run_suite(tag, factory, cases, is_gbgm=False):
    print('=' * 84)
    print(tag)
    print('=' * 84)
    fails = []
    for name, fn in cases.items():
        try:
            smf, spec = fn(Smf)
            data = smf.build()
            a, sr = render(factory(), data, 30.0, is_gbgm)
            at = spec['at']
            i0 = int(at * sr)
            seg = a[i0:i0 + int(0.4 * sr)]
            db = rms_db(seg)
            tail = rms_db(a[-int(0.8 * sr):])
            msgs, ok = [], True
            thr = spec.get('min_db', -60)
            if spec['loud'] and db < thr:
                ok = False
                msgs.append('该有声却没声(%.1f)' % db)
            if not spec['loud'] and db > -55:
                ok = False
                msgs.append('不该有声却 %.1f' % db)
            if spec.get('note') is not None and db > -60:
                c = cents(pitch(seg, sr), spec['note'])
                if spec.get('octave_tolerant'):
                    c = ((c + 600) % 1200) - 600      # 允许整体降/升八度
                if abs(c) > 60:
                    ok = False
                    msgs.append('音高 %+.0f 音分' % c)
            if spec['quiet'] and tail > -55:
                ok = False
                msgs.append('结尾没收干净(%.1f)' % tail)
            print('  %-28s %s 测量 %6.1f dBFS  尾 %6.1f  %s'
                  % (name, 'OK  ' if ok else 'FAIL', db, tail, '；'.join(msgs)))
            if not ok:
                fails.append((name, msgs))
        except Exception as e:
            print('  %-28s EXC  %s: %s' % (name, type(e).__name__, e))
            fails.append((name, [repr(e)]))
    print('\n%s：%d 个用例，%d 个失败\n' % (tag, len(cases), len(fails)))
    return fails


def main():
    want = sys.argv[1].lower() if len(sys.argv) > 1 else 'both'
    allf = []
    if want in ('both', 'ibgm'):
        cs = dict(cases_common(high_note_muted=True))
        cs.update(cases_ssg())
        allf += run_suite('IBGM 模型自测', lambda: ibgm.IbgmPlayer(), cs, False)
    if want in ('both', 'gbgm'):
        allf += run_suite('GBGM 模型自测', lambda: gbgm.GbgmPlayer(), cases_common(), True)
    if allf:
        print('失败清单：')
        for n, why in allf:
            print('  - %s：%s' % (n, '；'.join(why)))
        return 1
    print('全部通过')
    return 0


if __name__ == '__main__':
    sys.exit(main())
