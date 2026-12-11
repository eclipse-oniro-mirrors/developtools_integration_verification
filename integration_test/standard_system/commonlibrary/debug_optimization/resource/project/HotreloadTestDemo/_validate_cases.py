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
"""用例静态校验：一个 module（维度）一个测试文件的结构、类名、语义常量与面板 id 一致性。

校验对象：testcases/toolchain/hotreload/ 下平铺的 7 个 module 文件（每个 py + 同名 json），
不再有 modules/ 子目录，也不再是“一个测试点一个文件”。逐项检查：
    1. 类名 = 文件名，且文件内只有一个 TestCase 子类；
    2. MODULE_KEY / MODULE_TITLE（中文名，不带编号字母）/ UI_SLUG / FIRST_ROW / CASE_IDS；
    3. rows 类模块的 CASES 与 patch_table.ROWS 的补丁前/补丁后语义值逐条一致；
    4. 每个测试点在源码里都有点按钮的 _check_row('<编号>' …) 调用（补丁前后各一次）；
    5. json 的 py_file 指向 toolchain/hotreload/<类名>.py；
    6. 面板侧 page_<slug> / nav_<slug> 确实存在（页面文件与 Index 入口）。
"""

import ast
import json
import re
import sys
from pathlib import Path

PROJ = Path(__file__).resolve().parent
ROOT = PROJ.parents[2]
CASES = ROOT / 'testcases' / 'toolchain' / 'hotreload'
PAGES = PROJ / 'entry' / 'src' / 'main' / 'ets' / 'pages'
sys.path.insert(0, str(PROJ / 'patch_src'))
from patch_table import ROWS  # noqa: E402

ROW_MAP = {r[0]: r for r in ROWS}

# 7 个 module 共用的公共基类（只维护一份，用例文件继承，不许再复制这些方法）
BASE_FILE = CASES / 'hotreload_case_base.py'
BASE_CLASS = 'HotReloadCaseBase'
SHARED_METHODS = [
    'setup', 'teardown', '_resolve_hqf',
    '_row_part', '_swipe', '_ensure_module', '_back_to_top', '_scroll_to_row',
    '_read_row_text', '_matches', '_tap_row', '_check_row', '_assert_pid_alive',
    '_hot_reload', '_load_patch', '_load_missing_patch', '_unload_patch', '_query_patch',
    '_push_variant',
    '_hilog_clear', '_hilog_grep', '_crash_files', '_assert_no_new_crash', '_text_visible',
]

# 期望的 7 个 module 文件（snake_case，与 _gen_hotreload_cases.py 的 MODULES 一致）
EXPECTED = [
    ('test_hotreload_basic_verify', 'A', '基本功能', 'basic', 'BasicPage'),
    ('test_hotreload_class_verify', 'C', '类修改', 'class', 'ClassPage'),
    ('test_hotreload_ui_state_verify', 'D', '页面UI与状态', 'ui', 'UiStatePage'),
    ('test_hotreload_spec_verify', 'N', '官网规格', 'spec', 'SpecPage'),
    ('test_hotreload_cross_module_verify', 'E', '跨模块与 import', 'basic', 'BasicPage'),
    ('test_hotreload_load_patch_verify', 'H', 'LoadPatch 流程', 'basic', 'BasicPage'),
    ('test_hotreload_error_verify', 'J', '错误处理', 'basic', 'BasicPage'),
]

EXPECTED_IDS = {
    'A': ['A%02d' % i for i in range(1, 15)],
    'C': ['C%02d' % i for i in range(1, 13)],
    'D': ['D01', 'D02', 'D03', 'D04', 'D05', 'D06', 'D07', 'D08', 'D09', 'D10', 'D11', 'D13', 'D14'],
    'N': ['N%02d' % i for i in range(1, 9)],
    'E': [],
    'H': ['H01', 'H02', 'H05', 'H06', 'H07', 'H08', 'H09', 'H10', 'H11', 'H12', 'H13', 'H14'],
    'J': ['J01', 'J02', 'J03', 'J04', 'J07'],
}

