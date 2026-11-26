#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate DebugTestDemo Index (flat grouped) + module pages."""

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


from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent
PAGES = ROOT / "entry/src/main/ets/pages"
PROFILE = ROOT / "entry/src/main/resources/base/profile/main_pages.json"

MODULES = [
    ("A", "A 会话管理", "SessionPage", "A 会话管理", [
        ("状态机测试", "this.scenarios.scenarioThreeStateMachine()", False),
        ("断点测试", "this.scenarios.scenarioBreakpointTest()", False),
    ]),
    ("B", "B 断点管理", "BreakpointPage", "B 断点管理", [
        ("断点测试", "this.scenarios.scenarioBreakpointTest()", False),
        ("单步调试测试", "this.scenarios.scenarioStepping()", False),
        ("状态机测试", "this.scenarios.scenarioThreeStateMachine()", False),
    ]),
    ("C", "C 单步执行", "StepPage", "C 单步执行", [
        ("单步调试测试", "this.scenarios.scenarioStepping()", False),
        ("智能步入测试", "this.scenarios.scenarioSmartStep()", False),
    ]),
    ("D", "D DropFrame", "DropFramePage", "D DropFrame", [
        ("DropFrame递归", "this.scenarios.scenarioDropFrame(5)", False),
    ]),
    ("E", "E 表达式求值", "EvaluatePage", "E 表达式求值", [
        ("表达式求值测试", "this.scenarios.testLocalScope()", False),
    ]),
    ("F", "F 异常与暂停", "ExceptionPage", "F 异常与暂停", [
        ("异常暂停测试", "this.scenarios.scenarioPauseOnExceptions()", False),
        ("未捕获异常", "this.scenarios.scenarioUncaughtException()", False),
        ("深调用栈异常", "this.scenarios.scenarioDeepCallStack(5)", False),
        ("嵌套try-catch", "this.scenarios.scenarioNestedTryCatch()", False),
    ]),
    ("G", "G 异步调用栈", "AsyncPage", "G 异步调用栈", [
        ("setTimeout异步", "this.scenarios.scenarioSetTimeoutAsync()", False),
        ("PromiseThen", "this.scenarios.scenarioPromiseThen()", False),
        ("asyncAwait", "await this.scenarios.scenarioAsyncAwait()", True),
        ("嵌套Timeout", "this.scenarios.scenarioNestedTimeout()", False),
    ]),
    ("H", "H Worker调试", "WorkerPage", "H Worker/TaskPool", [
        ("Worker启动", "this.scenarios.scenarioWorkerStart()", False),
        ("TaskPool模拟", "this.scenarios.scenarioTaskPoolLike()", False),
    ]),
    ("I", "I Sendable", "SendablePage", "I Sendable", [
        ("Sendable递增", "this.scenarios.scenarioSendable()", False),
        ("Sendable本地", "this.scenarios.scenarioSendableLocal()", False),
    ]),
    ("J", "J 跨模块调试", "CrossModulePage", "J 跨模块", [
        ("跨HAR工具", "this.scenarios.scenarioCrossModuleHar()", False),
        ("跨模块递归", "this.scenarios.scenarioCrossModuleRecurse()", False),
        ("跨模块异步", "await this.scenarios.scenarioCrossModuleAsync()", True),
    ]),
    ("K", "K 源码脚本", "ScriptPage", "K 源码与脚本", [
        ("脚本源码目标", "this.scenarios.scenarioScriptSourceTarget()", False),
    ]),
    ("L", "L WebSocket", "WebSocketPage", "L WebSocket稳定性", [
        ("断点测试", "this.scenarios.scenarioBreakpointTest()", False),
        ("状态机测试", "this.scenarios.scenarioThreeStateMachine()", False),
    ]),
    ("M", "M 跨模块交互", "CrossInteractPage", "M Debugger×Profiler", [
        ("CPU Profiler", "this.scenarios.scenarioProfilerTest()", False),
        ("Heap Alloc", "this.scenarios.scenarioHeapAllocTest()", False),
        ("断点测试", "this.scenarios.scenarioBreakpointTest()", False),
    ]),
    ("N", "N 稳定性", "StabilityPage", "N 稳定性", [
        ("稳定性压力", "this.scenarios.scenarioStabilityChurn()", False),
        ("状态机测试", "this.scenarios.scenarioThreeStateMachine()", False),
    ]),
    ("O", "O Spec覆盖", "SpecPage", "O ArkTS Spec", [
        ("块级遮蔽", "this.scenarios.scenarioBlockShadow()", False),
        ("if-else分支", "this.scenarios.scenarioIfElse(true)", False),
        ("if-else假分支", "this.scenarios.scenarioIfElse(false)", False),
        ("for-of迭代", "this.scenarios.scenarioForOf()", False),
        ("try-finally", "this.scenarios.scenarioTryFinally()", False),
        ("枚举值", "this.scenarios.scenarioEnumUse()", False),
        ("虚分派", "this.scenarios.scenarioOverrideDispatch()", False),
        ("重载值测试", "this.scenarios.scenarioReloadTest()", False),
    ]),
]


