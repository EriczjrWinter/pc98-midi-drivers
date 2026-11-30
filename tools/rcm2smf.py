# -*- coding: utf-8 -*-
"""RCP v2（Roland Recomposer / COME ON MUSIC）→ SMF。

格式依据 drivers/rcm/docs/RCM.md（supersakura 文档 + 2026-11-28 实测确认）。

用法：
    python tools/rcm2smf.py <file.rcp> [out.mid]
    python tools/rcm2smf.py --scan <pack>          # 列包里所有 RCP
"""
import json
import os
import struct
import sys

HEADER_TRACKS = 18
TRACK_HDR = 0x2C
LOOP_EXPAND = 2          # 无限循环展开几遍
MAX_STEPS = 500_000
MAX_TICKS = 300_000        # 硬上限（48 tick/拍、120 BPM 时约 100 分钟）




PACK_JOBS = [
    ('ic_98', 'mt32', '[PC-9801] 幻影都市 - Illusion City -(MT-32)'),
    ('xak3_98', 'cm', '[PC-9801] Xak III - The eternal reccurence -(CM-64)'),
    ('xak3_98', 'gs', '[PC-9801] Xak III - The eternal reccurence -(GS)'),
    ('psyuki98', 'gm', '[PC-9801] 卍PSY幽記(GM)'),
    ('crw2_98', 'gs', '[PC-9801] CRW2(GS)'),
    ('c_doll_98', 'gs', '[PC-9801] クローンドール 課外授業(GS)'),
    ('seraphit_98', 'gs', '[PC-9801] 聖翼学園Seraphita(GS)'),
    ('idol_p2_98', 'gs', '[PC-9801] アイドルプロジェクト2(GS)'),
]


def pack_outdir(pack, variant='gs'):
    base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        'build', 'hootcap', 'rcm')
    for pk, v, name in PACK_JOBS:
        if pk == pack and v == variant:
            return os.path.join(base, name)
    return os.path.join(base, pack)


def parse_header(d):
    if not d.startswith(b'RCM-PC98'):
        raise ValueError('not RCP: %r' % d[:16])
    h = dict(
        sig=d[:32].rstrip(b'\x00').decode('latin1'),
        name=d[0x20:0x60].split(b'\x00')[0].decode('cp932', 'replace').strip(),
        timebase=d[0x1C0],
        tempo=d[0x1C1],
        tsig=(d[0x1C2], d[0x1C3]),
        key=d[0x1C4],
        transpose=struct.unpack('b', d[0x1C5:0x1C6])[0],
        cm6=d[0x1C6:0x1D2].split(b'\x00')[0].decode('latin1').strip(),
        gsd=d[0x1D6:0x1E2].split(b'\x00')[0].decode('latin1').strip(),
        ntracks=d[0x1E6] or HEADER_TRACKS,
    )
    return h


def track_starts(d):
    """0x586 起按 size（含 0x2C 头）连续走，返回 [(off, size, ch, key, time_off, name)]。"""
    out = []
    p = 0x586
    while len(out) < HEADER_TRACKS and p + TRACK_HDR <= len(d):
        size = struct.unpack('<H', d[p:p + 2])[0]
        if size < TRACK_HDR or p + size > len(d):
            break
        ch = d[p + 4]
        key = struct.unpack('b', d[p + 5:p + 6])[0]
        tadj = struct.unpack('b', d[p + 6:p + 7])[0]
        name = d[p + 8:p + 8 + 36].split(b'\x00')[0].decode('cp932', 'replace').strip()
        out.append((p, size, ch, key, tadj, name))
        p += size
    return out


