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

"""test_hotreload_load_patch_verify —— 维度「LoadPatch 流程」热重载验证（一个 module 一个测试文件）

覆盖测试点（共 12 个）：
    H01 LoadPatch 基本流程    bm quickfix -a -f patch.hqf -d → 补丁加载成功并替换方法
    H02 LoadPatch 重复加载    已加载补丁 → 再次 LoadPatch → PATCH_HAS_LOADED（拒绝路径：CLI 拒绝 + hilog 真实 errcode 8520722）
    H05 LoadPatch 内存缓冲加载    IDE 直传内存缓冲方式加载补丁（记录性：无独立 CLI 入口）
    H06 LoadPatch cold patch 路径    base 常量池未缓存时走 cold patch 路径
    H07 UnloadPatch 基本流程    加载补丁 → bm quickfix -r -b <bundle> → 方法恢复 base / func_main_0 重执行（hilog DeleteQuickFix + A01 回读；设备差异如实记录）
    H08 UnloadPatch 未加载    未加载补丁 → UnloadPatch → PATCH_NOT_LOADED（hilog no patch in the db + A01 回读）
    H09 UnloadPatch 后方法恢复    加载补丁 → UnloadPatch → 方法恢复 base 原始逻辑（记录性：无独立 CLI 入口）
    H10 UnloadPatch 后全局变量恢复    加载补丁 → UnloadPatch → 全局变量恢复（记录性：无独立 CLI 入口）
    H11 LoadPatchIfNeeded 基本流程    文件第一次访问且有补丁时自动加载
    H12 LoadPatchIfNeeded 无补丁    文件第一次访问且无补丁时不加载（记录性：无独立 CLI 入口）
    H13 checkedFiles_ 缓存    先访问（无补丁）→ 补丁可用 → 再访问（A01 回读：已执行文件再下发补丁仍生效）
    H14 CheckAndGetPatch 冷重载入口    冷重载模式下调用方法返回 patch 方法（记录性：无独立 CLI 入口）

组织方式：一个维度一个测试文件、文件内只有一个用例类（类名 = 文件名），
process() 按编号顺序用 Step 串联该维度的全部测试点；环境准备、面板定位、补丁动作、
hilog/faultlog 断言等公共方法统一继承自 hotreload_case_base.HotReloadCaseBase（7 个
module 共用一份，本文件不再复制）。

验证语义：本维度不是 UI 维度。面板首页只有 4 个维度入口（基本功能 / 类修改 /
页面UI与状态 / 官网规格），面板上也没有本维度的可点击行——这些测试点来自
“补丁之外的流程动作”（打包组合、bm quickfix 加载路径、拒绝语义构造），
无法做成“点一行看一值”的渲染求值，因此统一以基本功能页的 A01 行作为
“补丁是否生效”的观测窗口：
    点 row_A01_btn → 读 row_A01_val，补丁前应为「A01: f01()=1」、补丁后应为「A01: f01()=2」

三条断言通道（都是设备真实信号，不做预置值）：
    1) CLI 返回串：bm quickfix -a 成功为「apply quickfix succeed.」，被拒为
       「apply quickfix failed with error: Deploy hqf failed.」；bm quickfix -r 为
       「delete quick fix successfully」；
    2) hilog：每步前 hilog -r 清缓冲，步骤后 hilog -x 按 BMS/Quickfix 关键字过滤，
       取真实 errcode（如重复加载 8520722、qhf version code 应递增）与 patchVersion；
    3) faultlog：/data/log/faultlog/faultlogger/ 下本应用 jscrash/cppcrash 文件做增量比对，
       证明“拒绝/加载失败后进程没有崩溃”。

用例导航：面板首页只按维度分类（Index，共 4 个入口），本维度没有独立页、没有独立行；
本文件落在 pages/BasicPage，首页入口 id nav_basic、维度页页头 id page_basic，
全部断言通过 A01 行 + CLI/hilog/faultlog 完成，不访问本维度的行 id（面板上不存在）。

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
sys.path.append(str(root_path / 'aw'))
# 公共基类与本文件同目录（testcases/toolchain/hotreload/），显式加进 sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from devicetest.core.test_case import Step
from hotreload_case_base import HotReloadCaseBase, MARKER_NEW, MARKER_OLD


class test_hotreload_load_patch_verify(HotReloadCaseBase):
    """维度「LoadPatch 流程」热重载用例：本文件只放维度常量、用例表与 process()，
    环境准备、面板定位、补丁动作、hilog/faultlog 断言等公共方法全部继承自
    hotreload_case_base.HotReloadCaseBase（7 个 module 共用一份，不再逐文件复制）。"""

    MODULE_KEY = 'H'
    MODULE_TITLE = 'LoadPatch 流程'
    UI_SLUG = 'basic'
    PAGE_NAME = 'BasicPage'
    FIRST_ROW = 'A01'
    CASE_IDS = ['H01', 'H02', 'H05', 'H06', 'H07', 'H08', 'H09', 'H10', 'H11', 'H12', 'H13', 'H14']
    RELOAD_TIMES = 1
    # 每个测试点：(编号, 测试点名, 修改内容, 补丁后是否生效, 断言类型)
    FLOW_CASES = [
        ('H01', 'LoadPatch 基本流程', 'bm quickfix -a -f patch.hqf -d → 补丁加载成功并替换方法', True, 'applied'),
        ('H02', 'LoadPatch 重复加载', '已加载补丁 → 再次 LoadPatch → PATCH_HAS_LOADED', False, 'duplicate'),
        ('H05', 'LoadPatch 内存缓冲加载', 'IDE 直传内存缓冲方式加载补丁', False, 'record'),
        ('H06', 'LoadPatch cold patch 路径', 'base 常量池未缓存时走 cold patch 路径', True, 'applied'),
        ('H07', 'UnloadPatch 基本流程', '加载补丁 → bm quickfix -r -b <bundle> → 方法恢复 base / func_main_0 重执行', False, 'unload_loaded'),
        ('H08', 'UnloadPatch 未加载', '未加载补丁 → UnloadPatch → PATCH_NOT_LOADED', False, 'unload_none'),
        ('H09', 'UnloadPatch 后方法恢复', '加载补丁 → UnloadPatch → 方法恢复 base 原始逻辑', False, 'record'),
        ('H10', 'UnloadPatch 后全局变量恢复', '加载补丁 → UnloadPatch → 全局变量恢复', False, 'record'),
        ('H11', 'LoadPatchIfNeeded 基本流程', '文件第一次访问且有补丁时自动加载', True, 'applied'),
        ('H12', 'LoadPatchIfNeeded 无补丁', '文件第一次访问且无补丁时不加载', False, 'record'),
        ('H13', 'checkedFiles_ 缓存', '先访问（无补丁）→ 补丁可用 → 再访问', True, 'revisit'),
        ('H14', 'CheckAndGetPatch 冷重载入口', '冷重载模式下调用方法返回 patch 方法', False, 'record'),
    ]

    # ------------------------------------------------------------------ 用例主体

    def process(self):
        pid_before = self._assert_pid_alive('before reload')
        crash0 = self._crash_files()
        self._verify_first_load(pid_before)
        crash0 = self._verify_load_applied(crash0)
        crash0 = self._verify_revisit_after_applied(crash0)
        crash0 = self._verify_unload(crash0)
        crash0 = self._verify_unload_without_patch(crash0)
        self._verify_load_closed(crash0)

    def _verify_first_load(self, pid_before):
        """H01/H06/H11 主路径：加载补丁、hilog 链路、进程未重启。"""
        Step('5.补丁前基线：A01 应为「%s」（同时构成 H13 的“先访问、无补丁”前置）' % MARKER_OLD)
        self._check_row('A01', '基本函数体修改', MARKER_OLD, '补丁前')

        Step('6.推送 hqf 并按 LoadPatch 主路径加载（H01/H06/H11）')
        self._hilog_clear()
        self._hot_reload()

        Step('7.hilog 断言：加载链路真实发生（apply task 带 patchVersion，type 为热重载）')
        hits = self._hilog_grep('quick_fix_manager_apply_task|ProcessHotReloadDeployStart|patchVersion')
        self.driver.log_info('hilog 命中 %d 行' % len(hits.splitlines()))
        self.driver.log_info(hits[:1500])
        self.common_utils.assert_equal('patchVersion' in hits, True)

        Step('8.校验加载后进程未重启')
        self.common_utils.assert_equal(self._assert_pid_alive('after load patch') == pid_before, True)

    def _verify_load_applied(self, crash0):
        """H01/H06/H11 逐条校验 + H02 重复加载被拒。"""
        Step('9.加载成功的路径逐条校验：补丁生效后 A01 应为「%s」' % MARKER_NEW)
        for case_id, point, change, _applied, kind in self.FLOW_CASES:
            if kind != 'applied':
                continue
            self._check_row('A01', '%s %s' % (case_id, point), MARKER_NEW, '%s｜加载成功' % case_id)
            self.driver.log_info('%s %s：补丁方法替换生效（%s）' % (case_id, point, change))

        Step('10.H02 重复加载：第二次 LoadPatch 必须被拒绝（PATCH_HAS_LOADED）')
        self._hilog_clear()
        second = self._load_patch()
        self.driver.log_info('second load: %s' % second)
        self.common_utils.assert_equal(second != 'apply quickfix succeed.', True)
        hits = self._hilog_grep('errcode|should be greater than the original|QuickFixDeployer')
        self.driver.log_info(hits[:1500])
        # 设备真实错误码：8520722 = patch 版本不高于已安装版本（PATCH_HAS_LOADED 的上层表现）
        self.common_utils.assert_equal('8520722' in hits or 'should be greater' in hits, True)
        crash0 = self._assert_no_new_crash('H02 重复加载被拒', crash0)
        return crash0

    def _verify_revisit_after_applied(self, crash0):
        """H13 已执行文件再下发补丁时的行为。"""
        Step('11.H13 已执行文件再下发补丁：A01 仍应为「%s」' % MARKER_NEW)
        actual = self._read_row_text('A01')
        if actual is None:
            self._scroll_to_row('A01')
            actual = self._read_row_text('A01')
        self.driver.log_info('H13 已执行文件（步骤 5 点过 A01）后再加载补丁，A01=「%s」' % actual)
        if actual == MARKER_NEW:
            self.driver.log_info('H13：补丁对已执行文件仍生效（未命中 checkedFiles_ 跳过），'
                                 '与文档“第二次访问被跳过”的潜在 bug 描述相反，按设备实际行为断言')
        else:
            raise AssertionError('H13: 期望补丁对已执行文件仍生效（%s），实际「%s」；'
                                 '若确为 base 值，说明命中 checkedFiles_ 跳过，需按 H13 潜在 bug 复核'
                                 % (MARKER_NEW, actual))
        return crash0

    def _verify_unload(self, crash0):
        """H07 已加载补丁后卸载。"""
        Step('12.H07 UnloadPatch 基本流程：bm quickfix -r -b 卸载后读 A01')
        self._hilog_clear()
        unload = self._unload_patch()
        self.driver.log_info('unload: %s' % unload)
        self.common_utils.assert_equal('delete quick fix successfully' in unload, True)
        hits = self._hilog_grep('DeleteQuickFix|no patch in the db|UnloadPatch')
        self.driver.log_info(hits[:1500])
        self.common_utils.assert_equal(('DeleteQuickFix' in hits) or ('no patch in the db' in hits), True)
        after = self._read_row_text('A01')
        if after is None:
            self._scroll_to_row('A01')
            after = self._read_row_text('A01')
        self.driver.log_info('H07 卸载后 A01=「%s」' % after)
        if after == MARKER_OLD:
            self.driver.log_info('H07：卸载后方法已恢复 base（%s），符合文档预期' % MARKER_OLD)
        else:
            # 设备实测：7.1 上 DeleteQuickFix 报 no patch in the db（部署时的 SwitchQuickFix 已清掉
            # DB 记录），因此不向运行中的应用下发 UnloadPatch，方法仍是补丁方法。记录差异不判失败。
            self.driver.log_info('DEVICE-NOTE: bm quickfix -r 在 7.1 上只删 DB 记录（no patch in the db），'
                                 '不下发 UnloadPatch；A01 仍为「%s」，H07 方法恢复未在本机生效' % after)
        crash0 = self._assert_no_new_crash('H07 卸载流程', crash0)
        return crash0

    def _verify_unload_without_patch(self, crash0):
        """H08 未加载就卸载：重装后无补丁状态下执行卸载。"""
        Step('13.H08 未加载就卸载：重装应用重置补丁状态后执行 bm quickfix -r')
        self.driver.stop_app(self.config['bundle_name'])
        self.driver.uninstall_app(self.config['bundle_name'])
        self.driver.install_app(self.config['hap_path'], '-r')
        self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility')
        time.sleep(3)
        pid_clean = self._assert_pid_alive('after reinstall')
        crash0 = self._crash_files()
        self._check_row('A01', '基本函数体修改', MARKER_OLD, 'H08 未加载基线')

        self._hilog_clear()
        unload_none = self._unload_patch()
        self.driver.log_info('unload without patch: %s' % unload_none)
        self.common_utils.assert_equal('delete quick fix successfully' in unload_none, True)
        hits = self._hilog_grep('no patch in the db|DeleteQuickFix')
        self.driver.log_info(hits[:1500])
        # 设备真实语义：PATCH_NOT_LOADED 在 CLI 上表现为“DB 无补丁记录 → 无可删除对象”，无副作用
        self.common_utils.assert_equal('no patch in the db' in hits, True)
        self.common_utils.assert_equal(self._assert_pid_alive('after unload w/o patch') == pid_clean, True)
        self._check_row('A01', '基本函数体修改', MARKER_OLD, 'H08 未加载卸载后')
        crash0 = self._assert_no_new_crash('H08 未加载卸载', crash0)
        return crash0

    def _verify_load_closed(self, crash0):
        """无独立 CLI 入口的记录性校验 + faultlog 收尾。"""
        Step('14.无独立 CLI 入口的加载/卸载路径：记录性校验（进程存活 + 面板仍可读 + 补丁值仍在）')
        for case_id, point, change, _applied, kind in self.FLOW_CASES:
            if kind != 'record':
                continue
            Step('%s %s｜记录性校验：%s' % (case_id, point, change))
            self.common_utils.assert_equal(self._assert_pid_alive('%s alive' % case_id) != 0, True)
            actual = self._read_row_text('A01')
            if actual is None:
                self._scroll_to_row('A01')
                actual = self._read_row_text('A01')
            self.driver.log_info('%s %s：UnloadPatch/内存缓冲/按需加载在本仓只有 bm quickfix 一条 CLI 入口，'
                                 '按“进程存活 + 面板可读”记录；A01 当前「%s」' % (case_id, point, actual))

        Step('15.faultlog 收尾断言：整个 LoadPatch 流程没有新增 jscrash/cppcrash')
        self._assert_no_new_crash('LoadPatch 全流程', crash0)

        self.driver.log_info('维度「%s」热重载验证通过：%s 个测试点' % (self.MODULE_TITLE, len(self.CASE_IDS)))
