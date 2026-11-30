# -*- coding: utf-8 -*-
"""把已确认的 GM→FM 表整理成可公开的、SCI1 patch 风格的 JSON。

参照 SCI1 patch 文件的结构（见 drivers/mfd/docs/MFD-EXE-HANDOFF.md §4）：

    patchMap[128] / patchKeyShift[128] / patchVolumeAdjust[128] /
    percMap[128] / velocityMapIndex[128] + velocityMap[4][128]

输入：成对的两份 WOPN（原始电平 + 已归一电平），两者相减即得每条音色的 TL 提升量。
输出：community/pc98-gm-fm/<id>.json
"""
import json
import struct
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
OUT = ROOT / 'community' / 'pc98-gm-fm'

GM = [
    'Acoustic Grand Piano', 'Bright Acoustic Piano', 'Electric Grand Piano', 'Honky-tonk Piano',
    'Electric Piano 1', 'Electric Piano 2', 'Harpsichord', 'Clavi',
    'Celesta', 'Glockenspiel', 'Music Box', 'Vibraphone', 'Marimba', 'Xylophone',
    'Tubular Bells', 'Dulcimer', 'Drawbar Organ', 'Percussive Organ', 'Rock Organ',
    'Church Organ', 'Reed Organ', 'Accordion', 'Harmonica', 'Tango Accordion',
    'Acoustic Guitar (nylon)', 'Acoustic Guitar (steel)', 'Electric Guitar (jazz)',
    'Electric Guitar (clean)', 'Electric Guitar (muted)', 'Overdriven Guitar',
    'Distortion Guitar', 'Guitar Harmonics', 'Acoustic Bass', 'Electric Bass (finger)',
    'Electric Bass (pick)', 'Fretless Bass', 'Slap Bass 1', 'Slap Bass 2',
    'Synth Bass 1', 'Synth Bass 2', 'Violin', 'Viola', 'Cello', 'Contrabass',
    'Tremolo Strings', 'Pizzicato Strings', 'Orchestral Harp', 'Timpani',
    'String Ensemble 1', 'String Ensemble 2', 'Synth Strings 1', 'Synth Strings 2',
    'Choir Aahs', 'Voice Oohs', 'Synth Voice', 'Orchestra Hit',
    'Trumpet', 'Trombone', 'Tuba', 'Muted Trumpet', 'French Horn', 'Brass Section',
    'Synth Brass 1', 'Synth Brass 2', 'Soprano Sax', 'Alto Sax', 'Tenor Sax',
    'Baritone Sax', 'Oboe', 'English Horn', 'Bassoon', 'Clarinet',
    'Piccolo', 'Flute', 'Recorder', 'Pan Flute', 'Blown Bottle', 'Shakuhachi',
    'Whistle', 'Ocarina', 'Lead 1 (square)', 'Lead 2 (sawtooth)', 'Lead 3 (calliope)',
    'Lead 4 (chiff)', 'Lead 5 (charang)', 'Lead 6 (voice)', 'Lead 7 (fifths)',
    'Lead 8 (bass+lead)', 'Pad 1 (new age)', 'Pad 2 (warm)', 'Pad 3 (polysynth)',
    'Pad 4 (choir)', 'Pad 5 (bowed)', 'Pad 6 (metallic)', 'Pad 7 (halo)',
    'Pad 8 (sweep)', 'FX 1 (rain)', 'FX 2 (soundtrack)', 'FX 3 (crystal)',
    'FX 4 (atmosphere)', 'FX 5 (brightness)', 'FX 6 (goblins)', 'FX 7 (echoes)',
    'FX 8 (sci-fi)', 'Sitar', 'Banjo', 'Shamisen', 'Koto', 'Kalimba', 'Bagpipe',
    'Fiddle', 'Shanai', 'Tinkle Bell', 'Agogo', 'Steel Drums', 'Woodblock',
    'Taiko Drum', 'Melodic Tom', 'Synth Drum', 'Reverse Cymbal',
    'Guitar Fret Noise', 'Breath Noise', 'Seashore', 'Bird Tweet',
    'Telephone Ring', 'Helicopter', 'Applause', 'Gunshot',
]


