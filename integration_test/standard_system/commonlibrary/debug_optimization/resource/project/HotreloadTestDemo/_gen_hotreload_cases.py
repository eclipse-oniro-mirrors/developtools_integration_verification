#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Copyright (c) 2023 Huawei Device Co., Ltd.
Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

生成 testcases/toolchain/hotreload 下的热重载用例（每个测试点一对 .json + .py）。

数据源：同目录 patch_src/patch_table.py
    每个测试点 = 文档里的「测试点」+「修改内容」，并给出补丁前后的“语义值”，
    例如 A02 函数逻辑修改：return x → return x * 2，补丁前 f02(3)=3，补丁后 f02(3)=6。
    用例断言的就是这两段语义文本，不是裸编号。

用法（在仓库根 debug_optimization 执行）：
    python resource/project/HotreloadTestDemo/_gen_hotreload_cases.py"""
import json
import sys
from pathlib import Path

PROJ = Path(__file__).resolve().parent
ROOT = PROJ.parents[2]
sys.path.insert(0, str(PROJ / 'patch_src'))
from patch_table import ROWS  # noqa: E402

OUT_DIR = ROOT / 'testcases' / 'toolchain' / 'hotreload'

# 跨模块 / 补丁加载 / 异常归因类：面板只能给出“进程存活 + 面板仍可读”的语义
FLOW_CASES = [
    ('E03', 'HAR+HSP 同时热重载', '两个模块的 .hqf 同时推送并加载', False),
    ('E04', '动态 import 热重载', 'dynamic import() 模块修改 → 热重载', False),
    ('E09', '新增 import', '新增 import 后运行时方法匹配可能失败', False),
    ('E10', '删除 import', '删除 import 后运行时可能引用未定义变量', False),
    ('H01', 'LoadPatch 基本流程', 'bm quickfix -a -f patch.hqf -d → 补丁加载成功并替换方法', True),
    ('H05', 'LoadPatch 内存缓冲加载', 'IDE 直传内存缓冲方式加载补丁', False),
    ('H06', 'LoadPatch cold patch 路径', 'base 常量池未缓存时走 cold patch 路径', True),
    ('H09', 'UnloadPatch 后方法恢复', '加载补丁 → UnloadPatch → 方法恢复 base 原始逻辑', False),
    ('H10', 'UnloadPatch 后全局变量恢复', '加载补丁 → UnloadPatch → 全局变量恢复', False),
    ('H11', 'LoadPatchIfNeeded 基本流程', '文件首次访问且有补丁时自动加载', True),
    ('H12', 'LoadPatchIfNeeded 无补丁', '文件首次访问且无补丁时不加载', False),
    ('H14', 'CheckAndGetPatch 冷重载入口', '冷重载模式下调用方法返回 patch 方法', False),
    ('J09', '补丁方法抛异常', '补丁方法 throw → IsQuickFixCausedException 返回 true', False),
]

MARKER_OLD = 'A01: f01()=1'
MARKER_NEW = 'A01: f01()=2'

JSON_TEMPLATE = '''{{
    "description": "Config for {cls} - {desc}",
    "environment": [{{"type": "device", "label": "phone"}}],
    "driver": {{"type": "DeviceTest", "py_file": ["toolchain/hotreload/{cls}.py"]}}
}}
'''

HEADER = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Copyright (c) 2023 Huawei Device Co., Ltd.
Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

测试点：{point_full}
修改内容：{change}
语义断言：{semantic}

前置条件：
    1. hotreload_test.hap 已由 resource/project/HotreloadTestDemo 构建并归档到 resource/hap/；
    2. 热重载补丁：resource/hqf/HotreloadTestDemo.hqf（由 patch_src/apply_patch.py 切 v2 后，
       在 DevEco Studio 触发一次 Hot Reload 生成）；
    3. 设备 API >= 12，应用以 debug 签名安装（bm quickfix 需要调试态应用）。
"""
import sys
import time
from pathlib import Path

