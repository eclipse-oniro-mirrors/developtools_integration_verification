# ArkTS 异常回栈功能验证 — 完整测试设计

> 面向 **ArkTS-Dyn（动态）与 ArkTS-Sta（静态）** 两种语法模式，覆盖 **JSCrash / CPPCrash / AppFreeze** 三大异常场景的 **ArkTS 代码回栈功能** 验证。重点验证 faultlog 中 **栈回溯完整性、分类正确性、SourceMap 翻译准确性、异步栈串联有效性**。

---

## 1. 测试范围与架构概述

### 1.1 异常回栈全链路

```
异常发生
   ▼
┌──────────────┬──────────────┬──────────────┐
│  JSCrash     │  CPPCrash    │  AppFreeze   │
│ (未捕获异常)  │ (SIGSEGV/    │ (线程阻塞/   │
│              │  SIGABRT等)  │  生命周期超时) │
├──────────────┼──────────────┼──────────────┤
│ BuildJsStack │ BuildCrashInfo│ AcquireStack │
│ Trace        │ + Backtrace  │ + CatchJson  │
│ + SourceMap  │ + Hybrid     │   Stacktrace │
│ + AsyncStack │   Backtrace  │              │
├──────────────┼──────────────┼──────────────┤
│ faultloggerd │ faultloggerd │ hicollie     │
│ JS_STACKTRACE│ CPP_STACKTRACE│ APP_FREEZE  │
├──────────────┼──────────────┼──────────────┤
│ jscrash-{}   │ cppcrash-{}  │ appfreeze-{} │
│ faultlog文件 │ faultlog文件 │ faultlog文件 │
└──────────────┴──────────────┴──────────────┘
```

### 1.2 功能范围

| 功能域 | 子模块 | 对外入口 | 生成对象 |
|--------|--------|----------|----------|
| **JSCrash** | 未捕获异常 → `NapiUncaughtExceptionCallback` → `BuildJsStackTrace` | `throw new Error()` / `DFXJSNApi::BuildJsStackTrace` | `jscrash-{pid}-{tid}-{time}` faultlog |
| **CPPCrash** | 信号 → `OhosSignalManager::Handler` → `BuildCrashInfo` → `BacktraceHybrid` | SIGSEGV/SIGABRT/SIGBUS/SIGFPE/SIGILL | `cppcrash-{pid}-{tid}-{time}` faultlog |
| **AppFreeze** | `Watchdog::Timer` → `AppfreezeInner::ThreadBlock` → `AcquireStack` | 主线程阻塞 3s/6s / 生命周期超时 / 输入阻塞 | `appfreeze-{pid}-{time}` faultlog |
| **同步栈回溯** | `JsStackInfo::BuildJsStackTrace` / `BuildCrashInfo` | `DFXJSNApi::BuildJsStackTrace` / 信号 handler 内调用 | faultlog 中 `Stacktrace` / `HybridStack` 段 |
| **异步栈回溯** | `AsyncStackTraceManager::BuildAsyncStackTrace` | Promise 链 `.then` / `async` 回调 | faultlog 中 `AsyncStack` 段 |
| **混合栈回溯** | `BacktraceHybrid` / `ProcessHybridStack` | JS↔ETS↔Native 跨语言 | faultlog 中混合帧 |
| **SourceMap 翻译** | `SourceMap::SourceToGeneratedRow` | abc 位置 → 源码位置 | faultlog 中 `lineNumber`/`columnNumber` |
| **Crash 分类** | `AotCrashInfo` + `BuildCrashInfo` 中 `RuntimeInfoType` | `RuntimeInfoType::JS/AOT_CRASH/OTHERS` | faultlog 中 `JsCrashInfo` 或 `AotCrashInfo` |
| **逃生降级** | `AotCrashInfo` + `AotEscapeSignalHandler` | escape 文件 `/data/storage/ark-profile/aot_escape.txt` | escape 文件 + 下次启动回退解释器 |
| **JIT code dump** | `JsStackInfo::DumpJitCode` | crash 时 dump JIT 代码段 | `jitCode-{pid}` / `jitCode-elf` |

### 1.3 源码映射

| 功能域 | 关键源码路径 |
|--------|-------------|
| 信号处理 | `arkcompiler_ets_runtime/ecmascript/platform/unix/ohos/signal_manager.cpp`（`OhosSignalManager::Handler`）、`arkcompiler_runtime_core/static_core/runtime/signal_handler.cpp`（`SignalActionHandler`） |
| Crash 信息收集 | `arkcompiler_ets_runtime/ecmascript/dfx/stackinfo/js_stackinfo.{h,cpp}`（`BuildCrashInfo`、`BuildJsStackTrace`、`DumpJitCode`） |
| 栈帧解析 | `arkcompiler_ets_runtime/ecmascript/dfx/stackinfo/js_stackgetter.{h,cpp}`（`ParseMethodInfo`、`GetRunningState`、`CheckFrameType`） |
| 混合栈回溯 | `arkcompiler_ets_runtime/ecmascript/platform/backtrace.{h,cpp}`（`BacktraceHybrid`）、`arkcompiler_runtime_core/static_core/runtime/include/stack_walker.h`（`StackWalker`） |
| 异步栈追踪 | `arkcompiler_ets_runtime/ecmascript/dfx/stackinfo/async_stack_trace.{h,cpp}` |
| Crash 分类与逃生 | `arkcompiler_ets_runtime/ecmascript/platform/aot_crash_info.{h,cpp}`（`AotCrashInfo`）、`arkcompiler_runtime_core/static_core/runtime/aot_escape_signal_handler.cpp` |
| Faultlog 落盘 | `arkcompiler_ets_runtime/ecmascript/napi/dfx_jsnapi.{h,cpp}`（`DFXJSNApi`：`RequestFileDescriptor(FaultLoggerType)`） |
| AppFreeze | `ability_ability_runtime/interfaces/kits/native/appkit/dfr/appfreeze_inner.{h,cpp}`（`AppfreezeInner`）、`ability_ability_runtime/services/appdfr/src/appfreeze_manager.cpp`（`AppfreezeManager`） |
| Watchdog | `ability_ability_runtime/interfaces/kits/native/appkit/dfr/watchdog.{h,cpp}` |
| 未捕获异常回调 | `ability_ability_runtime/js_environment/interfaces/inner_api/uncaught_exception_callback.h`（`NapiUncaughtExceptionCallback`）、`ability_ability_runtime/ets_environment/interfaces/inner_api/ets_exception_callback.h` |
| FaultData 类型 | `ability_ability_runtime/interfaces/inner_api/app_manager/include/appmgr/fault_data.h`（`FaultDataType`：`CPP_CRASH`/`JS_ERROR`/`APP_FREEZE`） |
| 异常 IR | `arkcompiler_ets_frontend/ets2panda/ir/statements/throwStatement.{h,cpp}`、`tryStatement.{h,cpp}`、`catchClause.{h,cpp}` |

### 1.4 faultlog 文件结构约定

#### jscrash faultlog

```
Build name: {bundle_name}
VersionCode: {version_code}
VersionName: {version_name}
TimeStamp: {timestamp}
PID: {pid}
TID: {tid}
Reason: {error_name}: {error_message}
Stacktrace:
    at {function_name} ({file_name}:{line_number}:{column_number})
    at {function_name} ({file_name}:{line_number}:{column_number})
    ...
HybridStack:
    at {function_name} ({file_name}:{line_number}:{column_number})
    at native method (0x{address})
    ...
AsyncStack:
    at {function_name} ({file_name}:{line_number}:{column_number})
    ...
RuntimeInfo:
    CrashType: {JS/AOT_CRASH/OTHERS}
    CrashCount: {count}
```

#### cppcrash faultlog

```
Build name: {bundle_name}
PID: {pid}
TID: {tid}
Reason: {signal_name} (SIGSEGV/SIGABRT/...)
Cmdline: {process_cmdline}
Registers:
    fp: {value}
    sp: {value}
    pc: {value}
    ...
NativeStack:
    #00 {pc} {library}!{function}+{offset}
    #01 {pc} {library}!{function}+{offset}
    ...
JsStack:
    at {function_name} ({file_name}:{line_number}:{column_number})
    ...
RuntimeInfo:
    CrashType: {JS/AOT_CRASH/OTHERS}
```

#### appfreeze faultlog

```
PID: {pid}
Reason: {AppFreezeType} (THREAD_BLOCK_3S/THREAD_BLOCK_6S/LIFECYCLE_TIMEOUT/...)
TID: {tid}
MsgContent:
    {main_handler_dump}
    {main_stack_dump}
    {heap_info}
    {gc_info}
    {io_info}
TimeStamp: {timestamp}
```

---

## 2. JSCrash 异常回栈测试设计

### 2.1 测试点清单

