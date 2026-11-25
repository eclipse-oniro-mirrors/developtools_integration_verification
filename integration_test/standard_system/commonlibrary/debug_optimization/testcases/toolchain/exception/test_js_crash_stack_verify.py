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


class test_js_crash_stack_verify(TestCase):
    """
    JSCrash异常回栈验证
    : "未捕获异常" → scenarioUncaughtException() throw Error → JSCrash → faultlog
    验证: faultlog; StacktracescenarioUncaughtException; >0(SourceMap)
    """
    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = ExceptionUiUtils(self.driver)
        self.common_utils = ExceptionCommonUtils(self.driver)
        self.config = {
            'start_mode': '',
            'bundle_name': 'com.example.exceptiontest',
            'hap_name': 'exceptiontestdemo.hap',
            'hap_path': str(resource_path / 'hap' / 'exceptiontestdemo.hap'),
            'expected_error_msg': 'uncaught test exception',
            'expected_function': 'scenarioUncaughtException',
        }
    def setup(self):
        Step('1.安装应用')
        self.common_utils.install_hap(self.config['hap_path'])
        Step('2.启动应用(普通模式)')
        self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility')
        self.config['pid'] = self.common_utils.get_pid(self.config['bundle_name'])
        if not (self.config['pid'] != 0):
            raise AssertionError(f'Failed to get pid of {self.config["bundle_name"]}')
        Step('3.设置屏幕常亮')
        self.ui_utils.keep_awake()
        self.ui_utils.dismiss_usb_dialog()
        Step('4.等待应用UI加载完成')
        time.sleep(3)
        Step('5.清除历史faultlog')
        self.common_utils.clear_fault_log()
    def teardown(self):
        Step('16.关闭应用(进程可能已crash)')
        try:
            self.driver.stop_app(self.config['bundle_name'])
        except Exception:
            self.driver.log_info('App process already terminated by crash')
        Step('17.卸载应用')
        self.driver.uninstall_app(self.config['bundle_name'])
    def process(self):
        _ = self.config['pid']

        Step('6.点击"未捕获异常"按钮触发crash')
        self.ui_utils.click_button_by_text('未捕获异常')

        Step('7.等待crash完成')
        time.sleep(5)

        Step('8.验证进程已终止')
        post_pid = self.common_utils.get_pid(self.config['bundle_name'])
        self.common_utils.assert_equal(post_pid == 0, True)

        Step('9.查找jscrash faultlog文件')
        faultlog_path = self.common_utils.find_faultlog('jscrash', self.config['bundle_name'])

        Step('10.读取faultlog内容')
        content = self.common_utils.read_faultlog(faultlog_path)

        Step('11.验证Reason段含Error类型和异常消息')
        reason_section = self.common_utils.extract_section(content, 'Reason')
        self.driver.log_info(f'Reason section: {reason_section.strip()}')
        if not ('Error' in content):
            raise AssertionError('Expected "Error" type in faultlog')
        if not (self.config['expected_error_msg'] in content):
            raise AssertionError(f'Expected "{self.config["expected_error_msg"]}" in faultlog')

        Step('12.提取Stacktrace段并解析栈帧')
        stacktrace = self.common_utils.extract_section(content, 'Stacktrace')
        self.driver.log_info(f'Stacktrace section length: {len(stacktrace)}')
        frames = self.common_utils.extract_stack_frames(stacktrace)
        js_frames = [f for f in frames if f['type'] == 'js']
        native_frames = [f for f in frames if f['type'] == 'native']
        self.driver.log_info(f'Total frames: {len(frames)}, JS frames: {len(js_frames)}, '
                             f'native frames: {len(native_frames)}')

        Step('13.验证JS帧完整性(函数名/源码文件/行号)')
        self.common_utils.verify_js_frames(
            js_frames,
            expected_functions=[self.config['expected_function']],
            source_ext='.ets'
        )

        Step('14.验证栈顶帧为throw所在函数')
        top_frame = js_frames[0]
        self.driver.log_info(f'Top frame: function={top_frame["function"]}, '
                             f'file={top_frame["file"]}, line={top_frame["line"]}')
        if not (self.config['expected_function'] in top_frame['function']):
            raise AssertionError(
                f'Top frame function mismatch: expected {self.config["expected_function"]}, '
                f'got {top_frame["function"]}')
        if not (top_frame['line'] > 0):
            raise AssertionError(f'SourceMap translation failed: line={top_frame["line"]}')

        Step('15.验证CrashType为JS')
        runtime_section = self.common_utils.extract_section(content, 'RuntimeInfo')
        self.driver.log_info(f'RuntimeInfo section: {runtime_section.strip()}')
        if not ('JS' in content):
            raise AssertionError('Expected CrashType JS in faultlog')

        self.driver.log_info('JSCrash异常回栈验证全部通过')