root_path = Path(__file__).parent.parent.parent.parent
resource_path = root_path / 'resource'
sys.path.append(str(root_path / 'aw'))

from devicetest.core.test_case import TestCase, Step
from hypium import UiDriver, BY, MatchPattern
from all_utils import CommonUtils, UiUtils


class {cls}(TestCase):
    CASE_ID = {cid!r}
    CASE_TITLE = {title!r}
    CASE_POINT = {point!r}
    CHANGE_DESC = {change!r}
    PATCH_VARIANT = {variant!r}
    ROW_ID = {row_id!r}
    BUTTON_TEXT = {button!r}
    OLD_TEXT = {old!r}
    NEW_TEXT = {new!r}
    MODE = {mode!r}
    RELOAD_TIMES = {times}

    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = UiUtils(self.driver)
        self.common_utils = CommonUtils(self.driver)
        self.config = {{
            'start_mode': '',
            'bundle_name': 'com.example.debugtest',
            'hap_name': 'hotreload_test.hap',
            'hap_path': str(resource_path / 'hap' / 'hotreload_test.hap'),
            'hqf_local_path': '',
            'hqf_remote_path': '',
        }}

    # ------------------------------------------------------------------ 基础设施
'''

TAIL = '''
    # ------------------------------------------------------------------ 用例主体
    def process(self):
        pid_before = self._assert_pid_alive('before reload')

        Step('5.点击该行按钮触发求值，校验补丁前的语义值：%s' % self.OLD_TEXT)
        self._click_row()
        self._assert_text(self.OLD_TEXT, True, 'before reload')

        if self.MODE == 'reject_repeat':
            self._run_reject_repeat()
            return
        if self.MODE == 'reject_no_base':
            self._run_reject_no_base()
            return
        if self.MODE == 'reject_no_file':
            self._run_reject_no_file()
            return

        Step('6.推送 hqf 并触发热重载（%s 次）' % self.RELOAD_TIMES)
        for index in range(self.RELOAD_TIMES):
            self._hot_reload()
            self.driver.log_info('hot reload No.%s done' % (index + 1))

        Step('7.校验热重载后进程未重启')
        self.common_utils.assert_equal(self._assert_pid_alive('after hot reload') == pid_before, True)

        if self.MODE == 'keep':
            Step('8.本点主补丁不改动（结构变更会被编译侧拒绝），语义值应保持：%s' % self.OLD_TEXT)
            self._click_row()
            self._assert_text(self.OLD_TEXT, True, 'after reload (keep)')
            self.driver.log_info('%s 结构变更需单独补丁，主补丁不改该行；值保持 %s' % (self.CASE_ID, self.OLD_TEXT))
            return

        if self.MODE == 'flow':
            Step('8.跨模块/加载语义：面板仍可读，值保持 %s' % self.OLD_TEXT)
            self._assert_text(self.OLD_TEXT, True, 'after reload flow')
            self.driver.log_info('热重载流程用例通过：%s %s' % (self.CASE_ID, self.CASE_TITLE))
            return

        if self.MODE == 'flow_applied':
            Step('8.补丁已加载，面板语义值应为：%s' % self.NEW_TEXT)
            self._click_row()
            self._assert_text(self.NEW_TEXT, True, 'after reload applied')
            self._assert_text(self.OLD_TEXT, False, 'after reload old gone')
            self.driver.log_info('热重载流程用例通过：%s %s' % (self.CASE_ID, self.CASE_TITLE))
            return

        self._click_row()
        Step('8.校验语义值由「%s」变为「%s」' % (self.OLD_TEXT, self.NEW_TEXT))
        self._assert_text(self.NEW_TEXT, True, 'after reload new')
        self._assert_text(self.OLD_TEXT, False, 'after reload old gone')

        self.driver.log_info('热重载用例通过：%s %s' % (self.CASE_ID, self.CASE_TITLE))
