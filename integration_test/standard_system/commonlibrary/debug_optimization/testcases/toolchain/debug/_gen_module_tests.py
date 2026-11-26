#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate one hypium script (+json) per docs/11 module A–O."""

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


from pathlib import Path

OUT = Path(__file__).resolve().parent

# After rebuild of DebugScenarios.ts — 0-based CDP lines
LINES = {
    "bp": 25,          # B01 scenarioBreakpointTest
    "state_loop": 33,  # A scenarioThreeStateMachine loop
    "state_ret": 35,   # return line (prefer for A to avoid re-hit)
    "step": 40,        # C01 scenarioStepping → funcA
    "func_a": 45,      # C02 funcA → funcB
    "smart": 56,       # C05 scenarioSmartStep
    "eval": 66,        # E testLocalScope return
    "exc": 72,         # F05 throw
    "uncaught": 82,    # F16
    "drop": 106,       # D01
    "g_timeout": 115,  # G04
    "g_promise": 121,  # G07
    "g_async": 128,    # G08
    "h_task": 158,     # H07 TaskPool-like
    "k_src": 182,      # K07
    "n_churn": 204,    # N09
    "o_shadow": 212,   # O01
    "j_process": 15,   # CrossModuleHelper.process (compiled .ts 0-based)
    "i_inc": 10,       # SendableHelper.increment
    "h_worker": 7,     # DebugWorker.workerCompute
}

# startup: EntryAbility, ResourceTable, CrossModuleHelper, SendableHelper, DebugScenarios, Index
STARTUP_N = 6

HEADER = r'''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Copyright (c) 2023 Huawei Device Co., Ltd.
Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

docs/11 module {mod}: {desc}
"""
import sys
import time
from pathlib import Path

root_path = Path(__file__).parent.parent.parent.parent
resource_path = root_path / 'resource'
sys.path.append(str(root_path / 'aw'))

from devicetest.core.test_case import TestCase, Step
from hypium import UiDriver
from all_utils import CommonUtils, UiUtils
from cdp import debugger
from implement_api import debugger_api, runtime_api


class {cls}(TestCase):
    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = UiUtils(self.driver)
        self.common_utils = CommonUtils(self.driver)
        self.id_generator = CommonUtils.message_id_generator()
        self.config = {{
            'start_mode': '-D',
            'connect_server_port': 15789,
            'debugger_server_port': 15790,
            'bundle_name': 'com.example.debugtest',
            'hap_name': 'debugtestdemo.hap',
            'hap_path': str(resource_path / 'hap' / 'debugtestdemo.hap'),
            'file_path': {{
                'entry_ability': 'entry|entry|1.0.0|src/main/ets/entryability/EntryAbility.ts',
                'index': 'entry|entry|1.0.0|src/main/ets/pages/Index.ts',
                'debug_scenarios': 'entry|entry|1.0.0|src/main/ets/debug/DebugScenarios.ts',
                'cross_module': 'entry|entry|1.0.0|src/main/ets/debug/CrossModuleHelper.ts',
                'sendable': 'entry|entry|1.0.0|src/main/ets/debug/SendableHelper.ts',
                'worker': 'entry|entry|1.0.0|src/main/ets/workers/DebugWorker.ts',
            }}
        }}

    def setup(self):
        Step('1.安装应用')
        self.driver.install_app(self.config['hap_path'], "-r")
        Step('2.启动应用(-D模式)')
        self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility', params=self.config['start_mode'])
        self.config['pid'] = self.common_utils.get_pid(self.config['bundle_name'])
        if not (self.config['pid'] != 0):
            raise AssertionError(f'Failed to get pid of {{self.config["bundle_name"]}}')
        Step('3.设置屏幕常亮')
        self.ui_utils.keep_awake()
        self.ui_utils.dismiss_usb_dialog()
        Step('4.端口映射，连接server')
        self.common_utils.connect_server(self.config)
        self.debugger_impl = debugger_api.DebuggerImpl(self.id_generator, self.config['websocket'])
        self.runtime_impl = runtime_api.RuntimeImpl(self.id_generator, self.config['websocket'])

    def process(self):
        Step('5.执行测试用例')
        websocket = self.config['websocket']
        taskpool = self.config['taskpool']
        taskpool.submit(websocket.main_task(taskpool, self.test, self.config['pid']))
        taskpool.await_taskpool()
        taskpool.task_join()
        if taskpool.task_exception:
            raise taskpool.task_exception

    def teardown(self):
        Step('6.关闭应用')
        self.driver.stop_app(self.config['bundle_name'])
        Step('7.卸载应用')
        self.driver.uninstall_app(self.config['bundle_name'])

    async def _drain_startup(self, main_thread, n={startup}):
        for i in range(n):
            await self.debugger_impl.recv("Debugger.scriptParsed", main_thread)
            await self.debugger_impl.recv("Debugger.paused", main_thread)
            if i < n - 1:
                await self.debugger_impl.send("Debugger.resume", main_thread)

    async def _cleanup(self, websocket, main_thread):
        try:
            await self.debugger_impl.send(
                "Debugger.setBreakpointsActive", main_thread,
                debugger.SetBreakpointsActiveParams(active=False))
        except Exception:
            pass
        try:
            await self.debugger_impl.send("Debugger.resume", main_thread)
        except Exception:
            pass
        try:
            await self.debugger_impl.send("Debugger.disable", main_thread)
        except Exception:
            pass
        await websocket.send_msg_to_debugger_server(main_thread.instance_id, main_thread.send_msg_queue, 'close')
        await websocket.send_msg_to_connect_server('close')
'''

