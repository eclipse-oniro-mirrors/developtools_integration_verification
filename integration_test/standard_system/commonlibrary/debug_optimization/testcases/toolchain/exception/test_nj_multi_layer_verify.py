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

TC-NJ-08: JS→builtin→JS→NAPI jscrash stack continuity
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


class test_nj_multi_layer_verify(TestCase):

    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = ExceptionUiUtils(self.driver)
        self.common_utils = ExceptionCommonUtils(self.driver)
        self.config = {
            'bundle_name': 'com.example.exceptiontest',
            'hap_path': str(resource_path / 'hap' / 'exceptiontestdemo.hap'),
            'button_text': '多层JS-NAPI链',
            'chain_funcs': ['funcCNjChain', 'funcANjChain', 'scenarioNjMultiLayerEntry'],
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
        hybrid = self.common_utils.extract_section(content, 'HybridStack') or content
        found = [fn for fn in self.config['chain_funcs'] if fn in hybrid or fn in content]
        if len(found) < 2:
            raise AssertionError(f'Expected multi-layer JS funcs, found {found}')
        native_hits = self.common_utils.count_native_method_frames(hybrid + content)
        if native_hits < 1 and 'native method' not in content and 'libace_napi' not in content:
            raise AssertionError('Expected native/NAPI frame between JS layers')
        self.driver.log_info(f'TC-NJ-08 passed, chain={found}')
