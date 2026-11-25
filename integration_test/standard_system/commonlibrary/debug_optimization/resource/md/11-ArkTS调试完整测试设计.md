# ArkTS 语言 Debug 调试 — 完整测试设计

> 基于 `01-debug调试知识库.md` + 源码分析（`arkcompiler_ets_runtime`、`arkcompiler_toolchain`、`arkcompiler_runtime_core`、`ability_ability_runtime`）+ `arkts-static-spec`/`arkts-dynamic-reference`/`arkts-interop-spec` 语法规范
> 测试工程：`debug-test-project/`（24 场景按钮）、`debug-evaluate-test/`（Evaluate 专项）
> 已有专项设计：`02-Evaluate表达式求值-测试设计.md`（202 点）、`03-条件断点-测试设计.md`（73 点）
> **执行手册**：`11b-CDP命令序列补充.md` — 为本文每个测试点补充精确 CDP JSON 请求/响应序列 + Python 自动化代码
> 协议：Chrome 开发者工具 Protocol (CDP) — Debugger 域

---

## 0. 文档定位与范围

本文档是 ArkTS 调试器的**完整测试设计**（"测什么"），覆盖知识库 `01-debug调试知识库.md` 的全部功能维度。Evaluate 表达式求值和条件断点已有独立专项设计（02/03），本文档引用并补充其余维度，形成完整闭环。