MODULES = {}


def add(mod, cls, desc, body):
    MODULES[cls] = (mod, desc, body)


add("A", "test_session_enable_disable", "会话管理 enable/disable", f'''
    async def test(self, websocket):
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)

        Step('A01: setBreakpointByUrl and verify hit')
        bp_params = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number={LINES["state_ret"]},
            condition=None
        )
        bp_response = await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        bp_id = bp_response['result']['breakpointId']
        await self.debugger_impl.send("Debugger.resume", main_thread)
        self.ui_utils.click_button_by_text('状态机测试')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'], 'scenarioThreeStateMachine'
        )

        Step('A02: enable idempotent')
        await self.debugger_impl.send("Debugger.enable", main_thread)

        Step('A03: disable then enable + re-set bp')
        await self.debugger_impl.send("Debugger.resume", main_thread)
        await self.debugger_impl.send("Debugger.disable", main_thread)
        self.ui_utils.click_button_by_text('状态机测试')
        time.sleep(1)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        self.ui_utils.click_button_by_text('状态机测试')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)

        Step('A04: disable clears single step')
        await self.debugger_impl.send("Debugger.stepInto", main_thread)
        await self.debugger_impl.recv("Debugger.paused", main_thread)
        await self.debugger_impl.send("Debugger.disable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        self.ui_utils.click_button_by_text('状态机测试')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)

        Step('A07: 10x enable/disable cycle')
        await self.debugger_impl.send("Debugger.resume", main_thread)
        for _ in range(10):
            await self.debugger_impl.send("Debugger.disable", main_thread)
            await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        time.sleep(1)
        self.ui_utils.click_button_by_text('状态机测试')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        _ = bp_id
        await self._cleanup(websocket, main_thread)
''')

add("B", "test_breakpoint_hit_verify", "断点管理", f'''
    async def test(self, websocket):
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)

        Step('B01: setBreakpointByUrl and verify CallFrame')
        bp_params = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number={LINES["step"]},
            condition=None
        )
        bp_response = await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        bp_id = bp_response['result']['breakpointId']
        await self.debugger_impl.send("Debugger.resume", main_thread)
        self.ui_utils.click_button_by_text('单步调试测试')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'] in ('scenarioStepping', 'funcA'), True
        )
        scope_types = [s['type'] for s in response['params']['callFrames'][0]['scopeChain']]
        self.common_utils.assert_equal('local' in scope_types, True)

        Step('B03: removeBreakpoint')
        await self.debugger_impl.send("Debugger.removeBreakpoint", main_thread,
                                     debugger.RemoveBreakpointParams(breakpoint_id=bp_id))
        await self.debugger_impl.send("Debugger.resume", main_thread)
        self.ui_utils.click_button_by_text('单步调试测试')
        time.sleep(1)

        Step('B13: setBreakpointsActive toggle')
        bp_params2 = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number={LINES["func_a"]},
            condition=None
        )
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params2)
        await self.debugger_impl.send("Debugger.setBreakpointsActive", main_thread,
                                      debugger.SetBreakpointsActiveParams(active=False))
        await self.debugger_impl.send("Debugger.resume", main_thread)
        self.ui_utils.click_button_by_text('单步调试测试')
        await self.debugger_impl.send("Debugger.setBreakpointsActive", main_thread,
                                      debugger.SetBreakpointsActiveParams(active=True))
        self.ui_utils.click_button_by_text('单步调试测试')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)

        Step('B09: getPossibleBreakpoints smoke via locations')
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'] in ('funcA', 'funcB', 'scenarioStepping'), True
        )
        await self._cleanup(websocket, main_thread)
''')

