# -*- coding: utf-8 -*-
"""把 IBGM 的数据表从活镜像导出成独立 JSON（复刻实现只依赖这个文件）。

区域来源见 docs/IBGM-CODE.md §1 的数据表清单；地址全部由反汇编确认：

    0x0E00  128×32   音色表（note-on 时 si = 0xE00 + program*32）
    0x1E48  12       颤音三角波（0x2913 用）
    0x1F4C  16 word  RHY 鼓映射（note 35-50 → 掩码/音量寄存器）
    0x1F6C  16       SSG 电平慢衰减开关位图（按 program）
    0x1F7C  12 word  SSG 音高基址（按半音）
    0x1F94  192 word SSG 音高表（一个八度，每半音 16 项）
    0x2114  8        算子载波掩码（按 0xB0&7）
    0x211C  12 word  FM 音高基址（按半音）
    0x21B4  384 word FM fnum 表（一个八度，每半音 32 项）
    0x24F6  16×4     SSG 鼓兜底表（note 35-50）
    0x2536  ...      SSG 鼓参数流

用法：
    python tools/ibgm_extract_tables.py [--pack photog_98]
产物：
    drivers/ibgm/tables/ibgm_code_tables.json
"""
import argparse
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'drivers' / 'msdrv' / 'src'))

from _mfd_play import Runner                       # noqa: E402
from _pc98_env import Pc98Env                      # noqa: E402
from exe_load import lin                           # noqa: E402

CS_SEG = 0x1010

# 各 build 的表位置不同（有的整体平移，有的只挪个别表），所以**每张表用内容锚点单独定位**。
# 锚点都是"内容独一无二"的字节串或指针表结构：
CARRIER_PAT = bytes([0x08, 0x08, 0x08, 0x08, 0x0C, 0x0E, 0x0E, 0x0F])   # 载波掩码 8 字节
BITMAP_PAT = bytes([0xFF, 0xFF, 0x00, 0xF8, 0x00, 0x07, 0x01, 0x00])     # SSG 衰减位图前 8 字节
# photog 的音色记录 0：族 A 各 build 与它逐字节相同（族 B 靠代码里的 `shl si,5 / add si,imm` 定位）
VOICE0_PAT = bytes([0x01, 0x03, 0x08, 0x01, 0x24, 0x33, 0x1D, 0x09,
                    0x9F, 0x9F, 0xDF, 0x9F, 0x03, 0x02, 0x11, 0x05])


class Env(Pc98Env, Runner):
    pass


def live_image(pack):
    src = Path(r'D:\GamedataUnpack\hoot20251231\pc98') / (pack + '.zip')
    z = zipfile.ZipFile(src)
    vfs = {n.upper(): z.read(n) for n in z.namelist() if not n.endswith('/')}
    tmp = ROOT / 'build' / '_ibgm' / 'IBGM_t.EXE'
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(vfs['IBGM.EXE'])
    L = Env(str(tmp), vfs, b'', cmdline='-J')
    L.hook_ints()
    L.run(2_000_000)
    size = L.mz['size'] - L.mz['hdr']
    return bytes(L.uc.mem_read(lin(CS_SEG, 0), size))


def _find_all(img, pat):
    out, i = [], img.find(pat)
    while i >= 0:
        out.append(i)
        i = img.find(pat, i + 1)
    return out


def _word(img, a):
    return img[a] | (img[a + 1] << 8)


