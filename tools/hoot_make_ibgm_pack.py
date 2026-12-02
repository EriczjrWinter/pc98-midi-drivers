# -*- coding: utf-8 -*-
"""给 HOOT 造一个「IBGM 测试包」：把别的游戏的 MIDI 塞进去，用 HOOT 的 YM2608 播放。

产物：
    D:\\GamedataUnpack\\hoot20251231\\pc98\\ibgm_extra.zip
    D:\\GamedataUnpack\\hoot20251231\\xml\\ibgm_extra.xml

重启 HOOT 后，列表里会多一个 [PC-9801] IBGM Test Pack(86)，
选曲即由 HOOT 跑真 IBGM 驱动播放（它的 YM2608 带节奏 WAV，鼓会响）。
"""
import struct
import sys
import zipfile
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
HOOT = Path(r'D:\GamedataUnpack\hoot20251231')
sys.path.insert(0, str(ROOT / 'companies' / 'alicesoft' / 'src'))
from smfio import read_smf                        # noqa: E402

SRC_PACK = HOOT / 'pc98' / 'photog_98.zip'
OUT_ZIP = HOOT / 'pc98' / 'ibgm_extra.zip'
OUT_XML = HOOT / 'xml' / 'ibgm_extra.xml'

# (标签, MIDI 路径)
SONGS = [
    ('ZAVAS II  Z1BG05', ROOT / 'dump/glodia/zavas298/Z1BG05.MID'),
    ('ZAVAS II  Z1BG07', ROOT / 'dump/glodia/zavas298/Z1BG07.MID'),
    ('koukan2   M01', ROOT / 'dump/fairydust/koukan2_98/M01.MID'),
    ('koukan2   M02', ROOT / 'dump/fairydust/koukan2_98/M02.MID'),
    ('striders  BGF001', ROOT / 'dump/kss/striders_98/BGF001.MID'),
]


def to_format0(path):
    """IBGM 只吃 format 0；multitrack 重建为单轨（保留 tempo 与音符）。"""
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
    src = zipfile.ZipFile(SRC_PACK)
    names = {n.upper(): n for n in src.namelist()}
    files = {}
    files['IBGM.EXE'] = src.read(names['IBGM.EXE'])
    files['IBGMP.COM'] = src.read(names['IBGMP.COM'])

    tracks = []
    for i, (label, path) in enumerate(SONGS):
        if not path.exists():
            print('跳过（缺文件）:', path.name)
            continue
        data = to_format0(path)
        name = 'EXTRA%02d.MID' % i
        files[name] = data
        tracks.append((0x10 + i, name, label, len(data)))
        print('  %-22s → %s  %6d 字节' % (path.name, name, len(data)))

    with zipfile.ZipFile(OUT_ZIP, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, d in files.items():
            z.writestr(n, d)
    print('压缩包:', OUT_ZIP, OUT_ZIP.stat().st_size, '字节')

    lines = []
    lines.append('<?xml version="1.0" encoding="UTF-8"?>')
    lines.append('<?xml-stylesheet type="text/xsl" href="hoot.xsl"?>')
    lines.append('<!DOCTYPE gamelist [')
    lines.append('\t<!ELEMENT gamelist (game|bind|childlists)*>')
    lines.append('\t<!ATTLIST gamelist date CDATA #IMPLIED>')
    lines.append('\t<!ELEMENT childlists (list)*>')
    lines.append('\t<!ELEMENT list (#PCDATA)>')
    lines.append('\t<!ELEMENT bind (exts,driver,options?)>')
    lines.append('\t<!ELEMENT exts (ext)*>')
    lines.append('\t<!ELEMENT ext (#PCDATA)>')
    lines.append('\t<!ELEMENT game (name,driver,driveralias?,options?,romlist?,titlelist?)>')
    lines.append('\t<!ELEMENT name (#PCDATA)>')
    lines.append('\t<!ELEMENT driver (#PCDATA)>')
    lines.append('\t<!ATTLIST driver type CDATA #IMPLIED>')
    lines.append('\t<!ELEMENT driveralias (#PCDATA)>')
    lines.append('\t<!ATTLIST driveralias type CDATA #IMPLIED>')
    lines.append('\t<!ELEMENT options (option)*>')
    lines.append('\t<!ELEMENT option EMPTY>')
    lines.append('\t<!ATTLIST option name CDATA #REQUIRED')
    lines.append('\t\t\t\t\t value CDATA #REQUIRED>')
    lines.append('\t<!ELEMENT romlist (rom)*>')
    lines.append('\t<!ATTLIST romlist archive CDATA #IMPLIED>')
    lines.append('\t<!ELEMENT rom (#PCDATA)>')
    lines.append('\t<!ATTLIST rom type CDATA #REQUIRED')
    lines.append('\t\t\t\t  offset CDATA #IMPLIED')
    lines.append('\t\t\t\t  crc32 CDATA #IMPLIED>')
    lines.append('\t<!ELEMENT titlelist (title|range)*>')
    lines.append('\t<!ELEMENT title (#PCDATA)>')
    lines.append('\t<!ATTLIST title code CDATA #REQUIRED')
    lines.append('\t\t\t\t\ttype CDATA #IMPLIED>')
    lines.append('\t<!ELEMENT range (#PCDATA)>')
    lines.append('\t<!ATTLIST range min CDATA #REQUIRED')
    lines.append('\t\t\t\t\tmax CDATA #REQUIRED')
    lines.append('\t\t\t\t\textcode CDATA #IMPLIED')
    lines.append('\t\t\t\t\tstart CDATA #IMPLIED>')
    lines.append(']>')
    lines.append('<gamelist date="2026/12/01">')
    lines.append('\t<game>')
    lines.append('\t\t<name>[PC-9801] IBGM Test Pack(86)</name>')
    lines.append('\t\t<driver type="86">pc98dos</driver>')
    lines.append('\t\t<driveralias type="NEC PC-9801">TEST</driveralias>')
    lines.append('\t\t<options>')
    lines.append('\t\t\t<option name="clockmul" value="8"/>')
    lines.append('\t\t</options>')
    lines.append('\t\t<romlist archive="ibgm_extra">')
    lines.append('\t\t\t<rom type="file" offset="-1">IBGM.EXE</rom>')
    lines.append('\t\t\t<rom type="file" offset="-1">IBGMP.COM</rom>')
    for off, name, label, ln in tracks:
        lines.append('\t\t\t<rom type="file" offset="0x%02X">%s</rom>' % (off, name))
    lines.append('\t\t\t<rom type="shell" offset="0">IBGM -J</rom>')
    lines.append('\t\t\t<rom type="shell" offset="0">IBGMP</rom>')
    lines.append('\t\t</romlist>')
    lines.append('\t\t<titlelist>')
    lines.append('\t\t\t<title code="0x00">演奏停止</title>')
    for off, name, label, ln in tracks:
        lines.append('\t\t\t<title code="0x%02X">%s' % (off, label.replace('&', 'and')) + '</title>')
    lines.append('\t\t</titlelist>')
    lines.append('\t</game>')
    lines.append('</gamelist>')
    OUT_XML.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('XML:', OUT_XML)


if __name__ == '__main__':
    main()
