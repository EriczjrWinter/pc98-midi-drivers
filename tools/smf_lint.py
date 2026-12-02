# -*- coding: utf-8 -*-
"""SMF 体检：把"文件本身不规整"和"解析器的问题"分开。

检查项：
  * 头部 ntrk 与实际 MTrk 块数是否一致
  * 每个 MTrk 的声明长度、FF 2F（end of track）位置、块末/文件末是否对齐
  * FF 2F 之后是否还有残余数据（拼接/垃圾常见形态）
  * 最后一个"旋律音"（非 ch9）的 tick 与总长之比 —— 判断"后面只剩鼓"是文件还是播放
  * division + tempo → 时长

用法：python tools/smf_lint.py <file.mid> [...]
"""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'drivers' / 'ibgm'))
import ibgm  # noqa: E402


def chunks(d):
    hlen, fmt, ntrk, div = struct.unpack_from('>IHHH', d, 4)
    out = []
    pos = 8 + hlen
    while pos + 8 <= len(d) and d[pos:pos + 4] == b'MTrk':
        ln = struct.unpack_from('>I', d, pos + 4)[0]
        out.append((pos, ln, min(pos + 8 + ln, len(d))))
        pos += 8 + ln
    return fmt, ntrk, div, out


def lint(path):
    d = Path(path).read_bytes()
    print('=' * 76)
    print(Path(path).name)
    fmt, ntrk, div, ch = chunks(d)
    print('  头: format=%d ntrk=%d div=%d  文件 %d 字节' % (fmt, ntrk, div, len(d)))
    print('  实际 MTrk 块: %d 个   %s' % (len(ch), '一致' if len(ch) == ntrk else '★ 与头部不符'))
    for k, (pos, ln, end) in enumerate(ch):
        e2f = [i for i in range(pos + 8, min(end, len(d)) - 1)
               if d[i] == 0xFF and d[i + 1] == 0x2F]
        tail = len(d) - end
        print('    #%d @%d 声明 %d 字节 → 实际到 %d；FF2F %s；块后残余 %d 字节%s'
              % (k, pos, ln, end,
                 ('@%d' % e2f[0]) if e2f else '缺失',
                 tail, '  ★ 文件比轨道长，尾部有数据' if tail > 0 else ''))
    extra = len(d) - (ch[-1][2] if ch else 8)
    if extra > 0:
        head = d[len(d) - extra:len(d) - extra + 16].hex()
        print('    尾部残余 %d 字节，开头: %s' % (extra, head))

    try:
        div2, evs = ibgm.parse_smf(d)
    except Exception as e:
        print('  ★ 解析失败:', e)
        return
    notes = [e for e in evs if e.kind == 'note' and e.b]
    if not notes:
        print('  没有音符')
        return
    tempo = next(((e.extra[0] << 16) | (e.extra[1] << 8) | e.extra[2]
                  for e in evs if e.kind == 'tempo'), 500000)
    tps = 1e6 / tempo * div2          # tick/秒
    end = max(e.tick for e in evs)
    mel = [e for e in notes if e.ch != 9]
    last_mel = max((e.tick for e in mel), default=0)
    print('  tempo=%d µs  →  %.0f tick/秒' % (tempo, tps))
    print('  事件 %d  音符 %d（鼓 %d）  末 tick %d = %.0f 秒'
          % (len(evs), len(notes), sum(1 for e in notes if e.ch == 9), end, end / tps))
    if mel:
        print('  最后一个旋律音 tick %d = %.0f 秒  → 占全长 %.0f%%%s'
              % (last_mel, last_mel / tps, 100.0 * last_mel / max(end, 1),
                 '  ★ 之后只有鼓' if last_mel < end * 0.95 else ''))
        import collections
        print('  旋律通道:', dict(sorted(collections.Counter(e.ch for e in mel).items())))
    else:
        print('  ★ 没有任何旋律音（全是鼓）')


def main():
    if len(sys.argv) < 2:
        print('用法: python tools/smf_lint.py file.mid [...]')
        return 1
    for p in sys.argv[1:]:
        lint(p)
    return 0


if __name__ == '__main__':
    sys.exit(main())