def load(path):
    d = Path(path).read_bytes()
    mel = struct.unpack_from('>H', d, 13)[0]
    p0 = 18 + 34 * (mel + struct.unpack_from('>H', d, 15)[0])
    out = []
    for i in range(128):
        q = p0 + i * 69
        blank = struct.unpack_from('>H', d, q + 65)[0] == 0 and struct.unpack_from('>H', d, q + 67)[0] == 0
        ops = []
        for k in range(4):
            o = q + 37 + k * 7
            ops.append(bytes(d[o:o + 7]))
        out.append(None if blank else {
            'alg': d[q + 35] & 7,
            'fb': d[q + 35] >> 3,
            'lfosens': d[q + 36],
            'ops': ops,
        })
    return out


def decode(op):
    dtmul, tl, ksar, amd1r, d2r, slrr, eg = op
    return {'dt': dtmul >> 4, 'mul': dtmul & 15, 'tl': tl,
            'ks': ksar >> 6, 'ar': ksar & 31,
            'am': amd1r >> 7, 'd1r': amd1r & 31,
            'd2r': d2r & 31, 'sl': slrr >> 4, 'rr': slrr & 15, 'eg': eg}


def build(idn, title, meta, raw_path, norm_path, ssg=None):
    raw, norm = load(raw_path), load(norm_path)
    patches = []
    for i in range(128):
        if raw[i] is None:
            patches.append(None)
            continue
        # 取各算子的最大差值：TL 低于 shift 的算子会被 max(0,…) 截断，用 op0 单点反推会算小
        shift = max(raw[i]['ops'][k][1] - norm[i]['ops'][k][1] for k in range(4))
        patches.append({
            'index': i,
            'gm_program': i,
            'gm_name': GM[i],
            'alg': raw[i]['alg'],
            'fb': raw[i]['fb'],
            'lfosens': raw[i]['lfosens'],
            'tl_shift': shift,
            'ops': [decode(o) for o in raw[i]['ops']],
            'raw': ' '.join(o.hex() for o in raw[i]['ops']),
        })
    doc = {
        'format': 'pc98-gm-fm-table',
        'format_version': 1,
        'id': idn,
        'title': title,
        'generated': '2026-11-30',
        'source': meta,
        'schema': {
            'patchMap': 'GM program (0-127) → index into patches[]',
            'patchKeyShift': 'semitones added to the incoming note (0 = as-is)',
            'patchVolumeAdjust': 'dB adjustment applied on top of the patch (0 = none)',
            'percMap': 'MIDI note (0-127) → patch index; -1 = not routed to FM',
            'velocityMapIndex': 'per-program index into velocityMap[]',
            'velocityMap': 'MIDI velocity (0-127) → TL-domain attenuation; 127 = no attenuation',
            'patches[].ops[]': 'WOPN/OPN operator encoding: (DT<<4|MUL), TL, (KS<<6|AR), '
                               '(AM<<7|D1R), D2R, (SL<<4|RR), SSG-EG — same order as registers '
                               '0x30/0x34/0x38/0x3C, 0x40..0x8F',
            'patches[].tl_shift': 'value SUBTRACTED from all four TLs to reach the normalized '
                                  '(louder) bank; 0 = bank is already at raw level',
        },
        'patchMap': list(range(128)),
        'patchKeyShift': [0] * 128,
        'patchVolumeAdjust': [0] * 128,
        'percMap': [-1] * 128,
        'velocityMapIndex': [0] * 128,
        'velocityMap': [[127] * 128],
        'velocity_map_measured': False,
        'level_normalization': {
            'rule': 'per-patch: sum of carrier amplitudes → target 0.90 full scale, cap +9 dB; '
                    'all four operators shifted equally so the modulation index is unchanged',
            'target_sum': 0.9,
            'max_boost_db': 9.0,
        },
        'patches': patches,
    }
    if ssg is not None:
        doc['percussion_ssg'] = ssg
    return doc


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    ibgm_ssg = json.loads((ROOT / 'drivers' / 'ibgm' / 'tables' / 'drum_ssg_map.json')
                          .read_text(encoding='utf-8'))
    ibgm = build(
        'ibgm', 'IBGM — Kuni & T.Ike “Music Driver & MIDIemulator” GM→FM table',
        {
            'driver': 'IBGM',
            'driver_file': 'IBGM.EXE',
            'driver_size': 17240,
            'vendor_string': 'Music Driver & MIDIemulator Ver1.00 (c)1994-1997 Kuni & T.Ike',
            'chip': 'OPNA / YM2608',
            'games': 'Sunsoft 明星之梦(photog_98)、KSS Striders、Nihon Plantec Ryouki/Ryouki2、'
                     'T2 nzkykg、Janis gtriangl、Great sinwaden 等 11 部',
            'builds_verified_identical': ['photog_98', 'ryouki_98', 'ryouki2_98', 'striders_98', 'sinwaden_98'],
            'builds_with_own_table': ['nzkykg_98', 'gtriangl_98'],
            'capture': '驱动在 Unicorn 中运行（DOS + PC-98 OPNA 桩），喂 128 个 program change 的'
                       '探针 SMF（GM format 0），按 key-on 切段抓 0x30–0x8F 与 0xB0 的写入',
            'reference': 'drivers/ibgm/docs/IBGM.md',
        },
        ROOT / 'drivers' / 'ibgm' / 'tables' / 'IBGM_GM_raw.WOPN',
        ROOT / 'drivers' / 'ibgm' / 'tables' / 'IBGM_GM.WOPN',
        ssg={k: v for k, v in ibgm_ssg.items() if k != '_meta'} | {'_meta': ibgm_ssg.get('_meta')},
    )
    (OUT / 'ibgm.json').write_text(json.dumps(ibgm, ensure_ascii=False, indent=1), encoding='utf-8')

    gbgm_ssg = json.loads((ROOT / 'drivers' / 'gbgm' / 'tables' / 'drum_ssg_map.json')
                          .read_text(encoding='utf-8'))
    gbgm = build(
        'gbgm', 'GBGM — Glodia “gbgm” GM→FM table (ZAVAS II)',
        {
            'driver': 'GBGM',
            'driver_file': 'GBGM.EXE',
            'driver_size': 16448,
            'vendor_string': '(none — the binary contains no strings at all)',
            'chip': 'OPN / YM2203 (3 FM channels)',
            'games': 'Glodia ZAVAS II -メヒテの大予言- (zavas298)',
            'invocation': 'HOOT: shell “gbgm -a” then “gbgmp”; driver hooks INT 52h, '
                          'AH=3 reset then AX=0x0204 with DS:SI = song bytes',
            'capture': '装 TSR 后用 INT 52h 播放、反复调 INT 08h 推进；按 key-on 切 128 段',
            'reference': 'drivers/gbgm/docs/GBGM.md',
        },
        ROOT / 'drivers' / 'gbgm' / 'tables' / 'GBGM_GM_raw.WOPN',
        ROOT / 'drivers' / 'gbgm' / 'tables' / 'GBGM_GM.WOPN',
        ssg={k: v for k, v in gbgm_ssg.items() if k != '_meta'} | {'_meta': gbgm_ssg.get('_meta')},
    )
    (OUT / 'gbgm.json').write_text(json.dumps(gbgm, ensure_ascii=False, indent=1), encoding='utf-8')

    for name, doc in (('ibgm', ibgm), ('gbgm', gbgm)):
        n = sum(1 for p in doc['patches'] if p)
        print('%-6s → %s.json   %d 条音色' % (name, name, n))


if __name__ == '__main__':
    main()
