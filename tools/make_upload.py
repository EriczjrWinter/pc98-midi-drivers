# -*- coding: utf-8 -*-
"""生成「上传版」文件夹：给 GitHub 网页拖拽上传用。

设计目标：**干净的副本**——
  · 收：仓库里所有"git 可见"的文件（已跟踪 ∪ 未跟踪但没被 .gitignore 忽略）
        新写的文档/工具即使还没 git add，也会被复制过去；
  · 不收：被 .gitignore 挡住的游戏数据 / 驱动本体 / 构建产物，
         以及 SKIP 里列的本地交接文档。

三道体检：
  ① 文件类型：只允许 OK_EXT；`BINARY_OK_PREFIX` 下明确允许派生数据（.wopn 音色库）
  ② 内部用语：交接/规划类文档不该出现在公开版 —— 可 SKIP，或改写
  ③ 必需成品：community/ 的曲包与音色库必须在（缺了 = 漏打包）

用法：
    python tools/make_upload.py                 # 输出到 <仓库>-upload
    python tools/make_upload.py --out D:\\x     # 指定目录
    python tools/make_upload.py --check         # 只检查，不复制
    python tools/make_upload.py --check --strict  # 有可疑项时返回非零
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 允许的文件类型（其余一律视为可疑）
OK_EXT = {'.py', '.md', '.json', '.csv', '.txt', '.yml', '.yaml', '.cfg',
          '.toml', '.gitignore', '.gitattributes', '.png', '.jpg',
          '.c', '.cc', '.cpp', '.h', '.hpp'}      # 自编译核心的封装源码

# 明确允许的二进制派生数据，且只允许出现在这些前缀下
# - .wopn：从驱动标定出的成品音色库（不是游戏本体/驱动）
# - .dll ：IBGM 渲染用的双 OPNA 核心（fmgen 封装，自编译；许可见 drivers/ibgm/core/）
BINARY_OK_EXT = {'.wopn', '.dll'}
BINARY_OK_PREFIX = ('community/', 'drivers/ibgm/tables/', 'drivers/gbgm/tables/',
                    'drivers/ibgm/core/')

# 上传时排除的文件（只在本地维护，不适合公开）
# - HANDOFF / NEXT：交接文档，时效性强且含协作细节
# - PIPELINE：内部工作流程
# - REVIEW-CHECKLIST：验收清单，含内部判断
# - WORKS-* / LONGTAIL-PLAN / MIDI-FM-CANDIDATES：规划/台账，含本机路径与内部口径
# - 各 *-HANDOFF.md：会话交接
SKIP = {
    'docs/NEXT.md',
    'docs/HANDOFF.md',
    'docs/PIPELINE.md',
    'docs/REVIEW-CHECKLIST.md',
    'docs/WORKS-RECONCILE.md',
    'docs/WORKS-TARGETS.md',
    'docs/LONGTAIL-PLAN.md',
    'docs/MIDI-FM-CANDIDATES.md',
    'build/mdt/HANDOFF.md',
    'drivers/fmp/docs/TGL-FFMP-HANDOFF.md',
}

# 内部用语：上传版里不该出现（出现就人工清理）
INTERNAL = re.compile(r'本会话|下一个会话|另一个会话|这次会话|开会话|烧了|这笔钱')

TEXT_EXT = ('.md', '.txt', '.py', '.csv')

# 必须出现在上传版里的公开成品（缺了就是漏打包）
REQUIRED = [
    'README.md',
    'README.en.md',
    'README.ja.md',
    'community/pc98-gm-fm/README.md',
    'community/pc98-gm-fm/ibgm.json',
    'community/pc98-gm-fm/gbgm.json',
    'community/pc98-gm-fm/IBGM_GM.WOPN',
    'community/pc98-gm-fm/GBGM_GM.WOPN',
    'drivers/ibgm/core/necopna_fmgen.dll',
    'drivers/ibgm/core/LICENSE-fmgen.txt',
    'drivers/ibgm/tables/ibgm_code_tables.json',
    'drivers/ibgm/tables/ibgm_preamble.json',
]


def git_ls(*args):
    out = subprocess.run(['git', 'ls-files', *args], cwd=ROOT,
                         capture_output=True, text=True)
    if out.returncode != 0:
        print('git 调用失败：', out.stderr.strip())
        sys.exit(1)
    return [f for f in out.stdout.splitlines() if f.strip()]


def uploadable():
    """git 可见的文件：已跟踪 ∪ 未跟踪但没被 .gitignore 忽略。

    这就是"仓库的干净内容"：.gitignore 已经挡住了数据/驱动/构建产物，
    新写的文档和工具（还没 git add）也应算在内。
    """
    files = git_ls('--cached', '--others', '--exclude-standard')
    return sorted(set(f for f in files if f not in SKIP))


def uncommitted():
    """未提交（未跟踪）但会被打包的文件——只做提示，不算问题。"""
    return [f for f in git_ls('--others', '--exclude-standard')
            if f not in SKIP]


def is_binary_ok(path):
    ext = os.path.splitext(path)[1].lower()
    return ext in BINARY_OK_EXT and path.startswith(BINARY_OK_PREFIX)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=ROOT + '-upload')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--strict', action='store_true',
                    help='有可疑项（类型/内部用语/必需成品缺失）时返回非零')
    a = ap.parse_args()

    files = uploadable()
    print('git 可见文件（跟踪 + 未跟踪未忽略）:', len(files))
    if uncommitted():
        print('   其中未提交（本次仍会打包）:', len(uncommitted()))

    problems = 0

    # ② 未提交提示（信息性）
    loose = [f for f in uncommitted()
             if os.path.splitext(f)[1].lower() in ('.py', '.md', '.json', '.txt')
             or is_binary_ok(f)]
    if loose:
        print('\n以下文件尚未提交（会打包，但建议稍后 git add）:')
        for f in loose[:20]:
            print('   ', f)
        if len(loose) > 20:
            print('   ... 共 %d 个' % len(loose))

    # ③ 必需公开成品
    absent = [f for f in REQUIRED
              if f not in files and not os.path.exists(os.path.join(ROOT, f))]
    if absent:
        problems += 1
        print('\n！必需公开成品缺失（磁盘上也不存在）:')
        for f in absent:
            print('   ', f)

    # ① 文件类型
    bad = []
    binary_ok = []
    bare = []
    for f in files:
        base = os.path.basename(f)
        e = base.lower() if base.startswith('.') else os.path.splitext(base)[1].lower()
        if not e:
            bare.append(f)          # 无扩展名：只提示，不拦
        elif e not in OK_EXT:
            if is_binary_ok(f):
                binary_ok.append(f)
            else:
                bad.append(f)
    if binary_ok:
        print('\n明确允许的二进制派生数据（.wopn 音色库 / .dll 渲染核心）:')
        for f in binary_ok:
            print('   ', f)

    # ④ 内部用语扫描（只对将要打包的文本文件）
    hits = []
    for f in files:
        if f == 'tools/make_upload.py':
            continue
        if not f.lower().endswith(TEXT_EXT):
            continue
        try:
            t = open(os.path.join(ROOT, f), encoding='utf-8', errors='ignore').read()
        except Exception:                                   # noqa: BLE001
            continue
        for m in INTERNAL.finditer(t):
            line = t[:m.start()].count('\n') + 1
            hits.append((f, line, m.group(0)))
    if hits:
        problems += 1
        print('\n！上传版里出现内部用语（建议改写，或把整份文件加入 SKIP）:')
        for f, line, word in hits[:20]:
            print('   %s:%d  %s' % (f, line, word))
        print('   共 %d 处。' % len(hits))

    if bare:
        print('\n无扩展名的文件（确认不是驱动本体）:')
        for f in bare:
            print('   ', f)
    if bad:
        problems += 1
        print('\n！以下文件类型可疑（可能是数据或驱动本体）:')
        for f in bad[:20]:
            print('   ', f)
        print('   共 %d 个。请检查 .gitignore。' % len(bad))
    else:
        print('\n文件类型检查通过：没有可疑的二进制')

    if a.check:
        total = sum(os.path.getsize(os.path.join(ROOT, f))
                    for f in files if os.path.exists(os.path.join(ROOT, f)))
        print('合计 %.0f KB' % (total / 1024))
        if a.strict and problems:
            print('\n[strict] 有 %d 类问题，返回非零' % problems)
            sys.exit(1)
        return

    if os.path.exists(a.out):
        shutil.rmtree(a.out)
    copied = 0
    for f in files:
        src = os.path.join(ROOT, f)
        if not os.path.exists(src):
            continue
        dst = os.path.join(a.out, f)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        copied += 1

    total = sum(os.path.getsize(os.path.join(a.out, f))
                for f in files if os.path.exists(os.path.join(a.out, f)))
    print('\n复制完成:', a.out)
    print('文件数 %d   合计 %.0f KB' % (copied, total / 1024))

    from collections import Counter
    c = Counter(f.split('/')[0] for f in files)
    print('\n目录分布:')
    for k, v in c.most_common():
        print('   %-16s %d' % (k, v))

    if a.strict and problems:
        print('\n[strict] 有 %d 类问题，返回非零' % problems)
        sys.exit(1)


if __name__ == '__main__':
    main()
