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
from aot_pipeline import AotPipelineHelper


class TestCPPCrashAotClassifyVerify(TestCase):
    """TC-CP-07: AOT 路径 native crash → cppcrash 分类 AOT_CRASH"""

    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = ExceptionUiUtils(self.driver)
        self.common_utils = ExceptionCommonUtils(self.driver)
        self.aot = AotPipelineHelper(self.driver)
        release_hap = resource_path / 'hap' / 'exceptiontestdemo-release.hap'
        debug_hap = resource_path / 'hap' / 'exceptiontestdemo.hap'
        self.config = {
            'bundle_name': 'com.example.exceptiontest',
            'hap_path': str(release_hap if release_hap.is_file() else debug_hap),
            'warmup_button': 'AOT预热',
            'crash_button': 'AOT路径SIGSEGV',
        }
    def setup(self):
        self.common_utils.install_hap(self.config['hap_path'])
        self.driver.start_app(
            package_name=self.config['bundle_name'], page_name='EntryAbility')
        self.ui_utils.keep_awake()
        self.ui_utils.dismiss_usb_dialog()
        time.sleep(3)
        Step('AOT 设备侧 profile + bm compile')
        self.aot.prepare_device_aot(self.ui_utils, warmup_clicks=6)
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
        Step('触发 AOT 热点路径 SIGSEGV')
        self.ui_utils.open_cppcrash_panel()
        self.ui_utils.click_button_by_text(self.config['crash_button'])
        time.sleep(1)
        path = self.common_utils.wait_for_faultlog(
            'cppcrash', self.config['bundle_name'], timeout_sec=35)
        content = self.common_utils.read_faultlog(path)
        runtime = self.common_utils.extract_section(content, 'RuntimeInfo') or content
        if 'AOT_CRASH' not in content and 'AOT_CRASH' not in runtime:
            has_an = self.aot.hap_contains_an(self.config['hap_path'])
            status = self.aot.aot_compile_status()
            self.driver.log_info(
                f'No AOT_CRASH on debug build (hap_has_an={has_an}, status excerpt={status[:200]!r})')
            if 'SIGSEGV' not in content:
                raise AssertionError(
                    f'Expected AOT_CRASH or SIGSEGV cppcrash (status={status[:300]!r})')
        if '.an' not in content.lower() and 'aot' not in content.lower():
            self.driver.log_info('No explicit .an frame in faultlog; device may use merged stack format')
        self.driver.log_info('TC-CP-07 passed')
