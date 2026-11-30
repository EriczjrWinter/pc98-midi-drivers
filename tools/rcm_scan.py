# -*- coding: utf-8 -*-
"""扫全库：找出所有 RCM / COME ON MUSIC 签名的作品，并 dump RCP v2 的头做核对。"""
import glob
import os
import struct
import zipfile
from collections import Counter, defaultdict

ROOT = os.environ.get('HOOT_PC98', r'D:\GamedataUnpack\hoot20251231\pc98')
SIGS = (b'RCM-PC98', b'COME ON MUSIC', b'RCM-', b'COMEON')


def main():
    hits = defaultdict(Counter)          # pack -> {sig: count}
    examples = defaultdict(list)
    for zp in sorted(glob.glob(os.path.join(ROOT, '*.zip'))):
        pack = os.path.splitext(os.path.basename(zp))[0]
        try:
            z = zipfile.ZipFile(zp)
        except Exception as e:                       # noqa: BLE001
            print('skip', pack, e)
            continue
        for n in z.namelist():
            if n.endswith('/'):
                continue
            try:
                head = z.read(n)[:32]
            except Exception:                        # noqa: BLE001
                continue
            for s in SIGS:
                if head.startswith(s) or head.find(s) >= 0:
                    hits[pack][s.decode('latin1')] += 1
                    if len(examples[(pack, s)]) < 2:
                        examples[(pack, s)].append((n, head[:24].hex(' ')))
                    break
    print('=== 命中 RCM/COME ON MUSIC 的包 ===')
    for pack in sorted(hits):
        c = hits[pack]
        print('  %-16s %s' % (pack, dict(c)))
        for s in c:
            for n, h in examples[(pack, s.encode('latin1'))]:
                print('       %-16s %s' % (n, h))
    print('总计', len(hits), '个包')


if __name__ == '__main__':
    main()
