# -*- coding: utf-8 -*-
"""社区包发布前校验。

1) 生成器的确定性：重跑 make_community_pack.py，比对 json 的 sha1 是否变化
2) patches[].raw ↔ WOPN 音色是否逐字节对得上
   - json 的 raw 是**原始电平**（未归一）的 28 字节算子镜像 → 应等于 *_raw.WOPN
   - 归一后的 WOPN 只有 TL 一个字节不同，且差值应正好等于 tl_shift
"""
import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
COMM = ROOT / 'community' / 'pc98-gm-fm'
PAIRS = {
    'ibgm': (ROOT / 'drivers/ibgm/tables/IBGM_GM_raw.WOPN',
             ROOT / 'drivers/ibgm/tables/IBGM_GM.WOPN'),
    'gbgm': (ROOT / 'drivers/gbgm/tables/GBGM_GM_raw.WOPN',
             ROOT / 'drivers/gbgm/tables/GBGM_GM.WOPN'),
}


def sha(p):
    return hashlib.sha1(p.read_bytes()).hexdigest()


def load_wopn(path):
    d = path.read_bytes()
    mel = struct.unpack_from('>H', d, 13)[0]
    p0 = 18 + 34 * (mel + struct.unpack_from('>H', d, 15)[0])
    out = []
    for i in range(128):
        q = p0 + i * 69
        out.append({'alg': d[q + 35] & 7, 'fb': d[q + 35] >> 3, 'lfosens': d[q + 36],
                    'ops': [bytes(d[q + 37 + k * 7: q + 44 + k * 7]) for k in range(4)]})
    return out


def main():
    print('== 1) 生成器确定性 ==')
    before = {n: sha(COMM / (n + '.json')) for n in PAIRS}
    r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'make_community_pack.py')],
                       capture_output=True, text=True, encoding='utf-8')
    if r.returncode:
        print('生成器失败:', r.stderr[-400:])
        return 1
    after = {n: sha(COMM / (n + '.json')) for n in PAIRS}
    ok_det = True
    for n in PAIRS:
        same = before[n] == after[n]
        ok_det &= same
        print('  %-6s %s  %s' % (n, before[n][:16], '一致' if same else '★变了我 %s → %s' % (before[n][:16], after[n][:16])))

    print('\n== 2) patches[].raw ↔ WOPN ==')
    ok_raw = True
    for n, (rawp, normp) in PAIRS.items():
        j = json.loads((COMM / (n + '.json')).read_text(encoding='utf-8'))
        raw, norm = load_wopn(rawp), load_wopn(normp)
        bad_raw = bad_meta = bad_norm = 0
        for i, patch in enumerate(j['patches']):
            if not patch:
                continue
            want = bytes.fromhex(patch['raw'].replace(' ', ''))
            got = b''.join(raw[i]['ops'])
            if want != got:
                bad_raw += 1
            if (patch['alg'], patch['fb'], patch['lfosens']) != (raw[i]['alg'], raw[i]['fb'], raw[i]['lfosens']):
                bad_meta += 1
            for k in range(4):
                t_raw = raw[i]['ops'][k][1]
                t_norm = norm[i]['ops'][k][1]
                # 归一化是 max(0, tl - shift)，TL<shift 的算子会被截到 0
                if max(0, t_raw - patch['tl_shift']) != t_norm:
                    bad_norm += 1
                elif raw[i]['ops'][k][:1] != norm[i]['ops'][k][:1] or raw[i]['ops'][k][2:] != norm[i]['ops'][k][2:]:
                    bad_norm += 1
        print('  %-6s raw 不符 %d  alg/fb 不符 %d  归一关系不符 %d' % (n, bad_raw, bad_meta, bad_norm))
        ok_raw &= (bad_raw == 0 and bad_meta == 0 and bad_norm == 0)

    print('\n== 3) 槽位/鼓表 ==')
    for n in PAIRS:
        j = json.loads((COMM / (n + '.json')).read_text(encoding='utf-8'))
        ssg = j.get('percussion_ssg') or {k: v for k, v in j.items() if k not in
                                          ('format', 'format_version', 'id', 'title', 'generated',
                                           'source', 'schema', 'patchMap', 'patchKeyShift',
                                           'patchVolumeAdjust', 'percMap', 'velocityMapIndex',
                                           'velocityMap', 'velocity_map_measured',
                                           'level_normalization', 'patches')}
        mapped = [k for k, v in ssg.items() if k != '_meta' and v]
        print('  %-6s patchMap 恒等 %s  patches 非空 %d  SSG 鼓 %d 面 %s'
              % (n, j['patchMap'] == list(range(128)),
                 sum(1 for p in j['patches'] if p), len(mapped), mapped[:6]))

    print('\n== 4) WOPN 结构合规（OPN2BE 会校验）==')
    ok_struct = True
    for n in PAIRS:
        p = COMM / {'ibgm': 'IBGM_GM.WOPN', 'gbgm': 'GBGM_GM.WOPN'}[n]
        d = p.read_bytes()
        ver = struct.unpack_from('<H', d, 11)[0]
        mel, perc = struct.unpack_from('>H', d, 13)[0], struct.unpack_from('>H', d, 15)[0]
        want = 18 + 34 * (mel + perc) + 69 * 128 * (mel + perc)
        good = (d[:11] == b'WOPN2-B2NK\x00' and ver == 2 and mel >= 1 and perc >= 1
                and len(d) == want)
        ok_struct &= good
        print('  %-14s ver=%d mel=%d perc=%d 大小 %d（应为 %d） %s'
              % (p.name, ver, mel, perc, len(d), want, 'ok' if good else '★不合规'))
        if perc == 0:
            print('     ↑ 打击乐 bank 数为 0 → OPN2BE 会报 "bad file format"')

    print('\n== 结论 ==')
    print('  生成器确定:', '是' if ok_det else '否')
    print('  数据一致  :', '是' if ok_raw else '否')
    print('  结构合规  :', '是' if ok_struct else '否')
    return 0 if (ok_det and ok_raw and ok_struct) else 1


if __name__ == '__main__':
    sys.exit(main())
