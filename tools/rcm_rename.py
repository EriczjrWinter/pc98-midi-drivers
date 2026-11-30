# -*- coding: utf-8 -*-
"""按 HOOT 的 <titlelist> 把交付的 .mid 改成曲名。

用法：python tools/rcm_rename.py [--dry]
- 从 HOOT 的 xml 里读 <title code=..>文件名 : 曲名</title>
- 按文件名 stem 对应我们的 .mid（目录用 PACK_DIR 映射到作品名）
- 曲名取「:」或「：」之后的部分，反复剥掉「文件名/内部代号：」前缀
- 清洗 Windows 非法字符、截断 64 字、同包重名加 (2)
- 同步改 _meta 下的同名 json，并写 _meta/_rename_map.json
"""
import json
import os
import re
import sys

XMLDIR = r'D:\GamedataUnpack\hoot20251231\xml'
PACKS = ('ic_98', 'psyuki98', 'xak3_98', 'crw2_98', 'c_doll_98', 'seraphit_98', 'idol_p2_98')
TITLE_RE = re.compile(r'<title\s+code="[^"]*"\s*>\s*([^<]*?)\s*</title>')
BAD = re.compile(r'[\\/:*?"<>|]')
CODE = re.compile(r'^[A-Za-z0-9_.\- ]+$')


PACK_JOBS = [
    ('ic_98', 'mt32', '[PC-9801] 幻影都市 - Illusion City -(MT-32)'),
    ('xak3_98', 'cm', '[PC-9801] Xak III - The eternal reccurence -(CM-64)'),
    ('xak3_98', 'gs', '[PC-9801] Xak III - The eternal reccurence -(GS)'),
    ('psyuki98', 'gm', '[PC-9801] 卍PSY幽記(GM)'),
    ('crw2_98', 'gs', '[PC-9801] CRW2(GS)'),
    ('c_doll_98', 'gs', '[PC-9801] クローンドール 課外授業(GS)'),
    ('seraphit_98', 'gs', '[PC-9801] 聖翼学園Seraphita(GS)'),
    ('idol_p2_98', 'gs', '[PC-9801] アイドルプロジェクト2(GS)'),
]


def pack_outdir(pack, variant='gs'):
    base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        'build', 'hootcap', 'rcm')
    for pk, v, name in PACK_JOBS:
        if pk == pack and v == variant:
            return os.path.join(base, name)
    return os.path.join(base, pack)


def read_xml(path):
    for enc in ('utf-8', 'cp932', 'shift_jis', 'latin1'):
        try:
            return open(path, encoding=enc).read()
        except UnicodeDecodeError:
            continue
    return ''


def split_title(t):
    """'FILE : 曲名' / 'BGM001.DAT：GT.FRETNOI：ココリト…' → (FILE, 曲名)。"""
    first = None
    rest = t.strip()
    for _ in range(4):
        sep = '：' if ('：' in rest and (':' not in rest or rest.index('：') < rest.index(':'))) else ':'
        if sep not in rest:
            break
        left, _, right = rest.partition(sep)
        left, right = left.strip(), right.strip()
        if not right:
            return (left or t.strip()), ''      # 只有文件名、没有曲名 → 不改
        if first is None:
            first = left
        if not left or CODE.match(left):
            rest = right
            continue
        break
    if not rest:
        return (first or t.strip()), ''
    return (first or t.strip()), rest


def titles_for(pack):
    """{stem_upper: title}"""
    out = {}
    for path in [os.path.join(XMLDIR, f) for f in os.listdir(XMLDIR) if f.endswith('.xml')]:
        txt = read_xml(path)
        if pack not in txt:
            continue
        for m in re.finditer(r'<game>(.*?)</game>', txt, re.S):
            seg = m.group(1)
            if 'archive="%s"' % pack not in seg:
                continue
            for t in TITLE_RE.findall(seg):
                fname, title = split_title(t)
                if not fname or not title:
                    continue
                stem = os.path.splitext(fname)[0].upper()
                if stem not in out or len(title) > len(out[stem]):
                    out[stem] = title
    return out


def clean(name):
    name = BAD.sub('_', name).strip().strip('. ')
    name = re.sub(r'\s+', ' ', name)
    return name[:64].strip() or 'untitled'


def main():
    dry = '--dry' in sys.argv
    for pack, variant, _name in PACK_JOBS:
        titles = titles_for(pack)
        d = pack_outdir(pack, variant)
        if not os.path.isdir(d):
            print('%-13s 目录不存在：%s' % (pack, d))
            continue
        mids = sorted(f for f in os.listdir(d) if f.lower().endswith('.mid'))
        used = {}
        ren = {}
        for f in mids:
            old = f[:-4]
            t = titles.get(old.upper())
            if not t:
                continue
            new = clean(t)
            if os.path.splitext(new)[0].upper() == old.upper():
                continue                     # 只是换扩展名，没信息
            if new in used:
                used[new] += 1
                new = '%s (%d)' % (new, used[new])
            else:
                used[new] = 1
            ren[old] = new
        if not ren:
            print('%-13s 没有可用的 HOOT 曲名（或已改过）' % pack)
            continue
        print('%-13s 改 %d / %d 首' % (pack, len(ren), len(mids)))
        for old, new in sorted(ren.items())[:3]:
            print('    %-14s -> %s' % (old, new))
        if dry:
            continue
        for old, new in ren.items():
            src = os.path.join(d, old + '.mid')
            dst = os.path.join(d, new + '.mid')
            if os.path.exists(dst):
                print('    跳过（目标已存在）:', new)
                continue
            os.rename(src, dst)
            js = os.path.join(d, '_meta', old + '.json')
            if os.path.exists(js):
                jd = os.path.join(d, '_meta', new + '.json')
                meta = json.load(open(js, encoding='utf-8'))
                meta['title'] = new
                json.dump(meta, open(jd, 'w', encoding='utf-8'), ensure_ascii=False)
                os.remove(js)
        md = os.path.join(d, '_meta')
        os.makedirs(md, exist_ok=True)
        json.dump(ren, open(os.path.join(md, '_rename_map.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
