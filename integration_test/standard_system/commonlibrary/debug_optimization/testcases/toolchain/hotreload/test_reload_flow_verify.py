#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Copyright (c) 2026 Shenzhen Kaihong Digital Industry Development Co., Ltd.
Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
"""
import sys
from pathlib import Path
import time

root_path = Path(__file__).parent.parent.parent.parent
resource_path = root_path / 'resource'
sys.path.append(str(root_path / 'aw'))

from devicetest.core.test_case import TestCase, Step
from hypium import UiDriver, BY, MatchPattern
from all_utils import CommonUtils, UiUtils

class test_reload_flow_verify(TestCase):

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
            'hqf_local_path': str(resource_path / 'hqf' / 'DebugTestDemo.hqf'),
            'hqf_remote_path': '/data/DebugTestDemo.hqf',
            'old_button_text': '断点测试',
            'new_button_text': '断点测试1',
        }
    def setup(self):
        Step('1.安装应用')
        self.driver.install_app(self.config['hap_path'], "-r")
        Step('2.启动应用(普通模式)')
        self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility')
        self.config['pid'] = self.common_utils.get_pid(self.config['bundle_name'])
        if not (self.config['pid'] != 0):
            raise AssertionError(f'Failed to get pid of {self.config["bundle_name"]}')
        Step('3.设置屏幕常亮')
        self.ui_utils.keep_awake()
        self.ui_utils.dismiss_usb_dialog()
        Step('4.等待应用UI加载完成')
        time.sleep(3)
    def teardown(self):
        Step('13.关闭应用')
        self.driver.stop_app(self.config['bundle_name'])
        Step('14.卸载应用')
        self.driver.uninstall_app(self.config['bundle_name'])
    def process(self):
        pid_before = self.config['pid']

        Step('5.验证应用运行中')
        pid = self.common_utils.get_pid(self.config['bundle_name'])
        self.common_utils.assert_equal(pid != 0, True)

        Step('6.验证初始按钮文本为"断点测试"')
        self._verify_button_text(self.config['old_button_text'], 'before reload')

        Step('7.推送hqf补丁并热重载')
        self.common_utils.push_hqf(self.config['hqf_local_path'],
                                   self.config['hqf_remote_path'])
        self.common_utils.hot_reload(self.config['hqf_remote_path'])
        time.sleep(2)

        Step('8.验证热重载后PID不变')
        pid_after_hot = self.common_utils.get_pid(self.config['bundle_name'])
        self.common_utils.assert_equal(pid_after_hot == pid_before, True)

        Step('9.验证热重载后按钮文本变为"断点测试1"')
        self._verify_button_text(self.config['new_button_text'], 'after hot reload')

        Step('10.冷重载(停止→重启)')
        new_pid = self.common_utils.cold_reload(
            self.config['bundle_name'], self.config['start_mode'])

        Step('11.验证冷重载后PID已变')
        self.common_utils.assert_equal(new_pid != 0, True)
        self.common_utils.assert_equal(new_pid != pid_before, True)
        time.sleep(3)

        Step('12.验证冷重载后按钮文本仍为"断点测试1"')
        self._verify_button_text(self.config['new_button_text'], 'after cold reload')

        self.driver.log_info('热重载和冷重载流程验证全部通过')
    def _verify_button_text(self, expected_text, step_label):
        """Verify if specified button text exists."""
        button = self.driver.find_component(
            BY.text(expected_text, MatchPattern.EQUALS))
        if not (button is not None):
            raise AssertionError(f'{step_label}: button "{expected_text}" not found')
        self.driver.log_info(f'{step_label}: button "{expected_text}" found')

