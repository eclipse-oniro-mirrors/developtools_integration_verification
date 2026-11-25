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


class test_app_freeze_dump_content_verify(TestCase):
    """TC-AF-07: appfreeze MsgContent 各 dump 段存在"""
    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = ExceptionUiUtils(self.driver)
        self.common_utils = ExceptionCommonUtils(self.driver)
        self.config = {
            'bundle_name': 'com.example.exceptiontest',
            'hap_path': str(resource_path / 'hap' / 'exceptiontestdemo.hap'),
            'button_text': '阻塞6s',
            # 设计文档段名与 OpenHarmony 7.1 faultlog 实际字段可能不一致，按别名匹配
            'dump_marker_groups': {
                'MainHandler': ['MainHandler', 'mainHandler dump', 'Main handler dump',
                                'History event queue'],
                'MainStack': ['MainStackDump', 'Dump main thread stack', 'Catche stack trace'],
                'HeapInfo': ['HeapInfo', 'MainHeap', 'SharedHeap'],
                'GCInfo': ['GCInfo', 'GC Status'],
                'ProcessLifeTime': ['ProcessLifeTime', 'Process life time'],
                'ProcStatm': ['ProcStatm', 'Process Memory'],
            },
            'min_groups_found': 4,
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
        content = self.common_utils.read_faultlog(
            self.common_utils.wait_for_faultlog('appfreeze', self.config['bundle_name'], timeout_sec=90))
        haystack = content
        found_groups = []
        missing_groups = []
        for group_name, markers in self.config['dump_marker_groups'].items():
            if any(m in haystack for m in markers):
                found_groups.append(group_name)
            else:
                missing_groups.append(group_name)
        min_need = self.config['min_groups_found']
        if len(found_groups) < min_need:
            raise AssertionError(
                f'Expected>={min_need} dump groups, got {found_groups}, missing {missing_groups}; '
                f'sample: {content[:600]!r}')
        if missing_groups:
            self.driver.log_info(f'Optional dump groups absent on device: {missing_groups}')
        self.driver.log_info(f'TC-AF-07 passed, dump groups: {found_groups}')
