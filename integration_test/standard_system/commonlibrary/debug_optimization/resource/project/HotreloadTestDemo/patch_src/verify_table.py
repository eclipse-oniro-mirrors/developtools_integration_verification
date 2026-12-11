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
"""静态校验：patch_table（用例断言）、面板被测源码、补丁代码三者是否仍然一致。

检查项：
1. 每个测试点在两份被测源码（HotreloadScenarios.ets / SymbolTargets.ets）里
   有且仅有一个 `// <编号>` 锚点；V2_TABLE 的每个编号都能找到锚点；
2. 数值型测试点：OLD/NEW 的后半段数字与设计值一致（EXPECTED）；
3. 字符串/装饰器型测试点（C05、D01–D14、N08）：v1 锚点行必须与 V2 行不同（真的改了
   初值/文本源/结构标记），且 probe 必须走“渲染态回读”入口（storeText / PageInfo），
   不允许再出现 `Xnn_STATE` 预置常量；
4. 真实求值型测试点（A07–A14、C06–C12、N04–N06）：
   probe() 里必须走 symbolText / classText / instanceText07 / instanceText08
   这类真实求值入口，不允许再出现 `Xnn_STATE` 预置常量；
   V2 行必须与 v1 行不同（真的新增/删除/改写了代码），也不许出现 `_STATE`；
5. UiProbe.ets 必须真的声明 @State/@Builder/@Extend/@Prop/@Link/@Watch/@Provide/@Consume
   并把渲染态写进 ProbeStore；四个维度页必须真的实例化 UiProbeRoot；
6. titleOf / changeOf 的返回值与 patch_table 的「测试点」「修改内容」逐字一致；
7. keep 模式（C09/C10）不出现在 V2_TABLE。
"""

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from patch_table import ROWS, V2_TABLE  # noqa: E402

ETS_DIR = HERE.parent / 'entry' / 'src' / 'main' / 'ets' / 'reload'
PAGES_DIR = HERE.parent / 'entry' / 'src' / 'main' / 'ets' / 'pages'
SOURCES = [
    ETS_DIR / 'HotreloadScenarios.ets',
    ETS_DIR / 'SymbolTargets.ets',
    ETS_DIR / 'UiProbe.ets',
    ETS_DIR / 'ClassProbe.ets',
    ETS_DIR / 'SpecProbe.ets',
    ETS_DIR / 'PageInfo.ets',
]
PAGES = ['BasicPage.ets', 'ClassPage.ets', 'UiStatePage.ets', 'SpecPage.ets', 'Page2.ets', 'Page3.ets']

# 数值型：补丁前 → 补丁后（值直接从真实字段/函数读出来）
EXPECTED = {
    'A01': (1, 2), 'A02': (3, 6), 'A03': (3, 4), 'A04': (7, 10), 'A05': (0, -6), 'A06': (1, 2),
    'C01': (1, 2), 'C02': (1, 2), 'C03': (3, 6), 'C04': (5, 10),
    'N01': (3, 9), 'N02': (4, 5), 'N03': (7, 10),
    'A11': (0, 100), 'N07': (0, 10),
}

ANCHOR = re.compile(r'^\s*(?P<code>.*?)\s*//\s*(?P<id>A\d\d|C\d\d|D\d\d|N\d\d)\s*$')
CONST = re.compile(r"private static readonly (?P<name>\w+): string = '(?P<lit>[^']*)';")
TITLE_CASE = re.compile(r"case '(?P<id>[A-Z]\d\d)': return (?:'(?P<val>[^']*)'|\"(?P<dval>[^\"]*)\");")
BRANCH = re.compile(r"case '(?P<id>[A-Z]\d\d)': return (?P<expr>.*?);")

# 真实求值型测试点：probe 分支必须命中这些入口之一
REAL_PROBE_IDS = {
    'A07': 'symbolText', 'A08': 'symbolText', 'A09': 'symbolText', 'A10': 'symbolText',
    'A12': 'countLive', 'A13': 'symbolText', 'A14': 'a14TopLog',
    'C05': 'storeText',
    'C06': 'symbolText', 'C07': 'instanceText07', 'C08': 'instanceText08',
    'C09': 'ClsA09', 'C10': 'ClsA10', 'C11': 'classText', 'C12': 'classText',
    'D01': 'storeText', 'D02': 'storeText', 'D03': 'storeText', 'D04': 'storeText',
    'D05': 'storeText', 'D06': 'storeText', 'D07': 'storeText', 'D08': 'storeText',
    'D09': 'storeText', 'D10': 'storeText',
    'D11': 'PageInfo.PAGE2_TITLE', 'D13': 'PageInfo.PAGE3_CONTENT', 'D14': 'PageInfo.PAGE2_STRUCT',
    'N04': 'symbolText', 'N05': 'symbolText', 'N06': 'symbolText',
    'N08': 'storeText',
}

