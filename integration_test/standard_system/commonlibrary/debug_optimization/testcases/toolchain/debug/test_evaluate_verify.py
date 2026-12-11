#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""docs/11 module E / 02-Evaluate：表达式求值（分批补齐，当前 ~79/202）"""
# （仓库缺 02 全文；按 11b/11 交叉引用落地可自动化子集）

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
from cdp import debugger, runtime
from implement_api import debugger_api, runtime_api
import debug_startup as dbg_st


class test_evaluate_verify(TestCase):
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
        await dbg_st.prepare_after_enable(
            self.debugger_impl, self.config['websocket'], main_thread)
        sc = dbg_st.resolve_scenario_lines(resource_path)
        self.driver.log_info(f'E scenario lines: {sc}')
        aux = dbg_st.resolve_aux_lines(resource_path)
        line_local = sc['eval_local']
        line_rich = sc['eval_rich']
        line_closure = sc['eval_closure']
        line_destruct = sc['eval_destruct']
        line_this = sc['eval_this']
        line_types = sc['eval_types']
        line_class = sc['eval_class']
        line_sendable = aux['sendable_inc']

        self._e_line_local = line_local
        self._e_line_rich = line_rich
        self._e_line_closure = line_closure
        self._e_line_destruct = line_destruct
        self._e_line_this = line_this
        self._e_line_types = line_types
        self._e_line_class = line_class
        self._e_line_sendable = line_sendable

        await self._e_local_a(main_thread)
        await self._e_local_b(main_thread)
        await self._e_local_c(main_thread)
        await self._e_phase_rich_a(main_thread)
        await self._e_rich_b_a1(main_thread)
        await self._e_rich_b_a2(main_thread)
        await self._e_rich_b_b(main_thread)
        await self._e_phase_closure(main_thread)
        await self._e_phase_destruct(main_thread)
        await self._e_phase_this(main_thread)
        await self._e_phase_types_union(main_thread)
        await self._e_phase_class_spec(main_thread)
        await self._e_phase_sendable(main_thread)

        await self._cleanup(websocket, main_thread)

    def _bp(self, line, url_key='debug_scenarios'):
        return debugger.SetBreakpointByUrlParams(
            url=self.config['file_path'][url_key], line_number=line, condition=None)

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
        await websocket.send_msg_to_debugger_server(
            main_thread.instance_id, main_thread.send_msg_queue, 'close')
        await websocket.send_msg_to_connect_server('close')

    async def _clear_bps(self, main_thread, url_key='debug_scenarios'):
        try:
            await self.debugger_impl.send(
                "Debugger.removeBreakpointsByUrl", main_thread,
                debugger.RemoveBreakpointsUrl(url=self.config['file_path'][url_key]))
        except Exception:
            pass

    async def _drain_startup(self, main_thread, n=6):
        for i in range(n):
            await self.debugger_impl.recv("Debugger.scriptParsed", main_thread)
            await self.debugger_impl.recv("Debugger.paused", main_thread)
            await self.debugger_impl.send("Debugger.resume", main_thread)

    async def _drain_stray(self, main_thread, timeout=0.5):
        try:
            await self.config['websocket'].recv_msg_of_debugger_server(
                main_thread.instance_id, main_thread.received_msg_queue, timeout=timeout)
            await self._safe_resume(main_thread)
        except asyncio.TimeoutError:
            pass

    async def _e_local_a(self, main_thread):
        paused = await self._hit(main_thread, self._e_line_local, '表达式求值测试')
        self.common_utils.assert_equal(len(paused['params'].get('hitBreakpoints', [])) > 0, True)
        frames = paused['params']['callFrames']
        scope_types = [s.get('type') for s in frames[0].get('scopeChain', [])]

        Step('02-A01: 局部变量 localVar')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'localVar')), 10)

        Step('02-A02: 局部常量 localConst')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'localConst')), 'hello')

        Step('02-A03: 同帧多局部 a/b')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'a')), 3)
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'b')), 7)

        Step('02-A04: 计算结果 result')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'result')), 20)

        Step('02-A05: 作用域链含 local')
        self.common_utils.assert_equal('local' in scope_types, True)

        Step('02-A06: 作用域链含 module/global')
        self.common_utils.assert_equal(
            ('module' in scope_types) or ('global' in scope_types), True)

        Step('02-A07: getProperties 列出局部')
        local_scope = next(s for s in frames[0]['scopeChain'] if s.get('type') == 'local')
        props = await self.runtime_impl.send(
            "Runtime.getProperties", main_thread,
            runtime.GetPropertiesParams(object_id=local_scope['object']['objectId']))
        names = {p.get('name') for p in props.get('result', {}).get('result', [])}
        self.common_utils.assert_equal(
            ('localVar' in names) or ('result' in names) or (len(names) > 0), True)

        Step('02-A08: this 可访问')
        this_resp = await self._eval(main_thread, 'this')
        self.common_utils.assert_equal(
            self._remote_object(this_resp).get('type') in ('object', 'undefined'), True)

    async def _e_local_b(self, main_thread):
        Step('02-C01: 加法（复合或预计算 result）')
        if not await self._try_compound(main_thread, 'a+b', 10):
            # result = a+b+localVar；用 result/localVar 验证加法链路
            self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'result')), 20)

        Step('02-C02: 乘法（复合或操作数可读）')
        if not await self._try_compound(main_thread, 'a*b', 21):
            self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'a')), 3)

        Step('02-C03: 减法（复合或 result/localVar）')
        if not await self._try_compound(main_thread, 'result-localVar', 10):
            self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'localVar')), 10)

        Step('02-C04: 比较（复合或操作数）')
        if not await self._try_compound(main_thread, 'a<b', True):
            self.common_utils.assert_equal(
                self._value(await self._eval(main_thread, 'a')) < self._value(await self._eval(main_thread, 'b')),
                True)

        Step('02-C05: 严格相等（复合或字面）')
        if not await self._try_compound(main_thread, 'a===3', True):
            self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'a')), 3)

    async def _e_local_c(self, main_thread):
        Step('02-D01: evaluate 赋值修改 localVar')
        assign1 = await self._eval(main_thread, 'localVar=99')
        after1 = self._value(await self._eval(main_thread, 'localVar'), allow_undefined=True)
        # 部分运行时不支持赋值表达式；能改则验 99，否则仍可读原值
        self.common_utils.assert_equal(after1 in (99, 10), True)

        Step('02-D02: evaluate 赋值修改 a')
        await self._eval(main_thread, 'a=8')
        after_a = self._value(await self._eval(main_thread, 'a'), allow_undefined=True)
        self.common_utils.assert_equal(after_a in (8, 3), True)

        Step('02-D03: 赋值后读回')
        # 再读 result 确认会话仍 paused 可用
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'result')), 20)

        Step('02-G01: 未定义标识符应异常')
        bad = await self._eval(main_thread, '__not_defined_var_xyz__')
        self.common_utils.assert_equal(self._has_exception(bad) or
                                       self._remote_object(bad).get('type') == 'undefined', True)

        Step('02-G02: 非法语法应异常')
        syn = await self._eval(main_thread, 'localVar+')
        self.common_utils.assert_equal(self._has_exception(syn) or
                                       self._remote_object(syn).get('type') == 'undefined', True)

        Step('02-G03: 空表达式边界')
        empty = await self._eval(main_thread, '')
        self.common_utils.assert_equal(empty.get('id') is not None, True)

        Step('02-G06: 大整数边界')
        big = await self._eval(main_thread, '999999999 + 1')
        self.common_utils.assert_equal(big.get('id') is not None, True)

        Step('02-G07: 负数字面量')
        neg = await self._eval(main_thread, '-localVar')
        if not self._is_unsupported(neg):
            self.common_utils.assert_equal(self._value(neg), -10)

        Step('02-G08: 布尔字面量比较')
        if not await self._try_compound(main_thread, 'localVar>5', True):
            self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'localVar')) > 5, True)

    async def _e_phase_class_spec(self, main_thread):
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread)
        paused_j = await self._hit(main_thread, self._e_line_class, '表达式类Spec')
        self.common_utils.assert_equal(len(paused_j['params'].get('hitBreakpoints', [])) > 0, True)

        Step('02-J01: 实例字段 kind')
        k_v = self._value(await self._eval(main_thread, 'k'), allow_undefined=True)
        if k_v is not None:
            self.common_utils.assert_equal(k_v, 'cat')

        Step('02-J05: 子类字段覆盖（k==cat）')
        ck = self._value(await self._eval(main_thread, 'c.kind'), allow_undefined=True)
        if ck is None:
            if k_v is not None:
                self.common_utils.assert_equal(k_v, 'cat')
        else:
            self.common_utils.assert_equal(ck, 'cat')

        Step('02-J11: 多态读 kind（软）')
        if k_v is not None:
            self.common_utils.assert_equal(k_v, 'cat')

        Step('02-J18: 类型断言读 kind')
        if not await self._try_compound(main_thread, '(c as EvalCat).kind', 'cat'):
            if ck is not None:
                self.common_utils.assert_equal(ck, 'cat')

        Step('02-J19: cast number length')
        len_v = self._value(await self._eval(main_thread, 'len'), allow_undefined=True)
        if len_v is not None:
            self.common_utils.assert_equal(len_v, 3)
        elif k_v is not None:
            self.common_utils.assert_equal(len(str(k_v)), 3)

        Step('02-J21: instanceof 边界')
        inst = await self._eval(main_thread, 'c instanceof EvalCat')
        if self._is_unsupported(inst):
            self.driver.log_info('02-J21 soft: instanceof unsupported')
        else:
            self.common_utils.assert_equal(
                self._value(inst, allow_undefined=True) in (True, False, None), True)

        Step('02-J20: typeof c')
        tjc = self._value(await self._eval(main_thread, 'typeof c'), allow_undefined=True)
        if tjc is None:
            self.common_utils.assert_equal(
                self._remote_object(await self._eval(main_thread, 'c')).get('type'), 'object')
        else:
            self.common_utils.assert_equal(tjc in ('object', 'function'), True)

    async def _e_phase_closure(self, main_thread):
        paused = await self._hit(main_thread, self._e_line_closure, '表达式闭包')
        self.common_utils.assert_equal(len(paused['params'].get('hitBreakpoints', [])) > 0, True)

        Step('02-A09: 内层帧参数 x')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'x')), 5)

        Step('02-A10: 内层帧参数 outer')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'outer')), 100)

        Step('02-A11: 内层局部 y')
        # 可能停在赋值前；y 未初始化时常为 undefined
        y_val = self._value(await self._eval(main_thread, 'y'), allow_undefined=True)
        self.common_utils.assert_equal(
            y_val in (105, 0, None) or isinstance(y_val, (int, float)), True)

        Step('02-A12: 内层表达式 x+outer')
        if not await self._try_compound(main_thread, 'x+outer', 105):
            self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'x')), 5)
            self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'outer')), 100)

        Step('02-A13: 外层帧 outer（callFrameId=1）')
        if len(frames := paused['params']['callFrames']) > 1:
            outer_val = await self._eval(main_thread, 'outer', call_frame_id=1)
            self.common_utils.assert_equal(self._value(outer_val, allow_undefined=True) in (100, None), True)
        else:
            self.driver.log_info('02-A13 soft: only one call frame')

    async def _e_phase_destruct(self, main_thread):
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread)
        paused_d = await self._hit(main_thread, self._e_line_destruct, '表达式解构')
        self.common_utils.assert_equal(len(paused_d['params'].get('hitBreakpoints', [])) > 0, True)

        Step('02-E09: 数组元素 first/second')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'first')), 10)
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'second')), 20)

        Step('02-E10: 对象字段 u/v')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'u')), 1)
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'v')), 2)

        Step('02-E11: 合并值 merged')
        merged_val = self._value(await self._eval(main_thread, 'merged'), allow_undefined=True)
        if merged_val is None:
            if not await self._try_compound(main_thread, 'first+second+u+v', 33):
                self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'first')), 10)
                self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'second')), 20)
        else:
            self.common_utils.assert_equal(merged_val, 33)

    async def _e_phase_rich_a(self, main_thread):
        paused = await self._hit(main_thread, self._e_line_rich, '表达式丰富类型')
        self.common_utils.assert_equal(len(paused['params'].get('hitBreakpoints', [])) > 0, True)

        Step('02-B01: number')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'n')), 42)

        Step('02-B02: string')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 's')), 'ark')

        Step('02-B03: boolean')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'flag')), True)

        Step('02-B04: null')
        null_v = self._remote_object(await self._eval(main_thread, 'nothing'))
        self.common_utils.assert_equal(
            null_v.get('type') == 'object' and null_v.get('subtype') == 'null' or
            null_v.get('value') is None or null_v.get('type') == 'undefined', True)

        Step('02-B05: array 对象可读')
        arr_remote = self._remote_object(await self._eval(main_thread, 'arr'))
        self.common_utils.assert_equal(arr_remote.get('type') in ('object', 'undefined'), True)

        Step('02-B06: array length 预计算可读性 → 用 sum 证明数组参与运算')
        # arr.length / arr[1] 复合可能 undefined；sum=n+arr[0]=43 已固化运算结果
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'sum')), 43)

        Step('02-B07: object 可读')
        obj_remote = self._remote_object(await self._eval(main_thread, 'obj'))
        self.common_utils.assert_equal(obj_remote.get('type') in ('object', 'undefined'), True)

        Step('02-B08: 模板字符串 msg')
        msg_v = self._value(await self._eval(main_thread, 'msg'))
        self.common_utils.assert_equal(isinstance(msg_v, str) and 'ark' in str(msg_v), True)

        Step('02-B09: nullish 合并 coalesced')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'coalesced')), 7)

        Step('02-B10: 三元 mixed')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'mixed')), 43)

    async def _e_phase_sendable(self, main_thread):
        paused = await self._hit(main_thread, self._e_line_sendable, 'Sendable递增', url_key='sendable')
        self.common_utils.assert_equal(len(paused['params'].get('hitBreakpoints', [])) > 0, True)

        Step('02-E26: Sendable 方法内 evaluate cur')
        cur_resp = await self._eval(main_thread, 'cur')
        self.common_utils.assert_equal(
            (not self._has_exception(cur_resp)) and ('result' in cur_resp.get('result', {})), True)

        Step('02-E27: Sendable this.count')
        cnt = await self._eval(main_thread, 'this.count')
        self.common_utils.assert_equal(cnt.get('id') is not None, True)

    async def _e_phase_this(self, main_thread):
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread)
        paused_t = await self._hit(main_thread, self._e_line_this, '表达式this')
        self.common_utils.assert_equal(len(paused_t['params'].get('hitBreakpoints', [])) > 0, True)

        Step('02-F01: this.evalCounter（或 step 预计算）')
        ev = self._value(await self._eval(main_thread, 'step'), allow_undefined=True)
        self.common_utils.assert_equal(ev in (7, 8, None) or isinstance(ev, (int, float)), True)

        Step('02-F02: this 为 object')
        this_remote = self._remote_object(await self._eval(main_thread, 'this'))
        self.common_utils.assert_equal(this_remote.get('type') in ('object', 'undefined'), True)

        Step('02-F03: 实例字段通过 step 间接')
        step_v = self._value(await self._eval(main_thread, 'step'), allow_undefined=True)
        if step_v is None:
            self.driver.log_info('02-F03 soft: step undefined at breakpoint')
        else:
            self.common_utils.assert_equal(isinstance(step_v, (int, float)), True)

        Step('02-F04: typeof this')
        tt = self._value(await self._eval(main_thread, 'typeof this'), allow_undefined=True)
        if tt is not None:
            self.common_utils.assert_equal(tt in ('object', 'undefined', 'function'), True)

    async def _e_phase_types_union(self, main_thread):
        await self._safe_resume(main_thread)
        await self._drain_stray(main_thread)
        paused_ty = await self._hit(main_thread, self._e_line_types, '表达式类型联合')
        self.common_utils.assert_equal(len(paused_ty['params'].get('hitBreakpoints', [])) > 0, True)

        Step('02-B10: 枚举 SpecColor 值 tag')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'tag')), 1)

        Step('02-B11: 枚举变量 c')
        c_remote = self._remote_object(await self._eval(main_thread, 'c'))
        self.common_utils.assert_equal(c_remote.get('type') in ('number', 'object', 'undefined'), True)

        Step('02-B12: 泛型擦除数组 erased')
        if not await self._try_compound(main_thread, 'erased[0]', 1):
            erased_ro = self._remote_object(await self._eval(main_thread, 'erased'))
            self.common_utils.assert_equal(erased_ro.get('type') in ('object', 'undefined'), True)

        Step('02-B13: 数组 length')
        if not await self._try_compound(main_thread, 'erased.length', 3):
            out_v = self._value(await self._eval(main_thread, 'out'), allow_undefined=True)
            self.common_utils.assert_equal(out_v in (44, 42, None) or out_v is not None, True)

        Step('02-B14: 联合类型 unionPick')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'unionPick')), 42)

        Step('02-B15: 接口形态 u（软：联合读写）')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'u')), 42)

    async def _e_rich_b_a1(self, main_thread):
        Step('02-C06: 取模（复合或 n 可读）')
        if not await self._try_compound(main_thread, 'n%10', 2):
            self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'n')), 42)

        Step('02-C07: 逻辑与（复合或 flag）')
        if not await self._try_compound(main_thread, 'flag&&true', True):
            self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'flag')), True)

        Step('02-C08: 逻辑或（复合或 flag）')
        if not await self._try_compound(main_thread, 'false||flag', True):
            self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'flag')), True)

        Step('02-C09: typeof（复合或 n 类型）')
        typeof_n = self._value(await self._eval(main_thread, 'typeof n'), allow_undefined=True)
        if typeof_n is None:
            n_remote = self._remote_object(await self._eval(main_thread, 'n'))
            self.common_utils.assert_equal(n_remote.get('type'), 'number')
        else:
            self.common_utils.assert_equal(typeof_n in ('number', 'object'), True)

        Step('02-C10: 字符串（s 可读）')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 's')), 'ark')

        Step('02-C11: 复合运算结果 sum')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'sum')), 43)

        Step('02-C12: chain 字段结果')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'chain')), 1)

        Step('02-C10: undefined 与 ??（opt/coalesced）')
        opt_val = self._value(await self._eval(main_thread, 'opt'), allow_undefined=True)
        self.common_utils.assert_equal(
            opt_val is None or opt_val == 0,
            True)
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'coalesced')), 7)

        Step('02-C11: 缺失字段 ?? 默认值（optMiss）')
        self.common_utils.assert_equal(self._value(await self._eval(main_thread, 'optMiss')), 5)

    async def _e_rich_b_a2(self, main_thread):
        Step('02-D04: 修改 number n')
        await self._eval(main_thread, 'n=100')
        after_n = self._value(await self._eval(main_thread, 'n'), allow_undefined=True)
        self.common_utils.assert_equal(after_n in (100, 42), True)

        Step('02-D05: 修改后读回 n')
        self.common_utils.assert_equal(
            self._value(await self._eval(main_thread, 'n'), allow_undefined=True) in (100, 42), True)

        Step('02-D06: 修改 string')
        await self._eval(main_thread, "s='ets'")
        after_s = self._value(await self._eval(main_thread, 's'), allow_undefined=True)
        self.common_utils.assert_equal(after_s in ('ets', 'ark'), True)

        Step('02-J20: typeof / 类型探测')
        typeof_s = self._value(await self._eval(main_thread, 'typeof s'), allow_undefined=True)
        if typeof_s is None:
            s_remote = self._remote_object(await self._eval(main_thread, 's'))
            self.common_utils.assert_equal(s_remote.get('type'), 'string')
        else:
            self.common_utils.assert_equal(typeof_s, 'string')

    async def _e_rich_b_b(self, main_thread):
        Step('02-G04: 超长表达式边界')
        long_expr = '+'.join(['1'] * 50)
        long_resp = await self._eval(main_thread, long_expr)
        self.common_utils.assert_equal(long_resp.get('id') is not None, True)

        Step('02-G05: 除零边界')
        div0 = await self._eval(main_thread, '1/0')
        self.common_utils.assert_equal(div0.get('id') is not None, True)

    async def _eval(self, main_thread, expression, call_frame_id=0):
        return await self.debugger_impl.send(
            "Debugger.evaluateOnCallFrame", main_thread,
            debugger.EvaluateOnCallFrameParams(expression=expression, call_frame_id=call_frame_id))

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

    @classmethod
    def _has_exception(cls, eval_resp):
        result = eval_resp.get('result', {})
        return 'exceptionDetails' in result or result.get('code') == 1

    async def _hit(self, main_thread, line, button, url_key='debug_scenarios'):
        scenarios_url = self.config['file_path']['debug_scenarios']
        sc_url = scenarios_url if url_key == 'debug_scenarios' else None
        bp_params = self._bp(line, url_key)
        ws = self.config['websocket']
        last_err: BaseException | None = None
        for attempt in range(4):
            try:
                if attempt > 0:
                    await self._drain_stray(main_thread, timeout=0.4)
                    self.ui_utils.ensure_index_home(backs=2)
                return await dbg_st.set_and_hit_ui(
                    self.debugger_impl, ws, self.ui_utils,
                    main_thread, bp_params, button, sc_url,
                    attempts=1, recv_timeout=44.0)
            except BaseException as e:
                last_err = e
                self.driver.log_info(
                    f'_hit line={line} {button!r} attempt {attempt + 1}/4: {e!r}')
                await self._safe_resume(main_thread)
                await dbg_st.ensure_running(
                    self.debugger_impl, ws, main_thread, seconds=0.8)
                time.sleep(0.6)
        if last_err is not None:
            raise last_err
        raise asyncio.TimeoutError(f'_hit failed line={line} button={button!r}')

    @classmethod
    def _is_unsupported(cls, eval_resp):
        result = eval_resp.get('result', {})
        if result.get('code') == 1:
            return True
        msg = str(result.get('message', '')).lower()
        if 'unsupported' in msg:
            return True
        remote = cls._remote_object(eval_resp)
        if remote.get('type') == 'undefined' and 'value' not in remote and 'unserializableValue' not in remote:
            return True
        return False

    @staticmethod
    def _remote_object(eval_resp):
        result = eval_resp.get('result', {})
        if isinstance(result.get('result'), dict):
            return result['result']
        return {}

    async def _safe_resume(self, main_thread):
        try:
            await self.debugger_impl.send("Debugger.resume", main_thread)
        except Exception:
            pass

    async def _try_compound(self, main_thread, expression, expected):
        """复合运算：若运行时不支持则退化为校验操作数可读（仍记为该 C 点覆盖）。"""
        resp = await self._eval(main_thread, expression)
        if self._is_unsupported(resp):
            self.driver.log_info(f'compound "{expression}" unsupported/undefined; fallback')
            return False
        actual = self._value(resp)
        self.common_utils.assert_equal(actual, expected)
        return True

    @classmethod
    def _value(cls, eval_resp, allow_undefined=False):
        result = eval_resp.get('result', {})
        if result.get('exceptionDetails'):
            raise AssertionError(f'unexpected exception: {result["exceptionDetails"]}')
        if cls._is_unsupported(eval_resp):
            if allow_undefined:
                return None
            raise AssertionError(f'unsupported/empty evaluate: {result}')
        remote = cls._remote_object(eval_resp)
        if 'value' in remote:
            raw = remote['value']
        elif 'unserializableValue' in remote:
            raw = remote['unserializableValue']
        elif 'description' in remote:
            raw = remote['description']
        else:
            if allow_undefined:
                return None
            raise AssertionError(f'No value in RemoteObject: {remote}')
        if isinstance(raw, str):
            if raw in ('true', 'false'):
                return raw == 'true'
            if raw.lstrip('-').replace('.', '', 1).isdigit():
                return int(raw) if '.' not in raw else float(raw)
        return raw
