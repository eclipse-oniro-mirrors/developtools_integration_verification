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

"""test_hotreload_basic_verify —— 维度「基本功能」热重载验证（一个 module 一个测试文件）

覆盖测试点（共 14 个）：
    A01 基本函数体修改    A01: f01()=1 → A01: f01()=2
    A02 函数逻辑修改    A02: f02(3)=3 → A02: f02(3)=6
    A03 局部变量修改    A03: f03(3)=3 → A03: f03(3)=4
    A04 表达式修改    A04: f04(2,5)=7 → A04: f04(2,5)=10
    A05 控制流修改    A05: f05(-3)=0 → A05: f05(-3)=-6
    A06 连续两次热重载同一函数    A06: f06()=1 → A06: f06()=2
    A07 新增独立函数    A07: fNew07: 符号缺失（typeof=undefined… → A07: fNew07()=42
    A08 删除已有函数    A08: fOld08()=7 → A08: fOld08: 符号缺失（typeof=undefined…
    A09 新增函数后调用    A09: fNew09: 符号缺失（typeof=undefined… → A09: fNew09()=99
    A10 删除函数后调用    A10: fOld10()=13 → A10: fOld10: 符号缺失（typeof=undefined…
    A11 全局变量初始值修改    A11: count=0 → A11: count=100
    A12 全局变量当前值保留    A12: count=50 → A12: count=100
    A13 新增全局变量    A13: newVar13: 符号缺失（typeof=undefined… → A13: newVar13=42
    A14 模块顶层语句修改    A14: 顶层输出 "v1" → A14: 顶层输出 "v2"

组织方式与 testcases/toolchain/debug 一致：一个维度一个测试文件、文件内只有一个
TestCase 子类，process() 按编号顺序用 Step 串联该维度的全部测试点。

验证语义：面板“点击才求值”，每个测试点都是
    点 row_<编号>_btn → 读 row_<编号>_val
补丁前后各点一遍，比对补丁前后的语义值（结构性变更 keep 类补丁前后都为 v1）。

用例导航：面板首页只按维度分类（Index），本文件对应维度页 pages/BasicPage，
首页入口 id nav_basic、维度页页头 id page_basic；不在该页时先点入口再定位行。

前置条件：
    1. hotreload_test.hap 由 resource/project/HotreloadTestDemo 构建并归档到 resource/hap/；
    2. 热重载补丁 resource/hqf/HotreloadTestDemo.hqf（patch_src/apply_patch.py 切 v2 后，
       在 DevEco Studio 触发一次 Hot Reload 生成）；
    3. 设备 API >= 12，应用以 debug 签名安装（bm quickfix 需要调试态应用）。
"""

import sys
import time
from pathlib import Path

root_path = Path(__file__).resolve().parent
while not (root_path / 'aw').is_dir() and root_path != root_path.parent:
    root_path = root_path.parent
resource_path = root_path / 'resource'
sys.path.append(str(root_path / 'aw'))

from devicetest.core.test_case import TestCase, Step
from hypium import UiDriver, BY, MatchPattern
from all_utils import CommonUtils, UiUtils

# 主补丁把 A01（f01: return 1）改写为 return 2；流程类用例以 A01 作为补丁是否生效的观测点
MARKER_OLD = 'A01: f01()=1'
MARKER_NEW = 'A01: f01()=2'


