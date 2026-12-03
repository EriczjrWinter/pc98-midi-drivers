# -*- coding: utf-8 -*-
"""统计动态溢出分配在真实曲库上的"丢音/抢占"比例。

做法：把 `_emit` 换成空操作（只跑事件分派，不攒寄存器流），
对每首曲子分别按 static / dynamic 跑一遍，统计：
  * ch10-15 的音符总数
  * 分不到槽（丢弃）的音符数
  * 抢占次数（没有空槽时强抢）
  * 抢占时"受害者"已经响了多久（tick）
"""
import json
import sys
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'drivers' / 'ibgm'))
import ibgm  # noqa: E402


class Stats:
    def __init__(self):
        self.notes = 0
        self.dropped = 0
        self.steals = 0
        self.steal_ages = []
        self.lanes_used = set()


def run(path, mode):
    st = Stats()
    p = ibgm.IbgmPlayer(remap_channels=mode)
    p._emit = lambda *a, **k: None          # 不攒寄存器流
    orig_pick = p._ov_pick
    cur_tick = {'v': 0}
    started = {}

    def pick():
        r = orig_pick()
        if r is not None and len(p.ov_owner) >= 9:
            st.steals += 1
            # 抢占发生：r 之前属于谁
            st.lane_used = True
        return r

    p._ov_pick = pick

    orig_ov = p._ov

    def ov(ch, ev):
        if ev.kind == 'note':
            if ev.b:
                st.notes += 1
            else:
                st.notes += 1
        r = orig_ov(ch, ev)
        if ev.kind == 'note' and ev.b and r is None:
            st.dropped += 1
        if r is not None:
            st.lanes_used.add(r)
        return r

    p._ov = ov
    d = Path(path).read_bytes()
    p.render(d, max_seconds=600.0, max_loops=1)
    return st, p.cur_tick


def main():
    pats = [
        r'D:\music\Final Fantasy VII (1997)\GM\*.mid',
    ]
    files = []
    for pat in pats:
        files += sorted(Path(pat).parent.glob(Path(pat).name))
    # 加上常测的几首
    files += [Path(r'D:\music\90S Galgame music\ZAVAS II -メヒテの大予言-\Z2BG11.MID'),
              Path(r'dump/sunsoft/photog_98/PGM_36.MID')]
    print('%-42s %6s %6s %6s %6s' % ('文件', '溢出音', '丢弃', '抢占', '槽数'))
    tot = Stats()
    worst = []
    for f in files[:40]:
        try:
            st, _ = run(f, 'dynamic')
        except Exception as e:
            print('  %s 失败: %s' % (f.name, e))
            continue
        if st.notes == 0:
            continue
        ratio = 100.0 * st.dropped / max(st.notes, 1)
        print('%-42s %6d %6d %6d %6d  %5.1f%%' % (
            f.name[:42], st.notes, st.dropped, st.steals, len(st.lanes_used), ratio))
        tot.notes += st.notes
        tot.dropped += st.dropped
        tot.steals += st.steals
        worst.append((ratio, f.name, st.notes, st.dropped))
    print()
    print('合计：溢出音 %d，丢弃 %d（%.1f%%），抢占 %d' % (
        tot.notes, tot.dropped, 100.0 * tot.dropped / max(tot.notes, 1), tot.steals))
    worst.sort(reverse=True)
    print('丢得最多的 5 首：')
    for r, n, c, dr in worst[:5]:
        print('  %-40s %5.1f%%（%d/%d）' % (n[:40], r, dr, c))


if __name__ == '__main__':
    main()
