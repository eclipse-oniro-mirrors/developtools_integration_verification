#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用例静态校验：语法、json 结构、类名/文件路径、与 patch_table 的语义一致性。"""

# Copyright (c) 2023 Huawei Device Co., Ltd.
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


import ast
import json
import sys
from pathlib import Path

PROJ = Path(__file__).resolve().parent
ROOT = PROJ.parents[2]
CASES = ROOT / 'testcases' / 'toolchain' / 'hotreload'
sys.path.insert(0, str(PROJ / 'patch_src'))
from patch_table import ROWS  # noqa: E402

ROW_MAP = {r[0]: r for r in ROWS}


def _class_constants(cls: ast.ClassDef) -> dict:
    out: dict = {}
    for item in cls.body:
        if not isinstance(item, ast.Assign) or len(item.targets) != 1:
            continue
        tgt = item.targets[0]
        if isinstance(tgt, ast.Name) and isinstance(item.value, ast.Constant):
            out[tgt.id] = item.value.value
    return out


def consts(tree):
    out: dict = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            out.update(_class_constants(node))
    return out


def main():
    errors = []
    pys = sorted(p for p in CASES.glob('test_hot_reload*Verify.py'))
    jsons = sorted(p for p in CASES.glob('test_hot_reload*Verify.json'))
    if len(pys) != len(jsons):
        errors.append('py/json 数量不一致：%s / %s' % (len(pys), len(jsons)))

    for py in pys:
        stem = py.stem
        tree = ast.parse(py.read_text(encoding='utf-8'))
        classes = [n.name for n in tree.body if isinstance(n, ast.ClassDef)]
        if stem not in classes:
            errors.append('%s: 未找到同名测试类 %s' % (stem, classes))
        c = consts(tree)
        case_id = c.get('CASE_ID')
        row = ROW_MAP.get(case_id)
        if row:
            want_title = '%s %s' % (row[0], row[1])
            if c.get('BUTTON_TEXT') != want_title:
                errors.append('%s: BUTTON_TEXT=%r，应为 %r' % (stem, c.get('BUTTON_TEXT'), want_title))
            if c.get('OLD_TEXT') != row[3]:
                errors.append('%s: OLD_TEXT=%r，应为 %r' % (stem, c.get('OLD_TEXT'), row[3]))
            if c.get('NEW_TEXT') != row[4]:
                errors.append('%s: NEW_TEXT=%r，应为 %r' % (stem, c.get('NEW_TEXT'), row[4]))
            if c.get('MODE') != row[5]:
                errors.append('%s: MODE=%r，应为 %r' % (stem, c.get('MODE'), row[5]))
            if c.get('CHANGE_DESC') != row[2]:
                errors.append('%s: CHANGE_DESC=%r，应为 %r' % (stem, c.get('CHANGE_DESC'), row[2]))
        for name in ('CASE_ID', 'CASE_TITLE', 'CHANGE_DESC', 'OLD_TEXT', 'NEW_TEXT', 'MODE'):
            if name not in c:
                errors.append('%s: 缺少常量 %s' % (stem, name))

        jf = py.with_suffix('.json')
        if not jf.is_file():
            errors.append('%s: 缺少同名 json' % stem)
            continue
        data = json.loads(jf.read_text(encoding='utf-8'))
        files = data.get('driver', {}).get('py_file', [])
        if files != ['toolchain/hotreload/%s.py' % stem]:
            errors.append('%s.json: py_file=%r' % (stem, files))

    if errors:
        print('[FAIL] %s 处问题' % len(errors))
        for e in errors:
            print('  - ' + e)
        return 1
    print('[OK] %s 个用例：语法/JSON/类名/语义常量全部一致（测试点 %s 个）' % (len(pys), len(ROW_MAP)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
