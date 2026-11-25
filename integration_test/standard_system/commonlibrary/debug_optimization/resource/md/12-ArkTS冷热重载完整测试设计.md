# ArkTS 冷热重载 — 完整测试设计

> 基于 `09-冷热重载知识库.md` + 源码分析（`arkcompiler_ets_frontend/patchFix`、`arkcompiler_ets_runtime/patch`）+ 官网规格（https://developer.huawei.com/consumer/cn/doc/OpenHarmony-guides/ide-hot-reload）
> 已有 autotest 用例：`testcases/toolchain/hotreload/`（7 个测试对，覆盖 Pages/Class/MultiModule/HarHsp/Enhanced/ColdPatchHugeFile）
> **配套执行手册**：`12b-冷热重载CDP命令序列.md`（为本文代表性测试点补充精确执行序列 + Python 自动化代码）

---

## 0. 文档定位与范围

本文档是 ArkTS 冷热重载的**完整测试设计**（"测什么"），覆盖编译侧 PatchFix + 运行时 QuickFixManager/PatchLoader + DevEco Studio IDE 全链路。

### 0.1 冷热重载架构概览

```
DevEco Studio 修改 .ets 源码 → 点击热重载按钮
  │
  ├─ ets2panda 增量编译（PatchFix）                           ← 编译侧（A-G 维度）
  │    ├─ Dump 模式：首次编译生成 SymbolTable（函数哈希 + 模块信息哈希）
  │    ├─ ColdReload 模式：校验函数签名/导入导出/类继承是否变更
  │    └─ HotReload 模式：跳过全部编译期校验，仅做函数名匹配
  │         │
  │         └─ 输出 patch.abc → 打包 .hqf
  │
  ├─ 运行时加载 patch.abc（QuickFixManager + PatchLoader）     ← 运行时侧（H-L 维度）
  │    ├─ HotReload：LoadPatch → FindAndReplaceSameMethod → ReplaceMethod
  │    │              → ExecuteFuncOrPatchMain → UpdateJSFunction
  │    └─ ColdReload：LoadPatchIfNeeded → CheckAndGetPatch → CreateMainFuncWithPatch
  │
  └─ DevEco Studio IDE 功能                                    ← IDE 侧（M 维度）
       ├─ 热重载按钮（无需重启）
       ├─ 冷重载（重启但保留路由）
       ├─ 自动热重载（保存触发）
       ├─ 状态指示（同步中/成功/失败）
       └─ 日志面板
```

### 0.2 源码索引

#### 编译侧（arkcompiler_ets_frontend）

| 源码文件 | 职责 | 行数 |
|---------|------|------|
| `ets2panda/util/patchFix.h` | PatchFix 类定义：5 种模式枚举、Process* 入口 | 149 |
| `ets2panda/util/patchFix.cpp` | 编译侧补丁校验：函数哈希、模块哈希、类结构变更、签名变更检测 | 450 |
| `ets2panda/util/symbolTable.h` | 符号表：OriginFunctionInfo、读写/解析 | 83 |
| `ets2panda/util/symbolTable.cpp` | 符号表文件读写 | 169 |
| `es2panda/aot/options.cpp` | CLI 参数：--hot-reload/--cold-reload/--dump-symbol-table | — |

#### 运行时侧（arkcompiler_ets_runtime）

| 源码文件 | 职责 | 行数 |
|---------|------|------|
| `ecmascript/patch/quick_fix_manager.h` | QuickFixManager 类：StageOfHotReload/StageOfColdReload、模块重定向 | 112 |
| `ecmascript/patch/quick_fix_manager.cpp` | 补丁管理：加载/卸载/检查/异常归因 | 331 |
| `ecmascript/patch/patch_loader.h` | PatchLoader 类：PatchInfo、BaseMethodIndex、PatchMethodIndex | 162 |
| `ecmascript/patch/patch_loader.cpp` | 核心加载逻辑：方法替换、堆遍历、模块执行、卸载恢复 | 604 |
| `ecmascript/patch/quick_fix_helper.cpp` | 冷重载入口：CreateMainFuncWithPatch | 32 |
| `ecmascript/debugger/hot_reload_manager.cpp` | HotReloadManager：NotifyPatchLoaded/Unloaded、调试信息提取 | 86 |
| `ecmascript/debugger/dropframe_manager.h` | DropframeManager：方法进出追踪、LexVar 合并 | 77 |

#### 已有 autotest 用例（arkcompiler_toolchain）

