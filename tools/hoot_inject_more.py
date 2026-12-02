# -*- coding: utf-8 -*-
"""往 photog 包里追加更多测试曲（来自 D:\\music\\90S Galgame music）。

会先清掉上次注入的 PGF_4x 行，再按当前清单重新写一遍——可以反复跑。
"""
import re
import shutil
import struct
import sys
import zipfile
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
HOOT = Path(r'D:\GamedataUnpack\hoot20251231')
ZIP = HOOT / 'pc98' / 'photog_98.zip'
XML = HOOT / 'xml' / 'sunsoft.xml'
REF = Path(r'D:\music\90S Galgame music')

sys.path.insert(0, str(ROOT / 'companies' / 'alicesoft' / 'src'))
from smfio import read_smf                        # noqa: E402

# 先放的 5 首（已在包里）
FIXED = [
    ('ZAVAS II Z1BG05', ROOT / 'dump/glodia/zavas298/Z1BG05.MID'),
    ('ZAVAS II Z1BG07', ROOT / 'dump/glodia/zavas298/Z1BG07.MID'),
    ('koukan2 M01', ROOT / 'dump/fairydust/koukan2_98/M01.MID'),
    ('koukan2 M02', ROOT / 'dump/fairydust/koukan2_98/M02.MID'),
    ('striders BGF001', ROOT / 'dump/kss/striders_98/BGF001.MID'),
]

# 从参考目录挑的（每个作品取第一首）
PICK_DIRS = [
    '[PC-9801] Amaranth II(GS)',
    '[PC-9801] Amaranth III(GS)',
    '[PC-9801] Amaranth IV(GS)',
    '[PC-9801] Xak III - The eternal reccurence -(GS)',
    '[PC-9801] CRW2(GS)',
    '[PC-9801] VENUS(GS)',
    '[PC-9801] TRUE LOVE 純愛物語 Ver1.2(GS)',
    '[PC-9801] 聖翼学園Seraphita(GS)',
    '[PC-9801] 柊坂の旧館(GS)',
    '[PC-9801] パノラマ倶楽部(GS)',
    '高見沢恭介 熱血!! 教育研修',
    '痕',
    "3x3EYE'S ～三只眼變成～",
    '二律背反',
    # —— 追加：单独指定某首曲子做 A/B（驱动 bug vs 复刻 bug）——
    ('HIRAGI 06', REF / '[PC-9801] 柊坂の旧館(GS)' / 'HIRAGI_06.mid'),
]
START = 0x37   # 紧接原条目最后一个 0x36，中间不留空档


LIMIT = 58000     # IBGMP.COM 的缓冲区在 CS:015A，最多读 0xFFFF 字节；
                  # .COM 段只有 64KB，超过约 65KB 必溢出（实测会宕机）。留点余量。


def shrink(data, limit=LIMIT):
    """超过 limit 就按时长截断并重建 format 0。"""
    if len(data) <= limit:
        return data, None
    import struct as _s
    notes, tempos, div, fmt = read_smf_bytes(data)
    end = max((n[0] for n in notes), default=0)
    keep = end
    for _ in range(24):
        out = build0(notes, tempos, div, keep)
        if len(out) <= limit:
            return out, keep
        keep = int(keep * 0.85)
    return out, keep


def read_smf_bytes(data):
    import tempfile
    import os as _os
    fd, p = tempfile.mkstemp(suffix='.mid')
    _os.close(fd)
    try:
        Path(p).write_bytes(data)
        return read_smf(p)
    finally:
        _os.unlink(p)


def build0(notes, tempos, div, end_tick=None):
    ev = []
    for t, u in tempos:
        if end_tick is None or t <= end_tick:
            ev.append((t, 0, bytes([0xFF, 0x51, 0x03, (u >> 16) & 0xFF, (u >> 8) & 0xFF, u & 0xFF])))
    for (t, k, ch, n, v) in notes:
        if end_tick is None or t <= end_tick:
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


def to_format0(path):
    notes, tempos, div, fmt = read_smf(path)
    if fmt == 0:
        data = Path(path).read_bytes()
        return shrink(data)[0]
    return shrink(build0(notes, tempos, div))[0]


def first_midi(d):
    """取该作品里最大的一首 MIDI（排除 <3KB 的音效/短曲）。"""
    files = []
    for ext in ('*.MID', '*.mid'):
        files += [f for f in sorted(d.rglob(ext)) if f.stat().st_size >= 3000]
    if not files:
        for ext in ('*.MID', '*.mid'):
            files += sorted(d.rglob(ext))
    return max(files, key=lambda f: f.stat().st_size) if files else None


def main():
    songs = list(FIXED)
    for name in PICK_DIRS:
        if isinstance(name, tuple):          # 直接指定的 (标签, 路径)
            label, f = name
            songs.append((label, f))
            continue
        d = REF / name
        if not d.is_dir():
            print('缺目录:', name); continue
        f = first_midi(d)
        if not f:
            print('目录里没 MIDI:', name); continue
        label = name.replace('[PC-9801] ', '').replace('(GS)', '').strip()[:28]
        songs.append((label, f))

    bak = ZIP.with_name(ZIP.name + '.bak2')
    if not bak.exists():
        shutil.copy2(ZIP, bak)
    xmlbak = XML.with_name(XML.name + '.bak2')
    if not xmlbak.exists():
        shutil.copy2(XML, xmlbak)

    # 1) 重建 zip（同名覆盖）
    entries = {}
    with zipfile.ZipFile(ZIP) as z:
        for n in z.namelist():
            if re.match(r'PGF_(4[0-9A-F]|5[0-2])\.MID$', n, re.I):
                continue          # 上一版注入的，丢掉
            entries[n] = z.read(n)
    added = []
    for i, (label, path) in enumerate(songs):
        nm = 'PGF_%02X.MID' % (START + i)
        try:
            data = to_format0(path)
        except Exception as e:
            print('  跳过（解析失败）%-30s %s' % (path.name, str(e)[:40])); continue
        old = len(entries.get(nm, b''))
        entries[nm] = data
        print('  %-12s %6d B → %6d B  %s' % (nm, old, len(data), path.name))
        added.append((START + i, nm, label))
    tmpzip = ZIP.with_suffix('.tmp')
    with zipfile.ZipFile(tmpzip, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, d in entries.items():
            z.writestr(n, d)
    tmpzip.replace(ZIP)
    print('共 %d 首' % len(added))

    # 2) 重写 xml：先摘掉旧注入行，再插新的
    lines = XML.read_text(encoding='utf-8', errors='replace').splitlines()
    labels = {lb for _, _, lb in added}
    keep = []
    for l in lines:
        if re.search(r'>PGF_[45][0-9A-F]\.MID<', l):
            continue
        m = re.search(r'<title code="0x([0-9A-Fa-f]+)">', l)
        if m and 0x37 <= int(m.group(1), 16) <= 0x52:
            continue
        keep.append(l)
    lines = keep

    shell = [i for i, l in enumerate(lines) if 'type="shell"' in l and 'IBGMPM' not in l]
    first = shell[0]
    lines[first:first] = ['\t\t\t<rom type="file" offset="0x%02X">%s</rom>' % (o, n) for o, n, _ in added]
    tl = next(i for i in range(first + len(added), len(lines)) if '</titlelist>' in lines[i])
    lines[tl:tl] = ['\t\t\t<title code="0x%02X">%s</title>' % (o, lb) for o, _, lb in added]
    XML.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('xml 已更新')
    for o, n, lb in added:
        print('  0x%02X  %-28s %s' % (o, lb, n))


if __name__ == '__main__':
    main()
