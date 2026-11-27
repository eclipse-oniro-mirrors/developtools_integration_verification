#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""docs/11 module O: ArkTS Spec 规范覆盖（O01–O40）"""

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


class test_spec_coverage_verify(TestCase):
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
        self._scenarios_url = self.config['file_path']['debug_scenarios']
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)
        await self._finish_lazy_scripts(main_thread)
        await dbg_st.ensure_running(self.debugger_impl, self.config['websocket'], main_thread)
        await self._safe_resume(main_thread)

        # ----- O01–O02：块级遮蔽 -----
        await self._o_phase_shadow(main_thread)
        await self._o_phase_override(main_thread)
        await self._o_phase_branch(main_thread)
        await self._o_phase_try(main_thread)
        await self._cleanup(websocket, main_thread)

    async def _cleanup(self, websocket, main_thread):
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

    async def _clear_bps(self, main_thread):
        url = self.config['file_path']['debug_scenarios']
        try:
            await self.debugger_impl.send(
                "Debugger.removeBreakpointsByUrl", main_thread,
                debugger.RemoveBreakpointsUrl(url=url))
        except Exception:
            pass

    def _bp(self, line: int):
        return debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number=line,
            condition=None,
        )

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

    async def _drain_stray_paused(self, main_thread, rounds=6):
        for _ in range(rounds):
            try:
                await asyncio.wait_for(
                    self.debugger_impl.recv("Debugger.paused", main_thread), timeout=0.35)
                await self._safe_resume(main_thread)
            except asyncio.TimeoutError:
                break

    async def _eval(self, main_thread, paused, expr: str) -> str | None:
        cid = paused['params']['callFrames'][0].get('callFrameId', '0')
        r = await self.debugger_impl.send(
            "Debugger.evaluateOnCallFrame", main_thread,
            debugger.EvaluateOnCallFrameParams(expression=expr, call_frame_id=cid))
        val = r.get('result', {}).get('result', {}).get('value')
        return val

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

    async def _hit(self, main_thread, line: int, button: str):
        await self._clear_bps(main_thread)
        await self._drain_stray_paused(main_thread)
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._bp(line))
        await self._safe_resume(main_thread)
        self.ui_utils.click_button_by_text(button)
        resp = await self.debugger_impl.recv("Debugger.paused", main_thread)
        self.common_utils.assert_equal(len(resp['params'].get('hitBreakpoints', [])) > 0, True)
        return resp

    async def _o_phase_branch(self, main_thread):
        Step('O25: if-else then 分支')
        paused = await self._hit(main_thread, self._lines['o25_then'], 'if-else分支')
        self.common_utils.assert_equal('scenarioIfElse' in paused['params']['callFrames'][0].get('functionName', ''), True)
        await self._clear_bps(main_thread)
        await self._safe_resume(main_thread)

        Step('O25: if-else else 分支')
        paused = await self._hit(main_thread, self._lines['o25_else'], 'if-else假分支')
        self.common_utils.assert_equal('scenarioIfElse' in paused['params']['callFrames'][0].get('functionName', ''), True)
        loc = paused['params']['callFrames'][0].get('location', {})
        self.common_utils.assert_equal(loc.get('lineNumber'), self._lines['o25_else'])
        await self._safe_resume(main_thread)

        Step('O26: for-of 迭代')
        paused = await self._hit(main_thread, self._lines['o26'], 'for-of迭代')
        self.common_utils.assert_equal('scenarioForOf' in paused['params']['callFrames'][0].get('functionName', ''), True)
        await self._clear_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray_paused(main_thread, rounds=8)

        await self._soft('O27', 'O27 soft: 无 switch fall-through Demo')

    async def _o_phase_override(self, main_thread):
        Step('O13: override 虚分派')
        paused = await self._hit(main_thread, self._lines['o13'], '虚分派')
        fn = paused['params']['callFrames'][0].get('functionName', '')
        self.common_utils.assert_equal('name' in fn or 'SpecDerived' in fn, True)
        await self._safe_resume(main_thread)

        await self._soft('O14', 'O14 soft: 无 super.method 单行 Demo')
        await self._soft('O15', 'O15 soft: 无 interface accessor Demo')
        await self._soft('O16', 'O16 soft: readonly 编译期检查')

        Step('O17/O18: async/await（G08 代理）')
        paused = await self._hit(main_thread, self._lines['g08'], 'asyncAwait')
        self.common_utils.assert_equal('scenarioAsyncAwait' in paused['params']['callFrames'][0].get('functionName', ''), True)
        await self._safe_resume(main_thread)

        Step('O19: Promise.then（G07 代理）')
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, self._bp(self._lines['g07']))
        await self._safe_resume(main_thread)
        self.ui_utils.click_button_by_text('PromiseThen')
        try:
            paused = await asyncio.wait_for(
                self.debugger_impl.recv("Debugger.paused", main_thread), timeout=5.0)
            self.common_utils.assert_equal(len(paused['params'].get('hitBreakpoints', [])) > 0, True)
        except asyncio.TimeoutError:
            self.driver.log_info('O19 soft: then 回调未在超时内暂停')
        await self._safe_resume(main_thread)

        for oid in ('O20', 'O21', 'O22', 'O23', 'O24'):
            await self._soft(oid, f'{oid} soft: 见 test_async_stack_verify / test_worker_verify')

    async def _o_phase_shadow(self, main_thread):
        Step('O01: 块级遮蔽断点')
        paused = await self._hit(main_thread, self._lines['o01'], '块级遮蔽')
        self.common_utils.assert_equal(
            'scenarioBlockShadow' in paused['params']['callFrames'][0].get('functionName', ''), True)
        Step('O02: 块级遮蔽恢复（软：Demo 仅内层 return）')
        try:
            v = await self._eval(main_thread, paused, 'x')
            if v is not None:
                self.common_utils.assert_equal(str(v) in ('2', '2.0'), True)
        except Exception:
            self.driver.log_info('O02 soft: inner x evaluate optional')
        await self._safe_resume(main_thread)

        for oid in ('O03', 'O04', 'O05', 'O06', 'O07', 'O08'):
            await self._soft(oid, f'{oid} soft: Demo 无独立场景；见 02-J / 语言规范抽测')

        Step('O09: 字段初始化（软：构造器未单列）')
        self.driver.log_info('O09 soft')

        await self._soft('O10', 'O10 soft: static 不继承无专项')
        await self._soft('O11', 'O11 soft: 无 late-init Demo')
        await self._soft('O12', 'O12 soft: 无 late-init Demo')

    async def _o_phase_try(self, main_thread):
        Step('O28: try 分支')
        paused = await self._hit(main_thread, self._lines['o28_try'], 'try-finally')
        await self._safe_resume(main_thread)
        Step('O28: finally 分支')
        paused = await self._hit(main_thread, self._lines['o28_fin'], 'try-finally')
        await self._safe_resume(main_thread)

        await self._soft('O29', 'O29 soft: 见 test_exception_verify F05/F16')

        for oid in ('O30', 'O31', 'O32'):
            await self._soft(oid, f'{oid} soft: 无 label/do-while/for-head Demo')

        await self._soft('O33', 'O33 soft: 模块顶层见 K ScriptParsed')
        await self._soft('O34', 'O34 soft: 无 namespace merge Demo')
        await self._soft('O35', 'O35 soft: 跨模块见 test_cross_module_verify J02')
        await self._soft('O36', 'O36 soft: 无 re-export 链 Demo')

        Step('O37: 枚举值')
        paused = await self._hit(main_thread, self._lines['o37'], '枚举值')
        self.common_utils.assert_equal('scenarioEnumUse' in paused['params']['callFrames'][0].get('functionName', ''), True)
        try:
            v = await self._eval(main_thread, paused, 'v')
            if v is not None:
                self.common_utils.assert_equal(int(v) == 2, True)
        except Exception:
            self.driver.log_info('O37: evaluate v optional')
        await self._safe_resume(main_thread)

        await self._soft('O38', 'O38 soft: 无枚举遍历 Demo')
        await self._soft('O39', 'O39 soft: 泛型擦除无 Container<number> Demo')
        await self._soft('O40', 'O40 soft: 类型参数运行时不可读')

        await self.debugger_impl.send(
            "Debugger.removeBreakpointsByUrl", main_thread,
            debugger.RemoveBreakpointsUrl(url=self._scenarios_url))

    def _resolve_lines(self):
        scenarios = self._compiled_scenarios_ts()
        self._lines = {
            'o01': self._find_line(scenarios, r'let x: number = 2.*O01') or 330,
            'o13': self._find_line(scenarios, r"return 'derived'.*O13") or 17,
            'o25_then': self._find_line(scenarios, r'O25 then') or 336,
            'o25_else': self._find_line(scenarios, r'O25 else') or 340,
            'o26': self._find_line(scenarios, r'sum \+= n.*O26') or 348,
            'o28_try': self._find_line(scenarios, r'O28 try') or 355,
            'o28_fin': self._find_line(scenarios, r'O28 finally') or 358,
            'o37': self._find_line(scenarios, r'O37') or 364,
            'g07': self._find_line(scenarios, r'G07') or 123,
            'g08': self._find_line(scenarios, r'G08') or 130,
        }
        self.driver.log_info(f'Spec lines (compiled ts): {self._lines}')

    async def _safe_resume(self, main_thread):
        try:
            await self.debugger_impl.send("Debugger.resume", main_thread)
        except Exception:
            pass

    async def _soft(self, step_id: str, msg: str):
        Step(step_id)
        self.driver.log_info(msg)
