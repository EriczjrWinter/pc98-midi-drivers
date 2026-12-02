# -*- coding: utf-8 -*-
"""批量把 SMF（.mid/.MID/.snd）转成 WAV。

默认用**复刻实现**（`drivers/ibgm/ibgm.py`，不需要模拟器）；加 `--driver` 则用
真驱动跑（`tools/ibgm_regcap.py`，慢，但它是验收参照）。

用法：
    python tools/ibgm_batch.py <输入目录或通配> <输出目录> [--max-seconds S] [--driver] [--force]

例子：
    python tools/ibgm_batch.py dump/sunsoft/photog_98 build/_render/photog
    python tools/ibgm_batch.py "build/hootcap/ibgm/**/*.MID" build/_render/ibgm
"""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'drivers' / 'ibgm'))

PATTERNS = ('*.mid', '*.MID', '*.snd', '*.SND')


def collect(src: Path):
    if src.is_dir():
        out = []
        for pat in PATTERNS:
            out.extend(sorted(src.rglob(pat)))
        return sorted(set(out))
    return sorted(src.parent.glob(src.name))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src', help='输入目录（递归）或通配符')
    ap.add_argument('outdir')
    ap.add_argument('--max-seconds', type=float, default=600.0)
    ap.add_argument('--max-loops', type=int, default=1, help='循环曲目最多播几遍')
    ap.add_argument('--no-rhy', action='store_true', help='按"没有 RHY 的机器"渲染（SSG 鼓兜底）')
    ap.add_argument('--driver', action='store_true', help='用真驱动（模拟器）渲染，慢')
    ap.add_argument('--force', action='store_true', help='覆盖已存在的 WAV')
    ap.add_argument('--rhy-dir', default=None,
                    help='RHY 鼓采样目录（默认 build/_render，也可设 IBGM_RHYTHM_DIR）')
    ap.add_argument('--opna-core', default=None,
                    help='necopna_fmgen.dll 所在目录（也可设 IBGM_OPNA_CORE）')
    args = ap.parse_args()

    from _opna_render import render
    rkw = {}
    if args.rhy_dir:
        rkw['rhythm_dir'] = args.rhy_dir
    if args.opna_core:
        rkw['core_dir'] = args.opna_core
    if args.driver:
        import ibgm_regcap as regcap
    else:
        import ibgm as impl

    src = Path(args.src)
    songs = collect(src)
    if not songs:
        print('没找到 .mid/.MID/.snd：%s' % src)
        return 1
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    ok = skip = fail = 0
    t0 = time.time()
    for i, p in enumerate(songs, 1):
        dst = outdir / (p.stem + '.wav')
        if dst.exists() and not args.force:
            print('[%d/%d] 跳过（已存在）%s' % (i, len(songs), dst.name), flush=True)
            skip += 1
            continue
        try:
            data = p.read_bytes()
            if args.driver:
                cap = regcap.capture(data, max_ticks=200000, pack='photog_98',
                                     out=None, verbose=False)
                events = [tuple(x) for x in cap['preamble']] + [tuple(x) for x in cap['writes']]
            else:
                pl = impl.IbgmPlayer(rhythm=not args.no_rhy)
                events = pl.render(data, max_seconds=args.max_seconds,
                                   max_loops=args.max_loops)
            if not events:
                raise RuntimeError('没有寄存器写（解析失败？）')
            render(events, dst, verbose=False, **rkw)
            sec = events[-1][0]
            print('[%d/%d] %-16s → %s  (%.1f 秒 / %d 条写)'
                  % (i, len(songs), p.name, dst.name, sec, len(events)), flush=True)
            ok += 1
        except Exception as e:                          # noqa: BLE001
            print('[%d/%d] %-16s 失败: %s' % (i, len(songs), p.name, str(e)[:100]), flush=True)
            fail += 1
    print('\n完成：成功 %d / 跳过 %d / 失败 %d，用时 %.1f 秒 → %s'
          % (ok, skip, fail, time.time() - t0, outdir))
    return 0 if fail == 0 else 2


if __name__ == '__main__':
    sys.exit(main())
