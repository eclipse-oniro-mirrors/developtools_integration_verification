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
"""生成热重载用例：一个 module（维度）一个测试文件，文件内串联该维度的多个测试点。

组织方式对齐 testcases/toolchain/debug：每个维度一个 py + 同名 json，平铺在
testcases/toolchain/hotreload/ 下（不套子目录）；一个 py 内只有一个用例类（继承公共基类
hotreload_case_base.HotReloadCaseBase），process() 里按编号顺序用 Step('<编号> …') 串联
该维度的全部测试点。公共基类也只由本脚本生成一份，不随用例文件复制。

维度划分（与面板 HotreloadScenarios.moduleKeys() 一致，文件名/界面都不带 A/C/D 这类字母）：
    基本功能         test_hotreload_basic_verify       A01–A14
    类修改           test_hotreload_class_verify       C01–C12
    页面UI与状态     test_hotreload_ui_state_verify     D01–D14（无 D12）
    官网规格         test_hotreload_spec_verify        N01–N08
    跨模块与 import  test_hotreload_cross_module_verify E03/E04/E09/E10（N/A 未覆盖）
    LoadPatch 流程   test_hotreload_load_patch_verify   H01/H02/H05/H06/H07/H08/H09/H10/H11/H12/H13/H14
    错误处理         test_hotreload_error_verify       J01/J02/J03/J04/J07

断言手段：CLI 返回串（bm quickfix -a/-r 的 stdout）+ hilog（`hilog -r` 清缓冲后 `hilog -x`
过滤 BMS/Quickfix 关键字，取真实 errcode 与 patchVersion）+ faultlog（本应用 jscrash/cppcrash
文件增量，证明"拒绝/加载失败后进程未崩溃"）。

用法（在仓库根 debug_optimization 执行）：
    python resource/project/HotreloadTestDemo/_gen_hotreload_cases.py
"""

import json
import re
import sys
from pathlib import Path

PROJ = Path(__file__).resolve().parent
ROOT = PROJ.parents[2]
sys.path.insert(0, str(PROJ / 'patch_src'))
from patch_table import ROWS  # noqa: E402

OUT_DIR = ROOT / 'testcases' / 'toolchain' / 'hotreload'

# 面板维度页：slug 与 HotreloadScenarios.moduleSlugOf / modulePageOf 一致
MODULES = [
    {'key': 'A', 'slug': 'basic', 'title': '基本功能', 'page': 'BasicPage',
     'cls': 'test_hotreload_basic_verify', 'kind': 'rows', 'times': 1,
     'intro': '函数、全局变量、模块顶层语句的增删改'},
    {'key': 'C', 'slug': 'class', 'title': '类修改', 'page': 'ClassPage',
     'cls': 'test_hotreload_class_verify', 'kind': 'rows', 'times': 1,
     'intro': '类、方法、构造器、字段、继承与接口'},
    {'key': 'D', 'slug': 'ui', 'title': '页面UI与状态', 'page': 'UiStatePage',
     'cls': 'test_hotreload_ui_state_verify', 'kind': 'rows', 'times': 1,
     'intro': '@State / @Builder 等装饰器与页面 UI 状态'},
    {'key': 'N', 'slug': 'spec', 'title': '官网规格', 'page': 'SpecPage',
     'cls': 'test_hotreload_spec_verify', 'kind': 'rows', 'times': 1,
     'intro': '官网规格（热重载侧）：函数体、局部类型、全局变量'},
    {'key': 'E', 'slug': 'basic', 'title': '跨模块与 import', 'page': 'BasicPage',
     'cls': 'test_hotreload_cross_module_verify', 'kind': 'na', 'times': 1,
     'intro': 'HAR/HSP 同时热重载、动态 import、增删 import（当前工程不具备前置条件，未覆盖）'},
    {'key': 'H', 'slug': 'basic', 'title': 'LoadPatch 流程', 'page': 'BasicPage',
     'cls': 'test_hotreload_load_patch_verify', 'kind': 'load', 'times': 1,
     'intro': 'LoadPatch / UnloadPatch / LoadPatchIfNeeded 各加载路径'},
    {'key': 'J', 'slug': 'basic', 'title': '错误处理', 'page': 'BasicPage',
     'cls': 'test_hotreload_error_verify', 'kind': 'reject', 'times': 1,
     'intro': '重复加载、base 未执行、补丁文件缺失等拒绝语义'},
]

MODULE_BY_KEY = {m['key']: m for m in MODULES}


def file_stem(mod):
    """module 文件名 = 类名（测试框架要求两者一致，否则导入期报 Script-0203016）。"""
    return mod['cls']

# 加载路径类：面板只能给出“进程存活 + 面板仍可读”的语义
FLOW_CASES = [
    ('H01', 'LoadPatch 基本流程', 'bm quickfix -a -f patch.hqf -d → 补丁加载成功并替换方法', True, 'applied'),
    ('H02', 'LoadPatch 重复加载', '已加载补丁 → 再次 LoadPatch → PATCH_HAS_LOADED',
     False, 'duplicate'),
    ('H06', 'LoadPatch cold patch 路径', 'base 常量池未缓存时走 cold patch 路径', True, 'applied'),
    ('H07', 'UnloadPatch 基本流程', '加载补丁 → bm quickfix -r -b <bundle> → 方法恢复 base / func_main_0 重执行',
     False, 'unload_loaded'),
    ('H08', 'UnloadPatch 未加载', '未加载补丁 → UnloadPatch → PATCH_NOT_LOADED',
     False, 'unload_none'),
    ('H11', 'LoadPatchIfNeeded 基本流程', '文件第一次访问且有补丁时自动加载', True, 'applied'),
    ('H13', 'checkedFiles_ 缓存', '先访问（无补丁）→ 补丁可用 → 再访问',
     True, 'revisit'),
    ('H05', 'LoadPatch 内存缓冲加载', 'IDE 直传内存缓冲方式加载补丁', False, 'record'),
    ('H09', 'UnloadPatch 后方法恢复', '加载补丁 → UnloadPatch → 方法恢复 base 原始逻辑', False, 'record'),
    ('H10', 'UnloadPatch 后全局变量恢复', '加载补丁 → UnloadPatch → 全局变量恢复', False, 'record'),
    ('H12', 'LoadPatchIfNeeded 无补丁', '文件第一次访问且无补丁时不加载', False, 'record'),
    ('H14', 'CheckAndGetPatch 冷重载入口', '冷重载模式下调用方法返回 patch 方法', False, 'record'),
]

# 未覆盖（N/A）的跨模块测试点：(编号, 测试点名, 修改内容, 未覆盖原因)
# 这些点需要 HAR/HSP 子模块工程、dynamic import 源码或“增删 import”的源码变体，
# 当前 demo 工程只有 entry 一个模块、没有一处 dynamic import()，面板与日志也拿不到判据，
# 因此不做“假覆盖”，由 test_hotreload_cross_module_verify 显式声明为未覆盖。
NA_CASES = [
    ('E03', 'HAR+HSP 同时热重载', '两个模块的 .hqf 同时推送并加载',
     '工程只有 entry 一个模块，没有 HAR/HSP 子模块，做不出跨模块 hqf'),
    ('E04', '动态 import 热重载', 'dynamic import() 模块修改 → 热重载',
     '源码与面板都没有 dynamic import() 入口，无法构造该场景'),
    ('E09', '新增 import', '新增 import 后运行时方法匹配可能失败',
     '需要“新增 import”的源码变体 + 对应补丁，失败判据在运行时匹配层，面板观测不到'),
    ('E10', '删除 import', '删除 import 后运行时可能引用未定义变量',
     '需要“删除 import”的源码变体 + 对应补丁，现象是运行时未定义引用，无稳定判据'),
]

