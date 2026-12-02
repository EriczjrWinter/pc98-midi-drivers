# -*- coding: utf-8 -*-
"""把测试 MIDI 塞进 photog（Sunsoft）包里，并同步它的 xml 条目。

思路（用户建议）：驱动可能对文件名/条目有约定，所以不新建包，
直接把 5 首外部 MIDI 以 `PGF_4x.MID` 的名字加进 `photog_98.zip`，
再在 sunsoft.xml 的 **(86) 条目的 romlist 与 titlelist** 里加上对应行。

改动都是新增，原文件先备份成 .bak。
"""
import re
import shutil
import zipfile
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
HOOT = Path(r'D:\GamedataUnpack\hoot20251231')
ZIP = HOOT / 'pc98' / 'photog_98.zip'
XML = HOOT / 'xml' / 'sunsoft.xml'

SONGS = [
    ('ZAVAS II Z1BG05', ROOT / 'dump/glodia/zavas298/Z1BG05.MID'),
    ('ZAVAS II Z1BG07', ROOT / 'dump/glodia/zavas298/Z1BG07.MID'),
    ('koukan2 M01', ROOT / 'dump/fairydust/koukan2_98/M01.MID'),
    ('koukan2 M02', ROOT / 'dump/fairydust/koukan2_98/M02.MID'),
    ('striders BGF001', ROOT / 'dump/kss/striders_98/BGF001.MID'),
]
START = 0x40          # 从 PGF_40 开始（原包最大 38）


def to_format0(path):
    import struct
    import sys
    sys.path.insert(0, str(ROOT / 'companies' / 'alicesoft' / 'src'))
    from smfio import read_smf
    notes, tempos, div, fmt = read_smf(path)
    if fmt == 0:
        return Path(path).read_bytes()
    ev = []
    for t, u in tempos:
        ev.append((t, 0, bytes([0xFF, 0x51, 0x03, (u >> 16) & 0xFF, (u >> 8) & 0xFF, u & 0xFF])))
    for (t, k, ch, n, v) in notes:
        ev.append((t, 1, bytes([k | ch, n, v])))
    ev.sort(key=lambda e: (e[0], e[1]))
    body = bytearray()
    last = 0
    for t, _, raw in ev:
        d = t - last; last = t
        vlq = bytearray([d & 0x7F]); d >>= 7
        while d:
            vlq.insert(0, (d & 0x7F) | 0x80); d >>= 7
        body += vlq + raw
    body += bytes([0x00, 0xFF, 0x2F, 0x00])
    return b'MThd' + struct.pack('>IHHH', 6, 0, 1, div) + b'MTrk' + struct.pack('>I', len(body)) + bytes(body)


def main():
    # 1) 备份
    for p in (ZIP, XML):
        bak = p.with_name(p.name + '.bak')
        if not bak.exists():
            shutil.copy2(p, bak)
            print('备份:', bak.name)

    # 2) 往 zip 里加文件
    added = []
    with zipfile.ZipFile(ZIP, 'a', zipfile.ZIP_DEFLATED) as z:
        existing = {n.upper() for n in z.namelist()}
        for i, (label, path) in enumerate(SONGS):
            name = 'PGF_%02X.MID' % (START + i)
            if name.upper() in existing:
                print('已存在，跳过:', name)
                added.append((START + i, name, label))
                continue
            data = to_format0(path)
            z.writestr(name, data)
            added.append((START + i, name, label))
            print('  加入 %-12s %6d 字节  (%s)' % (name, len(data), path.name))

    # 3) 改 sunsoft.xml 的 (86) 条目
    lines = XML.read_text(encoding='utf-8', errors='replace').splitlines()
    # photog 三个条目分别在 0x30/0x8F/0xEF 附近；取第一个（86）
    shell = [i for i, l in enumerate(lines) if 'type="shell"' in l and 'IBGMPM' not in l]
    if not shell:
        print('找不到 shell 行'); return 1
    first = shell[0]
    rom_lines = ['\t\t\t<rom type="file" offset="0x%02X">%s</rom>' % (off, nm) for off, nm, _ in added]
    lines[first:first] = rom_lines
    print('插入 %d 行 rom（在行 %d 之前）' % (len(rom_lines), first + 1))

    # 在该条目内找 </titlelist>
    tl = next(i for i in range(first + len(rom_lines), len(lines)) if '</titlelist>' in lines[i])
    title_lines = ['\t\t\t<title code="0x%02X">%s</title>' % (off, lb) for off, _, lb in added]
    lines[tl:tl] = title_lines
    print('插入 %d 行 title（在行 %d 之前）' % (len(title_lines), tl + 1))

    XML.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('已写回', XML)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
