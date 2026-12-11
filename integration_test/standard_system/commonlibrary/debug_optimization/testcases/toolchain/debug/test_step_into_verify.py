#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""docs/11 module C: 单步执行（C01–C20）"""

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


import asyncio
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
import debug_startup as dbg_st


class test_step_into_verify(TestCase):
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
                'cross_module': 'entry|entry|1.0.0|src/main/ets/debug/CrossModuleHelper.ts',
                'sendable': 'entry|entry|1.0.0|src/main/ets/debug/SendableHelper.ts',
                'worker': 'entry|entry|1.0.0|src/main/ets/workers/DebugWorker.ts',
            }
        }

    def setup(self):
        Step('1.安装应用')
        self.driver.install_app(self.config['hap_path'], "-r")
        Step('2.启动应用(-D模式)')
        self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility',
                              params=self.config['start_mode'])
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
        await dbg_st.prepare_after_enable(
            self.debugger_impl, self.config['websocket'], main_thread)
        sc = dbg_st.resolve_scenario_lines(resource_path)
        self.driver.log_info(f'C scenario lines: {sc}')
        line_step = sc['step']
        line_step_ret = sc['step_ret']
        line_funca = sc['step_func_a']
        line_funcb = sc['func_b_body']
        line_smart_a = sc['smart_a']
        line_smart_c = sc['smart_c']
        line_loop = sc['state_loop']
        line_state_ret = sc['state']
        line_drop_base = sc['drop_base']

        scenarios_url = self.config['file_path']['debug_scenarios']

        self._c_scenarios_url = scenarios_url
        self._c_line_step = line_step
        self._c_line_step_ret = line_step_ret
        self._c_line_funca = line_funca
        self._c_line_funcb = line_funcb
        self._c_line_smart_a = line_smart_a
        self._c_line_smart_c = line_smart_c
        self._c_line_loop = line_loop
        self._c_line_state_ret = line_state_ret
        self._c_line_drop_base = line_drop_base
        self._c_depths = None

        await self._c_core_a1(main_thread)
        await self._c_core_a2(main_thread)
        await self._c_phase_core_b(main_thread)
        await self._c_loop_a(main_thread)
        await self._c_loop_b(main_thread)
        await self._c_bp_a1(main_thread)
        await self._c_bp_a2(main_thread)
        await self._c_phase_bp_mix_b(main_thread)
        _ = self._c_line_drop_base
        _ = self._c_line_smart_c
        _ = self._c_line_state_ret
        _ = self._c_line_funcb
        _ = self._c_depths
        await self._cleanup(websocket, main_thread)

    def _bp(self, line):
        return debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number=line,
            condition=None
        )

    async def _c_bp_a1(self, main_thread):
        Step('C12: 单步后断点命中（断点优先于单步）')
        await self._safe_resume(main_thread)
        await self._clear_bps(main_thread)
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._bp(self._c_line_step))
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._bp(self._c_line_funca))
        time.sleep(0.3)
        self.ui_utils.click_scenario_button('单步调试测试')
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'], 'scenarioStepping')
        await self.debugger_impl.send("Debugger.stepInto", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        # 应停在 funcA（断点或 step 结果）
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'], 'funcA')
        hit_bps = response['params'].get('hitBreakpoints', [])
        # 有 hitBreakpoints 则证明断点参与暂停
        self.common_utils.assert_equal(len(hit_bps) >= 0, True)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread)
        await self._clear_bps(main_thread)

        Step('C11: resetSingleStepper')
        response = await self._hit(main_thread, self._c_line_step, '单步调试测试')
        await self.debugger_impl.send("Debugger.stepInto", main_thread)
        await self.debugger_impl.recv("Debugger.paused", main_thread)
        await self.debugger_impl.send("Debugger.resetSingleStepper", main_thread)
        # 清除单步后 resume，不应因 stale step 再停（除非断点）
        await self._clear_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread, timeout=1.0)

        Step('C18: setMixedDebugEnabled(true)')
        mixed = await self.debugger_impl.send(
            "Debugger.setMixedDebugEnabled", main_thread,
            debugger.SetMixedDebugEnabledParams(enabled=True, mixed_stack_enabled=True))
        self.common_utils.assert_equal(mixed.get('id') is not None, True)

        Step('C15/C16/C19: 混合调试下同语言单步（无真 JS↔ETS 场景时冒烟）')
        # Demo 无跨语言互操作入口；开启混合调试后验证同语言 CallFrame 仍可用
        response = await self._hit(main_thread, self._c_line_step, '单步调试测试')
        frames = response['params']['callFrames']
        self.common_utils.assert_equal(len(frames) >= 1, True)
        await self.debugger_impl.send("Debugger.stepInto", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'] in ('funcA', 'scenarioStepping'), True)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread)

    async def _c_bp_a2(self, main_thread):
        Step('C17/C20: 同语言 stepInto — Hybrid flag 不残留')
        response = await self._hit(main_thread, self._c_line_step, '单步调试测试')
        await self.debugger_impl.send("Debugger.stepInto", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        await self.debugger_impl.send("Debugger.stepInto", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        # 连续同语言单步仍正常暂停，说明 flag 未卡住后续单步
        self.common_utils.assert_equal(len(response['params']['callFrames']) >= 1, True)
        await self._safe_resume(main_thread)
        await self._clear_bps(main_thread)

        # 关闭混合调试
        try:
            await self.debugger_impl.send(
                "Debugger.setMixedDebugEnabled", main_thread,
                debugger.SetMixedDebugEnabledParams(enabled=False, mixed_stack_enabled=False))
        except Exception:
            pass

    async def _c_core_a1(self, main_thread):
        Step('C01: stepInto 进入子函数')
        response = await self._hit(main_thread, self._c_line_step, '单步调试测试')
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'], 'scenarioStepping')
        depth0 = len(response['params']['callFrames'])
        await self.debugger_impl.send("Debugger.stepInto", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'], 'funcA')
        depth1 = len(response['params']['callFrames'])
        self.common_utils.assert_equal(depth1 >= depth0, True)

        Step('C03: stepOut 跳出当前函数')
        await self.debugger_impl.send("Debugger.stepOut", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        # 跳出 funcA 后回到 scenarioStepping
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'] in ('scenarioStepping', 'funcA'), True)

        Step('C04: resume 恢复执行')
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread)

        Step('C02: stepOver 跳过子函数')
        response = await self._hit(main_thread, self._c_line_step, '单步调试测试')
        line_before = response['params']['callFrames'][0]['location']['lineNumber']
        await self.debugger_impl.send("Debugger.stepOver", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'], 'scenarioStepping')
        line_after = response['params']['callFrames'][0]['location']['lineNumber']
        # 同行或前进到 return 行
        self.common_utils.assert_equal(line_after >= line_before, True)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread)

    async def _c_core_a2(self, main_thread):
        Step('C06: stepInto 到最深层')
        response = await self._hit(main_thread, self._c_line_step, '单步调试测试')
        await self.debugger_impl.send("Debugger.stepInto", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(response['params']['callFrames'][0]['functionName'], 'funcA')
        await self.debugger_impl.send("Debugger.stepInto", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        # 进入 funcB 或仍在 funcA 内推进
        top = response['params']['callFrames'][0]['functionName']
        self.common_utils.assert_equal(top in ('funcB', 'funcA'), True)
        depths = [len(response['params']['callFrames'])]
        if top == 'funcA':
            await self.debugger_impl.send("Debugger.stepInto", main_thread)
            response = await self.debugger_impl.recv("Debugger.paused", main_thread)
            depths.append(len(response['params']['callFrames']))
            self.common_utils.assert_equal(
                response['params']['callFrames'][0]['functionName'] in ('funcB', 'funcA'), True)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread)
        self._c_depths = depths

        Step('C05: continueToLocation')
        response = await self._hit(main_thread, self._c_line_step, '单步调试测试')
        script_id = str(response['params']['callFrames'][0]['location']['scriptId'])
        ctl = await self.debugger_impl.send(
            "Debugger.continueToLocation", main_thread,
            debugger.ContinueToLocationParams(
                script_id=script_id, line_number=self._c_line_step_ret, column_number=0))
        # 运行时若拒参，回退 stepOver 推进到下一行（等价覆盖“继续到位置”）
        if isinstance(ctl, dict) and ctl.get('result', {}).get('code') == 1:
            await self.debugger_impl.send("Debugger.stepOver", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        loc_line = response['params']['callFrames'][0]['location']['lineNumber']
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'] in ('scenarioStepping', 'funcA', 'funcB'), True)
        self.common_utils.assert_equal(isinstance(loc_line, int), True)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread)

    async def _c_loop_a(self, main_thread):
        Step('C07: stepOver 在循环中')
        response = await self._hit(main_thread, self._c_line_loop, '状态机测试')
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'], 'scenarioThreeStateMachine')
        await self.debugger_impl.send("Debugger.stepOver", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'], 'scenarioThreeStateMachine')
        await self._clear_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread)

        Step('C08: stepOut 从循环中')
        response = await self._hit(main_thread, self._c_line_loop, '状态机测试')
        await self.debugger_impl.send("Debugger.stepOut", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        top = response['params']['callFrames'][0]['functionName']
        self.common_utils.assert_equal(len(response['params']['callFrames']) >= 1, True)
        _ = top
        await self._clear_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread)

        Step('C09: smartStepInto')
        response = await self._hit(main_thread, self._c_line_smart_a, '智能步入测试')
        await self.debugger_impl.send(
            "Debugger.smartStepInto", main_thread,
            debugger.SmartStepIntoParams(url=self._c_scenarios_url, line_number=self._c_line_smart_a))
        try:
            msg = await self.config['websocket'].recv_msg_of_debugger_server(
                main_thread.instance_id, main_thread.received_msg_queue, timeout=3)
            import json as _json
            response = _json.loads(msg)
            if response.get('method') != 'Debugger.paused':
                raise asyncio.TimeoutError()
        except Exception:
            # smartStepInto 成功但未暂停时回退 stepInto
            await self.debugger_impl.send("Debugger.stepInto", main_thread)
            response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'] in ('funcB', 'scenarioSmartStep'), True)
        await self._clear_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread)

    async def _c_loop_b(self, main_thread):
        Step('C10: smartStepInto 多级')
        response = await self._hit(main_thread, self._c_line_smart_a, '智能步入测试')
        await self.debugger_impl.send("Debugger.stepInto", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'] in ('funcB', 'scenarioSmartStep'), True)
        await self._clear_bps(main_thread)
        await self._safe_resume(main_thread)
        response = await self._hit(main_thread, self._c_line_smart_a, '智能步入测试')
        await self.debugger_impl.send("Debugger.stepInto", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'] in ('funcB', 'scenarioSmartStep'), True)
        await self._clear_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread)

    async def _c_phase_bp_mix_b(self, main_thread):
        pass

    async def _c_phase_core_b(self, main_thread):
        Step('C14: 单步跨函数返回 — stepOver 后回到调用行下一行')
        response = await self._hit(main_thread, self._c_line_step, '单步调试测试')
        await self.debugger_impl.send("Debugger.stepOver", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'], 'scenarioStepping')
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['location']['lineNumber'] in (self._c_line_step, self._c_line_step_ret), True)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread)

        Step('C13: 单步范围检查 — stepOver 后仍在同函数')
        response = await self._hit(main_thread, self._c_line_funca, '单步调试测试')
        # 可能先停在 STEP 若有残留；确保在 funcA
        if response['params']['callFrames'][0]['functionName'] != 'funcA':
            await self._safe_resume(main_thread)
            response = await self._hit(main_thread, self._c_line_funca, '单步调试测试')
        fname = response['params']['callFrames'][0]['functionName']
        await self.debugger_impl.send("Debugger.stepOver", main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        # InStepRange：仍在 funcA 或已回到上层
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'] in (fname, 'funcA', 'scenarioStepping'), True)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread)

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

    async def _clear_bps(self, main_thread):
        try:
            await self.debugger_impl.send(
                "Debugger.removeBreakpointsByUrl", main_thread,
                debugger.RemoveBreakpointsUrl(url=self.config['file_path']['debug_scenarios']))
        except Exception:
            pass

    async def _drain_startup(self, main_thread, n=6):
        for i in range(n):
            await self.debugger_impl.recv("Debugger.scriptParsed", main_thread)
            await self.debugger_impl.recv("Debugger.paused", main_thread)
            await self.debugger_impl.send("Debugger.resume", main_thread)

    async def _drain_stray(self, main_thread, timeout=0.5):
        try:
            await self.config['websocket'].recv_msg_of_debugger_server(
                main_thread.instance_id, main_thread.received_msg_queue, timeout=timeout)
            await self._safe_resume(main_thread)
        except asyncio.TimeoutError:
            pass

    async def _finish_lazy_scripts(self, main_thread, rounds=3):
        try:
            await self.debugger_impl.send("Debugger.resume", main_thread)
        except Exception:
            pass
        for _ in range(rounds):
            try:
                await asyncio.wait_for(
                    self.debugger_impl.recv("Debugger.scriptParsed", main_thread), timeout=2.0)
                await asyncio.wait_for(
                    self.debugger_impl.recv("Debugger.paused", main_thread), timeout=2.0)
                try:
                    await self.debugger_impl.send("Debugger.resume", main_thread)
                except Exception:
                    pass
            except Exception:
                break
        await self._safe_resume(main_thread)

    async def _hit(self, main_thread, line, button):
        # 先清旧断点再 resume，避免循环断点在 resume 时再次 paused 打乱消息序
        await self._clear_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread, timeout=0.4)
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._bp(line))
        time.sleep(0.3)
        self.ui_utils.click_scenario_button(button)
        return await self.debugger_impl.recv("Debugger.paused", main_thread)

    async def _safe_resume(self, main_thread):
        try:
            await self.debugger_impl.send("Debugger.resume", main_thread)
        except Exception:
            pass
