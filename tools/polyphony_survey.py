# -*- coding: utf-8 -*-
"""看这些「只有 MIDI」的游戏，曲子本身是不是已经把声部压到硬件规模了。

对每个包统计：实际用到几个通道、同时最多几个音、有多少时间超过 3 / 6 个音。
如果 max polyphony 远小于 MIDI 的 16 通道上限，那"塞进 3 个 FM 通道"并不是驱动做的事，
而是编曲时就已经写成那么少了。
"""
import statistics
import sys
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'companies' / 'alicesoft' / 'src'))
from smfio import read_smf                       # noqa: E402

PACKS = [
    ('koukan2_98', 'MFD.EXE  (OPN, 3FM+3SSG)'),
    ('madol_98', 'MFD.EXE  (OPN, 3FM+3SSG)'),
    ('zavas298', 'GBGM     (OPN, 3FM+3SSG)'),
    ('photog_98', 'IBGM     (OPNA, 6FM+3SSG)'),
]


def analyse(path):
    notes, tempos, div, fmt = read_smf(path)
    on = [(t, ch, n, v) for (t, k, ch, n, v) in notes if k == 0x90 and v > 0]
    off = [(t, ch, n, v) for (t, k, ch, n, v) in notes if k == 0x80 or (k == 0x90 and v == 0)]
    if not on:
        return None
    chans = {ch for _, ch, _, _ in on}
    # 扫描时间线求同时发声数
    events = sorted([(t, +1, ch, n) for (t, ch, n, v) in on] +
                    [(t, -1, ch, n) for (t, ch, n, v) in off], key=lambda e: (e[0], e[1]))
    live = {}
    peak = 0
    over3 = over6 = total = 0
    for t, d, ch, n in events:
        if d > 0:
            live[(ch, n)] = live.get((ch, n), 0) + 1
        else:
            live[(ch, n)] = max(0, live.get((ch, n), 0) - 1)
        cur = sum(live.values())
        peak = max(peak, cur)
        total += 1
        if cur > 3: over3 += 1
        if cur > 6: over6 += 1
    return {'chans': len(chans), 'peak': peak, 'notes': len(on),
            'over3': over3 / max(1, total), 'over6': over6 / max(1, total)}


for pack, label in PACKS:
    d = ROOT / 'dump'
    files = sorted(p for p in d.rglob('*') if p.is_file() and p.suffix.upper() == '.MID'
                   and p.parent.name == pack)
    if not files:
        print('%-14s 没找到 MIDI' % pack)
        continue
    rows, bad = [], 0
    for p in files[:60]:
        try:
            r = analyse(p)
        except Exception:
            bad += 1
            continue
        if r:
            rows.append(r)
    if not rows:
        print('%-14s 全部解析失败' % pack); continue
    if bad:
        print('  （%s 有 %d 个文件解析失败，已跳过）' % (pack, bad))
    print('%-14s %-24s 曲数 %2d   通道数 均值%.1f 最大%d   同时音峰值 均值%.1f 最大%d   超3音时间占比 %.0f%%  超6音 %.0f%%'
          % (pack, label, len(rows),
             statistics.mean(r['chans'] for r in rows), max(r['chans'] for r in rows),
             statistics.mean(r['peak'] for r in rows), max(r['peak'] for r in rows),
             100 * statistics.mean(r['over3'] for r in rows),
             100 * statistics.mean(r['over6'] for r in rows)))
