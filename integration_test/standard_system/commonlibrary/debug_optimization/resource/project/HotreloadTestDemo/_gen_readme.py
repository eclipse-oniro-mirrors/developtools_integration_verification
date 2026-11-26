#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 patch_table 生成 README.md（面板三行约定 + 用例覆盖矩阵 + 运行方式）。"""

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


import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJ = HERE
ROOT = HERE.parents[2]
sys.path.insert(0, str(PROJ / 'patch_src'))
from patch_table import ROWS  # noqa: E402

HEAD = '''# 热重载面板与用例（HotreloadTestDemo）

本 README 与工程同目录（`resource/project/HotreloadTestDemo/README.md`）；用例实体在
`testcases/toolchain/hotreload/`，面板真源在 `entry/src/main/ets/reload/HotreloadScenarios.ets`，
生成/校验/README 生成脚本在工程根（`_gen_hotreload_cases.py` / `_validate_cases.py` / `_gen_readme.py`），
全部都由 `patch_src/patch_table.py` 这一份表驱动。

`test_hot_reload<ID>Verify.py/.json` 覆盖 docs/12 的热重载测试点；冷重载 B/F 与 G07–G12 不在范围内。
下文所有命令都在仓库根 `debug_optimization` 执行（python 路径按仓库根写全）。

## 一、面板约定：一个测试点三行

`HotreloadTestDemo` 的 `HotreloadScenarios.ets` 里，每个测试点占一行，界面渲染成三行：

| 元素 | 内容 | 例子 |
|---|---|---|
| 按钮标题 | `<编号> <测试点名称>` | `A01 基本函数体修改` |
| 灰字说明 | `修改内容：<v1 → v2>` | `修改内容：return 1 → return 2` |
| 结果文本 | `<编号>: <语义值>`，**初始只显示「未执行（点击按钮求值）」** | 点击后 `A01: f01()=1` |

语义值是**可求值的真实调用**，不是裸常量：`A01: f01()=1`、`A02: f02(3)=3`、`C03: new C(3).val=3`。
面板初始化时不对任何函数求值，只挂占位 `A01: 未执行（点击按钮求值）`；点击按钮的瞬间才调用
`HotreloadScenarios.safeRowText(id)` 真正执行函数（异常降级成「调用异常（符号已删除或结构已变更）」）。
因此出现的值一定来自当前已加载的代码：补丁生效即变 v2，未生效仍是 v1，不会被渲染期缓存掩盖。

## 二、唯一真源：`patch_src/patch_table.py`

| 结构 | 用途 |
|---|---|
| `ROWS` | 47 个测试点的 `(编号, 测试点, 修改内容, v1 语义值, v2 语义值, mode)` |
| `V2_TABLE` | 45 条 `编号 -> 补丁后整行 ETS 代码`（C09/C10 结构变更不进主补丁） |
| `TITLE_BY_ID` | `编号 -> 按钮标题` |

`patch_src/apply_patch.py`（改源码）和工程根的 `_gen_hotreload_cases.py`（生成用例）共用这一份表，避免“补丁改的和用例断言的不是一回事”。

## 三、用例常量

| 常量 | 含义 |
|---|---|
| `CASE_ID` / `CASE_TITLE` | `A01` / `A01 基本函数体修改` |
| `CASE_POINT` / `CHANGE_DESC` | 文档里的「测试点」「修改内容」两列 |
| `ROW_ID` / `BUTTON_TEXT` | 面板行编号 / 按钮全称（点击用全称，不再按裸编号点击） |
| `OLD_TEXT` / `NEW_TEXT` | 补丁前 / 补丁后的**完整语义行**，如 `A02: f02(3)=3` → `A02: f02(3)=6` |
| `MODE` | `replace`（值应变化）、`keep`（结构变更不改）、`flow` / `flow_applied`（流程类）、`reject_*`（错误处理） |

断言方式：`BY.text(text, MatchPattern.EQUALS)` 整行精确匹配，所以 `OLD_TEXT`/`NEW_TEXT` 必须写全 `编号: 语义值`。
用例一律「先点该行按钮 → 再断言」，断言的是点击瞬间求出的值，与面板“点了才出结果”的约定一致。

## 四、覆盖矩阵（47 个面板测试点）

| 编号 | 测试点 | 修改内容 | 补丁前 | 补丁后 | 模式 |
|---|---|---|---|---|---|
'''

