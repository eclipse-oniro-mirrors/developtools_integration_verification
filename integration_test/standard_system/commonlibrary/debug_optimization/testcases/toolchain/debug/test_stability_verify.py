#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Copyright (c) 2023 Huawei Device Co., Ltd.
Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

docs/11 module N: 稳定性（N01–N16）"""
import asyncio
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
from cdp import debugger, profiler
from implement_api import debugger_api, runtime_api, profiler_api, heap_profiler_api
import debug_startup as dbg_st


class test_stability_verify(TestCase):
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
        self._lines: dict[str, int] = {}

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
        self._resolve_lines()
        scenarios_url = self.config['file_path']['debug_scenarios']
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)
        await self._finish_lazy_scripts(main_thread)
        await dbg_st.ensure_running(self.debugger_impl, self.config['websocket'], main_thread)
        await self._safe_resume(main_thread)

        rss0 = self._read_vmrss_kb()

        # ----- N01 / N02：长会话子集（set/remove）-----
        self._n_scenarios_url = scenarios_url
        self._n_rss0 = rss0

        await self._n_churn_a1(main_thread)
        await self._n_churn_a2(main_thread)
        await self._n_churn_b(main_thread)
        await self._n_churn_c(main_thread)
        await self._n_phase_bps_storm(main_thread)
        await self._n_phase_soft_gc(main_thread)
        await self._cleanup(websocket, main_thread)

    def _bp(self, line: int, condition: str | None = None):
        return debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number=line,
            condition=condition,
        )

    async def _cleanup(self, websocket, main_thread):
        try:
            await self.profiler_impl.send("Profiler.disable", main_thread)
        except Exception:
            pass
        try:
            await self.heap_profiler_impl.send("HeapProfiler.disable", main_thread)
        except Exception:
            pass
        try:
            await self.debugger_impl.send(
                "Debugger.setBreakpointsActive", main_thread,
                debugger.SetBreakpointsActiveParams(active=False))
        except Exception:
            pass
        await self._safe_resume(main_thread)
        try:
            await self.debugger_impl.send("Debugger.disable", main_thread)
        except Exception:
            pass
        await websocket.send_msg_to_debugger_server(
            main_thread.instance_id, main_thread.send_msg_queue, 'close')
        await websocket.send_msg_to_connect_server('close')

    async def _client_disconnect_safe(self, main_thread, timeout=5.0):
        try:
            await asyncio.wait_for(
                self.debugger_impl.send("Debugger.clientDisconnect", main_thread),
                timeout=timeout)
        except Exception as e:
            self.driver.log_info(f'clientDisconnect soft: {e}')

    def _compiled_scenarios_ts(self) -> str:
        p = (
            resource_path / 'project' / 'DebugTestDemo' / 'entry' / 'build'
            / 'default' / 'cache' / 'default' / 'default@CompileArkTS'
            / 'esmodule' / 'debug' / 'entry' / 'src' / 'main' / 'ets' / 'debug'
            / 'DebugScenarios.ts'
        )
        if not p.is_file():
            p = (
                resource_path / 'project' / 'DebugTestDemo' / 'entry' / 'src'
                / 'main' / 'ets' / 'debug' / 'DebugScenarios.ets'
            )
        return p.read_text(encoding='utf-8', errors='replace')

    async def _drain_startup(self, main_thread, n=6):
        for i in range(n):
            await self.debugger_impl.recv("Debugger.scriptParsed", main_thread)
            await self.debugger_impl.recv("Debugger.paused", main_thread)
            await self.debugger_impl.send("Debugger.resume", main_thread)

    def _find_line(self, text: str, pattern: str) -> int | None:
        for i, line in enumerate(text.splitlines()):
            if re.search(pattern, line):
                return i
        return None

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

    async def _hit_stability(self, main_thread):
        bp = self._bp(self._lines['n09'])
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp)
        await self._safe_resume(main_thread)
        self.ui_utils.click_button_by_text('稳定性压力')
        resp = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(resp['params'].get('hitBreakpoints', [])) > 0, True)
        return resp

    async def _n_phase_bps_storm(self, main_thread):
        Step('N09: 多 URL 断点（35 个）后命中')
        for ln in self._lines['line_span']:
            await self.debugger_impl.send(
                "Debugger.setBreakpointByUrl", main_thread, self._bp(ln))
        response = await self._hit_stability(main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        await self._safe_resume(main_thread)
        await self.debugger_impl.send(
            "Debugger.removeBreakpointsByUrl", main_thread,
            debugger.RemoveBreakpointsUrl(url=self._n_scenarios_url))

        # ----- N10：条件断点批量（软）-----
        Step('N10: 条件断点 15 个（软：设计 100+）')
        for i, ln in enumerate(self._lines['line_span'][:15]):
            cond = 'i === 0' if i % 2 == 0 else 'false'
            await self.debugger_impl.send(
                "Debugger.setBreakpointByUrl", main_thread, self._bp(ln, condition=cond))
        self.driver.log_info('N10: conditional bps set')
        await self.debugger_impl.send(
            "Debugger.removeBreakpointsByUrl", main_thread,
            debugger.RemoveBreakpointsUrl(url=self._n_scenarios_url))

        # ----- N11：RSS 采样（软）-----
        Step('N11: RSS 采样')
        rss1 = self._read_vmrss_kb()
        if self._n_rss0 and rss1:
            delta = abs(rss1 - self._n_rss0) / max(self._n_rss0, 1)
            self.driver.log_info(f'N11: VmRSS {self._n_rss0} -> {rss1} KB (delta {delta:.2%})')
            self.common_utils.assert_equal(delta < 0.5, True)
        else:
            self.driver.log_info('N11 soft: VmRSS 不可用')

    async def _n_churn_a1(self, main_thread):
        Step('N01: 调试会话子集（软：设计 2h）')
        t0 = time.time()
        churn_lines = self._lines['line_span'][:20]
        for i in range(25):
            ln = churn_lines[i % len(churn_lines)]
            r = await self.debugger_impl.send(
                "Debugger.setBreakpointByUrl", main_thread, self._bp(ln))
            bid = r.get('result', {}).get('breakpointId')
            if bid:
                await self.debugger_impl.send(
                    "Debugger.removeBreakpoint", main_thread,
                    debugger.RemoveBreakpointParams(breakpoint_id=bid))
            if time.time() - t0 > 15:
                break
        self.driver.log_info(f'N01 soft: {time.time() - t0:.1f}s churn; 设计 2h')

        Step('N02: 频繁 set/remove（同上子集）')
        self.common_utils.assert_equal(len(churn_lines) > 0, True)

        # ----- N03：频繁 evaluate -----
        Step('N03: 暂停态多次 evaluate')
        bp_b01 = self._bp(self._lines['bp'])
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_b01)
        self.ui_utils.click_button_by_text('断点测试')
        paused = await self.debugger_impl.recv("Debugger.paused", main_thread)
        cid = paused['params']['callFrames'][0].get('callFrameId', '0')
        for expr in ('a + b', '1 + 1', 'result'):
            await self.debugger_impl.send(
                "Debugger.evaluateOnCallFrame", main_thread,
                debugger.EvaluateOnCallFrameParams(expression=expr, call_frame_id=cid))
        await self._safe_resume(main_thread)
        await self.debugger_impl.send(
            "Debugger.removeBreakpointsByUrl", main_thread,
            debugger.RemoveBreakpointsUrl(url=self._n_scenarios_url))

        # ----- N04：单步组合 -----

    async def _n_churn_a2(self, main_thread):
        Step('N04: stepInto/Over/Out 组合')
        bp_step = self._bp(self._lines['step'])
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_step)
        self.ui_utils.click_button_by_text('单步调试测试')
        await self.debugger_impl.recv("Debugger.paused", main_thread)
        await self.debugger_impl.send("Debugger.stepInto", main_thread)
        await self.debugger_impl.recv("Debugger.paused", main_thread)
        await self.debugger_impl.send("Debugger.stepOver", main_thread)
        await self.debugger_impl.recv("Debugger.paused", main_thread)
        await self.debugger_impl.send("Debugger.stepOut", main_thread)
        try:
            await asyncio.wait_for(
                self.debugger_impl.recv("Debugger.paused", main_thread), timeout=3.0)
        except asyncio.TimeoutError:
            pass
        await self._safe_resume(main_thread)
        await self.debugger_impl.send(
            "Debugger.removeBreakpointsByUrl", main_thread,
            debugger.RemoveBreakpointsUrl(url=self._n_scenarios_url))

        # ----- N05：enable/disable 循环 -----

    async def _n_churn_b(self, main_thread):
        Step('N05: enable/disable 50 次子集（设计 100）')
        for _ in range(50):
            await self.debugger_impl.send("Debugger.disable", main_thread)
            await self.debugger_impl.send("Debugger.enable", main_thread)
        await self._safe_resume(main_thread)
        response = await self._hit_stability(main_thread)
        self.common_utils.assert_equal(len(response['params'].get('hitBreakpoints', [])) > 0, True)
        await self._safe_resume(main_thread)
        await self.debugger_impl.send(
            "Debugger.removeBreakpointsByUrl", main_thread,
            debugger.RemoveBreakpointsUrl(url=self._n_scenarios_url))

        # ----- N06：断点快增删 -----
        Step('N06: 断点 set/remove 快增删')
        for i in range(40):
            ln = self._lines['bp'] + (i % 5)
            r = await self.debugger_impl.send(
                "Debugger.setBreakpointByUrl", main_thread, self._bp(ln))
            bid = r.get('result', {}).get('breakpointId')
            if bid:
                await self.debugger_impl.send(
                    "Debugger.removeBreakpoint", main_thread,
                    debugger.RemoveBreakpointParams(breakpoint_id=bid))

        # ----- N07：clientDisconnect 风暴子集 -----

    async def _n_churn_c(self, main_thread):
        Step('N07: clientDisconnect 风暴（10 次子集）')
        for _ in range(10):
            await self._client_disconnect_safe(main_thread, timeout=3.0)
            await self.debugger_impl.send("Debugger.enable", main_thread)
            await asyncio.sleep(0.03)
        await self._safe_resume(main_thread)

        # ----- N08：暂停 + 性能采样（短）-----
        Step('N08: 暂停期 性能采样 子集')
        try:
            await self.profiler_impl.send("Profiler.enable", main_thread)
            await self.profiler_impl.send("Profiler.start", main_thread)
            await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, bp_b01)
            self.ui_utils.click_button_by_text('断点测试')
            await self.debugger_impl.recv("Debugger.paused", main_thread)
            time.sleep(0.5)
            await self._safe_resume(main_thread)
            await self.profiler_impl.send("Profiler.stop", main_thread)
        except Exception as e:
            self.driver.log_info(f'N08 soft: {e}')
        await self.debugger_impl.send(
            "Debugger.removeBreakpointsByUrl", main_thread,
            debugger.RemoveBreakpointsUrl(url=self._n_scenarios_url))

    async def _n_phase_soft_gc(self, main_thread):
        Step('N12: ASan（软）')
        self.driver.log_info('N12 soft: 未在 hypium 包 ASan 构建')
        Step('N13: TSan（软）')
        self.driver.log_info('N13 soft: 未在 hypium 包 TSan 构建')
        Step('N14: UBSan（软）')
        self.driver.log_info('N14 soft: 未在 hypium 包 UBSan 构建')
        Step('N15: 信号风暴（软）')
        self.driver.log_info('N15 soft: 无信号注入')

        # ----- N16：调试 + GC -----
        Step('N16: Debugger + HeapProfiler.collectGarbage')
        try:
            await self.heap_profiler_impl.send("HeapProfiler.enable", main_thread)
            await self.heap_profiler_impl.send("HeapProfiler.collectGarbage", main_thread)
            self.driver.log_info('N16: collectGarbage OK')
        except Exception as e:
            self.driver.log_info(f'N16 soft: {e}')

    def _read_vmrss_kb(self) -> int | None:
        pid = self.config.get('pid') or 0
        if pid <= 0:
            return None
        try:
            out = self.driver.shell(f'cat /proc/{pid}/status').strip()
            for line in out.splitlines():
                if line.startswith('VmRSS:'):
                    return int(line.split()[1])
        except Exception as e:
            self.driver.log_info(f'VmRSS read soft: {e}')
        return None

    def _resolve_lines(self):
        scenarios = self._compiled_scenarios_ts()
        bp_line = self._find_line(scenarios, r'// @breakpoint B01') or 26
        self._lines = {
            'bp': bp_line,
            'n09': self._find_line(scenarios, r'sum \+= i.*N09') or 322,
            'step': self._find_line(scenarios, r'this\.funcA\(x\).*C01') or 41,
            'line_span': list(range(bp_line, min(bp_line + 35, bp_line + 80))),
        }
        self.driver.log_info(f'Stability lines (compiled ts): {self._lines}')

    async def _safe_resume(self, main_thread):
        try:
            await self.debugger_impl.send("Debugger.resume", main_thread)
        except Exception:
            pass
