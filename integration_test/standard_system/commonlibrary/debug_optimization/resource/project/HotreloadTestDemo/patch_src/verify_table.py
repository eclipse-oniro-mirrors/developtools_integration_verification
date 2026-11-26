# -*- coding: utf-8 -*-
"""静态校验：patch_table（用例断言）、面板源码、补丁代码三者是否仍然一致。"""
#
# 检查项：
# 1. 每个测试点在 HotreloadScenarios.ets 里有且仅有一个 `// <编号>` 锚点；
# 2. 字符串型测试点：v1 常量字面量 == 用例 OLD_TEXT 的后半段，V2_TABLE 字面量 == NEW_TEXT 的后半段；
# 3. 数值型测试点：OLD/NEW 的后半段数字与设计值一致（EXPECTED）；
# 4. titleOf / changeOf 的返回值与 patch_table 的「测试点」「修改内容」逐字一致；
# 5. keep 模式（C09/C10）不出现在 V2_TABLE。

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


import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from patch_table import ROWS, V2_TABLE  # noqa: E402

ETS = HERE.parent / 'entry' / 'src' / 'main' / 'ets' / 'reload' / 'HotreloadScenarios.ets'

# 数值型：补丁前 → 补丁后
EXPECTED = {
    'A01': (1, 2), 'A02': (3, 6), 'A03': (3, 4), 'A04': (7, 10), 'A05': (0, -6), 'A06': (1, 2),
    'C01': (1, 2), 'C02': (1, 2), 'C03': (3, 6), 'C04': (5, 10),
    'N01': (3, 9), 'N02': (4, 5), 'N03': (7, 10),
    'A11': (0, 100), 'N07': (0, 10),
}

ANCHOR = re.compile(r'^\s*(?P<code>.*?)\s*//\s*(?P<id>A\d\d|C\d\d|D\d\d|N\d\d)\s*$')
CONST = re.compile(r"private static readonly (?P<name>\w+): string = '(?P<lit>[^']*)';")
TITLE_CASE = re.compile(r"case '(?P<id>[A-Z]\d\d)': return (?:'(?P<val>[^']*)'|\"(?P<dval>[^\"]*)\");")


errors = []


def fail(msg):
    errors.append(msg)


def _check_anchors(lines) -> dict:
    anchors = {}
    for line in lines:
        m = ANCHOR.match(line)
        if m and m.group('code').strip():
            rid = m.group('id')
            if rid in anchors:
                fail('锚点重复：%s' % rid)
            anchors[rid] = m.group('code')
    for row in ROWS:
        if row[0] not in anchors:
            fail('缺少锚点：%s' % row[0])
    if set(V2_TABLE) - set(anchors):
        fail('V2_TABLE 里的编号缺锚点：%s' % sorted(set(V2_TABLE) - set(anchors)))
    return anchors


def _check_semantics(lines) -> None:
    src_consts = {}
    for line in lines:
        m = CONST.search(line)
        if m:
            src_consts[m.group('name')] = m.group('lit')

    for row in ROWS:
        rid, title, change, old, new, mode = row
        if rid in EXPECTED:
            v1, v2 = EXPECTED[rid]
            num_old = old.rsplit('=', 1)[-1].strip()
            num_new = new.rsplit('=', 1)[-1].strip()
            if num_old != str(v1):
                fail('%s OLD 语义值 %s 与设计 %s 不一致' % (rid, num_old, v1))
            if num_new != str(v2):
                fail('%s NEW 语义值 %s 与设计 %s 不一致' % (rid, num_new, v2))
        elif mode == 'replace':
            lit_old = old.split(': ', 1)[1]
            lit_new = new.split(': ', 1)[1]
            if lit_old not in src_consts.values():
                fail('%s OLD 字面量「%s」不在面板源码常量里' % (rid, lit_old))
            v2_line = V2_TABLE.get(rid, '')
            m = re.search(r"string = '(?P<lit>[^']*)';", v2_line)
            if not m or m.group('lit') != lit_new:
                fail('%s V2_TABLE 字面量与 NEW 语义不一致：%s' % (rid, lit_new))

    if 'C09' in V2_TABLE or 'C10' in V2_TABLE:
        fail('C09/C10 属结构变更（编译侧拒绝），不应出现在 V2_TABLE')


def _check_titles(text: str) -> None:
    title_block = text.split('static titleOf')[1].split('static changeOf')[0] if 'static titleOf' in text else ''
    change_block = text.split('static changeOf')[1].split('static probe')[0] if 'static changeOf' in text else ''
    titles = {m.group('id'): (m.group('val') if m.group('val') is not None else m.group('dval'))
              for m in TITLE_CASE.finditer(title_block)}
    changes = {m.group('id'): (m.group('val') if m.group('val') is not None else m.group('dval'))
               for m in TITLE_CASE.finditer(change_block)}
    for row in ROWS:
        rid, title, change = row[0], row[1], row[2]
        if titles.get(rid) != '%s %s' % (rid, title):
            fail('%s titleOf 与 patch_table 不一致：%r' % (rid, titles.get(rid)))
        if changes.get(rid) != change:
            fail('%s changeOf 与 patch_table 不一致：\n  源码 %r\n  表   %r' % (rid, changes.get(rid), change))


def main():
    text = ETS.read_text(encoding='utf-8')
    lines = text.splitlines()
    _check_anchors(lines)
    _check_semantics(lines)
    _check_titles(text)

    if errors:
        print('[FAIL] %s 处不一致' % len(errors))
        for item in errors:
            print('  - ' + item)
        return 1
    print('[OK] %s 个测试点：锚点、语义值、标题、修改内容与 patch_table 完全一致' % len(ROWS))
    print('[OK] 主补丁覆盖 %s 个点，结构性保持 %s 个点（%s）'
          % (len(V2_TABLE), len(ROWS) - len(V2_TABLE),
             ', '.join(r[0] for r in ROWS if r[5] == 'keep')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