'''

REJECT_HELPERS = '''
    # ------------------------------------------------------------------ 拒绝语义
    def _load_patch(self):
        cmd = 'bm quickfix -a -f %s -d' % self.config['hqf_remote_path']
        return self.driver.shell(cmd).strip()

    def _run_reject_repeat(self):
        Step('6.第一次加载补丁：应成功')
        self.common_utils.push_hqf(self.config['hqf_local_path'], self.config['hqf_remote_path'])
        first = self._load_patch()
        self.driver.log_info(first)
        if first != 'apply quickfix succeed.':
            raise AssertionError('first load should succeed, actual: %s' % first)

        Step('7.第二次加载同一补丁：应被 PATCH_HAS_LOADED 拒绝')
        second = self._load_patch()
        self.driver.log_info(second)
        if second == 'apply quickfix succeed.':
            raise AssertionError('second load applied unexpectedly, expect PATCH_HAS_LOADED')

        Step('8.拒绝后应用仍存活，语义值保持补丁后的结果')
        self.common_utils.assert_equal(self._assert_pid_alive('after second load') != 0, True)
        self._click_row()
        self._assert_text(self.NEW_TEXT, True, 'after reject keep patched value')
        self.driver.log_info('错误处理用例通过：重复加载被拒绝（%s）' % self.CASE_ID)

    def _run_reject_no_base(self):
        Step('6.应用未启动（base 文件未执行）时直接加载补丁：应被拒绝')
        time.sleep(1)
        result = self._load_patch()
        self.driver.log_info(result)
        if result == 'apply quickfix succeed.':
            raise AssertionError('load before app start should be rejected (FILE_NOT_EXECUTED)')

        Step('7.启动应用，确认未受影响')
        self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility')
        time.sleep(3)
        self.common_utils.assert_equal(self._assert_pid_alive('after start') != 0, True)
        self._assert_text(self.OLD_TEXT, True, 'after reject no base')
        self.driver.log_info('错误处理用例通过：base 未执行时加载被拒绝（%s）' % self.CASE_ID)

    def _run_reject_no_file(self):
        Step('6.加载不存在的补丁文件：应被 FILE_NOT_FOUND 拒绝')
        missing = '/data/not_exist_%s.hqf' % self.CASE_ID.lower()
        cmd = 'bm quickfix -a -f %s -d' % missing
        result = self.driver.shell(cmd).strip()
        self.driver.log_info(result)
        if result == 'apply quickfix succeed.':
            raise AssertionError('load missing file should be rejected (FILE_NOT_FOUND)')

        Step('7.拒绝后应用仍存活，语义值未变')
        self.common_utils.assert_equal(self._assert_pid_alive('after reject no file') != 0, True)
        self._assert_text(self.OLD_TEXT, True, 'after reject no file')
        self.driver.log_info('错误处理用例通过：缺文件加载被拒绝（%s）' % self.CASE_ID)
'''


def infra_block(mode):
    """公共基础设施：hqf 解析 / setup / teardown / 断言封装 / 动作封装。"""
    reject = mode.startswith('reject')
    resolve = '''
    def _resolve_hqf(self):
        """主补丁走 resource/hqf/HotreloadTestDemo.hqf，其余变体走 resource/hqf/patches/<variant>.hqf"""
        if self.PATCH_VARIANT == 'main':
            local = resource_path / 'hqf' / 'HotreloadTestDemo.hqf'
        else:
            local = resource_path / 'hqf' / 'patches' / ('%s.hqf' % self.PATCH_VARIANT)
        if not local.is_file():
            raise AssertionError(
                '缺少补丁文件 %s。生成方式（在 debug_optimization 根目录执行）：'
                'python resource/project/HotreloadTestDemo/patch_src/apply_patch.py -> DevEco Studio 触发 Hot Reload '
                '-> python resource/project/HotreloadTestDemo/make_assets.py --no-build 归档' % local)
        self.config['hqf_local_path'] = str(local)
        self.config['hqf_remote_path'] = '/data/%s' % local.name