| 编号 | 测试点 | 测试类型 | 优先级 |
|------|--------|----------|--------|
| JS-01 | 未捕获 Error 异常 → jscrash 回栈 | 功能 | P0 |
| JS-02 | 未捕获 TypeError 异常 → jscrash 回栈 | 功能 | P0 |
| JS-03 | 未捕获 RangeError 异常 → jscrash 回栈 | 功能 | P0 |
| JS-04 | 未捕获 SyntaxError 异常 → jscrash 回栈 | 功能 | P1 |
| JS-05 | 未捕获自定义异常类 → jscrash 回栈 | 功能 | P0 |
| JS-06 | jscrash 栈帧完整性验证（重点） | 功能 | P0 |
| JS-07 | jscrash SourceMap 翻译准确性（重点） | 功能 | P0 |
| JS-08 | jscrash 异步栈串联验证（重点） | 功能 | P0 |
| JS-09 | 深递归栈截断验证 | 边界 | P1 |
| JS-10 | try-catch 捕获后不产生 jscrash | 功能 | P0 |
| JS-11 | 多层 try-catch-finally 异常传播 | 功能 | P1 |
| JS-12 | NAPI 层抛出 JS 异常 → jscrash 回栈 | 功能 | P1 |
| JS-13 | Worker 线程未捕获异常 → jscrash | 功能 | P1 |
| JS-14 | jscrash 中 Error 对象 name/message/stack 完整 | 功能 | P0 |
| JS-15 | 重复 throw 同一异常 → jscrash 栈正确 | 边界 | P2 |
| JS-16 | throw 非 Error 对象（字符串/数字） | 边界 | P1 |
| JS-17 | OOM Error 未捕获 → jscrash | 边界 | P1 |
| JS-18 | 静态模式（ArkTS-Sta）异常回栈 | 功能 | P1 |
| JS-19 | errorManager.on('error') 监听回调 | 功能 | P1 |
| JS-20 | 异步函数 async/await 未捕获异常 → jscrash | 功能 | P0 |

### 2.2 测试用例

#### TC-JS-01: 未捕获 Error 异常 → jscrash 回栈

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已安装启动；`/data/log/faultlog/temp/` 可写 |
| **操作步骤** | 1. 应用内执行 `throw new Error('test error');`（无 try-catch 包裹） |
| **预期结果** | 进程终止；`/data/log/faultlog/temp/` 下生成 `jscrash-{pid}-*` 文件 |
| **生成对象验证** | jscrash faultlog 含：`Reason: Error: test error`；`Stacktrace:` 段含至少 1 帧 `at {function_name} ({file_name}:{line_number}:{column_number})`；栈顶帧为 `throw` 语句所在函数；`RuntimeInfo.CrashType: JS` |
| **验证方法** | 读取 faultlog；解析 `Stacktrace` 段；验证帧数 > 0；栈顶帧函数名与源码一致 |

#### TC-JS-06: jscrash 栈帧完整性验证（重点）

| 项 | 内容 |
|----|------|
| **前置条件** | 应用含多层调用链代码 |
| **操作步骤** | 1. 编写调用链：`funcA() → funcB() → funcC() → throw new Error('deep')`；2. 执行 `funcA()`（无 try-catch） |
| **预期结果** | jscrash faultlog 的 `Stacktrace` 段含完整调用链 |
| **生成对象验证** | **重点检查栈帧**：`Stacktrace` 含至少 3 帧；**栈顶**（第 1 帧）：函数名=`funcC`，文件名=源码文件，行号=`throw` 所在行；**第 2 帧**：函数名=`funcB`，行号=`funcC()` 调用行；**第 3 帧**：函数名=`funcA`，行号=`funcB()` 调用行；每帧格式 `at {function_name} ({file_name}:{line_number}:{column_number})` 完整 |
| **验证方法** | 从 faultlog 提取 `Stacktrace` 段；按行解析帧信息；逐帧对比源码函数名和行号 |

#### TC-JS-07: jscrash SourceMap 翻译准确性（重点）

| 项 | 内容 |
|----|------|
| **前置条件** | 应用含 SourceMap（abc 文件含 debug 信息） |
| **操作步骤** | 1. 在 TS 源码特定行（如第 42 行）编写 `throw new Error('source_map_test')`；2. 编译为 abc（含 SourceMap）；3. 运行触发异常；4. 读取 jscrash faultlog 中 `Stacktrace` 栈顶帧的 `lineNumber` |
| **预期结果** | faultlog 中 `lineNumber` 映射回原始 TS 源码行号 |
| **生成对象验证** | **重点检查 SourceMap 翻译**：jscrash `Stacktrace` 栈顶帧 `lineNumber` == 源码中 `throw` 语句实际行号（如 42）；`columnNumber` 映射回源码列号；`file_name` 为原始 `.ts`/`.ets` 文件名（非 abc 文件名）；映射缺失时 `lineNumber=-1` 不崩 |
| **验证方法** | 将 faultlog `lineNumber`/`columnNumber` 与 TS 源码实际行列对比 |

#### TC-JS-08: jscrash 异步栈串联验证（重点）

| 项 | 内容 |
|----|------|
| **前置条件** | 应用含 Promise 链式调用 |
| **操作步骤** | 1. 编写异步链：`asyncFunc1().then(() => asyncFunc2()).then(() => { throw new Error('async_chain') })`；2. 执行触发异常 |
| **预期结果** | jscrash faultlog 含 `AsyncStack` 段，串联 Promise 链创建位置 |
| **生成对象验证** | **重点检查异步栈串联**：jscrash 含 `AsyncStack:` 段；异步栈含 `asyncFunc1` 创建位置、`asyncFunc2` 创建位置、throw 位置；各层 `lineNumber`/`columnNumber` 对应源码中 `.then` 回调定义位置；`Stacktrace` 栈顶为 throw 所在匿名函数 |
| **验证方法** | 从 faultlog 提取 `AsyncStack` 段；验证含 Promise 链各层创建位置 |

#### TC-JS-09: 深递归栈截断

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. 编写递归函数 `recursive(n) { if (n == 0) throw new Error('deep_recurse'); recursive(n-1) }`；2. 执行 `recursive(100)` |
| **预期结果** | jscrash `Stacktrace` 截断在 `JS_STACK_TRACE_DEPTH_MAX=64`；不栈溢出；不无限回退 |
| **生成对象验证** | jscrash `Stacktrace` 帧数 <= 64；栈顶为 `recursive` 函数（n=0 处）；栈底为初始调用 |
| **验证方法** | 统计 `Stacktrace` 帧数 <= 64 |

#### TC-JS-16: throw 非 Error 对象

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. 执行 `throw 'string error'`；2. 执行 `throw 42`；3. 执行 `throw { code: 1, msg: 'custom' }` |
| **预期结果** | 每次产生 jscrash；faultlog `Reason` 字段反映非 Error 对象 |
| **生成对象验证** | `throw 'string error'` → `Reason: string: string error` 或 `Reason: Error: string error`；`throw 42` → `Reason: number: 42` 或类似；`throw {}` → `Reason: object: [object Object]` 或类似；`Stacktrace` 仍含调用链 |
| **验证方法** | 读取 faultlog `Reason` 字段 |

#### TC-JS-20: async/await 未捕获异常 → jscrash

| 项 | 内容 |
|----|------|
| **前置条件** | 应用含 async 函数 |
| **操作步骤** | 1. 编写 `async function asyncThrow() { throw new Error('async_throw') }`；2. 调用 `asyncThrow()`（无 await/catch） |
| **预期结果** | Promise rejection 未捕获 → jscrash；含同步栈 + 异步栈 |
| **生成对象验证** | jscrash `Stacktrace` 栈顶为 `asyncThrow` 函数；`AsyncStack` 含 async 函数创建/调度位置；`Reason: Error: async_throw` |
| **验证方法** | 验证 `Stacktrace` + `AsyncStack` 均存在 |

---

## 2.5 Native 方法调用产生 JSCrash 的回栈完整性验证（重点专项）

> **背景**：ArkTS 代码调用的方法实现实际是 native（builtin 内置方法 / NAPI 方法 / ArkUI 框架 native 方法），native 实现内部抛出 JS 异常（TypeError/RangeError/SyntaxError 等），异常未捕获最终产生 **jscrash**（非 cppcrash）。此场景回栈完整性是验证重点。

### 2.5.1 回栈机制分析

**源码路径**：`arkcompiler_ets_runtime/ecmascript/dfx/stackinfo/js_stackinfo.cpp:184-248`（`BuildJsStackTrace`）