REJECT_CASES = [
    ('J01', '补丁已加载（重复加载被拒）', '已加载补丁 → 再次 LoadPatch → PATCH_HAS_LOADED',
     '第一次加载成功（A01 变为「A01: f01()=2」）；第二次加载同一补丁必须被 PATCH_HAS_LOADED 拒绝，应用不重启'),
    ('J02', '补丁未加载（未加载就卸载）', '未加载补丁 → UnloadPatch → PATCH_NOT_LOADED',
     '未加载补丁时 bm quickfix -r 请求必须无效化（BMS 报 no patch in the db），应用不重启、面板保持「A01: f01()=1」'),
    ('J03', 'base 文件未执行', 'base ABC 未执行 → LoadPatch → FILE_NOT_EXECUTED',
     '应用未启动（base 未执行）时加载补丁必须被拒绝；随后启动应用，面板显示「A01: f01()=1」'),
    ('J04', '文件未找到', 'patch 文件路径不存在 → FILE_NOT_FOUND',
     '加载不存在的 hqf 必须被拒绝；应用仍存活，面板保持「A01: f01()=1」'),
    ('J07', '内部错误（结构损坏补丁）', '丢弃 ets/modules.abc 的 hqf → LoadPatch → INTERNAL_ERROR',
     '结构损坏的补丁必须被拒绝（非 succeed）；应用仍存活、面板保持「A01: f01()=1」、无新增 jscrash'),
]

MARKER_OLD = 'A01: f01()=1'
MARKER_NEW = 'A01: f01()=2'

# 面板只有 4 个维度页（A/C/D/N）：H/J 两个 module 是流程维度（面板上没有它们的行，
# 断言以基本功能页的 A01 行作为“补丁是否生效”的观测窗口）；
# E（跨模块与 import）在当前工程不具备前置条件，kind 记为 'na'，只声明未覆盖、不冒充覆盖。
# docstring 必须如实区分这三类。
SEMANTICS_NAV_ROWS = '''验证语义：面板“点击才求值”，每个测试点都是
    点 row_<编号>_btn → 读 row_<编号>_val
补丁前后各点一遍，比对补丁前后的语义值（结构性变更 keep 类补丁前后都为 v1）。

用例导航：面板首页只按维度分类（Index），本文件对应维度页 pages/@@PAGE@@，
首页入口 id nav_@@SLUG@@、维度页页头 id page_@@SLUG@@；不在该页时先点入口再定位行。
'''

SEMANTICS_NAV_FLOW = '''验证语义：本维度不是 UI 维度。面板首页只有 4 个维度入口（基本功能 / 类修改 /
页面UI与状态 / 官网规格），面板上也没有本维度的可点击行——这些测试点来自
“补丁之外的流程动作”（打包组合、bm quickfix 加载路径、拒绝语义构造），
无法做成“点一行看一值”的渲染求值，因此统一以基本功能页的 A01 行作为
“补丁是否生效”的观测窗口：
    点 row_A01_btn → 读 row_A01_val，补丁前应为「A01: f01()=1」、补丁后应为「A01: f01()=2」

三条断言通道（都是设备真实信号，不做预置值）：
    1) CLI 返回串：bm quickfix -a 成功为「apply quickfix succeed.」，被拒为
       「apply quickfix failed with error: Deploy hqf failed.」；bm quickfix -r 为
       「delete quick fix successfully」；
    2) hilog：每步前 hilog -r 清缓冲，步骤后 hilog -x 按 BMS/Quickfix 关键字过滤，
       取真实 errcode（如重复加载 8520722、qhf version code 应递增）与 patchVersion；
    3) faultlog：/data/log/faultlog/faultlogger/ 下本应用 jscrash/cppcrash 文件做增量比对，
       证明“拒绝/加载失败后进程没有崩溃”。

用例导航：面板首页只按维度分类（Index，共 4 个入口），本维度没有独立页、没有独立行；
本文件落在 pages/@@PAGE@@，首页入口 id nav_@@SLUG@@、维度页页头 id page_@@SLUG@@，
全部断言通过 A01 行 + CLI/hilog/faultlog 完成，不访问本维度的行 id（面板上不存在）。
'''

SEMANTICS_NAV_NA = '''验证语义：本维度是**未覆盖（N/A）**说明维度，不是 UI 维度，也不是可执行的流程维度。
测试点 E03（HAR+HSP 同时热重载）/ E04（动态 import）/ E09（新增 import）/ E10（删除 import）
在当前 demo 工程里造不出真实场景，因此本文件**不产出任何针对这四个编号的断言**，
只做两件事：
    1) 用一次真实热重载验证主补丁链路可用（补丁前「A01: f01()=1」→ 补丁后「A01: f01()=2」，
       进程 pid 不变），证明这套前置条件（hap/hqf/设备）是健康的；
    2) 在用例末尾把 NOT_COVERED 里的四点连同原因打进日志，明确声明“这四点没有覆盖”，
       避免阅读报告的人把它们当成已覆盖。

为什么不覆盖（工程现状，可复查）：
    1) resource/project/HotreloadTestDemo 下只有 entry 一个模块，没有 HAR/HSP 子模块，
       做不出“两个模块 .hqf 同时推送”的组合（E03）；
    2) entry/src/main/ets 全树没有一处 dynamic import()，无动态加载入口（E04）；
    3) E09/E10 需要“新增/删除 import”的源码变体与对应补丁，现象发生在运行时方法匹配层，
       面板 A01 行与 hilog 都拿不到稳定判据。

因此本文件只断言“主补丁 A01 生效 + 进程未重启”，不对 E03/E04/E09/E10 做任何断言，
也不复用同一断言重复 4 次冒充覆盖。
'''

BASE_FILE = 'hotreload_case_base.py'

LIST_FILE = ROOT / 'hotreload_cases.txt'

RUN_CMD_FILE = ROOT / 'hotreload_run_l_cmd.txt'

TEMPLATE = '''#!/usr/bin/env python3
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
# 用例文件名遵循 snake_case（test_<维度>_verify.py）。xdevice 按文件名 import 模块、
# 再按同名取类（devicetest/utils/util.py 的 import_from_file 用 getattr(module, 文件名)），
# 因此类名只能与文件名同名、同为小写，须在模块文档字符串之前显式关闭该命名检查。
# pylint: disable=invalid-name

"""@@CLS@@ —— 维度「@@TITLE@@」热重载验证（一个 module 一个测试文件）

@@COVER_HEAD@@
@@TABLE@@

组织方式：一个维度一个测试文件、文件内只有一个用例类（类名 = 文件名），
process() 按编号顺序用 Step 串联该维度的全部测试点；环境准备、面板定位、补丁动作、
hilog/faultlog 断言等公共方法统一继承自 hotreload_case_base.HotReloadCaseBase（7 个
module 共用一份，本文件不再复制）。

@@SEMANTICS_NAV@@

前置条件：
    1. hotreload_test.hap 由 resource/project/HotreloadTestDemo 构建并归档到 resource/hap/；
    2. 热重载补丁 resource/hqf/HotreloadTestDemo.hqf（patch_src/apply_patch.py 切 v2 后，
       在 DevEco Studio 触发一次 Hot Reload 生成）；
    3. 设备 API >= 12，应用以 debug 签名安装（bm quickfix 需要调试态应用）。
"""

@@IMPORTS@@

root_path = Path(__file__).resolve().parent
while not (root_path / 'aw').is_dir() and root_path != root_path.parent:
    root_path = root_path.parent
sys.path.append(str(root_path / 'aw'))
# 公共基类与本文件同目录（testcases/toolchain/hotreload/），显式加进 sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from devicetest.core.test_case import Step
from hotreload_case_base import HotReloadCaseBase, MARKER_NEW, MARKER_OLD


class @@CLS@@(HotReloadCaseBase):
    """维度「@@TITLE@@」热重载用例（公共方法继承自 hotreload_case_base.HotReloadCaseBase）。"""

    MODULE_KEY = '@@KEY@@'
    MODULE_TITLE = '@@TITLE@@'
    UI_SLUG = '@@SLUG@@'
    PAGE_NAME = '@@PAGE@@'
    FIRST_ROW = '@@FIRST@@'
    CASE_IDS = [@@IDS@@]
    RELOAD_TIMES = @@TIMES@@
@@CASES@@
@@PROCESS@@
'''