| 测试文件 | 场景 | 覆盖维度 |
|---------|------|---------|
| `hotreload/TestHotReloadPages01.py` | 页面样式热重载（@Extend backgroundColor 变更） | D |
| `hotreload/TestHotReloadPages02.py | 已访问页面再热重载 + 状态持久 | D, F |
| `hotreload/TestHotReloadClass01.py` | 类方法热重载（IMM8/IMM16） | C |
| `hotreload/TestHotReloadMultiModule.py` | HAP+HSP 多模块热重载 + 冷重载 | E, F |
| `hotreload/TestHotReloadHarHsp01.py` | HAR+HSP 跨模块热重载 | E |
| `hotreload/TestHotReloadEnhanced.py` | 动态import/lazy import/NAPI 模块热重载+冷重载 | E, F |
| `hotreload/TestColdPatchHugeFile.py` | 大文件冷重载启动稳定性 | K |

---

## 1. 测试维度总览

| 维度 | 测试点数 | 优先级 | 说明 | 已有用例 | CDP 序列 |
|------|---------|--------|------|---------|---------|
| A. 热重载-基本功能 | 14 | P0 | 函数体/新增删除/表达式/局部变量修改 | — | [12b §A](12b-冷热重载CDP命令序列.md#a-热重载-基本功能) |
| B. 冷重载-基本功能 | 10 | P0 | 重启生效/路由保留/全局变量重置 | MultiModule, Enhanced | [12b §B](12b-冷热重载CDP命令序列.md#b-冷重载-基本功能) |
| C. 热重载-类修改 | 12 | P0 | 类方法/字段/构造器/继承修改 | Class01 | [12b §C](12b-冷热重载CDP命令序列.md#c-热重载-类修改) |
| D. 热重载-页面UI | 14 | P0 | @State/@Builder/@Extend/样式/路由 | Pages01, Pages02 | [12b §D](12b-冷热重载CDP命令序列.md#d-热重载-页面ui) |
| E. 热重载-模块 | 12 | P1 | HAR/HSP/动态import/lazy import/NAPI | HarHsp, Enhanced, MultiModule | [12b §E](12b-冷热重载CDP命令序列.md#e-热重载-模块) |
| F. 冷重载-状态保留 | 8 | P1 | 页面路由/全局变量/Worker 状态 | MultiModule, Enhanced | [12b §F](12b-冷热重载CDP命令序列.md#f-冷重载-状态保留) |
| G. 编译侧校验 | 16 | P0 | HotReload跳过/ColdReload校验/符号表/错误码 | — | [12b §G](12b-冷热重载CDP命令序列.md#g-编译侧校验) |
| H. 运行时补丁加载 | 16 | P0 | LoadPatch/UnloadPatch/LoadPatchIfNeeded/CheckAndGetPatch | — | [12b §H](12b-冷热重载CDP命令序列.md#h-运行时补丁加载) |
| I. 方法替换 | 14 | P0 | ReplaceMethod/FindSameMethod/UpdateJSFunction/堆遍历 | — | [12b §I](12b-冷热重载CDP命令序列.md#i-方法替换) |
| J. 错误处理 | 12 | P0 | 重复加载/未加载/非ESModule/文件未找到/异常归因 | — | [12b §J](12b-冷热重载CDP命令序列.md#j-错误处理) |
| K. 稳定性 | 16 | P2 | 长时循环/GC并发/方法在栈/多Worker/AOT降级 | ColdPatchHugeFile | [12b §K](12b-冷热重载CDP命令序列.md#k-稳定性) |
| L. 跨模块交互 | 14 | P1 | 调试器/CPU 性能采样/堆快照分析（HeapProfiler）/Crash/AOT/IC | — | [12b §L](12b-冷热重载CDP命令序列.md#l-跨模块交互) |
| M. DevEco Studio IDE | 8 | P1 | 热重载按钮/状态指示/日志/自动热重载 | — | — |
| N. 官网规格验证 | 16 | P0 | 官网"支持的修改类型"全矩阵 + "不支持的修改类型"全矩阵 | — | [12b §N](12b-冷热重载CDP命令序列.md#n-官网规格验证) |
| **合计** | **182** | | | | |

---

## 2. 详细测试点

### A. 热重载-基本功能（14 点）

> 源码：`patch_loader.cpp:24-70`（LoadPatchInternal）、`patch_loader.cpp:228-244`（ReplaceMethod）

#### A-1. 函数体修改（6 点）

| # | 测试点 | 修改内容 | 触发方式 | 预期 | 源码路径 |
|---|--------|---------|---------|------|---------|
| A01 | 基本函数体修改 | `return 1` → `return 2` | hot_reload(hqf) | 下次调用返回 2；无崩溃；PID 不变 | `patch_loader.cpp:228` ReplaceMethod |
| A02 | 函数逻辑修改 | `if(x>0) return x` → `return x*2` | hot_reload | 下次调用返回新逻辑结果 | 同上 |
| A03 | 局部变量修改 | 新增 `let temp = x + 1` | hot_reload | 新变量不影响替换；调用正常 | — |
| A04 | 表达式修改 | `a + b` → `a * b` | hot_reload | 下次调用返回乘积 | 同上 |
| A05 | 控制流修改 | `if` → `switch` | hot_reload | 控制流变更后正确执行 | — |
| A06 | 连续两次热重载同一函数 | 修改1 → hot_reload → 修改2 → hot_reload | 两次 hot_reload | 第二次需先卸载再加载；最终与修改2一致 | `quick_fix_manager.cpp:84` PATCH_HAS_LOADED 检查 |

#### A-2. 新增/删除函数（4 点）

| # | 测试点 | 修改内容 | 预期 | 源码路径 |
|---|--------|---------|------|---------|
| A07 | 新增独立函数 | 新增 `function newFunc()` | 新函数可调用；旧函数不受影响 | `patchFix.cpp:270` HandleFunction |
| A08 | 删除已有函数 | 删除 `function oldFunc()` | 删除的函数不再可调；其他函数不受影响 | 同上 |
| A09 | 新增函数后调用 | 新增 → hot_reload → 调用新函数 | 返回正确值；不崩溃 | — |
| A10 | 删除函数后调用 | 删除 → hot_reload → 调用已删函数 | 报 ReferenceError 或安全降级 | — |

#### A-3. 全局变量/模块级变量（4 点）

| # | 测试点 | 修改内容 | 预期 | 源码路径 |
|---|--------|---------|------|---------|
| A11 | 全局变量初始值修改 | `let count = 0` → `let count = 100` | 热重载后 ExecuteFuncOrPatchMain 重新执行顶层语句 → 新初始值 | `patch_loader.cpp:72` |
| A12 | 全局变量当前值保留 | 修改初始值 → 运行中 count=50 → hot_reload | 当前值是否保留？（ExecuteFuncOrPatchMain 重新赋值 → 重置为新初始值） | `patch_loader.cpp:86-108` |
| A13 | 新增全局变量 | 新增 `let newVar = 42` | 新变量可见；不影响已有变量 | — |
| A14 | 模块顶层语句修改 | 顶层 `console.log("v1")` → `console.log("v2")` | ExecuteFuncOrPatchMain 重新执行 → 输出 v2 | `patch_loader.cpp:86-108` |

---

### B. 冷重载-基本功能（10 点）

> 源码：`quick_fix_manager.cpp:36-82`（LoadPatchIfNeeded）、`quick_fix_helper.cpp:1-32`（CreateMainFuncWithPatch）

#### B-1. 冷重载基本流程（6 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| B01 | 冷重载基本流程 | 修改 → stop_app → start_app | 新代码生效；应用正常启动 | `quick_fix_helper.cpp:5` |
| B02 | 冷重载路由保留 | 在 Page2 → 修改 → stop → start | 启动后仍在 Page2（路由状态保留） | — |
| B03 | 冷重载全局变量重置 | 修改初始值 → stop → start | 全局变量重置为新初始值 | `quick_fix_manager.cpp:245` |
| B04 | 冷重载 vs 热重载差异 | 同一修改分别热重载和冷重载 | 热重载不重置全局变量；冷重载重置 | — |
| B05 | 冷重载方法懒加载 | 冷重载模式下第一次调用方法 | CheckAndGetPatch 返回 patch 方法 | `quick_fix_manager.cpp:208` |
| B06 | 冷重载 StageOfColdReload | start_app → 检查状态 | `StageOfColdReload == IS_COLD_RELOAD` | `quick_fix_manager.cpp:36` |

#### B-2. 冷重载边界（4 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| B07 | 无回调冷重载 | 不注册 callBack_ → 加载补丁 → 冷重载调用方法 | CheckAndGetPatch 返回 Hole → 走 base 方法 | `quick_fix_manager.cpp:228` |
| B08 | 冷重载后热重载 | 冷重载生效 → 再修改 → 热重载 | 热重载在冷重载基础上叠加；不崩溃 | — |
| B09 | 冷重载 checkedFiles_ 缓存 | 先访问文件（无补丁）→ 补丁可用 → 再次访问 | 当前实现：第二次跳过（checkedFiles_ 未清空）；需确认预期 | `quick_fix_manager.cpp:50-54` |
| B10 | 冷重载 FATAL 路径 | patch ABC 损坏 → moduleRecord 为 Hole | 当前触发 UNREACHABLE() 崩溃；应改为 graceful 降级 | `quick_fix_manager.cpp:245-251` |

---

### C. 热重载-类修改（12 点）

> 源码：`patchFix.cpp:185-238`（ProcessClassInfo/ClassStructureChanged）、`patch_loader.cpp:405-447`（FindAndReplaceClassLiteral）

#### C-1. 类方法修改（6 点）

| # | 测试点 | 修改内容 | 预期 | 源码路径 |
|---|--------|---------|------|---------|
| C01 | 实例方法修改 | `class.foo() { return 1 }` → `return 2` | 下次调用返回 2 | `patch_loader.cpp:405` FindAndReplaceClassLiteral |
| C02 | 静态方法修改 | `static bar() { return 1 }` → `return 2` | 下次调用返回 2 | 同上 |
| C03 | 构造器修改 | `constructor() { this.x = 1 }` → `this.x = 2` | 新实例 x=2；已有实例不变 | — |
| C04 | getter/setter 修改 | `get val() { return this._v }` → `return this._v * 2` | 下次访问返回新值 | — |
| C05 | @Builder 方法修改 | `@Builder buildContent() { Text("v1") }` → `Text("v2")` | UI 更新为 v2 | — |
| C06 | IMM8 vs IMM16 字节码 | 类方法用 DEFINECLASSWITHBUFFER_IMM8 vs IMM16 | 两种字节码格式均正确替换 | `patch_loader.cpp:521` CollectClassInfo |

#### C-2. 类结构变更（6 点）

| # | 测试点 | 修改内容 | 预期 | 源码路径 |
|---|--------|---------|------|---------|
| C07 | 新增字段 | `class A { x = 1 }` → 新增 `y = 2` | HotReload：有限支持；新实例有 y | — |
| C08 | 删除字段 | 删除 `y = 2` | HotReload：有限支持；已有实例 y 仍存在 | — |
| C09 | 修改类继承关系 | `class A extends B` → `class A extends C` | HotReload 编译侧检测 ClassStructureChanged → 报错 | `patchFix.cpp:185` |
| C10 | 修改接口实现 | `class A implements IB` → `implements IC` | HotReload 编译侧检测 → 报错 | 同上 |
| C11 | 新增类 | 新增 `class NewClass {}` | HotReload：允许新增类 | `patchFix.cpp:212` |
| C12 | 删除类 | 删除 `class OldClass {}` | HotReload：允许删除类 | 同上 |

---

### D. 热重载-页面UI（14 点）

> 已有用例：TestHotReloadPages01（@Extend backgroundColor）、TestHotReloadPages02（已访问页面再重载）
> 源码：ArkUI 框架 + `patch_loader.cpp:72`（ExecuteFuncOrPatchMain 重新实例化模块）

#### D-1. 装饰器修改（8 点）

| # | 测试点 | 修改内容 | 预期 | 已有用例 |
|---|--------|---------|------|---------|
| D01 | @State 修改 | `@State count = 0` → `@State count = 100` | 状态值更新；UI 刷新 | — |
| D02 | @Builder 修改 | `@Builder content() { Text("v1") }` → `Text("v2")` | UI 更新为 v2 | — |
| D03 | @Extend 修改 | `@Extend(Text) extendStyle` 修改属性 | 样式更新 | Pages01 |
| D04 | @Prop 修改 | `@Prop value = "a"` → `"b"` | Prop 值更新 | — |
| D05 | @Link 修改 | `@Link` 绑定的值变化 | Link 同步更新 | — |
| D06 | @Watch 修改 | `@Watch` 回调函数修改 | 回调执行新逻辑 | — |
| D07 | @Provide/@Consume 修改 | `@Provide` 值修改 | Consume 端同步更新 | — |
| D08 | @Component 参数修改 | `@Component({decoration})` 参数变化 | HotReload：有限支持 | — |

#### D-2. 页面样式与路由（6 点）

| # | 测试点 | 修改内容 | 预期 | 已有用例 |
|---|--------|---------|------|---------|
| D09 | backgroundColor 修改 | `'#FFFF0000'` → `'#FF008000'` | 颜色更新 | Pages01 |
| D10 | Text 内容修改 | `'Click Me'` → `'Click Me v2'` | 文本更新 | Pages01 |
| D11 | 已访问页面热重载 | 访问 Page2 → 回到 Page1 → 热重载 Page2 → 再访问 Page2 | Page2 显示新内容；状态正确 | Pages02 |
| D12 | 页面路由保留 | 在 Page2 → 热重载 → 仍在 Page2 | 热重载不改变当前路由 | Pages02 |
| D13 | 未访问页面热重载 | 未访问 Page3 → 热重载 Page3 → 第一次访问 | Page3 显示新内容 | Pages01 |
| D14 | 页面结构修改 | 新增/删除 @Entry/@Component | HotReload：有限支持；结构性变更可能匹配失败 | — |

---

### E. 热重载-模块（12 点）

> 已有用例：TestHotReloadHarHsp（HAR+HSP）、TestHotReloadEnhanced（动态import/lazy import/NAPI）、TestHotReloadMultiModule（HAP+HSP 多模块）

#### E-1. 跨模块热重载（8 点）

| # | 测试点 | 修改内容 | 预期 | 已有用例 |
|---|--------|---------|------|---------|
| E01 | HAR 模块热重载 | 修改 HAR 内函数 → hot_reload | HAR 内函数替换成功 | HarHsp |
| E02 | HSP 模块热重载 | 修改 HSP 内函数 → hot_reload | HSP 内函数替换成功 | HarHsp, MultiModule |
| E03 | HAR+HSP 同时热重载 | 同时推送两个 .hqf → hot_reload | 两个模块都替换 | MultiModule |
| E04 | 动态 import 热重载 | `dynamic import()` 模块修改 → hot_reload | 动态加载的模块替换成功 | Enhanced |
| E05 | `import *` 热重载 | `import * as ns` 模块修改 → hot_reload | 命名空间导出更新 | Enhanced |
| E06 | lazy import 热重载 | lazy import 模块修改 → hot_reload | 懒加载模块替换成功 | Enhanced |
| E07 | NAPI 模块热重载 | NAPI 模块修改 → hot_reload | NAPI 函数的 Module 不更新（IsJSApiFunction 跳过） | Enhanced |
| E08 | 跨模块函数调用 | entry → HAR 函数 → 热重载 HAR → 再调用 | 返回新结果 | HarHsp |

#### E-2. import/export 变更（4 点）

| # | 测试点 | 修改内容 | 预期 | 源码路径 |
|---|--------|---------|------|---------|
| E09 | 新增 import | `import { newFunc } from './new'` | HotReload 编译侧不校验；运行时 FindSameMethod 可能匹配失败 | `patchFix.cpp:270` HandleFunction |
| E10 | 删除 import | 删除已有 import | HotReload 编译侧不校验；运行时方法可能引用未定义变量 | 同上 |
| E11 | 修改 export | `export function` → `function`（去 export） | HotReload 编译侧不校验；导入方可能拿不到 | — |
| E12 | 模块名变更 | `import from './old'` → `'./new'` | HotReload 不校验；运行时模块解析可能失败 | — |

---

### F. 冷重载-状态保留（8 点）

| # | 测试点 | 操作 | 预期 | 已有用例 |
|---|--------|------|------|---------|
| F01 | 页面路由保留 | 在 Page3 → 修改 → stop → start | 启动后仍在 Page3 | MultiModule, Enhanced |
| F02 | 全局变量重置 | 运行中 count=50 → 修改初始值 → stop → start | count 重置为新初始值 | — |
| F03 | Worker 状态 | Worker 运行中 → 冷重载 → Worker 重新启动 | Worker 按新代码启动 | — |
| F04 | Promise 队列 | 有 pending Promise → 冷重载 → start | Promise 队列清空（新进程） | — |
| F05 | @State 状态保留 | @State count=10 → 冷重载 | @State 重置为初始值（新进程） | — |
| F06 | 页面栈保留 | push 了 3 层页面 → 冷重载 | 路由栈保留（3 层）或重置（取决于实现） | — |
| F07 | 冷重载后热重载 | 冷重载生效 → 再修改 → 热重载 | 热重载在冷重载基础上叠加 | MultiModule |
| F08 | 冷重载 PID 变化 | stop → start | PID 改变（新进程） | Enhanced |

---

### G. 编译侧校验（16 点）

> 源码：`patchFix.cpp:68-78`（ProcessFunction）、`patchFix.cpp:270-298`（HandleFunction）、`patchFix.cpp:185-238`（ProcessClassInfo）、`patchFix.cpp:300-317`（DetectSignatureChanges）、`patchFix.cpp:381-448`（ValidateReloadOptions/InitPatchFix/FinalizePatchFix）

#### G-1. HotReload 跳过校验（6 点）

| # | 测试点 | 修改内容 | 预期 | 源码路径 |
|---|--------|---------|------|---------|
| G01 | HotReload 跳过函数哈希校验 | 函数体完全改写 | HandleFunction 中 `if (IsHotReload()) return` → 不报错 | `patchFix.cpp:290` |
| G02 | HotReload 跳过模块信息校验 | 修改 import/export | ProcessModule HotReload fall-through → 不报错 | `patchFix.cpp:74` |
| G03 | HotReload 跳过类继承校验 | 修改 extends | ProcessClassInfo 中 HotReload 校验 ClassStructureChanged → 修改继承会报错 | `patchFix.cpp:212` |
| G04 | HotReload 允许新增函数 | 新增独立函数 | HandleFunction 记录 newFunctionBaseNames → 不报错 | `patchFix.cpp:280` |
| G05 | HotReload 允许删除函数 | 删除函数 | 函数不在 matchedFunctions → 不报错 | `patchFix.cpp:285` |
| G06 | HotReload 签名变更检测 | `func(a,b)` → `func(a,b,c)` | DetectSignatureChanges 检测到基名匹配 → **报错** | `patchFix.cpp:300` |

#### G-2. ColdReload 校验（6 点）

| # | 测试点 | 修改内容 | 预期 | 源码路径 |
|---|--------|---------|------|---------|
| G07 | ColdReload 函数签名校验 | 修改参数数量/类型 | Finalize 中 DetectSignatureChanges → 报错 | `patchFix.cpp:319` |
| G08 | ColdReload 导出集校验 | `export function` → `function` | 编译期报错 | `patchFix.cpp:74` |
| G09 | ColdReload 类继承校验 | 修改 extends/implements | 编译期报错 | `patchFix.cpp:185` |
| G10 | ColdReload 符号表不匹配 | 符号表与 base ABC 不一致 | 编译期报错；不生成 patch ABC | — |
| G11 | ColdReload ProcessFunction 不执行 | ColdReload 模式 | ProcessFunction 中 ColdReload 不调用 HandleFunction → 无函数处理 | `patchFix.cpp:68-78` |
| G12 | ColdReload Finalize 直接返回 | ColdReload 模式 | Finalize 中 ColdReload 直接 return → 无签名检测 | `patchFix.cpp:321` |

#### G-3. 编译选项与符号表（4 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| G13 | --hot-reload 与 --generate-patch 互斥 | 同时使用 | 报错 | `options.cpp:912` |
| G14 | --hot-reload 需要 --input-symbol-table | 不提供 symbol table | 报错 | `patchFix.cpp:381` |
| G15 | 符号表生成（Dump 模式） | 第一次编译 --dump-symbol-table | 生成 .symbol_table 文件含函数名/内部名/哈希 | `patchFix.cpp:244` |
| G16 | 符号表格式验证 | 读取符号表 | `\t` 分隔字段；3 字段=函数；2 字段=模块信息 | `symbolTable.cpp:74` |

---

### H. 运行时补丁加载（16 点）

> 源码：`quick_fix_manager.cpp:84-130`（LoadPatch）、`quick_fix_manager.cpp:176-207`（UnloadPatch）、`quick_fix_manager.cpp:36-82`（LoadPatchIfNeeded）、`patch_loader.cpp:24-70`（LoadPatchInternal）

#### H-1. LoadPatch（6 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| H01 | LoadPatch 基本流程 | `bm quickfix -a -f patch.hqf -d` | 补丁加载成功；方法替换；ExecuteFuncOrPatchMain 执行 | `quick_fix_manager.cpp:84` |
| H02 | LoadPatch 重复加载 | 已加载补丁 → 再次 LoadPatch | 返回 `PATCH_HAS_LOADED` 错误 | `quick_fix_manager.cpp:91` |
| H03 | LoadPatch base 文件未加载 | base ABC 未执行 → LoadPatch | 返回 `FILE_NOT_EXECUTED` 错误 | — |
| H04 | LoadPatch 非 ESM 模块 | Bundle 模式打包 → LoadPatch | 返回 `PACKAGE_NOT_ESMODULE` 错误 | `patch_loader.cpp:32` |
| H05 | LoadPatch 内存缓冲加载 | 通过内存缓冲（非文件）加载 | 加载成功；IDE 直传场景 | `quick_fix_manager.cpp:131` |
| H06 | LoadPatch cold patch 路径 | base 常量池未缓存 → LoadPatch | 走 cold patch 路径 → NotifyPatchLoaded → 返回 SUCCESS | `patch_loader.cpp:38-42` |

#### H-2. UnloadPatch（4 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| H07 | UnloadPatch 基本流程 | 加载补丁 → UnloadPatch | 方法恢复为 base；func_main_0 重执行；UpdateJSFunction 恢复 Module | `quick_fix_manager.cpp:176` |
| H08 | UnloadPatch 未加载 | 未加载补丁 → UnloadPatch | 返回 `PATCH_NOT_LOADED` 错误 | `quick_fix_manager.cpp:180` |
| H09 | UnloadPatch 后方法恢复 | 加载 → 修改函数 → UnloadPatch → 调用函数 | 返回 base 原始逻辑 | `patch_loader.cpp:118` |
| H10 | UnloadPatch 后全局变量恢复 | 加载 → UnloadPatch → 检查全局变量 | ExecuteFuncOrPatchMain(base) 重执行 → 全局变量恢复 | `patch_loader.cpp:168` |

#### H-3. LoadPatchIfNeeded + CheckAndGetPatch（6 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| H11 | LoadPatchIfNeeded 基本流程 | 文件第一次访问 → 有补丁 → 加载 | 回调返回 true → LoadPatchInternal → 成功 | `quick_fix_manager.cpp:36` |
| H12 | LoadPatchIfNeeded 无补丁 | 文件第一次访问 → 无补丁 | 回调返回 false → 不加载 | 同上 |
| H13 | checkedFiles_ 缓存 | 先访问（无补丁）→ 补丁可用 → 再访问 | 第二次跳过（checkedFiles_ 未清空）→ **潜在 bug** | `quick_fix_manager.cpp:50-54` |
| H14 | CheckAndGetPatch 冷重载入口 | 冷重载模式下调用方法 | 返回 patch 方法 | `quick_fix_manager.cpp:208` |
| H15 | CheckAndGetPatch 无回调 | 不注册 callBack_ → CheckAndGetPatch | 返回 Hole → 走 base 方法 | `quick_fix_manager.cpp:228` |
| H16 | CheckAndGetPatch 模块未加载 | patch 模块未 ExecuteFuncOrPatchMain → CheckAndGetPatch | 懒执行 ExecuteFuncOrPatchMain → 若仍 Hole → UNREACHABLE | `quick_fix_manager.cpp:245-251` |

---

### I. 方法替换（14 点）

> 源码：`patch_loader.cpp:228-244`（ReplaceMethod）、`patch_loader.cpp:447-471`（FindSameMethod）、`patch_loader.cpp:247-295`（UpdateJSFunction）、`patch_loader.cpp:339-404`（FindAndReplaceSameMethod）

#### I-1. ReplaceMethod（6 点）

| # | 测试点 | 验证内容 | 预期 | 源码路径 |
|---|--------|---------|------|---------|
| I01 | CallField 替换 | 替换后检查 CallField | 指向 patch 方法的 CallField | `patch_loader.cpp:229` |
| I02 | CodeEntry 替换 | 替换后检查 CodeEntry | 指向 patch MethodLiteral | `patch_loader.cpp:231` |
| I03 | ConstantPool 替换 | 替换后检查常量池 | 指向 patch 常量池 | `patch_loader.cpp:235` |
| I04 | AotCodeBit 设置 | 替换后检查 AotCodeBit | `SetAotCodeBit(false)` → 走解释器 | `patch_loader.cpp:238` |
| I05 | FpDelta 设置 | 替换后检查 FpDelta | `SetFpDelta(0)` → 栈帧偏移正确 | `patch_loader.cpp:240` |
| I06 | FunctionKind 不更新 | 替换普通函数为 async | FunctionKind 保持原值 → 可能语义错误 | `patch_loader.cpp:233-236` |

#### I-2. FindSameMethod（4 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| I07 | 三元组匹配 | (recordName, className, methodName) 匹配 | 匹配成功 → 返回 patch MethodLiteral | `patch_loader.cpp:447` |
| I08 | 类名不匹配 | className 不一致 | 匹配失败 → 返回 nullptr → 静默不替换 | 同上 |
| I09 | 方法名不匹配 | methodName 不一致 | 匹配失败 → 静默不替换 | 同上 |
| I10 | default 类名 | 普通函数 className="default" | 匹配成功 | `patch_loader.cpp:590` GetRealName |

#### I-3. UpdateJSFunction 堆遍历（4 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| I11 | JSFunction Module 更新 | 热重载后检查 JSFunction.Module | 指向 patch 模块 | `patch_loader.cpp:260` |
| I12 | ProfileTypeInfo 清空 | 热重载后检查 IC 缓存 | `SetRawProfileTypeInfo(Empty)` → IC 清空 | `patch_loader.cpp:263` |
| I13 | JSApiFunction 跳过 | NAPI 函数的 Module | 不更新（IsJSApiFunction 跳过） | `patch_loader.cpp:264` |
| I14 | CMC GC vs 非 CMC GC 路径 | 不同 GC 模式下堆遍历 | `ForEachObj` vs `IterateOverObjects` 均正确 | `patch_loader.cpp:289-294` |

---

### J. 错误处理（12 点）

> 源码：`quick_fix_manager.cpp`（PatchErrorCode 枚举）、`quick_fix_manager.cpp:257-310`（IsQuickFixCausedException）

#### J-1. 补丁错误码（8 点）

| # | 测试点 | 操作 | 预期错误码 | 源码路径 |
|---|--------|------|-----------|---------|
| J01 | 补丁已加载 | LoadPatch → LoadPatch | `PATCH_HAS_LOADED` | `quick_fix_manager.cpp:91` |
| J02 | 补丁未加载 | UnloadPatch（无加载记录） | `PATCH_NOT_LOADED` | `quick_fix_manager.cpp:180` |
| J03 | base 文件未执行 | base ABC 未加载 → LoadPatch | `FILE_NOT_EXECUTED` | `patch_loader.cpp:127` |
| J04 | 文件未找到 | patch 文件路径不存在 | `FILE_NOT_FOUND` | — |
| J05 | 非 ESM 模块 | Bundle 打包 → LoadPatch | `PACKAGE_NOT_ESMODULE` | `patch_loader.cpp:32` |
| J06 | 修改了 import/export | ColdReload 模式 | `MODIFY_IMPORT_EXPORT_NOT_SUPPORT` | `quick_fix_manager.cpp` |
| J07 | 内部错误 | 构造异常场景 | `INTERNAL_ERROR` | — |
| J08 | 平台门控 | CROSS_PLATFORM && !DEBUGGER | LoadPatch/UnloadPatch 全部 no-op | `quick_fix_manager.cpp:38,87,178` |

#### J-2. 异常归因（4 点）

| # | 测试点 | 操作 | 预期 | 源码路径 |
|---|--------|------|------|---------|
| J09 | 补丁方法抛异常 | patch 方法 throw → IsQuickFixCausedException | 返回 true（栈含 patch 方法名） | `quick_fix_manager.cpp:257` |
| J10 | 入口函数排除 | patch func_main_0 抛异常 | 返回 false（入口函数被排除） | `quick_fix_manager.cpp:286` |
| J11 | base 方法异常 | base 方法抛异常 → IsQuickFixCausedException | 返回 false（栈无 patch 方法） | 同上 |
| J12 | 卸载后异常 | UnloadPatch → 异常 → IsQuickFixCausedException | 返回 false（patch 已卸载） | — |

---

### K. 稳定性（16 点）

| # | 测试点 | 操作 | 预期 | 通过标准 |
|---|--------|------|------|---------|
| K01 | 100+ 次热重载循环 | 连续修改+热重载 100 次 | 无 jscrash/cppcrash | RSS 不增长 |
| K02 | 热重载 + GC 并发 | 加载补丁时频繁触发 GC | base 常量池不被回收 | GlobalHandle 有效 |
| K03 | 方法在调用栈上热重载 | 递归调用中热重载 | 不崩溃或安全降级 | 方法在返回后生效 |
| K04 | 100 次 Load→Unload 循环 | 100 次 Load+Unload | 内存不泄漏 | methodInfos_ 清空 |
| K05 | 热重载 + AOT 方法 | 热重载 AOT 编译的方法 | 不崩溃；SetAotCodeBit(false) | 走解释器 |
| K06 | 多 Worker 热重载 | 主线程热重载 + Worker 并发执行 | 各 Worker 独立；不跨 VM 传播 | 不崩溃 |
| K07 | 冷重载 1000+ 方法 | 1000+ 方法第一次执行走 patch 拦截 | checkedFiles_ 缓存生效 | 后续无开销 |
| K08 | 补丁异常不泄漏 | patch 方法抛异常 → 卸载补丁 | 异常不残留；全局状态恢复 | 不卡死 |
| K09 | 符号表过期 | 符号表与 base ABC 不匹配 | 编译期正确报错 | 不生成错误 patch |
| K10 | 堆遍历 + CMC GC | UpdateJSFunction 在 CMC GC 模式 | ForEachObj 路径正确 | 不遗漏对象 |
| K11 | 冷重载 FATAL 路径 | patch ABC 损坏 → moduleRecord 为 Hole | 当前 UNREACHABLE 崩溃 | 应改为 graceful 降级 |
| K12 | checkedFiles_ 卸载不清空 | LoadPatchIfNeeded → UnloadPatch → 再 LoadPatchIfNeeded | 第二次自动加载被跳过 | 需手动 LoadPatch |
| K13 | 连续多次热重载同一文件 | 修改1→load→修改2→load（不卸载） | 第二次报 PATCH_HAS_LOADED | 需先卸载再加载 |
| K14 | 热重载 + DropframeManager | 热重载后 DropFrame | LexVar 合并正确 | 不崩溃 |
| K15 | 热重载后 RSS 监控 | 长跑中监控 /proc/{pid}/status | RSS 不增长 | 内存稳定 |
| K16 | 大文件冷重载 | 大 hqf 文件（UniApp app-service.js）冷重载 | 启动不崩溃 | ColdPatchHugeFile 已有 |

---

### L. 跨模块交互（14 点）

| # | 测试点 | 交互模块 | 验证内容 | 预期 |
|---|--------|---------|---------|------|
| L.01  热重载后断点不丢失 | 调试器 | hot_reload 后断点仍命中 | NotifyPatchLoaded 更新调试信息；断点位置正确 |
| L.02  热重载后 CallFrame 正确 | 调试器 | hot_reload 后 paused 事件 CallFrame | 帧信息指向 patch 方法 |
| L.03  StageOfHotReload 不残留 | 调试器 | 热重载后检查状态 | 回到 INITIALIZE 或 UNLOAD_END |
| L.04  热重载后 CPU Profile 栈帧 | CPU 性能采样 | 热重载后采样 | 不含混合旧/新方法帧 |
| L.05  热重载后 FpDelta 影响 | CPU 性能采样 | SetFpDelta(0) 对栈帧采样 | 栈帧偏移正确 |
| L.06  加载补丁时 GC 不移动对象 | 堆快照分析（HeapProfiler） + GC | LoadPatchInternal DISALLOW_GC 作用域 | base 常量池不被回收 |
| L.07  卸载后 patch 资源回收 | 堆快照分析（HeapProfiler） + GC | UnloadPatch → ClearPatchInfo → FULL_GC | patch ABC 被回收 |
| L.08  堆快照不含 patch 对象 | 堆快照分析（HeapProfiler） | 热重载后 takeHeapSnapshot | 快照不含已卸载的 patch 对象 |
| L.09  补丁方法在 crash 栈 | Crash | patch 方法在调用栈时 crash | crash 栈正确分类 patch vs base |
| L.10  IsQuickFixCausedException 归因 | Crash | 补丁导致崩溃 | 正确归因到补丁 |
| L.11  热重载后 import 解析 | 模块加载器 | 热重载后 import | 解析到 patch 模块 |
| L.12  卸载后模块恢复 | 模块加载器 | UnloadPatch 后 import | 恢复 base 模块 |
| L.13  热重载后 AOT 降级 | AOT 编译器 | 热重载 AOT 方法 | SetAotCodeBit(false) → 走解释器 |
| L.14  热重载后 IC 清空 | IC 内联缓存 | 热重载后 IC | SetRawProfileTypeInfo(Empty) → 不类型混淆 |

---

### M. DevEco Studio IDE（8 点）

| # | 测试点 | 操作 | 预期 | 官网规格 |
|---|--------|------|------|---------|
| M01 | 热重载按钮 | 修改代码 → 点击热重载按钮 | 无需重启即生效 | ✅ 官网支持 |
| M02 | 冷重载（重启保留路由） | 修改代码 → 冷重载 | 重启但保留页面路由 | ✅ 官网支持 |
| M03 | 自动热重载 | 保存文件时自动触发 | 可配置；保存即触发 | ✅ 官网支持 |
| M04 | 状态指示 | 热重载进行中 | IDE 状态栏显示"同步中/成功/失败" | ✅ 官网支持 |
| M05 | 热重载日志 | 热重载完成后 | Output 面板显示增量编译和加载日志 | ✅ 官网支持 |
| M06 | 热重载失败提示 | 不支持的修改 → 热重载 | IDE 提示失败原因 | ✅ 官网支持 |
| M07 | 多文件同时热重载 | 修改多个文件 → 热重载 | 所有修改同时生效 | — |
| M08 | 热重载 + 调试器共存 | 调试中热重载 | 断点不丢失；调试继续 | — |

---

### N. 官网规格验证（16 点）

> 基于官网"支持的修改类型"和"不支持的修改类型"矩阵

#### N-1. 支持的修改类型（8 点）

| # | 修改类型 | Hot Reload | Cold Reload | 验证方式 | 官网规格 |
|---|---------|-----------|------------|---------|---------|
| N01 | 函数体修改 | ✅ | ✅ | 修改函数内部逻辑 → 热重载 → 调用验证返回新值 | ✅ 支持 |
| N02 | 局部变量修改 | ✅ | ✅ | 新增/修改/删除函数内局部变量 → 热重载 → 调用验证 | ✅ 支持 |
| N03 | 表达式修改 | ✅ | ✅ | 修改赋值/运算/条件表达式 → 热重载 → 验证 | ✅ 支持 |
| N04 | 新增函数 | ✅ | ✅ | 新增独立函数 → 热重载 → 调用新函数 | ✅ 支持 |
| N05 | 删除函数 | ✅ | ✅ | 删除函数 → 热重载 → 调用已删函数 → 报错 | ✅ 支持 |
| N06 | 新增局部类型 | ⚠️ 有限 | ✅ | 函数内新增 class → 热重载 → 验证有限支持 | ⚠️ 有限支持 |
| N07 | 全局变量修改 | ⚠️ 有限 | ✅ | 修改模块级变量初始值 → 热重载 → 验证重置 | ⚠️ 有限支持 |
| N08 | @Builder/@State 修改 | ⚠️ | ✅ | 修改装饰器 → 热重载 → UI 更新 | ✅ 支持 |

#### N-2. 不支持的修改类型（8 点）

| # | 修改类型 | Hot Reload | Cold Reload | 预期 | 官网规格 |
|---|---------|-----------|------------|------|---------|
| N09 | 新增/删除/修改 import | ⚠️ 不校验 | ❌ | HotReload 编译通过但运行时静默不生效；ColdReload 编译报错 | ❌ 不支持 |
| N10 | 新增/删除/修改 export | ⚠️ 不校验 | ❌ | 同上 | ❌ 不支持 |
| N11 | 修改类继承关系 | ⚠️ 校验 | ❌ | HotReload ClassStructureChanged 报错；ColdReload 不支持 | ❌ 不支持 |
| N12 | 修改接口实现 | ⚠️ 校验 | ❌ | 同上 | ❌ 不支持 |
| N13 | 修改函数签名 | ⚠️ 校验 | ❌ | HotReload DetectSignatureChanges 报错；ColdReload 不支持 | ❌ 不支持 |
| N14 | 新增/删除 @Entry/@Component | ⚠️ | ⚠️ 有限 | 结构性变更 → 运行时方法匹配可能失败 | ⚠️ 有限支持 |
| N15 | 修改 @Component 装饰器参数 | ⚠️ | ⚠️ 有限 | 结构性变更 | ⚠️ 有限支持 |
| N16 | 修改 struct 字段定义 | ⚠️ | ⚠️ 有限 | 类结构变更影响常量池布局 | ⚠️ 有限支持 |

---

## 3. 测试执行流程

### 3.1 前置准备

1. **DevEco Studio** 打开测试工程（如 debug-test-project）
2. **设备**：真机/模拟器，OpenHarmony NEXT
3. **第一次编译**：Build → Build HAP(s) → 生成 .hap + .symbol_table
4. **构建补丁**：修改源码 → Build → Generate Hot Reload Patch → 输出 .hqf
5. **推送补丁**：`hdc file send patch.hqf /data/local/tmp/`
6. **执行热重载**：`hdc shell bm quickfix -a -f /data/local/tmp/patch.hqf -d`

### 3.2 单个测试点执行

```
1. 安装 + 启动应用（调试模式或普通模式）
2. 验证初始 UI 状态（find_component + assert_equal）
3. 推送 .hqf 补丁文件到设备
4. 执行热重载：bm quickfix -a -f {hqf_path} -d
5. 验证 UI 变化（find_component + assert_equal 新值）
6. （冷重载）stop_app → start_app → 验证
7. 断言 PID 是否变化（热重载不变 / 冷重载变）
8. 清理：stop_app + uninstall_app
```

### 3.3 验证方法

| 维度 | 验证方法 |
|------|---------|
| **函数替换生效** | 点击按钮 → 检查 Text 组件显示新值 |
| **UI 样式更新** | 检查组件 attr（backgroundColor/text） |
| **页面路由保留** | 冷重载后检查当前页面 |
| **全局变量** | 热重载后检查 Text 显示的全局变量值 |
| **错误码** | `bm quickfix` 命令返回值 + hilog |
| **方法替换** | 调试器 evaluateOnCallFrame 检查方法逻辑 |
| **堆遍历** | takeHeapSnapshot 检查 patch 对象 |
| **稳定性** | RSS 不增长 + 无 jscrash/cppcrash |
| **编译校验** | ets2panda 编译输出 + 错误信息 |

---

## 4. 官网规格支持矩阵对照

| 修改类型 | 官网 Hot Reload | 官网 Cold Reload | 测试点 | 源码校验点 |
|---------|----------------|-----------------|--------|-----------|
| 函数体修改 | ✅ | ✅ | N01 | HandleFunction 允许哈希不匹配 |
| 局部变量修改 | ✅ | ✅ | N02 | 函数内变量不影响方法匹配 |
| 表达式修改 | ✅ | ✅ | N03 | 同函数体修改 |
| 新增函数 | ✅ | ✅ | N04 | newFunctionBaseNames 记录 |
| 删除函数 | ✅ | ✅ | N05 | 不在 matchedFunctions |
| 新增局部类型 | ⚠️ 有限 | ✅ | N06 | 函数内 class 可能影响常量池 |
| 全局变量修改 | ⚠️ 有限 | ✅ | N07 | ExecuteFuncOrPatchMain 重执行顶层 |
| @Builder/@State | ⚠️ | ✅ | N08 | UI 框架重建组件 |
| import 变更 | ⚠️ 不校验 | ❌ | N09 | HotReload 跳过 ProcessModule |
| export 变更 | ⚠️ 不校验 | ❌ | N10 | HotReload 跳过 ProcessExports |
| 类继承变更 | ⚠️ 校验 | ❌ | N11 | ClassStructureChanged |
| 接口实现变更 | ⚠️ 校验 | ❌ | N12 | ClassStructureChanged |
| 函数签名变更 | ⚠️ 校验 | ❌ | N13 | DetectSignatureChanges |
| @Entry/@Component 变更 | ⚠️ | ⚠️ 有限 | N14 | 结构性变更 → 方法匹配失败 |
| @Component 参数 | ⚠️ | ⚠️ 有限 | N15 | 结构性变更 |
| struct 字段定义 | ⚠️ | ⚠️ 有限 | N16 | 常量池布局变更 |

---

## 5. 源码关键易遗漏点

> 基于 `09-冷热重载知识库.md` §关键源码细节

| # | 易遗漏点 | 源码位置 | 测试要点 |
|---|---------|---------|---------|
| 1 | checkedFiles_ 先标记后查询 | `quick_fix_manager.cpp:50-54` | 先访问文件（无补丁）→ 补丁可用 → 再访问 → 当前**不能**加载 |
| 2 | 冷重载 FATAL 崩溃路径 | `quick_fix_manager.cpp:245-251` | patch ABC 损坏 → UNREACHABLE() → 应改 graceful |
| 3 | 平台条件编译门控 | `quick_fix_manager.cpp:38,87,178` | CROSS_PLATFORM && !DEBUGGER → 全部 no-op |
| 4 | ReplaceMethod 不更新 FunctionKind | `patch_loader.cpp:233-236` | 普通函数改 async → FunctionKind 不变 → 语义错误 |
| 5 | IsQuickFixCausedException 排除入口函数 | `quick_fix_manager.cpp:286` | patch func_main_0 抛异常 → 返回 false |
| 6 | CheckAndGetPatch 要求回调已注册 | `quick_fix_manager.cpp:228-230` | 无回调 → 返回 Hole → 走 base |
| 7 | UpdateJSFunction 跳过 JSApiFunction | `patch_loader.cpp:264` | NAPI 函数 Module 不更新 |
| 8 | baseClassInfo_ 全局缓存不刷新 | `quick_fix_manager.cpp:71-73` | 卸载 A → 加载 B → 类信息仍为 A |

---

## 6. 稳定性测试通过标准

| 维度 | 通过标准 |
|------|---------|
| 进程状态 | 不崩溃 / 不挂死 / 不二次崩溃 |
| 内存 | RSS 不增长；patch ABC 被回收 |
| 方法替换 | methodInfos_ 清空；无 stale 方法 |
| GC 安全 | base 常量池不被回收；GlobalHandle 有效 |
| 多 Worker | 各 Worker 独立；补丁不跨 VM 传播 |
| 冷重载 | 路由状态保留；全局变量重置 |
| 调试器共存 | 热重载后断点不丢失；CallFrame 正确 |
| AOT 降级 | SetAotCodeBit(false) 生效；走解释器 |
| IC 清空 | SetRawProfileTypeInfo(Empty) 生效 |

---

## 7. 测试点统计总览

| 维度 | 测试点数 | 优先级 | 已有用例 |
|------|---------|--------|---------|
| A. 热重载-基本功能 | 14 | P0 | — |
| B. 冷重载-基本功能 | 10 | P0 | MultiModule, Enhanced |
| C. 热重载-类修改 | 12 | P0 | Class01 |
| D. 热重载-页面UI | 14 | P0 | Pages01, Pages02 |
| E. 热重载-模块 | 12 | P1 | HarHsp, Enhanced, MultiModule |
| F. 冷重载-状态保留 | 8 | P1 | MultiModule, Enhanced |
| G. 编译侧校验 | 16 | P0 | — |
| H. 运行时补丁加载 | 16 | P0 | — |
| I. 方法替换 | 14 | P0 | — |
| J. 错误处理 | 12 | P0 | — |
| K. 稳定性 | 16 | P2 | ColdPatchHugeFile |
| L. 跨模块交互 | 14 | P1 | — |
| M. DevEco Studio IDE | 8 | P1 | — |
| N. 官网规格验证 | 16 | P0 | — |
| **合计** | **182** | | **7 已有用例** |

---

## 附录 A：热重载完整流程图

```
DevEco Studio 修改 .ets → 热重载按钮
  │
  ├─ ets2panda --hot-reload --input-symbol-table
  │    ├─ ProcessModule: HotReload 直接 return
  │    ├─ ProcessExports: HotReload fall-through
  │    ├─ ProcessClassInfo: HotReload 检查 ClassStructureChanged
  │    ├─ HandleFunction: 查找函数 → 允许哈希不匹配
  │    └─ Finalize: DetectSignatureChanges → return
  │         └─ 输出 patch.abc → 打包 .hqf
  │
  ├─ hdc file send patch.hqf → /data/local/tmp/
  │
  ├─ hdc shell bm quickfix -a -f patch.hqf -d
  │    ├─ JSNApi::LoadPatch(vm, patchFile, baseFile)
  │    ├─ QuickFixManager::LoadPatch
  │    │    ├─ 检查 methodInfos_ → PATCH_HAS_LOADED
  │    │    ├─ 加载 base + patch JSPandaFile
  │    │    ├─ CollectClassInfo(baseFile)
  │    │    └─ PatchLoader::LoadPatchInternal
  │    │         ├─ DISALLOW_GARBAGE_COLLECTION
  │    │         ├─ 检查 merge-abc → PACKAGE_NOT_ESMODULE
  │    │         ├─ 检查 base 常量池 → cold patch 路径?
  │    │         ├─ GeneratePatchInfo
  │    │         ├─ 保存 base 常量池 → GlobalHandleCollection
  │    │         ├─ FindAndReplaceSameMethod
  │    │         │    └─ FindSameMethod → ReplaceMethod
  │    │         ├─ ClearPatchModules
  │    │         ├─ ExecuteFuncOrPatchMain → func_main_0
  │    │         │    ├─ SetStageOfHotReload(BEGIN_EXECUTE_PATCHMAIN)
  │    │         │    ├─ HostResolveImportedModuleForHotReload
  │    │         │    ├─ SourceTextModule::Instantiate → Evaluate
  │    │         │    └─ SetStageOfHotReload(LOAD_END_EXECUTE_PATCHMAIN)
  │    │         ├─ UpdateJSFunction → 堆遍历
  │    │         └─ NotifyPatchLoaded → HotReloadManager
  │    └─ methodInfos_[baseFile] = patchInfo
  │
  └─ 新代码在下次方法调用时生效
