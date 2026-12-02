# -*- coding: utf-8 -*-
"""GBGM（ZAVAS II / Glodia）的 GM→FM 表 → WOPN。

数据来源：tools/gbgm_cal.py 喂 128 program 探针抓到的寄存器写入流
（build/audit/gbgm_pairs.txt），按 key-on 切段，每段 29 条（24 个音色寄存器 + 0xB0，
其中 0x80-0x8C 先被清一次再写，取最后一次的值）。

输出：drivers/gbgm/tables/GBGM_GM.WOPN
  * 128 个旋律槽，槽号 = GM program 号，名字用 GM 标准名（方便在 OPN2BE 里试听）
  * GBGM 是 OPN（YM2203，3 个 FM 槽），没有 FM 鼓表，所以不带打击乐
"""
import math
import struct
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
SRC = ROOT / 'build' / 'audit' / 'gbgm_pairs.txt'
OUT = ROOT / 'drivers' / 'gbgm' / 'tables' / 'GBGM_GM.WOPN'
DRUMS = Path(r'D:\Foobar2000\soundfont\fmmidi.wopn')

GM = [
    'Acoustic Grand Piano', 'Bright Acoustic Piano', 'Electric Grand Piano', 'Honky-tonk Piano',
    'Electric Piano 1', 'Electric Piano 2', 'Harpsichord', 'Clavi',
    'Celesta', 'Glockenspiel', 'Music Box', 'Vibraphone',
    'Marimba', 'Xylophone', 'Tubular Bells', 'Dulcimer',
    'Drawbar Organ', 'Percussive Organ', 'Rock Organ', 'Church Organ',
    'Reed Organ', 'Accordion', 'Harmonica', 'Tango Accordion',
    'Acoustic Guitar (nylon)', 'Acoustic Guitar (steel)', 'Electric Guitar (jazz)',
    'Electric Guitar (clean)', 'Electric Guitar (muted)', 'Overdriven Guitar',
    'Distortion Guitar', 'Guitar Harmonics',
    'Acoustic Bass', 'Electric Bass (finger)', 'Electric Bass (pick)', 'Fretless Bass',
    'Slap Bass 1', 'Slap Bass 2', 'Synth Bass 1', 'Synth Bass 2',
    'Violin', 'Viola', 'Cello', 'Contrabass',
    'Tremolo Strings', 'Pizzicato Strings', 'Orchestral Harp', 'Timpani',
    'String Ensemble 1', 'String Ensemble 2', 'Synth Strings 1', 'Synth Strings 2',
    'Choir Aahs', 'Voice Oohs', 'Synth Voice', 'Orchestra Hit',
    'Trumpet', 'Trombone', 'Tuba', 'Muted Trumpet',
    'French Horn', 'Brass Section', 'Synth Brass 1', 'Synth Brass 2',
    'Soprano Sax', 'Alto Sax', 'Tenor Sax', 'Baritone Sax',
    'Oboe', 'English Horn', 'Bassoon', 'Clarinet',
    'Piccolo', 'Flute', 'Recorder', 'Pan Flute',
    'Blown Bottle', 'Shakuhachi', 'Whistle', 'Ocarina',
    'Lead 1 (square)', 'Lead 2 (sawtooth)', 'Lead 3 (calliope)', 'Lead 4 (chiff)',
    'Lead 5 (charang)', 'Lead 6 (voice)', 'Lead 7 (fifths)', 'Lead 8 (bass+lead)',
    'Pad 1 (new age)', 'Pad 2 (warm)', 'Pad 3 (polysynth)', 'Pad 4 (choir)',
    'Pad 5 (bowed)', 'Pad 6 (metallic)', 'Pad 7 (halo)', 'Pad 8 (sweep)',
    'FX 1 (rain)', 'FX 2 (soundtrack)', 'FX 3 (crystal)', 'FX 4 (atmosphere)',
    'FX 5 (brightness)', 'FX 6 (goblins)', 'FX 7 (echoes)', 'FX 8 (sci-fi)',
    'Sitar', 'Banjo', 'Shamisen', 'Koto',
    'Kalimba', 'Bagpipe', 'Fiddle', 'Shanai',
    'Tinkle Bell', 'Agogo', 'Steel Drums', 'Woodblock',
    'Taiko Drum', 'Melodic Tom', 'Synth Drum', 'Reverse Cymbal',
    'Guitar Fret Noise', 'Breath Noise', 'Seashore', 'Bird Tweet',
    'Telephone Ring', 'Helicopter', 'Applause', 'Gunshot',
]
REG_GROUPS = (0x00, 0x10, 0x20, 0x30, 0x40, 0x50)
REG_OFFSET = (0x00, 0x04, 0x08, 0x0C)      # 驱动寄存器顺序 = OP1,OP3,OP2,OP4
SLOT_OFFSET = (0x00, 0x08, 0x04, 0x0C)     # WOPN 槽位顺序 = OP1,OP2,OP3,OP4（换回中间两个）


