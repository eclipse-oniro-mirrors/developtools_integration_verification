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

from pathlib import Path
import sys
import time

root_path = Path(__file__).parent.parent.parent.parent
resource_path = root_path / 'resource'
sys.path.append(str(root_path / 'aw'))

from devicetest.core.test_case import TestCase, Step
from hypium import UiDriver
from exception_all_utils import ExceptionCommonUtils, ExceptionUiUtils


class test_js_crash_range_error_verify(TestCase):
    """TC-JS-03: 未捕获 RangeError → jscrash 回栈"""
    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = ExceptionUiUtils(self.driver)
        self.common_utils = ExceptionCommonUtils(self.driver)
        self.config = {
            'bundle_name': 'com.example.exceptiontest',
            'hap_path': str(resource_path / 'hap' / 'exceptiontestdemo.hap'),
            'button_text': 'RangeError异常',
            'expected_error_msg': 'uncaught range error',
            'expected_function': 'scenarioUncaughtRangeError',
        }
    def setup(self):
        Step('1.安装应用')
        self.common_utils.install_hap(self.config['hap_path'])
        Step('2.启动应用')
        self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility')
        self.config['pid'] = self.common_utils.get_pid(self.config['bundle_name'])
        if not (self.config['pid'] != 0):
            raise AssertionError(f'Failed to get pid of {self.config["bundle_name"]}')
        Step('3.设置屏幕常亮')
        self.ui_utils.keep_awake()
        self.ui_utils.dismiss_usb_dialog()
        Step('4.等待UI')
        time.sleep(3)
        Step('5.清除faultlog')
        self.common_utils.clear_fault_log()
    def teardown(self):
        try:
            self.driver.stop_app(self.config['bundle_name'])
        except Exception:
            pass
        self.driver.uninstall_app(self.config['bundle_name'])
    def process(self):
        Step('6.进入 JSCrash 专项页并点击 RangeError')
        self.ui_utils.open_jscrash_panel()
        self.ui_utils.click_button_by_text(self.config['button_text'])
        time.sleep(8)
        Step('7.验证进程终止')
        self.common_utils.assert_equal(self.common_utils.get_pid(self.config['bundle_name']) == 0, True)
        Step('8.读取 jscrash')
        faultlog_path = self.common_utils.find_faultlog('jscrash', self.config['bundle_name'])
        content = self.common_utils.read_faultlog(faultlog_path)
        reason = self.common_utils.extract_section(content, 'Reason') or content
        if 'RangeError' not in reason:
            raise AssertionError(f'Expected RangeError in Reason: {reason!r}')
        if self.config['expected_error_msg'] not in reason:
            raise AssertionError(f'Missing message in Reason: {reason!r}')
        stacktrace = self.common_utils.extract_section(content, 'Stacktrace')
        js_frames = [f for f in self.common_utils.extract_stack_frames(stacktrace) if f['type'] == 'js']
        self.common_utils.verify_js_frames(js_frames, expected_functions=[self.config['expected_function']])
        if self.config['expected_function'] not in js_frames[0]['function']:
            raise AssertionError(f'Top frame mismatch: {js_frames[0]}')
        self.driver.log_info('TC-JS-03 passed')