```
ArkTS 调用 native 方法 → native 内部 throw JS Error → 未捕获 → jscrash

jscrash faultlog 栈来源：
  ┌─────────────────────────────────────────────────────────┐
  │ Stacktrace:（来自 Error.stack 属性，JS 层栈）            │
  │   at funcA (file.ets:10:5)                              │
  │   at native method (0x7f...)  ← native 方法仅显示地址    │
  │   at funcB (file.ets:20:3)                              │
  ├─────────────────────────────────────────────────────────┤
  │ HybridStack:（来自 BuildNativeAndJsStackTrace）          │
  │   at funcA (file.ets:10:5)     ← JS 帧完整              │
  │   at native method (0x7f...)   ← native 帧仅地址        │
  │   BASELINE_BUILTIN_FRAME       ← 完全跳过（continue）   │
  ├─────────────────────────────────────────────────────────┤
  │ AsyncStack:（如有）                                     │
  └─────────────────────────────────────────────────────────┘
```

**关键源码逻辑**（`js_stackinfo.cpp:198-231`）：

```cpp
for (; !it.Done() && depth > 0; it.Advance<GCVisitedFlag::HYBRID_STACK>()) {
    if (it.GetFrameType() == FrameType::BASELINE_BUILTIN_FRAME) {
        // Baseline builtin 帧：跳过，仅记录 return addr
        baselineNativePc = frame->GetReturnAddr();
        continue;  // ← 不出现在栈中
    }
    if (!it.IsJSFrame()) {
        continue;  // ← 非 JS 帧跳过
    }
    auto method = it.CheckAndGetMethod();
    if (!method->IsNativeWithCallField()) {
        // 普通 JS 方法：完整输出 functionName/fileName/lineNumber/columnNumber
        AppendJsStackTraceInfo(data, ...);
    } else if (needNative) {
        // Native 方法（NAPI/builtin）：仅输出 "at native method (0x地址)"
        data.append("    at native method (").append(strm.str()).append(")\n");
        // ← 无函数名！仅地址
    }
    // needNative=false 时 native 方法帧也被跳过
}
```

**回栈完整性风险点**：

| 风险点 | 说明 | 影响 |
|--------|------|------|
| **native 方法名缺失** | native 帧仅显示 `at native method (0x7f...)`，无函数名 | 无法定位是哪个 native 方法抛出异常 |
| **BASELINE_BUILTIN_FRAME 跳过** | builtin 帧完全不出现在栈中 | JS 调用方与异常点之间可能出现"帧断裂" |
| **非 JS 帧跳过** | `if (!it.IsJSFrame()) continue;` | Stub/AOT 帧不出现在 JS 栈中 |
| **needNative 开关** | `BuildJsStackTrace(thread, false)` 时不输出 native 帧 | `DFXJSNApi::BuildJsStackTrace` 路径丢失全部 native 帧 |
| **JS→native→JS 多层调用** | 中间 native 帧断裂 | 栈不连续，难以追踪完整调用链 |
| **Stacktrace vs HybridStack 不一致** | Error.stack（JS 层）与 HybridStack（运行时层）可能帧数不同 | 两段栈信息可能不一致 |

### 2.5.2 测试点清单

| 编号 | 测试点 | 测试类型 | 优先级 |
|------|--------|----------|--------|
| NJ-01 | Builtin 方法（Array.push on Proxy）抛 TypeError → jscrash 栈完整性（重点） | 功能 | P0 |
| NJ-02 | Builtin 方法（JSON.parse 无效 JSON）抛 SyntaxError → jscrash 栈完整性（重点） | 功能 | P0 |
| NJ-03 | Builtin 方法（JSON.stringify 循环引用）抛 TypeError → jscrash 栈完整性 | 功能 | P0 |
| NJ-04 | Builtin 方法（Object.defineProperty 冻结对象）抛 TypeError → jscrash 栈完整性 | 功能 | P1 |
| NJ-05 | Builtin 方法（Reflect.apply 非函数）抛 TypeError → jscrash 栈完整性 | 功能 | P1 |
| NJ-06 | NAPI 方法抛 JS 异常 → jscrash 栈中 native method 帧验证（重点） | 功能 | P0 |
| NJ-07 | ArkUI 框架 native 方法抛 JS 异常 → jscrash 栈完整性 | 功能 | P0 |
| NJ-08 | JS→native→JS→native 多层调用链 → jscrash 栈连续性验证（重点） | 功能 | P0 |
| NJ-09 | native 方法帧显示 `at native method (0x地址)` 格式验证 | 功能 | P0 |
| NJ-10 | BASELINE_BUILTIN_FRAME 跳过 → 栈中不含 builtin 帧 | 边界 | P1 |
| NJ-11 | Stacktrace（Error.stack）与 HybridStack 帧数对比 | 功能 | P1 |
| NJ-12 | needNative=true vs false 对比（BuildNativeAndJsStackTrace vs BuildJsStackTrace） | 功能 | P1 |
| NJ-13 | native 方法抛出自定义 Error 子类 → jscrash 栈完整性 | 功能 | P1 |
| NJ-14 | 多层 try-catch 中 native 方法抛异常被外层捕获 → 不产生 jscrash | 功能 | P1 |
| NJ-15 | native 方法在 async/await 链中抛异常 → jscrash + AsyncStack | 功能 | P0 |
| NJ-16 | decodeURI/encodeURI builtin 抛 URIError → jscrash 栈完整性 | 功能 | P2 |
| NJ-17 | Promise.reject 在 native 方法中 → jscrash 栈完整性 | 功能 | P1 |
| NJ-18 | native 方法抛 RangeError（Array 超大 length）→ jscrash 栈完整性 | 功能 | P1 |
| NJ-19 | 静态模式（ArkTS-Sta）native 方法调用 → jscrash 栈完整性 | 功能 | P1 |
| NJ-20 | native 方法调用链深度递归 → jscrash 栈截断验证 | 边界 | P2 |

### 2.5.3 测试用例

#### TC-NJ-01: Builtin 方法（Array.push on Proxy）抛 TypeError → jscrash 栈完整性

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动；`/data/log/faultlog/temp/` 可写 |
| **操作步骤** | 1. 编写代码：`const proxy = new Proxy([], { set: () => { throw new TypeError('proxy reject') } }); proxy.push(1);`（`push` 是 native builtin，在 Proxy 上调用会触发 `set` trap 抛 TypeError） |
| **预期结果** | 进程终止；生成 `jscrash-{pid}-*` faultlog |
| **生成对象验证** | **重点检查栈完整性**：jscrash `Stacktrace:` 段含：栈顶帧为 Proxy `set` trap 回调（匿名函数或 `set` 标注）；**调用方帧**：`proxy.push(1)` 所在的 ArkTS 函数名 + 源码行号；`Reason: TypeError: proxy reject`；`HybridStack:` 段含：JS 调用方帧（`functionName`/`fileName`/`lineNumber` 完整）；**native builtin 帧**：`push` 的 builtin 实现帧可能显示为 `at native method (0x...)` 或被 `BASELINE_BUILTIN_FRAME` 跳过（不出现）；**帧连续性**：JS 调用方帧 → trap 回调帧之间不应出现"空洞"（中间无未标注的帧） |
| **验证方法** | 读取 faultlog；提取 `Stacktrace` + `HybridStack`；验证 JS 调用方帧函数名和行号正确；验证 native builtin 帧处理符合预期（`at native method` 或跳过）；验证无栈帧空洞 |

#### TC-NJ-02: Builtin 方法（JSON.parse 无效 JSON）抛 SyntaxError → jscrash 栈完整性

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. 编写代码：`function parseInvalidJson() { const result = JSON.parse('{"invalid":}'); return result; }`；2. 执行 `parseInvalidJson()`（无 try-catch） |
| **预期结果** | jscrash faultlog 生成；`Reason: SyntaxError: Unexpected token}` |
| **生成对象验证** | **重点检查栈完整性**：`Stacktrace:` 栈顶帧为 `parseInvalidJson`（ArkTS 函数名）；行号为 `JSON.parse` 调用行；`columnNumber` 为 `JSON.parse` 列位置；`file_name` 为 `.ts`/`.ets` 源码文件；`HybridStack:` 含 `parseInvalidJson` 帧（完整 functionName/fileName/lineNumber）；`JSON.parse` 的 native builtin 帧可能显示为 `at native method (0x...)` 或被跳过；**调用方帧**（调用 `parseInvalidJson` 的函数）在栈中出现 |
| **验证方法** | 读取 faultlog；验证栈顶帧为 `parseInvalidJson`；行号对应 `JSON.parse` 调用行；源码文件名正确 |

#### TC-NJ-06: NAPI 方法抛 JS 异常 → jscrash 栈中 native method 帧验证

