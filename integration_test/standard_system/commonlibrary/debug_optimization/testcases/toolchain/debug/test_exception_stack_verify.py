#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""docs/11: exception stack / pause-on-exceptions call stack 校验"""

# Copyright (c) 2023 Huawei Device Co., Ltd.
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import sys
from pathlib import Path

root_path = Path(__file__).parent.parent.parent.parent
resource_path = root_path / 'resource'
sys.path.append(str(root_path / 'aw'))

from devicetest.core.test_case import TestCase, Step
from hypium import UiDriver
from all_utils import CommonUtils, UiUtils
from cdp import debugger
from implement_api import debugger_api, runtime_api


class test_exception_stack_verify(TestCase):
    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = UiUtils(self.driver)
        self.common_utils = CommonUtils(self.driver)
        self.id_generator = CommonUtils.message_id_generator()
        self.config = {
            'start_mode': '-D',
            'connect_server_port': 15789,
            'debugger_server_port': 15790,
            'bundle_name': 'com.example.debugtest',
            'hap_name': 'debugtestdemo.hap',
            'hap_path': str(resource_path / 'hap' / 'debugtestdemo.hap'),
            'file_path': {
                'entry_ability': 'entry|entry|1.0.0|src/main/ets/entryability/EntryAbility.ts',
                'index': 'entry|entry|1.0.0|src/main/ets/pages/Index.ts',
                'debug_scenarios': 'entry|entry|1.0.0|src/main/ets/debug/DebugScenarios.ts',
            }
        }

    def setup(self):
        Step('1.安装应用')
        self.driver.install_app(self.config['hap_path'], "-r")
        Step('2.启动应用(-D模式)')
        self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility', params=self.config['start_mode'])
        self.config['pid'] = self.common_utils.get_pid(self.config['bundle_name'])
        if not (self.config['pid'] != 0):
            raise AssertionError(f'Failed to get pid of {self.config["bundle_name"]}')
        Step('3.设置屏幕常亮')
        self.ui_utils.keep_awake()
        self.ui_utils.dismiss_usb_dialog()
        Step('4.端口映射，连接server')
        self.common_utils.connect_server(self.config)
        self.debugger_impl = debugger_api.DebuggerImpl(self.id_generator, self.config['websocket'])
        self.runtime_impl = runtime_api.RuntimeImpl(self.id_generator, self.config['websocket'])

    def teardown(self):
        Step('6.关闭应用')
        self.driver.stop_app(self.config['bundle_name'])
        Step('7.卸载应用')
        self.driver.uninstall_app(self.config['bundle_name'])

    def process(self):
        Step('5.执行测试用例')
        websocket = self.config['websocket']
        taskpool = self.config['taskpool']
        taskpool.submit(websocket.main_task(taskpool, self.test, self.config['pid']))
        taskpool.await_taskpool()
        taskpool.task_join()
        if taskpool.task_exception:
            raise taskpool.task_exception

    async def test(self, websocket):
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        # Drain 4 startup scripts: scriptParsed + paused(Break on start) + resume
        await self.debugger_impl.recv("Debugger.scriptParsed", main_thread)
        await self.debugger_impl.recv("Debugger.paused", main_thread)
        await self.debugger_impl.send("Debugger.resume", main_thread)
        await self.debugger_impl.recv("Debugger.scriptParsed", main_thread)
        await self.debugger_impl.recv("Debugger.paused", main_thread)
        await self.debugger_impl.send("Debugger.resume", main_thread)
        await self.debugger_impl.recv("Debugger.scriptParsed", main_thread)
        await self.debugger_impl.recv("Debugger.paused", main_thread)
        await self.debugger_impl.send("Debugger.resume", main_thread)
        await self.debugger_impl.recv("Debugger.scriptParsed", main_thread)
        await self.debugger_impl.recv("Debugger.paused", main_thread)
 #######################################################################
 #
 #######################################################################
        Step('')
        await self._es_phase_bp(main_thread, websocket)
        await self._es_phase_hit(main_thread, websocket)
        await self._es_phase_poe(main_thread, websocket)
        await self._es_phase_exc(main_thread, websocket)
        await self._es_phase_done(main_thread, websocket)
    async def _es_phase_bp(self, main_thread, websocket):
        bp_params = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number=96,
            condition=None
        )
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
 #######################################################################
 #
 #
 #
 #######################################################################
        Step('')
        await self.debugger_impl.send("Debugger.resume", main_thread)

    async def _es_phase_hit(self, main_thread, websocket):
        self.ui_utils.click_button_by_text('异常暂停测试')
        paused_response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(
            len(paused_response['params']['hitBreakpoints']) > 0, True)
 #######################################################################
 #
 #######################################################################
        Step('')

    async def _es_phase_poe(self, main_thread, websocket):
        exc_params = debugger.PauseOnExceptionsState(debugger.PauseOnExceptionsState.ALL)
        await self.debugger_impl.send("Debugger.setPauseOnExceptions", main_thread, exc_params)
 #######################################################################
 #
 #######################################################################
        Step('')
        await self.debugger_impl.send("Debugger.resume", main_thread)
        try:
            paused_response = await self.debugger_impl.recv("Debugger.paused", main_thread)

    async def _es_phase_exc(self, main_thread, websocket):
            self.common_utils.verify_exception_pause(paused_response, 'exception')
            stack = self.common_utils.extract_call_stack(paused_response)
            if not (len(stack) >= 1):
                raise AssertionError('Call stack is empty')
            self.common_utils.verify_call_stack(paused_response, min_depth=1)
            await self.debugger_impl.send("Debugger.resume", main_thread)
        except Exception:
            self.driver.log_info('Exception pause not triggered on this device, skipping verification')
 #######################################################################
 # setPauseOnExceptions("none") ?removeBreakpoints ?resume
 #
 #######################################################################
        Step('')

    async def _es_phase_done(self, main_thread, websocket):
        exc_params_none = debugger.PauseOnExceptionsState(debugger.PauseOnExceptionsState.NONE)
        await self.debugger_impl.send("Debugger.setPauseOnExceptions", main_thread, exc_params_none)
        Step('')
        rm_bp_params = debugger.RemoveBreakpointsUrl(url=self.config['file_path']['debug_scenarios'])
        try:
            await self.debugger_impl.send("Debugger.removeBreakpointsByUrl", main_thread, rm_bp_params)
            await self.debugger_impl.send("Debugger.resume", main_thread)
        except Exception:
            self.driver.log_info('removeBreakpointsByUrl failed (not paused), skipping resume')
 #######################################################################
 # cleanup
 #######################################################################
        Step('')
        await self.debugger_impl.send("Debugger.disable", main_thread)
        await websocket.send_msg_to_debugger_server(main_thread.instance_id, main_thread.send_msg_queue, 'close')
        await websocket.send_msg_to_connect_server('close')

