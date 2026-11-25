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

from devicetest.core.test_case import TestCase
from hypium import UiDriver
from exception_all_utils import ExceptionCommonUtils, ExceptionUiUtils


class test_cpp_crash_segv_verify(TestCase):
    """TC-CP-01: SIGSEGV 空指针 → cppcrash"""
    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = ExceptionUiUtils(self.driver)
        self.common_utils = ExceptionCommonUtils(self.driver)
        self.config = {
            'bundle_name': 'com.example.exceptiontest',
            'hap_path': str(resource_path / 'hap' / 'exceptiontestdemo.hap'),
            'button_text': 'SIGSEGV空指针',
            'reason_token': 'SIGSEGV',
        }
    def setup(self):
        self.common_utils.install_hap(self.config['hap_path'])
        self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility')
        self.ui_utils.keep_awake()
        self.ui_utils.dismiss_usb_dialog()
        time.sleep(3)
        self.common_utils.clear_fault_log()
    def teardown(self):
        try:
            self.driver.shell(f'aa force-stop {self.config["bundle_name"]}')
        except Exception:
            pass
        try:
            self.driver.stop_app(self.config['bundle_name'])
        except Exception:
            pass
        self.driver.uninstall_app(self.config['bundle_name'])
    def process(self):
        self.ui_utils.open_cppcrash_panel()
        self.ui_utils.click_button_by_text(self.config['button_text'])
        time.sleep(1)
        path = self.common_utils.wait_for_faultlog(
            'cppcrash', self.config['bundle_name'], timeout_sec=30)
        content = self.common_utils.read_faultlog(path)
        reason = self.common_utils.extract_section(content, 'Reason') or content
        if self.config['reason_token'] not in reason and self.config['reason_token'] not in content:
            raise AssertionError(f'Expected {self.config["reason_token"]} in faultlog')
        native = self.common_utils.extract_section(content, 'NativeStack')
        if not native.strip() and '#00 pc' not in content:
            raise AssertionError('Expected NativeStack or pc lines in cppcrash faultlog')
        self.driver.log_info('TC-CP-01 passed')