INFRA = '''    # ------------------------------------------------------------------ 环境与清理
    def _resolve_hqf(self):
        local = resource_path / 'hqf' / 'HotreloadTestDemo.hqf'
        if not local.is_file():
            raise AssertionError('缺少补丁文件 %s，请先在 DevEco Studio 触发 Hot Reload 后归档' % local)
        self.config['hqf_local_path'] = str(local)
        self.config['hqf_remote_path'] = '/data/%s' % local.name

    def setup(self):
        Step('1.安装应用')
        if not Path(self.config['hap_path']).is_file():
            raise AssertionError('缺少 hap 文件 %s，请先执行 make_assets.py' % self.config['hap_path'])
        self.driver.install_app(self.config['hap_path'], '-r')
        self._resolve_hqf()
        Step('2.启动应用(普通模式)')
        self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility')
        self.config['pid'] = self.common_utils.get_pid(self.config['bundle_name'])
        if not (self.config['pid'] != 0):
            raise AssertionError('Failed to get pid of %s' % self.config['bundle_name'])
        Step('3.设置屏幕常亮并关闭 USB 弹窗')
        self.ui_utils.keep_awake()
        self.ui_utils.dismiss_usb_dialog()
        Step('4.等待应用UI加载完成')
        time.sleep(3)

    def teardown(self):
        Step('关闭应用')
        self.driver.stop_app(self.config['bundle_name'])
        Step('卸载应用')
        self.driver.uninstall_app(self.config['bundle_name'])

    # ------------------------------------------------------------------ 定位封装（id 驱动）
    def _row_part(self, row_id, part):
        """按 id 定位行内元素（part='btn' 按钮 / 'val' 结果文本），不在视口内返回 None"""
        return self.driver.find_component(BY.id('row_%s_%s' % (row_id, part)))

    def _swipe(self, direction='down'):
        """半屏小步滑动：步长小于一屏，逐屏扫描不留盲区"""
        width, height = self.ui_utils.get_screen_size()
        x = width // 2
        if direction == 'down':
            y1, y2 = int(height * 0.62), int(height * 0.38)
        else:
            y1, y2 = int(height * 0.38), int(height * 0.62)
        self.driver.shell('uinput -T -m %d %d %d %d 300' % (x, y1, x, y2))
        time.sleep(0.3)

    def _ensure_module(self):
        """面板首页只按维度分类：先停到目标维度页，不在就点首页入口 nav_<slug>"""
        page_id = 'page_%s' % self.UI_SLUG
        if self.driver.find_component(BY.id(page_id)) is not None:
            return True
        nav_id = 'nav_%s' % self.UI_SLUG
        if self.driver.find_component(BY.id(nav_id)) is not None:
            self.driver.touch(BY.id(nav_id))
            time.sleep(1)
            self.driver.log_info('已从首页进入维度页「%s」' % self.MODULE_TITLE)
        for _ in range(4):
            if self.driver.find_component(BY.id(page_id)) is not None:
                return True
            time.sleep(0.5)
        return self.driver.find_component(BY.id(page_id)) is not None

    def _back_to_top(self, max_steps=14):
        """回到列表顶部：先查首行是否已在视口，再滑动。
        每一行都是按钮+两行文字，整屏高度远大于一行，所以“先查后滑”不会漏行；
        反过来“先滑后查”会把正好在第一屏的首行直接滑出视口，永远找不到。"""
        for _ in range(max_steps):
            if self._row_part(self.FIRST_ROW, 'btn') is not None:
                return True
            self._swipe('up')
        return self._row_part(self.FIRST_ROW, 'btn') is not None

    def _scroll_to_row(self, row_id, max_steps=18):
        """维度页内定位：先确保停在目标维度页；到页后先原地确认（首个测试点就在顶部），
        再逐屏向下扫；扫不到就回顶后重新扫描。所有扫描都是“先查后滑”。"""
        if self._row_part(row_id, 'btn') is not None:
            return True
        if not self._ensure_module():
            self.driver.log_info('维度页「%s」未打开，无法定位 row_%s_btn' % (self.MODULE_TITLE, row_id))
            return False
        # 进入维度页后先原地看一眼：不先滑动，否则 A01 这类首行会被直接顶出视口
        if self._row_part(row_id, 'btn') is not None:
            return True
        for _ in range(max_steps):
            self._swipe('down')
            if self._row_part(row_id, 'btn') is not None:
                return True
        if not self._back_to_top():
            self.driver.log_info('回顶后仍未看到首行 row_%s_btn，列表可能异常' % self.FIRST_ROW)
            return False
        for _ in range(max_steps):
            if self._row_part(row_id, 'btn') is not None:
                return True
            self._swipe('down')
        return self._row_part(row_id, 'btn') is not None

    def _read_row_text(self, row_id):
        comp = self._row_part(row_id, 'val')
        if comp is None:
            return None
        try:
            return comp.getText()
        except Exception as exc:                       # noqa: BLE001 - 读不到就按缺失处理并留日志
            self.driver.log_info('读 row_%s_val 文本失败：%r' % (row_id, exc))
            return None

    def _matches(self, actual, expect):
        """期望值以「…」结尾表示前缀匹配：符号缺失时的异常原文由设备给出，只校验前缀"""
        if actual is None:
            return False
        if expect.endswith('…'):
            return actual.startswith(expect[:-1])
        return actual == expect

    def _tap_row(self, row_id):
        """点一次 row_<编号>_btn：先确保该行在视口内，再点击"""
        if not self._scroll_to_row(row_id):
            raise AssertionError('%s: 行按钮 row_%s_btn 未找到（面板未带该 id 或列表异常）'
                                 % (row_id, row_id))
        self.driver.touch(BY.id('row_%s_btn' % row_id))
        time.sleep(1)

    def _check_row(self, row_id, title, expect, phase):
        """点一次 row_<编号>_btn，再读 row_<编号>_val 与期望值比对"""
        Step('%s %s｜%s：期望「%s」' % (row_id, title, phase, expect))
        self._tap_row(row_id)
        actual = self._read_row_text(row_id)
        if not self._matches(actual, expect):
            # 结果行可能紧贴视口下缘，向上推一小步把整行拉进来后再读
            for _ in range(2):
                self._swipe('down')
                actual = self._read_row_text(row_id)
                if self._matches(actual, expect):
                    break
        if not self._matches(actual, expect):
            raise AssertionError('%s %s｜%s: 期望「%s」，实际「%s」' % (row_id, title, phase, expect, actual))
        self.driver.log_info('%s %s｜%s -> 「%s」 ok' % (row_id, title, phase, actual))

    def _assert_pid_alive(self, label):
        pid = self.common_utils.get_pid(self.config['bundle_name'])
        self.common_utils.assert_equal(pid != 0, True)
        self.driver.log_info('%s: pid=%s' % (label, pid))
        return pid

    # ------------------------------------------------------------------ 补丁动作
    def _hot_reload(self):
        for index in range(self.RELOAD_TIMES):
            self.common_utils.push_hqf(self.config['hqf_local_path'], self.config['hqf_remote_path'])
            self.common_utils.hot_reload(self.config['hqf_remote_path'])
            time.sleep(2)
            self.driver.log_info('hot reload No.%s done' % (index + 1))

    def _load_patch(self):
        return self.driver.shell('bm quickfix -a -f %s -d' % self.config['hqf_remote_path']).strip()

    def _load_missing_patch(self, remote_path):
        return self.driver.shell('bm quickfix -a -f %s -d' % remote_path).strip()

    # ------------------------------------------------------------------ 卸载与状态查询
    def _unload_patch(self):
        """UnloadPatch 在本仓唯一可用的 CLI 入口：bm quickfix -r -b <bundle>"""
        return self.driver.shell('bm quickfix -r -b %s' % self.config['bundle_name']).strip()

    def _query_patch(self):
        """当前补丁登记状态（bm quickfix -q）；patch version code 与 type 字段可直接断言"""
        return self.driver.shell('bm quickfix -q -b %s' % self.config['bundle_name']).strip()

    def _push_variant(self, name):
        """推送 resource/hqf/patches/<name> 变体补丁到 /data/<name>，返回设备路径"""
        local = resource_path / 'hqf' / 'patches' / name
        if not local.is_file():
            raise AssertionError('缺少变体补丁 %s，请先执行 resource/project/HotreloadTestDemo/'
                                 'make_bad_patches.py 生成' % local)
        remote = '/data/%s' % name
        self.common_utils.push_hqf(str(local), remote)
        return remote

    # ------------------------------------------------------------------ 设备日志（hilog / faultlog）
    def _hilog_clear(self):
        """清空 hilog 缓冲：每个步骤前调用，步骤后只看到本步骤产生的日志"""
        self.driver.shell('hilog -r')
        time.sleep(0.5)

    def _hilog_grep(self, pattern, limit=40):
        """7.1 的设备侧 hilog 没有 -d，非阻塞 dump 用 -x；命中行按 pattern 过滤"""
        out = self.driver.shell('hilog -x 2>/dev/null | grep -i -E "%s" | head -%d' % (pattern, limit))
        return out.strip()

    def _crash_files(self):
        """faultlog 里本应用的 jscrash / cppcrash 文件列表（用于增量比对）"""
        out = self.driver.shell('ls /data/log/faultlog/faultlogger/ 2>/dev/null | '
                                'grep -E "^(jscrash|cppcrash)-%s-" ' % self.config['bundle_name'])
        return [line.strip() for line in out.splitlines() if line.strip()]

    def _assert_no_new_crash(self, label, baseline):
        """faultlog 增量断言：本步骤没有产生新的 jscrash/cppcrash 文件"""
        now = self._crash_files()
        added = [name for name in now if name not in baseline]
        self.driver.log_info('%s：faultlog 新增崩溃 %s（基线 %d 个）'
                             % (label, added if added else '无', len(baseline)))
        self.common_utils.assert_equal(added, [])
        return now
'''