| 项 | 内容 |
|----|------|
| **前置条件** | 应用含 NAPI 模块（自定义 native addon）；NAPI 方法内部通过 `napi_throw_type_error` 抛 TypeError |
| **操作步骤** | 1. 编写 NAPI C++ 方法：`napi_value MyNapiMethod(napi_env env, napi_callback_info info) { napi_throw_type_error(env, nullptr, "napi type error"); return nullptr; }`；2. ArkTS 调用：`function callNapiMethod() { myModule.myNapiMethod(); }`；3. 执行 `callNapiMethod()`（无 try-catch） |
| **预期结果** | jscrash faultlog 生成；`Reason: TypeError: napi type error` |
| **生成对象验证** | **重点检查 native method 帧**：`Stacktrace:` 段含 ArkTS 调用方帧 `callNapiMethod`（函数名 + 源码行列号）；**native 方法帧**：在 `callNapiMethod` 之后应出现 `at native method (0x...)` 行（`needNative=true` 时）；该帧格式为 `at native method (0x7fXXXXXXXX)` — **仅地址无函数名**；`HybridStack:` 段同样含 native method 帧（地址格式）；**帧顺序**：栈顶为异常抛出点 → native method 帧 → ArkTS 调用方帧 → 更上层调用方 |
| **验证方法** | 读取 faultlog；在 `HybridStack` 中查找 `at native method (` 字符串；验证其后跟地址格式（`0x` 开头）；验证 native method 帧前后为 JS 帧；验证 ArkTS 调用方帧函数名和行号正确 |

#### TC-NJ-08: JS→native→JS→native 多层调用链 → jscrash 栈连续性验证

| 项 | 内容 |
|----|------|
| **前置条件** | 应用含多层 JS↔native 交叉调用代码 |
| **操作步骤** | 1. 编写调用链：`funcA() { nativeBuiltinB() }`（`funcA` 是 ArkTS，`nativeBuiltinB` 是 builtin 如 `JSON.parse`）；`nativeBuiltinB()` 内部回调 ArkTS `funcC() { napiMethodD() }`（`napiMethodD` 是 NAPI）；`napiMethodD()` 内部 `napi_throw_error`；2. 执行 `funcA()` |
| **预期结果** | jscrash faultlog 生成；栈含多层 JS↔native 交叉帧 |
| **生成对象验证** | **重点检查栈连续性**：`HybridStack` 帧序列应为：`funcC`（JS 帧，完整信息）→ `at native method (0x...)`（NAPI 帧或跳过）→ `funcA`（JS 帧，完整信息）→ `at native method (0x...)`（builtin 帧或跳过）→ 根帧；**每对 JS↔native 之间不应有"帧空洞"**（即两个相邻 JS 帧之间至少应有 native method 帧标注或 builtin 帧被跳过的痕迹）；**SourceMap 翻译**：`funcA` 和 `funcC` 的 `lineNumber`/`columnNumber` 映射回源码位置 |
| **验证方法** | 读取 faultlog `HybridStack`；逐帧分析帧类型（JS 帧有 functionName + 源码位置，native 帧有 `at native method`）；验证 JS↔native 交替时无帧丢失 |

#### TC-NJ-09: native 方法帧显示格式验证

| 项 | 内容 |
|----|------|
| **前置条件** | 应用含 NAPI 方法调用 |
| **操作步骤** | 1. 通过 NAPI 方法抛出 JS 异常；2. 读取 jscrash faultlog |
| **预期结果** | faultlog 中 native 方法帧格式为 `at native method (0x地址)` |
| **生成对象验证** | **格式验证**：native 帧格式严格为 `    at native method (0x[0-9a-f]+)\n`；地址为合法十六进制（`0x` 开头）；**对比**：JS 帧格式为 `    at {functionName} ({fileName}:{line}:{column})\n`；两种格式可区分 |
| **验证方法** | 正则匹配 `at native method \(0x[0-9a-fA-F]+\)` |

#### TC-NJ-11: Stacktrace（Error.stack）与 HybridStack 帧数对比

| 项 | 内容 |
|----|------|
| **前置条件** | 应用含 JS→native→throw 调用链 |
| **操作步骤** | 1. 通过 native 方法抛异常产生 jscrash；2. 分别统计 `Stacktrace` 和 `HybridStack` 段的帧数 |
| **预期结果** | 两段栈帧数可能不同；但不应有帧丢失 |
| **生成对象验证** | `Stacktrace`（来自 Error.stack）：含 JS 帧列表，native 帧可能不出现或为 `at native method`；`HybridStack`（来自 BuildNativeAndJsStackTrace）：含 JS 帧 + native 帧列表；**JS 帧在两段中一致**（相同函数名和行列号）；**native 帧在 HybridStack 中可能更多**（Error.stack 可能省略部分 native 帧）；**帧数差异**：`HybridStack帧数 >= Stacktrace帧数` |
| **验证方法** | 分别提取两段栈帧列表；比对 JS 帧一致性；验证 HybridStack 帧数 >= Stacktrace 帧数 |

#### TC-NJ-12: needNative=true vs false 对比

| 项 | 内容 |
|----|------|
| **前置条件** | 应用含 NAPI 方法调用 |
| **操作步骤** | 1. 分别调用 `DFXJSNApi::BuildNativeAndJsStackTrace`（needNative=true）和 `DFXJSNApi::BuildJsStackTrace`（needNative=false）构建栈；2. 对比输出 |
| **预期结果** | `needNative=true` 含 `at native method` 帧；`needNative=false` 不含 |
| **生成对象验证** | `BuildNativeAndJsStackTrace` 输出含 `at native method (0x...)` 行；`BuildJsStackTrace` 输出不含 `at native method` 行；两者 JS 帧部分一致 |
| **验证方法** | 对比两段输出；验证 native 帧差异 |

#### TC-NJ-15: native 方法在 async/await 链中抛异常 → jscrash + AsyncStack

| 项 | 内容 |
|----|------|
| **前置条件** | 应用含 async 函数调用 native 方法 |
| **操作步骤** | 1. 编写 `async function asyncCallNative() { const result = JSON.parse('invalid'); return result; }`；2. 调用 `asyncCallNative()`（无 await/catch） |
| **预期结果** | jscrash 生成；含 `Stacktrace` + `HybridStack` + `AsyncStack` 三段 |
| **生成对象验证** | `Stacktrace` 栈顶为 `asyncCallNative`（含 `JSON.parse` 调用行列号）；`HybridStack` 含 `asyncCallNative` 帧 + 可能的 native method 帧；`AsyncStack` 含 `asyncCallNative` 创建位置；`Reason: SyntaxError` |
| **验证方法** | 验证三段栈信息均存在；AsyncStack 含 async 函数创建位置 |

### 2.5.4 Native 方法调用 → JSCrash 回栈完整性检查矩阵

| 检查项 | 检查内容 | 通过标准 |
|--------|----------|----------|
| jscrash 文件存在 | `jscrash-{pid}-*` | 文件存在 |
| Reason 含异常类型 | `TypeError`/`SyntaxError`/`RangeError`/`URIError` 等 | 与 native 方法抛出的异常类型一致 |
| Stacktrace 段存在 | `Stacktrace:` | 存在 |
| Stacktrace 含 JS 调用方帧 | ArkTS 调用 native 方法的函数名 + 源码行列号 | 函数名和行号正确 |
| HybridStack 段存在 | `HybridStack:` | 存在 |
| HybridStack 含 native method 帧（needNative=true 时） | `at native method (0x...)` | 存在且格式正确 |
| native method 帧格式 | `at native method (0x[0-9a-f]+)` | 严格匹配 |
| native method 帧无函数名 | native 帧仅含地址 | 无 builtin/NAPI 方法名（已知限制） |
| BASELINE_BUILTIN_FRAME 跳过 | builtin 帧不出现 | 栈中无 baseline builtin 帧 |
| JS↔native 帧交替连续 | 相邻 JS 帧间有 native 帧或跳过标注 | 无帧空洞 |
| JS 帧完整 | functionName + fileName + lineNumber + columnNumber | 全部存在 |
| SourceMap 翻译 | JS 帧 lineNumber 映射回源码 | 非 abc 位置 |
| AsyncStack 段（async 场景） | `AsyncStack:` | 存在且含 async 函数创建位置 |
| Stacktrace 与 HybridStack JS 帧一致 | 两段中 JS 帧函数名和行号一致 | 一致 |
| HybridStack 帧数 >= Stacktrace 帧数 | HybridStack 含更多 native 帧 | true |

---

## 3. CPPCrash 异常回栈测试设计

### 3.1 测试点清单