# E（跨模块与 import）当前不具备前置条件，按 N/A 处理：这四个点必须在 NOT_COVERED 里
# 逐条声明原因，且 CASE_IDS 必须为空（不允许拿同一断言重复 4 次冒充覆盖）。
NA_IDS = ['E03', 'E04', 'E09', 'E10']


def check_base_class(errors):
    """公共基类存在、类名正确、公共方法齐全（7 个 module 共用同一份）。"""
    if not BASE_FILE.is_file():
        errors.append('缺少公共基类 %s' % BASE_FILE.name)
        return
    tree = ast.parse(BASE_FILE.read_text(encoding='utf-8'))
    classes = [n for n in tree.body if isinstance(n, ast.ClassDef)]
    if [c.name for c in classes] != [BASE_CLASS]:
        errors.append('%s: 应只有一个公共基类 %s，实际 %s'
                      % (BASE_FILE.name, BASE_CLASS, [c.name for c in classes]))
        return
    defined = {n.name for n in classes[0].body if isinstance(n, ast.FunctionDef)}
    missing = [name for name in SHARED_METHODS if name not in defined]
    if missing:
        errors.append('%s: 缺少公共方法 %s' % (BASE_FILE.name, missing))


def class_info(tree, cls_name):
    """取用例类的基类名与类内方法名（用于校验“只继承、不复制”）。"""
    for node in tree.body:
        if not isinstance(node, ast.ClassDef) or node.name != cls_name:
            continue
        bases = []
        for base in node.bases:
            if isinstance(base, ast.Name):
                bases.append(base.id)
            elif isinstance(base, ast.Attribute):
                bases.append(base.attr)
        methods = [n.name for n in node.body if isinstance(n, ast.FunctionDef)]
        return bases, methods
    return [], []


def class_literals(tree):
    """取类体里的字面量常量（简单赋值），以及列表字面量（CASES / FLOW_CASES / REJECT_CASES）"""
    consts, lists = {}, {}
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        for item in node.body:
            if not isinstance(item, ast.Assign) or len(item.targets) != 1:
                continue
            target = item.targets[0]
            if not isinstance(target, ast.Name):
                continue
            try:
                value = ast.literal_eval(item.value)
            except Exception:
                continue
            consts[target.id] = value
            if isinstance(value, list):
                lists[target.id] = value
    return consts, lists


def file_stem(cls_name):
    """module 文件名规则（与 _gen_hotreload_cases.py 的 file_stem 一致）：等于类名。"""
    return cls_name


def collect_modules(errors):
    """按 EXPECTED 收集 module 文件，并检查旧的分文件残留。"""
    files = {}
    for item in EXPECTED:
        cls_name, key = item[0], item[1]
        py = CASES / ('%s.py' % file_stem(cls_name))
        if not py.is_file():
            errors.append('缺少 module 文件 %s' % py.name)
            continue
        files[key] = py

    leftovers = sorted(p.name for p in CASES.glob('TestHotReload*.py'))
    if leftovers:
        errors.append('残留旧命名（PascalCase）文件：%s' % leftovers)
    if (CASES / 'modules').exists():
        errors.append('仍存在 modules/ 子目录（应为平铺的 module 文件）')
    return files


def check_constants(errors, py, consts, item):
    """校验 module 类常量与 EXPECTED 一致。"""
    cls_name, key, title, slug, page = item
    if consts.get('MODULE_KEY') != key:
        errors.append('%s: MODULE_KEY=%r，应为 %r' % (py.name, consts.get('MODULE_KEY'), key))
    if consts.get('MODULE_TITLE') != title:
        errors.append('%s: MODULE_TITLE=%r，应为 %r' % (py.name, consts.get('MODULE_TITLE'), title))
    if 'MODULE_TITLE' in consts and re.match(r'^[A-Za-z]\s', str(consts.get('MODULE_TITLE'))):
        errors.append('%s: 维度名不应带编号字母前缀（%r）' % (py.name, consts.get('MODULE_TITLE')))
    if consts.get('UI_SLUG') != slug:
        errors.append('%s: UI_SLUG=%r，应为 %r' % (py.name, consts.get('UI_SLUG'), slug))
    if consts.get('PAGE_NAME') != page:
        errors.append('%s: PAGE_NAME=%r，应为 %r' % (py.name, consts.get('PAGE_NAME'), page))
    if consts.get('CASE_IDS') != EXPECTED_IDS[key]:
        errors.append('%s: CASE_IDS=%r，应为 %r'
                      % (py.name, consts.get('CASE_IDS'), EXPECTED_IDS[key]))
    first = EXPECTED_IDS[key][0] if EXPECTED_IDS[key] else 'A01'
    want_first = first if key in 'ACDN' else 'A01'
    if consts.get('FIRST_ROW') != want_first:
        errors.append('%s: FIRST_ROW=%r，应为 %r' % (py.name, consts.get('FIRST_ROW'), want_first))