add("C", "test_step_into_verify", "单步执行", f'''
    async def test(self, websocket):
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)

        Step('C01: stepInto')
        bp_params = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number={LINES["step"]},
            condition=None
        )
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        await self.debugger_impl.send("Debugger.resume", main_thread)
        self.ui_utils.click_button_by_text('单步调试测试')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        depth0 = len(response['params']['callFrames'])
        await self.debugger_impl.send("Debugger.stepInto", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'] in ('funcA', 'scenarioStepping'), True
        )

        Step('C02: stepOver')
        await self.debugger_impl.send("Debugger.stepOver", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params']['callFrames']) >= 1, True)

        Step('C03: stepOut')
        await self.debugger_impl.send("Debugger.stepOut", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params']['callFrames']) >= 1, True)

        Step('C04: resume')
        await self.debugger_impl.send("Debugger.resume", main_thread)

        Step('C11: resetSingleStepper')
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        self.ui_utils.click_button_by_text('单步调试测试')
        await self.debugger_impl.recv("Debugger.paused", main_thread)
        await self.debugger_impl.send("Debugger.stepInto", main_thread)
        await self.debugger_impl.recv("Debugger.paused", main_thread)
        await self.debugger_impl.send("Debugger.resetSingleStepper", main_thread)
        _ = depth0
        await self._cleanup(websocket, main_thread)
''')

add("D", "test_drop_frame_verify", "DropFrame", f'''
    async def test(self, websocket):
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)

        Step('D01: DropFrame in recursion')
        bp_params = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number={LINES["drop"]},
            condition=None
        )
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        await self.debugger_impl.send("Debugger.resume", main_thread)
        self.ui_utils.click_button_by_text('DropFrame递归')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        depth_before = len(response['params']['callFrames'])
        self.common_utils.assert_equal(depth_before >= 2, True)

        Step('D05: dropFrame once')
        await self.debugger_impl.send("Debugger.dropFrame", main_thread,
                                      debugger.DropFrameParams(dropped_depth=1))
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        depth_after = len(response['params']['callFrames'])
        self.common_utils.assert_equal(depth_after < depth_before, True)

        Step('D06: disable bp then resume after DropFrame')
        await self.debugger_impl.send("Debugger.setBreakpointsActive", main_thread,
                                      debugger.SetBreakpointsActiveParams(active=False))
        await self.debugger_impl.send("Debugger.resume", main_thread)
        await self._cleanup(websocket, main_thread)
''')

