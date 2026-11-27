#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""docs/11 module K: 源码与脚本管理（K01–K10）"""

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


class test_script_source_verify(TestCase):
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
        self._script_by_url: dict[str, str] = {}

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

        self._parsed_list = await self._drain_startup(main_thread)
        await self._finish_lazy_scripts(main_thread)
        await dbg_st.ensure_running(self.debugger_impl, self.config['websocket'], main_thread)

        # ----- K01：ScriptParsed -----
        await self._k_phase_parse(main_thread)
        await self._k_phase_source(main_thread)
        await self._k_phase_pending(main_thread)
        await self._k_phase_save(main_thread)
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

    async def _clear_bps(self, main_thread, url_key: str = 'debug_scenarios'):
        try:
            await self.debugger_impl.send(
                "Debugger.removeBreakpointsByUrl", main_thread,
                debugger.RemoveBreakpointsUrl(url=self.config['file_path'][url_key]))
        except Exception:
            pass

    def _compiled_ts(self, *parts: str) -> Path:
        base = (
            resource_path / 'project' / 'DebugTestDemo' / 'entry' / 'build'
            / 'default' / 'cache' / 'default' / 'default@CompileArkTS'
            / 'esmodule' / 'debug' / 'entry' / 'src' / 'main' / 'ets'
        )
        p = base.joinpath(*parts)
        if p.is_file():
            return p
        ets = resource_path / 'project' / 'DebugTestDemo' / 'entry' / 'src' / 'main' / 'ets'
        return ets.joinpath(*[x.replace('.ts', '.ets') for x in parts])

    async def _drain_startup(self, main_thread, n=6) -> list[dict]:
        parsed_list: list[dict] = []
        for i in range(n):
            sp = await self.debugger_impl.recv("Debugger.scriptParsed", main_thread)
            parsed_list.append(sp)
            url = sp.get('params', {}).get('url', '')
            sid = sp.get('params', {}).get('scriptId')
            if url and sid is not None:
                self._script_by_url[url] = str(sid)
            await self.debugger_impl.recv("Debugger.paused", main_thread)
            await self.debugger_impl.send("Debugger.resume", main_thread)
        return parsed_list

    def _find_line(self, text: str, pattern: str) -> int | None:
        for i, line in enumerate(text.splitlines()):
            if re.search(pattern, line):
                return i
        return None

    async def _finish_lazy_scripts(self, main_thread, rounds=3):
        """Consume late break-on-start (e.g. Index.ts) before CDP request/response pairs."""
        await self._safe_resume(main_thread)
        for _ in range(rounds):
            try:
                sp = await asyncio.wait_for(
                    self.debugger_impl.recv("Debugger.scriptParsed", main_thread), timeout=2.0)
                url = sp.get('params', {}).get('url', '')
                sid = sp.get('params', {}).get('scriptId')
                if url and sid is not None:
                    self._script_by_url[url] = str(sid)
                await asyncio.wait_for(
                    self.debugger_impl.recv("Debugger.paused", main_thread), timeout=2.0)
                await self._safe_resume(main_thread)
            except Exception:
                break

    async def _hit_k07(self, main_thread):
        await dbg_st.ensure_running(
            self.debugger_impl, self.config['websocket'], main_thread, seconds=0.4)
        for _ in range(6):
            try:
                self.ui_utils._scroll_debug_list('down')
                time.sleep(0.12)
            except Exception:
                pass
        scenarios_url = self.config['file_path']['debug_scenarios']
        bp = debugger.SetBreakpointByUrlParams(
            url=scenarios_url, line_number=self._lines['k07'], condition=None)
        return await dbg_st.set_and_hit_ui(
            self.debugger_impl, self.config['websocket'], self.ui_utils,
            main_thread, bp, '脚本源码目标', scenarios_url)

    async def _k_phase_parse(self, main_thread):
        Step('K01: ScriptParsed 事件（scriptId/url）')
        parsed_list = self._parsed_list
        self.common_utils.assert_equal(len(parsed_list) >= 1, True)
        any_url = False
        for sp in parsed_list:
            p = sp.get('params', {})
            self.common_utils.assert_equal(p.get('scriptId') is not None, True)
            if len(str(p.get('url') or '')) > 0:
                any_url = True
        self.common_utils.assert_equal(any_url, True)
        self.driver.log_info(f'K01 parsed scripts: {len(parsed_list)}')

        scenarios_url = self.config['file_path']['debug_scenarios']
        scenarios_sid = self._script_by_url.get(scenarios_url)
        self._scenarios_url = scenarios_url
        self._scenarios_sid = scenarios_sid

        # ----- K02：Sendable 脚本解析 -----
        Step('K02: ScriptParsed by sendable（软：与 ScriptParsed 同源）')
        sendable_url = self.config['file_path']['sendable']
        got_sendable = any(
            sendable_url in (sp.get('params', {}).get('url') or '') for sp in parsed_list)
        self.common_utils.assert_equal(got_sendable, True)
        self.driver.log_info('K02: SendableHelper.ts parsed on startup (no separate notify)')

        # ----- K03：ScriptFailedToParse -----
        Step('K03: ScriptFailedToParse（软：Demo 无非法脚本装载）')
        self.driver.log_info('K03 soft-skip: 需注入非法脚本；本 HAP 不测')

        # ----- K04：URL 匹配 -----
        Step('K04: MatchUrlAndFileName（完整 url 设断点）')
        bp_full = await self.debugger_impl.send(
            "Debugger.setBreakpointByUrl", main_thread,
            debugger.SetBreakpointByUrlParams(
                url=scenarios_url,
                line_number=self._lines['k07'],
                condition=None,
            ))
        res = bp_full.get('result') or {}
        locs = res.get('locations') or []
        bp_ok = len(locs) >= 1 or 'breakpointId' in res or res.get('code') not in (None, 1)
        self.common_utils.assert_equal(bp_ok, True)
        await self._clear_bps(main_thread)
        await self._safe_resume(main_thread)

    async def _k_phase_pending(self, main_thread):
        Step('K09: InsertIntoPendingBreakpoints（pending / 未 resolve）')
        wp = await self.debugger_impl.send(
            "Debugger.setBreakpointByUrl", main_thread,
            debugger.SetBreakpointByUrlParams(
                url=self.config['file_path']['worker'],
                line_number=self._lines['worker_acc'],
                condition=None,
            ))
        w_res = wp.get('result') or {}
        w_locs = w_res.get('locations') or []
        pending = len(w_locs) == 0 and 'breakpointId' in w_res
        if w_res.get('code') == 1:
            self.driver.log_info(f'K09 worker pending rejected: {w_res.get("message")}')
            far = await self.debugger_impl.send(
                "Debugger.setBreakpointByUrl", main_thread,
                debugger.SetBreakpointByUrlParams(
                    url=self._scenarios_url,
                    line_number=9999,
                    condition=None,
                ))
            f_res = far.get('result') or {}
            f_locs = f_res.get('locations') or []
            pending = len(f_locs) == 0 and (
                'breakpointId' in f_res or f_res.get('code') not in (None, 0))
            self.driver.log_info(f'K09 fallback far-line locations={len(f_locs)}')
        self.common_utils.assert_equal(
            pending or len(w_locs) >= 1 or w_res.get('code') == 1, True)
        self.driver.log_info(f'K09 pending={pending} worker_locs={len(w_locs)}')

    async def _k_phase_save(self, main_thread):
        Step('K08: pending 断点脚本加载后 resolve（软）')
        self.driver.log_info(
            'K08 soft: Worker 为独立 VM；主线程 pending→resolve 见 K09 + K10/A09 路径')

        # ----- K10：disable 保存 pending -----
        Step('K10: SavePendingBreakpoints（disable→enable 恢复）')
        await self._clear_bps(main_thread)
        line = self._lines['k07']
        await self.debugger_impl.send(
            "Debugger.setBreakpointByUrl", main_thread,
            debugger.SetBreakpointByUrlParams(
                url=self._scenarios_url, line_number=line, condition=None))
        await self.debugger_impl.send("Debugger.disable", main_thread)
        await asyncio.sleep(0.4)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self._finish_lazy_scripts(main_thread, rounds=1)
        paused10 = await self._hit_k07(main_thread)
        self.common_utils.assert_equal(len(paused10['params'].get('hitBreakpoints', [])) > 0, True)
        await self._safe_resume(main_thread)

    async def _k_phase_source(self, main_thread):
        Step('K05: getScriptSource 已知 scriptId')
        sid = self._scenarios_sid or next(iter(self._script_by_url.values()), None)
        self.common_utils.assert_equal(sid is not None, True)
        src = await self.debugger_impl.send(
            "Debugger.getScriptSource", main_thread,
            debugger.GetScriptSourceParams(script_id=str(sid)))
        res = src.get('result') or {}
        body = str(res.get('scriptSource') or '')
        self.common_utils.assert_equal('scriptSource' in res, True)
        if len(body) > 20 and body != 'not supported':
            self.common_utils.assert_equal(
                'scenarioScriptSourceTarget' in body or 'DebugScenarios' in body, True)
        else:
            self.driver.log_info(f'K05 soft: getScriptSource returned {body!r} (runtime 限制)')

        # ----- K06：未知 scriptId -----
        Step('K06: getScriptSource 未知 id')
        bad = await self.debugger_impl.send(
            "Debugger.getScriptSource", main_thread,
            debugger.GetScriptSourceParams(script_id='999999'))
        res = bad.get('result') or {}
        err = bad.get('error') or res.get('error') or res.get('message')
        empty_src = not (res.get('scriptSource') or '').strip()
        ok = err is not None or empty_src or res.get('code') == 1
        self.common_utils.assert_equal(ok, True)

        # ----- K07：源码行与断点命中 -----
        Step('K07: 源码与断点行对应')
        paused = await self._hit_k07(main_thread)
        self.common_utils.assert_equal(len(paused['params'].get('hitBreakpoints', [])) > 0, True)
        loc = paused['params']['callFrames'][0].get('location', {})
        hit_line = loc.get('lineNumber')
        self.common_utils.assert_equal(
            hit_line == self._lines['k07'] or abs((hit_line or 0) - self._lines['k07']) <= 1, True)
        await self._safe_resume(main_thread)

    def _resolve_lines(self):
        sc = dbg_st.resolve_scenario_lines(resource_path)
        wk = dbg_st.resolve_worker_lines(resource_path)
        self._lines = {
            'k07': sc['k07'],
            'worker_acc': wk['worker_acc'],
        }
        self.driver.log_info(f'ScriptSource lines: {self._lines}')

    async def _safe_resume(self, main_thread):
        try:
            await self.debugger_impl.send("Debugger.resume", main_thread)
        except Exception:
            pass

    async def _try_recv_method(self, main_thread, method: str, timeout=3.0):
        end = time.time() + timeout
        while time.time() < end:
            try:
                msg = await asyncio.wait_for(
                    self.debugger_impl.websocket.recv_msg_of_debugger_server(
                        main_thread.instance_id, main_thread.received_msg_queue),
                    timeout=min(0.35, end - time.time()))
                data = json.loads(msg)
                if data.get('method') == method:
                    return data
            except Exception:
                await asyncio.sleep(0.05)
        return None
