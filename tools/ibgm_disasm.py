# -*- coding: utf-8 -*-
"""IBGM 全量反汇编：从 -J 装完的**活镜像**递归下降，输出带交叉引用的清单。

为什么要活镜像：驱动会自改写（HANDBOOK §1.3），静态文件镜像里的字节可能不是执行的那份。

用法：
    python tools/ibgm_disasm.py                 # 默认 photog_98 / -J，输出 build/_ibgm/ibgm_live.asm
    python tools/ibgm_disasm.py --pack nzkykg_98 --out build/_ibgm/nzkykg.asm

产物：
    build/_ibgm/ibgm_live.bin      活镜像（CS:0000 起，长度 = 装载模块大小）
    build/_ibgm/ibgm_live.asm      递归下降反汇编（含已知入口标签、xref 注释）
    build/_ibgm/ibgm_live.xref     "被引用的立即数 → 引用它的代码地址"（找变量/表用）
"""
import argparse
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(r'D:\gf\pc98-midi-drivers')
sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'drivers' / 'msdrv' / 'src'))

from _mfd_play import Runner                       # noqa: E402
from _pc98_env import Pc98Env                      # noqa: E402
from exe_load import lin, parse_mz                 # noqa: E402
from capstone import Cs, CS_ARCH_X86, CS_MODE_16, CS_GRP_JUMP, CS_GRP_CALL, CS_GRP_RET, CS_GRP_IRET
from capstone.x86 import X86_OP_IMM                # noqa: E402

HERE = ROOT
TMP = ROOT / 'build' / '_ibgm'
CS_SEG = 0x1010

# 已知入口（文档 + 分派表）
KNOWN = {
    0x0000: 'entry',
    0x0508: 'int52_handler',
    0x0529: 'int52_jumptable',
    0x058E: 'fn2_play',
    0x05CC: 'fn3_status',
    0x02781: 'detect_hw',
    0x0289D: 'gate_188',
    0x028A4: 'opna_select_read',
    0x028BC: 'int14_handler',
    0x02A5D: 'note_common?',
    0x02B70: 'fnum_calc?',
    0x0311A: 'fm_play_start?',
    0x0314C: 'play_init_table',
    0x03261: 'int08_sequencer',
    0x0338A: 'midi_note',
    0x03425: 'fm_note_on?',
    0x03461: 'program_change',
    0x0347B: 'control_change',
    0x03569: 'pitch_bend',
    0x035A7: 'ssg_branch?',
    0x03668: 'meta_sysex',
}


class Env(Pc98Env, Runner):
    pass


def load_live(pack, mode, entry_cmdline):
    src = Path(r'D:\GamedataUnpack\hoot20251231\pc98') / (pack + '.zip')
    z = zipfile.ZipFile(src)
    vfs = {n.upper(): z.read(n) for n in z.namelist() if not n.endswith('/')}
    tgt = TMP / ('IBGM_d.EXE')
    TMP.mkdir(parents=True, exist_ok=True)
    tgt.write_bytes(vfs['IBGM.EXE'])
    L = Env(str(tgt), vfs, b'', cmdline=entry_cmdline)
    L.hook_ints()
    L.run(2_000_000)
    size = L.mz['size'] - L.mz['hdr']          # 装载模块大小
    img = bytes(L.uc.mem_read(lin(CS_SEG, 0), size))
    return L, img, size


def disasm(image, entries):
    md = Cs(CS_ARCH_X86, CS_MODE_16)
    md.detail = True
    code = {}                       # addr -> (raw, mnem, opstr)
    owner = bytearray(len(image))   # 1 = code
    work = list(entries)
    bad = []
    while work:
        a = work.pop()
        if a < 0 or a >= len(image):
            bad.append(('outside', a))
            continue
        if a in code:
            continue
        while True:
            if a in code or a >= len(image) or owner[a]:
                break
            ins = next(md.disasm(image[a:a + 16], a), None)
            if ins is None:
                bad.append(('undecodable', a))
                break
            code[a] = (bytes(ins.bytes), ins.mnemonic, ins.op_str, ins.groups)
            for i in range(a, a + ins.size):
                owner[i] = 1
            # 分支目标
            groups = ins.groups
            if ins.group(CS_GRP_RET) or ins.group(CS_GRP_IRET) or ins.mnemonic in ('hlt', 'int3'):
                break
            if ins.mnemonic in ('ljmp', 'lcall', 'jmpf', 'callf'):
                ops = [(o.type, o.imm if o.type == X86_OP_IMM else None) for o in ins.operands]
                offs = [v for t, v in ops if v is not None and 0 <= v < len(image)]
                if offs:
                    work.append(offs[-1])
                break
            imms = [o.imm for o in ins.operands if o.type == X86_OP_IMM]
            if ins.group(CS_GRP_JUMP):
                for v in imms:
                    if 0 <= v < len(image):
                        work.append(v)
                if ins.mnemonic == 'jmp':
                    break
                # loop/jcxz/jcc：继续 fallthrough
                a += ins.size
                continue
            if ins.group(CS_GRP_CALL):
                for v in imms:
                    if 0 <= v < len(image):
                        work.append(v)
                a += ins.size
                continue
            a += ins.size
    return code, owner, bad


