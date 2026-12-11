#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026 Huawei Device Co., Ltd.
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# -*- coding: utf-8 -*-
"""把面板被测源码整体切到 v2（或还原 v1）。

规则：只按行尾锚点 `// <编号>` 整行替换，替换内容取自 patch_table.V2_TABLE，
所以“补丁改了什么”和用例断言的“语义值”是同一份数据。

v2 行不一定是“另一句字符串常量”，也可以是真实的新函数/新字段/新类定义；
删除类测试点的 v2 行是一条注释（该符号在 v2 的源码里真的不存在）。

被测源码目前有六份：
    entry/src/main/ets/reload/HotreloadScenarios.ets   （A/C/N 的成员、C07/C08 的类）
    entry/src/main/ets/reload/SymbolTargets.ets        （C11/C12 的类）
    entry/src/main/ets/reload/UiProbe.ets              （D01–D10：真实渲染的 @State/@Builder/@Extend/@Prop/
                                                         @Link/@Watch/@Provide 声明）
    entry/src/main/ets/reload/ClassProbe.ets           （C05：@Builder 方法 + 文本源）
    entry/src/main/ets/reload/SpecProbe.ets            （N08：@Builder + @State）
    entry/src/main/ets/reload/PageInfo.ets             （D11/D13/D14：Page2/Page3 的标题、内容、结构标记）

用法：
    python patch_src/apply_patch.py            # v1 -> v2
    python patch_src/apply_patch.py --restore  # v2 -> v1（从备份恢复）
    python patch_src/apply_patch.py --check     # 只校验锚点齐全，不写文件
"""

import re
import sys
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from patch_table import V2_TABLE, ROWS  # noqa: E402

PROJECT = HERE.parent
ETS_DIR = PROJECT / 'entry' / 'src' / 'main' / 'ets' / 'reload'
TARGETS = [
    ETS_DIR / 'HotreloadScenarios.ets',
    ETS_DIR / 'SymbolTargets.ets',
    ETS_DIR / 'UiProbe.ets',
    ETS_DIR / 'ClassProbe.ets',
    ETS_DIR / 'SpecProbe.ets',
    ETS_DIR / 'PageInfo.ets',
]
BACKUP_DIR = HERE / '.bak'

ANCHOR = re.compile(r'^(\s*)(.*?)\s*//\s*(A\d\d|C\d\d|D\d\d|N\d\d)\s*$')


def parse_targets(text):
    """返回 {编号: (缩进, 代码)}，并检查编号是否重复。"""
    found = {}
    for line in text.splitlines():
        m = ANCHOR.match(line)
        if not m:
            continue
        indent, code, row_id = m.group(1), m.group(2), m.group(3)
        if not code.strip():
            continue  # 纯注释行（如 “// A07 新增独立函数”）
        if row_id in found:
            raise SystemExit(f'[error] 锚点重复：{row_id}')
        found[row_id] = (indent, code)
    return found


def load_all():
    """按文件读取锚点，返回 {编号: (文件, 缩进, 代码)}"""
    targets = {}
    for path in TARGETS:
        if not path.is_file():
            raise SystemExit(f'[error] 被测源码不存在：{path}')
        for row_id, (indent, code) in parse_targets(path.read_text(encoding='utf-8')).items():
            if row_id in targets:
                raise SystemExit(f'[error] 锚点 {row_id} 在多个文件里出现')
            targets[row_id] = (path, indent, code)
    return targets


def check():
    targets = load_all()
    missing = [i for i in V2_TABLE if i not in targets]
    if missing:
        raise SystemExit(f'[error] 源码缺少锚点：{", ".join(missing)}')
    already = [i for i in V2_TABLE if targets[i][2] == V2_TABLE[i]]
    if already:
        raise SystemExit(f'[error] 这些行已经是 v2，请先 --restore：{", ".join(already)}')
    print(f'[check] 锚点齐全：{len(targets)} 行（{len(TARGETS)} 个文件），其中可切换 {len(V2_TABLE)} 行')
    return targets


def backup(path):
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP_DIR / (path.name + '.v1.ets'))


def apply_v2():
    targets = check()
    for path in TARGETS:
        backup(path)

    per_file = {path: [] for path in TARGETS}
    hit = set()
    for path in TARGETS:
        text = path.read_text(encoding='utf-8')
        out = []
        for line in text.splitlines():
            m = ANCHOR.match(line)
            row_id = m.group(3) if m else None
            code = m.group(2) if m else ''
            if m and code.strip() and row_id in V2_TABLE:
                out.append(f'{m.group(1)}{V2_TABLE[row_id]} // {row_id}')
                hit.add(row_id)
            else:
                out.append(line)
        per_file[path] = '\n'.join(out) + '\n'
    if hit != set(V2_TABLE):
        raise SystemExit(f'[error] 替换不完整：缺 {", ".join(sorted(set(V2_TABLE) - hit))}')
    for path, text in per_file.items():
        path.write_text(text, encoding='utf-8')

    print(f'[patch] v1 -> v2 完成，共 {len(hit)} 处；备份：{BACKUP_DIR}')
    print('        测试点            修改内容                             补丁前 → 补丁后')
    for row in ROWS:
        row_id, title, change, old, new, mode = row
        if mode == 'keep':
            print(f'  {row_id}  {title:<18} {change[:34]:<36} 保持（主补丁不改）')
        else:
            print(f'  {row_id}  {title:<18} {change[:34]:<36} {old}  →  {new}')
    print('[next] DevEco Studio：Run/Debug（debug 构建）→ 工具栏 Hot Reload / Ctrl+S 生成 hqf')
    print('       然后 python resource/project/HotreloadTestDemo/make_assets.py --no-build')


def restore_v1():
    restored = []
    for path in TARGETS:
        src = BACKUP_DIR / (path.name + '.v1.ets')
        if not src.is_file():
            raise SystemExit(f'[error] 缺少备份：{src}')
        shutil.copy2(src, path)
        restored.append(path.name)
    print(f'[restore] v2 -> v1 完成：{", ".join(restored)}')


if __name__ == '__main__':
    if '--restore' in sys.argv:
        restore_v1()
    elif '--check' in sys.argv:
        check()
    else:
        apply_v2()
