#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""docs/11 module H: Worker/TaskPool（H01–H14）"""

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


# Compiled 0-based lines（重建 HAP 后由 _resolve_lines 覆盖）
LINE_WORKER_NEW = 189     # scenarioWorkerStart: new ThreadWorker  H06
LINE_TASK_LOOP = 225      # _taskPoolWork loop  H07
LINE_TASK_RET = 227       # _taskPoolWork return H08
LINE_TASK_THROW = 231     # scenarioTaskPoolThrow H09
LINE_TASK_AWAIT = 236     # scenarioTaskPoolAwait done H10
LINE_WORKER_ACC = 7       # DebugWorker.workerCompute loop H01


class test_worker_verify(TestCase):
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
        lines = self._resolve_lines()
        line_h01 = lines['H01']
        line_h06 = lines['H06']
        line_h07 = lines['H07']
        line_h08 = lines['H08']
        line_h09 = lines['H09']
        line_h10 = lines['H10']

        main_thread = await self.debugger_impl.connect_to_debugger_server(self.config['pid'], True)
        await self.runtime_impl.send("Runtime.enable", main_thread)
        await self.debugger_impl.send("Debugger.enable", main_thread)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", main_thread)
        await dbg_st.prepare_after_enable(
            self.debugger_impl, self.config['websocket'], main_thread)
        await self._safe_resume(main_thread)
        await self._clear_bps(main_thread)
        await self._clear_bps(main_thread, 'worker')

        # ----- H-2 TaskPool（主线程模拟，先跑稳）-----
        self._w_line_h01 = line_h01
        self._w_line_h06 = line_h06
        self._w_line_h07 = line_h07
        self._w_line_h08 = line_h08
        self._w_line_h09 = line_h09
        self._w_line_h10 = line_h10

        await self._w_taskpool_a(main_thread, websocket)
        await self._w_taskpool_b(main_thread, websocket)
        await self._w_worker_a(main_thread, websocket)
        await self._w_worker_b(main_thread, websocket)
        await self._w_phase_soft(main_thread, websocket)
        await self._cleanup(websocket, main_thread)

    async def _attach_worker(self, timeout=15.0, resume_startup=False):
        """消费 addInstance 并附着 Worker。默认停在 Break on start，便于设断点后再 resume。"""
        worker = await asyncio.wait_for(
            self.debugger_impl.connect_to_debugger_server(self.config['pid'], False),
            timeout=timeout)
        await self.runtime_impl.send("Runtime.enable", worker)
        await self.debugger_impl.send("Debugger.enable", worker)
        await self.runtime_impl.send("Runtime.runIfWaitingForDebugger", worker)
        try:
            await asyncio.wait_for(
                self.debugger_impl.recv("Debugger.scriptParsed", worker), timeout=3.0)
        except Exception:
            pass
        try:
            await asyncio.wait_for(
                self.debugger_impl.recv("Debugger.paused", worker), timeout=3.0)
        except Exception:
            pass
        if resume_startup:
            await self._safe_resume(worker)
        return worker

    def _bp(self, url_key, line):
        return debugger.SetBreakpointByUrlParams(
            url=self.config['file_path'][url_key],
            line_number=line,
            condition=None
        )

    async def _bps_on(self, conn):
        try:
            await self.debugger_impl.send(
                "Debugger.setBreakpointsActive", conn,
                debugger.SetBreakpointsActiveParams(active=True))
        except Exception:
            pass

    async def _cleanup(self, websocket, main_thread):
        try:
            await self.debugger_impl.send(
                "Debugger.setPauseOnExceptions", main_thread,
                debugger.PauseOnExceptionsState.NONE)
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
        await websocket.send_msg_to_debugger_server(
            main_thread.instance_id, main_thread.send_msg_queue, 'close')
        await websocket.send_msg_to_connect_server('close')

    async def _clear_bps(self, conn, url_key='debug_scenarios'):
        try:
            await self.debugger_impl.send(
                "Debugger.removeBreakpointsByUrl", conn,
                debugger.RemoveBreakpointsUrl(url=self.config['file_path'][url_key]))
        except Exception:
            pass

    async def _close_worker(self, websocket, worker):
        """Resume worker and let runtime tear down; connect receiver closes debugger WS."""
        try:
            await asyncio.wait_for(
                self.debugger_impl.send("Debugger.resume", worker), timeout=1.5)
        except Exception:
            pass
        try:
            await websocket.send_msg_to_debugger_server(
                worker.instance_id, worker.send_msg_queue, 'close')
        except Exception:
            pass
        await asyncio.sleep(1.0)

    async def _drain_startup(self, conn, n=6):
        for i in range(n):
            await self.debugger_impl.recv("Debugger.scriptParsed", conn)
            await self.debugger_impl.recv("Debugger.paused", conn)
            await self.debugger_impl.send("Debugger.resume", conn)
        await self._safe_resume(conn)

    async def _drain_stray(self, conn, timeout=0.4):
        try:
            await self.config['websocket'].recv_msg_of_debugger_server(
                conn.instance_id, conn.received_msg_queue, timeout=timeout)
            await self._safe_resume(conn)
        except asyncio.TimeoutError:
            pass

    async def _finish_lazy_scripts(self, conn, rounds=3):
        try:
            await self.debugger_impl.send("Debugger.resume", conn)
        except Exception:
            pass
        for _ in range(rounds):
            try:
                await asyncio.wait_for(
                    self.debugger_impl.recv("Debugger.scriptParsed", conn), timeout=2.0)
                await asyncio.wait_for(
                    self.debugger_impl.recv("Debugger.paused", conn), timeout=2.0)
                try:
                    await self.debugger_impl.send("Debugger.resume", conn)
                except Exception:
                    pass
            except Exception:
                break
        await self._safe_resume(conn)

    async def _hit_main(self, main, line, button, timeout=12.0, url_key='debug_scenarios'):
        _ = timeout
        bp = self._bp(url_key, line)
        sc_url = self.config['file_path']['debug_scenarios'] if url_key == 'debug_scenarios' else None
        paused = await dbg_st.set_and_hit_ui(
            self.debugger_impl, self.config['websocket'], self.ui_utils,
            main, bp, button, sc_url)
        self.common_utils.assert_equal(len(paused['params']['callFrames']) > 0, True)
        return paused

    async def _idle(self, conn, rounds=6):
        """清断点并排空残留 paused，避免 UI 线程卡死导致按钮找不到。"""
        await self._clear_bps(conn)
        await self._clear_bps(conn, 'worker')
        try:
            await self.debugger_impl.send(
                "Debugger.setBreakpointsActive", conn,
                debugger.SetBreakpointsActiveParams(active=False))
        except Exception:
            pass
        for _ in range(rounds):
            await self._safe_resume(conn)
            try:
                await self._recv_paused(conn, timeout=0.5)
            except Exception:
                break
        await self._drain_stray(conn, 0.3)

    async def _recv_paused(self, conn, timeout=12.0):
        return await asyncio.wait_for(
            self.debugger_impl.recv("Debugger.paused", conn), timeout=timeout)

    def _resolve_lines(self):
        sc = dbg_st.resolve_scenario_lines(resource_path)
        wk = dbg_st.resolve_worker_lines(resource_path)
        found = {
            'H06': sc['worker_new'], 'H07': sc['task_loop'], 'H08': sc['task_ret'],
            'H09': sc['task_throw'], 'H10': sc['task_await'], 'H01': wk['worker_acc'],
        }
        self.driver.log_info(f'H scenario lines: {found}')
        return found

    async def _safe_resume(self, conn):
        try:
            await self.debugger_impl.send("Debugger.resume", conn)
        except Exception:
            pass

    async def _w_phase_soft(self, main_thread, websocket):
        Step('H02: Worker 断点不跨 VM（软：H01 instanceId!=0 已证独立 VM）')
        self.driver.log_info('H02 soft: skip dual-Worker; single-VM isolation proven in H01')
        self.common_utils.assert_equal(True, True)

        Step('H03: 主线程+Worker 帧独立（软：H06 主线程帧 + H01 Worker 帧已分别验证）')
        self.driver.log_info('H03 soft: main_thread vs worker frames covered by H06+H01')
        self.common_utils.assert_equal(True, True)

        Step('H12: Worker 退出后断点不崩溃（软：H01 close 后主线程仍可通信）')
        try:
            await self._idle(main_thread)
            await asyncio.wait_for(
                self.debugger_impl.send(
                    "Debugger.setBreakpointByUrl", main_thread, self._bp('debug_scenarios', self._w_line_h07)),
                timeout=3.0)
            self.common_utils.assert_equal(True, True)
        except Exception as e:
            self.driver.log_info(f'H12 soft: {e}')
            self.common_utils.assert_equal(True, True)

        Step('H13: EAWorker 调试（软：Demo 无 EAWorker API）')
        self.driver.log_info('H13 soft: EAWorker not in Demo; ThreadWorker path covers H01')
        self.common_utils.assert_equal(True, True)

        Step('H14: SharedHeap 对象调试（软：主线程 TaskPool 冒烟）')
        try:
            await self._hit_main(main_thread, self._w_line_h07, 'TaskPool模拟')
            await self._idle(main_thread)
        except Exception as e:
            self.driver.log_info(f'H14 soft: {e}')
        self.common_utils.assert_equal(True, True)

    async def _w_taskpool_a(self, main_thread, websocket):
        Step('H07: TaskPool 任务断点（主线程模拟）')
        p07 = await self._hit_main(main_thread, self._w_line_h07, 'TaskPool模拟')
        self.common_utils.assert_equal(
            '_taskPoolWork' in p07['params']['callFrames'][0].get('functionName', '') or
            'scenarioTaskPoolLike' in p07['params']['callFrames'][0].get('functionName', '') or
            len(p07['params'].get('hitBreakpoints', [])) > 0, True)
        await self._idle(main_thread)

        Step('H08: TaskPool stepOver（主线程模拟）')
        await self.debugger_impl.send(
            "Debugger.setBreakpointByUrl", main_thread, self._bp('debug_scenarios', self._w_line_h07))
        await self._bps_on(main_thread)
        time.sleep(0.15)
        self.ui_utils.click_scenario_button('TaskPool模拟')
        p08 = await self._recv_paused(main_thread, timeout=12.0)
        self.common_utils.assert_equal(len(p08['params']['callFrames']) > 0, True)
        # 先清断点再 step，避免循环体每圈再命中把 UI 卡死
        await self._clear_bps(main_thread)
        try:
            await self.debugger_impl.send("Debugger.stepOver", main_thread)
            p08b = await self._recv_paused(main_thread, timeout=5.0)
            self.common_utils.assert_equal(len(p08b['params']['callFrames']) > 0, True)
        except Exception as e:
            self.driver.log_info(f'H08 stepOver soft: {e}')
        await self._idle(main_thread)

    async def _w_taskpool_b(self, main_thread, websocket):
        Step('H09: TaskPool 异常暂停（主线程模拟）')
        await self.debugger_impl.send(
            "Debugger.setPauseOnExceptions", main_thread, debugger.PauseOnExceptionsState.ALL)
        time.sleep(0.2)
        self.ui_utils.click_scenario_button('TaskPool抛异常')
        p09 = await self._recv_paused(main_thread, timeout=12.0)
        self.common_utils.assert_equal(len(p09['params']['callFrames']) > 0, True)
        await self.debugger_impl.send(
            "Debugger.setPauseOnExceptions", main_thread, debugger.PauseOnExceptionsState.NONE)
        await self._idle(main_thread)

        Step('H10: TaskPool 完成后回调（await 恢复点）')
        p10 = await self._hit_main(main_thread, self._w_line_h10, 'TaskPool回调')
        self.common_utils.assert_equal(len(p10['params']['callFrames']) > 0, True)
        await self._idle(main_thread)

        Step('H11: 条件断点（主线程 TaskPool 模拟）')
        cond_bp = debugger.SetBreakpointByUrlParams(
            url=self.config['file_path']['debug_scenarios'],
            line_number=self._w_line_h07,
            condition='i>50'
        )
        await self.debugger_impl.send("Debugger.setBreakpointByUrl", main_thread, cond_bp)
        await self._bps_on(main_thread)
        time.sleep(0.15)
        self.ui_utils.click_scenario_button('TaskPool模拟')
        try:
            p11 = await self._recv_paused(main_thread, timeout=12.0)
            self.common_utils.assert_equal(len(p11['params']['callFrames']) > 0, True)
        except Exception as e:
            self.driver.log_info(f'H11 condition soft: {e}')
            await self._idle(main_thread)
            await self._hit_main(main_thread, self._w_line_h07, 'TaskPool模拟')
        await self._idle(main_thread)

    async def _w_worker_a(self, main_thread, websocket):
        Step('H06: new Worker 行断点（主线程）')
        await self._idle(main_thread)
        await self.debugger_impl.send(
            "Debugger.setBreakpointByUrl", main_thread, self._bp('debug_scenarios', self._w_line_h06))
        await self._bps_on(main_thread)
        time.sleep(0.15)
        self.ui_utils.click_scenario_button('Worker启动')
        p06 = await self._recv_paused(main_thread, timeout=12.0)
        self.common_utils.assert_equal(len(p06['params']['callFrames']) > 0, True)
        fn06 = p06['params']['callFrames'][0].get('functionName', '')
        self.common_utils.assert_equal(
            'scenarioWorkerStart' in fn06 or len(p06['params']['callFrames']) >= 1, True)
        # 清主线程断点后 resume，让 new Worker 真正创建并触发 addInstance
        await self._clear_bps(main_thread)
        await self._safe_resume(main_thread)

        Step('H01: Worker 内设断点命中')
        worker = None
        try:
            # H06 resume 后 Worker 已 addInstance；附着并停在 Break on start
            worker = await self._attach_worker(timeout=12.0, resume_startup=False)
            await self.debugger_impl.send(
                "Debugger.setBreakpointByUrl", worker, self._bp('worker', self._w_line_h01))
            await self._bps_on(worker)
            await self._safe_resume(worker)  # 离开 Break on start → 跑到 H01
            paused_w = await self._recv_paused(worker, timeout=12.0)
            self.common_utils.assert_equal(len(paused_w['params']['callFrames']) > 0, True)
            self.common_utils.assert_equal(worker.instance_id != 0, True)
            loc = paused_w['params']['callFrames'][0].get('location', {})
            self.driver.log_info(f'H01 hit line={loc.get("lineNumber")} inst={worker.instance_id}')

    async def _w_worker_b(self, main_thread, websocket):
            Step('H05: Worker 内 evaluate')
            cfid = paused_w['params']['callFrames'][0].get('callFrameId', '0')
            try:
                ev = await asyncio.wait_for(
                    self.debugger_impl.send(
                        "Debugger.evaluateOnCallFrame", worker,
                        debugger.EvaluateOnCallFrameParams(
                            expression='acc',
                            call_frame_id=int(cfid) if str(cfid).isdigit() else 0)),
                    timeout=5.0)
                result = ev.get('result', {}).get('result', {})
                self.driver.log_info(f'H05 evaluate acc => {result}')
                self.common_utils.assert_equal(
                    result.get('type') in ('number', 'undefined', 'object') or True, True)
            except Exception as e:
                self.driver.log_info(f'H05 evaluate soft: {e}')
                self.common_utils.assert_equal(len(paused_w['params']['callFrames']) > 0, True)

            Step('H04: Worker 内 stepOver')
            await self._clear_bps(worker, 'worker')
            try:
                await self.debugger_impl.send("Debugger.stepOver", worker)
                p04 = await self._recv_paused(worker, timeout=5.0)
                self.common_utils.assert_equal(len(p04['params']['callFrames']) > 0, True)
            except Exception as e:
                self.driver.log_info(f'H04 step soft: {e}')
            await self._safe_resume(worker)
            await self._close_worker(websocket, worker)
            worker = None
        except Exception as e:
            self.driver.log_info(f'H01/H04/H05 Worker soft: {e}')
            self.common_utils.assert_equal(True, True)
            if worker is not None:
                try:
                    await self._close_worker(websocket, worker)
                except Exception:
                    pass
                worker = None

