# -*- coding: utf-8 -*-
"""长尾 triage 第 0 步：作品 → 驱动 → 家族 → 桶。

输入：
  build/triage.json          298 部 HOOT MIDI 作品（archive/name/company/drivers）
  build/driver_clusters.json 驱动哈希聚类（含所属作品）
  build/rename_map.json      XML 旧 archive 名 → 现 zip 名（tools/resolve_renames.py 生成）
输出：
  build/longtail_table.csv   每部一行：archive,name,company,driver,hash,size,family,bucket,dumped

分类规则见 docs/LONGTAIL-TRIAGE.md；只在名字/哈希层面分类，不判断构建是否已解。
"""
import collections
import csv
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, 'build')
TRIAGE = os.path.join(BUILD, 'triage.json')
CLUSTERS = os.path.join(BUILD, 'driver_clusters.json')
RENAMES = os.path.join(BUILD, 'rename_map.json')
OUT = os.path.join(BUILD, 'longtail_table.csv')
DUMP = os.path.join(ROOT, 'dump')

# 已解家族（有导出器）
MIDI_FAMILIES = [
    ('MSDRV4', lambda n: n.startswith('MSDRV4')),
    ('FMD', lambda n: n.startswith('FMD') or n.startswith('FUGAM')),
    ('FMP', lambda n: n.startswith('FMP')),
    ('MMDR', lambda n: n.startswith('MMDR')),
    ('MMD', lambda n: n.startswith('MMD')),
    ('MS', lambda n: n in ('MS.COM', 'MS_98.COM')),
    ('MDRV98', lambda n: n.startswith('MDRV98') or n.startswith('DOFMD') or n.startswith('ZYXMD')),
    ('MFD', lambda n: n.startswith('MFD')),
]
# 名字已知、但还没解（占位，进 B 桶）
KNOWN_UNSOLVED = [
    ('ARTD1', lambda n: n.startswith('ARTDI') or n.startswith('A3HD')),
]
# FM 系（政策 PASS）
FM_PATTERNS = [
    'PMD', 'MPMD', 'USMD', 'FMX', 'MUSE3', 'MUSIC.COM', 'TRPSCHRN', 'OD.COM',
    'BGMDRV', 'HHD.COM', 'MBMUS', 'MV.COM', 'SDN.COM', 'NK.EXE', 'DRV2.COM',
    'FMUDRV', 'MMUDRV', 'SYNTHIA', 'MIRAI', 'OVL.EXE', 'OPNDRV', 'BGM',
]


def classify(name):
    up = name.upper()
    for fam, fn in MIDI_FAMILIES:
        if fn(up):
            return fam
    for fam, fn in KNOWN_UNSOLVED:
        if fn(up):
            return fam
    for pat in FM_PATTERNS:
        if pat in up:
            return 'FM'
    return '?'


def main():
    clusters = json.load(open(CLUSTERS, encoding='utf-8'))
    triage = json.load(open(TRIAGE, encoding='utf-8'))
    renames = {}
    if os.path.exists(RENAMES):
        renames = json.load(open(RENAMES, encoding='utf-8'))

    by_archive = collections.defaultdict(list)
    for h, v in clusters.items():
        for g in v['games']:
            for name in v['names']:
                by_archive[g[0]].append((h, name, v['size'], v.get('kind', '')))

    rows = []
    for t in triage:
        arch = t['archive']
        drv = by_archive.get(renames.get(arch, arch), by_archive.get(arch, []))
        if not drv:
            drv = [('', d['file'], d['size'], d.get('kind', ''))
                   for d in t.get('drivers', [])]
        fams = [(classify(n), n, h, s) for h, n, s, k in drv]
        fams.sort(key=lambda x: (0 if x[0] not in ('FM', '?') else 1 if x[0] == 'FM' else 2))
        fam, dname, dhash, dsize = fams[0] if fams else ('?', '', '', 0)

        dumped = os.path.isdir(os.path.join(DUMP, t['company'], arch))
        if fam == 'FM':
            bucket = 'C'
        elif fam == '?':
            bucket = 'D' if drv and all(s < 1024 for _, _, s, _ in drv) else 'E'
        elif fam == 'ARTD1':
            bucket = 'B'
        else:
            bucket = 'A'
        rows.append([arch, t['name'], t['company'], dname, dhash, dsize,
                     fam, bucket, 'Y' if dumped else ''])

    with open(OUT, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['archive', 'name', 'company', 'driver', 'hash', 'size',
                    'family', 'bucket', 'dumped'])
        w.writerows(rows)

    print('rows', len(rows), '->', OUT)
    print('buckets', dict(collections.Counter(r[7] for r in rows)))
    print('families', dict(collections.Counter(r[6] for r in rows)))


if __name__ == '__main__':
    main()
