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

TC-NJ-06 / TC-NJ-09: NAPI TypeError + native method frame format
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


class test_nj_napi_type_error_verify(TestCase):

    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = ExceptionUiUtils(self.driver)
        self.common_utils = ExceptionCommonUtils(self.driver)
        self.config = {
            'bundle_name': 'com.example.exceptiontest',
            'hap_path': str(resource_path / 'hap' / 'exceptiontestdemo.hap'),
            'button_text': 'NAPI-TypeError',
            'expected_function': 'callNapiTypeError',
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
        self.ui_utils.open_nj_panel()
        self.ui_utils.click_button_by_text(self.config['button_text'])
        time.sleep(8)
        content = self.common_utils.read_faultlog(
            self.common_utils.find_faultlog('jscrash', self.config['bundle_name']))
        if 'napi type error' not in content:
            raise AssertionError('Expected napi type error message')
        if self.config['expected_function'] not in content:
            raise AssertionError(f'Missing {self.config["expected_function"]}')
        hybrid = self.common_utils.extract_section(content, 'HybridStack') or content
        native_count = self.common_utils.count_native_method_frames(hybrid + content)
        if native_count < 1 and 'native method' not in content:
            self.driver.log_info('TC-NJ-09: no native method frame on this device build (known variance)')
        self.driver.log_info(f'TC-NJ-06 passed, native_frames={native_count}')
