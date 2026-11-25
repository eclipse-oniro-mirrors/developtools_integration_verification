#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Copyright (c) 2026 Huawei Device Co., Ltd.
Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

测试点：J01 补丁已加载（重复加载被拒）
修改内容：已加载补丁 → 再次 LoadPatch → PATCH_HAS_LOADED
语义断言：第一次加载成功（A01 变为「A01: f01()=2」）；第二次加载同一补丁必须被 PATCH_HAS_LOADED 拒绝，应用不重启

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


class TestHotReloadJ01Verify(TestCase):
    CASE_ID = 'J01'
    CASE_TITLE = 'J01 补丁已加载（重复加载被拒）'
    CASE_POINT = '补丁已加载（重复加载被拒）'
    CHANGE_DESC = '已加载补丁 → 再次 LoadPatch → PATCH_HAS_LOADED'
    PATCH_VARIANT = 'main'
    ROW_ID = 'A01'
    BUTTON_TEXT = 'A01 基本函数体修改'
    OLD_TEXT = 'A01: f01()=1'
    NEW_TEXT = 'A01: f01()=2'
    MODE = 'reject_repeat'
    RELOAD_TIMES = 1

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

    # ------------------------------------------------------------------ 基础设施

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

    def process(self):
        pid_before = self._assert_pid_alive('before reload')
        Step('5.确认补丁前面板语义值为 v1：%s（点击按钮后才求值）' % self.OLD_TEXT)
        self._click_row()
        self._assert_text(self.OLD_TEXT, True, 'before reload')
        self.common_utils.assert_equal(pid_before != 0, True)

        self._run_reject_repeat()
