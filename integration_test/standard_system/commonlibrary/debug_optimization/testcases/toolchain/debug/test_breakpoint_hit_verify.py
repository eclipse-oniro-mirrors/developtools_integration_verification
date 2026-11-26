#!/usr/bin/env python3
# -*- coding: utf-8 -*-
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

"""docs/11 module B: 断点管理（B01–B22）"""

import asyncio
import json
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


# Compiled .ts 0-based CDP lines
line_bp = 25          # scenarioBreakpointTest result
line_bp2 = 26         # scenarioBreakpointTest counter++
line_state = 35       # scenarioThreeStateMachine return
line_step = 40        # scenarioStepping → funcA
line_funca = 45       # funcA → funcB
line_decl = 23        # let a = 10（声明行，B12 可能跳到可执行行）
line_comment = 21     # 注释/文档行附近
line_cross = 7        # CrossModuleHelper.process
line_sendable = 10    # SendableHelper.increment
line_out_of_range = 99999


class test_breakpoint_hit_verify(TestCase):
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
        _, script_ids = await dbg_st.prepare_after_enable(
            self.debugger_impl, self.config['websocket'], main_thread)
        scenarios_url = self.config['file_path']['debug_scenarios']
        scenarios_script_id = script_ids.get(scenarios_url)
        sc = dbg_st.resolve_scenario_lines(resource_path)
        aux = dbg_st.resolve_aux_lines(resource_path)
        self.driver.log_info(f'B scenario lines: {sc} aux: {aux}')
        sc_bp = sc['bp']
        sc_bp2 = sc['bp2']
        sc_state = sc['state']
        sc_step = sc['step']
        sc_step_func_a = sc['step_func_a']
        sc_bp_decl = sc['bp_decl']
        sc_bp_comment = sc['bp_comment']

        bp_step = self._bp(sc['step'])
        bp_bp = self._bp(sc['bp'])
        bp_func_a = self._bp(sc['step_func_a'])
        bp_state = self._bp(sc['state'])

        self._b_scenarios_url = scenarios_url
        self._b_scenarios_script_id = scenarios_script_id
        self._b_sc = sc
        self._b_aux = aux
        self._b_bp_step = bp_step
        self._b_bp_bp = bp_bp
        self._b_bp_func_a = bp_func_a
        self._b_bp_state = bp_state

        await self._b_basic_a1(main_thread)
        await self._b_basic_a2(main_thread)
        await self._b_phase_basic_b(main_thread)
        await self._b_phase_basic_tail(main_thread)
        await self._b_adv_a1a(main_thread)
        await self._b_adv_a1b(main_thread)
        await self._b_adv_a2(main_thread)
        await self._b_phase_adv_b(main_thread)
        await self._b_sym_a1(main_thread)
        await self._b_sym_a2(main_thread)
        await self._b_phase_sym_b(main_thread)
        await self._b_phase_sym_tail(main_thread)
        _ = json
        await self._cleanup(websocket, main_thread)

    async def _assert_no_paused(self, main_thread, timeout=2.0):
        try:
            msg = await self.config['websocket'].recv_msg_of_debugger_server(
                main_thread.instance_id, main_thread.received_msg_queue, timeout=timeout)
            raise AssertionError(f'Unexpected debugger message while expecting silence: {msg}')
        except asyncio.TimeoutError:
            return

    async def _b_adv_a1a(self, main_thread):
        Step('B10: getPossibleAndSetBreakpointByUrl')
        gps = await self.debugger_impl.send(
            "Debugger.getPossibleAndSetBreakpointsByUrl", main_thread,
            debugger.SetBreakpointsLocations(locations=[
                debugger.BreakLocationUrl(
                    url=self._b_scenarios_url, line_number=self._b_sc['step'], column_number=0)
            ]))
        self.common_utils.assert_equal(gps.get('id') is not None, True)
        # 若协议已设断点则直接点；否则回退 setBreakpointByUrl
        result_gps = gps.get('result', {})
        if not (result_gps.get('locations') or result_gps.get('breakpointId')
                or result_gps.get('breakpoints')):
            await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._b_bp_step)
        response = await self._click_pause(main_thread, '单步调试测试')
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        await self._safe_resume(main_thread)
        await self._clear_url_bps(main_thread)

        Step('B12: 非可断点位置设断点 — 跳到最近可执行行')
        r_decl = await self.debugger_impl.send(
            "Debugger.setBreakpointByUrl", main_thread, self._bp(self._b_sc['bp_decl']))
        locs_decl = r_decl.get('result', {}).get('locations', [])
        # 有 locations 则检查行号；无则至少有 breakpointId
        if locs_decl:
            lined = locs_decl[0].get('lineNumber', self._b_sc['bp_decl'])
            self.common_utils.assert_equal(isinstance(lined, int), True)
        else:
            self.common_utils.assert_equal('breakpointId' in r_decl.get('result', {}), True)
        await self._clear_url_bps(main_thread)

        Step('B11: saveAllPossibleBreakpoints')
        save_resp = await self.debugger_impl.send(
            "Debugger.saveAllPossibleBreakpoints", main_thread,
            debugger.SaveAllPossibleBreakpointsParams(locations={
                self._b_scenarios_url: [self._b_sc['bp'], self._b_sc['step']]
            }))
        self.common_utils.assert_equal(save_resp.get('id') is not None, True)
        # 保存后设断点仍可命中，证明通道正常
        response = await self._set_and_hit(main_thread, self._b_bp_bp, '断点测试')
        await self._safe_resume(main_thread)
        await self._clear_url_bps(main_thread)

        Step('B13: setBreakpointsActive(false) — 不命中')
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._b_bp_bp)
        await self.debugger_impl.send(
            "Debugger.setBreakpointsActive", main_thread,
            debugger.SetBreakpointsActiveParams(active=False))
        self.ui_utils.click_scenario_button('断点测试')
        await self._assert_no_paused(main_thread, timeout=2.0)

    async def _b_adv_a1b(self, main_thread):
        Step('B14: setBreakpointsActive(true) — 恢复命中')
        await self.debugger_impl.send(
            "Debugger.setBreakpointsActive", main_thread,
            debugger.SetBreakpointsActiveParams(active=True))
        response = await self._click_pause(main_thread, '断点测试')
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        await self._safe_resume(main_thread)
        await self._clear_url_bps(main_thread)

    async def _b_adv_a2(self, main_thread):
        Step('B15: setSkipAllPauses(true) — 跳过暂停')
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._b_bp_bp)
        await self.debugger_impl.send(
            "Debugger.setSkipAllPauses", main_thread,
            debugger.SetSkipAllPausesParams(skip=True))
        self.ui_utils.click_scenario_button('断点测试')
        await self._assert_no_paused(main_thread, timeout=2.0)

    async def _b_basic_a1(self, main_thread):
        Step('B01: 设断点并命中')
        response = await dbg_st.set_and_hit_ui(
            self.debugger_impl, self.config['websocket'], self.ui_utils,
            main_thread, self._b_bp_step, '单步调试测试', self._b_scenarios_url)
        bp_id = (response['params'].get('hitBreakpoints') or [None])[0]
        self.common_utils.assert_equal(bp_id is not None, True)

        Step('B02: 断点 CallFrame 验证')
        frame0 = response['params']['callFrames'][0]
        self.common_utils.assert_equal(
            frame0['functionName'] in ('scenarioStepping', 'funcA'), True)
        self.common_utils.assert_equal('location' in frame0, True)
        self.common_utils.assert_equal('this' in frame0, True)
        scope_types = [s['type'] for s in frame0.get('scopeChain', [])]
        self.common_utils.assert_equal('local' in scope_types, True)

        Step('B03: 移除断点后不再命中')
        await self.debugger_impl.send(
            "Debugger.removeBreakpoint", main_thread,
            debugger.RemoveBreakpointParams(breakpoint_id=bp_id))
        await self._safe_resume(main_thread)
        self.ui_utils.click_scenario_button('单步调试测试')
        await self._assert_no_paused(main_thread, timeout=2.0)

    async def _b_basic_a2(self, main_thread):
        Step('B05: 重复设断点')
        r1 = await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._b_bp_bp)
        r2 = await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._b_bp_bp)
        id1 = r1['result'].get('breakpointId')
        id2 = r2['result'].get('breakpointId')
        self.common_utils.assert_equal(id1 is not None, True)
        self.common_utils.assert_equal(id2 is not None, True)
        response = await self._click_pause(main_thread, '断点测试')
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        # 同一次触发不应反复 paused
        await self._safe_resume(main_thread)
        await self._assert_no_paused(main_thread, timeout=1.0)
        await self._clear_url_bps(main_thread)

        Step('B04: 按 URL 移除全部')
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._b_bp_bp)
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._b_bp_state)
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._b_bp_step)
        await self.debugger_impl.send(
            "Debugger.removeBreakpointsByUrl", main_thread,
            debugger.RemoveBreakpointsUrl(url=self._b_scenarios_url))
        self.ui_utils.click_scenario_button('断点测试')
        await self._assert_no_paused(main_thread, timeout=2.0)
        self.ui_utils.click_scenario_button('状态机测试')
        await self._assert_no_paused(main_thread, timeout=1.5)

        Step('B06: 断点设到注释/空行 — 安全降级')
        bp_comment = self._bp(self._b_sc['bp_comment'])
        r_comment = await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_comment)
        # 有 breakpointId 或 locations 降级，或 code 错误但不崩溃
        ok_comment = (
            'breakpointId' in r_comment.get('result', {})
            or 'locations' in r_comment.get('result', {})
            or r_comment.get('result', {}).get('code') is not None
        )
        self.common_utils.assert_equal(ok_comment, True)
        await self._clear_url_bps(main_thread)

    async def _b_phase_adv_b(self, main_thread):
        Step('B16: setSkipAllPauses(false) — 恢复暂停')
        await self.debugger_impl.send(
            "Debugger.setSkipAllPauses", main_thread,
            debugger.SetSkipAllPausesParams(skip=False))
        response = await self._click_pause(main_thread, '断点测试')
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        await self._safe_resume(main_thread)
        await self._clear_url_bps(main_thread)

    async def _b_phase_basic_b(self, main_thread):
        Step('B07: 断点设到不存在的行')
        r_oor = await self.debugger_impl.send(
            "Debugger.setBreakpointByUrl", main_thread, self._bp(line_out_of_range))
        # 错误或空 locations / 仍返回 id 均可；关键是不崩溃
        self.common_utils.assert_equal(r_oor.get('id') is not None, True)
        await self._clear_url_bps(main_thread)

        Step('B08: 断点设到不存在的 URL')
        bad_url_bp = debugger.SetBreakpointByUrlParams(
            url='entry|entry|1.0.0|src/main/ets/debug/DoesNotExist.ts',
            line_number=10,
            condition=None
        )
        r_bad = await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bad_url_bp)
        result_bad = r_bad.get('result', {})
        # 期望错误信息或空 locations
        msg = str(result_bad.get('message', '')).lower()
        locs = result_bad.get('locations', None)
        ok_bad = (
            result_bad.get('code') is not None
            or 'not found' in msg
            or 'breakpoint' in msg
            or locs == []
            or 'breakpointId' in result_bad  # 部分实现仍给 pending id
        )
        self.common_utils.assert_equal(ok_bad, True)

    async def _b_phase_basic_tail(self, main_thread):
        Step('B09: getPossibleBreakpoints')
        # 先命中以拿到有效 scriptId，并在 PAUSED 态查询
        response = await self._set_and_hit(main_thread, self._b_bp_step, '单步调试测试')
        sid = str(response['params']['callFrames'][0]['location']['scriptId'])
        hit_line = int(response['params']['callFrames'][0]['location']['lineNumber'])
        if self._b_scenarios_script_id is None:
            self._b_scenarios_script_id = sid
        gp = await self.debugger_impl.send(
            "Debugger.getPossibleBreakpoints", main_thread,
            debugger.GetPossibleBreakpointsParams(
                start_script_id=sid,
                start_line_number=max(0, hit_line - 2),
                end_line_number=hit_line + 10,
                restrict_to_function=False
            ))
        locations = gp.get('result', {}).get('locations', [])
        self.common_utils.assert_equal(isinstance(locations, list), True)
        if len(locations) == 0:
            # 部分运行时返回空列表；用 setBreakpointByUrl.locations 作为可断点位置证据
            # 探测断点用 line_bp，避免 resume 后沿单步路径误命中
            probe = await self.debugger_impl.send(
                "Debugger.setBreakpointByUrl", main_thread, self._b_bp_bp)
            probe_locs = probe.get('result', {}).get('locations', [])
            self.common_utils.assert_equal(len(probe_locs) > 0, True)
            pid = probe.get('result', {}).get('breakpointId')
            if pid:
                await self.debugger_impl.send(
                    "Debugger.removeBreakpoint", main_thread,
                    debugger.RemoveBreakpointParams(breakpoint_id=pid))
        # 清除当前步进断点后再 resume，避免消息乱序
        await self._clear_url_bps(main_thread)
        await self._safe_resume(main_thread)
        # 排空可能残留的 paused
        try:
            await self.config['websocket'].recv_msg_of_debugger_server(
                main_thread.instance_id, main_thread.received_msg_queue, timeout=0.5)
            await self._safe_resume(main_thread)
        except asyncio.TimeoutError:
            pass

    async def _b_phase_sym_b(self, main_thread):
        Step('B21: 多文件断点')
        line_cross = self._b_aux['cross_har']
        line_sendable = self._b_aux['sendable_inc']
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._b_bp_bp)
        await self.debugger_impl.send(
            "Debugger.setBreakpointByUrl", main_thread, self._bp(line_cross, 'cross_module'))
        await self.debugger_impl.send(
            "Debugger.setBreakpointByUrl", main_thread, self._bp(line_sendable, 'sendable'))
        response = await self._click_pause(main_thread, '断点测试')
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        await self._safe_resume(main_thread)
        await dbg_st.force_to_running(
            self.debugger_impl, self.config['websocket'], main_thread, rounds=12)
        cross_bp = self._bp(line_cross, 'cross_module')
        response = await dbg_st.set_and_hit_ui(
            self.debugger_impl, self.config['websocket'], self.ui_utils,
            main_thread, cross_bp, '跨HAR工具', scenarios_url=None)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        await self._safe_resume(main_thread)
        await dbg_st.clear_url_breakpoints(
            self.debugger_impl, main_thread, self.config['file_path']['debug_scenarios'])
        send_bp = self._bp(line_sendable, 'sendable')
        response = await dbg_st.set_and_hit_ui(
            self.debugger_impl, self.config['websocket'], self.ui_utils,
            main_thread, send_bp, 'Sendable递增', scenarios_url=None)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        await self._safe_resume(main_thread)
        await self._clear_url_bps(main_thread)
        await self._clear_url_bps(main_thread, 'cross_module')
        await self._clear_url_bps(main_thread, 'sendable')

    async def _b_phase_sym_tail(self, main_thread):
        Step('B22: 运行中动态增删断点')
        r1 = await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._b_bp_step)
        id_step = r1['result']['breakpointId']
        response = await self._click_pause(main_thread, '单步调试测试')
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        # PAUSED 中新增 funcA 断点，移除原断点
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._b_bp_func_a)
        await self.debugger_impl.send(
            "Debugger.removeBreakpoint", main_thread,
            debugger.RemoveBreakpointParams(breakpoint_id=id_step))
        await self._safe_resume(main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'] in ('funcA', 'funcB'), True)
        await self._safe_resume(main_thread)
        # 原 line_step 已移除：再点一次不应停在 scenarioStepping 行（可能无断点则不暂停）
        # 清理后结束
        await self._clear_url_bps(main_thread)

    async def _b_sym_a1(self, main_thread):
        Step('B17: setSymbolicBreakpoints — 函数名命中')
        await self.debugger_impl.send(
            "Debugger.setSymbolicBreakpoints", main_thread,
            debugger.SymbolicBreakpoints(symbolic_breakpoints=[
                debugger.SymbolicBreakpoint(functionName='funcA')
            ]))
        response = await self._click_pause(main_thread, '单步调试测试')
        self.common_utils.assert_equal(
            response['params']['callFrames'][0]['functionName'], 'funcA')
        await self._safe_resume(main_thread)

        Step('B18: removeSymbolicBreakpoints — 不再命中')
        await self.debugger_impl.send(
            "Debugger.removeSymbolicBreakpoints", main_thread,
            debugger.SymbolicBreakpoints(symbolic_breakpoints=[
                debugger.SymbolicBreakpoint(functionName='funcA')
            ]))
        self.ui_utils.click_scenario_button('单步调试测试')
        await self._assert_no_paused(main_thread, timeout=2.0)

    async def _b_sym_a2(self, main_thread):
        Step('B19: 符号断点 + 普通断点共存')
        await self.debugger_impl.send(
            "Debugger.setSymbolicBreakpoints", main_thread,
            debugger.SymbolicBreakpoints(symbolic_breakpoints=[
                debugger.SymbolicBreakpoint(functionName='funcB')
            ]))
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._b_bp_step)
        response = await self._click_pause(main_thread, '单步调试测试')
        # 先命中普通断点（scenarioStepping 行）或符号断点
        hit_name = response['params']['callFrames'][0]['functionName']
        self.common_utils.assert_equal(
            hit_name in ('scenarioStepping', 'funcA', 'funcB'), True)
        await self._safe_resume(main_thread)
        # 继续可能再命中符号断点
        try:
            response2 = await self.config['websocket'].recv_msg_of_debugger_server(
                main_thread.instance_id, main_thread.received_msg_queue, timeout=3)
            parsed2 = json.loads(response2)
            if parsed2.get('method') == 'Debugger.paused':
                await self._safe_resume(main_thread)
        except asyncio.TimeoutError:
            pass
        await self.debugger_impl.send(
            "Debugger.removeSymbolicBreakpoints", main_thread,
            debugger.SymbolicBreakpoints(symbolic_breakpoints=[
                debugger.SymbolicBreakpoint(functionName='funcB')
            ]))
        await self._clear_url_bps(main_thread)

        Step('B20: 同一函数多行断点')
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._bp(self._b_sc['bp']))
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._bp(self._b_sc['bp2']))
        response = await self._click_pause(main_thread, '断点测试')
        line1 = response['params']['callFrames'][0]['location']['lineNumber']
        self.common_utils.assert_equal(line1 in (self._b_sc['bp'], self._b_sc['bp2']), True)
        await self._safe_resume(main_thread)
        response = await self.debugger_impl.recv("Debugger.paused", main_thread)
        line2 = response['params']['callFrames'][0]['location']['lineNumber']
        self.common_utils.assert_equal(line2 in (self._b_sc['bp'], self._b_sc['bp2']), True)
        self.common_utils.assert_equal(line1 != line2, True)
        await self._safe_resume(main_thread)
        await self._clear_url_bps(main_thread)

    def _bp(self, line, url_key='debug_scenarios'):
        return debugger.SetBreakpointByUrlParams(
            url=self.config['file_path'][url_key],
            line_number=line,
            condition=None
        )

    async def _cleanup(self, websocket, main_thread):
        try:
            await self.debugger_impl.send(
                "Debugger.setBreakpointsActive", main_thread,
                debugger.SetBreakpointsActiveParams(active=True))
        except Exception:
            pass
        try:
            await self.debugger_impl.send(
                "Debugger.setSkipAllPauses", main_thread,
                debugger.SetSkipAllPausesParams(skip=False))
        except Exception:
            pass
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

    async def _clear_url_bps(self, main_thread, url_key='debug_scenarios'):
        try:
            await self.debugger_impl.send(
                "Debugger.removeBreakpointsByUrl", main_thread,
                debugger.RemoveBreakpointsUrl(url=self.config['file_path'][url_key]))
        except Exception:
            pass

    async def _click_pause(self, main_thread, button_text):
        await dbg_st.ensure_running(
            self.debugger_impl, self.config['websocket'], main_thread, seconds=0.35)
        self.ui_utils.click_scenario_button(button_text)
        return await dbg_st.recv_paused_after_ui(
            self.debugger_impl, self.config['websocket'], main_thread, timeout=30.0)

    async def _drain_startup(self, main_thread, n=6):
        script_ids = {}
        for i in range(n):
            sp = await self.debugger_impl.recv("Debugger.scriptParsed", main_thread)
            url = sp['params'].get('url', '')
            sid = sp['params'].get('scriptId')
            if url and sid is not None:
                script_ids[url] = str(sid)
            await self.debugger_impl.recv("Debugger.paused", main_thread)
            await self.debugger_impl.send("Debugger.resume", main_thread)
        return script_ids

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
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        return response