def check_rows_cases(errors, py, key, cases, want, source):
    """行级维度（A/C/D/N）：CASES 表与 patch_table 一致，且断言分补丁前后两段。"""
    if cases != want:
        errors.append('%s: CASES 与 patch_table 不一致（见下方逐项差异）' % py.name)
        for got, expect in zip(cases, want):
            if got != expect:
                errors.append('  %s: %r，应为 %r' % (py.name, got, expect))
    if len(cases) != len(want):
        errors.append('  %s: CASES 条数 %s，应为 %s' % (py.name, len(cases), len(want)))
    if source.count('for case_id, title, old, new in self.CASES') != 2:
        errors.append('%s: 应有补丁前/补丁后两个遍历 cases 的循环' % py.name)
    if "'补丁前'" not in source or "'补丁后'" not in source:
        errors.append('%s: 缺少补丁前/补丁后的分阶段断言' % py.name)


def check_flow_cases(errors, py, key, lists, source):
    """流程/错误维度：测试点编号需出现，H 需有 FLOW_CASES 表。"""
    for case_id in EXPECTED_IDS[key]:
        if case_id not in source:
            errors.append('%s: 未覆盖测试点 %s' % (py.name, case_id))
    if key == 'H' and not lists.get('FLOW_CASES'):
        errors.append('%s: 缺少 FLOW_CASES 常量表' % py.name)


def check_na_cases(errors, py, lists, source):
    """N/A 维度（E）：CASE_IDS 为空，NOT_COVERED 逐条声明且不产出断言。"""
    if lists.get('CASE_IDS'):
        errors.append('%s: N/A 维度的 CASE_IDS 应为空，实际 %r'
                      % (py.name, lists.get('CASE_IDS')))
    not_covered = lists.get('NOT_COVERED')
    if not not_covered:
        errors.append('%s: 缺少 NOT_COVERED 未覆盖说明表' % py.name)
        return
    ids = [item[0] for item in not_covered]
    if ids != NA_IDS:
        errors.append('%s: NOT_COVERED 编号 %r，应为 %r' % (py.name, ids, NA_IDS))
    for item in not_covered:
        if len(item) != 4 or not all(str(part).strip() for part in item):
            errors.append('%s: NOT_COVERED 条目应含（编号/点名/修改内容/原因）：%r'
                          % (py.name, item))
    # 不允许用 NOT_COVERED 里的编号做断言，也不允许留下旧的 FLOW_CASES 冒充覆盖
    if lists.get('FLOW_CASES'):
        errors.append('%s: N/A 维度不应保留 FLOW_CASES 表' % py.name)
    if 'for case_id, point, change, reason in self.NOT_COVERED' not in source:
        errors.append('%s: process() 未引用 NOT_COVERED 做未覆盖声明' % py.name)


def check_cases(errors, py, key, lists, source):
    """校验用例表/测试点覆盖。"""
    if key == 'E':
        check_na_cases(errors, py, lists, source)
        return
    if key not in 'ACDN':
        check_flow_cases(errors, py, key, lists, source)
        return
    cases = lists.get('CASES') or []
    want = []
    for row in ROWS:
        if not row[0].startswith(key):
            continue
        want.append((row[0], row[1], row[3], row[3] if row[5] == 'keep' else row[4]))
    check_rows_cases(errors, py, key, cases, want, source)


