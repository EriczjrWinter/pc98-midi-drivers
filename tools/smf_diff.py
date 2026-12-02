# -*- coding: utf-8 -*-
"""把我的 SMF 解析和 mido（独立实现）逐事件对比，找解析差异。"""
import sys
from collections import Counter
from pathlib import Path

import mido

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'drivers' / 'ibgm'))
import ibgm  # noqa: E402

FILES = [
    ('XENON_17', Path(r'D:\music\90S Galgame music\XENON\Xenon_-_Mugen_no_Shitai_(Win95)\17 Xenon.mid')),
    ('Z2BG11', Path(r'D:\music\90S Galgame music\ZAVAS II -メヒテの大予言-\Z2BG11.MID')),
    ('HIRAGI_06', Path(r'D:\music\90S Galgame music\[PC-9801] 柊坂の旧館(GS)\HIRAGI_06.mid')),
    ('PGM_36', ROOT / 'dump' / 'sunsoft' / 'photog_98' / 'PGM_36.MID'),
]


def ref_events(path):
    """mido：合并所有轨，返回 [(abs_tick, kind, a, b)]。"""
    mf = mido.MidiFile(str(path))
    out = []
    merged = mido.merge_tracks(mf.tracks)
    tick = 0
    for msg in merged:
        tick += msg.time
        if msg.type == 'note_on' and msg.velocity > 0:
            out.append((tick, 'note', msg.channel, msg.note, msg.velocity))
        elif msg.type == 'note_off' or (msg.type == 'note_on' and msg.velocity == 0):
            out.append((tick, 'note', msg.channel, msg.note, 0))
        elif msg.type == 'control_change':
            out.append((tick, 'cc', msg.channel, msg.control, msg.value))
        elif msg.type == 'program_change':
            out.append((tick, 'pc', msg.channel, msg.program, 0))
        elif msg.type == 'pitchwheel':
            out.append((tick, 'bend', msg.channel, msg.pitch, 0))
        elif msg.type == 'set_tempo':
            out.append((tick, 'tempo', 0, msg.tempo, 0))
    return mf.ticks_per_beat, out


def mine_events(path):
    div, evs = ibgm.parse_smf(Path(path).read_bytes())
    out = []
    for e in evs:
        if e.kind == 'note':
            out.append((e.tick, 'note', e.ch, e.a, e.b))
        elif e.kind == 'cc':
            out.append((e.tick, 'cc', e.ch, e.a, e.b))
        elif e.kind == 'pc':
            out.append((e.tick, 'pc', e.ch, e.a, 0))
        elif e.kind == 'bend':
            out.append((e.tick, 'bend', e.ch, ((e.b << 7) | e.a) - 0x2000, 0))
        elif e.kind == 'tempo':
            v = (e.extra[0] << 16) | (e.extra[1] << 8) | e.extra[2]
            out.append((e.tick, 'tempo', 0, v, 0))
    return div, out


def main():
    for tag, path in FILES:
        if not Path(path).exists():
            print(tag, '文件不存在'); continue
        d1, a = mine_events(path)
        d2, b = ref_events(path)
        ca = Counter(x[1] for x in a)
        cb = Counter(x[1] for x in b)
        print('%-12s division 我=%d mido=%d' % (tag, d1, d2))
        print('   我  : %d 事件 %s  最后 tick %d' % (len(a), dict(ca), max((x[0] for x in a), default=0)))
        print('   mido: %d 事件 %s  最后 tick %d' % (len(b), dict(cb), max((x[0] for x in b), default=0)))
        sa, sb = set(a), set(b)
        only_a = sorted(sa - sb)[:6]
        only_b = sorted(sb - sa)[:6]
        print('   只在 我: %s' % (only_a or '无'))
        print('   只在 mido: %s' % (only_b or '无'))
        print()


if __name__ == '__main__':
    main()
