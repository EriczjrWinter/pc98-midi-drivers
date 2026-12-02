# -*- coding: utf-8 -*-
"""按 tick 截断一个 SMF（丢事件太长/坏的尾巴），并重写 MTrk。

用途：像 TH07_07 那种"前 3 分钟是正片、后面 12 分钟只剩鼓 + FF 2F 之后还有垃圾"的文件，
截到最后一个旋律音就能得到干净的一份。

用法：
    python tools/smf_trim.py in.mid out.mid                 # 截到最后一个旋律音
    python tools/smf_trim.py in.mid out.mid --tick 217800   # 指定截断 tick
    python tools/smf_trim.py in.mid out.mid --keep-drums 0  # 鼓也一起截掉（只看旋律）
"""
import argparse
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'drivers' / 'ibgm'))
import ibgm  # noqa: E402


def vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def encode(evs, div, limit):
    trk = bytearray()
    prev = 0
    for e in sorted(evs, key=lambda x: x.tick):
        if e.tick > limit:
            continue
        if e.kind == 'tempo':
            v = (e.extra[0] << 16) | (e.extra[1] << 8) | e.extra[2]
            payload = b'\xff\x51\x03' + v.to_bytes(3, 'big')
        elif e.kind == 'sysex':
            payload = b'\xf0' + vlq(len(e.extra)) + bytes(e.extra)
        elif e.kind == 'note':
            payload = bytes([(0x90 if e.b else 0x80) | e.ch, e.a, e.b])
        elif e.kind == 'cc':
            payload = bytes([0xB0 | e.ch, e.a, e.b])
        elif e.kind == 'pc':
            payload = bytes([0xC0 | e.ch, e.a])
        elif e.kind == 'bend':
            payload = bytes([0xE0 | e.ch, e.a, e.b])
        else:
            continue
        trk += vlq(e.tick - prev) + payload
        prev = e.tick
    trk += b'\x00\xff\x2f\x00'
    return (b'MThd' + struct.pack('>IHHH', 6, 0, 1, div) +
            b'MTrk' + struct.pack('>I', len(trk)) + bytes(trk))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('dst')
    ap.add_argument('--tick', type=int, default=None, help='截断 tick（默认=最后一个旋律音）')
    ap.add_argument('--keep-drums', type=int, default=1, help='0 = 连鼓也截掉')
    a = ap.parse_args()

    d = Path(a.src).read_bytes()
    div, evs = ibgm.parse_smf(d)
    notes = [e for e in evs if e.kind == 'note' and e.b]
    mel = [e for e in notes if e.ch != 9]
    limit = a.tick if a.tick is not None else max((e.tick for e in mel), default=0)
    out = encode(evs, div, limit)
    Path(a.dst).write_bytes(out)

    tempo = next(((e.extra[0] << 16) | (e.extra[1] << 8) | e.extra[2]
                  for e in evs if e.kind == 'tempo'), 500000)
    tps = 1e6 / tempo * div
    print('截断到 tick %d = %.1f 秒（原文件 %.1f 秒）' % (limit, limit / tps, max(e.tick for e in evs) / tps))
    print('输出 %s：%d 字节（原 %d）' % (a.dst, len(out), len(d)))
    n2 = sum(1 for e in evs if e.kind == 'note' and e.b and e.tick <= limit)
    print('保留音符 %d / %d' % (n2, len(notes)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