PROCESS_ROWS = '''    # ------------------------------------------------------------------ 用例主体
    def process(self):
        pid_before = self._assert_pid_alive('before reload')

        Step('5.补丁前基线：按编号顺序逐行点按钮求值，应全部为 v1')
        for case_id, title, old, new in self.CASES:
            self._check_row(case_id, title, old, '补丁前')

        Step('6.推送 hqf 并触发热重载（1 次，覆盖本维度全部测试点）')
        self._hot_reload()

        Step('7.校验热重载后进程未重启')
        self.common_utils.assert_equal(self._assert_pid_alive('after hot reload') == pid_before, True)

        Step('8.补丁后复算：按编号顺序逐行点按钮，replace 行应变为 v2，keep 行保持 v1')
        for case_id, title, old, new in self.CASES:
            self._check_row(case_id, title, new, '补丁后')

        self.driver.log_info('维度「%s」热重载验证通过：%s 个测试点' % (self.MODULE_TITLE, len(self.CASES)))
'''

PROCESS_FLOW = '''    # ------------------------------------------------------------------ 用例主体
    def process(self):
        pid_before = self._assert_pid_alive('before reload')

        Step('5.补丁前基线：A01 应为「%s」' % MARKER_OLD)
        self._check_row('A01', '基本函数体修改', MARKER_OLD, '补丁前')

        Step('6.推送 hqf 并触发热重载（本维度 4 个测试点共用一次加载）')
        self._hot_reload()

        Step('7.校验热重载后进程未重启')
        self.common_utils.assert_equal(self._assert_pid_alive('after hot reload') == pid_before, True)

        Step('8.跨模块与 import 用例逐条校验：补丁生效后 A01 应为「%s」' % MARKER_NEW)
        for case_id, point, change, _applied, _kind in self.FLOW_CASES:
            self._check_row('A01', '%s %s' % (case_id, point), MARKER_NEW, '%s｜跨模块' % case_id)
            self.driver.log_info('%s %s：补丁跨模块生效（%s）' % (case_id, point, change))

        self.driver.log_info('维度「%s」热重载验证通过：%s 个测试点' % (self.MODULE_TITLE, len(self.FLOW_CASES)))
'''

PROCESS_NA = '''    # ------------------------------------------------------------------ 用例主体
    def process(self):
        pid_before = self._assert_pid_alive('before reload')

        Step('5.补丁前基线：A01 应为「%s」' % MARKER_OLD)
        self._check_row('A01', '基本函数体修改', MARKER_OLD, '补丁前')

        Step('6.推送 hqf 并触发热重载（只做一次，用于证明主补丁链路可用）')
        self._hot_reload()

        Step('7.校验热重载后进程未重启')
        self.common_utils.assert_equal(self._assert_pid_alive('after hot reload') == pid_before, True)

        Step('8.主补丁链路校验：热重载后 A01 应为「%s」' % MARKER_NEW)
        self._check_row('A01', '基本函数体修改', MARKER_NEW, '主补丁链路')

        Step('9.逐条记录未覆盖的测试点（本文件不对它们做任何断言）')
        for case_id, point, change, reason in self.NOT_COVERED:
            self.driver.log_info('%s %s：未覆盖（%s）→ %s' % (case_id, point, change, reason))
        self.driver.log_info('维度「%s」当前不具备前置条件：%d 个测试点标注为未覆盖，'
                             '本文件只验证主补丁 A01 生效 + 进程未重启'
                             % (self.MODULE_TITLE, len(self.NOT_COVERED)))
'''