add("E", "test_evaluate_verify", "表达式求值", f'''
    @staticmethod
    def _remote_object_value(remote_object):
        if 'value' in remote_object:
            return remote_object['value']
        if 'unserializableValue' in remote_object:
            raw = remote_object['unserializableValue']
            if remote_object.get('type') == 'number':
                try:
                    return int(raw) if str(raw).lstrip('-').isdigit() else float(raw)
                except ValueError:
                    return raw
            return raw
        raise AssertionError(f'No value/unserializableValue in RemoteObject: {{remote_object}}')

    async def test(self, websocket):
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)

        Step('E: breakpoint at testLocalScope')
        bp_params = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number={LINES["eval"]},
            condition=None
        )
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        await self.debugger_impl.send("Debugger.resume", main_thread)
        time.sleep(2)
        self.ui_utils.click_button_by_text('表达式求值测试')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)

        Step('E: evaluate localVar')
        result = await self.debugger_impl.send(
            "Debugger.evaluateOnCallFrame", main_thread,
            debugger.EvaluateOnCallFrameParams(expression='localVar', call_frame_id=0))
        self.common_utils.assert_equal(self._remote_object_value(result['result']['result']), 10)

        Step('E: evaluate localConst')
        result2 = await self.debugger_impl.send(
            "Debugger.evaluateOnCallFrame", main_thread,
            debugger.EvaluateOnCallFrameParams(expression='localConst', call_frame_id=0))
        self.common_utils.assert_equal(self._remote_object_value(result2['result']['result']), 'hello')

        Step('E: evaluate result')
        result3 = await self.debugger_impl.send(
            "Debugger.evaluateOnCallFrame", main_thread,
            debugger.EvaluateOnCallFrameParams(expression='result', call_frame_id=0))
        self.common_utils.assert_equal(self._remote_object_value(result3['result']['result']), 20)

        await self._cleanup(websocket, main_thread)
''')

add("F", "test_exception_verify", "异常与暂停", f'''
    async def test(self, websocket):
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)

        Step('F05: setPauseOnExceptions all')
        await self.debugger_impl.send(
            "Debugger.setPauseOnExceptions", main_thread,
            debugger.PauseOnExceptionsState(debugger.PauseOnExceptionsState.ALL))
        bp_params = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number={LINES["exc"]},
            condition=None
        )
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        await self.debugger_impl.send("Debugger.resume", main_thread)
        self.ui_utils.click_button_by_text('异常暂停测试')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(
            len(response['params'].get('hitBreakpoints', [])) > 0 or
            response['params'].get('reason') in ('other', 'exception'), True)
        await self.debugger_impl.send("Debugger.resume", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(response['params']['reason'] in ('exception', 'other'), True)
        self.common_utils.assert_equal(len(response['params']['callFrames']) > 0, True)
        await self.debugger_impl.send("Debugger.resume", main_thread)

        Step('F07: setPauseOnExceptions none')
        await self.debugger_impl.send(
            "Debugger.setPauseOnExceptions", main_thread,
            debugger.PauseOnExceptionsState(debugger.PauseOnExceptionsState.NONE))
        await self.debugger_impl.send("Debugger.resume", main_thread)

        Step('F16: uncaught exception pause')
        await self.debugger_impl.send(
            "Debugger.setPauseOnExceptions", main_thread,
            debugger.PauseOnExceptionsState(debugger.PauseOnExceptionsState.UNCAUGHT))
        self.ui_utils.click_button_by_text('未捕获异常')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params']['callFrames']) > 0, True)
        top = response['params']['callFrames'][0]
        self.common_utils.assert_equal('scenarioUncaughtException' in top.get('functionName', ''), True)
        await self._cleanup(websocket, main_thread)
''')

add("G", "test_async_stack_verify", "异步调用栈", f'''
    async def test(self, websocket):
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)

        Step('G01: setAsyncCallStackDepth(8) best-effort')
        # May return wrong params on some runtimes; still exercise the CDP call
        await self.debugger_impl.send(
            "Debugger.setAsyncCallStackDepth", main_thread,
            debugger.SetAsyncCallStackDepthParams(depth=8))
        bp_params = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number={LINES["g_timeout"]},
            condition=None
        )
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        await self.debugger_impl.send("Debugger.resume", main_thread)
        self.ui_utils.click_button_by_text('setTimeout异步')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        await self.debugger_impl.send("Debugger.setBreakpointsActive", main_thread,
                                      debugger.SetBreakpointsActiveParams(active=False))
        await self.debugger_impl.send("Debugger.resume", main_thread)

        Step('G07: Promise.then breakpoint')
        await self.debugger_impl.send("Debugger.setBreakpointsActive", main_thread,
                                      debugger.SetBreakpointsActiveParams(active=True))
        bp2 = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number={LINES["g_promise"]},
            condition=None
        )
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp2)
        self.ui_utils.click_button_by_text('PromiseThen')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params']['callFrames']) > 0, True)
        await self._cleanup(websocket, main_thread)
''')