> **配套执行手册**：`11b-CDP命令序列补充.md`（"怎么测"）为本文 A-N 维度的代表性测试点提供了精确的 CDP JSON 请求/响应序列、验证条件及 Python 自动化伪代码。阅读某个测试点时，可按编号（如 `A01`）在 11b 中查找对应的 CDP 执行序列。详见 [11b 覆盖地图](11b-CDP命令序列补充.md#覆盖地图)。

### 0.1 调试器架构概览

```
DevTools/IDE
    │ WebSocket (CDP)
    ▼
┌─────────────────────────────────────────────────────────┐
│  arkcompiler_toolchain (Inspector 层)                    │
│  ├─ WsServer / ConnectServer (传输层)                    │
│  ├─ ProtocolHandler (CDP 命令分发)                        │
│  ├─ DebuggerImpl (Dynamic VM) / Inspector (Static VM)    │
│  ├─ JSPtHooks (运行时事件回调)                            │
│  ├─ SingleStepper / HybridSingleStepper (单步控制)       │
│  └─ DebuggerExecutor (变量读写)                           │
├─────────────────────────────────────────────────────────┤
│  arkcompiler_ets_runtime (运行时层)                      │
│  ├─ JSDebugger (断点/单步/条件求值)                       │
│  ├─ DebuggerApi (栈/帧/作用域/模块变量)                   │
│  ├─ JsDebugManager (调试模式/混合栈/信号状态)             │
│  ├─ NotificationManager (事件分发)                       │
│  ├─ DropframeManager (DropFrame 状态管理)                 │
│  ├─ HotReloadManager (热重载)                             │
│  └─ EcmaInterpreter::NotifyBytecodePcChanged (每指令回调) │
├─────────────────────────────────────────────────────────┤
│  arkcompiler_runtime_core (静态核心层)                     │
│  ├─ Debugger (静态 VM 断点/单步/属性监视)                  │
│  ├─ Inspector (静态 CDP 实现)                             │
│  ├─ BreakpointStorage / ConditionalBreakpoint             │
│  ├─ DebuggableThread (线程暂停/恢复)                      │
│  └─ ObjectRepository (对象序列化)                          │
└─────────────────────────────────────────────────────────┘
```

### 0.2 CDP 协议方法清单

| 方法 | 源码位置 | 说明 |
|------|---------|------|
| `Debugger.enable` | `debugger_impl.cpp:1178` | 进入 ENABLED 态，恢复 pending 断点 |
| `Debugger.disable` | `debugger_impl.cpp:1235` | 进入 DISABLED 态，保存断点为 pending |
| `Debugger.setBreakpointByUrl` | `debugger_impl.cpp:1437` | 按 URL+行号设断点，返回 breakpointId |
| `Debugger.setBreakpoint` | `debugger_impl.cpp` (via SetBreakpoint) | 按 location 设断点 |
| `Debugger.removeBreakpoint` | `debugger_impl.cpp:1342` | 按 breakpointId 移除 |
| `Debugger.removeBreakpointsByUrl` | `debugger_impl.cpp:1381` | 按 URL 移除所有断点 |
| `Debugger.getPossibleBreakpoints` | `debugger_impl.cpp:1289` | 返回范围内的可断点位置 |
| `Debugger.getScriptSource` | `debugger_impl.cpp:1320` | 获取脚本源码 |
| `Debugger.setBreakpointsActive` | `debugger_impl.cpp:1489` | 激活/停用所有断点 |
| `Debugger.stepInto` | `debugger_impl.cpp:1687` | 单步进入 |
| `Debugger.stepOver` | `debugger_impl.cpp:1737` | 单步跳过 |
| `Debugger.stepOut` | `debugger_impl.cpp:1717` | 单步跳出 |
| `Debugger.smartStepInto` | `debugger_impl.cpp:1707` | 智能步入 |
| `Debugger.resume` | `debugger_impl.cpp:1406` | 恢复执行 |
| `Debugger.pause` | `debugger_impl.cpp:1333` | 主动暂停 |
| `Debugger.evaluateOnCallFrame` | `debugger_impl.cpp:1245` | PAUSED 时表达式求值（见 02） |
| `Debugger.setPauseOnExceptions` | `debugger_impl.cpp:1675` | 异常暂停设置 |
| `Debugger.setAsyncCallStackDepth` | `debugger_impl.cpp:1581` | 异步调用栈深度 |
| `Debugger.continueToLocation` | `debugger_impl.cpp:1172` | 继续到指定位置 |
| `Debugger.dropFrame` | `debugger_impl.cpp:1774` | DropFrame（重启帧） |
| `Debugger.callFunctionOn` | `debugger_impl.cpp:1818` | 在帧上调用函数 |
| `Debugger.setMixedDebugEnabled` | `debugger_impl.cpp:1757` | 混合调试开关 |
| `Debugger.setSkipAllPauses` | `debugger_impl.cpp:1681` | 跳过所有暂停 |
| `Debugger.setNativeRange` | `debugger_impl.cpp:1660` | Native 范围设置 |
| `Debugger.resetSingleStepper` | `debugger_impl.cpp:1666` | 重置单步状态 |
| `Debugger.setSymbolicBreakpoints` | `debugger_impl.cpp:1552` | 符号断点设置 |
| `Debugger.removeSymbolicBreakpoints` | `debugger_impl.cpp:1566` | 符号断点移除 |
| `Debugger.saveAllPossibleBreakpoints` | `debugger_impl.cpp:1537` | 保存所有可断点位置 |
| `Debugger.setBlackboxPatterns` | `debugger_impl.cpp:1752` | 黑盒模式设置 |

---

## 1. 测试维度总览

| 维度 | 测试点数 | 优先级 | 说明 | 专项设计引用 | CDP 序列 |
|------|---------|--------|------|-------------|---------|
| A. 会话管理 | 18 | P0 | enable/disable 三态机、WebSocket 连接/断连/重连 | — | [11b §A](11b-CDP命令序列补充.md#a-会话管理--cdp-命令序列18-点) |
| B. 断点管理 | 22 | P0 | set/remove/条件/getPossibleBreakpoints/sendable/符号断点 | 03（条件断点 73 点） | [11b §B](11b-CDP命令序列补充.md#b-断点管理--cdp-命令序列22-点) |
| C. 单步执行 | 20 | P0 | stepInto/Over/Out/smartStepInto/continueToLocation/混合栈 | — | [11b §C](11b-CDP命令序列补充.md#c-单步执行--cdp-命令序列20-点) |
| D. DropFrame | 12 | P0 | DropFrame 递归回退/跨模块/Sendable 限制 | — | [11b §D](11b-CDP命令序列补充.md#d-dropframe--cdp-命令序列12-点) |
| E. 表达式求值与作用域 | 202 | P0 | 作用域/类型覆盖/运算/修改/错误处理/边界压力/Spec 覆盖 | 02（完整 202 点） | [02 专项](02-Evaluate表达式求值-测试设计.md) |
| F. 异常与暂停 | 16 | P0 | pause/setPauseOnExceptions/异常栈/异步暂停 | — | [11b §F](11b-CDP命令序列补充.md#f-异常与暂停--cdp-命令序列16-点) |
| G. 异步调用栈 | 12 | P1 | setAsyncCallStackDepth/Promise 链/setTimeout/async/await | — | [11b §G](11b-CDP命令序列补充.md#g-异步调用栈--cdp-命令序列12-点) |
| H. 多线程与 Worker | 14 | P0 | Worker VM 独立断点/TaskPool 调试/跨 VM 隔离 | — | [11b §H](11b-CDP命令序列补充.md#h-多线程与-worker--cdp-命令序列14-点) |
| I. Sendable 对象调试 | 10 | P0 | Sendable 断点/对象展示/DropFrame 限制/跨线程 | — | [11b §I](11b-CDP命令序列补充.md#i-sendable-对象调试--cdp-命令序列10-点) |
| J. 跨模块调试 | 16 | P1 | HAR/HSP 跨模块断点/单步/Evaluate/DropFrame | — | [11b §J](11b-CDP命令序列补充.md#j-跨模块调试--cdp-命令序列16-点) |
| K. 源码与脚本管理 | 10 | P1 | getScriptSource/ScriptParsed 事件/pending 断点 | — | [11b §K](11b-CDP命令序列补充.md#k-源码与脚本管理--cdp-命令序列10-点) |
| L. WebSocket 稳定性 | 14 | P1 | 断连风暴/握手/大小写/门控/重连恢复 | — | [11b §L](11b-CDP命令序列补充.md#l-websocket-稳定性--cdp-命令序列14-点) |
| M. 跨模块交互 | 18 | P1 | CPU 性能采样/堆快照分析（HeapProfiler）/Crash/SourceMap/taihe 共存 | — | [11b §M](11b-CDP命令序列补充.md#m-跨模块交互--cdp-命令序列18-点) |
| N. 稳定性测试 | 16 | P2 | 长会话/并发增删/enable-disable 循环/内存/信号 | — | [11b §N](11b-CDP命令序列补充.md#n-稳定性测试--cdp-命令序列16-点) |
| O. ArkTS Spec 覆盖 | 40 | P0-P1 | 静态/动态语法规范在调试中的验证 | 02-J 系列（36+24 点） | [11b §O](11b-CDP命令序列补充.md#o-arkts-spec-规范覆盖--cdp-命令序列40-点) |
| **合计** | **440** | | | | |

> 02（Evaluate 202 点）+ 03（条件断点 73 点）已独立成文，本文不重复列举，仅引用编号。本文新增 **440 - 202 - 73 = 165** 个测试点（A-D、F-N 维度），加上 O 维度 Spec 覆盖的增量部分。

---

## 2. 详细测试点

> 以下各维度测试点定义了"测什么"（操作、预期、源码路径）。每个测试点的精确 CDP JSON 请求/响应序列详见 **`11b-CDP命令序列补充.md`** 对应章节。测试点编号（如 A01）在两文件间一一对应。

### A. 会话管理（18 点）

> 源码：`debugger_impl.cpp:1178-1235`（Enable/Disable）、`ws_server.cpp`（WsServer）、`websocket_server.cpp`（WebSocketServer）、`connect_server.cpp`（ConnectServer）

#### A-1. enable/disable 三态机（10 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| A01 | enable 进入 ENABLED | `Debugger.enable` → 设断点 → 触发 | 断点命中，收到 `paused` 事件 | `debugger_impl.cpp:1178` |
| A02 | enable 幂等 | 已 ENABLED 再 enable | no-op，不报错 | `debugger_impl.cpp:1185` |
| A03 | disable 保存 pending | enable → 设断点 → disable → enable | disable 期间断点存为 pending；enable 后恢复 | `debugger_impl.cpp:1235` |
| A04 | disable 清除单步 | stepInto → 中途 disable | 单步状态清除；回到 RUNNING | `debugger_impl.cpp:1247` |
| A05 | disable→enable 断点恢复 | 设 3 个断点 → disable → enable → 触发 | 3 个断点全部恢复命中 | `SavePendingBreakpoints:1591` |
| A06 | PAUSED 态 disable | 命中断点 PAUSED → disable | 先 resume 再 disable；不卡死 | `debugger_impl.cpp:1245` |
| A07 | 100 次 enable↔disable | 循环 100 次 | 三态机回 ENABLED；断点全清；无 stale | — |
| A08 | enable 后 ScriptParsed | enable → 加载脚本 | 收到 `ScriptParsed` 事件含 scriptId/url | `NotifyScriptParsed:83` |
| A09 | enable 后 pending 断点自动设 | enable 前 setBreakpointByUrl | enable 后 pending 断点自动 resolve | `ProcessSingleBreakpoint:1608` |
| A10 | disable 后事件静默 | disable → 触发断点位置 | 无 `paused` 事件；不崩溃 | `AllowNotify:1069` 返回 false |

#### A-2. WebSocket 连接与会话（8 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| A11 | WebSocket 连接建立 | 开发者工具 连接 inspector | `WsServer::RunServer` 接受连接；handshake 成功 | `ws_server.cpp:34` |
| A12 | 多客户端连接 | 2 个 开发者工具 同时连接 | 仅一个活跃连接；另一个拒绝或排队 | `websocket_server.cpp:180` |
| A13 | 断连后事件静默 | 调试中杀 WebSocket 连接 | `AllowNotify()` 返回 false → `paused` 事件静默丢弃 | `debugger_impl.cpp:1069` |
| A14 | 重连后恢复通知 | 断连 → 重连 → 触发断点 | 重连后 `paused` 事件恢复发送 | `ws_server.cpp:77` |
| A15 | handshake 大小写不敏感 | 发送 `Upgrade` vs `upgrade` | WebSocket handshake 大小写不敏感 | `handshake_helper.cpp` |
| A16 | Unix socket 连接 | 通过 socketpair 连接 | `InitUnixWebSocket` 接受连接 | `websocket_server.cpp:278` |
| A17 | 连接超时 | 连接后不发 handshake | 超时后连接关闭；不泄漏 | — |
| A18 | 断连后调试器状态 | 断连 → 重连 → 检查断点 | 断点配置不丢失；重连后完整恢复 | — |

---

### B. 断点管理（22 点）

> 源码：`js_debugger.cpp:24-96`（SetBreakpoint/RemoveBreakpoint）、`debugger_impl.cpp:1437-1489`（SetBreakpointByUrl）、`breakpoint_storage.cpp:24-123`（静态断点存储）
> 条件断点详见 `03-条件断点-测试设计.md`（73 点）

#### B-1. 基础断点操作（8 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| B01 | 设断点并命中 | `setBreakpointByUrl(url, line)` → 触发 | 返回 `breakpointId`；命中时 `paused` 事件 | `debugger_impl.cpp:1437` |
| B02 | 断点 CallFrame 验证 | 命中断点 → 检查 `paused` 事件 | CallFrame 链含函数名/位置/this/scope | `GenerateCallFrame:169` |
| B03 | 移除断点 | 设断点 → `removeBreakpoint(id)` → 触发 | 不再命中；无 `paused` 事件 | `debugger_impl.cpp:1342` |
| B04 | 按 URL 移除全部 | 设 3 个同 URL 断点 → `removeBreakpointsByUrl` | 全部移除 | `debugger_impl.cpp:1381` |
| B05 | 重复设断点 | 同位置设两次 | 返回相同或新 breakpointId；不重复命中 | `js_debugger.cpp:24` |
| B06 | 断点设到空行/注释行 | 在空行设断点 | 安全降级或返回最近可断点位置 | `GetPossibleBreakpoints:1289` |
| B07 | 断点设到不存在的行 | lineNumber 超出文件行数 | 返回错误或安全降级 | — |
| B08 | 断点设到不存在的 URL | 不存在的 url | 返回 `"Breakpoint not found."` | `debugger_impl.cpp:1450` |

#### B-2. 可断点位置枚举（4 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| B09 | getPossibleBreakpoints | 请求范围内可断点位置 | 返回 `BreakLocation` 列表 | `debugger_impl.cpp:1289` |
| B10 | getPossibleAndSetBreakpointByUrl | 请求并设置 | 一步完成获取+设置 | `debugger_impl.cpp:1495` |
| B11 | saveAllPossibleBreakpoints | 保存所有可断点 | 全部保存；enable 后恢复 | `debugger_impl.cpp:1537` |
| B12 | 非可断点位置设断点 | 在声明语句行设断点 | 自动跳到最近可执行行 | — |

#### B-3. 断点激活控制（4 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| B13 | setBreakpointsActive(false) | 激活=false → 触发断点 | 断点不命中（全局停用） | `debugger_impl.cpp:1489` |
| B14 | setBreakpointsActive(true) | 激活=false → true → 触发 | 恢复命中 | 同上 |
| B15 | setSkipAllPauses | setSkipAllPauses(true) → 触发 | 跳过所有暂停（一次性或持久） | `debugger_impl.cpp:1681` |
| B16 | setSkipAllPauses 恢复 | skipAll → false → 触发 | 恢复正常暂停 | 同上 |

#### B-4. 符号断点（3 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| B17 | setSymbolicBreakpoints | 设符号断点（函数名匹配） | 匹配函数入口处命中 | `debugger_impl.cpp:1552` |
| B18 | removeSymbolicBreakpoints | 移除符号断点 | 不再命中 | `debugger_impl.cpp:1566` |
| B19 | 符号断点 + 普通断点共存 | 同时设符号+普通断点 | 各自独立命中 | `js_debugger.cpp:324` |

#### B-5. 多断点组合（3 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| B20 | 同一函数多行断点 | 在函数不同行设断点 | 各行独立命中 | — |
| B21 | 多文件断点 | 在 3 个不同文件设断点 | 各文件触发时命中 | — |
| B22 | 运行中动态增删断点 | 命中断点 PAUSED → 新增断点 → remove → resume | 新断点下次命中；remove 的不命中 | `js_debugger.cpp:72` |

---

### C. 单步执行（20 点）

> 源码：`debugger_impl.cpp:1687-1760`（StepInto/Over/Out/SmartStepInto）、`js_debugger.cpp:200-237`（HandleStep）、`hybrid_single_stepper.cpp`（混合栈单步）、`js_single_stepper.h`（SingleStepper）

#### C-1. 基础单步（8 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| C01 | stepInto 进入子函数 | 断点命中 → stepInto | 进入被调用函数第一行；CallFrame 深度+1 | `debugger_impl.cpp:1687` |
| C02 | stepOver 跳过子函数 | 同上 → stepOver | 跳过子函数；回到调用点下一行 | `debugger_impl.cpp:1737` |
| C03 | stepOut 跳出当前函数 | 深层断点 → stepOut | 跳出当前函数；回到调用点 | `debugger_impl.cpp:1717` |
| C04 | resume 恢复执行 | 断点命中 → resume | 恢复到 RUNNING；到下一断点或结束 | `debugger_impl.cpp:1406` |
| C05 | continueToLocation | 命中断点 → continueToLocation(line) | 继续到指定行暂停 | `debugger_impl.cpp:1172` |
| C06 | stepInto 到最深层 | 连续 stepInto 到递归基线 | 每层 CallFrame+1；基线不再进入 | — |
| C07 | stepOver 在循环中 | 循环断点 → stepOver | 跳过循环体单次迭代 | — |
| C08 | stepOut 从循环中 | 循环中断点 → stepOut | 跳出循环函数 | — |

#### C-2. 智能步入（2 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| C09 | smartStepInto | 一行含多个函数调用 → smartStepInto | 智能选择第一个可步入的函数 | `debugger_impl.cpp:1707` |
| C10 | smartStepInto 多级 | 连续 smartStepInto | 逐个进入函数 | 同上 |

#### C-3. 单步状态管理（4 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| C11 | resetSingleStepper | stepInto → 中途 resetSingleStepper | 单步状态清除；回到 RUNNING | `debugger_impl.cpp:1666` |
| C12 | 单步后断点命中 | stepInto → 下一行有断点 | 暂停在断点处（断点优先于单步） | `js_debugger.cpp:200` |
| C13 | 单步范围检查 | stepOver 时行号在 SingleStepper 范围内 | `InStepRange` 返回 true | `js_single_stepper.h:54` |
| C14 | 单步跨函数返回 | stepOver → 子函数返回 → 回到调用行 | 正确回到调用行 | `HandleStep:200` |

#### C-4. 混合栈单步（6 点）

> 源码：`hybrid_single_stepper.cpp:24-52`、`debugger_impl.cpp:1757`（SetMixedDebugEnabled）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| C15 | 跨 JS→ETS stepInto | ETS 调用 JS 函数 → stepInto | `HybridSingleStepFlag` 正确设置；进入 JS 帧 | `hybrid_single_stepper.cpp:36` |
| C16 | 跨 ETS→JS stepInto | JS 调用 ETS 函数 → stepInto | 正确切换到 ETS 帧 | 同上 |
| C17 | 同语言内 stepInto | ETS 内部函数 → stepInto | `HybridSingleStepFlag` **不残留** | `GetHybridSingleStepFlag:36` |
| C18 | setMixedDebugEnabled(true) | 开启混合调试 | 混合栈功能可用 | `debugger_impl.cpp:1757` |
| C19 | 混合栈 CallFrame 链 | 混合调试下断点命中 | CallFrame 链含 JS+ETS 帧 | `GenerateHybridFrames:170` |
| C20 | 不跨边界 flag 不残留 | 同语言单步后检查 flag | flag 被清除；不影响后续单步 | `SetHybridSingleStepFlag:52` |

---

### D. DropFrame（12 点）

> 源码：`debugger_impl.cpp:1774`（DropFrame）、`dropframe_manager.cpp:72-340`（DropframeManager）、`debuggable_thread.cpp`（静态 DropFrame）

#### D-1. 基础 DropFrame（6 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| D01 | 递归中 DropFrame | 递归到第 5 层 → DropFrame | 回退到第 4 层重新执行；CallFrame 深度-1 | `debugger_impl.cpp:1774` |
| D02 | DropFrame 后变量恢复 | DropFrame → 检查局部变量 | 局部变量恢复到调用前状态 | `dropframe_manager.cpp:150` |
| D03 | DropFrame 后 Lexical 变量 | DropFrame → 检查 let/const | Lexical 变量记录合并正确 | `MergeLexModifyRecordOfTopFrame:240` |
| D04 | DropFrame 最深层 | 在递归基线 DropFrame | 安全回退；不越界 | — |
| D05 | 连续 DropFrame | 连续 DropFrame 3 次 | 逐层回退 3 层 | — |
| D06 | DropFrame 后 resume | DropFrame → resume | 从回退点重新执行 | — |

#### D-2. DropFrame 边界与限制（6 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| D07 | DropFrame 在根帧 | 在最外层函数 DropFrame | 返回错误或 no-op | `dropframe_manager.cpp:150` |
| D08 | DropFrame Promise 队列 | DropFrame 后检查 Promise 队列 | `PromiseQueueSizeRecord` 恢复正确 | `dropframe_manager.cpp:279` |
| D09 | DropFrame 在 Sendable 方法 | Sendable 方法内 DropFrame | 返回 `"Not yet support sendable method"` | `dropframe_manager.cpp:328` |
| D10 | DropFrame 后 MethodType 检查 | DropFrame → 检查 MethodType | `CheckIsSendableMethod` 正确 | `dropframe_manager.cpp:328` |
| D11 | DropFrame 中 NewLexEnv | DropFrame 含 newlexenv 指令的帧 | `IsNewlexenvOpcode` 检查正确 | `dropframe_manager.cpp:22` |
| D12 | DropFrame 中 StLexVar | DropFrame 含 stlexvar 指令的帧 | `IsStlexvarOpcode` 检查正确 | `dropframe_manager.cpp:36` |

---

### F. 异常与暂停（16 点）

> 源码：`debugger_impl.cpp:1333`（Pause）、`debugger_impl.cpp:1675`（SetPauseOnExceptions）、`debugger_impl.cpp:312`（CheckPauseOnException）、`js_debugger.cpp:189`（HandleExceptionThrowEvent）

#### F-1. 主动暂停（4 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| F01 | pause 主动暂停 | RUNNING → `Debugger.pause` | 立即进入 PAUSED；收到 `paused` 事件 | `debugger_impl.cpp:1333` |
| F02 | pause 后 CallFrame | pause → 检查 CallFrame | CallFrame 链正确（当前执行位置） | — |
| F03 | pause 后 resume | pause → resume | 恢复 RUNNING | `debugger_impl.cpp:1406` |
| F04 | pause 在循环中 | 循环中 pause | 暂停在当前迭代位置 | — |

#### F-2. 异常暂停（8 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| F05 | setPauseOnExceptions(all) | 设为 all → throw Error | throw 时自动暂停 | `debugger_impl.cpp:1675` |
| F06 | setPauseOnExceptions(uncaught) | 设为 uncaught → throw+catch | catch 的异常不暂停；uncaught 暂停 | 同上 |
| F07 | setPauseOnExceptions(none) | 设为 none → throw | 不暂停 | 同上 |
| F08 | 异常暂停 CallFrame | throw 时暂停 → 检查栈 | CallFrame 含异常抛出点 | `CheckPauseOnException:312` |
| F09 | 异常暂停后 stepOver | 异常暂停 → stepOver | 跳过异常处理 | — |
| F10 | 异常暂停后 resume | 异常暂停 → resume | 继续异常传播 | — |
| F11 | try-catch-finally 异常暂停 | 在 try 块 throw → 暂停 | 暂停在 throw 行；catch 块可见 | — |
| F12 | 嵌套 try-catch 异常 | 嵌套 try → 内层 throw → 暂停 | 暂停在内层 throw | — |

#### F-3. 异常边界（4 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| F13 | throw null | `throw null` | ArkTS 不允许 throw null（编译错误）；若运行时抛出则安全处理 | `semantics.md` |
| F14 | throw undefined | `throw undefined` | 同上 | — |
| F15 | throw 非 Error 对象 | `throw {code:1}` | ArkTS 要求 throw Error 类型；运行时安全处理 | `statements.md` |
| F16 | 未捕获异常传播 | uncaught exception → 暂停 | 暂停在 uncaught 异常点；CallFrame 含传播链 | `HandleExceptionThrowEvent:189` |

---

### G. 异步调用栈（12 点）

> 源码：`debugger_impl.cpp:1581`（SetAsyncCallStackDepth）、`js_pt_hooks.cpp:144`（GenerateAsyncFrames）、`js_debugger_manager.h:140`（IsAsyncStackTrace）

#### G-1. 异步调用栈设置（3 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| G01 | setAsyncCallStackDepth(8) | 设深度=8 → 触发异步暂停 | `paused` 事件含 `asyncStackTrace` | `debugger_impl.cpp:1581` |
| G02 | setAsyncCallStackDepth(0) | 设深度=0 → 触发异步暂停 | 无 `asyncStackTrace` | 同上 |
| G03 | setAsyncCallStackDepth(大值) | 设深度=32 | 不超限；按实际链深度返回 | — |

#### G-2. setTimeout 异步链（3 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| G04 | setTimeout 1 层 | setTimeout 回调中断点 | 异步栈含 1 层 setTimeout 调用者 | `GenerateAsyncFrames:144` |
| G05 | setTimeout 3 层 | 嵌套 setTimeout 3 层 | 异步栈含 3 层链 | 同上 |
| G06 | setTimeout + 同步栈 | 同步调用 + setTimeout 回调 | 异步栈正确衔接同步栈 | — |

#### G-3. Promise/async 异步链（6 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| G07 | Promise.then 链 | Promise.then 回调中断点 | 异步栈含 Promise resolve 上下文 | `GenerateAsyncFrames:144` |
| G08 | async/await 链 | async 函数 await 后断点 | 异步栈含 async 函数调用链 | — |
| G09 | Promise 链深度 >8 | 深度 >8 的 Promise 链 | 截断到 8 层（depth=8） | — |
| G10 | Promise reject 异步栈 | Promise reject 回调中断点 | 异步栈含 reject 上下文 | — |
| G11 | Promise.all 异步栈 | Promise.all 回调中断点 | 异步栈含 all 上下文 | — |
| G12 | async CORO 跨 Worker | async 函数 await 后 CORO 迁移 | 异步栈跨 Worker 时正确（若支持） | `concurrency.md` CORO 可跨 Worker |

---

### H. 多线程与 Worker 调试（14 点）

> 源码：`js_debugger_manager.h:65-216`（JsDebugManager）、`debugger_impl.cpp`（Worker 调试）、`debug-test-project/BREAKPOINT_GUIDE.md`（按钮 7-10）

#### H-1. Worker 基础调试（6 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| H01 | Worker 内设断点 | Worker 脚本设断点 → 触发 | 仅 Worker VM 命中；主线程不暂停 | `js_debugger_manager.h:110` |
| H02 | Worker 断点不跨 VM | Worker A 设断点 → Worker B 执行同代码 | Worker B 不暂停（独立 VM） | — |
| H03 | 主线程+Worker 同时暂停 | 两线程同时命中不同断点 | 各自 CallFrame 独立；不串帧 | — |
| H04 | Worker 内 stepInto | Worker 命中 → stepInto | Worker VM 内正确单步 | — |
| H05 | Worker 内 evaluate | Worker PAUSED → evaluate | 返回 Worker 作用域内变量值 | 02-H01~H06 |
| H06 | Worker 创建时调试 | `new Worker` 行断点 | `AddJsDebuggerManager(tid)` 被调用 | `js_debugger_manager.h` |

#### H-2. TaskPool 调试（4 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| H07 | TaskPool 任务断点 | TaskPool 任务函数设断点 → 分发 | TaskPool 线程命中 | — |
| H08 | TaskPool stepInto | TaskPool 命中 → stepInto | 正确进入子函数 | — |
| H09 | TaskPool 异常暂停 | TaskPool 任务内 throw → setPauseOnExceptions | TaskPool 线程暂停 | — |
| H10 | TaskPool 完成后回调 | `await batchProcess` 行断点 | 主线程暂停在 await 恢复点 | — |

#### H-3. 多线程边界（4 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| H11 | 多 Worker 条件断点 | W1/W2 各设条件断点 | 各独立命中 | 03-H01~H02 |
| H12 | Worker 退出后断点 | Worker terminate → 断点 | Worker 退出后断点不命中；不崩溃 | — |
| H13 | EAWorker 调试 | EAWorker 内断点 | EAWorker 线程命中 | `concurrency.md` EAWorker API |
| H14 | SharedHeap 对象调试 | 多 Worker 访问 SharedHeap 对象 → 断点 | 跨线程对象展示正确 | — |

---

### I. Sendable 对象调试（10 点）

> 源码：`js_debugger_manager.h:216`（CheckIsSendableMethod）、`dropframe_manager.cpp:323-334`（Sendable MethodType 管理）、`debugger_impl.cpp:194`（NotifyScriptParsedBySendable）

#### I-1. Sendable 断点（4 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| I01 | Sendable 模块断点 | Sendable 模块设断点 → 触发 | 命中正确；`ScriptParsed` 事件含 sendable 标记 | `NotifyScriptParsedBySendable:194` |
| I02 | Sendable 方法内 evaluate | Sendable 方法 PAUSED → evaluate | 求值结果正确；不乱码 | — |
| I03 | Sendable 对象 hover | Sendable 对象 → hover | 显示 `[Sendable]` 标签 | — |
| I04 | Sendable 跨线程访问 | Sendable 对象跨线程 → 断点 | 对象展示正确；不崩溃 | — |

#### I-2. Sendable DropFrame 限制（3 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| I05 | Sendable 方法 DropFrame | Sendable 方法 → DropFrame | 返回 `"Not yet support sendable method"` | `dropframe_manager.cpp:328` |
| I06 | Sendable MethodType 检查 | 进入 Sendable 方法 → 检查 | `CheckIsSendableMethod` 返回 true | `dropframe_manager.cpp:328` |
| I07 | Sendable MethodType 弹出 | 退出 Sendable 方法 → 检查 | `PopMethodType` 清除标记 | `dropframe_manager.cpp:334` |

#### I-3. Sendable 边界（3 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| I08 | Sendable + 非 Sendable 混合 | 混合代码中断点 | Sendable 和非 Sendable 帧正确区分 | — |
| I09 | Sendable Promise 队列 | Sendable 方法 DropFrame → Promise 队列 | `PromiseQueueSizeRecord` 正确 | `dropframe_manager.cpp:279` |
| I10 | Sendable 方法 entry/exit | 进入/退出 Sendable 方法 | `SendableMethodEntry` hook 正确触发 | `js_pt_hooks.cpp:126` |

---

### J. 跨模块调试（16 点）

> 测试工程：`debug-test-project/`（entry HAP + library HAR + shared HSP）
> 参考：`BREAKPOINT_GUIDE.md` 按钮 13-24

#### J-1. 跨 HAR 模块（8 点）

| # | 测试点 | 操作 | 预期 | 工程代码 |
|---|--------|------|------|---------|
| J01 | HAR 跨模块断点 | HAR 模块设断点 → entry 调用 | 命中；CallFrame 含 entry→HAR | `CrossModuleHarScenarios.ets` |
| J02 | HAR 跨模块 stepInto | entry → stepInto → 进入 HAR 函数 | 正确进入 HAR 函数 | 同上 |
| J03 | HAR 跨模块 Evaluate | HAR 函数 PAUSED → evaluate | 作用域链含 HAR Module 层 | 同上 |
| J04 | HAR 跨模块 DropFrame | HAR 递归 → DropFrame | 从 HAR 递归层回退 | 同上 |
| J05 | HAR 跨模块异步栈 | HAR 内 async → 断点 | 异步栈含 entry→HAR→Promise | 同上 |
| J06 | HAR 工具函数调用 | `HarUtil.process` 设断点 | 跨模块工具函数命中 | `HarUtils.ets` |
| J07 | HAR 对象创建 | `HarDataModel` constructor 断点 | 跨模块对象构造命中 | `HarDataModel.ets` |
| J08 | HAR 内 Worker | HAR 内创建 Worker → 断点 | 跨模块+跨 VM 命中 | `CrossModuleHarScenarios.ets` |

#### J-2. 跨 HSP 模块（8 点）

| # | 测试点 | 操作 | 预期 | 工程代码 |
|---|--------|------|------|---------|
| J09 | HSP 动态加载后断点 | `dynamic import` HSP → 设断点 | HSP 加载后调试器路径正确 | `HspCrossModuleScenarios.ets` |
| J10 | HSP 跨模块 stepInto | entry → stepInto → 进入 HSP 函数 | 正确进入 HSP 函数 | 同上 |
| J11 | HSP 跨模块 Evaluate | HSP 函数 PAUSED → evaluate | 作用域链含 HSP Module 层 | 同上 |
| J12 | HSP 跨模块 DropFrame | HSP 递归 → DropFrame | 从 HSP 递归层回退 | 同上 |
| J13 | HSP 跨模块异步栈 | HSP 内 async → 断点 | 异步栈含 entry→HSP→Promise | 同上 |
| J14 | HSP 页面生命周期 | HSP 页面 `aboutToAppear` 断点 | HSP 页面加载时命中 | `HspPage.ets` |
| J15 | HSP + HAR 混合 | entry→HAR→HSP 调用链 → 断点 | CallFrame 含三层模块 | — |
| J16 | HSP 卸载后断点 | HSP 卸载 → 触发断点 | 不命中；不崩溃 | — |

---

### K. 源码与脚本管理（10 点）

> 源码：`debugger_impl.cpp:790`（GetScriptSource）、`debugger_impl.cpp:83`（NotifyScriptParsed）、`debugger_impl.cpp:175`（SaveParsedScriptsAndUrl）

#### K-1. 脚本解析通知（4 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| K01 | ScriptParsed 事件 | 加载新脚本 | 收到 `ScriptParsed` 事件含 scriptId/url/hasSourceMap | `NotifyScriptParsed:83` |
| K02 | ScriptParsed by sendable | 加载 sendable 模块 | `NotifyScriptParsedBySendable` 触发 | `debugger_impl.cpp:194` |
| K03 | ScriptFailedToParse | 加载非法脚本 | 收到 `ScriptFailedToParse` 事件 | `debugger_impl.cpp:1122` |
| K04 | MatchUrlAndFileName | URL 与文件名匹配 | `MatchUrlAndFileName` 正确匹配 | `debugger_impl.cpp:230` |

#### K-2. 源码获取（3 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| K05 | getScriptSource | 请求已知 scriptId 的源码 | 返回完整源码文本 | `debugger_impl.cpp:790` |
| K06 | getScriptSource 未知 id | 请求不存在的 scriptId | 返回错误或空 | — |
| K07 | 源码与断点行对应 | getScriptSource → 设断点 → 命中 | 断点命中行号与源码对应 | — |

#### K-3. pending 断点管理（3 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| K08 | pending 断点在脚本加载后 resolve | enable 前设断点 → 加载脚本 → enable | pending 断点自动 resolve | `ProcessSingleBreakpoint:1608` |
| K09 | InsertIntoPendingBreakpoints | 脚本未加载时设断点 | 存入 pending 列表 | `debugger_impl.cpp:1522` |
| K10 | SavePendingBreakpoints | disable 时保存断点 | 所有断点存为 pending | `debugger_impl.cpp:1591` |

---

### L. WebSocket 稳定性（14 点）

> 源码：`ws_server.cpp`（WsServer）、`websocket_server.cpp`（WebSocketServer）、`debugger_impl.cpp:1069`（AllowNotify）

#### L-1. 连接稳定性（6 点）

| # | 测试点 | 操作 | 预期 | 通过标准 |
|---|--------|------|------|---------|
| L.01  断连期事件静默 | 调试中断网 → 触发断点 | 事件静默丢弃不崩溃 | `AllowNotify()` 返回 false |
| L.02  重连后恢复 | 断连 → 重连 → 触发断点 | `paused` 事件恢复 | 不丢失断点配置 |
| L.03  频繁断连重连 | 100 次断连重连 | 不崩溃；状态恢复 | RSS 不增长 |
| L.04  handshake 超时 | 连接后不发 handshake | 超时关闭；不泄漏 | — |
| L.05  大消息分帧 | 发送超 64KB 的 CDP 消息 | 正确分帧重组 | `ValidateIncomingFrame:399` |
| L.06  畸形帧 | 发送非法 WebSocket 帧 | 拒绝；不崩溃 | `websocket_server.cpp:399` |

#### L-2. 门控与恢复（4 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| L.07  AllowNotify false 时 paused | 断连 → 断点命中 | `paused` 事件不发；不崩溃 | `debugger_impl.cpp:1069` |
| L.08  AllowNotify true 时 paused | 正常连接 → 断点命中 | `paused` 事件发送 | 同上 |
| L.09  断连后 ClientDisconnect | 断连 → 检查 ClientDisconnect | 调用 `ClientDisconnect` 清理状态 | `debugger_impl.cpp:1039` |
| L.10  重连后断点配置完整 | 断连 → 重连 → 检查断点 | 断点配置不丢失 | — |

#### L-3. 传输层边界（4 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| L.11  Unix socket 连接 | 通过 socketpair | `InitUnixWebSocket` 成功 | `websocket_server.cpp:278` |
| L.12  TCP 连接 | 通过 TCP 端口 | `InitTcpWebSocket` 成功 | `websocket_server.cpp:218` |
| L.13  ConnectServer 消息路由 | 通过 ConnectServer | `ConnectRequest` 正确解析 | `connect_inspector.cpp:94` |
| L.14  Inspector library 加载 | `dlopen libarkinspector.so` | 符号解析成功 | `library_loader.cpp` |

---

### M. 跨模块交互（18 点）

> 基于 `01-debug调试知识库.md` 跨模块交互矩阵 + `README.md` 交互矩阵总览

#### M-1. Debugger × CPU 性能采样（3 点）

| # | 测试点 | 操作 | 预期 | 说明 |
|---|--------|------|------|------|
| M01 | 暂停期 SIGPROF | PAUSED → 持续 SIGPROF 采样 | 暂停期 Profile 缺失为预期；resume 后采样恢复 | JSThread 不推进 → 采不到有效栈 |
| M02 | 暂停+性能分析器 共存 | PAUSED + 性能分析器 运行 | 不互锁；性能分析器 不泄漏 | — |
| M03 | resume 后采样恢复 | resume → 检查 性能分析器 | 采样恢复正常 | — |

#### M-2. Debugger × 堆快照分析（HeapProfiler）（3 点）

| # | 测试点 | 操作 | 预期 | 说明 |
|---|--------|------|------|------|
| M04 | 暂停期 takeHeapSnapshot | PAUSED → takeHeapSnapshot | dump 走 fork 子进程；调试帧不在子进程栈中 | safepoint 期 mutator 已暂停 |
| M05 | 暂停期 GC | PAUSED → 触发 GC | GC 可正常 STW；不卡死 | safepoint 期 mutator 已暂停 |
| M06 | CDP 共存 | Debugger + 堆快照分析（HeapProfiler） 同时 CDP | 不互锁 | — |

#### M-3. Debugger × Crash（4 点）

| # | 测试点 | 操作 | 预期 | 说明 |
|---|--------|------|------|------|
| M07 | 调试中发生 crash | 调试 → crash | crash 栈含 Inspector/Debugger 帧需正确分类 | 不误判为 JS crash |
| M08 | crash 后断点状态 | crash → 重启 → 重新调试 | 断点 pending 状态不残留 | — |
| M09 | crash 栈含调试帧 | crash 栈含 `evaluateOnCallFrame` 帧 | 正确分类为调试帧 | — |
| M10 | 调试器不二次崩溃 | crash → 调试器不触发二次 crash | 信号链正确 | — |

#### M-4. Debugger × SourceMap（3 点）

| # | 测试点 | 操作 | 预期 | 说明 |
|---|--------|------|------|------|
| M11 | SourceMap 断点位置 | abc SourceMap 有偏差 → 设断点 | 位置正确或安全降级 | `setBreakpointByUrl` 查 SourceMap |
| M12 | SourceMap 偏移导致不命中 | SourceMap 错误 → 断点不命中 | 安全降级或错误提示 | — |
| M13 | SourceMap 正确映射 | SourceMap 正确 → 设断点 | 断点位置精确命中 | — |

#### M-5. Debugger × taihe（5 点）

| # | 测试点 | 操作 | 预期 | 说明 |
|---|--------|------|------|------|
| M14 | 单步跨 NAPI 边界 | stepInto 跨 NAPI/taihe 帧 | `HybridSingleStepFlag` 正确切换 | `hybrid_single_stepper.cpp` |
| M15 | NativeCalling 事件 | NAPI 调用时 → `NativeCalling` hook | 收到 `NativeCalling` 事件 | `js_pt_hooks.cpp:110` |
| M16 | NativeReturn 事件 | NAPI 返回时 → `NativeReturn` hook | 收到 `NativeReturn` 事件 | `js_pt_hooks.cpp:119` |
| M17 | NativeOut 事件 | Native 退出 → `NativeOut` hook | 收到 `NativeOut` 事件 | `js_pt_hooks.cpp:86` |
| M18 | ReplyNativeCalling | NativeCalling → ReplyNativeCalling | 正确回复 Native 调用 | `debugger_impl.cpp:1765` |

---

### N. 稳定性测试（16 点）

> 基于 `01-debug调试知识库.md` 稳定性测试表

#### N-1. 长时调试会话（4 点）

| # | 测试点 | 操作 | 预期 | 通过标准 |
|---|--------|------|------|---------|
| N01 | 2h 调试会话 | 持续 Inspector 连接 >2h | 无 jscrash/cppcrash | RSS 不增长 |
| N02 | 长会话频繁 set/remove | 2h 内每 10s set+remove 断点 | 不触发 unsigned underflow | 无崩溃 |
| N03 | 长会话频繁 evaluate | 2h 内每 10s evaluate | 每次结果一致 | 无内存增长 |
| N04 | 长会话频繁单步 | 2h 内频繁 stepInto/Over/Out | 状态一致 | 无崩溃 |

#### N-2. 并发与边界（6 点）

| # | 测试点 | 操作 | 预期 | 通过标准 |
|---|--------|------|------|---------|
| N05 | enable/disable 100 次循环 | 100 次 enable↔disable | 三态机回 ENABLED | 断点全清；无 stale |
| N06 | 断点并发增删 | 多线程快速 set+remove | 不触发 unsigned underflow | 无崩溃 |
| N07 | WebSocket 断连风暴 | 弱网频繁断连重连 | 事件静默丢弃不崩溃 | 重连恢复 |
| N08 | 暂停+性能分析器 共存 | 暂停期持续 SIGPROF | 暂停期 Profile 缺失为预期 | 恢复不泄漏 |
| N09 | 大量断点（100+） | 设 100 个断点 | 命中判定开销可控 | 不超时 |
| N10 | 大量条件断点 | 设 100 个条件断点 | 条件求值开销可控 | 不超时 |

#### N-3. 内存与信号（6 点）

| # | 测试点 | 操作 | 预期 | 通过标准 |
|---|--------|------|------|---------|
| N11 | RSS 监控 | 长跑中监控 `proc/{pid}/status` | RSS 不增长 | 内存稳定 |
| N12 | ASan 验证 | ASan 开启 → 调试 | 无 UAF | ASan 无报错 |
| N13 | TSan 验证 | TSan 开启 → 并发调试 | 无 data race | TSan 无报错 |
| N14 | UBSan 验证 | UBSan 开启 → 调试 | 无 UB（unsigned underflow） | UBSan 无报错 |
| N15 | 信号风暴 | 调试中信号风暴 | 不二次崩溃 | 信号链正确 |
| N16 | 调试器 + GC 共存 | 调试 + GC 频繁触发 | 不卡死；不 UAF | safepoint 正确 |

---

### O. ArkTS Spec 规范覆盖（40 点）

> 基于 `arkts-static-spec` 的 classes/expressions/names/modules/concurrency/semantics/statements/interfaces/generics/types十章
> 02-J 系列已覆盖 36+24=60 点（Evaluate 中的 Spec 场景），本节补充**非 Evaluate** 的 Spec 调试场景

#### O-1. 变量作用域与遮蔽（8 点）

> Spec 来源：`names.md`（六层作用域）、`statements.md:177`（块级遮蔽）、`names.md:1126`（参数遮蔽）

| # | 测试点 | 断点位置 | 验证内容 | 预期 | Spec 规则 |
|---|--------|---------|---------|------|-----------|
| O01 | 块级遮蔽断点 | 内层块 `let x` 后 | scope chain 含两层 x | 内层 x 遮蔽外层 | 块内 let 遮蔽外层同名 |
| O02 | 块级遮蔽恢复 | 块外断点 | scope chain 恢复外层 | x 恢复外层值 | 块结束后恢复 |
| O03 | 参数遮蔽顶层变量 | 函数内同名参数断点 | scope chain 含参数层 | 参数遮蔽顶层变量 | 参数名遮蔽顶层变量（函数体内） |
| O04 | 参数遮蔽恢复 | 函数外断点 | 顶层变量恢复 | 顶层变量有效 | 函数外顶层名恢复 |
| O05 | Namespace 嵌套作用域 | `A.B.C` 命名空间内断点 | scope chain 含多层命名空间 | 各层可访问 | 嵌套命名空间继承外层 |
| O06 | 静态成员作用域 | 静态方法内断点 | scope chain 无 this | 无 this（静态方法不能用 this） | 静态方法不能用 this/super |
| O07 | 同名静态+实例成员 | 类内 `static x` + `instance x` | 上下文区分 | this.x = 实例；C.x = 静态 | 同名静态+实例可共存 |
| O08 | 类型参数作用域 | 泛型类方法内断点 | scope chain 不含类型参数 | 类型参数运行时擦除 | 类型参数编译期有效 |

#### O-2. 类与继承调试（8 点）

> Spec 来源：`classes.md`（字段初始化顺序、静态不继承、late-init、override）

| # | 测试点 | 断点位置 | 验证内容 | 预期 | Spec 规则 |
|---|--------|---------|---------|------|-----------|
| O09 | 字段初始化顺序 | 构造器中断点 | 检查各字段值 | 按声明顺序初始化 | 字段初始化按声明顺序 |
| O10 | 静态字段不继承 | 子类断点 → evaluate `Derived.staticVal` | 编译错误或需用父类名 | 静态成员不继承 | `classes.md` 静态不继承 |
| O11 | late-init 未初始化 | late-init 字段读前断点 → resume → 读 | 运行时抛错 | late-init 每次读检查 | `classes.md` late-init |
| O12 | late-init 已初始化 | late-init 字段初始化后断点 → 读 | 正常读取 | 初始化后可读 | 同上 |
| O13 | override 方法分派 | 父类引用指向子类实例 → 调用方法 | 运行时按实际类型分派 | 虚分派正确 | `classes.md` override |
| O14 | super.method 调用 | 子类方法内 super.method() 断点 | CallFrame 含父类方法 | super 调用父类版本 | `classes.md` super |
| O15 | 接口属性 vs 类字段 | 接口引用 → 访问属性 → 断点 | 接口引用走 getter/setter | 接口引用走 accessor | `classes.md` 接口属性实现 |
| O16 | readonly 字段 | readonly 字段赋值 → 断点 | 赋值编译错误 | readonly 不可修改 | `classes.md` readonly |

#### O-3. 异步与并发调试（8 点）

> Spec 来源：`concurrency.md`（JOB/WORKER/CORO 模型、async/await、Promise、同步原语）

| # | 测试点 | 断点位置 | 验证内容 | 预期 | Spec 规则 |
|---|--------|---------|---------|------|-----------|
| O17 | async 函数断点 | async 函数内断点 | CallFrame 含 async 帧 | async 函数可设断点 | async 是函数修饰符 |
| O18 | await 暂停点 | await 表达式后断点 | CORO 挂起/恢复 | await 后暂停正确 | await 创建挂起点 |
| O19 | Promise.then 回调断点 | .then 回调内断点 | 异步栈含 Promise 上下文 | 异步栈正确 | .then 作为独立 JOB |
| O20 | Promise 链深度 | 嵌套 Promise.then 8 层 → 断点 | 异步栈 8 层 | 深度正确 | FIFO 调度 |
| O21 | Worker 内 async | Worker 内 async 函数断点 | Worker VM 内异步栈 | 跨 VM 异步栈正确 | Worker 独立 VM |
| O22 | async + try-catch | async 函数内 throw → 断点 | 异常在 async 中传播 | Promise reject 可暂停 | async reject 传播 |
| O23 | AsyncLock 内断点 | AsyncLock 回调内断点 | 锁持有状态可见 | 回调作为独立 JOB | AsyncLock callback |
| O24 | TaskPool 内 async | TaskPool 任务内 await → 断点 | TaskPool 线程异步栈 | CORO 不跨 Worker | TaskPool CORO 不可迁移 |

#### O-4. 控制流与语句调试（8 点）

> Spec 来源：`statements.md`（if/for/switch/try-catch-finally/throw/break/continue）

| # | 测试点 | 断点位置 | 验证内容 | 预期 | Spec 规则 |
|---|--------|---------|---------|------|-----------|
| O25 | if-else 分支断点 | if 和 else 分支各设断点 | 仅命中执行分支 | 条件分派正确 | if 条件必须 boolean |
| O26 | for-of 迭代断点 | for-of 循环体断点 | 每次迭代命中 | 迭代器正确 | for-of 遍历可迭代类型 |
| O27 | switch case 穿透 | switch 无 break → 断点 | case 穿透命中 | falls through | switch 无 break 穿透 |
| O28 | try-catch-finally | try/catch/finally 各断点 | finally 总执行 | finally 始终运行 | finally 总执行 |
| O29 | throw 后异常暂停 | throw 行断点 + setPauseOnExceptions | throw 时暂停 | 异常暂停正确 | throw 需 Error 类型 |
| O30 | 嵌套循环 label break | label break 行断点 | 正确跳出多层循环 | label 跳转正确 | label 只能 break/continue |
| O31 | do-while 条件断点 | do-while 条件行断点 | 每次迭代检查条件 | 循环正确 | do-while 至少执行一次 |
| O32 | for 循环头部断点 | for(init;cond;update) 各部分 | 各部分执行顺序 | init→cond→body→update | for 循环执行顺序 |

#### O-5. 模块与导入调试（4 点）

> Spec 来源：`modules.md`（模块作用域、懒加载、导入导出、命名空间）

| # | 测试点 | 断点位置 | 验证内容 | 预期 | Spec 规则 |
|---|--------|---------|---------|------|-----------|
| O33 | 模块顶层语句断点 | 模块顶层语句断点 | 第一次 import 时命中 | 懒加载初始化 | 顶层语句 = 模块初始化器 |
| O34 | 命名空间合并 | 同名命名空间合并后断点 | 合并声明可见 | 声明合并正确 | 同名命名空间合并 |
| O35 | 导出变量 evaluate | 导出变量在导入方断点 → evaluate | 可跨模块读取 | 导出可见 | 导出实体可跨模块访问 |
| O36 | re-export 链 | A re-export B → C import A → 断点 | 变量可见 | re-export 正确 | re-export 传递 |

#### O-6. 枚举与泛型调试（4 点）

> Spec 来源：`enums.md`、`generics.md`

| # | 测试点 | 断点位置 | 验证内容 | 预期 | Spec 规则 |
|---|--------|---------|---------|------|-----------|
| O37 | 枚举值断点 | 枚举使用处断点 → evaluate | 枚举值正确 | 枚举值为数值 | 枚举编译为数值 |
| O38 | 枚举遍历 | 遍历枚举循环断点 | 每次迭代值正确 | 枚举可遍历 | — |
| O39 | 泛型实例化断点 | `new Container<number>()` 断点 → evaluate | 运行时类型擦除 | className=Container（非 Container<number>） | 泛型运行时擦除 |
| O40 | 泛型约束 evaluate | 泛型方法内 evaluate 类型参数 | 类型参数不可读 | 运行时无类型参数 | 类型参数编译期有效 |

---

## 3. 测试执行流程

### 3.1 前置准备

1. **DevEco Studio** 打开 `debug-test-project` 工程
2. **设备**：真机/模拟器，OpenHarmony NEXT
3. **Inspector 连接**：开发者工具 或 CDP 客户端
4. **构建开关**（按需）：
   - `ark_js_hybrid=true`（混合构建调试）
   - debug build（符号完整）
   - ASan/TSan/UBSan（按稳定性测试需求）
5. **ArkTS 模式**：静态（arkTSVersion=1.2）/动态，按测试需求
6. `Debugger.enable`

### 3.2 单个测试点执行

```
1. 在对应工程代码行设置断点（DevEco Studio 或 CDP setBreakpointByUrl）
2. 触发对应场景按钮/函数执行
3. JSThread 进入 PAUSED
4. 发送 CDP 命令（stepInto/evaluate/dropFrame 等）
5. 验证返回结果/事件
6. Debugger.resume 恢复执行
```

### 3.3 验证方法

> CDP 事件与对象的完整 JSON 结构详见 [11b §0.3 paused 事件结构](11b-CDP命令序列补充.md#03-paused-事件结构) 和 [11b §0.4 RemoteObject 结构](11b-CDP命令序列补充.md#04-remoteobject-结构)。

| 维度 | 验证方法 |
|------|---------|
| **断点命中** | 统计 `paused` 事件次数 + `location.lineNumber` |
| **CallFrame** | `paused` 事件中 CallFrame 链函数名/位置/this/scope |
| **Scope chain** | Local→Lexical→Closure→Module→Global 层级正确 |
| **Evaluate** | RemoteObject 的 type/value/description 与预期匹配 |
| **单步** | stepInto/Over/Out 后 CallFrame 深度/位置变化正确 |
| **DropFrame** | DropFrame 后 CallFrame 深度-1 + 变量恢复 |
| **异常** | `paused.reason == "exception"` + 异常栈正确 |
| **异步栈** | `asyncStackTrace` 链深度/函数名正确 |
| **WebSocket** | 断连/重连后事件静默/恢复 + 不崩溃 |
| **稳定性** | RSS 不增长 + 无 jscrash/cppcrash + ASan/TSan/UBSan 无报错 |
| **混合栈** | `HybridSingleStepFlag` 设置/清除正确 + 不残留 |

---

## 4. ArkTS 语法特性覆盖矩阵

| ArkTS 特性 | 覆盖维度 | 测试点 | Spec 来源 |
|-----------|---------|--------|-----------|
| 静态类型注解 | B, E, O | 02-B01~B05, O09~O12 | `types.md` |
| 类与继承 | B, C, E, O | 02-J01~J12, O09~O16 | `classes.md` |
| 接口与多态 | B, E, O | 02-B15, 02-J11, O15 | `interfaces.md` |
| 枚举 | B, E, O | 02-B10~B11, 03-B07~B08, O37~O38 | `enums.md` |
| 泛型（运行时擦除） | E, O | 02-B12~B13, O39~O40 | `generics.md` |
| 联合类型 | E, B | 02-B14, 03-B12 | `types.md` |
| 闭包与作用域 | A, B, C, E, O | 02-A05~A08, 02-F, O01~O08 | `names.md`, `statements.md` |
| 模块与导入 | J, K, E, O | 02-A09~A10, J01~J16, O33~O36 | `modules.md` |
| async/await | F, G, O | G07~G12, O17~O24 | `concurrency.md` |
| Promise | G, O | G07~G11, O19~O20 | `concurrency.md` |
| Worker/TaskPool | H, O | H01~H14, O21, O24 | `concurrency.md` |
| Sendable | I, H | I01~I10, H14 | `concurrency.md` |
| 跨模块(HAR/HSP) | J | J01~J16 | `modules.md` |
| 控制流 | C, F, O | C01~C08, F01~F16, O25~O32 | `statements.md` |
| 异常处理 | F, O | F01~F16, O29 | `statements.md` |
| try-catch-finally | F, O | F11~F12, O28 | `statements.md` |
| 条件断点 | B | 03 全部 73 点 | — |
| 表达式求值 | E | 02 全部 202 点 | `expressions.md`, `semantics.md` |
| 混合栈单步 | C, M | C15~C20, M14~M18 | `interop-spec` |
| DropFrame | D | D01~D12 | `classes.md` |
| DropFrame + Sendable | D, I | D09, I05~I07 | `concurrency.md` |
| 类型断言(cast) | E | 02-J18~J19 | `expressions.md` |
| instanceof/typeof | E | 02-J20~J21 | `expressions.md` |
| 空合并/可选链 | E, B | 02-C10~C11, 03-C07 | `expressions.md` |
| 模板字面量 | E | 02-C12 | `expressions.md` |
| 解构 | E | 02-E09~E11 | `names.md` |
| this 绑定 | E, O | 02-F, O06, O07 | `classes.md` |
| readonly/late-init | O | O11~O12, O16 | `classes.md` |
| 静态成员不继承 | E, O | 02-J01~J02, O10 | `classes.md` |
| override/虚分派 | E, O | 02-J05, O13 | `classes.md` |
| super 调用 | E, O | 02-J06, O14 | `classes.md` |
| 命名空间 | E, O | 02-J33~J36, O05 | `modules.md` |
| AsyncLock/同步 | O | O23 | `concurrency.md` |
| CORO 跨 Worker | G, O | G12, O24 | `concurrency.md` |
| interop Sta↔Dyn | C, M | C15~C20, M14~M18 | `interop-spec` |

---

## 5. 跨模块交互测试矩阵

> 基于 `01-debug调试知识库.md` 跨模块交互 + `README.md` 交互矩阵总览

| 交互场景 | 测试点 | 叠加因素 | 叠加效应 | 通过标准 |
|---------|--------|---------|---------|---------|
| enable/disable 循环中断点增删 | N05, N06 | 三态机 + 断点并发增删 | disable 清断点期间并发 set → 存储状态撕裂 | 不崩不越界 |
| 暂停期 WebSocket 断连 | L01, L07 | PAUSED + WebSocket | 事件静默丢弃 → 用户看到"卡死" | 重连后恢复 |
| 暂停期条件断点求值抛错 | 03-F01, 03-F05 | PAUSED + 条件断点 | EvalError 静默跳过可能致永不命中 | 不中断不堆积 |
| 多 Worker 混合栈单步 | C15~C20, H01~H06 | 混合栈 + 多线程 | flag 不跨 VM 传播 | 各独立不串帧 |
| sendable 模块断点 + 多线程 | I01~I04, H14 | sendable + 多线程 | 跨线程对象序列化 | 不乱码不崩 |
| 断点位置依赖 SourceMap | M11~M13 | SourceMap + 三态机 | 映射错误 → 断点设到错误位置 | 位置正确或安全降级 |
| 暂停期 SIGPROF | M01~M03 | PAUSED + CPU 性能采样 | 采不到有效栈 | resume 后恢复 |
| 暂停期 takeHeapSnapshot | M04~M06 | PAUSED + 堆快照分析（HeapProfiler） | fork 子进程；调试帧不在子进程栈 | 不阻塞不卡死 |
| 调试中 crash | M07~M10 | PAUSED + Crash | crash 栈含调试帧 | 正确分类不误判 |
| 单步跨 NAPI/taihe 边界 | M14~M18 | 混合栈 + taihe | HybridSingleStepFlag 跨投影边界 | 正确切换不残留 |

---

## 6. 稳定性测试通过标准（统一）

| 维度 | 通过标准 |
|------|---------|
| 进程状态 | 不崩溃 / 不挂死 / 不二次崩溃 |
| 断点存储 | 不触发 unsigned underflow / 越界崩溃 |
| 三态机 | enable↔disable 循环后回 ENABLED；断点全清；无 stale |
| WebSocket | 断连期事件静默不崩溃；重连后恢复 |
| 内存 | RSS 不增长；无内存泄漏 |
| 静态检测 | ASan 无 UAF；TSan 无 data race；UBSan 无 UB |
| 调试器状态 | PAUSED→resume 后状态一致；无 stale flag |
| 混合栈 | HybridSingleStepFlag 不跨 VM 传播；同语言内不残留 |
| 跨模块 | CPU 性能采样/堆快照分析（HeapProfiler）/Crash 共存不互锁 |

---

## 7. 测试点统计总览

| 维度 | 测试点数 | 优先级 | 专项引用 |
|------|---------|--------|---------|
| A. 会话管理 | 18 | P0 | — |
| B. 断点管理 | 22 | P0 | 03（条件断点 73 点） |
| C. 单步执行 | 20 | P0 | — |
| D. DropFrame | 12 | P0 | — |
| E. 表达式求值与作用域 | 202 | P0 | 02（完整 202 点） |
| F. 异常与暂停 | 16 | P0 | — |
| G. 异步调用栈 | 12 | P1 | — |
| H. 多线程与 Worker | 14 | P0 | — |
| I. Sendable 对象调试 | 10 | P0 | — |
| J. 跨模块调试 | 16 | P1 | — |
| K. 源码与脚本管理 | 10 | P1 | — |
| L. WebSocket 稳定性 | 14 | P1 | — |
| M. 跨模块交互 | 18 | P1 | — |
| N. 稳定性测试 | 16 | P2 | — |
| O. ArkTS Spec 覆盖（增量） | 40 | P0-P1 | 02-J（60 点，本文不重复） |
| **合计** | **440+275** | | **02(202) + 03(73) = 275** |

> **总测试点**：本文 440 点（含 O 维度 Spec 增量 40 点）+ 02 专项 202 点 + 03 专项 73 点 = **715 点**

---

## 8. 源码引用索引

### 8.1 arkcompiler_ets_runtime（运行时层）

| 源码文件 | 关键函数/类 | 行号 | 对应测试维度 |
|---------|-----------|------|-------------|
| `ecmascript/debugger/js_debugger.cpp` | `SetBreakpoint` | L24 | B |
| | `RemoveBreakpoint` | L72 | B |
| | `HandleBreakpoint` | L138 | B |
| | `HandleStep` | L200 | C |
| | `IsBreakpointCondSatisfied` | L298 | B, 03 |
| | `MethodEntry` | L341 | C |
| | `MethodExit` | L370 | C, D |
| `ecmascript/debugger/debugger_api.cpp` | `GetStackDepth` | L63 | A, C |
| | `SetBreakpoint` | L288 | B |
| | `EvaluateViaFuncCall` | L158 | E, 02 |
| | `SetVRegValue` | L134 | E, 02 |
| | `HandleUncaughtException` | L908 | F |
| | `CheckIsSendableMethod` | 行号 1403 | I |
| `ecmascript/debugger/dropframe_manager.cpp` | `DropLastFrame` | L150 | D |
| | `MergeLexModifyRecordOfTopFrame` | L240 | D |
| | `CheckIsSendableMethod` | L328 | D, I |
| `ecmascript/debugger/js_debugger_manager.h` | `IsDebugMode` | L65 | A |
| | `IsMixedDebugEnabled` | L100 | C |
| | `IsAsyncStackTrace` | L140 | G |
| `ecmascript/interpreter/interpreter-inl.h` | `NOTIFY_DEBUGGER_EVENT()` | L231 | C |

### 8.2 arkcompiler_toolchain（Inspector 层）

| 源码文件 | 关键函数/类 | 行号 | 对应测试维度 |
|---------|-----------|------|-------------|
| `tooling/dynamic/agent/debugger_impl.cpp` | `Enable` | 行号 1178 | A |
| | `Disable` | 行号 1235 | A |
| | `EvaluateOnCallFrame` | 行号 1245 | E, 02 |
| | `SetBreakpointByUrl` | 行号 1437 | B |
| | `StepInto` | 行号 1687 | C |
| | `StepOver` | 行号 1737 | C |
| | `StepOut` | 行号 1717 | C |
| | `DropFrame` | 行号 1774 | D |
| | `AllowNotify` | 行号 1069 | A, L |
| | `NotifyPaused` | L325 | B, F |
| | `SetAsyncCallStackDepth` | 行号 1581 | G |
| | `SetPauseOnExceptions` | 行号 1675 | F |
| | `SetMixedDebugEnabled` | 行号 1757 | C |
| | `CallFunctionOn` | 行号 1818 | E |
| | `NotifyScriptParsed` | L83 | K |
| | `ClientDisconnect` | 行号 1039 | L |
| `tooling/dynamic/backend/js_pt_hooks.cpp` | `Breakpoint` | L28 | B |
| | `SingleStep` | L45 | C |
| | `NativeCalling` | L110 | M |
| | `SendableMethodEntry` | L126 | I |
| | `GenerateAsyncFrames` | L144 | G |
| `tooling/hybrid_step/hybrid_single_stepper.cpp` | `GetHybridSingleStepFlag` | L36 | C |
| | `SetHybridSingleStepFlag` | L52 | C |
| `tooling/dynamic/backend/js_single_stepper.h` | `SingleStepper` | L27 | C |
| `tooling/dynamic/backend/debugger_executor.cpp` | `SetValue` | L123 | E |
| | `SetLocalValue` | L163 | E |
| | `SetLexicalValue` | L192 | E |
| `inspector/ws_server.cpp` | `WsServer::RunServer` | L34 | L |
| `websocket/server/websocket_server.cpp` | `InitTcpWebSocket` | L218 | L |
| | `InitUnixWebSocket` | L278 | L |

### 8.3 arkcompiler_runtime_core（静态核心层）

| 源码文件 | 关键函数/类 | 行号 | 对应测试维度 |
|---------|-----------|------|-------------|
| `static_core/runtime/tooling/debugger.cpp` | `EvaluateExpression` | L475 | E |
| | `HandleBreakpoint` | L702 | B |
| | `HandleStep` | L741 | C |
| | `MethodEntry` | L643 | C |
| `static_core/runtime/tooling/inspector/inspector.cpp` | `StepInto` | L464 | C |
| | `StepOver` | L488 | C |
| | `StepOut` | L512 | C |
| | `ContinueToLocation` | L531 | C |
| | `RestartFrame` | L549 | D |
| | `EvaluateValue` | L652 | E |
| `static_core/runtime/tooling/inspector/debugger/breakpoint_storage.cpp` | `ShouldStopAtBreakpoint` | L24 | B |
| | `Reset` | L94 | A |
| `static_core/runtime/tooling/inspector/debugger/debuggable_thread.cpp` | `Suspend` | L220 | A, F |
| | `Resume` | L269 | A |

---

## 9. 测试环境前置条件

### 9.1 设备与版本

| 项 | 要求 |
|----|------|
| 设备形态 | 真机 / 模拟器 |
| OpenHarmony 版本 | OpenHarmony NEXT 主干 + 上个稳定版 |
| ArkTS 版本 | 静态（arkTSVersion=1.2）/ 动态 |
| ABI 架构 | ARM32 / ARM64 |

### 9.2 构建开关

| 开关 | 用途 | 适用测试 |
|------|------|---------|
| `ark_js_hybrid=true` | 混合构建 | 混合栈单步、跨语言断点 |
| debug build | 符号完整 | 全部功能测试 |
| release build | 无符号验证 | crash 栈符号化失败 |
| ASan | UAF 检测 | N12 稳定性 |
| TSan | data race 检测 | N13 稳定性 |
| UBSan | UB 检测 | N14 稳定性 |

### 9.3 工具依赖

| 工具 | 用途 |
|------|------|
| DevEco Studio | IDE 调试入口 |
| CDP 客户端（ark_cli/自定义） | 自动化 CDP 测试 |
| `hilog` / `hiview` | 日志解析 |
| `cat /proc/{pid}/status` | RSS 监控 |
| `hypium` | ArkTS 测试框架 |
| `llvm-symbolizer` / `addr2line` | native 栈符号化 |
| `rawheap_translator` | 堆快照翻译（跨模块交互） |

### 9.4 测试工程

| 工程 | 路径 | 场景数 | 覆盖维度 |
|------|------|--------|---------|
| `debug-test-project` | `D:\debugcode\debug-cpuprofiler-kb\ark_debug_optimization\debug-test-project` | 24 按钮 | A-D, F-J, K, O |
| `debug-evaluate-test` | `D:\debugcode\debug-cpuprofiler-kb\ark_debug_optimization\debug-evaluate-test` | Evaluate 专项 | E, 02 |

### 9.5 模块结构（debug-test-project）

| 模块 | 类型 | 路径 | 场景覆盖 |
|------|------|------|---------|
| entry | HAP | `entry/` | 单模块场景（按钮 1-12） |
| library | HAR | `library/` | 跨 HAR 场景（按钮 13-20） |
| shared | HSP | `shared/` | 跨 HSP 场景（按钮 21-24） |

---

## 10. 自动化测试框架集成建议

### 10.1 CDP 自动化测试

> 完整的 CDPClient Python 工具类实现详见 [11b 附录：CDP 客户端工具类参考](11b-CDP命令序列补充.md#附录cdp-客户端工具类参考)。

```
┌─────────────┐     CDP over WebSocket     ┌──────────────┐
│ Test Runner │ ─────────────────────────▶ │  Device/Sim  │
│ (Python)    │ ◀───────────────────────── │  (App+Debug) │
└─────────────┘     paused/resumed events  └──────────────┘
```

参考 `arkcompiler_toolchain/test/autotest/aw/cdp/debugger.py` 的 CDP 封装：
- `enable()` / `disable()` — 会话管理
- `set_breakpoint_by_url()` — 断点设置
- `step_into()` / `step_over()` / `step_out()` — 单步
- `evaluate_on_call_frame()` — 表达式求值
- `drop_frame()` — DropFrame
- `set_pause_on_exceptions()` — 异常暂停
- `pause()` / `resume()` — 暂停/恢复

### 10.2 Hypium 集成

ArkTS 层面可通过 Hypium 框架验证：
- 触发调试场景（按钮点击/函数调用）
- 验证调试后应用状态
- 间接验证调试器行为（通过应用行为推断）

### 10.3 测试用例编号规则

| 前缀 | 维度 | 示例 |
|------|------|------|
| `SUB_DEBUGGER_SESSION_` | A. 会话管理 | `SUB_DEBUGGER_SESSION_001` |
| `SUB_DEBUGGER_BP_` | B. 断点管理 | `SUB_DEBUGGER_BP_001` |
| `SUB_DEBUGGER_STEP_` | C. 单步执行 | `SUB_DEBUGGER_STEP_001` |
| `SUB_DEBUGGER_DROP_` | D. DropFrame | `SUB_DEBUGGER_DROP_001` |
| `SUB_DEBUGGER_EVAL_` | E. Evaluate | 见 02 |
| `SUB_DEBUGGER_EXC_` | F. 异常与暂停 | `SUB_DEBUGGER_EXC_001` |
| `SUB_DEBUGGER_ASYNC_` | G. 异步调用栈 | `SUB_DEBUGGER_ASYNC_001` |
| `SUB_DEBUGGER_WORKER_` | H. 多线程 | `SUB_DEBUGGER_WORKER_001` |
| `SUB_DEBUGGER_SEND_` | I. Sendable | `SUB_DEBUGGER_SEND_001` |
| `SUB_DEBUGGER_XMOD_` | J. 跨模块 | `SUB_DEBUGGER_XMOD_001` |
| `SUB_DEBUGGER_SRC_` | K. 源码管理 | `SUB_DEBUGGER_SRC_001` |
| `SUB_DEBUGGER_WS_` | L. WebSocket | `SUB_DEBUGGER_WS_001` |
| `SUB_DEBUGGER_XINT_` | M. 跨模块交互 | `SUB_DEBUGGER_XINT_001` |
| `SUB_DEBUGGER_STAB_` | N. 稳定性 | `SUB_DEBUGGER_STAB_001` |
| `SUB_DEBUGGER_SPEC_` | O. Spec 覆盖 | `SUB_DEBUGGER_SPEC_001` |

---

## 附录 A：调试器三态机状态转换图

```
         enable                enable (no-op)
DISABLED ──────▶ ENABLED ────────────────────▶ ENABLED (no-op)
    ▲               │                          │
    │ disable       │ disable                  │
    │ (保存pending) │ (先resume再disable)      │
    │               ▼                          │
    └────────── DISABLED ◀────────────────────┘
                    │
                    │ PAUSED态 disable
                    │ (先resume再disable)
                    ▼
               DISABLED

特殊状态：
  PAUSED ──resume──▶ RUNNING
  PAUSED ──stepInto/Over/Out──▶ RUNNING (单步)
  PAUSED ──evaluate──▶ PAUSED (不变)
  PAUSED ──dropFrame──▶ PAUSED (深度-1)
  PAUSED ──continueToLocation──▶ RUNNING (到指定位置)
```

## 附录 B：断点命中完整流程

```
JSThread 执行到断点位置 (BytecodePcChanged)
  │
  ├─ BreakpointStorage::ShouldStopAtBreakpoint 查找
  │    └─ 无断点 → 继续执行
  │
  ├─ 有断点 → 检查条件 (IsBreakpointCondSatisfied)
  │    ├─ 无条件 → 命中
  │    ├─ 有条件 → EvaluateViaFuncCall(condition, frame)
  │    │    ├─ ToBoolean == true → 命中
  │    │    ├─ ToBoolean == false → 跳过
  │    │    └─ 异常 → 清异常，跳过（不中断）
  │    └─ 条件函数无效 → 永不命中
  │
  ├─ 命中 → JSThread 进入 PAUSED
  │    ├─ 构建 CallFrame 链 (GenerateCallFrame)
  │    │    ├─ 当前帧 (函数名/位置/this)
  │    │    ├─ 父帧 (调用者)
  │    │    └─ ... 直到根帧
  │    ├─ 构建 scope chain (GetLocalVariables)
  │    │    ├─ Local (局部变量)
  │    │    ├─ Lexical (let/const)
  │    │    ├─ Closure (闭包捕获)
  │    │    ├─ Module (模块级)
  │    │    └─ Global (全局)
  │    ├─ 混合栈 → GenerateHybridFrames
  │    ├─ 异步栈 → GenerateAsyncFrames
  │    └─ AllowNotify()?
  │         ├─ yes → 发送 paused 事件
  │         └─ no → 静默（断连期间）
  │
  └─ 等待 resume/step/disable/dropFrame
       ├─ resume → 回到 RUNNING
       ├─ stepInto → HybridSingleStepFlag → RUNNING (单步)
       ├─ stepOver → 跳过子函数 → RUNNING
       ├─ stepOut → 跳出当前函数 → RUNNING
       ├─ evaluate → PAUSED (不变)
       ├─ dropFrame → PAUSED (深度-1)
       └─ continueToLocation → RUNNING (到指定位置)
```

## 附录 C：已有测试设计文档索引

| 编号 | 文件 | 测试点 | 维度 | 定位 |
|------|------|--------|------|------|
| 02 | `02-Evaluate表达式求值-测试设计.md` | 202 | E. 表达式求值与作用域 | 测试设计 |
| 03 | `03-条件断点-测试设计.md` | 73 | B-条件断点 | 测试设计 |
| **11** | **本文档** | **440** | **A-D, F-O 全维度** | **测试设计（"测什么"）** |
| **11b** | `11b-CDP命令序列补充.md` | ~120 | A-N, O 代表性测试点 | **执行手册（"怎么测"）** |
| **合计** | | **715** | **完整覆盖** | |