FLOW_HEAD = '''
## 五、流程与错误处理用例（16 条）

| 编号 | 测试点 | 修改内容 | 断言 |
|---|---|---|---|
'''

TAIL = '''
## 六、生成与校验

以下命令统一在工作目录 `debug_optimization`（仓库根，不是工程子目录）执行，路径都写全：

```powershell
cd <仓库根>\\debug_optimization

# 1) 切补丁源码（v1 -> v2），并在控制台打印完整“测试点/修改内容/语义值”对照表
python resource/project/HotreloadTestDemo/patch_src/apply_patch.py

# 2) 静态校验：面板锚点、语义值、标题、修改内容必须与 patch_table 一致
python resource/project/HotreloadTestDemo/patch_src/verify_table.py

# 3) 生成 63 对用例（写到 testcases/toolchain/hotreload/）
python resource/project/HotreloadTestDemo/_gen_hotreload_cases.py

# 4) 校验用例语法 / JSON / 类名 / 语义常量
python resource/project/HotreloadTestDemo/_validate_cases.py

# 5) 重新生成本 README（输出到 resource/project/HotreloadTestDemo/README.md）
python resource/project/HotreloadTestDemo/_gen_readme.py

# 6) 回到基线
python resource/project/HotreloadTestDemo/patch_src/apply_patch.py --restore
```

## 七、hqf 只能由 DevEco Studio 热重载会话产出

下面 5 步都在同一个工作目录 `debug_optimization`（仓库根）里执行，python 命令全部写全路径，
不需要 cd 进 `resource/project/HotreloadTestDemo`；只有第 2 步必须在 DevEco Studio 里手工触发。

```powershell
cd <仓库根>\\debug_optimization

# 第 1 步：补丁源码切 v2（控制台会打印 47 行“测试点 / 修改内容 / 语义值”对照表）
python resource/project/HotreloadTestDemo/patch_src/apply_patch.py

# 第 2 步（手工）：DevEco Studio 打开 resource/project/HotreloadTestDemo
#   debug 构建 Run 起来 → 工具栏 Hot Reload；或改动任意一个字符让它增量编译
#   产物：resource/project/HotreloadTestDemo/entry/build/default/outputs/default/entry_signed_hotReload.hqf

# 第 3 步：把新 hqf 归档为 resource/hqf/HotreloadTestDemo.hqf
#   --no-build = 不重新编译，只拷贝签名 hqf 并重写 .meta.json
python resource/project/HotreloadTestDemo/make_assets.py --no-build

# 第 4 步：源码回 v1
python resource/project/HotreloadTestDemo/patch_src/apply_patch.py --restore

# 第 5 步：确认归档产物已刷新（stale 应为 False）
python -c "import json,pathlib;m=json.loads(pathlib.Path('resource/hqf/HotreloadTestDemo.hqf.meta.json').read_text(encoding='utf-8'));print('patchVersionCode=%s stale=%s'%(m['patch']['app']['patchVersionCode'],m.get('stale')))"
```

命令行 `hvigorw assembleHqf` / `HotReloadArkTS` 均报 `00306054 Task not found`；
`PrepareQuickfix` 依赖 IDE 会话写入的 `loader.json.patchConfig`（`changedFileList` / `oldMapFilePath` / `patchAbcPath`），
`patchAbcPath` 为空时 `collectEts()` 直接返回，因此没有会话就没有补丁产物。

`resource/hqf/HotreloadTestDemo.hqf` 的 `.meta.json` 会记录 `stale`：面板改过 UI 后旧补丁必然失配，必须重新触发一次 Hot Reload。

## 八、运行

同样在 `debug_optimization` 根目录执行：

```powershell
cd <仓库根>\\debug_optimization
python main.py run -l "test_hot_reloadA01Verify;test_hot_reloadA02Verify" -sn <sn>
# 报告：reports/<timestamp>/summary_report.html
```

全量（63 条，按编号顺序拼 `;`）需要先重出 hqf，否则 `replace` 类用例会在“补丁后语义值”一步失败。

## 九、已知边界

- `C09`（类继承）、`C10`（接口实现）：修改类结构会被编译侧 `ClassStructureChanged` 拒绝，主补丁不改这两行，用例只校验“值不变 + 进程存活”。
- `J02`（补丁未加载）：CLI 没有可靠的卸载入口，未纳自动化；`J01` 用“连续加载两次”真实触发 `PATCH_HAS_LOADED`，`J03` 用“未启动应用加载”触发 `FILE_NOT_EXECUTED`，`J04` 用不存在的路径触发 `FILE_NOT_FOUND`。
- `A07/A09/A13/N04`（新增符号）、`A08/A10/N05`（删除符号）、`C11/C12`（新增/删除类）：语义值写成“未定义 / 已删除 / 可实例化”等，具体错误表现以 docs/12 的预期结果为准。
'''

