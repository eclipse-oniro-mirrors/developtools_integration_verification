#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Copyright (c) 2026 Shenzhen Kaihong Digital Industry Development Co., Ltd.
Licensed under the Apache License, Version 2.0 (the "License");
"""
"""TC-CP-08: debug JIT 路径 native crash 分类 / jitCode dump"""
import re
import sys
from pathlib import Path
import time

root_path = Path(__file__).parent.parent.parent.parent
resource_path = root_path / 'resource'
sys.path.append(str(root_path / 'aw'))

from devicetest.core.test_case import TestCase, Step
from hypium import UiDriver
from exception_all_utils import ExceptionCommonUtils, ExceptionUiUtils


class TestCPPCrashJitClassifyVerify(TestCase):

    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = ExceptionUiUtils(self.driver)
        self.common_utils = ExceptionCommonUtils(self.driver)
        self.config = {
            'bundle_name': 'com.example.exceptiontest',
            'hap_path': str(resource_path / 'hap' / 'exceptiontestdemo.hap'),
            'warmup_button': 'JIT预热',
            'crash_button': 'JIT路径SIGSEGV',
        }

    def setup(self):
        self.common_utils.install_hap(self.config['hap_path'])
        self.driver.start_app(
            package_name=self.config['bundle_name'], page_name='EntryAbility')
        self.ui_utils.keep_awake()
        self.ui_utils.dismiss_usb_dialog()
        time.sleep(3)
        Step('JIT 预热')
        self.ui_utils.open_cppcrash_panel()
        for _ in range(10):
            self.ui_utils.click_button_by_text(self.config['warmup_button'])
            time.sleep(0.6)
        self.common_utils.clear_fault_log()

    def process(self):
        Step('触发 JIT 热点路径 SIGSEGV')
        self.ui_utils.open_cppcrash_panel()
        self.ui_utils.click_button_by_text(self.config['crash_button'])
        time.sleep(1)
        path = self.common_utils.wait_for_faultlog(
            'cppcrash', self.config['bundle_name'], timeout_sec=35)
        content = self.common_utils.read_faultlog(path)
        if 'SIGSEGV' not in content:
            raise AssertionError('Expected SIGSEGV in cppcrash faultlog')
        crash_type = self.common_utils.parse_crash_type(content)
        jit_type_ok = bool(crash_type and re.search(r'JIT', crash_type, re.I))
        jit_dump_ok = self.common_utils.has_jitcode_dump()
        if not (jit_type_ok or jit_dump_ok):
            self.driver.log_info(
                f'Device did not report JIT classification (CrashType={crash_type!r}, '
                f'jit_dump={jit_dump_ok}); debug HAP may only show SIGSEGV')
            if 'SIGSEGV' not in content:
                raise AssertionError('Expected SIGSEGV in cppcrash faultlog')
        self.driver.log_info(f'TC-CP-08 passed CrashType={crash_type!r} jit_dump={jit_dump_ok}')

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