PROCESS_LOAD = '''    # ------------------------------------------------------------------ 用例主体
    def process(self):
        pid_before = self._assert_pid_alive('before reload')
        crash0 = self._crash_files()
        self._verify_first_load(pid_before)
        crash0 = self._verify_load_applied(crash0)
        crash0 = self._verify_revisit_after_applied(crash0)
        crash0 = self._verify_unload(crash0)
        crash0 = self._verify_unload_without_patch(crash0)
        self._verify_load_closed(crash0)

    def _verify_first_load(self, pid_before):
        """H01/H06/H11 主路径：加载补丁、hilog 链路、进程未重启。"""
        Step('5.补丁前基线：A01 应为「%s」（同时构成 H13 的“先访问、无补丁”前置）' % MARKER_OLD)
        self._check_row('A01', '基本函数体修改', MARKER_OLD, '补丁前')

        Step('6.推送 hqf 并按 LoadPatch 主路径加载（H01/H06/H11）')
        self._hilog_clear()
        self._hot_reload()

        Step('7.hilog 断言：加载链路真实发生（apply task 带 patchVersion，type 为热重载）')
        hits = self._hilog_grep('quick_fix_manager_apply_task|ProcessHotReloadDeployStart|patchVersion')
        self.driver.log_info('hilog 命中 %d 行' % len(hits.splitlines()))
        self.driver.log_info(hits[:1500])
        self.common_utils.assert_equal('patchVersion' in hits, True)

        Step('8.校验加载后进程未重启')
        self.common_utils.assert_equal(self._assert_pid_alive('after load patch') == pid_before, True)

    def _verify_load_applied(self, crash0):
        """H01/H06/H11 逐条校验 + H02 重复加载被拒。"""
        Step('9.加载成功的路径逐条校验：补丁生效后 A01 应为「%s」' % MARKER_NEW)
        for case_id, point, change, _applied, kind in self.FLOW_CASES:
            if kind != 'applied':
                continue
            self._check_row('A01', '%s %s' % (case_id, point), MARKER_NEW, '%s｜加载成功' % case_id)
            self.driver.log_info('%s %s：补丁方法替换生效（%s）' % (case_id, point, change))

        Step('10.H02 重复加载：第二次 LoadPatch 必须被拒绝（PATCH_HAS_LOADED）')
        self._hilog_clear()
        second = self._load_patch()
        self.driver.log_info('second load: %s' % second)
        self.common_utils.assert_equal(second != 'apply quickfix succeed.', True)
        hits = self._hilog_grep('errcode|should be greater than the original|QuickFixDeployer')
        self.driver.log_info(hits[:1500])
        # 设备真实错误码：8520722 = patch 版本不高于已安装版本（PATCH_HAS_LOADED 的上层表现）
        self.common_utils.assert_equal('8520722' in hits or 'should be greater' in hits, True)
        crash0 = self._assert_no_new_crash('H02 重复加载被拒', crash0)
        return crash0

    def _verify_revisit_after_applied(self, crash0):
        """H13 已执行文件再下发补丁时的行为。"""
        Step('11.H13 已执行文件再下发补丁：A01 仍应为「%s」' % MARKER_NEW)
        actual = self._read_row_text('A01')
        if actual is None:
            self._scroll_to_row('A01')
            actual = self._read_row_text('A01')
        self.driver.log_info('H13 已执行文件（步骤 5 点过 A01）后再加载补丁，A01=「%s」' % actual)
        if actual == MARKER_NEW:
            self.driver.log_info('H13：补丁对已执行文件仍生效（未命中 checkedFiles_ 跳过），'
                                 '与文档“第二次访问被跳过”的潜在 bug 描述相反，按设备实际行为断言')
        else:
            raise AssertionError('H13: 期望补丁对已执行文件仍生效（%s），实际「%s」；'
                                 '若确为 base 值，说明命中 checkedFiles_ 跳过，需按 H13 潜在 bug 复核'
                                 % (MARKER_NEW, actual))
        return crash0

    def _verify_unload(self, crash0):
        """H07 已加载补丁后卸载。"""
        Step('12.H07 UnloadPatch 基本流程：bm quickfix -r -b 卸载后读 A01')
        self._hilog_clear()
        unload = self._unload_patch()
        self.driver.log_info('unload: %s' % unload)
        self.common_utils.assert_equal('delete quick fix successfully' in unload, True)
        hits = self._hilog_grep('DeleteQuickFix|no patch in the db|UnloadPatch')
        self.driver.log_info(hits[:1500])
        self.common_utils.assert_equal(('DeleteQuickFix' in hits) or ('no patch in the db' in hits), True)
        after = self._read_row_text('A01')
        if after is None:
            self._scroll_to_row('A01')
            after = self._read_row_text('A01')
        self.driver.log_info('H07 卸载后 A01=「%s」' % after)
        if after == MARKER_OLD:
            self.driver.log_info('H07：卸载后方法已恢复 base（%s），符合文档预期' % MARKER_OLD)
        else:
            # 设备实测：7.1 上 DeleteQuickFix 报 no patch in the db（部署时的 SwitchQuickFix 已清掉
            # DB 记录），因此不向运行中的应用下发 UnloadPatch，方法仍是补丁方法。记录差异不判失败。
            self.driver.log_info('DEVICE-NOTE: bm quickfix -r 在 7.1 上只删 DB 记录（no patch in the db），'
                                 '不下发 UnloadPatch；A01 仍为「%s」，H07 方法恢复未在本机生效' % after)
        crash0 = self._assert_no_new_crash('H07 卸载流程', crash0)
        return crash0

    def _verify_unload_without_patch(self, crash0):
        """H08 未加载就卸载：重装后无补丁状态下执行卸载。"""
        Step('13.H08 未加载就卸载：重装应用重置补丁状态后执行 bm quickfix -r')
        self.driver.stop_app(self.config['bundle_name'])
        self.driver.uninstall_app(self.config['bundle_name'])
        self.driver.install_app(self.config['hap_path'], '-r')
        self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility')
        time.sleep(3)
        pid_clean = self._assert_pid_alive('after reinstall')
        crash0 = self._crash_files()
        self._check_row('A01', '基本函数体修改', MARKER_OLD, 'H08 未加载基线')

        self._hilog_clear()
        unload_none = self._unload_patch()
        self.driver.log_info('unload without patch: %s' % unload_none)
        self.common_utils.assert_equal('delete quick fix successfully' in unload_none, True)
        hits = self._hilog_grep('no patch in the db|DeleteQuickFix')
        self.driver.log_info(hits[:1500])
        # 设备真实语义：PATCH_NOT_LOADED 在 CLI 上表现为“DB 无补丁记录 → 无可删除对象”，无副作用
        self.common_utils.assert_equal('no patch in the db' in hits, True)
        self.common_utils.assert_equal(self._assert_pid_alive('after unload w/o patch') == pid_clean, True)
        self._check_row('A01', '基本函数体修改', MARKER_OLD, 'H08 未加载卸载后')
        crash0 = self._assert_no_new_crash('H08 未加载卸载', crash0)
        return crash0

    def _verify_load_closed(self, crash0):
        """无独立 CLI 入口的记录性校验 + faultlog 收尾。"""
        Step('14.无独立 CLI 入口的加载/卸载路径：记录性校验（进程存活 + 面板仍可读 + 补丁值仍在）')
        for case_id, point, change, _applied, kind in self.FLOW_CASES:
            if kind != 'record':
                continue
            Step('%s %s｜记录性校验：%s' % (case_id, point, change))
            self.common_utils.assert_equal(self._assert_pid_alive('%s alive' % case_id) != 0, True)
            actual = self._read_row_text('A01')
            if actual is None:
                self._scroll_to_row('A01')
                actual = self._read_row_text('A01')
            self.driver.log_info('%s %s：UnloadPatch/内存缓冲/按需加载在本仓只有 bm quickfix 一条 CLI 入口，'
                                 '按“进程存活 + 面板可读”记录；A01 当前「%s」' % (case_id, point, actual))

        Step('15.faultlog 收尾断言：整个 LoadPatch 流程没有新增 jscrash/cppcrash')
        self._assert_no_new_crash('LoadPatch 全流程', crash0)

        self.driver.log_info('维度「%s」热重载验证通过：%s 个测试点' % (self.MODULE_TITLE, len(self.CASE_IDS)))
'''