def onclick_for(label: str, call: str, is_async: bool) -> str:
    if label == "未捕获异常":
        return f"""              .onClick(() => {{
                this.statusText = 'running {label}';
                {call};
              }})"""
    if is_async:
        return f"""              .onClick(async () => {{
                this.statusText = 'running {label}';
                try {{
                  let ret = {call};
                  this.statusText = `{label}: ${{ret}}`;
                }} catch (e) {{
                  this.statusText = `{label} error: ${{e}}`;
                }}
              }})"""
    return f"""              .onClick(() => {{
                this.statusText = 'running {label}';
                try {{
                  let ret = {call};
                  this.statusText = `{label}: ${{ret}}`;
                }} catch (e) {{
                  this.statusText = `{label} error: ${{e}}`;
                }}
              }})"""


def gen_page(struct_name: str, title: str, buttons) -> str:
    btn_blocks = []
    for label, call, is_async in buttons:
        onclick = onclick_for(label, call, is_async)
        btn_blocks.append(
            f"            Button('{label}')\n"
            f"              .width('92%')\n"
            f"              .margin({{ top: 8 }})\n"
            f"{onclick}"
        )
    btns = "\n".join(btn_blocks)
    return f"""
import {{ DebugScenarios }} from '../debug/DebugScenarios';

@Entry
@Component
struct {struct_name} {{
  @State statusText: string = '{title}';
  private scenarios: DebugScenarios = new DebugScenarios();

  build() {{
    Column() {{
      Text(this.statusText)
        .fontSize(16)
        .margin({{ top: 16, bottom: 8 }})
        .padding(8)

      Scroll() {{
        Column({{ space: 4 }}) {{
{btns}
        }}
        .width('100%')
      }}
      .layoutWeight(1)
    }}
    .width('100%')
    .height('100%')
  }}
}}
"""


def _index_section(header: str, page: str, buttons, seen: set) -> str:
    nav = (
        f"            Button('进入{header}')\n"
        f"              .width('85%')\n"
        f"              .margin({{ top: 6 }})\n"
        f"              .fontSize(12)\n"
        f"              .onClick(() => {{\n"
        f"                this.getUIContext().getRouter().pushUrl({{ url: 'pages/{page}' }});\n"
        f"              }})"
    )
    btn_lines = [
        f"            Text('{header}')\n"
        f"              .fontSize(18)\n"
        f"              .fontWeight(FontWeight.Medium)\n"
        f"              .margin({{ top: 16, bottom: 4 }})",
        nav,
    ]
    for label, call, is_async in buttons:
        if label in seen:
            continue
        seen.add(label)
        onclick = onclick_for(label, call, is_async)
        btn_lines.append(
            f"            Button('{label}')\n"
            f"              .width('85%')\n"
            f"              .margin({{ top: 8 }})\n"
            f"{onclick}"
        )
    return "\n".join(btn_lines)


def gen_index_flat() -> str:
    """Flat Index: module headers + all buttons (hypium-friendly, no router)."""
    seen: set = set()
    sections = [_index_section(header, page, buttons, seen) for _k, header, page, _t, buttons in MODULES]
    body = "\n\n".join(sections)
    return f"""
import {{ DebugScenarios }} from '../debug/DebugScenarios';

@Entry
@Component
struct Index {{
  @State message: string = 'DebugTestDemo';
  @State statusText: string = '';
  private scenarios: DebugScenarios = new DebugScenarios();

  build() {{
    Column({{ space: 4 }}) {{
      Text(this.message)
        .fontSize(24)
        .fontWeight(FontWeight.Bold)
        .margin({{ top: 36, bottom: 4 }})

      Text('docs/11 A–O 调试场景；分类页可进入，下方按钮可直接触发')
        .fontSize(13)
        .fontColor(Color.Gray)
        .margin({{ bottom: 4 }})

      Text(this.statusText)
        .fontSize(14)
        .fontColor(Color.Gray)
        .margin({{ bottom: 4 }})

      Scroll() {{
        Column({{ space: 2 }}) {{
{body}
        }}
        .width('100%')
      }}
      .layoutWeight(1)
    }}
    .width('100%')
    .height('100%')
  }}
}}
"""


def main():
    PAGES.mkdir(parents=True, exist_ok=True)
    (PAGES / "Index.ets").write_text(gen_index_flat(), encoding="utf-8")
    routes = ["pages/Index"]
    for _k, _btn, page, title, buttons in MODULES:
        (PAGES / f"{page}.ets").write_text(gen_page(page, title, buttons), encoding="utf-8")
        routes.append(f"pages/{page}")
    PROFILE.write_text(json.dumps({"src": routes}, indent=4) + "\n", encoding="utf-8")
    print(f"Generated flat Index + {len(MODULES)} pages; unique Index buttons preserved for hypium")


if __name__ == "__main__":
    main()
