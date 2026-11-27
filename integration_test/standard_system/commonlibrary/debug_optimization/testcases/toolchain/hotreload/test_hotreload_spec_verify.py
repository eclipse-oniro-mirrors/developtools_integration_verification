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

"""test_hotreload_spec_verify —— 维度「官网规格」热重载验证（一个 module 一个测试文件）

覆盖测试点（共 8 个）：
    N01 函数体修改    N01: f(3)=3 → N01: f(3)=9
    N02 局部变量修改    N02: f(3)=4 → N02: f(3)=5
    N03 表达式修改    N03: f(2,5)=7 → N03: f(2,5)=10
    N04 新增函数    N04: fN04: 符号缺失（typeof=undefined… → N04: fN04()=88
    N05 删除函数    N05: fN05()=21 → N05: fN05: 符号缺失（typeof=undefined…
    N06 新增局部类型    N06: fN06()=无局部类型 → N06: fN06()=局部类型 Point 可创建（x=1）
    N07 全局变量修改    N07: g=0 → N07: g=10
    N08 @Builder/@State 修改    N08: @Builder/@State 内容="默认" → N08: @Builder/@State 内容="修改后"

组织方式：一个维度一个测试文件、文件内只有一个用例类（类名 = 文件名），
process() 按编号顺序用 Step 串联该维度的全部测试点；环境准备、面板定位、补丁动作、
hilog/faultlog 断言等公共方法统一继承自 hotreload_case_base.HotReloadCaseBase（7 个
module 共用一份，本文件不再复制）。

验证语义：面板“点击才求值”，每个测试点都是
    点 row_<编号>_btn → 读 row_<编号>_val
补丁前后各点一遍，比对补丁前后的语义值（结构性变更 keep 类补丁前后都为 v1）。

用例导航：面板首页只按维度分类（Index），本文件对应维度页 pages/SpecPage，
首页入口 id nav_spec、维度页页头 id page_spec；不在该页时先点入口再定位行。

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


class test_hotreload_spec_verify(HotReloadCaseBase):
    """维度「官网规格」热重载用例：本文件只放维度常量、用例表与 process()，
    环境准备、面板定位、补丁动作、hilog/faultlog 断言等公共方法全部继承自
    hotreload_case_base.HotReloadCaseBase（7 个 module 共用一份，不再逐文件复制）。"""

    MODULE_KEY = 'N'
    MODULE_TITLE = '官网规格'
    UI_SLUG = 'spec'
    PAGE_NAME = 'SpecPage'
    FIRST_ROW = 'N01'
    CASE_IDS = ['N01', 'N02', 'N03', 'N04', 'N05', 'N06', 'N07', 'N08']
    RELOAD_TIMES = 1
    # 每个测试点：(编号, 测试点名, 补丁前语义值, 补丁后语义值)
    CASES = [
        ('N01', '函数体修改', 'N01: f(3)=3', 'N01: f(3)=9'),
        ('N02', '局部变量修改', 'N02: f(3)=4', 'N02: f(3)=5'),
        ('N03', '表达式修改', 'N03: f(2,5)=7', 'N03: f(2,5)=10'),
        ('N04', '新增函数', 'N04: fN04: 符号缺失（typeof=undefined…', 'N04: fN04()=88'),
        ('N05', '删除函数', 'N05: fN05()=21', 'N05: fN05: 符号缺失（typeof=undefined…'),
        ('N06', '新增局部类型', 'N06: fN06()=无局部类型', 'N06: fN06()=局部类型 Point 可创建（x=1）'),
        ('N07', '全局变量修改', 'N07: g=0', 'N07: g=10'),
        ('N08', '@Builder/@State 修改', 'N08: @Builder/@State 内容="默认"', 'N08: @Builder/@State 内容="修改后"'),
    ]

    # ------------------------------------------------------------------ 用例主体

    def process(self):
        pid_before = self._assert_pid_alive('before reload')

        Step('5.补丁前基线：按编号顺序逐行点按钮求值，应全部为 v1')
        for case_id, title, old, new in self.CASES:
            self._check_row(case_id, title, old, '补丁前')

        Step('6.推送 hqf 并触发热重载（1 次，覆盖本维度全部测试点）')
        self._hot_reload()

        Step('7.校验热重载后进程未重启')
        self.common_utils.assert_equal(self._assert_pid_alive('after hot reload') == pid_before, True)

        Step('8.补丁后复算：按编号顺序逐行点按钮，replace 行应变为 v2，keep 行保持 v1')
        for case_id, title, old, new in self.CASES:
            self._check_row(case_id, title, new, '补丁后')

        self.driver.log_info('维度「%s」热重载验证通过：%s 个测试点' % (self.MODULE_TITLE, len(self.CASES)))
