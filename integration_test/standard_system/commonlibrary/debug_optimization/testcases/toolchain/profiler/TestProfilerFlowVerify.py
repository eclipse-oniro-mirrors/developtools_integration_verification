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
import sys
from pathlib import Path
import time

root_path = Path(__file__).parent.parent.parent.parent
resource_path = root_path / 'resource'
sys.path.append(str(root_path / 'aw'))

from devicetest.core.test_case import TestCase, Step
from hypium import UiDriver, BY
from all_utils import CommonUtils, UiUtils
from cdp import profiler, heap_profiler
from implement_api import debugger_api, runtime_api, profiler_api, heap_profiler_api


class TestProfilerFlowVerify(TestCase):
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
        Step('2.启动应用 + attach调试模式')
        self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility')
        self.common_utils.attach(self.config['bundle_name'])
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
        self.profiler_impl = profiler_api.ProfilerImpl(self.id_generator, self.config['websocket'])
        self.heap_profiler_impl = heap_profiler_api.HeapProfilerImpl(self.id_generator, self.config['websocket'])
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
 #######################################################################
 # CPU Profiler: enable ?setSamplingInterval ?start ?sample ?stop
 #######################################################################
        Step('CPU Profiler: enable')
        await self.profiler_impl.send("Profiler.enable", main_thread)
        Step('CPU Profiler: setSamplingInterval(1000)')
        sampling_params = profiler.SamplingInterval(1000)
        await self.profiler_impl.send("Profiler.setSamplingInterval", main_thread, sampling_params)
        Step('CPU Profiler: start')
        await self.profiler_impl.send("Profiler.start", main_thread)
        Step('CPU Profiler: trigger scenario and wait for sampling')
        self.driver.touch(BY.text('CPU Profiler'))
        time.sleep(3)
        Step('CPU Profiler: stop and verify profile')
        stop_response = await self.profiler_impl.send("Profiler.stop", main_thread)
        if not ('profile' in stop_response['result']):
            raise AssertionError('No profile in Profiler.stop response')
        profile = stop_response['result']['profile']
        if not ('nodes' in profile):
            raise AssertionError('No nodes in profile')
        if not ('timeDeltas' in profile):
            raise AssertionError('No timeDeltas in profile')
        if not (len(profile['nodes']) > 0):
            raise AssertionError('Nodes list is empty')
        if not (len(profile['timeDeltas']) > 0):
            raise AssertionError('TimeDeltas list is empty')
 #######################################################################
 # Heap Profiler: enable ?takeHeapSnapshot ?disable
 #######################################################################
        Step('Heap Profiler: enable')
        await self.heap_profiler_impl.send("HeapProfiler.enable", main_thread)
        Step('Heap Profiler: takeHeapSnapshot')
        await self.heap_profiler_impl.send("HeapProfiler.takeHeapSnapshot", main_thread)
        Step('Heap Profiler: disable')
        await self.heap_profiler_impl.send("HeapProfiler.disable", main_thread)
 #######################################################################
 # cleanup
 #######################################################################
        Step('cleanup: disable Profiler and Debugger')
        await self.profiler_impl.send("Profiler.disable", main_thread)
        await self.debugger_impl.send("Debugger.disable", main_thread)
        await websocket.send_msg_to_debugger_server(main_thread.instance_id, main_thread.send_msg_queue, 'close')
        await websocket.send_msg_to_connect_server('close')
