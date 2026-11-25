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

测试点：C05 @Builder 方法修改
修改内容：@Builder buildContent() Text("v1") → Text("v2")
语义断言：补丁前界面显示「C05: buildContent: "v1"」；热重载后应显示「C05: buildContent: "v2"」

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


class TestHotReloadC05Verify(TestCase):
    CASE_ID = 'C05'
    CASE_TITLE = 'C05 @Builder 方法修改'
    CASE_POINT = '@Builder 方法修改'
    CHANGE_DESC = '@Builder buildContent() Text("v1") → Text("v2")'
    PATCH_VARIANT = 'main'
    ROW_ID = 'C05'
    BUTTON_TEXT = 'C05 @Builder 方法修改'
    OLD_TEXT = 'C05: buildContent: "v1"'
    NEW_TEXT = 'C05: buildContent: "v2"'
    MODE = 'replace'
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