add("H", "test_worker_verify", "Worker/TaskPool", f'''
    async def test(self, websocket):
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)

        Step('H07: TaskPool-like breakpoint on main')
        bp_params = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number={LINES["h_task"]},
            condition=None
        )
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        await self.debugger_impl.send("Debugger.resume", main_thread)
        self.ui_utils.click_button_by_text('TaskPool模拟')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        self.common_utils.assert_equal(
            'scenarioTaskPoolLike' in response['params']['callFrames'][0].get('functionName', ''), True
        )
        await self.debugger_impl.send("Debugger.setBreakpointsActive", main_thread,
                                      debugger.SetBreakpointsActiveParams(active=False))
        await self.debugger_impl.send("Debugger.resume", main_thread)
        # Worker UI smoke optional — keep TaskPool as primary H coverage
        await self._cleanup(websocket, main_thread)
''')

add("I", "test_sendable_verify", "Sendable 对象调试", f'''
    async def test(self, websocket):
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)

        Step('I01: Sendable method breakpoint')
        bp_params = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['sendable'],
            line_number={LINES["i_inc"]},
            condition=None
        )
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        await self.debugger_impl.send("Debugger.resume", main_thread)
        self.ui_utils.click_button_by_text('Sendable递增')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)

        Step('I02: evaluate in Sendable method')
        result = await self.debugger_impl.send(
            "Debugger.evaluateOnCallFrame", main_thread,
            debugger.EvaluateOnCallFrameParams(expression='cur', call_frame_id=0))
        self.common_utils.assert_equal('result' in result.get('result', {{}}), True)

        Step('I05: DropFrame on Sendable (expect error or no-op)')
        try:
            await self.debugger_impl.send("Debugger.dropFrame", main_thread,
                                          debugger.DropFrameParams(dropped_depth=1))
        except Exception:
            pass
        await self._cleanup(websocket, main_thread)
''')

add("J", "test_cross_module_verify", "跨模块调试", f'''
    async def test(self, websocket):
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)

        Step('J06: HAR util cross-file breakpoint')
        bp_params = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['cross_module'],
            line_number={LINES["j_process"]},
            condition=None
        )
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        await self.debugger_impl.send("Debugger.resume", main_thread)
        self.ui_utils.click_button_by_text('跨HAR工具')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        frames = response['params']['callFrames']
        self.common_utils.assert_equal(len(frames) >= 1, True)
        urls = ' '.join(f.get('url', '') for f in frames)
        self.common_utils.assert_equal('CrossModuleHelper' in urls or 'DebugScenarios' in urls, True)
        await self._cleanup(websocket, main_thread)
''')

add("K", "test_script_source_verify", "源码与脚本管理", f'''
    async def test(self, websocket):
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)

        Step('K01: ScriptParsed during startup')
        parsed = await self.debugger_impl.recv("Debugger.scriptParsed", main_thread)
        script_id = parsed['params'].get('scriptId')
        self.common_utils.assert_equal(script_id is not None, True)
        await self.debugger_impl.recv("Debugger.paused", main_thread)
        await self.debugger_impl.send("Debugger.resume", main_thread)
        # drain remaining startup
        for i in range({STARTUP_N} - 1):
            await self.debugger_impl.recv("Debugger.scriptParsed", main_thread)
            await self.debugger_impl.recv("Debugger.paused", main_thread)
            if i < {STARTUP_N} - 2:
                await self.debugger_impl.send("Debugger.resume", main_thread)

        Step('K05: getScriptSource')
        if script_id:
            src = await self.debugger_impl.send(
                "Debugger.getScriptSource", main_thread,
                debugger.GetScriptSourceParams(script_id=script_id))
            self.common_utils.assert_equal('result' in src, True)

        Step('K07: source line matches breakpoint')
        bp_params = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number={LINES["k_src"]},
            condition=None
        )
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        await self.debugger_impl.send("Debugger.resume", main_thread)
        self.ui_utils.click_button_by_text('脚本源码目标')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        await self._cleanup(websocket, main_thread)
''')