def segments():
    pairs = []
    for line in SRC.read_text(encoding='utf-8').splitlines():
        a, b = line.split()
        pairs.append((int(a, 16), int(b, 16)))
    out, cur = [], {}
    for r, v in pairs:
        if 0x30 <= r <= 0x8F or r == 0xB0:
            cur[r] = v                    # 后写覆盖先写（0x80-0x8C 先清后写）
        elif r == 0x28 and (v & 0xF0):
            out.append(dict(cur))
            cur = {}
    # 第 0 段是"还没收到 PC 时的默认音色"，program 0 从第 1 段开始
    return out[1:129]


def build_inst(prog, regs, shift=0):
    b = bytearray(69)
    nm = GM[prog][:31].encode('ascii', 'replace')
    b[0:len(nm)] = nm
    struct.pack_into('>h', b, 32, 0)      # note_offset
    b[34] = 0                             # velocity offset
    b[35] = regs.get(0xB0, 0)             # FB / ALG
    b[36] = 0                             # lfosens
    for slot, off in enumerate(SLOT_OFFSET):
        for k, delta in enumerate(REG_GROUPS):
            v = regs.get(0x30 + off + delta, 0)
            if delta == 0x10 and shift:                # 只动 TL（0x40 组）
                v = max(0, v - shift)
            b[37 + slot * 7 + k] = v
        b[37 + slot * 7 + 6] = 0          # SSG-EG（GBGM 不写）
    struct.pack_into('>H', b, 65, 1)      # delay_on 非零，否则 v2 判为空
    struct.pack_into('>H', b, 67, 1)
    return b


def carriers(alg):
    if alg <= 3:
        return [3]
    if alg == 4:
        return [2, 3]
    if alg in (5, 6):
        return [1, 2, 3]
    return [0, 1, 2, 3]


def shift_for(regs):
    """和 IBGM 那套一致：按载波振幅之和反算提升量，封顶 +9 dB。"""
    alg = regs.get(0xB0, 0) & 7
    amp = sum(10 ** (-regs.get(0x40 + REG_OFFSET[c], 0) * 0.75 / 20.0) for c in carriers(alg))
    if amp <= 0:
        return 0
    db = min(9.0, 20 * math.log10(0.90 / amp))
    return max(0, int(round(db / 0.75)))


seg = segments()
if len(seg) < 128:
    raise SystemExit('只切出 %d 段' % len(seg))


def drum_bank():
    """整块拷 fmmidi.wopn 的打击乐库（和 IBGM 那份用同一套，A/B 时口径一致）。"""
    d = DRUMS.read_bytes()
    mel = struct.unpack_from('>H', d, 13)[0]
    dp = 18 + 34 * (mel + struct.unpack_from('>H', d, 15)[0]) + 69 * 128 * mel
    out = bytearray()
    for i in range(128):
        q = dp + i * 69
        inst = bytearray(d[q:q + 69])
        don, doff = struct.unpack_from('>H', inst, 65)[0], struct.unpack_from('>H', inst, 67)[0]
        if don == 0 and doff == 0:
            inst = bytearray(69)
        else:
            inst[0:32] = ('DR%d' % i).encode('ascii').ljust(32, b'\x00')
        out += inst
    return bytes(out)


def write_bank(path, normalize):
    out = bytearray()
    out += b'WOPN2-B2NK\x00'
    out += struct.pack('<H', 2)               # 版本
    out += struct.pack('>H', 1)               # 旋律 bank 数
    out += struct.pack('>H', 1)               # 打击乐 bank 数（必须 ≥1，见下）
    out += bytes([0])                         # flags：bit4=0 → OPN2（GBGM 是 YM2203）
    out += b'GBGM GM (OPN)'.ljust(32, b'\x00') + bytes([0, 0])
    out += b'(no FM drums)'.ljust(32, b'\x00') + bytes([0, 0])
    shifts = []
    for p in range(128):
        sh = shift_for(seg[p]) if normalize else 0
        shifts.append(sh)
        out += build_inst(p, seg[p], sh)
    # GBGM 的鼓走 SSG，驱动里没有 FM 鼓音色；这里和 IBGM 那份一样，
    # 从 fmmidi.wopn 整块拷一套 FM 鼓库过来，让 bank 在播放器里能直接出鼓。
    out += drum_bank()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(out))
    return len(out), shifts


n1, shifts = write_bank(OUT, normalize=True)
n2, _ = write_bank(OUT.with_name('GBGM_GM_raw.WOPN'), normalize=False)
uniq = len({tuple(sorted(s.items())) for s in seg})
print('%s  %d 字节（已归一提电平）' % (OUT.name, n1))
print('%s  %d 字节（原始电平）' % ('GBGM_GM_raw.WOPN', n2))
print('128 个 program，去重后 %d 种音色' % uniq)
print('alg 分布:', {a: sum(1 for s in seg if (s.get(0xB0, 0) & 7) == a) for a in range(8)})
print('TL 提升分布:', {k: shifts.count(k) for k in sorted(set(shifts))})