def xrefs(image, code):
    """立即数 → 引用点（0x0000-0x5000 范围，找变量和表）。"""
    ref = defaultdict(list)
    for a, (raw, m, o, g) in sorted(code.items()):
        for val in _imms(raw, m, o):
            if 0 <= val < 0x5000:
                ref[val].append(a)
    return ref


def _imms(raw, mnem, opstr):
    """从操作数字符串里粗取立即数（capstone 的 op_str 足够用）。"""
    out = []
    for tok in opstr.replace('[', ' ').replace(']', ' ').replace(',', ' ').split():
        tok = tok.strip()
        if not tok:
            continue
        if tok.startswith('0x'):
            try:
                out.append(int(tok, 16))
            except ValueError:
                pass
        elif tok.isdigit():
            out.append(int(tok))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pack', default='photog_98')
    ap.add_argument('--cmd', default='-J')
    ap.add_argument('--out', default=None)
    args = ap.parse_args()

    L, img, size = load_live(args.pack, args.cmd, args.cmd)
    TMP.mkdir(parents=True, exist_ok=True)
    binp = TMP / (Path(args.out).stem + '.bin' if args.out else 'ibgm_live.bin')
    binp.write_bytes(img)
    asp = Path(args.out) if args.out else TMP / 'ibgm_live.asm'

    # 入口：EXE 入口 + 已装上的向量 + 文档已知入口 + INT52 分派表目标
    entries = {0x0000}
    if L.mz['cs'] == 0 and L.mz['ip'] < len(img):
        entries.add(L.mz['ip'])
    for off in KNOWN:
        if off < len(img):
            entries.add(off)
    for ax in range(16):
        p = 0x529 + ax * 2
        if p + 1 < len(img):
            v = img[p] | (img[p + 1] << 8)
            if 0 < v < len(img):
                entries.add(v)

    code, owner, bad = disasm(img, sorted(entries))
    ref = xrefs(img, code)

    lines = []
    lines.append('; IBGM live disassembly  pack=%s  size=0x%X' % (args.pack, size))
    lines.append('; code bytes covered: %d / %d' % (sum(owner), size))
    lines.append('')
    for a in sorted(code):
        raw, m, o, g = code[a]
        tag = ('<%s> ' % KNOWN[a]) if a in KNOWN else ''
        xr = ''
        if a in ref:
            xr = '   ; xref: %s' % ' '.join('%04X' % x for x in ref[a][:6])
        lines.append('%04X: %-20s %-8s %s%s%s' % (a, raw.hex(), m, tag, o, xr))
        nxt = None
        # 数据洞：下一条不在 a+len(raw)
        nxt = a + len(raw)
        if nxt not in code and nxt < size:
            # 找下一个 code 地址
            later = [x for x in code if x > a]
            if later:
                gap = min(later)
                if gap > nxt:
                    lines.append('        db %d bytes  @%04X-%04X  %s'
                                 % (gap - nxt, nxt, gap - 1, img[nxt:min(gap, nxt + 24)].hex()))
    asp.write_text('\n'.join(lines), encoding='utf-8')

    # xref 报告：只列"被引用 ≥1 次、且落在数据区的"地址（代码区引用略去）
    xp = TMP / (asp.stem + '.xref')
    rows = []
    for addr in sorted(ref):
        if owner[addr] if addr < size else False:
            continue
        vals = sorted(set(img[addr:min(addr + 4, size)]))
        rows.append('%04X  refs=%-24s bytes=%s' % (
            addr, ' '.join('%04X' % x for x in ref[addr][:4]),
            img[addr:min(addr + 8, size)].hex()))
    xp.write_text('\n'.join(rows), encoding='utf-8')

    print('活镜像 %d 字节；反汇编覆盖 %d 字节（%.0f%%）；未解码点 %d'
          % (size, sum(owner), 100.0 * sum(owner) / size, len(bad)))
    print('→', asp)
    print('→', xp)
    if bad[:8]:
        print('异常点:', ['%s@%04X' % b for b in bad[:8]])


if __name__ == '__main__':
    main()