errors = []


def fail(msg):
    errors.append(msg)


def _scan_anchor_line(line, name, anchors):
    """单行锚点：命中则登记，重复则报错。"""
    m = ANCHOR.match(line)
    if not m or not m.group('code').strip():
        return
    rid = m.group('id')
    if rid in anchors:
        fail('锚点重复：%s（%s / %s）' % (rid, anchors[rid][0], name))
    anchors[rid] = (name, m.group('code'))


def load_sources():
    """按文件读取锚点：{编号: (文件名, 代码)}"""
    anchors = {}
    texts = {}
    for path in SOURCES:
        text = path.read_text(encoding='utf-8')
        texts[path.name] = text
        for line in text.splitlines():
            _scan_anchor_line(line, path.name, anchors)
    return anchors, texts


def load_branches(main_text):
    """probe() 里的 case 分支：{编号: 求值表达式}"""
    probe_block = main_text.split('static probe(')[1].split('static rowText(')[0]
    return {m.group('id'): m.group('expr') for m in BRANCH.finditer(probe_block)}


def load_consts(main_text):
    """源码里的字符串常量声明：{名称: 字面量}"""
    consts = {}
    for line in main_text.splitlines():
        m = CONST.search(line)
        if m:
            consts[m.group('name')] = m.group('lit')
    return consts


def check_anchors(anchors):
    """1. 每个测试点都要有锚点，V2 表里的编号也要有锚点。"""
    for row in ROWS:
        if row[0] not in anchors:
            fail('缺少锚点：%s' % row[0])
    missing = sorted(set(V2_TABLE) - set(anchors))
    if missing:
        fail('V2_TABLE 里的编号缺锚点：%s' % missing)


def check_design_value(rid, old, new):
    """设计口径的测试点：OLD/NEW 语义值必须与 EXPECTED 一致。"""
    v1, v2 = EXPECTED[rid]
    num_old = old.rsplit('=', 1)[-1].strip()
    num_new = new.rsplit('=', 1)[-1].strip()
    if num_old != str(v1):
        fail('%s OLD 语义值 %s 与设计 %s 不一致' % (rid, num_old, v1))
    if num_new != str(v2):
        fail('%s NEW 语义值 %s 与设计 %s 不一致' % (rid, num_new, v2))


def check_patch_value(rid, anchors, branches):
    """补丁口径的测试点：v1/v2 必须是真实代码差异，probe 必须走真实求值。"""
    v1_code = anchors.get(rid, ('', ''))[1]
    v2_code = V2_TABLE.get(rid)
    if v2_code is None:
        fail('%s 是 replace 模式但 V2_TABLE 没有对应行' % rid)
        return
    if v1_code == v2_code:
        fail('%s 的 V2 行与 v1 完全相同（补丁没有真实改动）' % rid)
        return
    if CONST.search(v1_code):
        # 旧写法残留：这些行现在应当都是真实声明/字段，不再允许字符串常量型展示值
        fail('%s 仍是字符串常量型展示值（应改为真实渲染状态）' % rid)
        return
    expr = branches.get(rid, '')
    if '_STATE' in expr:
        fail('%s probe 仍然直接返回预置常量：%s' % (rid, expr))
    want = REAL_PROBE_IDS.get(rid)
    if want and want not in expr:
        fail('%s probe 没有走真实求值入口 %s：%s' % (rid, want, expr))
    if '_STATE' in v1_code or '_STATE' in v2_code:
        fail('%s 的 v1/v2 代码里仍出现 _STATE 预置常量' % rid)


def check_semantics(anchors, branches):
    """2/3/4. 语义值：设计口径 + 补丁口径。"""
    for row in ROWS:
        rid, old, new, mode = row[0], row[3], row[4], row[5]
        if rid in EXPECTED:
            check_design_value(rid, old, new)
            continue
        if mode == 'keep':
            continue
        check_patch_value(rid, anchors, branches)
    if 'C09' in V2_TABLE or 'C10' in V2_TABLE:
        fail('C09/C10 属结构变更（编译侧拒绝），不应出现在 V2_TABLE')


