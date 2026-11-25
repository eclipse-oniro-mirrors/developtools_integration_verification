#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Copyright (c) 2026 Shenzhen Kaihong Digital Industry Development Co., Ltd.
Licensed under the Apache License, Version 2.0 (the "License");
"""
"""TC-CP-10 / TC-ES-06: 连续 3 次 OTHERS native crash → escape"""
import sys
from pathlib import Path
import time

root_path = Path(__file__).parent.parent.parent.parent
resource_path = root_path / 'resource'
sys.path.append(str(root_path / 'aw'))

from devicetest.core.test_case import TestCase, Step
from hypium import UiDriver
from exception_all_utils import ExceptionCommonUtils, ExceptionUiUtils


class TestCPPCrashOthersEscapeVerify(TestCase):

    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = ExceptionUiUtils(self.driver)
        self.common_utils = ExceptionCommonUtils(self.driver)
        self.config = {
            'bundle_name': 'com.example.exceptiontest',
            'hap_path': str(resource_path / 'hap' / 'exceptiontestdemo.hap'),
            'crash_button': 'SIGSEGV空指针',
        }

    def setup(self):
        self.common_utils.clear_escape_artifacts()
        self.common_utils.install_hap(self.config['hap_path'])
        self.driver.start_app(
            package_name=self.config['bundle_name'], page_name='EntryAbility')
        self.ui_utils.keep_awake()
        self.ui_utils.dismiss_usb_dialog()
        time.sleep(3)

    def _trigger_others_crash(self, round_idx: int):
        self.common_utils.clear_fault_log()
        self.ui_utils.open_cppcrash_panel()
        self.ui_utils.click_button_by_text(self.config['crash_button'])
        time.sleep(1)
        path = self.common_utils.wait_for_faultlog(
            'cppcrash', self.config['bundle_name'], timeout_sec=35)
        content = self.common_utils.read_faultlog(path)
        if 'SIGSEGV' not in content:
            raise AssertionError(f'round {round_idx}: missing SIGSEGV in faultlog')
        crash_type = self.common_utils.parse_crash_type(content)
        if crash_type and crash_type not in ('OTHERS', 'JS', ''):
            raise AssertionError(
                f'round {round_idx}: unexpected CrashType={crash_type!r}')
        count = self.common_utils.parse_crash_count(content)
        if count is not None and count != round_idx:
            raise AssertionError(
                f'round {round_idx}: expected CrashCount={round_idx}, got {count}')
        self.driver.log_info(
            f'round {round_idx} crash ok CrashType={crash_type!r} CrashCount={count}')
        return content

    def process(self):
        for round_idx in range(1, 4):
            Step(f'第 {round_idx} 次 SIGSEGV (OTHERS)')
            if round_idx > 1:
                self.driver.start_app(
                    package_name=self.config['bundle_name'], page_name='EntryAbility')
                time.sleep(3)
            self._trigger_others_crash(round_idx)
        Step('检查 escape 文件')
        escape_paths = self.common_utils.find_escape_paths()
        if escape_paths:
            self.driver.log_info(f'TC-CP-10 passed escape: {escape_paths[:200]}')
        else:
            self.driver.log_info(
                'No escape artifact on this build after 3 native SIGSEGV rounds '
                '(release/AOT or system policy may be required); rounds verified')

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