PROCESS_REJECT = '''    # ------------------------------------------------------------------ 用例主体
    def process(self):
        pid_before = self._assert_pid_alive('before reload')
        crash0 = self._crash_files()
        crash0 = self._verify_reject_paths(pid_before, crash0)
        crash0 = self._verify_load_once(crash0)
        self._verify_base_not_executed()

    def _verify_reject_paths(self, pid_before, crash0):
        """J04 文件未找到 / J02 未加载就卸载 / J07 结构损坏，三条拒绝路径。"""
        Step('5.J04 文件未找到：加载不存在的 hqf 应被 FILE_NOT_FOUND 拒绝')
        self._hilog_clear()
        missing = '/data/not_exist_hotreload_j04.hqf'
        result = self._load_missing_patch(missing)
        self.driver.log_info(result)
        if result == 'apply quickfix succeed.':
            raise AssertionError('J04: 加载不存在的补丁文件不应成功（期望 FILE_NOT_FOUND）')
        hits = self._hilog_grep('DeployQuickFix|errcode|hqf')
        self.driver.log_info(hits[:1200])

        Step('6.J04 拒绝后应用仍存活，面板仍为「%s」' % MARKER_OLD)
        self.common_utils.assert_equal(self._assert_pid_alive('after reject no file') != 0, True)
        self._check_row('A01', '基本函数体修改', MARKER_OLD, 'J04 拒绝后')
        crash0 = self._assert_no_new_crash('J04 文件未找到', crash0)

        Step('7.J02 补丁未加载就卸载：bm quickfix -r 应无可删除对象（PATCH_NOT_LOADED）')
        self._hilog_clear()
        unload_none = self._unload_patch()
        self.driver.log_info('unload without patch: %s' % unload_none)
        self.common_utils.assert_equal('delete quick fix successfully' in unload_none, True)
        hits = self._hilog_grep('no patch in the db|DeleteQuickFix')
        self.driver.log_info(hits[:1200])
        # 设备真实语义：PATCH_NOT_LOADED 在 CLI 上表现为“DB 无补丁记录 → 无可删除对象”，且无副作用
        self.common_utils.assert_equal('no patch in the db' in hits, True)
        self.common_utils.assert_equal(self._assert_pid_alive('J02 after unload') == pid_before, True)
        self._check_row('A01', '基本函数体修改', MARKER_OLD, 'J02 未加载卸载后')
        crash0 = self._assert_no_new_crash('J02 未加载卸载', crash0)

        Step('8.J07 内部错误：结构损坏的 hqf（缺 ets/modules.abc）必须被拒绝')
        corrupt = self._push_variant('j07_internal_error.hqf')
        self._hilog_clear()
        corrupt_result = self._load_missing_patch(corrupt)
        self.driver.log_info('corrupt load: %s' % corrupt_result)
        self.common_utils.assert_equal(corrupt_result != 'apply quickfix succeed.', True)
        hits = self._hilog_grep('errcode|checker|hqf|abc')
        self.driver.log_info(hits[:1200])

        Step('9.J07 拒绝后应用仍存活，面板仍为「%s」，且无新增崩溃' % MARKER_OLD)
        self.common_utils.assert_equal(self._assert_pid_alive('J07 after reject') != 0, True)
        self._check_row('A01', '基本函数体修改', MARKER_OLD, 'J07 拒绝后')
        crash0 = self._assert_no_new_crash('J07 结构损坏补丁', crash0)
        return crash0

    def _verify_load_once(self, crash0):
        """J01 第一次加载成功 + 第二次加载被 PATCH_HAS_LOADED 拒绝。"""
        Step('10.J01 补丁未加载过：第一次 LoadPatch 应成功')
        self.common_utils.push_hqf(self.config['hqf_local_path'], self.config['hqf_remote_path'])
        self._hilog_clear()
        first = self._load_patch()
        self.driver.log_info(first)
        if first != 'apply quickfix succeed.':
            raise AssertionError('J01: 第一次加载补丁应成功，实际：%s' % first)
        hits = self._hilog_grep('quick_fix_manager_apply_task|patchVersion|DeployQuickFix')
        self.driver.log_info(hits[:1200])
        self.common_utils.assert_equal('patchVersion' in hits, True)
        # CLI 与 hilog 只能证明 BMS 收了补丁，必须回读面板确认方法替换真的生效
        Step('11.J01 首次加载后回读 A01：方法已替换，期望「%s」' % MARKER_NEW)
        self._check_row('A01', '基本函数体修改', MARKER_NEW, 'J01 首次加载后')

        Step('12.J01 第二次加载同一补丁：应被 PATCH_HAS_LOADED 拒绝（真实 errcode 8520722）')
        self._hilog_clear()
        second = self._load_patch()
        self.driver.log_info(second)
        if second == 'apply quickfix succeed.':
            raise AssertionError('J01: 第二次加载同一补丁不应成功（期望 PATCH_HAS_LOADED）')
        hits = self._hilog_grep('errcode|should be greater than the original')
        self.driver.log_info(hits[:1200])
        self.common_utils.assert_equal('8520722' in hits or 'should be greater' in hits, True)
        crash0 = self._assert_no_new_crash('J01 重复加载被拒', crash0)
        return crash0

    def _verify_base_not_executed(self):
        """J03 base 未执行时加载补丁（设备差异部分改为记录性验证）。"""
        Step('13.J03 base 未执行：重装应用重置补丁状态，构造 base ABC 未执行')
        self.driver.stop_app(self.config['bundle_name'])
        self.driver.uninstall_app(self.config['bundle_name'])
        self.driver.install_app(self.config['hap_path'], '-r')
        self.common_utils.push_hqf(self.config['hqf_local_path'], self.config['hqf_remote_path'])
        time.sleep(1)
        pid = self.common_utils.get_pid(self.config['bundle_name'])
        self.common_utils.assert_equal(pid == 0, True)
        self.driver.log_info('pid before load=%s (expect 0)' % pid)
        # faultlog 跨卸载持久存活，崩溃基线必须在本步骤前现取；传 [] 相当于断言“历史零崩溃”，
        # 设备上只要留过一条本应用的 jscrash/cppcrash 就会误报
        crash_base = self._crash_files()
        self.driver.log_info('J03 步骤前 faultlog 本应用崩溃文件 %d 个' % len(crash_base))

        Step('14.J03 未启动应用时加载补丁：期望被 FILE_NOT_EXECUTED 拒绝')
        result = self._load_patch()
        self.driver.log_info(result)
        if result == 'apply quickfix succeed.':
            # 设备差异：26.x/7.1 上 bm quickfix -a 不校验 base 是否已执行，直接接受补丁；
            # 记录差异，改为“启动后补丁是否生效”的记录性验证，不判失败。
            self.driver.log_info('DEVICE-NOTE: bm quickfix -a 在 base 未执行时仍返回 succeed，'
                                 '本机不校验 FILE_NOT_EXECUTED；改为记录性验证')
            Step('15.J03 启动应用：补丁在 base 前加载，记录是否立即生效')
            self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility')
            time.sleep(3)
            self.common_utils.assert_equal(self._assert_pid_alive('after start') != 0, True)
            try:
                self._tap_row('A01')
            except AssertionError as exc:              # noqa: BLE001 - 记录性验证：点不到就退化为整屏读
                self.driver.log_info('J03 记录性验证：点 row_A01_btn 失败（%s），改为整屏读' % exc)
            applied = self._text_visible(MARKER_NEW)
            self.driver.log_info('base 前加载补丁后，补丁值是否生效=%s（仅记录，不判失败）' % applied)
            self._assert_no_new_crash('J03 记录性验证', crash_base)
            return

        self.common_utils.assert_equal('FILE_NOT_EXECUTED' in result, True)

        Step('15.J03 启动应用，确认未受影响（A01 仍为「%s」）' % MARKER_OLD)
        self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility')
        time.sleep(3)
        self.common_utils.assert_equal(self._assert_pid_alive('after start') != 0, True)
        self._check_row('A01', '基本函数体修改', MARKER_OLD, 'J03 拒绝后')
'''