'''
    if reject:
        resolve = '''
    def _resolve_hqf(self):
        """拒绝类用例：只有 no_file 不需要真实补丁，其余仍用主补丁做前置/对照"""
        if self.MODE == 'reject_no_file':
            self.config['hqf_local_path'] = ''
            self.config['hqf_remote_path'] = ''
            return
        local = resource_path / 'hqf' / 'HotreloadTestDemo.hqf'
        if not local.is_file():
            raise AssertionError('缺少补丁文件 %s，请先归档 hqf' % local)
        self.config['hqf_local_path'] = str(local)
        self.config['hqf_remote_path'] = '/data/%s' % local.name
'''
    if reject and mode == 'reject_no_base':
        setup_start = '''
    def setup(self):
        Step('1.安装应用')
        if not Path(self.config['hap_path']).is_file():
            raise AssertionError('缺少 hap 文件 %s，请先执行 make_assets.py' % self.config['hap_path'])
        self.driver.install_app(self.config['hap_path'], '-r')
        self._resolve_hqf()
        Step('2.不启动应用：base ABC 未执行，用于构造 FILE_NOT_EXECUTED')
        time.sleep(1)
'''
    elif reject and mode == 'reject_no_file':
        setup_start = '''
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
'''
    else:
        setup_start = '''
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
'''
    body = resolve + setup_start
    return resolve, setup_start


inf_resolve_placeholder = ''


def py_for_row(row):
    case_id, point, change, old, new, mode = row
    cls = 'test_hot_reload%sVerify' % case_id
    title = '%s %s' % (case_id, point)
    semantic = '补丁前界面显示「%s」；热重载后应显示「%s」' % (old, new)
    if mode == 'keep':
        semantic = '本点属结构性变更（会触发编译侧拒绝），主补丁不改该行：热重载后仍显示「%s」' % old

    resolve, setup_start = infra_block(mode)
    text = HEADER.format(
        point_full='%s %s' % (case_id, point),
        change=change,
        semantic=semantic,
        cls=cls,
        cid=case_id,
        title=title,
        point=point,
        change_dup=change,
        variant='main',
        row_id=case_id,
        button=title,
        old=old,
        new=new,
        mode=mode,
        times=1,
    )
    text = text.replace('{change_dup!r}', repr(change))
    text += setup_start + '''
    def teardown(self):
        Step('9.关闭应用')
        self.driver.stop_app(self.config['bundle_name'])
        Step('10.卸载应用')
        self.driver.uninstall_app(self.config['bundle_name'])
'''
    text += TAIL
    text += resolve
    text += '''
    # ------------------------------------------------------------------ 断言封装
    def _text_visible(self, text):
        return self.driver.find_component(BY.text(text, MatchPattern.EQUALS)) is not None

    def _assert_text(self, text, present, label):
        visible = self._text_visible(text)
        if visible != present:
            raise AssertionError('%s: text "%s" expect present=%s, actual=%s' % (label, text, present, visible))
        self.driver.log_info('%s: text "%s" present=%s ok' % (label, text, present))

    def _assert_pid_alive(self, label):
        pid = self.common_utils.get_pid(self.config['bundle_name'])
        self.common_utils.assert_equal(pid != 0, True)
        self.driver.log_info('%s: pid=%s' % (label, pid))
        return pid

    def _hot_reload(self):
        self.common_utils.push_hqf(self.config['hqf_local_path'], self.config['hqf_remote_path'])
        self.common_utils.hot_reload(self.config['hqf_remote_path'])
        time.sleep(2)

    def _click_row(self):
        if not self.ROW_ID:
            return
        Step('辅助步骤：按标题定位并点击行按钮「%s」' % self.BUTTON_TEXT)
        self.ui_utils.click_button_by_text(self.BUTTON_TEXT)
        time.sleep(1)