| 编号 | 测试点 | 测试类型 | 优先级 |
|------|--------|----------|--------|
| CP-01 | SIGSEGV 空指针 → cppcrash 回栈 | 功能 | P0 |
| CP-02 | SIGABRT → cppcrash 回栈 | 功能 | P0 |
| CP-03 | SIGBUS → cppcrash 回栈 | 功能 | P1 |
| CP-04 | SIGFPE 除零 → cppcrash 回栈 | 功能 | P1 |
| CP-05 | SIGILL → cppcrash 回栈 | 功能 | P1 |
| CP-06 | cppcrash NativeStack + JsStack 混合栈验证（重点） | 功能 | P0 |
| CP-07 | AOT crash 分类与栈回溯 | 功能 | P0 |
| CP-08 | JIT crash 分类与栈回溯 | 功能 | P0 |
| CP-09 | AOT crash 1 次即逃生（escape 文件） | 功能 | P0 |
| CP-10 | OTHERS crash 3 次逃生 | 功能 | P0 |
| CP-11 | JS crash 3 次逃生 | 功能 | P1 |
| CP-12 | JIT crash 误分类为 OTHERS 验证 | 边界 | P1 |
| CP-13 | 信号链重入保护（同信号嵌套） | 稳定性 | P0 |
| CP-14 | 多线程同时 crash → 信号 42 | 稳定性 | P1 |
| CP-15 | JIT code dump（jitCode-{pid}）验证 | 功能 | P1 |
| CP-16 | escape 文件一次性消费验证 | 功能 | P0 |
| CP-17 | crash 中 fork heap dump 不死锁 | 交互 | P1 |
| CP-18 | SuspendAll 卡死 → FATAL abort | 稳定性 | P1 |
| CP-19 | 无界递归栈防护 | 稳定性 | P1 |
| CP-20 | release 构建无符号 → `??` 标注 | 边界 | P2 |
| CP-21 | 静态模式（ArkTS-Sta）native crash 回栈 | 功能 | P1 |
| CP-22 | NAPI 层 native crash → cppcrash | 功能 | P1 |
| CP-23 | crash 逃生后不 boot loop 验证 | 稳定性 | P0 |

### 3.2 测试用例

#### TC-CP-01: SIGSEGV 空指针 → cppcrash 回栈

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动；可通过 NAPI 注入 native crash |
| **操作步骤** | 1. 通过 NAPI 调用 C++ 函数解引用空指针 `int* p = nullptr; *p = 42;` |
| **预期结果** | 进程终止；`/data/log/faultlog/temp/` 下生成 `cppcrash-{pid}-*` 文件 |
| **生成对象验证** | cppcrash faultlog 含：`Reason: SIGSEGV`；`NativeStack:` 段含至少 1 帧 `{library}!{function}+{offset}`；`Registers:` 含 `pc`/`sp`/`fp` 值；`RuntimeInfo.CrashType: OTHERS`（native crash）；可能含 `JsStack:` 段（如果有 JS 帧在调用链中） |
| **验证方法** | 读取 faultlog；验证 `Reason` 含 `SIGSEGV`；`NativeStack` 帧数 > 0 |

#### TC-CP-06: cppcrash NativeStack + JsStack 混合栈验证（重点）

| 项 | 内容 |
|----|------|
| **前置条件** | 应用含 JS→NAPI→C++ 调用链 |
| **操作步骤** | 1. 编写调用链：JS `callNative()` → NAPI `napi_call_native()` → C++ `crashFunc()`（空指针解引用）；2. 执行 `callNative()` |
| **预期结果** | cppcrash faultlog 含混合栈：NativeStack（C++/NAPI 帧）+ JsStack（JS 帧） |
| **生成对象验证** | **重点检查混合栈**：`NativeStack:` 段含：栈顶帧为 `crashFunc`（C++ 函数，含 `+offset`）；上层帧含 NAPI 桥接函数；库路径正确；`JsStack:` 段含：`callNative` 函数帧（JS 函数名 + 源码行列号）；两栈衔接处无断裂（NAPI 帧在 NativeStack 尾部，JS 帧在 JsStack 头部） |
| **验证方法** | 从 faultlog 提取 `NativeStack` + `JsStack` 两段；验证 NAPI→JS 边界帧衔接正确 |

#### TC-CP-07: AOT crash 分类与栈回溯

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已 AOT 编译（有 .an 文件）；AOT 模式运行 |
| **操作步骤** | 1. 在 AOT 编译的代码路径中注入 crash（通过构造 AOT 帧 crash 场景）；2. 触发 crash |
| **预期结果** | cppcrash faultlog 分类为 `AOT_CRASH`；栈含 AOT 帧 |
| **生成对象验证** | faultlog `RuntimeInfo.CrashType: AOT_CRASH`；`NativeStack` 中含 AOT 代码段帧（`{library}!{function}+{offset}`，library 为 .an 文件）；`AotCrashInfo` 计数 +1 |
| **验证方法** | 验证 `CrashType` 为 `AOT_CRASH`；NativeStack 中有 AOT 库帧 |

#### TC-CP-09: AOT crash 1 次即逃生（escape 文件）

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已 AOT 编译；AOT 模式运行；沙箱可写 |
| **操作步骤** | 1. 触发 1 次 AOT crash；2. 检查 escape 文件；3. 重启应用；4. 验证是否回退解释器 |
| **预期结果** | AOT crash 1 次即达阈值（`AOT_CRASH_COUNT=1`）；escape 文件生成；下次启动回退解释器 |
| **生成对象验证** | faultlog `CrashType: AOT_CRASH`；`CrashCount: 1`；`/data/storage/ark-profile/aot_escape.txt` 文件存在（或沙箱 `escape_*` 文件）；重启后应用以解释器模式运行（无 AOT 加速） |
| **验证方法** | 检查 escape 文件存在；重启后 hilog 含 "AOT escape" 或 "fallback to interpreter" 日志 |

#### TC-CP-13: 信号链重入保护

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. 在 crash handler 执行过程中再次触发同一信号（如 SIGSEGV handler 内再次 SIGSEGV） |
| **预期结果** | 重入保护生效；不二次进入 handler；不递归崩溃 |
| **生成对象验证** | faultlog 生成正常（不因重入崩溃导致无 faultlog）；无二次 crash 的 faultlog |
| **验证方法** | 检查 faultlog 数量为 1（不因重入产生多个）；进程终止不致系统挂起 |

#### TC-CP-15: JIT code dump 验证

| 项 | 内容 |
|----|------|
| **前置条件** | 应用使用 JIT 编译（JIT 模式运行）；crash 时栈含 JIT 帧 |
| **操作步骤** | 1. 运行 JIT 编译的代码；2. 触发 crash（栈含 JIT 帧） |
| **预期结果** | crash 时 dump JIT 代码段；生成 `jitCode-{pid}` 和 `jitCode-elf` 文件 |
| **生成对象验证** | `/data/log/faultlog/` 下含 `jitCode-{pid}` 文件（JIT 代码段 dump）；含 `jitCode-elf` 文件（JIT ELF 信息）；faultlog `NativeStack` 中 JIT 帧可符号化（使用 jitCode-elf） |
| **验证方法** | 检查 `jitCode-{pid}` 和 `jitCode-elf` 文件存在；使用 `llvm-symbolizer` + jitCode-elf 符号化 JIT 帧 |

---

## 4. AppFreeze 异常回栈测试设计

### 4.1 测试点清单

| 编号 | 测试点 | 测试类型 | 优先级 |
|------|--------|----------|--------|
| AF-01 | 主线程阻塞 3s → THREAD_BLOCK_3S | 功能 | P0 |
| AF-02 | 主线程阻塞 6s → THREAD_BLOCK_6S | 功能 | P0 |
| AF-03 | 生命周期超时 → LIFECYCLE_TIMEOUT | 功能 | P0 |
| AF-04 | 输入阻塞 → APP_INPUT_BLOCK | 功能 | P1 |
| AF-05 | 业务线程阻塞 → BUSSINESS_THREAD_BLOCK_3S | 功能 | P1 |
| AF-06 | appfreeze faultlog 主线程栈验证（重点） | 功能 | P0 |
| AF-07 | appfreeze faultlog 主线程 dump 内容验证 | 功能 | P0 |
| AF-08 | appfreeze faultlog 堆/GC/IO 信息验证 | 功能 | P1 |
| AF-09 | GC 阻塞导致 appfreeze → CheckBlockInGC | 功能 | P1 |
| AF-10 | Watchdog 定时器验证（10s 第一次检测） | 功能 | P1 |
| AF-11 | appfreeze 前后台行为差异 | 功能 | P1 |
| AF-12 | appfreeze 超过上报次数 → AppfreezeHandleOverReportCount | 边界 | P2 |
| AF-13 | 应用无响应 通知 → Notify应用无响应 | 功能 | P1 |
| AF-14 | appfreeze 后 AppFreezeRecovery 恢复 | 功能 | P1 |
| AF-15 | 主线程栈获取 AcquireStack 验证 | 功能 | P0 |
| AF-16 | 静态模式 appfreeze 回栈 | 功能 | P1 |

### 4.2 测试用例

