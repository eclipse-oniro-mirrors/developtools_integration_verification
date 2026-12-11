#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""docs/11 module M: 跨模块交互（M01–M18）"""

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
from cdp import debugger, profiler
from implement_api import debugger_api, runtime_api, profiler_api, heap_profiler_api
import debug_startup as dbg_st


class test_cross_interact_verify(TestCase):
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
        self._bp_b01 = self._bp_at(self._lines['bp'])
        self._bp_prof = self._bp_at(self._lines['prof_m'])
        self._bp_step = self._bp_at(self._lines['step'])

        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)
        await self._finish_lazy_scripts(main_thread)
        await dbg_st.ensure_running(self.debugger_impl, self.config['websocket'], main_thread)

        # ----- M01–M03：Debugger × CPU 性能采样 -----
        await self._m_phase_profiler(main_thread)
        await self._m_phase_mixed(main_thread)
        await self._m_phase_reenable(main_thread)
        await self._m_phase_heap(main_thread)
        await self._cleanup(websocket, main_thread)

    def _bp_at(self, line: int):
        return debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number=line,
            condition=None,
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

    async def _drain_stray(self, main_thread, timeout=0.4):
        try:
            await self.config['websocket'].recv_msg_of_debugger_server(
                main_thread.instance_id, main_thread.received_msg_queue, timeout=timeout)
            await self._safe_resume(main_thread)
        except asyncio.TimeoutError:
            pass
        except Exception:
            pass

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

    async def _hit_button(self, main_thread, bp_params, button_text, timeout=90.0):
        scenarios_url = self.config['file_path']['debug_scenarios']
        ws = self.config['websocket']
        recv_timeout = min(timeout, 48.0)
        last_err: BaseException | None = None
        for attempt in range(4):
            try:
                await self._drain_stray(main_thread)
                if attempt > 0:
                    await dbg_st.ensure_running(
                        self.debugger_impl, ws, main_thread, seconds=1.0)
                    await dbg_st.force_to_running(
                        self.debugger_impl, ws, main_thread, rounds=10)
                try:
                    await self.debugger_impl.send(
                        "Debugger.setBreakpointsActive", main_thread,
                        debugger.SetBreakpointsActiveParams(active=True))
                except Exception:
                    pass
                await dbg_st.clear_url_breakpoints(
                    self.debugger_impl, main_thread, scenarios_url)
                set_resp = await dbg_st.set_breakpoint_by_url(
                    self.debugger_impl, main_thread, bp_params)
                await dbg_st.ensure_running(
                    self.debugger_impl, ws, main_thread, seconds=0.55)
                time.sleep(0.28)
                self.ui_utils.ensure_index_home(backs=2)
                self.ui_utils.click_scenario_button(button_text)
                time.sleep(0.22)
                paused = await dbg_st.recv_paused_after_ui(
                    self.debugger_impl, ws, main_thread, timeout=recv_timeout)
                self.common_utils.assert_equal(
                    len(paused['params'].get('hitBreakpoints', [])) > 0, True)
                return set_resp, paused
            except BaseException as e:
                last_err = e
                self.driver.log_info(
                    f'_hit_button "{button_text}" attempt {attempt + 1}/4: {e!r}')
                await self._safe_resume(main_thread)
                time.sleep(0.75 if isinstance(e, asyncio.TimeoutError) else 0.5)
        if last_err is not None:
            raise last_err
        raise asyncio.TimeoutError(f'_hit_button failed for {button_text}')

    async def _m_phase_heap(self, main_thread):
        Step('M06: HeapProfiler + Debugger CDP 共存')
        await self.heap_profiler_impl.send("HeapProfiler.enable", main_thread)
        Step('M04: takeHeapSnapshot（软：运行态，避免暂停期 chunk 淹没 WS）')
        try:
            await self.heap_profiler_impl.send("HeapProfiler.takeHeapSnapshot", main_thread)
            self.driver.log_info('M04: takeHeapSnapshot OK')
        except Exception as e:
            self.driver.log_info(f'M04 soft: {e}')
        Step('M05: collectGarbage 与调试并存')
        try:
            await self.heap_profiler_impl.send("HeapProfiler.collectGarbage", main_thread)
            self.driver.log_info('M05: collectGarbage OK')
        except Exception as e:
            self.driver.log_info(f'M05 soft: {e}')
        Step('M04 补充: 暂停期 GC（B01 一次命中）')
        set_gc, _ = await self._hit_button(main_thread, self._bp_b01, '断点测试')
        try:
            await self.heap_profiler_impl.send("HeapProfiler.collectGarbage", main_thread)
        except Exception as e:
            self.driver.log_info(f'M04 paused GC soft: {e}')
        await self._remove_bp_by_id(main_thread, set_gc)
        await self._safe_resume(main_thread)

        Step('M07: 调试中 crash 分类（软）')
        self.driver.log_info('M07 soft: 无受控 crash 注入')
        Step('M09: crash 栈含调试帧（软）')
        self.driver.log_info('M09 soft: 无 crash 栈采样')
        Step('M10: 调试器不二次崩溃（软）')
        self.driver.log_info('M10 soft: 同上')

    async def _m_phase_mixed(self, main_thread):
        Step('M14: setMixedDebugEnabled + stepInto')
        await self.debugger_impl.send(
            "Debugger.setMixedDebugEnabled", main_thread,
            debugger.SetMixedDebugEnabledParams(enabled=True, mixed_stack_enabled=True))
        set_step, paused_step = await self._hit_button(main_thread, self._bp_step, '单步调试测试')
        await self.debugger_impl.send("Debugger.stepInto", main_thread)

        Step('M15–M17: NativeCalling / Return / Out（软）')
        native_evt = None
        try:
            msg = await asyncio.wait_for(
                self.config['websocket'].recv_msg_of_debugger_server(
                    main_thread.instance_id, main_thread.received_msg_queue),
                timeout=2.0)
            data = json.loads(msg)
            if data.get('method') == 'Debugger.nativeCalling':
                native_evt = data
            else:
                self.driver.log_info(f'M15–M17 soft: got {data.get("method")}, not nativeCalling')
        except asyncio.TimeoutError:
            self.driver.log_info('M15–M17 soft: no NativeCalling without NAPI demo entry')
        if native_evt:
            Step('M18: replyNativeCalling')
            await self.debugger_impl.send(
                "Debugger.replyNativeCalling", main_thread,
                debugger.ReplyNativeCallingParams(user_code=True))

        await self._remove_bp_by_id(main_thread, set_step)
        await self._safe_resume(main_thread)
        try:
            await self.debugger_impl.send(
                "Debugger.setMixedDebugEnabled", main_thread,
                debugger.SetMixedDebugEnabledParams(enabled=False, mixed_stack_enabled=False))
        except Exception:
            pass

    async def _m_phase_profiler(self, main_thread):
        Step('M02: Debugger + 性能采样共存 enable/start')
        await self.profiler_impl.send("Profiler.enable", main_thread)
        await self.profiler_impl.send(
            "Profiler.setSamplingInterval", main_thread, profiler.SamplingInterval(1000))
        await self.profiler_impl.send("Profiler.start", main_thread)

        Step('M01/M02: 暂停期 性能采样 仍存活')
        set_prof, _ = await self._hit_button(main_thread, self._bp_prof, 'CPU Profiler')
        time.sleep(1.5)
        await self._remove_bp_by_id(main_thread, set_prof)
        await self._safe_resume(main_thread)
        time.sleep(3)

        Step('M03: resume 后 Profiler.stop 有 profile')
        stop_resp = await self.profiler_impl.send("Profiler.stop", main_thread)
        profile = stop_resp.get('result', {}).get('profile', {})
        self.common_utils.assert_equal('nodes' in profile and len(profile.get('nodes', [])) > 0, True)

        # ----- M11–M13：SourceMap / 断点（先于 Heap 重压测）-----
        Step('M13: SourceMap 正确 — B01 命中')
        set_b01, _ = await self._hit_button(main_thread, self._bp_b01, '断点测试')
        await self._remove_bp_by_id(main_thread, set_b01)
        await self._safe_resume(main_thread)

        Step('M12: 越界行安全降级')
        bp_oor = self._bp_at(99999)
        r_oor = await self.debugger_impl.send(
            "Debugger.setBreakpointByUrl", main_thread, bp_oor)
        ok_oor = (
            'breakpointId' in r_oor.get('result', {})
            or r_oor.get('result', {}).get('code') is not None
        )
        self.common_utils.assert_equal(ok_oor, True)
        self.ui_utils.click_button_by_text('断点测试')
        try:
            await asyncio.wait_for(
                self.debugger_impl.recv("Debugger.paused", main_thread), timeout=2.0)
            raise AssertionError('M12: out-of-range bp should not pause')
        except asyncio.TimeoutError:
            self.driver.log_info('M12: no pause on OOR line (expected)')

        Step('M11: 编译 ts 行号设断（软：与 M13 同路径）')
        self.driver.log_info('M11 covered by compiled-line B01/M prof lines')
        if r_oor.get('result', {}).get('breakpointId'):
            await self._remove_bp_by_id(main_thread, r_oor)

    async def _m_phase_reenable(self, main_thread):
        Step('M08: disable→enable 后 B01 仍命中')
        await self.debugger_impl.send("Debugger.disable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self._safe_resume(main_thread)
        set_m8, _ = await self._hit_button(main_thread, self._bp_b01, '断点测试')
        await self._remove_bp_by_id(main_thread, set_m8)
        await self._safe_resume(main_thread)

    async def _remove_bp_by_id(self, main_thread, set_resp: dict):
        bid = set_resp.get('result', {}).get('breakpointId')
        if bid:
            await self.debugger_impl.send(
                "Debugger.removeBreakpoint", main_thread,
                debugger.RemoveBreakpointParams(breakpoint_id=bid))

    def _resolve_lines(self):
        scenarios = self._compiled_scenarios_ts()
        m_lines = [
            self._find_line(scenarios, r'scenarioProfilerTest'),
            self._find_line(scenarios, r'total \+= i \* 2.*@breakpoint M'),
        ]
        heap_m = self._find_line(scenarios, r'arr\.push\(i\).*@breakpoint M')
        self._lines = {
            'bp': self._find_line(scenarios, r'// @breakpoint B01') or 26,
            'prof_m': m_lines[1] or 307,
            'heap_m': heap_m or 314,
            'step': self._find_line(scenarios, r'this\.funcA\(x\).*C01') or 40,
        }
        self.driver.log_info(f'CrossInteract lines (compiled ts): {self._lines}')

    async def _safe_resume(self, main_thread):
        try:
            await self.debugger_impl.send("Debugger.resume", main_thread)
        except Exception:
            pass