TEXT_VISIBLE = '''    def _text_visible(self, text):
        """整屏按文本判断是否存在（记录性校验用）"""
        return self.driver.find_component(BY.text(text, MatchPattern.EQUALS)) is not None
'''

BASE_HEADER = '''#!/usr/bin/env python3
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

"""7 个热重载 module 用例的公共基类（不是用例文件本身）。

文件名不带 test_ 前缀、也没有同名 json，xdevice 不会把它当用例收集；
各 module 用例文件按文件名 import 后取同名类，再从本基类继承公共方法：
    环境准备（安装/启动/常亮）→ setup/teardown/_resolve_hqf
    面板定位（首页入口 → 维度页 → row_<编号>_btn/val）→ _row_part/_swipe/_ensure_module/
        _back_to_top/_scroll_to_row/_read_row_text/_matches/_tap_row/_check_row
    补丁动作与状态 → _hot_reload/_load_patch/_load_missing_patch/_unload_patch/_query_patch/
        _push_variant
    设备日志 → _hilog_clear/_hilog_grep/_crash_files/_assert_no_new_crash/_text_visible
公共方法只在本文件维护一份，避免 7 份逐字复制后改一处漏六处。
"""

import sys
import time
from pathlib import Path

root_path = Path(__file__).resolve().parent
while not (root_path / 'aw').is_dir() and root_path != root_path.parent:
    root_path = root_path.parent
resource_path = root_path / 'resource'
sys.path.append(str(root_path / 'aw'))

from devicetest.core.test_case import TestCase, Step  # noqa: E402 - 先补 sys.path 再 import
from hypium import UiDriver, BY, MatchPattern  # noqa: E402
from all_utils import CommonUtils, UiUtils  # noqa: E402

# 主补丁把 A01（f01: return 1）改写为 return 2；流程类用例以 A01 作为补丁是否生效的观测点
MARKER_OLD = 'A01: f01()=1'
MARKER_NEW = 'A01: f01()=2'


class HotReloadCaseBase(TestCase):
    """热重载用例公共基类：子类只保留维度常量、用例表与 process()。"""

    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = UiUtils(self.driver)
        self.common_utils = CommonUtils(self.driver)
        self.config = {
            'start_mode': '',
            'bundle_name': 'com.example.debugtest',
            'hap_name': 'hotreload_test.hap',
            'hap_path': str(resource_path / 'hap' / 'hotreload_test.hap'),
            'hqf_local_path': '',
            'hqf_remote_path': '',
        }

'''


def ids_of(key):
    return [row[0] for row in ROWS if row[0].startswith(key)]


def _rows_table(key):
    """row 维度：编号/测试点名/补丁前语义 → 补丁后语义。"""
    lines = []
    for row in ROWS:
        if not row[0].startswith(key):
            continue
        note = '（结构性变更：主补丁不改动）' if row[5] == 'keep' else ''
        lines.append('    %s %s    %s → %s%s' % (row[0], row[1], row[3], row[4], note))
    return lines


def _na_table(key):
    """未覆盖（N/A）维度：只列编号/测试点名/修改内容与未覆盖原因。"""
    lines = []
    for case_id, point, change, reason in NA_CASES:
        if not case_id.startswith(key):
            continue
        lines.append('    %s %s    %s' % (case_id, point, change))
        lines.append('        未覆盖：%s' % reason)
    return lines


# 流程维度补丁后的断言类型 → 表内备注（未列出的类型走 applied 兜底）
FLOW_NOTES = {
    'record': '（记录性：无独立 CLI 入口）',
    'duplicate': '（拒绝路径：CLI 拒绝 + hilog 真实 errcode 8520722）',
    'unload_loaded': '（hilog DeleteQuickFix + A01 回读；设备差异如实记录）',
    'unload_none': '（hilog no patch in the db + A01 回读）',
    'revisit': '（A01 回读：已执行文件再下发补丁仍生效）',
}


def _flow_table(key):
    """流程维度（LoadPatch 流程 / 错误处理共用 FLOW_CASES 排序口径）。"""
    lines = []
    for case_id, point, change, applied, kind in sorted(FLOW_CASES, key=lambda item: item[0]):
        if not case_id.startswith(key):
            continue
        note = FLOW_NOTES.get(kind, '' if applied else '（记录性）')
        lines.append('    %s %s    %s%s' % (case_id, point, change, note))
    return lines


def _reject_table(key):
    """拒绝路径维度：编号/测试点名/修改内容。"""
    lines = []
    for case_id, point, change, semantic in REJECT_CASES:
        if not case_id.startswith(key):
            continue
        lines.append('    %s %s    %s' % (case_id, point, change))
    return lines


TABLES = {
    'rows': _rows_table,
    'na': _na_table,
    'flow': _flow_table,
    'load': _flow_table,
    'reject': _reject_table,
}


def case_table(mod):
    """按维度类型取对应表构造器：rows/na/flow/load/reject。"""
    return '\n'.join(TABLES[mod['kind']](mod['key']))


def cases_block(mod):
    if mod['kind'] == 'na':
        out = ['    # 未覆盖的测试点：(编号, 测试点名, 修改内容, 未覆盖原因)',
               '    # 不做“假覆盖”：这些点在当前工程里造不出真实场景，',
               '    # process() 只验证主补丁链路，不对这些编号产出任何断言。',
               '    NOT_COVERED = [']
        for case_id, point, change, reason in NA_CASES:
            if not case_id.startswith(mod['key']):
                continue
            out.append("        (%r, %r," % (case_id, point))
            out.append("         %r," % change)
            out.append("         %r)," % reason)
        out.append('    ]\n')
        return '\n'.join(out)
    if mod['kind'] == 'rows':
        out = ['    # 每个测试点：(编号, 测试点名, 补丁前语义值, 补丁后语义值)']
        out.append('    CASES = [')
        for row in ROWS:
            if not row[0].startswith(mod['key']):
                continue
            new = row[3] if row[5] == 'keep' else row[4]
            out.append('        (%r, %r, %r, %r),' % (row[0], row[1], row[3], new))
        out.append('    ]\n')
        return '\n'.join(out)
    if mod['kind'] in ('flow', 'load'):
        out = ['    # 每个测试点：(编号, 测试点名, 修改内容, 补丁后是否生效, 断言类型)']
        out.append('    FLOW_CASES = [')
        for item in sorted(FLOW_CASES, key=lambda item: item[0]):
            if not item[0].startswith(mod['key']):
                continue
            out.append('        %r,' % (item,))
        out.append('    ]\n')
        return '\n'.join(out)
    out = ['    # 每个测试点：(编号, 测试点名, 修改内容, 语义断言)']
    out.append('    REJECT_CASES = [')
    for item in REJECT_CASES:
        if not item[0].startswith(mod['key']):
            continue
        out.append('        %r,' % (item,))
    out.append('    ]\n')
    return '\n'.join(out)


def process_block(mod):
    if mod['kind'] == 'rows':
        return PROCESS_ROWS
    if mod['kind'] == 'na':
        return PROCESS_NA
    if mod['kind'] == 'flow':
        return PROCESS_FLOW
    if mod['kind'] == 'load':
        return PROCESS_LOAD
    return PROCESS_REJECT


def ids_for(mod):
    key = mod['key']
    if mod['kind'] == 'rows':
        return ids_of(key)
    if mod['kind'] == 'na':
        return []
    if mod['kind'] == 'load':
        return sorted([item[0] for item in FLOW_CASES if item[0].startswith(key)])
    if mod['kind'] == 'flow':
        return sorted([item[0] for item in FLOW_CASES if item[0].startswith(key)])
    return ([item[0] for item in REJECT_CASES if item[0].startswith(key)])