def locate(img):
    """按内容锚点定位每张表，返回 {名字: 地址}。定位失败抛 RuntimeError。"""
    car = _find_all(img, CARRIER_PAT)
    bm = _find_all(img, BITMAP_PAT)
    if len(car) != 1:
        raise RuntimeError('载波掩码锚点不唯一：%s' % [hex(x) for x in car])
    if len(bm) != 1:
        raise RuntimeError('SSG 位图锚点不唯一：%s' % [hex(x) for x in bm])
    carrier, bitmap = car[0], bm[0]

    # 音色表：优先用代码里的 `shl si,5` + `add si,imm16`；否则用族 A 的记录 0 字节模式
    voices = None
    for i in range(len(img) - 5):
        if img[i] == 0xC1 and img[i + 1] == 0xE6 and img[i + 2] == 0x05:
            for j in range(i + 3, min(i + 16, len(img) - 3)):
                if img[j] == 0x81 and img[j + 1] == 0xC6:
                    voices = _word(img, j + 2)
                    break
            if voices is not None:
                break
    if voices is None:
        hits = _find_all(img, VOICE0_PAT)
        if len(hits) != 1:
            raise RuntimeError('音色表基址定位失败（代码扫描与记录 0 模式都没命中唯一值）：%s'
                               % [hex(x) for x in hits])
        voices = hits[0]

    # SSG 音高基址表紧跟在位图之后（0x10 字节）
    ssg_pitch = bitmap + 0x10
    ssg_tone = _word(img, ssg_pitch)
    fm_pitch = carrier + 8
    fm_fnum = _word(img, fm_pitch)
    rhy_map = bitmap - 0x20

    # 鼓兜底表：16 项 (参数流指针, id, 优先级)，指针递增并落在表后不远处
    drum = None
    for a in range(0, len(img) - 64, 2):
        ptrs = [_word(img, a + 4 * i) for i in range(16)]
        ids = [img[a + 4 * i + 2] for i in range(16)]
        pri = [img[a + 4 * i + 3] for i in range(16)]
        if (all(1 <= x <= 3 for x in ids) and all(p >= 0x20 for p in pri)
                and all(ptrs[i + 1] > ptrs[i] for i in range(15))
                and all(a + 0x20 < p < a + 0x400 for p in ptrs)):
            drum = a
            break
    if drum is None:
        raise RuntimeError('鼓兜底表定位失败')

    tables = {
        'voices': voices, 'vibrato': None, 'rhy_map': rhy_map, 'bitmap': bitmap,
        'ssg_pitch': ssg_pitch, 'ssg_tone': ssg_tone,
        'carrier': carrier, 'fm_pitch': fm_pitch, 'fm_fnum': fm_fnum,
        'drum_map': drum, 'drum_stream': _word(img, drum),
    }
    # 自检锚点关系（音高基址表必须是等差指针表）
    fmq = [_word(img, fm_pitch + 2 * i) for i in range(12)]
    ssq = [_word(img, ssg_pitch + 2 * i) for i in range(12)]
    if not all(fmq[i + 1] - fmq[i] == 0x40 for i in range(11)):
        raise RuntimeError('FM 音高基址表不成立：%s' % ['%04X' % w for w in fmq])
    if not all(ssq[i + 1] - ssq[i] == 0x20 for i in range(11)):
        raise RuntimeError('SSG 音高基址表不成立：%s' % ['%04X' % w for w in ssq])
    # 颤音表：用 12 字节内容模式（唯一）
    vib = _find_all(img, bytes([0x01, 0x04, 0x07, 0x08, 0x07, 0x04,
                                0xFF, 0xFC, 0xF9, 0xF8, 0xF9, 0xFC]))
    if len(vib) != 1:
        raise RuntimeError('颤音表锚点不唯一：%s' % [hex(x) for x in vib])
    tables['vibrato'] = vib[0]
    # INT14 尾部每拍写的 0x27（定时器控制）：各 build 不同（photog=0x7F, nzkykg=0x3F …）
    tc = [img[i + 1] for i in range(len(img) - 3)
          if img[i] == 0xB0 and img[i + 2] == 0xB4 and img[i + 3] == 0x27]
    tables['timer_ctrl'] = tc[0] if tc else 0x7F
    # ch2 的 CSM 分支（写 0xA8-0xAE）只有部分 build 有：看代码里有没有 mov ah,0xAC/0xAE/0xA8/0xAD
    tables['csm_ch2'] = all(img.find(bytes([0xB4, r])) >= 0 for r in (0xA8, 0xAC, 0xAD, 0xAE))
    return tables


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pack', default='photog_98')
    ap.add_argument('--out', default=None, help='输出 JSON（默认 drivers/ibgm/tables/ibgm_code_tables.json）')
    ap.add_argument('--shift', default=None,
                    help='表基址相对 photog 的偏移（0x%X 之类）；默认自动探测' % 0)
    args = ap.parse_args()

    d = live_image(args.pack)
    loc = locate(d)
    print('表定位（%s）：' % args.pack)
    for k, v in loc.items():
        print('  %-12s @0x%04X' % (k, v))

    def words(a, n):
        return [d[a + 2 * i] | (d[a + 2 * i + 1] << 8) for i in range(n)]

    def bytes_(a, n):
        return list(d[a:a + n])

    out = {
        '_meta': {
            'source': '%s / IBGM.EXE（-J 装完的活镜像）' % args.pack,
            'generator': 'tools/ibgm_extract_tables.py',
            'spec': 'drivers/ibgm/docs/IBGM-CODE.md',
            'tables_at': {k: '0x%04X' % v for k, v in loc.items()},
            'notes': {
                'voices': '128 条 × 32 字节；布局见 IBGM-CODE.md §5.2',
                'fm_fnum': 'fm_pitch_base 是**相对 fm_fnum 起点的字节偏移**；'\
                '一个八度：12 半音 × 32 步；addr = fm_pitch_base[sem] + bend*s/128，'
                           '越界按 ±0x300 与 octave±0x10 归一',
                'ssg_tone': '一个八度：12 半音 × 16 步；addr = ssg_pitch_base[sem] + bend*s/256，'
                            '夹在 ssg_tone 起点之后的一个八度内（±0x180）',
                'rhy_map': 'word: 高字节 bh&0x3F=触发掩码, bh&0xC0=音量高位, 低字节=音量寄存器',
                'ssg_drum': '参数流指针是镜像内地址，参数流字节从 ssg_drum_stream_base 起',
            },
        },
        'voices': [bytes_(loc['voices'] + 32 * i, 32) for i in range(128)],
        'vibrato': bytes_(loc['vibrato'], 12),
        # RHY 表后面紧跟着 SSG 衰减位图/音高表；驱动对 note>50 没有边界检查，
        # 会读到那些数据当鼓参数（PGF_07 就撞上了：note 51 → 全鼓齐发 + 写 reg 0xFF）。
        # 为了和真驱动逐字节一致，这里把 35..127 的"表"整段导出。
        'rhy_map': words(loc['rhy_map'], 128 - 35 + 4),
        'ssg_decay_bitmap': bytes_(loc['bitmap'], 16),
        # 音高基址表存**相对偏移**（相对各自的数据表起点），这样实现不必知道 build 的绝对地址
        'ssg_pitch_base': [w - loc['ssg_tone'] for w in words(loc['ssg_pitch'], 12)],
        'ssg_tone': words(loc['ssg_tone'], 192),
        'carrier_mask': bytes_(loc['carrier'], 8),
        'fm_pitch_base': [w - loc['fm_fnum'] for w in words(loc['fm_pitch'], 12)],
        'fm_fnum': words(loc['fm_fnum'], 384),
        'ssg_drum_map': [{'note': 35 + i,
                          'stream': words(loc['drum_map'] + 4 * i, 1)[0] - loc['drum_stream'],
                          'id': d[loc['drum_map'] + 4 * i + 2],
                          'priority': d[loc['drum_map'] + 4 * i + 3]} for i in range(16)],
        'ssg_drum_streams': bytes_(loc['drum_stream'], 0x250),
        'ssg_drum_stream_base': 0,        # 偏移制：流指针都是相对偏移
        'timer_ctrl': loc['timer_ctrl'],
        'csm_ch2': loc['csm_ch2'],
    }

    # 自检：算出来的表必须"像"表
    problems = []
    fm = out['fm_fnum']
    if not all(fm[i] <= fm[i + 1] for i in range(len(fm) - 1)):
        problems.append('FM fnum 表不单调')
    ssg = out['ssg_tone']
    if not all(ssg[i] >= ssg[i + 1] for i in range(len(ssg) - 1)):
        problems.append('SSG 音高表不单调')
    if out['carrier_mask'] != [0x08, 0x08, 0x08, 0x08, 0x0C, 0x0E, 0x0E, 0x0F]:
        problems.append('载波掩码不是 08 08 08 08 0C 0E 0E 0F：%s'
                        % ' '.join('%02X' % b for b in out['carrier_mask']))
    if len({tuple(v) for v in out['voices']}) < 100:
        problems.append('音色表去重后只有 %d 条，可能错位'
                        % len({tuple(v) for v in out['voices']}))

    dst = Path(args.out) if args.out else (ROOT / 'drivers' / 'ibgm' / 'tables' / 'ibgm_code_tables.json')
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(out, indent=1), encoding='utf-8')
    print('导出 %s' % dst)
    print('  音色 %d 条，FM fnum %d 项，SSG tone %d 项，RHY 表 %d 项'
          % (len(out['voices']), len(out['fm_fnum']), len(out['ssg_tone']),
             len(out['rhy_map'])))
    if problems:
        print('  自检有疑点（结果可能不对，先核对 shift）：')
        for p in problems:
            print('    - %s' % p)
    else:
        print('  自检通过：FM 表递增 / SSG 表递减 / 载波掩码 = %02X %02X %02X %02X %02X %02X %02X %02X'
              % tuple(out['carrier_mask']))


if __name__ == '__main__':
    main()