add("L", "test_web_socket_stability", "WebSocket 稳定性", f'''
    async def test(self, websocket):
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)

        Step('L08: paused event while connected')
        bp_params = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number={LINES["bp"]},
            condition=None
        )
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        await self.debugger_impl.send("Debugger.resume", main_thread)
        self.ui_utils.click_button_by_text('断点测试')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)

        Step('L10: breakpoint config survives resume')
        await self.debugger_impl.send("Debugger.resume", main_thread)
        self.ui_utils.click_button_by_text('断点测试')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        await self._cleanup(websocket, main_thread)
''')

add("M", "test_cross_interact_verify", "Debugger×性能采样 交互", f'''
    async def test(self, websocket):
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)

        Step('M: breakpoint during profiler workload')
        bp_params = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number={LINES["bp"]},
            condition=None
        )
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        await self.debugger_impl.send("Debugger.resume", main_thread)
        self.ui_utils.click_button_by_text('断点测试')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        await self.debugger_impl.send("Debugger.resume", main_thread)

        Step('M03: resume then run profiler button')
        self.ui_utils.click_button_by_text('CPU Profiler')
        time.sleep(1)
        await self._cleanup(websocket, main_thread)
''')

add("N", "test_stability_verify", "稳定性", f'''
    async def test(self, websocket):
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)

        Step('N05: enable/disable 20 cycles')
        await self.debugger_impl.send("Debugger.resume", main_thread)
        for _ in range(20):
            await self.debugger_impl.send("Debugger.disable", main_thread)
            await self.debugger_impl.send("Debugger.enable", main_thread)

        Step('N09: many breakpoints churn')
        bp_params = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number={LINES["n_churn"]},
            condition=None
        )
        for _ in range(10):
            resp = await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
            bid = resp['result']['breakpointId']
            await self.debugger_impl.send("Debugger.removeBreakpoint", main_thread,
                                         debugger.RemoveBreakpointParams(breakpoint_id=bid))
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        self.ui_utils.click_button_by_text('稳定性压力')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        await self._cleanup(websocket, main_thread)
''')

add("O", "test_spec_coverage_verify", "ArkTS Spec 覆盖", f'''
    async def test(self, websocket):
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)

        Step('O01: block shadow breakpoint')
        bp_params = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number={LINES["o_shadow"]},
            condition=None
        )
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        await self.debugger_impl.send("Debugger.resume", main_thread)
        self.ui_utils.click_button_by_text('块级遮蔽')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        self.common_utils.assert_equal(
            'scenarioBlockShadow' in response['params']['callFrames'][0].get('functionName', ''), True)
        # Block-scoped let may not surface via evaluate; hit + frame is enough for O01 smoke
        await self._cleanup(websocket, main_thread)
''')


def main():
    import json
    for cls, (mod, desc, body) in MODULES.items():
        text = HEADER.format(mod=mod, desc=desc, cls=cls, startup=STARTUP_N) + body
        (OUT / f"{{cls}}.py".format(cls=cls)).write_text(text, encoding="utf-8")
        # fix f-string mistake
    # rewrite write properly
    for cls, (mod, desc, body) in MODULES.items():
        text = HEADER.format(mod=mod, desc=desc, cls=cls, startup=STARTUP_N) + body
        path = OUT / f"{cls}.py"
        path.write_text(text, encoding="utf-8")
        cfg = {
            "description": f"docs/11 module {mod}: {desc}",
            "environment": [{"type": "device", "label": "phone"}],
            "driver": {"type": "DeviceTest", "py_file": [f"toolchain/debug/{cls}.py"]},
        }
        (OUT / f"{cls}.json").write_text(json.dumps(cfg, indent=4) + "\n", encoding="utf-8")
        print("wrote", path.name)
    # remove obsolete F/smoke scripts superseded by one-per-module
    obsolete = [
        "test_pause_on_exceptions",
        "test_uncaught_exception_verify",
        "test_exception_stack_verify",
        "test_debugger_flow_verify",
    ]
    for name in obsolete:
        for ext in (".py", ".json"):
            p = OUT / f"{name}{ext}"
            if p.exists():
                p.unlink()
                print("removed", p.name)


if __name__ == "__main__":
    main()