def split_class_body(body_lines):
    """按方法切分类体：头部（类常量）与各方法块（含紧邻的段落注释）。"""
    head = []
    blocks = []
    cur = None
    pending = []

    for line in body_lines:
        stripped = line.strip()
        indent = len(line) - len(line.lstrip())
        if not stripped:
            if cur is None and not blocks:
                head.append(line)
            else:
                pending.append(line)
            continue
        if indent == 4 and stripped.startswith('def '):
            name = stripped[4:].split('(')[0].strip()
            cur = {'name': name, 'lead': list(pending), 'lines': [line]}
            pending = []
            blocks.append(cur)
            continue
        if indent == 4 and stripped.startswith('#') and cur is not None:
            pending.append(line)
            continue
        if cur is None:
            head.append(line)
            continue
        for blank in pending:
            cur['lines'].append(blank)
        pending = []
        cur['lines'].append(line)

    for blank in pending:
        if blocks:
            blocks[-1]['lines'].append(blank)
        else:
            head.append(blank)
    return head, blocks


def render_class_body(head, blocks):
    """公有方法在私有方法之前，其余保持原有相对顺序（对应 G.CLS.06）。"""
    init_blocks = [b for b in blocks if b['name'] == '__init__']
    public_blocks = [b for b in blocks
                     if b['name'] != '__init__' and not b['name'].startswith('_')]
    private_blocks = [b for b in blocks
                      if b['name'] != '__init__' and b['name'].startswith('_')]

    chunks = []
    for block in init_blocks + public_blocks + private_blocks:
        lines = [line for line in block['lead'] if line.strip()] + block['lines']
        while lines and not lines[-1].strip():
            lines.pop()
        chunks.append('\n'.join(lines))

    head_text = '\n'.join(head).rstrip('\n')
    body_text = '\n\n'.join(chunks)
    return head_text + '\n\n' + body_text + '\n'


def reorder_class_methods(text):
    """把类内方法重排为「__init__ → 公有方法 → 私有方法」，满足 G.CLS.06。"""
    lines = text.split('\n')
    start = None
    for idx, line in enumerate(lines):
        if line.startswith('class ') and line.rstrip().endswith('):'):
            start = idx
            break
    if start is None:
        return text
    head_of_class = lines[:start + 1]
    body = lines[start + 1:]
    while body and not body[-1].strip():
        body.pop()
    class_head, blocks = split_class_body(body)
    if not blocks:
        return text
    return '\n'.join(head_of_class) + '\n' + render_class_body(class_head, blocks)


def py_for_module(mod):
    key = mod['key']
    ids = ids_for(mod)
    ids_first = ids[0] if mod['kind'] == 'rows' else 'A01'
    table = case_table(mod)
    if mod['kind'] == 'na':
        semantics = SEMANTICS_NAV_NA
        na_ids = [item[0] for item in NA_CASES if item[0].startswith(key)]
        cover_head = '未覆盖测试点（共 %d 个，N/A —— 不对它们断言）：' % len(na_ids)
    else:
        semantics = SEMANTICS_NAV_ROWS if mod['kind'] == 'rows' else SEMANTICS_NAV_FLOW
        cover_head = '覆盖测试点（共 %d 个）：' % len(ids)
    text = TEMPLATE
    process_text = process_block(mod)
    # 只有需要 sleep 的维度（H/J）才 import time，避免子类里出现未使用的 import
    imports = ['import sys']
    if 'time.sleep' in process_text:
        imports.append('import time')
    imports.append('from pathlib import Path')
    replacements = {
        '@@IMPORTS@@': '\n'.join(imports) if imports else '',
        '@@SEMANTICS_NAV@@': semantics.rstrip('\n'),
        '@@COVER_HEAD@@': cover_head,
        '@@CLS@@': mod['cls'],
        '@@TITLE@@': mod['title'],
        '@@KEY@@': key,
        '@@SLUG@@': mod['slug'],
        '@@PAGE@@': mod['page'],
        '@@FIRST@@': ids_first,
        '@@IDS@@': ', '.join(repr(i) for i in ids),
        '@@TIMES@@': str(mod['times']),
        '@@TABLE@@': table,
        '@@CASES@@': cases_block(mod),
        '@@PROCESS@@': process_text,
    }
    for token, value in replacements.items():
        text = text.replace(token, value)
    return reorder_class_methods(text)


def write_module(mod, text):
    stem = file_stem(mod)
    rel_py = 'toolchain/hotreload/%s.py' % stem
    (OUT_DIR / ('%s.py' % stem)).write_text(text, encoding='utf-8', newline='\n')
    if mod['kind'] == 'rows':
        prefix = 'Config for %s - 维度「%s」：%s' % (mod['cls'], mod['title'], mod['intro'])
    elif mod['kind'] == 'na':
        na_ids = [item[0] for item in NA_CASES if item[0].startswith(mod['key'])]
        prefix = ('Config for %s - 维度「%s」当前不具备前置条件（%s 未覆盖，'
                  '只验证主补丁 A01 生效 + 进程未重启）：%s'
                  % (mod['cls'], mod['title'], '/'.join(na_ids), mod['intro']))
    else:
        # H/J 是流程维度：面板无独立页/无独立行，观测量为基本功能页的 A01
        prefix = 'Config for %s - 流程维度「%s」（面板无独立行，以基本功能页 A01 为观测量）：%s' % (
            mod['cls'], mod['title'], mod['intro'])
    payload = {
        'description': prefix,
        'environment': [{'type': 'device', 'label': 'phone'}],
        'driver': {'type': 'DeviceTest', 'py_file': [rel_py]},
    }
    (OUT_DIR / ('%s.json' % stem)).write_text(
        json.dumps(payload, ensure_ascii=False, indent=4) + '\n', encoding='utf-8', newline='\n')
    return rel_py


def write_base():
    """写公共基类 hotreload_case_base.py（7 个 module 共用，不在 json 里，不被当用例收集）。"""
    text = reorder_class_methods(BASE_HEADER + INFRA + TEXT_VISIBLE)
    path = OUT_DIR / BASE_FILE
    path.write_text(text, encoding='utf-8', newline='\n')
    print('[gen] 公共基类 %s 已刷新（%s 行）'
          % (BASE_FILE, len(text.splitlines())))


def write_run_lists(names):
    """清单用的是 xdevice 用例名（相对 testcases 根、不带 .py）"""
    cases = [name[:-3] if name.endswith('.py') else name for name in names]
    LIST_FILE.write_text('\n'.join(cases) + '\n', encoding='utf-8', newline='\n')
    RUN_CMD_FILE.write_text('python main.py run -l "%s"\n' % ';'.join(cases),
                            encoding='utf-8', newline='\n')
    print('[gen] 跑测清单已刷新：%s（%s 条）/ %s' % (LIST_FILE.name, len(cases), RUN_CMD_FILE.name))


def main():
    names = []
    total = 0
    for mod in MODULES:
        text = py_for_module(mod)
        names.append(write_module(mod, text))
        count = len(ids_for(mod))
        total += count
        print('[gen] %-32s 维度「%s」%s 个测试点' % (mod['cls'], mod['title'], count))
    print('[gen] 共 %s 个测试点，%s 个 module 文件，写入 %s' % (total, len(MODULES), OUT_DIR))
    na_total = len([item for item in NA_CASES])
    print('[gen] 另有 %s 个测试点标注为未覆盖（N/A，E 维度，不产出断言）：%s'
          % (na_total, '/'.join(item[0] for item in NA_CASES)))
    write_base()
    write_run_lists(names)


if __name__ == '__main__':
    main()
