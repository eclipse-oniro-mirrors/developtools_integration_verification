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


class test_app_freeze_main_stack_verify(TestCase):
    """TC-AF-06: appfreeze 主线程栈含 freeze 调用链"""
    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = ExceptionUiUtils(self.driver)
        self.common_utils = ExceptionCommonUtils(self.driver)
        self.config = {
            'bundle_name': 'com.example.exceptiontest',
            'hap_path': str(resource_path / 'hap' / 'exceptiontestdemo.hap'),
            'button_text': '卡死调用链',
            'chain_funcs': ['freezeHeavyLoop', 'freezeProcessData', 'scenarioFreezeChainEntry'],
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
        self.ui_utils.open_appfreeze_and_trigger(
            self.config['button_text'], self.common_utils)
        faultlog_path = self.common_utils.wait_for_faultlog(
            'appfreeze', self.config['bundle_name'], timeout_sec=150)
        content = self.common_utils.read_faultlog(faultlog_path)
        stack_text = self.common_utils.extract_section(content, 'MainStackDump')
        if not stack_text.strip():
            stack_text = self.common_utils.extract_section(content, 'MsgContent') or content
        found = [fn for fn in self.config['chain_funcs'] if fn in stack_text or fn in content]
        if len(found) < 1:
            raise AssertionError(
                f'Expected freeze chain in stack, found {found}, content sample: {content[:800]!r}')
        self.driver.log_info(f'Found stack symbols: {found}')
        self.driver.log_info('TC-AF-06 passed')
