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

组织方式与 testcases/toolchain/debug 一致：一个维度一个测试文件、文件内只有一个
TestCase 子类，process() 按编号顺序用 Step 串联该维度的全部测试点。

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


class test_hotreload_cross_module_verify(TestCase):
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