def decode_track(d, off, size):
    """返回 (events, stats)。events = [(tick, kind, ...)]；kind: note/cc/pc/bend/tempo/..."""
    base = off
    end = off + size
    p = off + TRACK_HDR
    t = 0
    ev = []
    stack = []           # F9 循环栈: [start_pos, count]
    ret = []             # FC 返回点
    steps = 0
    stats = dict(loops=0, fcfd=0, sysex=0, unknown=0, truncated=False,
                 fcfd_capped=False, cycle=None, kind=None, runaway=False)
    first_call = {}         # (FC 地址, 栈深) -> 首次调用的 tick
    f9_stack = []           # [(F9 地址, tick)]：找最外层无限 F8
    FC_CALL_MAX = 200000    # 超过还没绕回也没停 = 解析异常
    while p + 4 <= end and steps < MAX_STEPS:
        steps += 1
        if t > MAX_TICKS:
            stats['truncated'] = True
            if stats['kind'] is None:
                stats['kind'] = 'runaway'
            break
        b0, b1, b2, b3 = d[p], d[p + 1], d[p + 2], d[p + 3]
        if b0 < 0x80:                              # 音符记录
            # 文档：时值或力度为 0 = 休止（只推进时间，不发声）。
            # 这两类记录在 crw2 里占 9.4%，恒定载荷 (60,64,0)，是编码器的"空槽"。
            if b2 and b3:
                ev.append((t, 'note', b0, b3, b2))
            else:
                stats['rest'] = stats.get('rest', 0) + 1
            t += b1
            p += 4
            continue
        if b0 <= 0x97:                             # 90-97 SysEx 索引 / 更小的保留
            stats['unknown'] += 1
            t += b1
            p += 4
            continue
        if b0 == 0x98:                             # 轨内 SysEx
            stats['sysex'] += 1
            t += b1
            p += 4
            continue
        if b0 <= 0xDF:                             # C0-DF 厂商专用
            t += b1
            p += 4
            continue
        if b0 == 0xE2:
            ev.append((t, 'pc', b2, b3))           # program, bank
        elif b0 == 0xE6:
            ev.append((t, 'channel', b2))
        elif b0 == 0xE7:
            ev.append((t, 'tempo_rel', b2))
        elif b0 == 0xEA:
            ev.append((t, 'after', b2))
        elif b0 == 0xEB:
            ev.append((t, 'cc', b2, b3))
        elif b0 == 0xEC:
            ev.append((t, 'pc', b2, None))
        elif b0 == 0xED:
            ev.append((t, 'polyafter', b2, b3))
        elif b0 == 0xEE:
            ev.append((t, 'bend', b2 | (b3 << 7)))
        elif b0 == 0xF6:                           # 注释：后面的 F7 连着
            while p + 4 <= end and d[p] in (0xF6, 0xF7):
                p += 4
            continue
        elif b0 == 0xF8:
            stats['loops'] += 1
            if b1 in (0, 0xFE, 0xFF) and f9_stack:
                # ★ 无限循环：取最外层 F9 作为 A，切在 A+P，不展开
                A = f9_stack[0][1]
                stats['cycle'] = (A, t - A)
                stats['kind'] = 'loop'
                stats['cut_source'] = 'f8-loop'
                break
            if not stack:
                p += 4
                continue
            start, cnt = stack[-1]
            cnt += 1
            if b1 in (0, 0xFE, 0xFF):
                if cnt < LOOP_EXPAND:
                    stack[-1][1] = cnt
                    p = start
                    continue
                stack.pop()
            elif cnt < b1:
                stack[-1][1] = cnt
                p = start
                continue
            else:
                stack.pop()
        elif b0 == 0xF9:
            stack.append([p + 4, 0])
            f9_stack.append((p, t))
        elif b0 == 0xFC:
            stats['fcfd'] += 1
            key = p                      # ★ 只用地址：深度会随圈数漂移（实测）
            if key in first_call:           # ★ 绕回起点：这里就是循环点
                A = first_call[key]
                stats['cycle'] = (A, t - A)
                stats['kind'] = 'loop'
                stats['cut_source'] = 'fcfd-cycle'
                break
            first_call[key] = t
            if len(first_call) > FC_CALL_MAX or len(ret) > 64:
                stats['runaway'] = True     # 既没绕回也没结束 = 解析异常
                stats['kind'] = 'runaway'
                break
            ret.append(p + 4)
            target = base + b2 + (b3 << 8)
            p = target
            continue
        elif b0 == 0xFD:
            stats['fcfd'] += 1
            p = ret.pop() if ret else p + 4
            continue
        elif b0 == 0xFE:
            break
        else:
            stats['unknown'] += 1
        t += b1
        p += 4
    if stats['kind'] is None:
        stats['kind'] = 'finite'
    return ev, t, stats


