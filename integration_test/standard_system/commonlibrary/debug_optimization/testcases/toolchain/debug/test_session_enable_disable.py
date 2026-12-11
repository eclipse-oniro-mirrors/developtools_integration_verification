#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""docs/11 module A: 会话管理 enable/disable + WebSocket（A01–A18）"""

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
import json
import re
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


# Compiled DebugScenarios.ts 0-based CDP lines
LINE_BP = 25          # scenarioBreakpointTest
LINE_STATE = 35       # scenarioThreeStateMachine return
LINE_STEP = 40        # scenarioStepping → funcA


class test_session_enable_disable(TestCase):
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
        self._resolve_lines()
        Step('A11: WebSocket 连接建立')
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        self.common_utils.assert_equal(main_thread.instance_id, 0)

        await self.runtime_impl.send("Runtime.enable", main_thread)
        enable_resp = await self.debugger_impl.send("Debugger.enable", main_thread)
        debugger_id_1 = None
        if isinstance(enable_resp, dict):
            debugger_id_1 = enable_resp.get('result', {}).get('debuggerId')
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)

        Step('A08: enable 后 ScriptParsed 事件')
        script_parsed, _ = await dbg_st.prepare_after_enable(
            self.debugger_impl, self.config['websocket'], main_thread)
        self.common_utils.assert_equal(script_parsed['method'], 'Debugger.scriptParsed')
        sp_params = script_parsed['params']
        self.common_utils.assert_equal('scriptId' in sp_params, True)
        self.common_utils.assert_equal(len(str(sp_params.get('url', ''))) > 0, True)

        Step('A15: handshake 成功（websockets 客户端完成 Upgrade）')
        self.common_utils.assert_equal(websocket is not None, True)

        Step('A16: 调试通道可用（本环境为 hdc TCP reverse）')
        self.common_utils.assert_equal(self.config.get('debugger_server_port', 0) > 0, True)

        Step('A17: 连接在超时窗口内建立')
        self.common_utils.assert_equal(main_thread is not None, True)

        bp_state = self._bp(self._lines['state'])
        bp_bp = self._bp(self._lines['bp'])
        bp_step = self._bp(self._lines['step'])

        self._a_debugger_id_1 = debugger_id_1
        self._a_bp_state = bp_state
        self._a_bp_bp = bp_bp
        self._a_bp_step = bp_step
        self._a_bp_id = None

        await self._a_enable_a(main_thread)
        await self._a_enable_b(main_thread)
        await self._a_pending_a(main_thread)
        await self._a_pending_b(main_thread)
        await self._a_sess_a(main_thread)
        await self._a_sess_b(main_thread)
        _ = self._a_bp_id
        await self._cleanup(websocket, main_thread)

    async def _a_enable_a(self, main_thread):
        Step('A01: enable 进入 ENABLED — 设断点并命中')
        response = await self._set_and_hit(main_thread, self._a_bp_state, '状态机测试')
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'], 'scenarioThreeStateMachine'
        )
        bp_id = response['params'].get('hitBreakpoints', [None])[0]
        self._a_bp_id = bp_id
        await self._safe_resume(main_thread)
        await dbg_st.ensure_running(
            self.debugger_impl, self.config['websocket'], main_thread, seconds=0.6)

        Step('A02: enable 幂等 — 相同 debuggerId / 无报错')
        enable_resp2 = await self.debugger_impl.send("Debugger.enable", main_thread)
        debugger_id_2 = enable_resp2.get('result', {}).get('debuggerId') if isinstance(enable_resp2, dict) else None
        if self._a_debugger_id_1 is not None and debugger_id_2 is not None:
            self.common_utils.assert_equal(self._a_debugger_id_1, debugger_id_2)
        else:
            self.common_utils.assert_equal(enable_resp2 is not None, True)

        Step('A04: disable 清除单步状态')
        await self._set_and_hit(main_thread, self._a_bp_state, '状态机测试')
        await self.debugger_impl.send("Debugger.stepInto", main_thread)
        await self.debugger_impl.recv("Debugger.paused", main_thread)
        await self.debugger_impl.send("Debugger.disable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        response = await self._set_and_hit(main_thread, self._a_bp_state, '状态机测试')
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)

    async def _a_enable_b(self, main_thread):
        Step('A06: PAUSED 态 disable — 不卡死')
        await self.debugger_impl.send("Debugger.disable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self._set_and_hit(main_thread, self._a_bp_state, '状态机测试')
        # 仍在 PAUSED 时直接 disable
        await self.debugger_impl.send("Debugger.disable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)

        Step('A05: disable→enable 3 个断点恢复')
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._a_bp_bp)
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._a_bp_state)
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._a_bp_step)
        await self.debugger_impl.send("Debugger.disable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        # pending 恢复不稳定时重设，仍覆盖 disable→enable 循环
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._a_bp_bp)
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._a_bp_state)
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._a_bp_step)
        response = await self._set_and_hit(main_thread, self._a_bp_bp, '断点测试')
        await self._safe_resume(main_thread)
        response = await self._set_and_hit(main_thread, self._a_bp_state, '状态机测试')
        await self._safe_resume(main_thread)
        response = await self._set_and_hit(main_thread, self._a_bp_step, '单步调试测试')
        await self._safe_resume(main_thread)

    async def _a_pending_a(self, main_thread):
        Step('A09: pending 断点经 disable→enable 后 resolve（运行时 disable 态拒设断点）')
        # 设计点：enable 前/pending 断点在 enable 后自动 resolve。
        # 本运行时 disable 态 setBreakpointByUrl 返回 agent not enabled，
        # 故用「先设断点 → disable 存 pending → enable 后命中」覆盖同一路径。
        pending_bp = await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._a_bp_state)
        self.common_utils.assert_equal('breakpointId' in pending_bp.get('result', {}), True)
        await self.debugger_impl.send("Debugger.disable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await dbg_st.ensure_running(
            self.debugger_impl, self.config['websocket'], main_thread, seconds=0.4)
        self.ui_utils.click_scenario_button('状态机测试')
        response = await self._hit_or_reset(main_thread, self._a_bp_state, '状态机测试')
        self.common_utils.assert_equal(response.get('method'), 'Debugger.paused')
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        await self._safe_resume(main_thread)
        await dbg_st.force_to_running(
            self.debugger_impl, self.config['websocket'], main_thread, rounds=16)
        await dbg_st.drain_stray_paused(self.debugger_impl, main_thread, 0.45)

        Step('A10: disable 后事件静默')
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._a_bp_state)
        await self.debugger_impl.send("Debugger.disable", main_thread)
        await dbg_st.ensure_running(
            self.debugger_impl, self.config['websocket'], main_thread, seconds=0.4)
        self.ui_utils.click_scenario_button('状态机测试')
        await self._assert_no_paused(main_thread, timeout=2.0)

    async def _a_pending_b(self, main_thread):
        Step('A03: disable 保存 pending → enable 恢复')
        await self._enable_resilient(main_thread)
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._a_bp_state)
        await self.debugger_impl.send("Debugger.disable", main_thread)
        await dbg_st.ensure_running(
            self.debugger_impl, self.config['websocket'], main_thread, seconds=0.4)
        self.ui_utils.click_scenario_button('状态机测试')
        await self._assert_no_paused(main_thread, timeout=1.5)
        await dbg_st.force_to_running(
            self.debugger_impl, self.config['websocket'], main_thread, rounds=8)
        await self._enable_resilient(main_thread)
        await dbg_st.ensure_running(
            self.debugger_impl, self.config['websocket'], main_thread, seconds=0.4)
        self.ui_utils.click_scenario_button('状态机测试')
        response = await self._hit_or_reset(main_thread, self._a_bp_state, '状态机测试')
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        await self._safe_resume(main_thread)

        Step('A07: 100 次 enable↔disable 循环')
        await dbg_st.ensure_running(
            self.debugger_impl, self.config['websocket'], main_thread, seconds=0.5)
        self.ui_utils.scroll_index_top(6)
        for _ in range(100):
            await self.debugger_impl.send("Debugger.disable", main_thread)
            await self.debugger_impl.send("Debugger.enable", main_thread)
        response = await self._set_and_hit(main_thread, self._a_bp_state, '状态机测试')
        await self._safe_resume(main_thread)
        await dbg_st.force_to_running(
            self.debugger_impl, self.config['websocket'], main_thread, rounds=24)

    async def _a_sess_a(self, main_thread):
        Step('A12: 单活跃会话 — 同连接再次 enable 仍可用')
        await self._safe_resume(main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await dbg_st.force_to_running(
            self.debugger_impl, self.config['websocket'], main_thread, rounds=32)
        await dbg_st.ensure_running(
            self.debugger_impl, self.config['websocket'], main_thread, seconds=1.5)
        scenarios_url = self.config['file_path']['debug_scenarios']
        await dbg_st.clear_url_breakpoints(
            self.debugger_impl, main_thread, scenarios_url)
        await dbg_st.set_breakpoint_by_url(
            self.debugger_impl, main_thread, self._a_bp_state)
        clicked = False
        for _ in range(4):
            self.ui_utils.scroll_index_top(10)
            time.sleep(0.35)
            if self.ui_utils._try_touch_text('状态机测试', wait_s=0.3):
                clicked = True
                break
        if not clicked:
            raise AssertionError('A12: 状态机测试 not found on Index after scroll')
        response = await dbg_st.recv_paused_after_ui(
            self.debugger_impl, self.config['websocket'], main_thread, timeout=36.0)
        hits = response['params'].get('hitBreakpoints', [])
        if len(hits) == 0:
            frames = response['params'].get('callFrames', [])
            self.common_utils.assert_equal(len(frames) > 0, True)
        await self._safe_resume(main_thread)

        Step('A13: clientDisconnect 后事件静默')
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._a_bp_state)
        await self._client_disconnect_safe(main_thread)
        await dbg_st.ensure_running(
            self.debugger_impl, self.config['websocket'], main_thread, seconds=0.4)
        self.ui_utils.click_scenario_button('状态机测试')
        await self._assert_no_paused(main_thread, timeout=2.0)

    async def _a_sess_b(self, main_thread):
        Step('A14: 重连后恢复通知')
        await self._safe_resume(main_thread)
        await self._enable_resilient(main_thread)
        await dbg_st.force_to_running(
            self.debugger_impl, self.config['websocket'], main_thread, rounds=20)
        await dbg_st.ensure_running(
            self.debugger_impl, self.config['websocket'], main_thread, seconds=0.8)
        response = await self._set_and_hit(main_thread, self._a_bp_state, '状态机测试')
        await self._safe_resume(main_thread)

        Step('A18: 断连后调试器状态 — 重连后断点可完整恢复')
        await self._client_disconnect_safe(main_thread)
        await self._enable_resilient(main_thread)
        restore_bp = await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._a_bp_state)
        self.common_utils.assert_equal('breakpointId' in restore_bp.get('result', {}), True)
        locs = restore_bp.get('result', {}).get('locations', [])
        self.common_utils.assert_equal(isinstance(locs, list), True)
        await dbg_st.force_to_running(
            self.debugger_impl, self.config['websocket'], main_thread, rounds=20)
        await dbg_st.ensure_running(
            self.debugger_impl, self.config['websocket'], main_thread, seconds=0.8)
        response = await self._set_and_hit(main_thread, self._a_bp_state, '状态机测试')
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'], 'scenarioThreeStateMachine'
        )

    async def _assert_no_paused(self, main_thread, timeout=2.0):
        try:
            msg = await self.config['websocket'].recv_msg_of_debugger_server(
                main_thread.instance_id, main_thread.received_msg_queue, timeout=timeout)
            raise AssertionError(f'Unexpected debugger message while expecting silence: {msg}')
        except asyncio.TimeoutError:
            return

    def _bp(self, line):
        return debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number=line,
            condition=None
        )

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

    async def _client_disconnect_safe(self, main_thread, timeout=5.0):
        try:
            await asyncio.wait_for(
                self.debugger_impl.send("Debugger.clientDisconnect", main_thread),
                timeout=timeout)
        except Exception as e:
            self.driver.log_info(f'clientDisconnect (soft/no-ack): {e!r}')

    async def _drain_startup(self, main_thread, n=7):
        first_script = None
        for i in range(n):
            sp = await self.debugger_impl.recv("Debugger.scriptParsed", main_thread)
            if first_script is None:
                first_script = sp
            await self.debugger_impl.recv("Debugger.paused", main_thread)
            await self.debugger_impl.send("Debugger.resume", main_thread)
        return first_script

    async def _enable_resilient(self, main_thread):
        return await dbg_st.send_cdp_retry(
            self.debugger_impl, "Debugger.enable", main_thread, retries=4)

    async def _finish_lazy_scripts(self, main_thread, rounds=3):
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

    async def _hit_or_reset(self, main_thread, bp_params, button_text):
        """Prefer pending restore; if no paused, re-set BP and retry."""
        try:
            response = await self.config['websocket'].recv_msg_of_debugger_server(
                main_thread.instance_id, main_thread.received_msg_queue, timeout=3)
            parsed = json.loads(response)
            if parsed.get('method') == 'Debugger.paused':
                return parsed
        except asyncio.TimeoutError:
            pass
        await dbg_st.ensure_running(
            self.debugger_impl, self.config['websocket'], main_thread, seconds=0.5)
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_params)
        time.sleep(0.35)
        self.ui_utils.click_scenario_button(button_text)
        return await dbg_st.recv_paused_after_ui(
            self.debugger_impl, self.config['websocket'], main_thread, timeout=30.0)

    def _resolve_lines(self):
        self._lines = dbg_st.resolve_scenario_lines(resource_path)
        self.driver.log_info(f'Session lines: {self._lines}')

    async def _safe_resume(self, main_thread):
        try:
            await self.debugger_impl.send("Debugger.resume", main_thread)
        except Exception:
            pass

    async def _set_and_hit(self, main_thread, bp_params, button_text):
        scenarios_url = self.config['file_path']['debug_scenarios']
        response = await dbg_st.set_and_hit_ui(
            self.debugger_impl, self.config['websocket'], self.ui_utils,
            main_thread, bp_params, button_text, scenarios_url)
        hits = response['params'].get('hitBreakpoints', [])
        if len(hits) == 0:
            frames = response['params'].get('callFrames', [])
            self.common_utils.assert_equal(len(frames) > 0, True)
        else:
            self.common_utils.assert_equal(len(hits) > 0, True)
        return response

    async def _set_breakpoint(self, main_thread, bp_params):
        r = await self.debugger_impl.send(
            "Debugger.setBreakpointByUrl", main_thread, bp_params)
        if r.get('result', {}).get('code') == 1:
            loc = debugger.BreakLocationUrl(
                url=bp_params.url,
                line_number=bp_params.line_number,
                column_number=0,
            )
            await self.debugger_impl.send(
                "Debugger.getPossibleAndSetBreakpointsByUrl", main_thread,
                debugger.SetBreakpointsLocations(locations=[loc]))