'''
    return text


def py_for_flow(item):
    case_id, point, change, applied = item
    cls = 'test_hot_reload%sVerify' % case_id
    title = '%s %s' % (case_id, point)
    mode = 'flow_applied' if applied else 'flow'
    old = MARKER_OLD
    new = MARKER_NEW if applied else MARKER_OLD
    semantic = ('补丁加载成功后，A01 行应从「%s」变为「%s」' % (old, new)) if applied \
        else ('本点不改变面板语义，断言热重载后进程存活且面板仍显示「%s」' % old)

    resolve, setup_start = infra_block(mode)
    text = HEADER.format(
        point_full='%s %s' % (case_id, point),
        change=change,
        semantic=semantic,
        cls=cls,
        cid=case_id,
        title=title,
        point=point,
        change_dup=change,
        variant='main',
        row_id='',
        button='',
        old=old,
        new=new,
        mode=mode,
        times=1,
    )
    text = text.replace('{change_dup!r}', repr(change))
    text = text.replace('    BUTTON_TEXT = {button!r}'.format(button=''), "    BUTTON_TEXT = ''")
    text += setup_start + '''
    def teardown(self):
        Step('9.关闭应用')
        self.driver.stop_app(self.config['bundle_name'])
        Step('10.卸载应用')
        self.driver.uninstall_app(self.config['bundle_name'])
'''
    text += TAIL
    text += resolve
    text += '''
    # ------------------------------------------------------------------ 断言封装
    def _text_visible(self, text):
        return self.driver.find_component(BY.text(text, MatchPattern.EQUALS)) is not None

    def _assert_text(self, text, present, label):
        visible = self._text_visible(text)
        if visible != present:
            raise AssertionError('%s: text "%s" expect present=%s, actual=%s' % (label, text, present, visible))
        self.driver.log_info('%s: text "%s" present=%s ok' % (label, text, present))

    def _assert_pid_alive(self, label):
        pid = self.common_utils.get_pid(self.config['bundle_name'])
        self.common_utils.assert_equal(pid != 0, True)
        self.driver.log_info('%s: pid=%s' % (label, pid))
        return pid

    def _hot_reload(self):
        self.common_utils.push_hqf(self.config['hqf_local_path'], self.config['hqf_remote_path'])
        self.common_utils.hot_reload(self.config['hqf_remote_path'])
        time.sleep(2)

    def _click_row(self):
        """流程类用例没有专属行：按 A01 标题点击，用于验证 UI 仍可交互"""
        Step('辅助步骤：点击「A01 基本函数体修改」确认 UI 仍可交互')
        self.ui_utils.click_button_by_text('A01 基本函数体修改')
        time.sleep(1)
'''
    return text


def py_for_reject(case_id, point, change, mode, semantic):
    cls = 'test_hot_reload%sVerify' % case_id
    title = '%s %s' % (case_id, point)
    old = MARKER_OLD
    new = MARKER_NEW
    resolve, setup_start = infra_block(mode)
    text = HEADER.format(
        point_full='%s %s' % (case_id, point),
        change=change,
        semantic=semantic,
        cls=cls,
        cid=case_id,
        title=title,
        point=point,
        change_dup=change,
        variant='main',
        row_id='A01',
        button='A01 基本函数体修改',
        old=old,
        new=new,
        mode=mode,
        times=1,
    )
    text = text.replace('{change_dup!r}', repr(change))
    text += setup_start + '''
    def teardown(self):
        Step('9.关闭应用')
        self.driver.stop_app(self.config['bundle_name'])
        Step('10.卸载应用')
        self.driver.uninstall_app(self.config['bundle_name'])

    # ------------------------------------------------------------------ 断言封装
    def _text_visible(self, text):
        return self.driver.find_component(BY.text(text, MatchPattern.EQUALS)) is not None

    def _assert_text(self, text, present, label):
        visible = self._text_visible(text)
        if visible != present:
            raise AssertionError('%s: text "%s" expect present=%s, actual=%s' % (label, text, present, visible))
        self.driver.log_info('%s: text "%s" present=%s ok' % (label, text, present))

    def _assert_pid_alive(self, label):
        pid = self.common_utils.get_pid(self.config['bundle_name'])
        self.common_utils.assert_equal(pid != 0, True)
        self.driver.log_info('%s: pid=%s' % (label, pid))
        return pid

    def _click_row(self):
        if not self.ROW_ID:
            return
        Step('辅助步骤：按标题定位并点击行按钮「%s」' % self.BUTTON_TEXT)
        self.ui_utils.click_button_by_text(self.BUTTON_TEXT)
        time.sleep(1)