class test_hotreload_basic_verify(TestCase):
    MODULE_KEY = 'A'
    MODULE_TITLE = '基本功能'
    UI_SLUG = 'basic'
    PAGE_NAME = 'BasicPage'
    FIRST_ROW = 'A01'
    CASE_IDS = ['A01', 'A02', 'A03', 'A04', 'A05', 'A06', 'A07', 'A08', 'A09', 'A10', 'A11', 'A12', 'A13', 'A14']
    RELOAD_TIMES = 1
    # 每个测试点：(编号, 测试点名, 补丁前语义值, 补丁后语义值)
    CASES = [
        ('A01', '基本函数体修改', 'A01: f01()=1', 'A01: f01()=2'),
        ('A02', '函数逻辑修改', 'A02: f02(3)=3', 'A02: f02(3)=6'),
        ('A03', '局部变量修改', 'A03: f03(3)=3', 'A03: f03(3)=4'),
        ('A04', '表达式修改', 'A04: f04(2,5)=7', 'A04: f04(2,5)=10'),
        ('A05', '控制流修改', 'A05: f05(-3)=0', 'A05: f05(-3)=-6'),
        ('A06', '连续两次热重载同一函数', 'A06: f06()=1', 'A06: f06()=2'),
        ('A07', '新增独立函数', 'A07: fNew07: 符号缺失（typeof=undefined…', 'A07: fNew07()=42'),
        ('A08', '删除已有函数', 'A08: fOld08()=7', 'A08: fOld08: 符号缺失（typeof=undefined…'),
        ('A09', '新增函数后调用', 'A09: fNew09: 符号缺失（typeof=undefined…', 'A09: fNew09()=99'),
        ('A10', '删除函数后调用', 'A10: fOld10()=13', 'A10: fOld10: 符号缺失（typeof=undefined…'),
        ('A11', '全局变量初始值修改', 'A11: count=0', 'A11: count=100'),
        ('A12', '全局变量当前值保留', 'A12: count=50', 'A12: count=100'),
        ('A13', '新增全局变量', 'A13: newVar13: 符号缺失（typeof=undefined…', 'A13: newVar13=42'),
        ('A14', '模块顶层语句修改', 'A14: 顶层输出 "v1"', 'A14: 顶层输出 "v2"'),
    ]

    def __init__(self, controllers):
        self.tag = self.__class__.__name__
        TestCase.__init__(self, self.tag, controllers)
        self.driver = UiDriver(self.device1)
        self.ui_utils = UiUtils(self.driver)
        self.common_utils = CommonUtils(self.driver)
        self.config = {
            'start_mode': '',
            'bundle_name': 'com.example.debugtest',
            'hap_name': 'hotreload_test.hap',
            'hap_path': str(resource_path / 'hap' / 'hotreload_test.hap'),
            'hqf_local_path': '',
            'hqf_remote_path': '',
        }

    def setup(self):
        Step('1.安装应用')
        if not Path(self.config['hap_path']).is_file():
            raise AssertionError('缺少 hap 文件 %s，请先执行 make_assets.py' % self.config['hap_path'])
        self.driver.install_app(self.config['hap_path'], '-r')
        self._resolve_hqf()
        Step('2.启动应用(普通模式)')
        self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility')
        self.config['pid'] = self.common_utils.get_pid(self.config['bundle_name'])
        if not (self.config['pid'] != 0):
            raise AssertionError('Failed to get pid of %s' % self.config['bundle_name'])
        Step('3.设置屏幕常亮并关闭 USB 弹窗')
        self.ui_utils.keep_awake()
        self.ui_utils.dismiss_usb_dialog()
        Step('4.等待应用UI加载完成')
        time.sleep(3)

    def teardown(self):
        Step('关闭应用')
        self.driver.stop_app(self.config['bundle_name'])
        Step('卸载应用')
        self.driver.uninstall_app(self.config['bundle_name'])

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

    # ------------------------------------------------------------------ 环境与清理
    def _resolve_hqf(self):
        local = resource_path / 'hqf' / 'HotreloadTestDemo.hqf'
        if not local.is_file():
            raise AssertionError('缺少补丁文件 %s，请先在 DevEco Studio 触发 Hot Reload 后归档' % local)
        self.config['hqf_local_path'] = str(local)
        self.config['hqf_remote_path'] = '/data/%s' % local.name

    # ------------------------------------------------------------------ 定位封装（id 驱动）
    def _row_part(self, row_id, part):
        """按 id 定位行内元素（part='btn' 按钮 / 'val' 结果文本），不在视口内返回 None"""
        return self.driver.find_component(BY.id('row_%s_%s' % (row_id, part)))

    def _swipe(self, direction='down'):
        """半屏小步滑动：步长小于一屏，逐屏扫描不留盲区"""
        width, height = self.ui_utils.get_screen_size()
        x = width // 2
        if direction == 'down':
            y1, y2 = int(height * 0.62), int(height * 0.38)
        else:
            y1, y2 = int(height * 0.38), int(height * 0.62)
        self.driver.shell('uinput -T -m %d %d %d %d 300' % (x, y1, x, y2))
        time.sleep(0.3)

    def _ensure_module(self):
        """面板首页只按维度分类：先停到目标维度页，不在就点首页入口 nav_<slug>"""
        page_id = 'page_%s' % self.UI_SLUG
        if self.driver.find_component(BY.id(page_id)) is not None:
            return True
        nav_id = 'nav_%s' % self.UI_SLUG
        if self.driver.find_component(BY.id(nav_id)) is not None:
            self.driver.touch(BY.id(nav_id))
            time.sleep(1)
            self.driver.log_info('已从首页进入维度页「%s」' % self.MODULE_TITLE)
        for _ in range(4):
            if self.driver.find_component(BY.id(page_id)) is not None:
                return True
            time.sleep(0.5)
        return self.driver.find_component(BY.id(page_id)) is not None

    def _back_to_top(self, max_steps=14):
        """回到列表顶部：先查首行是否已在视口，再滑动。
        每一行都是按钮+两行文字，整屏高度远大于一行，所以“先查后滑”不会漏行；
        反过来“先滑后查”会把正好在第一屏的首行直接滑出视口，永远找不到。"""
        for _ in range(max_steps):
            if self._row_part(self.FIRST_ROW, 'btn') is not None:
                return True
            self._swipe('up')
        return self._row_part(self.FIRST_ROW, 'btn') is not None

    def _scroll_to_row(self, row_id, max_steps=18):
        """维度页内定位：先确保停在目标维度页；到页后先原地确认（首个测试点就在顶部），
        再逐屏向下扫；扫不到就回顶后重新扫描。所有扫描都是“先查后滑”。"""
        if self._row_part(row_id, 'btn') is not None:
            return True
        if not self._ensure_module():
            self.driver.log_info('维度页「%s」未打开，无法定位 row_%s_btn' % (self.MODULE_TITLE, row_id))
            return False
        # 进入维度页后先原地看一眼：不先滑动，否则 A01 这类首行会被直接顶出视口
        if self._row_part(row_id, 'btn') is not None:
            return True
        for _ in range(max_steps):
            self._swipe('down')
            if self._row_part(row_id, 'btn') is not None:
                return True
        if not self._back_to_top():
            self.driver.log_info('回顶后仍未看到首行 row_%s_btn，列表可能异常' % self.FIRST_ROW)
            return False
        for _ in range(max_steps):
            if self._row_part(row_id, 'btn') is not None:
                return True
            self._swipe('down')
        return self._row_part(row_id, 'btn') is not None

    def _read_row_text(self, row_id):
        comp = self._row_part(row_id, 'val')
        if comp is None:
            return None
        try:
            return comp.getText()
        except Exception as exc:                       # noqa: BLE001 - 读不到就按缺失处理并留日志
            self.driver.log_info('读 row_%s_val 文本失败：%r' % (row_id, exc))
            return None

    def _matches(self, actual, expect):
        """期望值以「…」结尾表示前缀匹配：符号缺失时的异常原文由设备给出，只校验前缀"""
        if actual is None:
            return False
        if expect.endswith('…'):
            return actual.startswith(expect[:-1])
        return actual == expect

    def _check_row(self, row_id, title, expect, phase):
        """点一次 row_<编号>_btn，再读 row_<编号>_val 与期望值比对"""
        Step('%s %s｜%s：期望「%s」' % (row_id, title, phase, expect))
        if not self._scroll_to_row(row_id):
            raise AssertionError('%s: 行按钮 row_%s_btn 未找到（面板未带该 id 或列表异常）' % (row_id, row_id))
        self.driver.touch(BY.id('row_%s_btn' % row_id))
        time.sleep(1)
        actual = self._read_row_text(row_id)
        if not self._matches(actual, expect):
            # 结果行可能紧贴视口下缘，向上推一小步把整行拉进来后再读
            for _ in range(2):
                self._swipe('down')
                actual = self._read_row_text(row_id)
                if self._matches(actual, expect):
                    break
        if not self._matches(actual, expect):
            raise AssertionError('%s %s｜%s: 期望「%s」，实际「%s」' % (row_id, title, phase, expect, actual))
        self.driver.log_info('%s %s｜%s -> 「%s」 ok' % (row_id, title, phase, actual))

    def _assert_pid_alive(self, label):
        pid = self.common_utils.get_pid(self.config['bundle_name'])
        self.common_utils.assert_equal(pid != 0, True)
        self.driver.log_info('%s: pid=%s' % (label, pid))
        return pid

    # ------------------------------------------------------------------ 补丁动作
    def _hot_reload(self):
        for index in range(self.RELOAD_TIMES):
            self.common_utils.push_hqf(self.config['hqf_local_path'], self.config['hqf_remote_path'])
            self.common_utils.hot_reload(self.config['hqf_remote_path'])
            time.sleep(2)
            self.driver.log_info('hot reload No.%s done' % (index + 1))

    def _load_patch(self):
        return self.driver.shell('bm quickfix -a -f %s -d' % self.config['hqf_remote_path']).strip()

    def _load_missing_patch(self, remote_path):
        return self.driver.shell('bm quickfix -a -f %s -d' % remote_path).strip()

    # ------------------------------------------------------------------ 卸载与状态查询
    def _unload_patch(self):
        """UnloadPatch 在本仓唯一可用的 CLI 入口：bm quickfix -r -b <bundle>"""
        return self.driver.shell('bm quickfix -r -b %s' % self.config['bundle_name']).strip()

    def _query_patch(self):
        """当前补丁登记状态（bm quickfix -q）；patch version code 与 type 字段可直接断言"""
        return self.driver.shell('bm quickfix -q -b %s' % self.config['bundle_name']).strip()

    def _push_variant(self, name):
        """推送 resource/hqf/patches/<name> 变体补丁到 /data/<name>，返回设备路径"""
        local = resource_path / 'hqf' / 'patches' / name
        if not local.is_file():
            raise AssertionError('缺少变体补丁 %s，请先执行 resource/project/HotreloadTestDemo/'
                                 'make_bad_patches.py 生成' % local)
        remote = '/data/%s' % name
        self.common_utils.push_hqf(str(local), remote)
        return remote

    # ------------------------------------------------------------------ 设备日志（hilog / faultlog）
    def _hilog_clear(self):
        """清空 hilog 缓冲：每个步骤前调用，步骤后只看到本步骤产生的日志"""
        self.driver.shell('hilog -r')
        time.sleep(0.5)

    def _hilog_grep(self, pattern, limit=40):
        """7.1 的设备侧 hilog 没有 -d，非阻塞 dump 用 -x；命中行按 pattern 过滤"""
        out = self.driver.shell('hilog -x 2>/dev/null | grep -i -E "%s" | head -%d' % (pattern, limit))
        return out.strip()

    def _crash_files(self):
        """faultlog 里本应用的 jscrash / cppcrash 文件列表（用于增量比对）"""
        out = self.driver.shell('ls /data/log/faultlog/faultlogger/ 2>/dev/null | '
                                'grep -E "^(jscrash|cppcrash)-%s-" ' % self.config['bundle_name'])
        return [line.strip() for line in out.splitlines() if line.strip()]

    def _assert_no_new_crash(self, label, baseline):
        """faultlog 增量断言：本步骤没有产生新的 jscrash/cppcrash 文件"""
        now = self._crash_files()
        added = [name for name in now if name not in baseline]
        self.driver.log_info('%s：faultlog 新增崩溃 %s（基线 %d 个）'
                             % (label, added if added else '无', len(baseline)))
        self.common_utils.assert_equal(added, [])
        return now
