#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""docs/03 条件断点 — A/B 维度（A01–A08、B01–B05）；C–H 待扩展。"""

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
import cond_breakpoint as cond_bp


class test_conditional_breakpoint_verify(TestCase):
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
                'debug_scenarios': 'entry|entry|1.0.0|src/main/ets/debug/DebugScenarios.ts',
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
        self._scenarios_url = self.config['file_path']['debug_scenarios']
        self._line_loop = sc['cond_loop']
        self._line_short = sc['cond_loop_short']
        self._line_arith = sc['cond_arith']
        self._line_string = sc['cond_string']
        self.driver.log_info(
            f'03 cond lines: loop={self._line_loop} short={self._line_short} '
            f'arith={self._line_arith} string={self._line_string}'
        )

        await self._a_phase_basic(main_thread)
        await self._a_phase_short(main_thread)
        await self._a_phase_compare(main_thread)
        await self._b_phase_types(main_thread)
        await self._cleanup(websocket, main_thread)

    def _bp(self, line: int, condition: str | None = None):
        cond = None
        if condition is not None:
            cond = cond_bp.compile_condition(condition)
        return debugger.SetBreakpointByUrlParams(
            url=self._scenarios_url,
            line_number=line,
            condition=cond,
        )

    async def _clear_url_bps(self, main_thread):
        try:
            await self.debugger_impl.send(
                "Debugger.removeBreakpointsByUrl", main_thread,
                debugger.RemoveBreakpointsUrl(url=self._scenarios_url))
        except Exception:
            pass

    async def _safe_resume(self, main_thread):
        try:
            await self.debugger_impl.send("Debugger.resume", main_thread)
        except Exception:
            pass

    async def _assert_no_paused(self, main_thread, timeout=2.5):
        try:
            msg = await self.config['websocket'].recv_msg_of_debugger_server(
                main_thread.instance_id, main_thread.received_msg_queue, timeout=timeout)
            raise AssertionError(f'Unexpected debugger message: {msg}')
        except asyncio.TimeoutError:
            return

    async def _set_bp(self, main_thread, line: int, condition: str | None) -> None:
        """条件表达式须为紧凑形式（如 i==50），与 docs/11b CDP 示例一致。"""
        r = await self.debugger_impl.send(
            "Debugger.setBreakpointByUrl", main_thread, self._bp(line, condition))
        res = r.get("result") or {}
        if res.get("code") == 1:
            raise AssertionError(
                f'set cond bp line={line} expr={condition!r}: {res.get("message")}')
        if not (res.get("breakpointId") or res.get("locations")):
            loc = debugger.BreakLocationUrl(
                url=self._scenarios_url, line_number=line, column_number=0,
                condition=self._bp(line, condition).condition)
            r2 = await self.debugger_impl.send(
                "Debugger.getPossibleAndSetBreakpointsByUrl", main_thread,
                debugger.SetBreakpointsLocations(locations=[loc]))
            res2 = r2.get("result") or {}
            locs = res2.get("locations") or []
            if res2.get("code") == 1 or any(
                    (x.get("id") == "invalid") for x in locs):
                raise AssertionError(
                    f'set cond bp line={line} expr={condition!r}: {res2}')
        try:
            await self.debugger_impl.send(
                "Debugger.setBreakpointsActive", main_thread,
                debugger.SetBreakpointsActiveParams(active=True))
        except Exception:
            pass

    async def _count_paused(
        self,
        main_thread,
        *,
        line: int,
        condition: str | None,
        button: str,
        max_pauses: int = 120,
        idle_timeout: float = 4.0,
    ) -> int:
        await self._clear_url_bps(main_thread)
        await self._set_bp(main_thread, line, condition)
        await dbg_st.ensure_running(
            self.debugger_impl, self.config['websocket'], main_thread, seconds=0.35)
        self.ui_utils.click_scenario_button(button)
        count = 0
        while count < max_pauses:
            try:
                await asyncio.wait_for(
                    self.debugger_impl.recv("Debugger.paused", main_thread),
                    timeout=idle_timeout if count == 0 else 1.2,
                )
                count += 1
                await self._safe_resume(main_thread)
            except asyncio.TimeoutError:
                break
        return count

    async def _a_phase_basic(self, main_thread):
        Step('03-A01: 条件 i==50 → 命中 1 次（长循环）')
        n = await self._count_paused(
            main_thread, line=self._line_loop, condition='i==50',
            button='条件断点循环', max_pauses=3, idle_timeout=8.0)
        self.common_utils.assert_equal(n, 1)

        Step('03-A02: 条件 i==999 → 不命中')
        n = await self._count_paused(
            main_thread, line=self._line_loop, condition='i==999',
            button='条件断点循环', max_pauses=1, idle_timeout=5.0)
        self.common_utils.assert_equal(n, 0)

        Step('03-A08: i==50 命中后 resume 不再暂停')
        await self._clear_url_bps(main_thread)
        await self._set_bp(main_thread, self._line_loop, 'i==50')
        await dbg_st.ensure_running(
            self.debugger_impl, self.config['websocket'], main_thread, seconds=0.35)
        self.ui_utils.click_scenario_button('条件断点循环')
        await asyncio.wait_for(
            self.debugger_impl.recv("Debugger.paused", main_thread), timeout=10.0)
        await self._safe_resume(main_thread)
        await self._assert_no_paused(main_thread, timeout=6.0)
        await self._clear_url_bps(main_thread)

    async def _a_phase_short(self, main_thread):
        Step('03-A03: 条件 true → 每次迭代暂停（短循环 10 次）')
        n = await self._count_paused(
            main_thread, line=self._line_short, condition='true',
            button='条件断点短循环', max_pauses=12, idle_timeout=6.0)
        self.common_utils.assert_equal(n, 10)

        Step('03-A04: 条件 false → 不命中')
        n = await self._count_paused(
            main_thread, line=self._line_short, condition='false',
            button='条件断点短循环', max_pauses=1, idle_timeout=4.0)
        self.common_utils.assert_equal(n, 0)

        Step('03-A05: 条件 i（truthy）→ i=0 跳过，共 9 次')
        n = await self._count_paused(
            main_thread, line=self._line_short, condition='i',
            button='条件断点短循环', max_pauses=12, idle_timeout=6.0)
        self.common_utils.assert_equal(n, 9)

        Step('03-A06: 条件 0 → 永不暂停')
        n = await self._count_paused(
            main_thread, line=self._line_short, condition='0',
            button='条件断点短循环', max_pauses=1, idle_timeout=4.0)
        self.common_utils.assert_equal(n, 0)

    async def _a_phase_compare(self, main_thread):
        Step('03-A07: 无条件 vs 条件 i==5（短循环）')
        n_all = await self._count_paused(
            main_thread, line=self._line_short, condition=None,
            button='条件断点短循环', max_pauses=12, idle_timeout=6.0)
        self.common_utils.assert_equal(n_all, 10)
        n_cond = await self._count_paused(
            main_thread, line=self._line_short, condition='i==5',
            button='条件断点短循环', max_pauses=3, idle_timeout=6.0)
        self.common_utils.assert_equal(n_cond, 1)

    async def _b_phase_types(self, main_thread):
        Step('03-B01: number i==25 → 命中 1 次')
        n = await self._count_paused(
            main_thread, line=self._line_loop, condition='i==25',
            button='条件断点循环', max_pauses=3, idle_timeout=8.0)
        self.common_utils.assert_equal(n, 1)

        Step('03-B02: squared > 200 → i=15..24 共 10 次（算术循环）')
        n = await self._count_paused(
            main_thread, line=self._line_arith, condition='squared>200',
            button='条件断点算术循环', max_pauses=15, idle_timeout=8.0)
        self.common_utils.assert_equal(n, 10)

        Step('03-B03: i>40 && i<45 → 命中 4 次')
        n = await self._count_paused(
            main_thread, line=self._line_loop,
            condition='i>40&&i<45',
            button='条件断点循环', max_pauses=6, idle_timeout=10.0)
        self.common_utils.assert_equal(n, 4)

        Step("03-B04: item=='cherry' → 命中 1 次")
        n = await self._count_paused(
            main_thread, line=self._line_string,
            condition="item=='cherry'",
            button='条件断点字符串循环', max_pauses=3, idle_timeout=8.0)
        self.common_utils.assert_equal(n, 1)

        Step('03-B05: item.length>5 → banana/cherry/orange 共 3 次')
        n = await self._count_paused(
            main_thread, line=self._line_string, condition='item.length>5',
            button='条件断点字符串循环', max_pauses=5, idle_timeout=8.0)
        self.common_utils.assert_equal(n, 3)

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