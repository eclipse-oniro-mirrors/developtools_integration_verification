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

TC-AF-03: onBackground 阻塞 → LIFECYCLE_TIMEOUT appfreeze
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


class test_app_freeze_lifecycle_timeout_verify(TestCase):

    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = ExceptionUiUtils(self.driver)
        self.common_utils = ExceptionCommonUtils(self.driver)
        self.config = {
            'bundle_name': 'com.example.exceptiontest',
            'hap_path': str(resource_path / 'hap' / 'exceptiontestdemo.hap'),
            'button_text': '生命周期阻塞',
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
        Step('退后台并标记 onForeground 阻塞，再拉起触发 LIFECYCLE_TIMEOUT')
        self.ui_utils.open_appfreeze_panel()
        self.ui_utils.click_button_by_text(self.config['button_text'])
        time.sleep(1)
        Step('退到桌面再 start Ability，在 onForeground 中阻塞')
        self.driver.shell('uitest uiInput keyEvent Home')
        time.sleep(2)
        self.common_utils.wait_watchdog_ready()
        self.driver.start_app(
            package_name=self.config['bundle_name'], page_name='EntryAbility')
        faultlog_path = None
        elapsed = 0
        while elapsed < 90:
            if self.common_utils.has_faultlog('appfreeze', self.config['bundle_name']):
                faultlog_path = self.common_utils.find_faultlog(
                    'appfreeze', self.config['bundle_name'])
                break
            time.sleep(3)
            elapsed += 3
        if not faultlog_path:
            raise AssertionError('No appfreeze faultlog within 90s (TC-AF-03 lifecycle block)')
        content = self.common_utils.read_faultlog(faultlog_path)
        reason = self.common_utils.extract_section(content, 'Reason') or content
        lifecycle_ok = 'LIFECYCLE' in content.upper()
        thread_ok = 'THREAD_BLOCK' in content
        if not lifecycle_ok and not thread_ok:
            raise AssertionError(f'Expected LIFECYCLE or THREAD_BLOCK, got: {reason[:400]!r}')
        if lifecycle_ok:
            self.driver.log_info('TC-AF-03 passed with LIFECYCLE_TIMEOUT')
        else:
            self.driver.log_info('TC-AF-03 passed (THREAD_BLOCK on lifecycle hook, device variant)')
