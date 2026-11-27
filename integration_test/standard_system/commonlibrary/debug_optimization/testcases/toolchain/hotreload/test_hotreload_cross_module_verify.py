#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026 Huawei Device Co., Ltd.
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
# 用例文件名遵循 snake_case（test_<维度>_verify.py）。xdevice 按文件名 import 模块、
# 再按同名取类（devicetest/utils/util.py 的 import_from_file 用 getattr(module, 文件名)），
# 因此类名只能与文件名同名、同为小写，须在模块文档字符串之前显式关闭该命名检查。
# pylint: disable=invalid-name

"""test_hotreload_cross_module_verify —— 维度「跨模块与 import」热重载验证（一个 module 一个测试文件）

未覆盖测试点（共 4 个，N/A —— 不对它们断言）：
    E03 HAR+HSP 同时热重载    两个模块的 .hqf 同时推送并加载
        未覆盖：工程只有 entry 一个模块，没有 HAR/HSP 子模块，做不出跨模块 hqf
    E04 动态 import 热重载    dynamic import() 模块修改 → 热重载
        未覆盖：源码与面板都没有 dynamic import() 入口，无法构造该场景
    E09 新增 import    新增 import 后运行时方法匹配可能失败
        未覆盖：需要“新增 import”的源码变体 + 对应补丁，失败判据在运行时匹配层，面板观测不到
    E10 删除 import    删除 import 后运行时可能引用未定义变量
        未覆盖：需要“删除 import”的源码变体 + 对应补丁，现象是运行时未定义引用，无稳定判据

组织方式：一个维度一个测试文件、文件内只有一个用例类（类名 = 文件名），
process() 按编号顺序用 Step 串联该维度的全部测试点；环境准备、面板定位、补丁动作、
hilog/faultlog 断言等公共方法统一继承自 hotreload_case_base.HotReloadCaseBase（7 个
module 共用一份，本文件不再复制）。

验证语义：本维度是**未覆盖（N/A）**说明维度，不是 UI 维度，也不是可执行的流程维度。
测试点 E03（HAR+HSP 同时热重载）/ E04（动态 import）/ E09（新增 import）/ E10（删除 import）
在当前 demo 工程里造不出真实场景，因此本文件**不产出任何针对这四个编号的断言**，
只做两件事：
    1) 用一次真实热重载验证主补丁链路可用（补丁前「A01: f01()=1」→ 补丁后「A01: f01()=2」，
       进程 pid 不变），证明这套前置条件（hap/hqf/设备）是健康的；
    2) 在用例末尾把 NOT_COVERED 里的四点连同原因打进日志，明确声明“这四点没有覆盖”，
       避免阅读报告的人把它们当成已覆盖。

为什么不覆盖（工程现状，可复查）：
    1) resource/project/HotreloadTestDemo 下只有 entry 一个模块，没有 HAR/HSP 子模块，
       做不出“两个模块 .hqf 同时推送”的组合（E03）；
    2) entry/src/main/ets 全树没有一处 dynamic import()，无动态加载入口（E04）；
    3) E09/E10 需要“新增/删除 import”的源码变体与对应补丁，现象发生在运行时方法匹配层，
       面板 A01 行与 hilog 都拿不到稳定判据。

因此本文件只断言“主补丁 A01 生效 + 进程未重启”，不对 E03/E04/E09/E10 做任何断言，
也不复用同一断言重复 4 次冒充覆盖。

前置条件：
    1. hotreload_test.hap 由 resource/project/HotreloadTestDemo 构建并归档到 resource/hap/；
    2. 热重载补丁 resource/hqf/HotreloadTestDemo.hqf（patch_src/apply_patch.py 切 v2 后，
       在 DevEco Studio 触发一次 Hot Reload 生成）；
    3. 设备 API >= 12，应用以 debug 签名安装（bm quickfix 需要调试态应用）。
"""

import sys
from pathlib import Path

root_path = Path(__file__).resolve().parent
while not (root_path / 'aw').is_dir() and root_path != root_path.parent:
    root_path = root_path.parent
sys.path.append(str(root_path / 'aw'))
# 公共基类与本文件同目录（testcases/toolchain/hotreload/），显式加进 sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from devicetest.core.test_case import Step
from hotreload_case_base import HotReloadCaseBase, MARKER_NEW, MARKER_OLD


class test_hotreload_cross_module_verify(HotReloadCaseBase):
    """维度「跨模块与 import」热重载用例：本文件只放维度常量、用例表与 process()，
    环境准备、面板定位、补丁动作、hilog/faultlog 断言等公共方法全部继承自
    hotreload_case_base.HotReloadCaseBase（7 个 module 共用一份，不再逐文件复制）。"""

    MODULE_KEY = 'E'
    MODULE_TITLE = '跨模块与 import'
    UI_SLUG = 'basic'
    PAGE_NAME = 'BasicPage'
    FIRST_ROW = 'A01'
    CASE_IDS = []
    RELOAD_TIMES = 1
    # 未覆盖的测试点：(编号, 测试点名, 修改内容, 未覆盖原因)
    # 不做“假覆盖”：这些点在当前工程里造不出真实场景，
    # process() 只验证主补丁链路，不对这些编号产出任何断言。
    NOT_COVERED = [
        ('E03', 'HAR+HSP 同时热重载',
         '两个模块的 .hqf 同时推送并加载',
         '工程只有 entry 一个模块，没有 HAR/HSP 子模块，做不出跨模块 hqf'),
        ('E04', '动态 import 热重载',
         'dynamic import() 模块修改 → 热重载',
         '源码与面板都没有 dynamic import() 入口，无法构造该场景'),
        ('E09', '新增 import',
         '新增 import 后运行时方法匹配可能失败',
         '需要“新增 import”的源码变体 + 对应补丁，失败判据在运行时匹配层，面板观测不到'),
        ('E10', '删除 import',
         '删除 import 后运行时可能引用未定义变量',
         '需要“删除 import”的源码变体 + 对应补丁，现象是运行时未定义引用，无稳定判据'),
    ]

    # ------------------------------------------------------------------ 用例主体

    def process(self):
        pid_before = self._assert_pid_alive('before reload')

        Step('5.补丁前基线：A01 应为「%s」' % MARKER_OLD)
        self._check_row('A01', '基本函数体修改', MARKER_OLD, '补丁前')

        Step('6.推送 hqf 并触发热重载（只做一次，用于证明主补丁链路可用）')
        self._hot_reload()

        Step('7.校验热重载后进程未重启')
        self.common_utils.assert_equal(self._assert_pid_alive('after hot reload') == pid_before, True)

        Step('8.主补丁链路校验：热重载后 A01 应为「%s」' % MARKER_NEW)
        self._check_row('A01', '基本函数体修改', MARKER_NEW, '主补丁链路')

        Step('9.逐条记录未覆盖的测试点（本文件不对它们做任何断言）')
        for case_id, point, change, reason in self.NOT_COVERED:
            self.driver.log_info('%s %s：未覆盖（%s）→ %s' % (case_id, point, change, reason))
        self.driver.log_info('维度「%s」当前不具备前置条件：%d 个测试点标注为未覆盖，'
                             '本文件只验证主补丁 A01 生效 + 进程未重启'
                             % (self.MODULE_TITLE, len(self.NOT_COVERED)))