def check_json_file(errors, py, cls_name):
    """校验同名 json：py_file 与 description。返回 json 是否存在。"""
    jf = py.with_suffix('.json')
    if not jf.is_file():
        errors.append('%s: 缺少同名 json' % py.name)
        return False
    data = json.loads(jf.read_text(encoding='utf-8'))
    want_py = ['toolchain/hotreload/%s.py' % file_stem(cls_name)]
    if data.get('driver', {}).get('py_file') != want_py:
        errors.append('%s.json: py_file=%r，应为 %r'
                      % (jf.name, data.get('driver', {}).get('py_file'), want_py))
    if '维度' not in data.get('description', ''):
        errors.append('%s.json: description 应写明维度名' % jf.name)
    return True


def check_panel_ids(errors, py, page, slug):
    """校验面板侧 id 真源：维度页页头 id 与首页入口 id。"""
    page_file = PAGES / ('%s.ets' % page)
    if not page_file.is_file():
        errors.append('%s: 缺少维度页 %s' % (py.name, page_file.name))
    elif "page_%s" % slug not in page_file.read_text(encoding='utf-8'):
        errors.append('%s: 维度页缺少页头 id page_%s' % (page_file.name, slug))

    index_file = PAGES / 'Index.ets'
    index_src = index_file.read_text(encoding='utf-8') if index_file.is_file() else ''
    # Index 的入口 id 是 'nav_' + moduleSlugOf(key) 动态拼的，两种写法都接受
    if not (('nav_' + slug) in index_src
            or ('nav_' in index_src and 'moduleSlugOf' in index_src)):
        errors.append('Index.ets: 缺少首页入口 id nav_%s' % slug)


def check_module(errors, item, py, covered):
    """单个 module 文件的全部校验。"""
    cls_name, key, title, slug, page = item
    source = py.read_text(encoding='utf-8')
    tree = ast.parse(source)
    classes = [n.name for n in tree.body if isinstance(n, ast.ClassDef)]
    if classes != [cls_name]:
        errors.append('%s: 应只有一个测试类 %s，实际 %s' % (py.name, cls_name, classes))
    consts, lists = class_literals(tree)
    bases, methods = class_info(tree, cls_name)
    if BASE_CLASS not in bases:
        errors.append('%s: 应继承公共基类 %s，实际基类 %s'
                      % (py.name, BASE_CLASS, bases))
    duplicated = sorted(set(SHARED_METHODS) & set(methods))
    if duplicated:
        errors.append('%s: 重复定义了公共方法 %s，应只在 %s 维护'
                      % (py.name, duplicated, BASE_FILE.name))
    check_constants(errors, py, consts, item)
    covered.extend(EXPECTED_IDS[key])
    check_cases(errors, py, key, lists, source)
    if not check_json_file(errors, py, cls_name):
        return
    check_panel_ids(errors, py, page, slug)


def report(errors, files, covered):
    """输出结论并返回退出码。"""
    if errors:
        print('[FAIL] %s 处问题' % len(errors))
        for e in errors:
            print('  - ' + e)
        return 1
    print('[OK] %s 个 module 文件：类名/常量/语义值/面板 id 全部一致'
          '（覆盖测试点 %s 个，另有 %s 个标注为未覆盖 N/A：%s）'
          % (len(files), len(covered), len(NA_IDS), '/'.join(NA_IDS)))
    return 0


def main():
    errors = []
    files = collect_modules(errors)
    check_base_class(errors)
    covered = []
    for item in EXPECTED:
        py = files.get(item[1])
        if py is None:
            continue
        check_module(errors, item, py, covered)

    extra = {'H01', 'H02', 'H05', 'H06', 'H07', 'H08', 'H09', 'H10', 'H11', 'H12', 'H13', 'H14',
             'J01', 'J02', 'J03', 'J04', 'J07'}
    missing = sorted((set(ROW_MAP) | extra) - set(covered))
    if missing:
        errors.append('未覆盖的测试点：%s' % missing)
    return report(errors, files, covered)


if __name__ == '__main__':
    sys.exit(main())