#### TC-AF-01: 主线程阻塞 3s → THREAD_BLOCK_3S

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动；Watchdog 已初始化（`INI_TIMER_FIRST_SECOND=10000`） |
| **操作步骤** | 1. 在主线程执行 `while(true) {}` 死循环（阻塞 3s 以上） |
| **预期结果** | Watchdog 检测主线程阻塞 3s → `ThreadBlock(THREAD_BLOCK_3S)` → 生成 appfreeze faultlog |
| **生成对象验证** | `/data/log/faultlog/temp/` 下生成 `appfreeze-{pid}-*` 文件；faultlog `Reason: THREAD_BLOCK_3S`；含主线程栈信息 |
| **验证方法** | 读取 faultlog；验证 `Reason` 为 `THREAD_BLOCK_3S` |

#### TC-AF-06: appfreeze faultlog 主线程栈验证（重点）

| 项 | 内容 |
|----|------|
| **前置条件** | 应用含多层调用链 |
| **操作步骤** | 1. 编写调用链：`onClick() → processData() → heavyLoop()`（死循环）；2. 点击 UI 触发 `onClick` 阻塞 6s |
| **预期结果** | appfreeze faultlog 含主线程完整调用栈 |
| **生成对象验证** | **重点检查主线程栈**：appfreeze faultlog `MsgContent` 含 `MainStackDump` 段；栈帧含 `onClick` → `processData` → `heavyLoop` 调用链；每帧含函数名、源码文件、行号；JS 帧经 SourceMap 翻译为 `.ts`/`.ets` 源码位置 |
| **验证方法** | 从 faultlog 提取 `MainStackDump` 段；逐帧对比源码函数名和行号 |

#### TC-AF-07: appfreeze faultlog 主线程 dump 内容验证

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. 主线程阻塞 6s 触发 appfreeze；2. 读取 faultlog 完整内容 |
| **预期结果** | faultlog 含主线程 dump 信息 |
| **生成对象验证** | faultlog `MsgContent` 含：`MainHandler` dump（EventHandler 队列信息）；`MainStack` dump（主线程调用栈）；`HeapInfo`（堆使用量：totalSize/objectSize/sharedSize）；`GCInfo`（GC 统计信息）；`IOInfo`（IO 统计信息）；`ProcessLifeTime`（进程运行时长）；`ProcStatm`（进程内存统计） |
| **验证方法** | 逐段验证 faultlog `MsgContent` 中各 dump 段存在且非空 |

#### TC-AF-09: GC 阻塞导致 appfreeze

| 项 | 内容 |
|----|------|
| **前置条件** | 应用高频分配触发 GC |
| **操作步骤** | 1. 持续高频分配对象触发长时间 GC STW；2. 主线程因 GC 阻塞超过 3s |
| **预期结果** | `CheckBlockInGC` 判定为 GC 阻塞 → `isBlockInGc=true`；appfreeze faultlog 含 GC 信息 |
| **生成对象验证** | faultlog `isBlockInGc: true`；`GCInfo` 段含 GC 类型、STW 耗时、堆大小变化；`Reason` 仍为 `THREAD_BLOCK_3S` 或 `THREAD_BLOCK_6S` |
| **验证方法** | 验证 faultlog `isBlockInGc` 为 true；`GCInfo` 段非空 |

---

## 5. 异步栈追踪测试设计

### 5.1 测试点清单

| 编号 | 测试点 | 测试类型 | 优先级 |
|------|--------|----------|--------|
| AS-01 | Promise 链回溯（A→then→B→then→C） | 功能 | P0 |
| AS-02 | async/await 链回溯 | 功能 | P0 |
| AS-03 | 链深度截断（>8 层） | 边界 | P1 |
| AS-04 | 栈数量上限（>4K Promise） | 边界 | P1 |
| AS-05 | asyncTaskId 回绕 | 边界 | P2 |
| AS-06 | Promise pending 超时清理（>5s） | 边界 | P1 |
| AS-07 | weak_ptr 父引用失效（GC 后） | 稳定性 | P1 |
| AS-08 | debug 模式开关 | 功能 | P1 |
| AS-09 | 多 Worker 异步链隔离 | 功能 | P1 |
| AS-10 | GC 期异步栈构建 | 稳定性 | P1 |
| AS-11 | jscrash 中 AsyncStack 段完整性（重点） | 功能 | P0 |
| AS-12 | appfreeze 中异步栈信息 | 功能 | P1 |

#### TC-AS-01: Promise 链回溯

| 项 | 内容 |
|----|------|
| **前置条件** | debug 模式运行 |
| **操作步骤** | 1. 编写 `funcA().then(() => funcB()).then(() => { throw new Error('chain') })`；2. 执行触发异常 |
| **预期结果** | jscrash `AsyncStack` 段含 A/B/C 创建位置 |
| **生成对象验证** | `AsyncStack` 段含 3 层；第 1 层为 `funcA` 创建位置；第 2 层为 `funcB` 创建位置；第 3 层为 throw 所在匿名函数创建位置；每层含 `functionName`/`fileName`/`lineNumber`/`columnNumber` |
| **验证方法** | 从 faultlog 提取 `AsyncStack` 段逐层验证 |

#### TC-AS-03: 链深度截断

| 项 | 内容 |
|----|------|
| **前置条件** | debug 模式运行 |
| **操作步骤** | 1. 构造 >8 层 Promise 链 `p1.then().then()...then(p9)`（9 层）；2. 在第 9 层 throw |
| **预期结果** | `AsyncStack` 截断在 `MAX_ASYNC_TASK_STACK_DEPTH=8`；不崩 |
| **生成对象验证** | jscrash `AsyncStack` 帧数 <= 8；不栈溢出 |
| **验证方法** | 统计 `AsyncStack` 帧数 |

---

## 6. 混合栈回溯测试设计

### 6.1 测试点清单

| 编号 | 测试点 | 测试类型 | 优先级 |
|------|--------|----------|--------|
| MX-01 | JS→NAPI→C++ 混合栈 cppcrash | 功能 | P0 |
| MX-02 | JS→ETS（静态模式）混合栈 | 功能 | P0 |
| MX-03 | AOT 帧栈回溯 | 功能 | P0 |
| MX-04 | JIT 帧栈回溯 | 功能 | P1 |
| MX-05 | Builtin/Stub 帧栈回溯 | 功能 | P1 |
| MX-06 | 混合栈帧类型分类正确性 | 功能 | P0 |
| MX-07 | AOT 文件并发卸载 → 栈回退 | 稳定性 | P1 |
| MX-08 | JIT 已卸载 → unresolved 标注 | 边界 | P1 |
| MX-09 | 混合栈 SourceMap 翻译 | 功能 | P1 |
| MX-10 | 无界递归防护 | 稳定性 | P1 |

#### TC-MX-01: JS→NAPI→C++ 混合栈 cppcrash

| 项 | 内容 |
|----|------|
| **前置条件** | 应用含 NAPI 模块 |
| **操作步骤** | 1. JS `callNative()` → NAPI 桥 → C++ `crashFunc()`（SIGSEGV） |
| **预期结果** | cppcrash faultlog 含完整混合栈 |
| **生成对象验证** | **重点检查混合栈**：`NativeStack`（C++ 帧）→ NAPI 桥接帧 → `JsStack`（JS 帧）；`NativeStack` 栈顶为 `crashFunc`（含 `library!function+offset`）；NAPI 帧标注正确；`JsStack` 栈顶为 `callNative`（含源码行列号）；两栈衔接无断裂 |
| **验证方法** | 从 faultlog 提取 `NativeStack` + `JsStack`；验证 NAPI→JS 边界衔接 |

---

## 7. Crash 分类与逃生测试设计

### 7.1 测试点清单

| 编号 | 测试点 | 测试类型 | 优先级 |
|------|--------|----------|--------|
| ES-01 | AOT crash 分类 → AOT_CRASH | 功能 | P0 |
| ES-02 | JIT crash 分类 → JIT crash | 功能 | P0 |
| ES-03 | Native crash 分类 → OTHERS | 功能 | P0 |
| ES-04 | JS crash 分类 → JS | 功能 | P0 |
| ES-05 | AOT crash 1 次逃生（escape 文件） | 功能 | P0 |
| ES-06 | OTHERS crash 3 次逃生 | 功能 | P0 |
| ES-07 | JS crash 3 次逃生 | 功能 | P1 |
| ES-08 | JIT crash 1 次逃生 | 功能 | P1 |
| ES-09 | JIT crash 误分类为 OTHERS（需 3 次而非 1 次） | 边界 | P1 |
| ES-10 | escape 文件一次性消费 | 功能 | P0 |
| ES-11 | crash 逃生后不 boot loop | 稳定性 | P0 |
| ES-12 | 逃生降级后第 2 次 crash 不依赖二次逃生 | 稳定性 | P1 |
| ES-13 | escape 文件不存在 → 正常启动 AOT | 功能 | P1 |
| ES-14 | AOT escape disable 开关验证 | 功能 | P2 |

#### TC-ES-05: AOT crash 1 次即逃生

