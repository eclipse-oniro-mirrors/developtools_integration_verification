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


class test_js_crash_caught_no_fault_verify(TestCase):
    """TC-JS-10: try-catch 捕获后不产生 jscrash"""
    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = ExceptionUiUtils(self.driver)
        self.common_utils = ExceptionCommonUtils(self.driver)
        self.config = {
            'bundle_name': 'com.example.exceptiontest',
            'hap_path': str(resource_path / 'hap' / 'exceptiontestdemo.hap'),
            'button_text': 'catch不crash',
        }
    def setup(self):
        self.common_utils.install_hap(self.config['hap_path'])
        self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility')
        self.config['pid'] = self.common_utils.get_pid(self.config['bundle_name'])
        if self.config['pid'] == 0:
            raise AssertionError('App failed to start')
        self.ui_utils.keep_awake()
        self.ui_utils.dismiss_usb_dialog()
        time.sleep(3)
        self.common_utils.clear_fault_log()
    def teardown(self):
        self.driver.stop_app(self.config['bundle_name'])
        self.driver.uninstall_app(self.config['bundle_name'])
    def process(self):
        Step('进入 JSCrash 专项页并点击 catch 场景')
        self.ui_utils.open_jscrash_panel()
        self.ui_utils.click_button_by_text(self.config['button_text'])
        time.sleep(4)
        Step('进程应仍在运行')
        post_pid = self.common_utils.get_pid(self.config['bundle_name'])
        if post_pid == 0:
            raise AssertionError('App should not crash when exception is caught')
        Step('不应生成 jscrash')
        if self.common_utils.has_faultlog('jscrash', self.config['bundle_name']):
            raise AssertionError('jscrash faultlog should not be created for caught exception')
        self.driver.log_info('TC-JS-10 passed')