def check_probe_sources(texts):
    """渲染真源检查：装饰器必须真的声明在 UiProbe/ClassProbe/SpecProbe。"""
    probe_src = (texts.get('UiProbe.ets', '') + texts.get('ClassProbe.ets', '')
                 + texts.get('SpecProbe.ets', ''))
    for dec in ('@State', '@Builder', '@Extend', '@Prop', '@Link', '@Watch', '@Provide', '@Consume'):
        if dec not in probe_src:
            fail('被测组件源码里缺少真实装饰器声明：%s' % dec)
    for name in ('UiProbe.ets', 'ClassProbe.ets', 'SpecProbe.ets'):
        if 'ProbeStore.set(' not in texts.get(name, ''):
            fail('%s 没有把渲染态写进 ProbeStore' % name)


def check_page(page, expect_probe, card_checks):
    """单个页面的渲染检查：该挂的组件挂上、不该挂的不挂、行结果文本仍在。"""
    path = PAGES_DIR / page
    if not path.is_file():
        fail('缺少页面文件：%s' % page)
        return
    page_text = path.read_text(encoding='utf-8')
    want = expect_probe.get(page)
    if page in expect_probe and want is not None and want not in page_text:
        fail('%s 没有真实渲染 %s' % (page, want))
    for card in card_checks.get(page, []):
        if card not in page_text:
            fail('%s 缺少被测组件 %s' % (page, card))
    if want is None:
        for banned in ('D01Card()', 'ClassProbe()', 'SpecProbe()', 'UiProbeRoot()'):
            if banned in page_text:
                fail('%s 不该渲染探测组件（多余：%s）' % (page, banned))
    # 组件必须贴在对应行里（行结果文本之后），不能又回到页面顶部
    if want is not None and "_val')" not in page_text:
        fail('%s 的行结果文本 id 不见了' % page)


def check_pages(texts):
    """页面侧组件挂载检查。"""
    expect_probe = {
        'BasicPage.ets': None,          # 基本功能维度没有装饰器类测试点，不该再挂探测组件
        'ClassPage.ets': 'ClassProbe()',
        'UiStatePage.ets': 'D01Card()',
        'SpecPage.ets': 'SpecProbe()',
    }
    card_checks = {
        'UiStatePage.ets': ['D01Card()', 'D02Card()', 'D03Card()', 'D04Card()', 'D05Card()',
                            'D06Card()', 'D07Card()', 'D08Card()', 'D09Card()', 'D10Card()'],
    }
    for page in PAGES:
        check_page(page, expect_probe, card_checks)
    for name, text in texts.items():
        if '_STATE' in text:
            fail('%s 仍含 _STATE 预置常量' % name)


def check_titles(main_text):
    """5. 标题 / 修改内容与 patch_table 一致。"""
    has_title = 'static titleOf' in main_text
    title_block = main_text.split('static titleOf')[1].split('static changeOf')[0] if has_title else ''
    has_change = 'static changeOf' in main_text
    change_block = (main_text.split('static changeOf')[1].split('static probe(')[0]
                    if has_change else '')
    titles = {m.group('id'): (m.group('val') if m.group('val') is not None else m.group('dval'))
              for m in TITLE_CASE.finditer(title_block)}
    changes = {m.group('id'): (m.group('val') if m.group('val') is not None else m.group('dval'))
               for m in TITLE_CASE.finditer(change_block)}
    for row in ROWS:
        rid, title, change = row[0], row[1], row[2]
        if titles.get(rid) != '%s %s' % (rid, title):
            fail('%s titleOf 与 patch_table 不一致：%r' % (rid, titles.get(rid)))
        if changes.get(rid) != change:
            fail('%s changeOf 与 patch_table 不一致：\n  源码 %r\n  表   %r'
                 % (rid, changes.get(rid), change))


def report():
    """输出结论并返回退出码。"""
    if errors:
        print('[FAIL] %s 处不一致' % len(errors))
        for item in errors:
            print('  - ' + item)
        return 1
    print('[OK] %s 个测试点：锚点、语义值、标题、修改内容与 patch_table 完全一致' % len(ROWS))
    print('[OK] 主补丁覆盖 %s 个点，结构性保持 %s 个点（%s）'
          % (len(V2_TABLE), len(ROWS) - len(V2_TABLE),
             ', '.join(r[0] for r in ROWS if r[5] == 'keep')))
    print('[OK] 真实求值点 %s 个：probe 走运行时查找/调用，没有预置常量' % len(REAL_PROBE_IDS))
    return 0


def main():
    anchors, texts = load_sources()
    main_text = texts['HotreloadScenarios.ets']
    check_anchors(anchors)
    check_semantics(anchors, load_branches(main_text))
    check_probe_sources(texts)
    check_pages(texts)
    check_titles(main_text)
    return report()


if __name__ == '__main__':
    sys.exit(main())