| 项 | 内容 |
|----|------|
| **前置条件** | AOT 模式运行 |
| **操作步骤** | 1. 触发 1 次 AOT crash；2. 检查 escape 文件；3. 重启应用 |
| **预期结果** | 1 次 AOT crash 即达阈值 `AOT_CRASH_COUNT=1`；escape 文件生成；重启回退解释器 |
| **生成对象验证** | faultlog `CrashType: AOT_CRASH`；`CrashCount: 1`；escape 文件存在；重启后 AOT 未启用 |
| **验证方法** | 检查 escape 文件存在；重启后 hilog 无 AOT 加载日志 |

#### TC-ES-06: OTHERS crash 3 次逃生

| 项 | 内容 |
|----|------|
| **前置条件** | 应用可重启 |
| **操作步骤** | 1. 连续 3 次触发 native crash（SIGSEGV，非 AOT/JIT 帧）；2. 每次重启应用；3. 第 3 次后检查 escape 文件 |
| **预期结果** | 前 2 次 crash 计数 1/2（未达阈值 `OTHERS_CRASH_COUNT=3`）；第 3 次达阈值 → escape 文件生成；下次启动回退解释器 |
| **生成对象验证** | 前 2 次 faultlog `CrashCount: 1`、`CrashCount: 2`；第 3 次 faultlog `CrashCount: 3`；第 3 次后 escape 文件存在 |
| **验证方法** | 逐次检查 faultlog `CrashCount` 递增；第 3 次后检查 escape 文件 |

---

## 8. Faultlog 完整性验证矩阵

> **核心验证表**：所有 crash/freeze 场景生成的 faultlog 必须通过以下完整性检查。

### 8.1 jscrash faultlog 检查项

| 检查项 | 检查内容 | 通过标准 |
|--------|----------|----------|
| 文件存在 | `/data/log/faultlog/temp/jscrash-{pid}-*` | 文件存在 |
| 文件非空 | `size > 0` | true |
| Reason 字段 | `Reason: {ErrorName}: {errorMessage}` | 格式正确 |
| Error 对象 name | faultlog 含 Error.name | 与源码一致 |
| Error 对象 message | faultlog 含 Error.message | 与源码一致 |
| Stacktrace 段存在 | `Stacktrace:` | 存在 |
| Stacktrace 帧数 > 0 | 至少 1 帧 | true |
| 栈帧格式 | `at {func} ({file}:{line}:{col})` | 格式正确 |
| 栈顶帧函数名 | 栈顶函数名 | 与源码 throw 所在函数一致 |
| SourceMap 翻译 | `lineNumber`/`columnNumber` | 映射回源码位置（非 abc 位置） |
| file_name 为源码文件 | `.ts`/`.ets` 后缀 | 非 abc 文件名 |
| AsyncStack 段（如有） | `AsyncStack:` | 存在且含 Promise 链 |
| CrashType 分类 | `CrashType: JS` | 正确 |
| CrashCount | crash 计数 | 正确递增 |
| PID/TID | faultlog 含 PID 和 TID | 正确 |

### 8.2 cppcrash faultlog 检查项

| 检查项 | 检查内容 | 通过标准 |
|--------|----------|----------|
| 文件存在 | `/data/log/faultlog/temp/cppcrash-{pid}-*` | 文件存在 |
| 文件非空 | `size > 0` | true |
| Reason 字段 | `Reason: SIGSEGV`/`SIGABRT`/... | 信号名正确 |
| Registers 段 | 含 `fp`/`sp`/`pc` 等 | 值非全零 |
| NativeStack 段 | `NativeStack:` | 存在 |
| NativeStack 帧数 > 0 | 至少 1 帧 | true |
| NativeStack 帧格式 | `#00 {pc} {lib}!{func}+{offset}` | 格式正确 |
| JsStack 段（如有） | `JsStack:` | 存在 |
| CrashType 分类 | `AOT_CRASH`/`OTHERS`/`JS` | 正确 |
| JIT code dump（如有） | `jitCode-{pid}`/`jitCode-elf` | 文件存在 |
| Cmdline | 进程命令行 | 正确 |
| PID/TID | faultlog 含 PID 和 TID | 正确 |

### 8.3 appfreeze faultlog 检查项

| 检查项 | 检查内容 | 通过标准 |
|--------|----------|----------|
| 文件存在 | `/data/log/faultlog/temp/appfreeze-{pid}-*` | 文件存在 |
| 文件非空 | `size > 0` | true |
| Reason 字段 | `THREAD_BLOCK_3S`/`THREAD_BLOCK_6S`/`LIFECYCLE_TIMEOUT`/... | AppFreezeType 正确 |
| MainStackDump 段 | 主线程栈 dump | 存在且非空 |
| MainStack 帧数 > 0 | 至少 1 帧 | true |
| MainHandler dump | EventHandler 队列 | 存在 |
| HeapInfo 段 | 堆使用量 | 存在（totalSize/objectSize/sharedSize） |
| GCInfo 段 | GC 统计 | 存在 |
| IOInfo 段 | IO 统计 | 存在 |
| ProcStatm 段 | 进程内存 | 存在 |
| ProcessLifeTime | 进程运行时长 | 存在 |
| isBlockInGc 标志 | 是否 GC 阻塞 | 正确（GC 阻塞时 true） |
| PID/TID | faultlog 含 PID 和 TID | 正确 |
| Timestamp | 时间戳 | 正确 |

---

## 9. 跨模块交互测试

### 9.1 测试点清单

| 编号 | 测试点 | 交互模块 | 优先级 |
|------|--------|----------|--------|
| XI-01 | crash + CPU 性能采样（SIGPROF 中断 crash handler） | Crash ↔ CPU 性能采样 | P0 |
| XI-02 | crash + 堆快照分析（HeapProfiler）（crash 中 fork heap dump） | Crash ↔ 堆快照分析（HeapProfiler） | P0 |
| XI-03 | crash + Debugger（调试中发生 crash） | Crash ↔ Debugger | P1 |
| XI-04 | crash + GC（SuspendAll 卡死 → FATAL abort） | Crash ↔ GC | P1 |
| XI-05 | crash + taihe（crash 栈含 NAPI/taihe 投影帧） | Crash ↔ taihe | P1 |
| XI-06 | crash + SourceMap（release 无符号 → `??`） | Crash ↔ SourceMap | P2 |
| XI-07 | appfreeze + GC（GC 阻塞导致 freeze） | AppFreeze ↔ GC | P1 |
| XI-08 | jscrash + 异步栈（Promise 链 crash） | JSCrash ↔ AsyncStack | P0 |

#### TC-XI-02: crash + 堆快照分析（HeapProfiler）（crash 中 fork heap dump）

| 项 | 内容 |
|----|------|
| **前置条件** | 应用运行中；CPU 性能采样 或 Heap 性能分析器 可能在运行 |
| **操作步骤** | 1. 触发 native crash（SIGSEGV）；2. crash handler 内触发 heap dump（`DumpHeapSnapshotForOOM` 路径） |
| **预期结果** | crash 中 fork heap dump 不死锁；子进程不因继承 mutex 死锁；`pthread_atfork` 生效；不双重 fork |
| **生成对象验证** | faultlog 正常生成（cppcrash）；如 heap dump 触发，FaultLogger 目录含 heap dump 文件；子进程不卡死（WaitProcess 不超时） |
| **验证方法** | 检查 faultlog 生成正常；无子进程卡死日志；无双重 fork 日志 |

#### TC-XI-03: crash + Debugger（调试中发生 crash）

| 项 | 内容 |
|----|------|
| **前置条件** | CDP 客户端已连接；调试器已 enable |
| **操作步骤** | 1. 调试器 enable + 设断点；2. 在断点处或运行中触发 native crash |
| **预期结果** | crash 栈含 Inspector/Debugger 帧时正确分类为 native crash（不误判为 JS crash）；断点 pending 状态不残留 |
| **生成对象验证** | faultlog `CrashType` 不因含 Inspector/Debugger 帧而误判为 JS crash（应为 OTHERS）；NativeStack 中 Inspector/Debugger 帧有 `??` 或符号名 |
| **验证方法** | 检查 faultlog `CrashType`；验证 Inspector/Debugger 帧分类正确 |

---

## 10. 稳定性测试

### 10.1 测试点清单