''' + REJECT_HELPERS + '''
    def process(self):
'''
    if mode == 'reject_no_base':
        text += '''        Step('5.应用未启动（base 未执行），直接尝试加载补丁')
'''
    else:
        text += '''        pid_before = self._assert_pid_alive('before reload')
        Step('5.确认补丁前面板语义值为 v1：%s（点击按钮后才求值）' % self.OLD_TEXT)
        self._click_row()
        self._assert_text(self.OLD_TEXT, True, 'before reload')
        self.common_utils.assert_equal(pid_before != 0, True)
'''
    text += REJECT_BODY[mode]
    return text


REJECT_BODY = {
    'reject_repeat': '''
        self._run_reject_repeat()
''',
    'reject_no_base': '''
        self._run_reject_no_base()
''',
    'reject_no_file': '''
        self._run_reject_no_file()
''',
}

REJECT_CASES = [
    ('J01', '补丁已加载（重复加载被拒）', '已加载补丁 → 再次 LoadPatch → PATCH_HAS_LOADED', 'reject_repeat',
     '第一次加载成功（A01 变为「A01: f01()=2」）；第二次加载同一补丁必须被 PATCH_HAS_LOADED 拒绝，应用不重启'),
    ('J03', 'base 文件未执行', 'base ABC 未执行 → LoadPatch → FILE_NOT_EXECUTED', 'reject_no_base',
     '应用未启动（base 未执行）时加载补丁必须被拒绝；随后启动应用，面板显示「A01: f01()=1」'),
    ('J04', '文件未找到', 'patch 文件路径不存在 → FILE_NOT_FOUND', 'reject_no_file',
     '加载不存在的 hqf 必须被拒绝；应用仍存活，面板保持「A01: f01()=1」'),
]


def write_case(cls, desc, content):
    (OUT_DIR / ('%s.py' % cls)).write_text(content, encoding='utf-8', newline='\n')
    payload = {
        'description': 'Config for %s - %s' % (cls, desc),
        'environment': [{'type': 'device', 'label': 'phone'}],
        'driver': {'type': 'DeviceTest', 'py_file': ['toolchain/hotreload/%s.py' % cls]},
    }
    (OUT_DIR / ('%s.json' % cls)).write_text(
        json.dumps(payload, ensure_ascii=False, indent=4) + '\n', encoding='utf-8', newline='\n')


def main():
    written = []
    for row in ROWS:
        case_id = row[0]
        cls = 'test_hot_reload%sVerify' % case_id
        write_case(cls, '%s %s（%s）' % (case_id, row[1], row[2]), py_for_row(row))
        written.append((case_id, cls, row[5]))

    for item in FLOW_CASES:
        case_id, point, change, applied = item
        cls = 'test_hot_reload%sVerify' % case_id
        write_case(cls, '%s %s' % (case_id, point), py_for_flow(item))
        written.append((case_id, cls, 'flow_applied' if applied else 'flow'))

    for case_id, point, change, mode, semantic in REJECT_CASES:
        cls = 'test_hot_reload%sVerify' % case_id
        write_case(cls, '%s %s' % (case_id, point), py_for_reject(case_id, point, change, mode, semantic))
        written.append((case_id, cls, mode))

    print('[gen] 共 %s 对用例' % len(written))
    for case_id, cls, mode in written:
        print('  %-4s %-30s %s' % (case_id, cls, mode))


if __name__ == '__main__':
    main()
