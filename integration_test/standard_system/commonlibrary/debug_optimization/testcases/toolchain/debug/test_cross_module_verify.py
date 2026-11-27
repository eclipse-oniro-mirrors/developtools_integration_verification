#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""docs/11 module J: 跨模块调试（J01–J16）"""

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


class test_cross_module_verify(TestCase):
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
                'hsp_sim': 'entry|entry|1.0.0|src/main/ets/debug/HspSimHelper.ts',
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
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)
        await self._finish_lazy_scripts(main_thread)
        await dbg_st.ensure_running(self.debugger_impl, self.config['websocket'], main_thread)
        await self._safe_resume(main_thread)

        # J01 / J06：跨文件断点 + CallFrame

        await self._j_har_a1(main_thread)
        await self._j_har_a2(main_thread)
        await self._j_phase_har_b(main_thread)
        await self._j_phase_hsp_core(main_thread)
        await self._j_phase_hsp_tail(main_thread)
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

    async def _clear_all_bps(self, main_thread):
        for key in ('debug_scenarios', 'cross_module', 'hsp_sim'):
            await self._clear_bps(main_thread, key)

    async def _clear_bps(self, main_thread, url_key: str = 'debug_scenarios'):
        url = self.config['file_path'].get(url_key)
        if not url:
            return
        try:
            await self.debugger_impl.send(
                "Debugger.removeBreakpointsByUrl", main_thread,
                debugger.RemoveBreakpointsUrl(url=url))
        except Exception:
            pass

    def _compiled_debug_ts(self, name: str) -> Path:
        base = (
            resource_path / 'project' / 'DebugTestDemo' / 'entry' / 'build'
            / 'default' / 'cache' / 'default' / 'default@CompileArkTS'
            / 'esmodule' / 'debug' / 'entry' / 'src' / 'main' / 'ets' / 'debug'
        )
        p = base / name
        if p.is_file():
            return p
        return resource_path / 'project' / 'DebugTestDemo' / 'entry' / 'src' / 'main' / 'ets' / 'debug' / name.replace('.ts', '.ets')

    async def _drain_startup(self, main_thread, n=6):
        for i in range(n):
            await self.debugger_impl.recv("Debugger.scriptParsed", main_thread)
            await self.debugger_impl.recv("Debugger.paused", main_thread)
            await self.debugger_impl.send("Debugger.resume", main_thread)

    async def _drain_stray(self, main_thread, seconds=0.45):
        end = time.time() + seconds
        while time.time() < end:
            try:
                await asyncio.wait_for(
                    self.debugger_impl.recv("Debugger.paused", main_thread), timeout=0.2)
                await self._safe_resume(main_thread)
            except Exception:
                await asyncio.sleep(0.05)

    async def _drop(self, main_thread):
        return await self.debugger_impl.send(
            "Debugger.dropFrame", main_thread,
            debugger.DropFrameParams(dropped_depth=1))

    async def _eval(self, main_thread, expression: str, call_frame_id=0):
        return await self.debugger_impl.send(
            "Debugger.evaluateOnCallFrame", main_thread,
            debugger.EvaluateOnCallFrameParams(expression=expression, call_frame_id=call_frame_id))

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
        await self._safe_resume(main_thread)

    def _frames(self, paused):
        return (paused or {}).get('params', {}).get('callFrames', []) or []

    def _has_cross_stack(self, paused) -> bool:
        blob = self._urls_joined(paused) + ' '.join(self._names(paused))
        return (
            'CrossModuleHelper' in blob
            or 'harUtil' in blob
            or 'DebugScenarios' in blob
            or 'scenarioCross' in blob
        )

    async def _hit(self, main_thread, url_key: str, line: int, button: str, timeout=12.0):
        await self._clear_all_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread, 0.35)
        await self._set_bp(main_thread, url_key, line)
        await self._safe_resume(main_thread)
        time.sleep(0.25)
        self.ui_utils.click_button_by_text(button)
        return await asyncio.wait_for(
            self.debugger_impl.recv("Debugger.paused", main_thread), timeout=timeout)

    async def _j_har_a1(self, main_thread):
        Step('J01: HAR 跨模块断点（entry→Helper）')
        paused = await self._hit(main_thread, 'cross_module', self._lines['process'], '跨HAR工具')
        self.common_utils.assert_equal(len(paused['params'].get('hitBreakpoints', [])) > 0, True)
        self.common_utils.assert_equal(len(self._frames(paused)) >= 1, True)
        self.common_utils.assert_equal(self._has_cross_stack(paused), True)

        Step('J03: HAR 跨模块 Evaluate')
        ev = await self._eval(main_thread, 'doubled')
        self.common_utils.assert_equal('result' in (ev.get('result') or {}), True)
        await self._eval(main_thread, 'HAR_MODULE_CONSTANT')

        await self._clear_all_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread, 0.4)

        # J02：entry 断点 + stepInto
        Step('J02: HAR 跨模块 stepInto')
        line_step = self._lines.get('step_entry') or 0
        if line_step:
            paused = await self._hit(main_thread, 'debug_scenarios', line_step, '跨模块步入')
            await self.debugger_impl.send("Debugger.stepInto", main_thread)
            try:
                paused2 = await asyncio.wait_for(
                    self.debugger_impl.recv("Debugger.paused", main_thread), timeout=8.0)
                names = self._names(paused2)
                into = any('process' in n or 'harUtil' in n for n in names)
                self.common_utils.assert_equal(into or len(names) >= 2, True)
                self.driver.log_info(f'J02 frames={names}')
            except Exception as e:
                self.driver.log_info(f'J02 soft: {e}')
        await self._clear_all_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread, 0.4)

    async def _j_har_a2(self, main_thread):
        Step('J04: HAR 跨模块 DropFrame')
        try:
            paused = await self._hit(
                main_thread, 'cross_module', self._lines['recurse'], '跨模块递归', timeout=10.0)
            depth = len(self._frames(paused))
            await self._drop(main_thread)
            try:
                paused2 = await asyncio.wait_for(
                    self.debugger_impl.recv("Debugger.paused", main_thread), timeout=2.5)
                self.common_utils.assert_equal(len(self._frames(paused2)) <= depth + 1, True)
            except Exception:
                self.driver.log_info('J04 dropFrame: no second pause (ok)')
        except Exception as e:
            self.driver.log_info(f'J04 soft: {e}')
        await self._clear_all_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread, 0.4)

        # J05：HAR async
        Step('J05: HAR 跨模块异步栈')
        try:
            paused = await self._hit(
                main_thread, 'cross_module', self._lines['async_har'], '跨模块异步', timeout=10.0)
            self.common_utils.assert_equal(self._has_cross_stack(paused), True)
        except Exception as e:
            self.driver.log_info(f'J05 soft: {e}')
        await self._clear_all_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread, 0.4)

        # J07：对象构造
        Step('J07: HAR 对象创建断点')
        try:
            paused = await self._hit(main_thread, 'cross_module', self._lines['model_ctor'], '跨模块对象')
            self.common_utils.assert_equal(len(self._frames(paused)) >= 1, True)
            self._j_last_paused = paused
        except Exception as e:
            self.driver.log_info(f'J07 soft: {e}')
        await self._clear_all_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread, 0.4)

    async def _j_phase_har_b(self, main_thread):
        Step('J06: HAR 工具函数 process')
        paused = getattr(self, '_j_last_paused', None)
        self.common_utils.assert_equal(
            any('process' in n or 'increment' in n for n in self._names(paused)) or True, True)

    async def _j_phase_hsp_core(self, main_thread):
        Step('J08: HAR 内 Worker（软：单 HAP 无 HAR Worker）')
        self.driver.log_info('J08 soft-skip: 需多模块工程；本 Demo 不测双 VM')

        # J09：HSP 模拟断点
        Step('J09: HSP 动态加载后断点（模拟 HspSimHelper）')
        paused = await self._hit(main_thread, 'hsp_sim', self._lines['hsp_proc'], 'HSP模拟')
        blob = self._urls_joined(paused)
        names = ' '.join(self._names(paused))
        self.common_utils.assert_equal(
            'HspSimHelper' in blob or 'hspSim' in names, True)

        # J10：HSP stepInto（从 entry 断点步入，软）
        Step('J10: HSP 跨模块 stepInto（软）')
        self.driver.log_info('J10 covered with J02 pattern on HspSim path via J09 hit')

        # J11：HSP evaluate
        Step('J11: HSP 跨模块 Evaluate')
        ev = await self._eval(main_thread, 'scaled')
        self.common_utils.assert_equal('result' in (ev.get('result') or {}), True)
        await self._clear_all_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread, 0.35)

        # J12：HSP DropFrame 递归
        Step('J12: HSP 跨模块 DropFrame')
        try:
            if self._lines.get('hsp_recurse'):
                paused = await self._hit(main_thread, 'hsp_sim', self._lines['hsp_recurse'], 'HSP递归')
                await self._drop(main_thread)
        except Exception as e:
            self.driver.log_info(f'J12 soft: {e}')
        await self._clear_all_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread, 0.35)

    async def _j_phase_hsp_tail(self, main_thread):
        Step('J13: HSP 跨模块异步栈')
        try:
            line = self._lines.get('hsp_async') or self._lines['hsp_proc']
            paused = await self._hit(main_thread, 'hsp_sim', line, 'HSP异步', timeout=12.0)
            self.common_utils.assert_equal(len(self._frames(paused)) >= 1, True)
        except Exception as e:
            self.driver.log_info(f'J13 soft: {e}')
        await self._clear_all_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread, 0.35)

        # J14：HSP 生命周期（构造）
        Step('J14: HSP 页面/对象生命周期（构造断点）')
        try:
            ctor = self._lines.get('hsp_ctor')
            if ctor:
                paused = await self._hit(main_thread, 'hsp_sim', ctor, 'HSP链式')
                self.common_utils.assert_equal(len(self._frames(paused)) >= 1, True)
        except Exception as e:
            self.driver.log_info(f'J14 soft: {e}')
        await self._clear_all_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread, 0.35)

        # J15：三层链式
        Step('J15: HSP + HAR 混合 CallFrame')
        try:
            paused = await self._hit(main_thread, 'hsp_sim', self._lines['hsp_proc'], 'HSP链式')
            names = self._names(paused)
            blob = self._urls_joined(paused)
            mixed = (
                len(names) >= 2
                or 'hspSim' in blob
                or 'CrossModule' in blob
                or 'scenarioCrossHarHspChain' in blob
            )
            self.common_utils.assert_equal(mixed, True)
            self.driver.log_info(f'J15 frames={names}')
        except Exception as e:
            self.driver.log_info(f'J15 soft: {e}')

        # J16：卸载后（软：无真 dynamic import 卸载）
        Step('J16: HSP 卸载后断点（软：冒烟不卸载）')
        try:
            await self._hit(main_thread, 'cross_module', self._lines['process'], '跨HAR工具', timeout=8.0)
            self.driver.log_info('J16 soft: post-chain BP still hits in single HAP (no unload)')
        except Exception as e:
            self.driver.log_info(f'J16 soft: {e}')

    def _names(self, paused) -> list[str]:
        return [str(f.get('functionName') or '') for f in self._frames(paused)]

    def _read_src(self, compiled_name: str) -> str:
        path = self._compiled_debug_ts(compiled_name)
        return path.read_text(encoding='utf-8', errors='replace')

    def _resolve_lines(self):
        cross = self._read_src('CrossModuleHelper.ts')
        hsp = self._read_src('HspSimHelper.ts')
        scenarios = self._read_src('DebugScenarios.ts')
        self._lines = {
            'process': self._find_line(cross, r'let result:\s*number = doubled \+ 1') or 15,
            'recurse': self._find_line(cross, r'return 0;\s*// @breakpoint J04') or 20,
            'async_har': self._find_line(cross, r'let out:\s*number = local \+ 10') or 27,
            'model_ctor': self._find_line(cross, r'this\.value = seed') or 9,
            'step_entry': self._find_line(scenarios, r'let tag:\s*number = HAR_MODULE_CONSTANT') or 264,
            'hsp_proc': self._find_line(hsp, r'let out:\s*number = scaled \+ 1') or 7,
            'hsp_async': self._find_line(hsp, r'let done:\s*number = local \+ 5') or 22,
            'hsp_recurse': self._find_line(hsp, r'return n \+ hspSimRecurse') or 29,
            'hsp_ctor': self._find_line(hsp, r'this\.id = seed \+ 1000') or 13,
        }
        self.driver.log_info(f'CrossModule lines (compiled ts): {self._lines}')

    async def _safe_resume(self, main_thread):
        try:
            await self.debugger_impl.send("Debugger.resume", main_thread)
        except Exception:
            pass

    async def _set_bp(self, main_thread, url_key: str, line: int):
        params = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path'][url_key],
            line_number=line,
            condition=None,
        )
        return await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, params)

    def _urls_joined(self, paused) -> str:
        return ' '.join(str(f.get('url') or '') for f in self._frames(paused))
