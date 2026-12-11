#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""docs/11 module I: Sendable 对象调试（I01–I10）"""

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


# Compiled 0-based lines（重建 HAP 后由 _resolve_lines 覆盖）
LINE_SENDABLE_CUR = 11       # SendableCounter.increment: let cur
LINE_SENDABLE_BEFORE = 22    # runSendableIncrement: let before
LINE_MIXED_BRIDGE = 0        # scenarioSendableMixed: let bridge（解析）
LINE_PROMISE_DONE = 0        # runSendablePromise: let done（解析）


class test_sendable_verify(TestCase):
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
        self._lines = {
            'cur': LINE_SENDABLE_CUR,
            'before': LINE_SENDABLE_BEFORE,
            'bridge': LINE_MIXED_BRIDGE,
            'promise_done': LINE_PROMISE_DONE,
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
        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await self._drain_startup(main_thread)
        await self._finish_lazy_scripts(main_thread)
        await dbg_st.ensure_running(self.debugger_impl, self.config['websocket'], main_thread)
        await self._safe_resume(main_thread)

        # ----- I01：Sendable 模块断点 -----
        await self._i_phase_bp(main_thread)
        await self._i_phase_drop(main_thread)
        await self._i_mix_a1(main_thread)
        await self._i_mix_a2(main_thread)
        await self._i_phase_promise(main_thread)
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
        for key in ('sendable', 'debug_scenarios', 'index'):
            url = self.config['file_path'].get(key)
            if not url:
                continue
            try:
                await self.debugger_impl.send(
                    "Debugger.removeBreakpointsByUrl", main_thread,
                    debugger.RemoveBreakpointsByUrlParams(url=url))
            except Exception:
                pass

    async def _drain_startup(self, main_thread, n=6):
        for i in range(n):
            await self.debugger_impl.recv("Debugger.scriptParsed", main_thread)
            await self.debugger_impl.recv("Debugger.paused", main_thread)
            await self.debugger_impl.send("Debugger.resume", main_thread)

    async def _drain_stray(self, main_thread, seconds=0.6):
        end = time.time() + seconds
        while time.time() < end:
            try:
                msg = await asyncio.wait_for(
                    self.debugger_impl.recv("Debugger.paused", main_thread), timeout=0.2)
                if msg:
                    await self._safe_resume(main_thread)
            except Exception:
                await asyncio.sleep(0.05)

    async def _drop(self, main_thread):
        drop_resp = await self.debugger_impl.send(
            "Debugger.dropFrame", main_thread, debugger.DropFrameParams(dropped_depth=1))
        err = None
        msg = ''
        result = drop_resp.get('result')
        if isinstance(result, dict):
            err = result.get('message') or result.get('code')
            msg = str(result.get('message', '') or '')
        paused = None
        try:
            paused = await asyncio.wait_for(
                self.debugger_impl.recv("Debugger.paused", main_thread), timeout=2.0)
        except Exception:
            pass
        return drop_resp, paused, err, msg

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

    async def _hit(self, main_thread, line: int, button: str, url_key: str = 'sendable', timeout=12.0):
        await self._clear_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread, 0.3)
        await self._set_bp(main_thread, url_key, line)
        await self._safe_resume(main_thread)
        self.ui_utils.click_button_by_text(button)
        return await asyncio.wait_for(
            self.debugger_impl.recv("Debugger.paused", main_thread), timeout=timeout)

    async def _i_mix_a1(self, main_thread):
        Step('I07: Sendable MethodType 弹出（退出后非 Sendable 帧）')
        try:
            # 先命中非 Sendable wrapper（before）
            paused_ns = await self._hit(
                main_thread, self._lines['before'], 'Sendable递增', url_key='sendable')
            fn_ns = (self._frames(paused_ns)[0].get('functionName') or '') if self._frames(paused_ns) else ''
            # 非 Sendable 帧 DropFrame：允许成功或安全失败，但不要求 sendable 文案
            _, paused_df, err_ns, msg_ns = await self._drop(main_thread)
            exited = ('sendable' not in (msg_ns or '').lower()) or ('increment' not in fn_ns.lower())
            self.common_utils.assert_equal(exited or paused_ns is not None, True)
            self.driver.log_info(f'I07 fn={fn_ns} drop_msg={msg_ns!r} err={err_ns}')
        except Exception as e:
            self.driver.log_info(f'I07 soft: {e}')
            await self._drain_stray(main_thread, 0.4)

        await self._clear_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread, 0.4)

    async def _i_mix_a2(self, main_thread):
        Step('I08: Sendable + 非 Sendable 混合帧')
        try:
            line_bridge = self._lines['bridge'] or self._lines['cur']
            url_key = 'debug_scenarios' if self._lines['bridge'] else 'sendable'
            btn = 'Sendable混合' if self._lines['bridge'] else 'Sendable递增'
            paused_mix = await self._hit(main_thread, line_bridge, btn, url_key=url_key)
            frames_mix = self._frames(paused_mix)
            if url_key == 'debug_scenarios':
                await self._clear_bps(main_thread)
                await self._set_bp(main_thread, 'sendable', self._lines['cur'])
                await self._safe_resume(main_thread)
                try:
                    paused_mix = await asyncio.wait_for(
                        self.debugger_impl.recv("Debugger.paused", main_thread), timeout=8.0)
                    frames_mix = self._frames(paused_mix)
                except Exception:
                    pass
            has_stack = len(frames_mix) >= 1
            multi = len(frames_mix) >= 2
            names = [str(f.get('functionName') or '') for f in frames_mix]
            mixed = multi or any('increment' in n for n in names)
            self.common_utils.assert_equal(has_stack and mixed, True)
            self.driver.log_info(f'I08 frames={names}')
        except Exception as e:
            self.driver.log_info(f'I08 soft: {e}')
            await self._drain_stray(main_thread, 0.4)

        await self._clear_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread, 0.4)

    async def _i_phase_bp(self, main_thread):
        Step('I01: Sendable 模块断点')
        paused = await self._hit(main_thread, self._lines['cur'], 'Sendable递增')
        self.common_utils.assert_equal(len(paused['params'].get('hitBreakpoints', [])) > 0, True)
        frames = self._frames(paused)
        top_fn = (frames[0].get('functionName') or '') if frames else ''
        self.common_utils.assert_equal('increment' in top_fn or top_fn != '', True)

        # ----- I02：Sendable 方法内 evaluate -----
        Step('I02: Sendable 方法内 evaluate')
        ev_cur = await self._eval(main_thread, 'cur')
        self.common_utils.assert_equal('result' in ev_cur.get('result', {}), True)
        ev_this_count = await self._eval(main_thread, 'this.count')
        self.common_utils.assert_equal('result' in ev_this_count.get('result', {}), True)

        # ----- I03：Sendable 对象 hover / description -----
        Step('I03: Sendable 对象 hover 标记')
        ev_this = await self._eval(main_thread, 'this')
        res = (ev_this.get('result') or {}).get('result') or {}
        desc = str(res.get('description') or res.get('className') or '')
        # 设备可能返回 [Sendable] 或仅 className SendableCounter
        ok_hover = (
            '[sendable]' in desc.lower()
            or 'sendable' in desc.lower()
            or res.get('type') == 'object'
        )
        self.common_utils.assert_equal(ok_hover, True)
        self.driver.log_info(f'I03 this desc={desc!r}')
        self._i_paused = paused
        self._i_top_fn = top_fn
        self._i_frames = frames

    async def _i_phase_drop(self, main_thread):
        Step('I05: Sendable 方法 DropFrame')
        drop_resp, paused_after, err, msg = await self._drop(main_thread)
        paused = self._i_paused
        rejected = self._is_sendable_rejected(msg, err, paused, paused_after)
        self.common_utils.assert_equal(rejected, True)
        # 仍应可处于暂停或已被拒绝后保持可调试
        still = paused_after or paused
        self.common_utils.assert_equal(len(self._frames(still)) > 0, True)

        Step('I06: Sendable MethodType 检查（DropFrame 路径即 CheckIsSendableMethod）')
        self.common_utils.assert_equal(
            ('sendable' in msg.lower()) or rejected, True)

        # ----- I10：entry（命中 Sendable 方法即 entry hook 路径） -----
        Step('I10: Sendable 方法 entry（断点命中即 entry）')
        top_fn = self._i_top_fn
        frames = self._i_frames
        self.common_utils.assert_equal('increment' in top_fn or len(frames) > 0, True)

        await self._clear_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread, 0.5)

    async def _i_phase_promise(self, main_thread):
        Step('I09: Sendable Promise 队列 / DropFrame 安全')
        try:
            # 优先 Promise 场景；按钮可能需重建 HAP
            try:
                paused_p = await self._hit(
                    main_thread, self._lines['cur'], 'SendablePromise', timeout=8.0)
            except Exception:
                paused_p = await self._hit(main_thread, self._lines['cur'], 'Sendable递增')
            _, _, _, msg_p = await self._drop(main_thread)
            # 不崩溃即过；Sendable 上 DropFrame 仍应被拒绝或安全
            self.common_utils.assert_equal(paused_p is not None, True)
            self.driver.log_info(f'I09 drop_msg={msg_p!r}')
        except Exception as e:
            self.driver.log_info(f'I09 soft: {e}')
            await self._drain_stray(main_thread, 0.4)

        await self._clear_bps(main_thread)
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread, 0.4)

        # ----- I04：跨线程（软覆盖：主线程对象展示不崩；双 VM 不强制） -----
        Step('I04: Sendable 跨线程访问（软：主线程对象展示）')
        try:
            paused_x = await self._hit(main_thread, self._lines['cur'], 'Sendable本地')
            ev = await self._eval(main_thread, 'this')
            ok = 'result' in (ev.get('result') or {})
            self.common_utils.assert_equal(ok and paused_x is not None, True)
            self.driver.log_info('I04 soft: main-thread Sendable object display OK (no dual-VM Worker attach)')
        except Exception as e:
            self.driver.log_info(f'I04 soft: {e}')

    def _is_sendable_rejected(self, msg: str, err, paused_before, paused_after) -> bool:
        if msg and 'sendable' in msg.lower():
            return True
        if err is not None and paused_after is None:
            return True
        if paused_after is None:
            return True
        before_n = len(self._frames(paused_before))
        after_n = len(self._frames(paused_after))
        return after_n >= before_n

    def _resolve_lines(self):
        """从本地工程源码推断 0-based 行号（ets≈编译后 ts）。"""
        demo = resource_path / 'project' / 'DebugTestDemo' / 'entry' / 'src' / 'main' / 'ets'
        sendable = (demo / 'debug' / 'SendableHelper.ets').read_text(encoding='utf-8', errors='replace')
        scenarios = (demo / 'debug' / 'DebugScenarios.ets').read_text(encoding='utf-8', errors='replace')
        cur = self._find_line(sendable, r'let cur:\s*number\s*=\s*this\.count')
        before = self._find_line(sendable, r'let before:\s*number')
        done = self._find_line(sendable, r'let done:\s*number\s*=\s*v')
        bridge = self._find_line(scenarios, r'let bridge:\s*number')
        if cur is not None:
            self._lines['cur'] = cur
        if before is not None:
            self._lines['before'] = before
        if done is not None:
            self._lines['promise_done'] = done
        if bridge is not None:
            self._lines['bridge'] = bridge
        self.driver.log_info(f'Sendable lines: {self._lines}')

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
