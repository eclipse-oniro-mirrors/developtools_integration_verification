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


class test_js_crash_async_await_verify(TestCase):
    """TC-JS-20: async 未捕获 → jscrash（Stacktrace + 可选 AsyncStack）"""
    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = ExceptionUiUtils(self.driver)
        self.common_utils = ExceptionCommonUtils(self.driver)
        self.config = {
            'bundle_name': 'com.example.exceptiontest',
            'hap_path': str(resource_path / 'hap' / 'exceptiontestdemo.hap'),
            'button_text': 'async未捕获',
            'expected_msg': 'async_throw',
            'expected_function': 'asyncThrow',
        }
    def setup(self):
        self.common_utils.install_hap(self.config['hap_path'])
        self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility')
        if self.common_utils.get_pid(self.config['bundle_name']) == 0:
            raise AssertionError('App failed to start')
        self.ui_utils.keep_awake()
        self.ui_utils.dismiss_usb_dialog()
        time.sleep(3)
        self.common_utils.clear_fault_log()
    def teardown(self):
        try:
            self.driver.stop_app(self.config['bundle_name'])
        except Exception:
            pass
        self.driver.uninstall_app(self.config['bundle_name'])
    def process(self):
        self.ui_utils.open_jscrash_panel()
        self.ui_utils.click_button_by_text(self.config['button_text'])
        path = self.common_utils.wait_for_faultlog(
            'jscrash', self.config['bundle_name'], timeout_sec=90)
        content = self.common_utils.read_faultlog(path)
        if self.config['expected_msg'] not in content:
            raise AssertionError('Missing async_throw in faultlog')
        js_frames = [f for f in self.common_utils.extract_stack_frames(
            self.common_utils.extract_section(content, 'Stacktrace')) if f['type'] == 'js']
        self.common_utils.verify_js_frames(js_frames)
        func_names = [f['function'] for f in js_frames]
        if not any(self.config['expected_function'] in n for n in func_names):
            self.driver.log_info(f'asyncThrowWorker not in top frames: {func_names}')
        async_section = self.common_utils.extract_section(content, 'AsyncStack')
        self.driver.log_info(f'AsyncStack present: {bool(async_section.strip())}')
        self.driver.log_info('TC-JS-20 passed')
