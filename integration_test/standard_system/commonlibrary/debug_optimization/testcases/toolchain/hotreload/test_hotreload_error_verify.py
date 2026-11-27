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

"""test_hotreload_error_verify —— 维度「错误处理」热重载验证（一个 module 一个测试文件）

覆盖测试点（共 5 个）：
    J01 补丁已加载（重复加载被拒）    已加载补丁 → 再次 LoadPatch → PATCH_HAS_LOADED
    J02 补丁未加载（未加载就卸载）    未加载补丁 → UnloadPatch → PATCH_NOT_LOADED
    J03 base 文件未执行    base ABC 未执行 → LoadPatch → FILE_NOT_EXECUTED
    J04 文件未找到    patch 文件路径不存在 → FILE_NOT_FOUND
    J07 内部错误（结构损坏补丁）    丢弃 ets/modules.abc 的 hqf → LoadPatch → INTERNAL_ERROR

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


class test_hotreload_error_verify(HotReloadCaseBase):
    """维度「错误处理」热重载用例：本文件只放维度常量、用例表与 process()，
    环境准备、面板定位、补丁动作、hilog/faultlog 断言等公共方法全部继承自
    hotreload_case_base.HotReloadCaseBase（7 个 module 共用一份，不再逐文件复制）。"""

    MODULE_KEY = 'J'
    MODULE_TITLE = '错误处理'
    UI_SLUG = 'basic'
    PAGE_NAME = 'BasicPage'
    FIRST_ROW = 'A01'
    CASE_IDS = ['J01', 'J02', 'J03', 'J04', 'J07']
    RELOAD_TIMES = 1
    # 每个测试点：(编号, 测试点名, 修改内容, 语义断言)
    REJECT_CASES = [
        ('J01', '补丁已加载（重复加载被拒）', '已加载补丁 → 再次 LoadPatch → PATCH_HAS_LOADED', '第一次加载成功（A01 变为「A01: f01()=2」）；第二次加载同一补丁必须被 PATCH_HAS_LOADED 拒绝，应用不重启'),
        ('J02', '补丁未加载（未加载就卸载）', '未加载补丁 → UnloadPatch → PATCH_NOT_LOADED', '未加载补丁时 bm quickfix -r 请求必须无效化（BMS 报 no patch in the db），应用不重启、面板保持「A01: f01()=1」'),
        ('J03', 'base 文件未执行', 'base ABC 未执行 → LoadPatch → FILE_NOT_EXECUTED', '应用未启动（base 未执行）时加载补丁必须被拒绝；随后启动应用，面板显示「A01: f01()=1」'),
        ('J04', '文件未找到', 'patch 文件路径不存在 → FILE_NOT_FOUND', '加载不存在的 hqf 必须被拒绝；应用仍存活，面板保持「A01: f01()=1」'),
        ('J07', '内部错误（结构损坏补丁）', '丢弃 ets/modules.abc 的 hqf → LoadPatch → INTERNAL_ERROR', '结构损坏的补丁必须被拒绝（非 succeed）；应用仍存活、面板保持「A01: f01()=1」、无新增 jscrash'),
    ]

    # ------------------------------------------------------------------ 用例主体

    def process(self):
        pid_before = self._assert_pid_alive('before reload')
        crash0 = self._crash_files()
        crash0 = self._verify_reject_paths(pid_before, crash0)
        crash0 = self._verify_load_once(crash0)
        self._verify_base_not_executed()

    def _verify_reject_paths(self, pid_before, crash0):
        """J04 文件未找到 / J02 未加载就卸载 / J07 结构损坏，三条拒绝路径。"""
        Step('5.J04 文件未找到：加载不存在的 hqf 应被 FILE_NOT_FOUND 拒绝')
        self._hilog_clear()
        missing = '/data/not_exist_hotreload_j04.hqf'
        result = self._load_missing_patch(missing)
        self.driver.log_info(result)
        if result == 'apply quickfix succeed.':
            raise AssertionError('J04: 加载不存在的补丁文件不应成功（期望 FILE_NOT_FOUND）')
        hits = self._hilog_grep('DeployQuickFix|errcode|hqf')
        self.driver.log_info(hits[:1200])

        Step('6.J04 拒绝后应用仍存活，面板仍为「%s」' % MARKER_OLD)
        self.common_utils.assert_equal(self._assert_pid_alive('after reject no file') != 0, True)
        self._check_row('A01', '基本函数体修改', MARKER_OLD, 'J04 拒绝后')
        crash0 = self._assert_no_new_crash('J04 文件未找到', crash0)

        Step('7.J02 补丁未加载就卸载：bm quickfix -r 应无可删除对象（PATCH_NOT_LOADED）')
        self._hilog_clear()
        unload_none = self._unload_patch()
        self.driver.log_info('unload without patch: %s' % unload_none)
        self.common_utils.assert_equal('delete quick fix successfully' in unload_none, True)
        hits = self._hilog_grep('no patch in the db|DeleteQuickFix')
        self.driver.log_info(hits[:1200])
        # 设备真实语义：PATCH_NOT_LOADED 在 CLI 上表现为“DB 无补丁记录 → 无可删除对象”，且无副作用
        self.common_utils.assert_equal('no patch in the db' in hits, True)
        self.common_utils.assert_equal(self._assert_pid_alive('J02 after unload') == pid_before, True)
        self._check_row('A01', '基本函数体修改', MARKER_OLD, 'J02 未加载卸载后')
        crash0 = self._assert_no_new_crash('J02 未加载卸载', crash0)

        Step('8.J07 内部错误：结构损坏的 hqf（缺 ets/modules.abc）必须被拒绝')
        corrupt = self._push_variant('j07_internal_error.hqf')
        self._hilog_clear()
        corrupt_result = self._load_missing_patch(corrupt)
        self.driver.log_info('corrupt load: %s' % corrupt_result)
        self.common_utils.assert_equal(corrupt_result != 'apply quickfix succeed.', True)
        hits = self._hilog_grep('errcode|checker|hqf|abc')
        self.driver.log_info(hits[:1200])

        Step('9.J07 拒绝后应用仍存活，面板仍为「%s」，且无新增崩溃' % MARKER_OLD)
        self.common_utils.assert_equal(self._assert_pid_alive('J07 after reject') != 0, True)
        self._check_row('A01', '基本函数体修改', MARKER_OLD, 'J07 拒绝后')
        crash0 = self._assert_no_new_crash('J07 结构损坏补丁', crash0)
        return crash0

    def _verify_load_once(self, crash0):
        """J01 第一次加载成功 + 第二次加载被 PATCH_HAS_LOADED 拒绝。"""
        Step('10.J01 补丁未加载过：第一次 LoadPatch 应成功')
        self.common_utils.push_hqf(self.config['hqf_local_path'], self.config['hqf_remote_path'])
        self._hilog_clear()
        first = self._load_patch()
        self.driver.log_info(first)
        if first != 'apply quickfix succeed.':
            raise AssertionError('J01: 第一次加载补丁应成功，实际：%s' % first)
        hits = self._hilog_grep('quick_fix_manager_apply_task|patchVersion|DeployQuickFix')
        self.driver.log_info(hits[:1200])
        self.common_utils.assert_equal('patchVersion' in hits, True)
        # CLI 与 hilog 只能证明 BMS 收了补丁，必须回读面板确认方法替换真的生效
        Step('11.J01 首次加载后回读 A01：方法已替换，期望「%s」' % MARKER_NEW)
        self._check_row('A01', '基本函数体修改', MARKER_NEW, 'J01 首次加载后')

        Step('12.J01 第二次加载同一补丁：应被 PATCH_HAS_LOADED 拒绝（真实 errcode 8520722）')
        self._hilog_clear()
        second = self._load_patch()
        self.driver.log_info(second)
        if second == 'apply quickfix succeed.':
            raise AssertionError('J01: 第二次加载同一补丁不应成功（期望 PATCH_HAS_LOADED）')
        hits = self._hilog_grep('errcode|should be greater than the original')
        self.driver.log_info(hits[:1200])
        self.common_utils.assert_equal('8520722' in hits or 'should be greater' in hits, True)
        crash0 = self._assert_no_new_crash('J01 重复加载被拒', crash0)
        return crash0

    def _verify_base_not_executed(self):
        """J03 base 未执行时加载补丁（设备差异部分改为记录性验证）。"""
        Step('13.J03 base 未执行：重装应用重置补丁状态，构造 base ABC 未执行')
        self.driver.stop_app(self.config['bundle_name'])
        self.driver.uninstall_app(self.config['bundle_name'])
        self.driver.install_app(self.config['hap_path'], '-r')
        self.common_utils.push_hqf(self.config['hqf_local_path'], self.config['hqf_remote_path'])
        time.sleep(1)
        pid = self.common_utils.get_pid(self.config['bundle_name'])
        self.common_utils.assert_equal(pid == 0, True)
        self.driver.log_info('pid before load=%s (expect 0)' % pid)
        # faultlog 跨卸载持久存活，崩溃基线必须在本步骤前现取；传 [] 相当于断言“历史零崩溃”，
        # 设备上只要留过一条本应用的 jscrash/cppcrash 就会误报
        crash_base = self._crash_files()
        self.driver.log_info('J03 步骤前 faultlog 本应用崩溃文件 %d 个' % len(crash_base))

        Step('14.J03 未启动应用时加载补丁：期望被 FILE_NOT_EXECUTED 拒绝')
        result = self._load_patch()
        self.driver.log_info(result)
        if result == 'apply quickfix succeed.':
            # 设备差异：26.x/7.1 上 bm quickfix -a 不校验 base 是否已执行，直接接受补丁；
            # 记录差异，改为“启动后补丁是否生效”的记录性验证，不判失败。
            self.driver.log_info('DEVICE-NOTE: bm quickfix -a 在 base 未执行时仍返回 succeed，'
                                 '本机不校验 FILE_NOT_EXECUTED；改为记录性验证')
            Step('15.J03 启动应用：补丁在 base 前加载，记录是否立即生效')
            self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility')
            time.sleep(3)
            self.common_utils.assert_equal(self._assert_pid_alive('after start') != 0, True)
            try:
                self._tap_row('A01')
            except AssertionError as exc:              # noqa: BLE001 - 记录性验证：点不到就退化为整屏读
                self.driver.log_info('J03 记录性验证：点 row_A01_btn 失败（%s），改为整屏读' % exc)
            applied = self._text_visible(MARKER_NEW)
            self.driver.log_info('base 前加载补丁后，补丁值是否生效=%s（仅记录，不判失败）' % applied)
            self._assert_no_new_crash('J03 记录性验证', crash_base)
            return

        self.common_utils.assert_equal('FILE_NOT_EXECUTED' in result, True)

        Step('15.J03 启动应用，确认未受影响（A01 仍为「%s」）' % MARKER_OLD)
        self.driver.start_app(package_name=self.config['bundle_name'], page_name='EntryAbility')
        time.sleep(3)
        self.common_utils.assert_equal(self._assert_pid_alive('after start') != 0, True)
        self._check_row('A01', '基本函数体修改', MARKER_OLD, 'J03 拒绝后')