| 编号 | 测试点 | 关注指标 | 优先级 |
|------|--------|----------|--------|
| ST-01 | crash 风暴降级（AOT/JIT/native/JS 各多次） | 逃生降级不 boot loop | P0 |
| ST-02 | 信号链重入（同信号高频/嵌套） | 不二次进入；槽不溢出 | P0 |
| ST-03 | crash 中 fork（heap dump） | 子进程不因 mutex 死锁 | P1 |
| ST-04 | SuspendAll 卡死 → FATAL abort | 不致系统挂起 | P1 |
| ST-05 | 多 Worker crash | 各独立不传播 | P1 |
| ST-06 | Promise 链长跑（>4h then/async） | promiseMap_ 不无界增长 | P1 |
| ST-07 | Promise 风暴（高频创建/完成） | asyncStackTrace_ 不膨胀 | P1 |
| ST-08 | NTP 时钟回绕 + crash | 不误判多线程/不误发信号42 | P2 |
| ST-09 | escape 文件反复创建/消费 | 一次性消费正确 | P1 |
| ST-10 | crash 逃生后反复重启 | 不 boot loop；escape 一次性 | P0 |
| ST-11 | 多 Worker 异步链 | 各线程独立；链不跨 VM | P1 |
| ST-12 | GC 期异步栈构建 | weak_ptr 父失效正确处理 | P1 |

---

## 11. 静态模式（ArkTS-Sta）专项测试

### 11.1 测试点清单

| 编号 | 测试点 | 测试类型 | 优先级 |
|------|--------|----------|--------|
| STA-01 | 静态模式 JSCrash 回栈 | 功能 | P1 |
| STA-02 | 静态模式 native crash 回栈 | 功能 | P1 |
| STA-03 | 静态模式 appfreeze 回栈 | 功能 | P1 |
| STA-04 | 静态模式混合栈（ETS↔Native） | 功能 | P1 |
| STA-05 | 静态模式 SourceMap 翻译 | 功能 | P1 |
| STA-06 | 静态模式 async/await 回栈 | 功能 | P1 |
| STA-07 | 静态模式 ETS 未捕获异常回调 | 功能 | P1 |
| STA-08 | 静态模式 AOT escape | 功能 | P2 |

---

## 12. 测试环境与工具

### 12.1 构建开关矩阵

| 测试类别 | 构建开关 | 用途 |
|----------|----------|------|
| 功能测试 | release build | 常规 faultlog 验证 |
| 无符号验证 | release build（无符号） | `??` 标注验证 |
| 符号完整 | debug build | 栈帧符号化验证 |
| UAF 检测 | ASan | crash 中 UAF 检测 |
| Data Race | TSan | 信号 handler 并发检测 |
| UB 检测 | UBSan | 信号处理 UB 检测 |
| 混合栈 | `ark_js_hybrid=true` | JS↔ETS 混合栈验证 |

### 12.2 工具依赖

| 工具 | 用途 |
|------|------|
| `faultloggerd` | faultlog 落盘服务 |
| `hilog` / `hiview` | faultlog 解析与读取 |
| `llvm-symbolizer` / `addr2line` | native 栈符号化 |
| `rawheap_translator` | heap dump 翻译 |
| `cat /proc/{pid}/status` | 进程状态监控 |
| `cat /data/log/faultlog/temp/*` | faultlog 读取 |
| `ls /data/storage/ark-profile/` | escape 文件检查 |
| `hidumper` | 系统信息 dump |
| CDP 客户端 | 调试中 crash 场景 |
| Hypium/XTS | ArkTS 测试框架 |

### 12.3 路径与权限

| 路径 | 用途 | 权限 |
|------|------|------|
| `/data/log/faultlog/temp/` | faultlog 落盘（jscrash/cppcrash/appfreeze） | 系统权限 |
| `/data/log/faultlog/` | faultlog 归档 | 系统权限 |
| `/data/storage/ark-profile/aot_escape.txt` | AOT escape 文件 | 应用沙箱 |
| 沙箱 `/files/escape_*` | 应用逃生文件 | 应用沙箱 |
| `/data/log/faultlog/jitCode-{pid}` | JIT 代码段 dump | 系统权限 |
| `/data/log/faultlog/jitCode-elf` | JIT ELF dump | 系统权限 |

---

## 13. 测试通过标准

| 维度 | 通过标准 |
|------|---------|
| 进程状态 | crash 后进程终止；不二次崩溃；不 boot loop |
| faultlog 存在 | jscrash/cppcrash/appfreeze 文件存在且非空 |
| 栈完整性 | faultlog 含完整调用栈；帧数 > 0；栈顶帧正确 |
| SourceMap 翻译 | lineNumber/columnNumber 映射回源码位置 |
| 异步栈串联 | AsyncStack 段含 Promise 链创建位置 |
| 分类正确性 | CrashType 正确（JS/AOT_CRASH/OTHERS） |
| 逃生机制 | escape 文件正确生成/消费；降级后回退解释器 |
| 信号安全 | 重入保护生效；不二次进入 handler |
| appfreeze 完整 | faultlog 含 MainStack/MainHandler/HeapInfo/GCInfo/IOInfo |
| 静态检测 | ASan 无 UAF；TSan 无 data race |

---

## 附录 A: faultlog 栈帧解析验证模板

```python
# 解析 jscrash faultlog 验证栈帧
import re

def parse_jscrash(filepath):
    with open(filepath, 'r') as f:
        content = f.read()

    # 提取 Reason
    reason_match = re.search(r'Reason:\s*(.+)', content)
    reason = reason_match.group(1).strip() if reason_match else ''

    # 提取 Stacktrace (来自 Error.stack)
    js_stack_match = re.search(r'Stacktrace:\n((?:\s+at .+\n)*)', content)
    js_stack = js_stack_match.group(1).strip() if js_stack_match else ''

    # 解析栈帧: "at {func} ({file}:{line}:{col})"
    frame_pattern = re.compile(
        r'at\s+(.+?)\s+\((.+?):(\d+):(\d+)\)'
    )
    frames = []
    for match in frame_pattern.finditer(js_stack):
        frames.append({
            'function': match.group(1),
            'file': match.group(2),
            'line': int(match.group(3)),
            'column': int(match.group(4)),
        })

    # 提取 AsyncStack
    async_match = re.search(r'AsyncStack:\n((?:\s+at .+\n)*)', content)
    async_stack = async_match.group(1).strip() if async_match else ''

    # 提取 CrashType
    crash_type_match = re.search(r'CrashType:\s*(\w+)', content)
    crash_type = crash_type_match.group(1) if crash_type_match else ''

    return {
        'reason': reason,
        'js_stack_frames': frames,
        'async_stack': async_stack,
        'crash_type': crash_type,
        'frame_count': len(frames),
    }

def parse_cppcrash(filepath):
    with open(filepath, 'r') as f:
        content = f.read()

    # 提取 Reason (signal)
    reason_match = re.search(r'Reason:\s*(\w+)', content)
    reason = reason_match.group(1) if reason_match else ''

    # 提取 NativeStack: "#00 {pc} {lib}!{func}+{offset}"
    native_match = re.search(r'NativeStack:\n((?:#\d+\s+.+\n)*)', content)
    native_frames = []
    if native_match:
        frame_pattern = re.compile(
            r'#(\d+)\s+([0-9a-f]+)\s+(.*?)!([^\+]+)\+(\d+)'
        )
        for match in frame_pattern.finditer(native_match.group(1)):
            native_frames.append({
                'frame_num': int(match.group(1)),
                'pc': match.group(2),
                'library': match.group(3),
                'function': match.group(4),
                'offset': int(match.group(5)),
            })

    # 提取 JsStack
    js_stack_match = re.search(r'JsStack:\n((?:\s+at .+\n)*)', content)
    js_frames = []
    if js_stack_match:
        frame_pattern = re.compile(r'at\s+(.+?)\s+\((.+?):(\d+):(\d+)\)')
        for match in frame_pattern.finditer(js_stack_match.group(1)):
            js_frames.append({
                'function': match.group(1),
                'file': match.group(2),
                'line': int(match.group(3)),
                'column': int(match.group(4)),
            })

    return {
        'reason': reason,
        'native_frames': native_frames,
        'js_frames': js_frames,
    }

# 验证示例
result = parse_jscrash('/data/log/faultlog/temp/jscrash-12345-0-1234567890')
assert result['frame_count'] > 0, 'Stacktrace frames empty'
assert result['reason'].startswith('Error'), f'Unexpected reason: {result["reason"]}'
assert result['crash_type'] == 'JS', f'Unexpected crash type: {result["crash_type"]}'
```

## 附录 B: 测试用例编号索引

| 编号前缀 | 功能域 | 用例数 |
|----------|--------|--------|
| TC-JS-* | JSCrash 异常回栈 | 20 |
| TC-NJ-* | Native 方法调用产生 JSCrash 回栈完整性 | 20 |
| TC-CP-* | CPPCrash 异常回栈 | 23 |
| TC-AF-* | AppFreeze 异常回栈 | 16 |
| TC-AS-* | 异步栈追踪 | 12 |
| TC-MX-* | 混合栈回溯 | 10 |
| TC-ES-* | Crash 分类与逃生 | 14 |
| TC-XI-* | 跨模块交互 | 8 |
| TC-ST-* | 稳定性 | 12 |
| TC-STA-* | 静态模式 | 8 |
| **合计** | | **143** |