FLOW = [
    ('E03', 'HAR+HSP 同时热重载', '两个模块 .hqf 同时推送加载', '进程存活 + 面板仍显示 `A01: f01()=1`'),
    ('E04', '动态 import 热重载', 'dynamic import() 模块修改', '同上'),
    ('E09', '新增 import', '新增 import 后方法匹配可能失败', '同上'),
    ('E10', '删除 import', '删除 import 后引用可能未定义', '同上'),
    ('H01', 'LoadPatch 基本流程', '`bm quickfix -a -f patch.hqf -d` 加载成功', 'A01 变为 `A01: f01()=2`'),
    ('H05', 'LoadPatch 内存缓冲加载', 'IDE 内存缓冲直传', '进程存活 + 面板仍可读'),
    ('H06', 'LoadPatch cold patch 路径', 'base 常量池未缓存', 'A01 变为 `A01: f01()=2`'),
    ('H09', 'UnloadPatch 后方法恢复', '加载 -> UnloadPatch -> 恢复 base', '进程存活 + 面板语义保持 v1'),
    ('H10', 'UnloadPatch 后全局变量恢复', '加载 -> UnloadPatch -> 变量恢复', '同上'),
    ('H11', 'LoadPatchIfNeeded 基本流程', '文件首次访问且有补丁', 'A01 变为 `A01: f01()=2`'),
    ('H12', 'LoadPatchIfNeeded 无补丁', '有补丁目录但当前文件无补丁', 'A01 保持 `A01: f01()=1`'),
    ('H14', 'CheckAndGetPatch 冷重载入口', '冷重载模式返回 patch 方法', '进程存活 + 面板仍可读'),
    ('J09', '补丁方法抛异常', '补丁方法 throw -> 异常归因 true', '进程不崩，面板仍可交互'),
    ('J01', '补丁已加载（重复加载被拒）', '已加载补丁 -> 再次 LoadPatch', '第一次成功；第二次被 `PATCH_HAS_LOADED` 拒绝，值保持 `A01: f01()=2`'),
    ('J03', 'base 文件未执行', '未启动应用 -> LoadPatch', '被 `FILE_NOT_EXECUTED` 拒绝；随后启动，值仍是 `A01: f01()=1`'),
    ('J04', '文件未找到', '补丁路径不存在', '被 `FILE_NOT_FOUND` 拒绝；应用存活，值不变'),
]


def main():
    parts = [HEAD]
    for row in ROWS:
        rid, title, change, old, new, mode = row
        parts.append('| `%s` | %s | %s | `%s` | `%s` | %s |\n' % (rid, title, change, old, new, mode))
    parts.append(FLOW_HEAD)
    parts.append('| 编号 | 测试点 | 修改内容 | 断言 |\n|---|---|---|---|\n')
    for rid, point, change, expect in FLOW:
        parts.append('| `%s` | %s | %s | %s |\n' % (rid, point, change, expect))
    parts.append(TAIL)
    out = ROOT / 'resource' / 'project' / 'HotreloadTestDemo' / 'README.md'
    out.write_text(''.join(parts), encoding='utf-8', newline='\n')
    print('[ok] README.md 已按 patch_table 重新生成：%s 行 / %s 条流程与异常 -> %s'
          % (len(ROWS), len(FLOW), out))


if __name__ == '__main__':
    main()
