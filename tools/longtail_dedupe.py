# -*- coding: utf-8 -*-
"""长尾 triage 第 1 步：A 桶去重。

对照已有产物：
  build/hootcap/fmd-collection/<branch>/<pack>/   按包名
  build/hootcap/{fmp,mfd,mdrv4,bmidi}/<标题>/     按标题
  build/hootcap/{cmidi,msdrv}/<包名>/             按包名
  build/mmd_archive/<GAL|非GAL>/<标题>/           按标题
外置交付（README 记录，不在 build/）：
  MMDR → companies/leaf（51 首）；MS.COM → D:\\music\\MSCOM_TEST（61 首）

输出：build/dedupe_status.csv（archive, family, status, matched）
"""
import collections
import difflib
import csv
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, 'build')
OUT = os.path.join(BUILD, 'dedupe_status.csv')


def norm(s):
    s = s.strip().lower()
    s = re.sub(r'^\[[^\]]*\]\s*', '', s)
    s = re.sub(r'\([^()]*\)', '', s)
    s = s.replace('　', ' ')
    s = re.sub(r'[～~〜\-–—:：・,，.。!！?？\'"“”‘’()（）\[\]【】/／\\|_]+', '', s)
    return re.sub(r'\s+', '', s)


def list_dirs(p):
    return [d for d in os.listdir(p) if os.path.isdir(os.path.join(p, d))] if os.path.isdir(p) else []


ref_title = collections.defaultdict(set)
ref_arch = collections.defaultdict(set)

for branch in list_dirs(os.path.join(BUILD, 'hootcap', 'fmd-collection')):
    for pack in list_dirs(os.path.join(BUILD, 'hootcap', 'fmd-collection', branch)):
        ref_arch['FMD'].add(norm(pack))
for fam, area in (('FMP', 'fmp'), ('MFD', 'mfd'), ('MSDRV4', 'mdrv4'), ('MDRV98', 'bmidi')):
    for w in list_dirs(os.path.join(BUILD, 'hootcap', area)):
        ref_title[fam].add(norm(w))
for fam, area in (('MDRV98', 'cmidi'), ('MSDRV4', 'msdrv')):
    for w in list_dirs(os.path.join(BUILD, 'hootcap', area)):
        ref_arch[fam].add(norm(w))
for g in list_dirs(os.path.join(BUILD, 'mmd_archive')):
    for w in list_dirs(os.path.join(BUILD, 'mmd_archive', g)):
        ref_title['MMD'].add(norm(w))

# 外置交付（有案可查，位置不在本仓库 build/）
EXTERNAL_DONE = {'MMDR', 'MS'}

# 人工确认过的对应关系（标题罗马字/乱码、或输出目录名与包名不一致）
MANUAL = {
    'fgsel1c': ('FMD', 'FMD5/calc'),
    'fgsel1m': ('FMD', 'FMD5/maze'),
    'p_club_98': ('FMD', 'FMD5248/p_club'),
    'ekudorado_98': ('MSDRV4', 'mdrv4/エクドラード 鏡の中の王国'),
    'karanonaka_98': ('MSDRV4', 'mdrv4/殻の中の小鳥'),
    'miwaku_c_98': ('MSDRV4', 'mdrv4/魅惑の調書'),
    'hiiragi98': ('FMD', 'fmd-collection/B/hiragi_98 (拼写差一个 i)'),
}


def match(fam, archive, name):
    na = norm(archive)
    if na in ref_arch.get(fam, set()):
        return 'arch:' + archive
    n = norm(name)
    pool = ref_title.get(fam, set())
    if n in pool:
        return 'title:' + n
    for cand in pool:
        if len(cand) >= 6 and (cand in n or n in cand):
            return 'title~:' + cand
    for cand in pool:
        if len(cand) >= 3 and (n.startswith(cand) or na.startswith(cand)):
            return 'weak:' + cand
    # 拼写差一两个字母（hiiragi98 vs hiragi_98）
    for cand in pool:
        if difflib.SequenceMatcher(None, n, cand).ratio() >= 0.85:
            return 'fuzzy:' + cand
    for cand in ref_arch.get(fam, set()):
        if len(cand) >= 6 and (cand in na or na in cand):
            return 'arch~:' + cand
    return ''


def main():
    rows = list(csv.DictReader(open(os.path.join(BUILD, 'longtail_table.csv'),
                                    encoding='utf-8-sig')))
    out = []
    stats = collections.defaultdict(collections.Counter)
    for r in rows:
        if r['bucket'] != 'A':
            continue
        fam = r['family']
        if r['archive'] in MANUAL:
            st, m = '已有(人工)', MANUAL[r['archive']][1]
        elif fam in EXTERNAL_DONE:
            st, m = '已有(外置)', 'README/交付记录'
        else:
            m = match(fam, r['archive'], r['name'])
            st = '已有' if m else '新增'
        stats[fam][st] += 1
        out.append([r['archive'], fam, st, m])

    with open(OUT, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['archive', 'family', 'status', 'matched'])
        w.writerows(out)

    print('A 桶', len(out), dict(collections.Counter(x[2] for x in out)))
    for fam, c in sorted(stats.items()):
        print('  %-8s %s' % (fam, dict(c)))
    print()
    print('新增：')
    for x in [x for x in out if x[2] == '新增']:
        print('  %-14s %-8s' % (x[0], x[1]))


if __name__ == '__main__':
    main()