```

## 附录 B：冷重载完整流程图

```
应用启动 / 冷重启（stop_app → start_app）
  │
  ├─ ets2panda --cold-reload --input-symbol-table
  │    ├─ ProcessModule: ValidateModuleInfo 校验 import/export
  │    ├─ ProcessExports: 校验导出集
  │    ├─ ProcessClassInfo: 校验类继承/接口
  │    ├─ HandleFunction: 不执行（ColdReload 不调用）
  │    └─ Finalize: 直接 return
  │         └─ 输出 patch.abc → 打包 .hqf
  │
  ├─ hdc file send patch.hqf → /data/
  │
  ├─ stop_app → start_app
  │    ├─ 应用启动加载 base ABC
  │    ├─ QuickFixManager::LoadPatchIfNeeded
  │    │    ├─ 检查 checkedFiles_
  │    │    ├─ callBack_ 查询是否有 patch
  │    │    ├─ PatchLoader::LoadPatchInternal
  │    │    │    └─ base 常量池未缓存 → cold patch 路径
  │    │    │         └─ NotifyPatchLoaded → 返回 SUCCESS
  │    │    └─ SetStageOfColdReload(IS_COLD_RELOAD)
  │    │
  │    └─ 方法首次执行
  │         ├─ QuickFixHelper::CreateMainFuncWithPatch
  │         │    ├─ 检查 StageOfColdReload == IS_COLD_RELOAD
  │         │    ├─ QuickFixManager::CheckAndGetPatch
  │         │    │    ├─ 查 methodInfos_ 找 baseFile
  │         │    │    ├─ FindSameMethod 找 patch 方法
  │         │    │    ├─ 创建 patch Method + ConstantPool
  │         │    │    ├─ patch 模块未加载 → ExecuteFuncOrPatchMain
  │         │    │    └─ 返回 patch 方法
  │         │    └─ 返回 patch 方法（Hole 表示无 patch）
  │         │
  │         └─ 执行 patch 方法
```

## 附录 C：已有测试设计文档索引

| 编号 | 文件 | 测试点 | 维度 | 定位 |
|------|------|--------|------|------|
| 09 | `09-冷热重载知识库.md` | — | — | 知识库 |
| **12** | **本文档** | **182** | **A-N 全维度** | **测试设计（"测什么"）** |
| **12b** | `12b-冷热重载CDP命令序列.md` | ~60 | A-N 代表性测试点 | **执行手册（"怎么测"）** |
| — | `testcases/toolchain/hotreload/` | 7 | D, E, F, K | 已有 autotest 用例 |
