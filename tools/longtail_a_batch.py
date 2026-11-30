# -*- coding: utf-8 -*-
"""长尾 A 桶三部的批量导出（MMD 静态 / FMD 驱动 / 其余走各自脚本）。

  python build/longtail_a_batch.py mmd   valkzr98
  python build/longtail_a_batch.py fmd   bonnou3_98

产物：build/hootcap/<家族>/<包名>/<曲名>[_变体].mid，不覆盖已有文件（已存在就跳过）。
"""
import os
import subprocess
import sys
import zipfile

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'build')
HERE = os.path.normpath(HERE)
ROOT = r'D:\GamedataUnpack\hoot20251231\pc98'
sys.path.insert(0, os.path.join(HERE, '..', 'drivers', 'mmd', 'src'))


def files_of(pack):
    with zipfile.ZipFile(os.path.join(ROOT, pack + '.zip')) as z:
        return {n.upper(): z.read(n) for n in z.namelist()}


def mmd(pack, exts, outdir):
    import mmd_parser
    files = files_of(pack)
    os.makedirs(outdir, exist_ok=True)
    names = sorted(n for n in files if os.path.splitext(n)[1].upper() in exts)
    print('%s: %d 个数据文件' % (pack, len(names)))
    total = 0
    for n in names:
        tmp = os.path.join(HERE, '_lt_tmp_' + n.replace('/', '_'))
        open(tmp, 'wb').write(files[n])
        stem = os.path.splitext(n)[0]
        tag = {'MM1': '_MT32', 'MM2': '_GS'}.get(os.path.splitext(n)[1].lstrip('.').upper(), '')
        out = os.path.join(outdir, stem + tag + '.mid')
        if os.path.exists(out):
            print('  %-14s 已存在，跳过' % n)
            continue
        try:
            p, mm, warns = mmd_parser.convert_file(tmp, out, verbose=False)
        except Exception as e:                             # noqa: BLE001
            print('  %-14s FAILED %s' % (n, e))
            continue
        d = open(out, 'rb').read()
        notes = 0
        for i in range(0, 0):
            pass
        print('  %-14s bpm=%-3d 转调=%+d %6d B 警告 %d' % (n, mm.bpm, mm.transpose, len(d), len(warns)))
        total += 1
        os.remove(tmp)
    print('完成 %d' % total)


def fmd(pack, outdir):
    files = files_of(pack)
    os.makedirs(outdir, exist_ok=True)
    names = sorted(n for n in files if n.upper().endswith('.LA'))
    if not names:
        names = sorted(n for n in files if n.upper().endswith(('.GS', '.GMD', '.MMD')))
    print('%s: %d 首' % (pack, len(names)))
    for n in names:
        stem = os.path.splitext(n)[0].upper()
        out = os.path.join(outdir, stem + '.mid')
        if os.path.exists(out):
            print('  %-14s 已存在，跳过' % n)
            continue
        r = subprocess.run([sys.executable, os.path.join(HERE, '_fmd_export.py'),
                            pack, n, '--out', outdir],
                           capture_output=True, text=True)
        line = (r.stdout or '').strip().splitlines()[-1:] or ['']
        print('  %s' % (line[0] if line else r.returncode))


if __name__ == '__main__':
    mode = sys.argv[1]
    pack = sys.argv[2]
    if mode == 'mmd':
        mmd(pack, {'.MM1', '.MM2'}, os.path.join(HERE, 'hootcap', 'mmd', pack))
    else:
        fmd(pack, os.path.join(HERE, 'hootcap', 'fmd', pack))