def vlq(v):
    out = bytearray([v & 0x7F])
    v >>= 7
    while v:
        out.insert(0, (v & 0x7F) | 0x80)
        v >>= 7
    return bytes(out)


def build_smf(h, tracks_ev, clip=None, setup_sysex=None, variant='gs'):
    """tracks_ev = [(ch, key, tadj, name, events)]"""
    tpq = h['timebase'] or 48
    us = int(round(60_000_000 / max(1, h['tempo'])))
    out = bytearray(b'MThd' + struct.pack('>IHHH', 6, 1, len(tracks_ev) + 1, tpq))
    meta = bytearray()
    if variant == 'gm':
        meta += vlq(0) + b'\xF0' + bytes([5]) + b'\x7E\x7F\x09\x01\xF7'
    if setup_sysex and variant == 'gs':
        # GSD 里是若干条 F0..F7 串起来的，逐条拆成 SysEx 事件
        i = 0
        n = len(setup_sysex)
        while i < n:
            if setup_sysex[i] != 0xF0:
                i += 1
                continue
            j = setup_sysex.find(b'\xF7', i)
            if j < 0:
                break
            payload = setup_sysex[i + 1:j]
            meta += vlq(0) + b'\xF0' + vlq(len(payload) + 1) + payload + b'\xF7'
            i = j + 1
    meta += vlq(0) + b'\xFF\x51\x03' + us.to_bytes(3, 'big')
    name = h['name'].encode('utf-8', 'replace')[:60]
    meta += vlq(0) + b'\xFF\x03' + vlq(len(name)) + name
    meta += vlq(0) + b'\xFF\x2F\x00'
    out += b'MTrk' + struct.pack('>I', len(meta)) + meta
    for ch, key, tadj, nm, ev in tracks_ev:
        pairs = []                       # (tick, msg bytes)
        ch_now = [ch & 0x0F if ch < 0x10 else 0]
        for e in sorted(ev, key=lambda x: x[0]):
            tick = max(0, e[0] + tadj)
            kind = e[1]
            if kind == 'note':
                pitch = max(0, min(127, e[2] + key + h['transpose']))
                vel, dur = e[3], e[4]
                pairs.append((tick, bytes([0x90 | ch_now[0], pitch, vel])))
                pairs.append((tick + max(1, dur), bytes([0x80 | ch_now[0], pitch, 0])))
            elif kind == 'pc':
                if variant in ('gs', 'gm') and e[3] is not None and e[3] > 0:
                    pairs.append((tick, bytes([0xB0 | ch_now[0], 0, e[3] & 0x7F])))
                pairs.append((tick, bytes([0xC0 | ch_now[0], e[2] & 0x7F])))
            elif kind == 'cc':
                pairs.append((tick, bytes([0xB0 | ch_now[0], e[2] & 0x7F, e[3] & 0x7F])))
            elif kind == 'bend':
                v = max(0, min(0x3FFF, e[2]))
                pairs.append((tick, bytes([0xE0 | ch_now[0], v & 0x7F, (v >> 7) & 0x7F])))
            elif kind == 'channel':
                if 1 <= e[2] <= 16:
                    ch_now[0] = e[2] - 1
            elif kind == 'after':
                pairs.append((tick, bytes([0xD0 | ch_now[0], e[2] & 0x7F])))
            elif kind == 'polyafter':
                pairs.append((tick, bytes([0xA0 | ch_now[0], e[2] & 0x7F, e[3] & 0x7F])))
        if clip is not None:
            pairs = [(tk, m) for tk, m in pairs if tk <= clip]
        pairs.sort(key=lambda x: x[0])
        body = bytearray()
        last = 0
        for tick, msg in pairs:
            body += vlq(max(0, tick - last)) + msg
            last = tick
        body += vlq(0) + b'\xFF\x2F\x00'
        out += b'MTrk' + struct.pack('>I', len(body)) + body
    return bytes(out), tpq, us


def tile_events(ev, A, P, C):
    """把 [A, A+P) 这一段循环平铺到 C，并保留 A 之前的前奏。"""
    if not P:
        return ev
    pre = [e for e in ev if e[0] < A]
    body = [e for e in ev if A <= e[0] < A + P]
    out = list(pre)
    k = 0
    while A + k * P <= C:
        shift = k * P
        out.extend((e[0] + shift,) + e[1:] for e in body if e[0] + shift <= C)
        k += 1
    return out


def convert(path, out_path=None, setup_sysex=None, variant='gs'):
    d = open(path, 'rb').read()
    h = parse_header(d)
    tracks = track_starts(d)
    rows = []
    for off, size, ch, key, tadj, nm in tracks:
        ev, total, st = decode_track(d, off, size)
        rows.append([ch, key, tadj, nm, ev, total, st])
    # ── 歌曲长度：有循环的轨取 max(A+P)，否则取最后事件
    cyc = [(r[6]['cycle'], r[6]['kind']) for r in rows if r[6].get('cycle')]
    runaway = any(r[6].get('runaway') for r in rows)
    if cyc:
        C = max(A + P for (A, P), _k in cyc)
        kind = 'loop'
    else:
        C = max((r[5] for r in rows), default=0)
        kind = 'runaway' if runaway else 'finite'
    # ── 短周期轨平铺到 C
    for r in rows:
        c = r[6].get('cycle')
        if c and c[1] and c[0] + c[1] < C:
            r[4] = tile_events(r[4], c[0], c[1], C)
    rows = [tuple(r) for r in rows]
    # 每个事件序列排序时 note-off 用绝对 tick；这里简化：note 用 (tick, dur) 展开在 build_smf
    smf, tpq, us = build_smf(h, [(r[0], r[1], r[2], r[3], r[4]) for r in rows],
                                clip=C, setup_sysex=setup_sysex, variant=variant)
    out_path = out_path or os.path.splitext(path)[0] + '.mid'
    open(out_path, 'wb').write(smf)
    notes = sum(1 for r in rows for e in r[4] if e[1] == 'note')
    tmax = max((max((e[0] for e in r[4]), default=0) for r in rows), default=0)
    cyc_all = [r[6]['cycle'] for r in rows if r[6].get('cycle')]
    A = max((c[0] for c in cyc_all), default=None)
    P = max((c[1] for c in cyc_all), default=None)
    print('%s  %s  tempo=%d tp=%d 轨=%d 音符=%d cut=%-6d kind=%-7s A=%s P=%s（%.1f 秒）'
          % (os.path.basename(path), h['name'], h['tempo'], tpq, len(rows), notes,
             min(C, tmax), kind, A, P, min(C, tmax) * 60.0 / (tpq * max(1, h['tempo']))))
    for r in rows[:4]:
        print('    ch=%02X key=%+d tadj=%+d 事件=%d 末 tick=%d %s loops=%d fc/fd=%d'
              % (r[0], r[1], r[2], len(r[4]), r[5], r[3][:20], r[6]['loops'], r[6]['fcfd']))
    return out_path


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)
    if sys.argv[1] == '--pack':
        import zipfile
        pack = sys.argv[2]
        variant = 'gs'
        args = [a for a in sys.argv[2:]]
        if '--variant' in args:
            i = args.index('--variant')
            variant = args[i + 1]
            del args[i:i + 2]
        pack = args[0]
        outdir = args[1] if len(args) > 1 else pack_outdir(pack, variant)
        os.makedirs(outdir, exist_ok=True)
        _mp = os.path.join(outdir, '_meta', '_rename_map.json')
        _ren = json.load(open(_mp, encoding='utf-8')) if os.path.exists(_mp) else {}
        root = os.environ.get('HOOT_PC98', r'D:\GamedataUnpack\hoot20251231\pc98')
        z = zipfile.ZipFile(os.path.join(root, pack + '.zip'))
        tmp = os.path.join(outdir, '_tmp.rcp')
        _used = {}
        n = 0
        for name in z.namelist():
            data = z.read(name)
            if data[:8] != b'RCM-PC98':
                continue
            open(tmp, 'wb').write(data)
            _rel = os.path.splitext(name.replace('\\', '/'))[0]
            _base = os.path.basename(_rel)
            _prefix = (_rel[:-len(_base)].replace('/', '_')) if '/' in _rel else ''
            _title = _ren.get(_base, _base)
            _stem = _prefix + _title
            _n = _used.get(_stem, 0) + 1
            _used[_stem] = _n
            if _n > 1:
                _stem = '%s (%d)' % (_stem, _n)
            out = os.path.join(outdir, _stem + '.mid')
            hdr = parse_header(data)
            gsd_bytes = None
            gsd_src = None
            gsd_name = (hdr.get('gsd') or '').strip()
            if gsd_name:
                for zn in z.namelist():
                    if os.path.basename(zn).upper() == gsd_name.upper():
                        gsd_bytes = z.read(zn)
                        gsd_src = 'header'
                        break
            if gsd_bytes is None:
                cands = [zn for zn in z.namelist() if zn.upper().endswith('.GSD')]
                if len(cands) == 1:
                    gsd_bytes = z.read(cands[0])
                    gsd_src = 'auto'
                    gsd_name = os.path.basename(cands[0])
            try:
                h = parse_header(data)
                tracks = track_starts(data)
                rows = [decode_track(data, o, s) for o, s, *_ in tracks]
                convert(tmp, out, setup_sysex=gsd_bytes, variant=variant)
                import json
                cycs = [st['cycle'] for _ev, _tt, st in rows if st.get('cycle')]
                kinds = [st.get('kind') for _ev, _tt, st in rows]
                if cycs:
                    kind = 'loop'
                    A = max(c[0] for c in cycs)
                    P = max(c[1] for c in cycs)
                    cut_tick = max(a + p for a, p in cycs)   # 逐轨 A+P 取最大，不能分开取
                else:
                    kind = 'runaway' if 'runaway' in kinds else 'finite'
                    A = P = None
                    cut_tick = max(tt for _ev, tt, st in rows) if rows else 0
                meta = dict(song=os.path.basename(name), name=h['name'], tempo=h['tempo'],
                            timebase=h['timebase'], tracks=len(tracks),
                            notes=sum(1 for ev, _tt, _st in rows for e in ev if e[1] == 'note'),
                            ticks=cut_tick, A=A, P=P, kind=kind,
                            cut=({st.get('cut_source') for _ev, _tt, st in rows
                                  if st.get('cut_source')} or {'source-end'}).pop()
                            if kind == 'loop' else ('runaway' if kind == 'runaway' else 'source-end'),
                            runaway=any(st.get('runaway') for _ev, _tt, st in rows),
                            source='tools/rcm2smf.py', sig=h['sig'][:24],
                            variant=variant,
                            gsd=(hdr.get('gsd') or '').strip() or None,
                            gsd_embedded=bool(gsd_bytes),
                            gsd_source=gsd_src,
                            cm6=(hdr.get('cm6') or '').strip() or None)
                metadir = os.path.join(outdir, '_meta')
                os.makedirs(metadir, exist_ok=True)
                with open(os.path.join(metadir,
                                       os.path.splitext(os.path.basename(out))[0] + '.json'),
                          'w', encoding='utf-8') as f:
                    json.dump(meta, f, ensure_ascii=False)
            except Exception as e:                        # noqa: BLE001
                print('  %-16s FAILED %s' % (name, str(e)[:60]))
                continue
            n += 1
        os.remove(tmp)
        print('%s: %d 首 -> %s' % (pack, n, outdir))
        sys.exit(0)
    if sys.argv[1] == '--scan':
        import zipfile
        z = zipfile.ZipFile(sys.argv[2] + '.zip')
        for n in z.namelist():
            if z.read(n)[:8] == b'RCM-PC98':
                print(' ', n)
        sys.exit(0)
    convert(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
