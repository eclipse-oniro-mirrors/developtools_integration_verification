# ArkTS 语言 Profiler 调优功能验证 — 完整测试设计

> 面向 **ArkTS-Dyn（动态）与 ArkTS-Sta（静态）** 两种语法模式，覆盖 **Launch / CPU Profiler / Heap Profiler / hidebug API / hidumper 命令** 全链路调优功能验证。重点验证 **生成的对象**（`.cpuprofile` / `.heapsnapshot` / `.rawheap`）的数据完整性、结构正确性与内容有效性。

---

## 1. 测试范围与架构概述

### 1.1 功能范围

| 功能域 | 子模块 | 对外入口 | 生成对象 |
|--------|--------|----------|----------|
| **Launch** | AppDebugManager / Inspector WebSocket / LaunchAccelerate | `Debugger.enable` / `EnableLaunchAccelerateMode` | WebSocket 会话、调试器帧链 |
| **CPU Profiler** | CpuProfiler / SamplingProcessor / SamplesRecord | `StartCpuProfilerForFile` / CDP `Profiler.start` / `hidebug` | `.cpuprofile`（Chrome V8 JSON） |
| **Heap Profiler — Dump** | HeapProfiler / ForkAndPerformDump / BinaryDump | `DumpHeapSnapshot` / CDP `takeHeapSnapshot` / `hidebug.dumpJsHeapData` | `.heapsnapshot`（JSON）/ `.rawheap`（二进制） |
| **Heap Profiler — Tracking** | HeapTracker / HeapTrackerSample | CDP `startTrackingHeapObjects` | `HeapStatsUpdate` 通知 + `LastSeenObjectId` |
| **Heap Profiler — Sampling** | HeapSampling / AllocationInspector | CDP `startSampling` | `SamplingHeapProfile` 树 |
| **Heap Profiler — OOM** | DumpHeapSnapshotForOOM | 分配失败路径自动触发 | `.heapsnapshot` / `.rawheap`（FaultLogger fd） |
| **hidebug API** | dumpJsHeapData / dumpJsRawHeapData / setJsRawHeapTrimLevel / dumpJsHeapDataSync | ArkTS `@ohos.hidebug` | `.heapsnapshot` / `.rawheap` |
| **hidumper 命令** | hidumper --mem-jsheap | shell 命令行 | `.heapsnapshot` / `.rawheap` / 控制台输出 |

### 1.2 源码映射

| 功能域 | 关键源码路径 |
|--------|-------------|
| CPU Profiler | `arkcompiler_ets_runtime/ecmascript/dfx/cpu_profiler/cpu_profiler.{h,cpp}`、`sampling_processor.{h,cpp}`、`samples_record.h` |
| Heap Profiler | `arkcompiler_ets_runtime/ecmascript/dfx/hprof/heap_profiler.{h,cpp}`、`heap_snapshot.{h,cpp}`、`heap_tracker.{h,cpp}`、`heap_sampling.{h,cpp}`、`rawheap_dump.{h,cpp}`、`file_stream.{h,cpp}`、`stream.h` |
| Heap Profiler Interface | `arkcompiler_ets_runtime/ecmascript/dfx/hprof/heap_profiler_interface.h` |
| Hybrid Heap | `arkcompiler_ets_runtime/ecmascript/dfx/hprof/hybrid/hybrid_heap_profiler.{h,cpp}`、`hybrid_heap_snapshot.{h,cpp}` |
| CDP Agent | `arkcompiler_toolchain/tooling/dynamic/agent/profiler_impl.{h,cpp}`、`heapprofiler_impl.{h,cpp}` |
| CDP Tracing | `arkcompiler_toolchain/tooling/dynamic/agent/tracing_impl.{h,cpp}` |
| Debugger | `arkcompiler_toolchain/tooling/dynamic/agent/debugger_impl.{h,cpp}` |
| 静态 Inspector | `arkcompiler_toolchain/tooling/static/inspector.{h,cpp}`、`arkcompiler_runtime_core/static_core/runtime/tooling/inspector/inspector.{h,cpp}` |
| 静态 CPU 采样 | `arkcompiler_runtime_core/static_core/runtime/tooling/sampler/sampling_profiler.{h,cpp}` |
| 静态 Heap Dump | `arkcompiler_runtime_core/static_core/runtime/tooling/hprof/heap_dump.{h,cpp}` |
| ability_runtime | `ability_ability_runtime/services/appmgr/include/app_debug_manager.h`、`frameworks/native/appkit/app/main_thread.cpp`（`DestroyHeapProfiler`） |

### 1.3 生成对象格式约定

#### .cpuprofile（Chrome V8 JSON）

```json
{
  "nodes": [
    {
      "id": 1,
      "callFrame": {
        "functionName": "(root)",
        "scriptId": "0",
        "url": "",
        "lineNumber": -1,
        "columnNumber": -1
      },
      "hitCount": 0,
      "children": [2, 3]
    }
  ],
  "startTime": 1234567890,
  "endTime": 1234567990,
  "samples": [2, 3, 2, 1],
  "timeDeltas": [100, 100, 100, 100]
}
```

#### .heapsnapshot（JSON）

```json
{
  "snapshot": {
    "meta": {
      "node_fields": ["type","name","id","self_size","edge_count"],
      "node_types": [["hidden","array","string","object","code","closure",...]],
      "edge_fields": ["type","name_or_index","to_node"],
      "edge_types": [...]
    },
    "node_count": 1500,
    "edge_count": 3000
  },
  "nodes": [1,0,1,0,6, ...],
  "edges": [1,1,1, ...],
  "strings": ["(root)","(array)","Object", ...]
}
```

#### .rawheap（二进制）

| 段 | 说明 |
|----|------|
| Header | magic + version |
| NodeCount | 节点数 |
| Nodes | BinaryWriter::WriteUInt{8,16,32,64} 逐节点写入 |
| EdgeCount + Edges | 边数 + 边数据 |
| Finalize | EndOfWriteBinBlock |

> `.rawheap` 需用 `rawheap_translator` 离线翻译为 `.heapsnapshot` 后才能解析。

---

## 2. Launch 测试设计

### 2.1 测试点清单

| 编号 | 测试点 | 测试类型 | 优先级 |
|------|--------|----------|--------|
| L-01 | Inspector WebSocket 连接建立 | 功能 | P0 |
| L-02 | Debugger.enable 进入 ENABLED 态 | 功能 | P0 |
| L-03 | Debugger.disable 进入 DISABLED 态，断点转 pending | 功能 | P0 |
| L-04 | EnableLaunchAccelerateMode 加速启动 | 功能 | P1 |
| L-05 | App attach 调试（AppDebugManager） | 功能 | P1 |
| L-06 | App detach 调试 | 功能 | P1 |
| L-07 | WebSocket 断连重连（AllowNotify 门控） | 稳定性 | P0 |
| L-08 | enable/disable 循环 100 次 | 稳定性 | P1 |
| L-09 | 暂停期 Profiler 启动（PAUSED + SIGPROF） | 交互 | P1 |
| L-10 | 静态模式 Inspector 连接（ArkTS-Sta） | 功能 | P1 |
| L-11 | 混合栈调试（JS↔ETS 跨语言单步） | 功能 | P1 |
| L-12 | launch accelerate + CPU Profiler 同时启动 | 交互 | P2 |

### 2.2 测试用例

#### TC-L-01: Inspector WebSocket 连接建立

| 项 | 内容 |
|----|------|
| **前置条件** | 设备已连接，应用已安装；DevTools 或 CDP 客户端就绪 |
| **操作步骤** | 1. 启动应用；2. CDP 客户端连接 WebSocket `ws://localhost:{port}`；3. 发送 `{"method":"Debugger.enable","id":1}` |
| **预期结果** | WebSocket 连接成功；收到 `{"id":1,"result":{}}` 响应；`Debugger.enabled` 事件下发 |
| **生成对象** | WebSocket 会话句柄；无文件输出 |
| **验证方法** | 检查 CDP 响应 `result` 非空；`Debugger.enable` 返回 Ok |

#### TC-L-04: EnableLaunchAccelerateMode 加速启动

| 项 | 内容 |
|----|------|
| **前置条件** | CDP 客户端已连接 |
| **操作步骤** | 1. 发送 `Debugger.enable`；2. 发送 `Debugger.setMixedDebugEnabled` 或 `EnableLaunchAccelerateMode`；3. 启动应用并计时 |
| **预期结果** | 启动时间显著缩短；断点在首行暂停（breakOnStart） |
| **生成对象** | 无文件输出；调试器帧链 |
| **验证方法** | 对比无加速启动 vs 加速启动时间；确认首行断点命中 |

#### TC-L-07: WebSocket 断连重连

| 项 | 内容 |
|----|------|
| **前置条件** | 调试器已 enable，断点已设置 |
| **操作步骤** | 1. 设断点并命中（PAUSED）；2. 断开 WebSocket（杀连接）；3. 等待 5s；4. 重新连接 |
| **预期结果** | 断连期间不崩溃；事件静默丢弃（AllowNotify=false）；重连后 `paused` 事件恢复；断点状态不丢失 |
| **生成对象** | 无文件输出 |
| **验证方法** | 进程无 jscrash/cppcrash；重连后断点仍可命中 |

#### TC-L-08: enable/disable 循环

| 项 | 内容 |
|----|------|
| **前置条件** | CDP 客户端已连接 |
| **操作步骤** | 1. 循环 100 次 `enable→setBreakpoint→disable`；2. 每轮设置/移除断点 |
| **预期结果** | 三态机每轮回 ENABLED；断点全清无 stale；无 unsigned underflow/越界；RSS 不增长 |
| **生成对象** | 无文件输出 |
| **验证方法** | 进程 RSS 稳定；无 jscrash；最终 enable 后断点可命中 |

#### TC-L-09: 暂停期 Profiler 启动

| 项 | 内容 |
|----|------|
| **前置条件** | 调试器已 enable，已设断点 |
| **操作步骤** | 1. 命中断点进入 PAUSED；2. 发送 `Profiler.start`；3. 等待 5s；4. `Debugger.resume`；5. 运行负载 3s；6. `Profiler.stop` |
| **预期结果** | PAUSED 期间 SIGPROF 采不到有效栈（JSThread 不推进）；resume 后采样恢复；`.cpuprofile` 中 PAUSED 期间样本缺失为预期；不泄漏 Profiler |
| **生成对象** | `.cpuprofile` 文件 |
| **验证方法** | 解析 `.cpuprofile`；PAUSED 时间段无有效栈帧或仅 Idle 帧；resume 后有正常栈帧 |

---

## 3. CPU Profiler 测试设计

### 3.1 测试点清单

| 编号 | 测试点 | 测试类型 | 优先级 |
|------|--------|----------|--------|
| C-01 | 基本采样 start→stop | 功能 | P0 |
| C-02 | 采样间隔对比（100μs vs 1ms） | 功能 | P0 |
| C-03 | 文件输出 `.cpuprofile` 格式验证 | 功能 | P0 |
| C-04 | CDP `Profiler.start` / `Profiler.stop` | 功能 | P0 |
| C-05 | CDP `Profiler.setSamplingInterval` | 功能 | P1 |
| C-06 | Worker 多线程独立采样 | 功能 | P1 |
| C-07 | NAPI 重负载采样 | 功能 | P1 |
| C-08 | 混合栈采样（JS↔ETS） | 功能 | P1 |
| C-09 | SourceMap 翻译准确性 | 功能 | P1 |
| C-10 | GC 期采样跳过栈走 | 交互 | P0 |
| C-11 | 负采样间隔（-1） | 边界 | P1 |
| C-12 | Stop-without-Start | 边界 | P2 |
| C-13 | 空路径/超长路径文件名 | 边界 | P1 |
| C-14 | MAX_NODE_COUNT 截断 | 边界 | P2 |
| C-15 | AnyTime 反复启停 0→20 循环 | 稳定性 | P1 |
| C-16 | 100μs 信号风暴长跑 | 稳定性 | P1 |
| C-17 | 析构竞态（Worker 不 Stop 直接 terminate） | 稳定性 | P0 |
| C-18 | CPU + Heap 同时运行（fork 屏蔽 SIGPROF） | 交互 | P0 |
| C-19 | 序列化超时检查回调 | 功能 | P2 |
| C-20 | 静态模式 CPU 采样（ArkTS-Sta） | 功能 | P1 |

### 3.2 测试用例

#### TC-C-01: 基本采样 start→stop

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. `StartCpuProfilerForFile(vm, '/data/local/tmp/test.cpuprofile')`；2. 运行计算密集负载 3s（递归 fibonacci(30)）；3. `StopCpuProfilerForFile(vm)` |
| **预期结果** | 生成 `/data/local/tmp/test.cpuprofile`；文件非空；可 `JSON.parse` |
| **生成对象验证** | `.cpuprofile` JSON 结构含 `nodes[]`（节点非空）、`samples[]`（样本非空）、`timeDeltas[]`（时间增量非空）、`startTime`/`endTime`（时间戳合理）；热点函数名正确（含 fibonacci）；`hitCount > 0` |
| **验证方法** | `JSON.parse` 成功；节点数 > 0；样本数 > 0；热点函数 `functionName` 包含目标函数 |

#### TC-C-02: 采样间隔对比

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. `SetCpuSamplingInterval(vm, 100)` + start + 运行负载 3s + stop → `profile_100.cpuprofile`；2. `SetCpuSamplingInterval(vm, 1000)` + start + 运行同负载 3s + stop → `profile_1000.cpuprofile` |
| **预期结果** | 100μs 版本样本数 >> 1ms 版本样本数；两者都不丢栈 |
| **生成对象验证** | 对比两个 `.cpuprofile` 的 `samples[]` 数组长度；100μs 版本 `len(samples)` 显著大于 1ms 版本；两者 `nodes[]` 中热点函数一致 |
| **验证方法** | `len(samples_100) > len(samples_1000)`；节点热点函数名一致 |

#### TC-C-03: `.cpuprofile` 格式验证

| 项 | 内容 |
|----|------|
| **前置条件** | 已生成 `.cpuprofile` 文件 |
| **操作步骤** | 对 `.cpuprofile` 文件做结构化验证 |
| **预期结果** | JSON 结构完整符合 Chrome V8 `.cpuprofile` 格式 |
| **生成对象验证** | 顶层字段：`nodes`（数组）、`samples`（数组）、`startTime`（正整数）、`endTime`（正整数 > startTime）、`timeDeltas`（数组，长度=samples）；每个 node 含 `id`（正整数）、`callFrame.functionName`（字符串）、`callFrame.scriptId`（字符串）、`callFrame.url`（字符串）、`callFrame.lineNumber`（整数）、`callFrame.columnNumber`（整数）、`hitCount`（非负整数）、`children`（数组）；node id 唯一；children 引用的 id 在 nodes 中存在 |
| **验证方法** | JSON Schema 校验；id 唯一性检查；children 引用完整性检查 |

#### TC-C-06: Worker 多线程独立采样

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. 启动 3 个 Worker，各自运行不同负载（fibonacci / 字符串拼接 / 数组排序）；2. 每个 Worker 独立 `StartCpuProfilerForFile`；3. 各 Worker 运行 3s 后 `StopCpuProfilerForFile` |
| **预期结果** | 各 Worker 生成独立 `.cpuprofile`；栈不串；文件互不覆盖 |
| **生成对象验证** | 3 个 `.cpuprofile` 文件各自非空；各文件热点函数不同（对应各自负载）；无交叉帧 |
| **验证方法** | 比对 3 个文件的 `nodes` 中 `functionName` 列表，确认无串栈 |

#### TC-C-08: 混合栈采样

| 项 | 内容 |
|----|------|
| **前置条件** | ArkTS 混合模式构建（`ark_js_hybrid=true`） |
| **操作步骤** | 1. 编写跨 JS↔ETS 调用代码（JS 函数调用 ETS 类方法）；2. `StartCpuProfilerForFile`；3. 运行混合栈负载 3s；4. `StopCpuProfilerForFile` |
| **预期结果** | `.cpuprofile` 中同时含 JS 帧和 ETS 帧；帧类型正确分类 |
| **生成对象验证** | `.cpuprofile` 的 `nodes` 中同时存在 JS 函数名和 ETS 类方法名；`callFrame.url` 同时含 `.js` 和 `.ets` 后缀 |
| **验证方法** | 遍历 `nodes` 检查 `url` 字段后缀；确认两类帧都存在 |

#### TC-C-09: SourceMap 翻译准确性

| 项 | 内容 |
|----|------|
| **前置条件** | 应用含 SourceMap（abc 文件含 debug 信息） |
| **操作步骤** | 1. `StartCpuProfilerForFile`；2. 运行负载 3s；3. `StopCpuProfilerForFile`；4. 解析 `.cpuprofile` 中热点函数的 `lineNumber` / `columnNumber` |
| **预期结果** | 热点行列号映射回原始 TS/ETS 源码位置；映射缺失不崩 |
| **生成对象验证** | `.cpuprofile` 中热点 node 的 `lineNumber` / `columnNumber` 对应源码中实际函数定义位置；非 -1（映射成功） |
| **验证方法** | 将 `lineNumber`/`columnNumber` 与源码对比；映射缺失时 `lineNumber=-1` 不崩 |

#### TC-C-10: GC 期采样跳过栈走

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. `StartCpuProfilerForFile`；2. 运行高频分配负载触发 GC（持续创建大对象）；3. 采样期间观察 GC 是否跳过栈走；4. `StopCpuProfilerForFile` |
| **预期结果** | GC 期间 `GetGcState()=true` 时跳过栈走（空样本或标记 GC 状态）；GC 后恢复采样；不崩 |
| **生成对象验证** | `.cpuprofile` 中 GC 时间段样本可能为空或标记 RunningState=GC；GC 后有正常栈帧 |
| **验证方法** | 检查样本时间段与 GC 日志对齐；GC 期间样本缺失或标记正确 |

#### TC-C-11: 负采样间隔

| 项 | 内容 |
|----|------|
| **前置条件** | CDP 客户端已连接 |
| **操作步骤** | 1. 发送 `Profiler.setSamplingInterval({interval:-1})`；2. `Profiler.start`；3. 等待 3s；4. `Profiler.stop` |
| **预期结果** | CDP 路径下游 `DFXJSNApi::SetCpuSamplingInterval` 拦截 `interval<0`；不挂死；采样以默认间隔运行或拒绝启动 |
| **生成对象验证** | `.cpuprofile` 正常生成（使用默认间隔）或启动失败返回错误 |
| **验证方法** | 进程不挂死；`.cpuprofile` 可正常生成或返回错误码 |

#### TC-C-15: AnyTime 反复启停

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. 循环 20 次：`StartCpuProfilerForFile` → 运行负载 500ms → `StopCpuProfilerForFile`；2. 每次用不同文件名 |
| **预期结果** | 每次产出有效 `.cpuprofile`；旧 Profiler 不泄漏；句柄/RSS 不增长；`/data/local/tmp` 不满 |
| **生成对象验证** | 20 个 `.cpuprofile` 文件各自非空且可 JSON.parse；总文件数受控 |
| **验证方法** | RSS 稳定；文件句柄不泄漏；20 个文件均可解析 |

#### TC-C-17: 析构竞态

| 项 | 内容 |
|----|------|
| **前置条件** | ASan 构建 |
| **操作步骤** | 1. 启动 Worker + `StartCpuProfilerForInfo`；2. 不 Stop 直接 `Worker.terminate()` |
| **预期结果** | ASan 无 UAF；不 std::terminate |
| **生成对象验证** | 无 `.cpuprofile` 输出（ForInfo 模式） |
| **验证方法** | ASan 日志无 UAF 报告；进程不崩溃 |

#### TC-C-18: CPU + Heap 同时运行

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. `StartCpuProfilerForFile`；2. 运行高频分配负载；3. 调用 `hidebug.dumpJsHeapData('heap')`；4. 继续运行 2s；5. `StopCpuProfilerForFile` |
| **预期结果** | fork heap dump 前 `pthread_sigmask` 屏蔽 SIGPROF；不死锁；不串栈；`.cpuprofile` 和 `.heapsnapshot` 都正常生成 |
| **生成对象验证** | `.cpuprofile`：dump 时间段无空样本或标记正确；`.heapsnapshot`：可 JSON.parse；含 `snapshot/nodes/edges/strings` |
| **验证方法** | 两个文件各自解析成功；CPU profile 中无 heap dump 的 fork 帧 |

---

## 4. Heap Profiler 测试设计

### 4.1 堆快照 Dump 测试

| 编号 | 测试点 | 测试类型 | 优先级 |
|------|--------|----------|--------|
| H-01 | JSON dump（fork 异步） | 功能 | P0 |
| H-02 | rawheap dump（二进制） | 功能 | P0 |
| H-03 | rawheap 翻译产出验证 | 功能 | P0 |
| H-04 | trim level V1 vs V2 对比 | 功能 | P1 |
| H-05 | sync dump（同步阻塞） | 功能 | P1 |
| H-06 | 进程级 dump（processDump=true） | 功能 | P1 |
| H-07 | 反复 dump >5 次（LRU 逐出） | 功能 | P1 |
| H-08 | `.heapsnapshot` JSON 结构完整性 | 功能 | P0 |
| H-09 | NodeId 稳定性（跨 dump） | 功能 | P1 |
| H-10 | 混合 dump（JS+ETS + XREF 边） | 功能 | P1 |
| H-11 | CDP `takeHeapSnapshot` | 功能 | P0 |
| H-12 | OOM 自动 dump | 功能 | P0 |
| H-13 | 预防性 dump（ThresholdReached） | 功能 | P1 |
| H-14 | SharedGC OOM dump | 功能 | P1 |
| H-15 | 内存泄漏检测（lastException 拘留） | 功能 | P1 |
| H-16 | Handle 泄漏检测（Local/Global） | 功能 | P1 |
| H-17 | 文件名后缀约定 | 边界 | P2 |
| H-18 | 文件名带路径分隔符 | 边界 | P2 |
| H-19 | 磁盘满 dump | 边界 | P1 |
| H-20 | 大堆 dump（100万+对象） | 性能 | P1 |

#### TC-H-01: JSON dump（fork 异步）

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动，沙箱可写 |
| **操作步骤** | 1. 分配一批对象（创建 1000 个 Object 实例）；2. `hidebug.dumpJsHeapData('test_heap')`；3. 等待 Promise resolve |
| **预期结果** | 生成 `{sandbox}/files/test_heap.heapsnapshot`；主进程不阻塞（fork 异步）；文件可 JSON.parse |
| **生成对象验证** | `.heapsnapshot` JSON 结构：含 `snapshot.meta`（`node_fields`/`node_types`/`edge_fields`/`edge_types`）、`snapshot.node_count`（>0）、`snapshot.edge_count`（>0）、`nodes[]`（扁平整数数组）、`edges[]`（扁平整数数组）、`strings[]`（字符串数组）；`node_count` 与实际 nodes 数组长度一致 |
| **验证方法** | `JSON.parse` 成功；`snapshot.node_count > 0`；`len(nodes) == node_count * len(node_fields)`；`len(edges) == edge_count * len(edge_fields)`；`strings` 数组非空 |

#### TC-H-02: rawheap dump（二进制）

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. 分配一批对象；2. `hidebug.dumpJsRawHeapData(true, true)` |
| **预期结果** | 生成 `.rawheap` 文件（二进制）；非空；路径在沙箱 `/files/` |
| **生成对象验证** | `.rawheap` 文件：首字节含 magic header；含版本号；文件大小 > 0；非 JSON 格式（二进制） |
| **验证方法** | 文件大小 > 0；`xxd` 查看前 16 字节含 magic + version；非 ASCII 可读 |

#### TC-H-03: rawheap 翻译产出验证

| 项 | 内容 |
|----|------|
| **前置条件** | 已生成 `.rawheap` 文件；`rawheap_translator` 工具可用 |
| **操作步骤** | 1. 执行 `rawheap_translator input.rawheap output.heapsnapshot`；2. `JSON.parse` 翻译产出 |
| **预期结果** | 生成 `.heapsnapshot` JSON 文件；含 `snapshot/nodes/edges/strings` |
| **生成对象验证** | 翻译后 `.heapsnapshot` 结构同 TC-H-01 验证；`node_count`、`edge_count` 与 rawheap 中 NodeCount/EdgeCount 一致 |
| **验证方法** | `JSON.parse` 成功；node_count 与 rawheap header 中记录一致 |

#### TC-H-04: trim level V1 vs V2 对比

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. `hidebug.setJsRawHeapTrimLevel(1)` → `dumpJsRawHeapData(true,true)` → `raw_v1.rawheap`；2. `hidebug.setJsRawHeapTrimLevel(2)` → `dumpJsRawHeapData(true,true)` → `raw_v2.rawheap`；3. 对比文件大小 |
| **预期结果** | V2 ≤ V1（地址 ID 压缩到 4 字节） |
| **生成对象验证** | `size(raw_v2) <= size(raw_v1)`；两者翻译后 node_count 一致（内容等价） |
| **验证方法** | `ls -l` 对比文件大小；两者翻译后 JSON node_count 一致 |

#### TC-H-08: `.heapsnapshot` JSON 结构完整性

| 项 | 内容 |
|----|------|
| **前置条件** | 已生成 `.heapsnapshot` 文件 |
| **操作步骤** | 对 `.heapsnapshot` 文件做结构化验证 |
| **预期结果** | JSON 结构完整符合 Chrome Heap Snapshot 格式 |
| **生成对象验证** | **顶层字段**：`snapshot`（对象）、`nodes`（数组）、`edges`（数组）、`strings`（数组）；**snapshot 子字段**：`meta`（对象，含 `node_fields`/`node_types`/`edge_fields`/`edge_types`/`trace_function_infos`/`trace_tree`/`sample_fields`/`sample_types`）、`node_count`（正整数）、`edge_count`（正整数）、`trace_function_count`（非负整数）；**nodes 数组**：扁平整数，长度 = `node_count × len(node_fields)`；**edges 数组**：扁平整数，长度 = `edge_count × len(edge_fields)`；**strings 数组**：字符串数组，所有 `name` 字段索引 < `len(strings)`；**node_types** 含 `object`/`array`/`string`/`code`/`closure` 等类型 |
| **验证方法** | JSON Schema 校验；索引范围检查；类型枚举检查 |

#### TC-H-09: NodeId 稳定性

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动，分配一批持久对象（存入全局变量） |
| **操作步骤** | 1. `hidebug.dumpJsHeapData('dump1')`；2. 运行 GC + 分配更多对象（触发 Young GC 和可能的 Old GC）；3. `hidebug.dumpJsHeapData('dump2')`；4. 解析两个 `.heapsnapshot`，找出同地址对象的 NodeId |
| **预期结果** | 同对象跨 2 次 dump 的 NodeId 不变（GC compact 后地址变但 ID 不变） |
| **生成对象验证** | 两个 `.heapsnapshot` 中，相同对象类型 + 相同名称的全局对象，其 `id` 字段值一致 |
| **验证方法** | 从 `nodes` 数组中提取 `type=object` 且 `name` 为特定全局变量名的节点；对比两次 dump 中该节点的 `id` |

#### TC-H-10: 混合 dump（JS+ETS + XREF 边）

| 项 | 内容 |
|----|------|
| **前置条件** | `ark_js_hybrid=true` 构建；应用含 JS 和 ETS 互操作代码 |
| **操作步骤** | 1. 分配 JS 和 ETS 对象（含互操作引用）；2. `DumpHeapSnapshot(stream, {languageEnv=HYBRID})` |
| **预期结果** | 两堆都 dump；XREF 边双向连接两堆；Sendable 标记正确 |
| **生成对象验证** | `.heapsnapshot` 中含 JS 堆节点和 ETS 堆节点；XREF 边 `edge_type` 含跨堆引用类型；两端节点 id 互引 |
| **验证方法** | 检查 `edge_types` 中含 XREF 类型；遍历 XREF 边两端节点分属不同堆 |

#### TC-H-11: CDP `takeHeapSnapshot`

| 项 | 内容 |
|----|------|
| **前置条件** | CDP 客户端已连接 |
| **操作步骤** | 1. 发送 `HeapProfiler.takeHeapSnapshot`；2. 等待 `addHeapSnapshotChunk` 通知 |
| **预期结果** | 流式返回 `addHeapSnapshotChunk` 通知；拼接后为完整 JSON |
| **生成对象验证** | CDP 通知中 `chunk` 字段为 JSON 片段；拼接所有 chunk 后可 `JSON.parse`；结构同 TC-H-08 |
| **验证方法** | 收集所有 `addHeapSnapshotChunk` 通知；拼接后 `JSON.parse` 成功 |

#### TC-H-12: OOM 自动 dump

| 项 | 内容 |
|----|------|
| **前置条件** | `ENABLE_DUMP_IN_FAULTLOG` 编译开关开启 |
| **操作步骤** | 1. 持续分配大对象到内存耗尽；2. 观察 OOM 触发 |
| **预期结果** | 触发 `DumpHeapSnapshotForOOM`；fork dump 异步产出；主进程不阻塞；进程终止后 FaultLogger 目录有 dump 文件 |
| **生成对象验证** | `/data/log/faultlog/` 下有 `.heapsnapshot` 或 `.rawheap` 文件；文件可解析；`TryStartOOMDump` 防重（不重复 dump） |
| **验证方法** | FaultLogger 目录有 dump 文件；文件非空；`JSON.parse` 或 `rawheap_translator` 可解析 |

#### TC-H-19: 磁盘满 dump

| 项 | 内容 |
|----|------|
| **前置条件** | 可写入 `/data` 分区 |
| **操作步骤** | 1. `dd if=/dev/zero of=/data/local/tmp/fill bs=1M` 填满磁盘；2. `hidebug.dumpJsRawHeapData(true, true)` |
| **预期结果** | 不报虚假成功；明确报失败或文件截断可检测 |
| **生成对象验证** | `.rawheap` 文件为空或截断；hidebug 不应 resolve OK（当前已知缺陷：`WriteBinBlock` 返回 false 被丢弃 → 虚假成功） |
| **验证方法** | 检查 `.rawheap` 文件大小为 0 或远小于预期；hidebug 应明确报失败（当前可能虚假成功，需验证是否有文件完整性检查） |

### 4.2 实时跟踪测试

| 编号 | 测试点 | 测试类型 | 优先级 |
|------|--------|----------|--------|
| HT-01 | CDP `startTrackingHeapObjects` | 功能 | P0 |
| HT-02 | CDP `stopTrackingHeapObjects` | 功能 | P0 |
| HT-03 | `HeapStatsUpdate` 通知推送 | 功能 | P1 |
| HT-04 | `LastSeenObjectId` 通知 | 功能 | P1 |
| HT-05 | `AllocationEvent` 回调 | 功能 | P1 |
| HT-06 | `MoveEvent` 回调（GC compact 后 ID 不变） | 功能 | P1 |
| HT-07 | start→stop→start 循环（uv_timer 生命周期） | 稳定性 | P0 |
| HT-08 | HeapTracker 采样线程 vs GC 线程竞争 | 稳定性 | P0 |

#### TC-HT-01: CDP `startTrackingHeapObjects`

| 项 | 内容 |
|----|------|
| **前置条件** | CDP 客户端已连接 |
| **操作步骤** | 1. 发送 `HeapProfiler.startTrackingHeapObjects`；2. 分配对象 3s；3. 发送 `HeapProfiler.stopTrackingHeapObjects` |
| **预期结果** | 跟踪期间收到 `heapStatsUpdate` 通知；stop 时收到最终快照 chunk |
| **生成对象验证** | CDP 通知 `heapStatsUpdate` 含 `stats` 数组（`[index, count, size]` 三元组）；最终快照 chunk 拼接后为完整 JSON |
| **验证方法** | 收到 `heapStatsUpdate` 通知；`stats` 数组非空；最终快照可 `JSON.parse` |

#### TC-HT-07: start→stop→start 循环（uv_timer UB）

| 项 | 内容 |
|----|------|
| **前置条件** | CDP 客户端已连接 |
| **操作步骤** | 1. 循环 10 次：`startTrackingHeapObjects` → 分配 500ms → `stopTrackingHeapObjects` |
| **预期结果** | `uv_timer` 不二次 init；不泄漏 handle；不 UAF/UB |
| **生成对象验证** | 每轮 stop 时收到最终快照 chunk；每轮 chunk 可 `JSON.parse` |
| **验证方法** | 进程不崩溃；UBSan 无 UB 报告；RSS 不增长 |

### 4.3 堆采样测试

| 编号 | 测试点 | 测试类型 | 优先级 |
|------|--------|----------|--------|
| HS-01 | CDP `startSampling` | 功能 | P0 |
| HS-02 | CDP `stopSampling` 返回 `SamplingHeapProfile` | 功能 | P0 |
| HS-03 | CDP `getSamplingProfile` | 功能 | P1 |
| HS-04 | 采样树结构验证 | 功能 | P0 |
| HS-05 | SharedHeap 多线程分配采样 | 稳定性 | P0 |
| HS-06 | `ImplementSampling` 多线程 data race（TSan） | 稳定性 | P0 |

#### TC-HS-01: CDP `startSampling`

| 项 | 内容 |
|----|------|
| **前置条件** | CDP 客户端已连接 |
| **操作步骤** | 1. 发送 `HeapProfiler.startSampling({samplingInterval:4096})`；2. 分配对象 3s（不同大小）；3. 发送 `HeapProfiler.stopSampling` |
| **预期结果** | `stopSampling` 返回 `SamplingHeapProfile` 对象 |
| **生成对象验证** | CDP 响应含 `profile` 对象；`profile.head` 含 `callFrame`（`functionName`/`scriptId`/`url`/`lineNumber`/`columnNumber`）；`profile.head.children` 非空；`profile.samples[]` 含 `sampleId`/`nodeId`/`timestamp` |
| **验证方法** | `profile.head.callFrame.functionName` 非空；`samples[]` 非空；`nodeId` 引用在树中存在 |

#### TC-HS-04: 采样树结构验证

| 项 | 内容 |
|----|------|
| **前置条件** | 已获取 `SamplingHeapProfile` |
| **操作步骤** | 对采样树做结构化验证 |
| **预期结果** | 树结构完整 |
| **生成对象验证** | `head` 为根节点；每个节点含 `callFrame`（含 `functionName`/`scriptId`/`url`/`lineNumber`/`columnNumber`）、`selfSize`（非负）、`children`（数组）、`id`（正整数）；叶子节点 `children` 为空；`samples[]` 每元素含 `ordinal`/`sampleId`/`nodeId`/`timestamp`；`nodeId` 在树中存在 |
| **验证方法** | 递归遍历树检查所有 `nodeId` 可达；`samples[].nodeId` 在树中存在 |

---

## 5. hidebug API 测试设计

### 5.1 测试点清单

| 编号 | 测试点 | 测试类型 | 优先级 |
|------|--------|----------|--------|
| HB-01 | `dumpJsHeapData(name)` 生成 `.heapsnapshot` | 功能 | P0 |
| HB-02 | `dumpJsRawHeapData(isFork, isFullGC)` 生成 `.rawheap` | 功能 | P0 |
| HB-03 | `dumpJsRawHeapData(true, true, true)` 进程级返回数组 | 功能 | P0 |
| HB-04 | `setJsRawHeapTrimLevel(1)` / `getJsRawHeapTrimLevel()` | 功能 | P1 |
| HB-05 | `setJsRawHeapTrimLevel(2)` / `getJsRawHeapTrimLevel()` | 功能 | P1 |
| HB-06 | `dumpJsHeapDataSync(name)` 同步阻塞 | 功能 | P1 |
| HB-07 | trim level 不立即生效（下次 dump 才用新 level） | 边界 | P2 |
| HB-08 | 文件名不带后缀自动补 `.heapsnapshot` | 边界 | P2 |
| HB-09 | 文件名带路径分隔符被拒绝 | 边界 | P2 |
| HB-10 | `dumpJsRawHeapData(false, false)` 同步模式阻塞主进程 | 功能 | P1 |
| HB-11 | 磁盘满 + `dumpJsRawHeapData` 虚假成功验证 | 边界 | P1 |
| HB-12 | MAX_HPROF=5 LRU 逐出 | 功能 | P1 |
| HB-13 | `dumpJsHeapData` 返回 Promise | 功能 | P0 |
| HB-14 | `dumpJsRawHeapData` 返回文件路径字符串 | 功能 | P0 |

### 5.2 测试用例

#### TC-HB-01: `dumpJsHeapData(name)` 生成 `.heapsnapshot`

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动；`import hidebug from '@ohos.hidebug'` |
| **操作步骤** | 1. 创建一批对象（100 个 `{name:'obj'+i, value:i}`）；2. `await hidebug.dumpJsHeapData('my_heap')` |
| **预期结果** | Promise resolve；生成 `{sandbox}/files/my_heap.heapsnapshot` |
| **生成对象验证** | 文件存在且非空；`JSON.parse` 成功；`snapshot.node_count > 0`；`strings[]` 中含 `'Object'`、`'my_heap'` 或创建的对象属性名；`nodes[]` 中含 `type=object` 节点 |
| **验证方法** | `fs.accessSync` 确认文件存在；`JSON.parse` 成功；从 `nodes` 中提取 object 类型节点验证属性名 |

#### TC-HB-02: `dumpJsRawHeapData(isFork, isFullGC)` 生成 `.rawheap`

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. 创建一批对象；2. `const path = await hidebug.dumpJsRawHeapData(true, true)` |
| **预期结果** | Promise resolve 返回文件路径字符串；生成 `.rawheap` |
| **生成对象验证** | 返回值为字符串（文件路径）；文件存在且非空；非 JSON 格式（二进制）；首字节含 magic header |
| **验证方法** | `typeof path === 'string'`；`fs.accessSync(path)` 成功；文件大小 > 0；`xxd` 查看 magic |

#### TC-HB-03: `dumpJsRawHeapData(true, true, true)` 进程级

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动，含多 Worker |
| **操作步骤** | 1. 启动 3 个 Worker 各分配对象；2. `const paths = await hidebug.dumpJsRawHeapData(true, true, true)` |
| **预期结果** | 返回数组（每元素对应一个 Worker 的 `.rawheap` 路径）；数组长度 >= 1 |
| **生成对象验证** | `Array.isArray(paths)` 为 true；每个路径文件存在且非空；各 `.rawheap` 翻译后 `node_count` 不同 |
| **验证方法** | `Array.isArray(paths)`；遍历每个路径 `fs.accessSync` 成功；`rawheap_translator` 翻译成功 |

#### TC-HB-06: `dumpJsHeapDataSync(name)` 同步阻塞

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. 在主线程调用 `hidebug.dumpJsHeapDataSync('sync_heap')`；2. 观察 UI 是否卡死 |
| **预期结果** | 同步序列化阻塞主进程；UI 短暂卡死为预期；产出有效 `.heapsnapshot` |
| **生成对象验证** | `.heapsnapshot` 文件存在且可 `JSON.parse`；结构同 TC-H-08 |
| **验证方法** | UI 卡死为预期（同步模式）；文件可解析 |

#### TC-HB-12: MAX_HPROF=5 LRU 逐出

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. 连续 `dumpJsHeapData('h0')` ~ `dumpJsHeapData('h6')`（7 次） |
| **预期结果** | 最多保留 5 个 `.heapsnapshot` 文件；旧文件 LRU 逐出 |
| **生成对象验证** | 沙箱 `/files/` 下 `.heapsnapshot` 文件数 <= 5；最早生成的文件被逐出 |
| **验证方法** | 列出 `/files/*.heapsnapshot` 文件数 <= 5 |

---

## 6. hidumper 命令测试设计

### 6.1 命令格式

```
hidumper --mem-jsheap pid [-T tid] [--gc] [--leakobj] [--raw] [--clean] [--single]
```

| 参数 | 说明 |
|------|------|
| `pid` | 目标进程 ID |
| `-T tid` | 指定线程 ID |
| `--gc` | dump 前触发 GC |
| `--leakobj` | 仅 dump 疑似泄漏对象 |
| `--raw` | 输出 rawheap 格式（二进制） |
| `--clean` | 清理之前的 dump 缓存 |
| `--single` | 单线程模式 dump |

### 6.2 测试点清单

| 编号 | 测试点 | 测试类型 | 优先级 |
|------|--------|----------|--------|
| HD-01 | `hidumper --mem-jsheap {pid}` 基本 heap dump | 功能 | P0 |
| HD-02 | `hidumper --mem-jsheap {pid} --raw` rawheap 格式 | 功能 | P0 |
| HD-03 | `hidumper --mem-jsheap {pid} --gc` dump 前触发 GC | 功能 | P0 |
| HD-04 | `hidumper --mem-jsheap {pid} --leakobj` 泄漏对象 dump | 功能 | P0 |
| HD-05 | `hidumper --mem-jsheap {pid} -T {tid}` 指定线程 | 功能 | P1 |
| HD-06 | `hidumper --mem-jsheap {pid} --clean` 清理缓存 | 功能 | P1 |
| HD-07 | `hidumper --mem-jsheap {pid} --single` 单线程模式 | 功能 | P1 |
| HD-08 | `--gc + --leakobj` 组合 | 组合 | P1 |
| HD-09 | `--raw + --single` 组合 | 组合 | P1 |
| HD-10 | 无效 pid（不存在/非应用进程） | 边界 | P1 |
| HD-11 | 无效 tid（不存在） | 边界 | P2 |
| HD-12 | 权限不足（非 root/非系统进程） | 边界 | P1 |
| HD-13 | `--leakobj` 对象内容验证（重点） | 功能 | P0 |
| HD-14 | `--gc` 前后堆对象数量对比 | 功能 | P0 |
| HD-15 | `--leakobj` 泄漏对象路径引用链验证（重点） | 功能 | P0 |

### 6.3 测试用例

#### TC-HD-01: 基本 heap dump

| 项 | 内容 |
|----|------|
| **前置条件** | 目标应用已启动；获取 pid（`hidumper -s 1908` 或 `ps` 查询） |
| **操作步骤** | 1. `hidumper --mem-jsheap {pid}` |
| **预期结果** | 生成 `.heapsnapshot` 文件；控制台输出 dump 路径 |
| **生成对象验证** | `.heapsnapshot` 文件存在且非空；`JSON.parse` 成功；`snapshot.node_count > 0`；`nodes[]` 含 `type=object`/`array`/`string` 节点；`strings[]` 非空 |
| **验证方法** | `JSON.parse` 成功；node_count > 0；检查 node_types 含常见类型 |

#### TC-HD-02: rawheap 格式

| 项 | 内容 |
|----|------|
| **前置条件** | 目标应用已启动 |
| **操作步骤** | 1. `hidumper --mem-jsheap {pid} --raw` |
| **预期结果** | 生成 `.rawheap` 文件（二进制） |
| **生成对象验证** | 文件存在且非空；非 JSON 格式；含 magic header + version；用 `rawheap_translator` 翻译后可得到 `.heapsnapshot` |
| **验证方法** | `xxd` 查看 magic；`rawheap_translator` 翻译成功；翻译后 JSON 可 parse |

#### TC-HD-03: dump 前触发 GC

| 项 | 内容 |
|----|------|
| **前置条件** | 目标应用已启动；应用已分配大量临时对象 |
| **操作步骤** | 1. 记录当前堆对象数量（通过 `hidumper --mem-jsheap {pid}` 获取 baseline `node_count`）；2. 分配 10000 个临时对象（不保存引用）；3. `hidumper --mem-jsheap {pid} --gc`（dump 前触发 Full GC） |
| **预期结果** | `--gc` 触发 GC 回收临时对象；dump 出的 `node_count` 不包含已回收的临时对象 |
| **生成对象验证** | `.heapsnapshot` 的 `snapshot.node_count` < baseline + 10000（GC 回收了临时对象）；`nodes[]` 中不含临时对象 |
| **验证方法** | 对比 `--gc` 和不带 `--gc` 的 `node_count`；`--gc` 版本 `node_count` 显著更小 |

#### TC-HD-04: 泄漏对象 dump

| 项 | 内容 |
|----|------|
| **前置条件** | 目标应用已启动；应用存在内存泄漏（持有不再使用的对象引用） |
| **操作步骤** | 1. 在应用中构造泄漏场景（全局数组持续 push 对象但不 pop）；2. `hidumper --mem-jsheap {pid} --leakobj` |
| **预期结果** | dump 出的 `.heapsnapshot` 仅含疑似泄漏对象（或标记泄漏对象） |
| **生成对象验证** | `.heapsnapshot` 中含泄漏对象节点；泄漏对象 `self_size` > 0；泄漏对象有 GC 根到该对象的引用路径 |
| **验证方法** | 从 `nodes[]` 中找到泄漏对象节点；从 GC 根遍历 `edges[]` 确认引用链可达 |

#### TC-HD-13: `--leakobj` 对象内容验证（重点）

| 项 | 内容 |
|----|------|
| **前置条件** | 目标应用已启动；应用有以下泄漏场景：1) 全局变量持有大数组不释放；2) 闭包捕获大对象不释放；3) `lastException_` 拘留 Error 对象 |
| **操作步骤** | 1. 构造 3 种泄漏场景；2. `hidumper --mem-jsheap {pid} --leakobj`；3. 解析生成的 `.heapsnapshot` |
| **预期结果** | `.heapsnapshot` 中泄漏对象被标记或仅含泄漏对象 |
| **生成对象验证** | **重点检查生成的对象**：1) 全局数组泄漏：`nodes[]` 中含 `type=array` 节点，`self_size` 较大，`name` 为数组变量名；GC 根 → global 对象 → 该数组 有引用链；2) 闭包泄漏：`nodes[]` 中含 `type=closure` 或 `type=object` 节点被闭包 context 引用；`edges[]` 中有 `edge_type=closure` 指向该对象；3) `lastException_` 拘留：`nodes[]` 中含 `type=object` 且 `name` 含 `Error` 的节点；GC 根直接引用该 Error 对象（`lastException_` 作为 GC 根） |
| **验证方法** | 从 `nodes[]` 提取泄漏对象（按 type/name/self_size 筛选）；从 GC 根（`type=synthetic`，`name=(root)`）遍历 `edges[]` 到达泄漏对象；确认引用链存在 |

#### TC-HD-14: `--gc` 前后堆对象数量对比（重点）

| 项 | 内容 |
|----|------|
| **前置条件** | 目标应用已启动 |
| **操作步骤** | 1. `hidumper --mem-jsheap {pid}` → `before_gc.heapsnapshot`；2. 分配 50000 个临时对象（不保存引用）；3. `hidumper --mem-jsheap {pid} --gc` → `after_gc.heapsnapshot`；4. 对比两个快照的 `node_count` 和 `edge_count` |
| **预期结果** | `after_gc` 的 `node_count` ≈ `before_gc` 的 `node_count`（GC 回收了 50000 个临时对象） |
| **生成对象验证** | **重点检查生成的对象数量**：`before_gc.snapshot.node_count` ≈ `after_gc.snapshot.node_count`（差异 < 1000）；`after_gc` 中不包含 50000 个临时对象（验证 `strings[]` 中不含临时对象属性名） |
| **验证方法** | 对比两文件 `snapshot.node_count`；差异在合理范围（< 1000） |

#### TC-HD-15: `--leakobj` 泄漏对象路径引用链验证（重点）

| 项 | 内容 |
|----|------|
| **前置条件** | 目标应用已启动；构造多层引用链泄漏（global → holder → array → 1000 个大对象） |
| **操作步骤** | 1. 构造泄漏链：`globalThis.leakHolder = { data: new Array(1000).fill(new Array(10000)) }`；2. `hidumper --mem-jsheap {pid} --leakobj`；3. 解析 `.heapsnapshot` |
| **预期结果** | `.heapsnapshot` 中可追溯从 GC 根到泄漏对象的完整引用链 |
| **生成对象验证** | **重点检查引用链**：从 `nodes[]` 中找到 `(root)` 节点（`type=synthetic`）；沿 `edges[]` 遍历 → 找到 `globalThis` 对象 → 找到 `leakHolder` 对象（`name=leakHolder`）→ 找到 `data` 数组 → 找到 1000 个子数组节点；每层引用链的 `edge_type` 和 `name_or_index` 正确 |
| **验证方法** | 编写图遍历脚本：从 root 节点出发 BFS/DFS 遍历 `edges[]`；确认可达 `leakHolder` → `data` → 子数组 |

---

## 7. 跨模块交互测试

### 7.1 测试点清单

| 编号 | 测试点 | 交互模块 | 优先级 |
|------|--------|----------|--------|
| X-01 | CPU + Heap 同时运行 | CPU Profiler ↔ HeapProfiler | P0 |
| X-02 | 调试 PAUSED + takeHeapSnapshot | Debugger ↔ HeapProfiler | P0 |
| X-03 | 调试 PAUSED + SIGPROF | Debugger ↔ CPU Profiler | P0 |
| X-04 | OOM + SIGPROF fork 信号互斥 | Crash ↔ CPU Profiler ↔ HeapProfiler | P0 |
| X-05 | CDP tracking 循环 + uv_timer | HeapProfiler ↔ libuv | P0 |
| X-06 | NAPI 栈重建 + 并发 GC | CPU Profiler ↔ GC | P0 |
| X-07 | 混合栈采样 + AOT 文件并发卸载 | CPU Profiler ↔ AOT | P1 |
| X-08 | crash 逃生 + boot loop | Crash ↔ HeapProfiler | P1 |
| X-09 | taihe 绑定对象堆遍历 | HeapProfiler ↔ taihe | P1 |
| X-10 | SourceMap 翻译 + rawheap_translator | SourceMap ↔ HeapProfiler | P1 |

### 7.2 测试用例

#### TC-X-01: CPU + Heap 同时运行

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. `StartCpuProfilerForFile(vm, '/data/local/tmp/cpu.cpuprofile')`；2. 运行高频分配负载；3. `hidebug.dumpJsHeapData('heap')`；4. 继续运行 2s；5. `StopCpuProfilerForFile(vm)` |
| **预期结果** | fork heap dump 前 `pthread_sigmask` 屏蔽 SIGPROF；不死锁；不串栈；`.cpuprofile` 和 `.heapsnapshot` 都正常 |
| **生成对象验证** | `.cpuprofile`：dump 时间段无空样本或标记正确（无 fork 帧）；`.heapsnapshot`：可 `JSON.parse`；`node_count > 0` |
| **验证方法** | 两文件各自解析成功；CPU profile 中无 heap dump fork 帧 |

#### TC-X-02: 调试 PAUSED + takeHeapSnapshot

| 项 | 内容 |
|----|------|
| **前置条件** | CDP 客户端已连接；调试器已 enable |
| **操作步骤** | 1. 设断点并命中（PAUSED）；2. 发送 `HeapProfiler.takeHeapSnapshot`；3. 等待完成；4. `Debugger.resume` |
| **预期结果** | PAUSED 期间 dump 走 fork 子进程；调试帧不应出现在子进程序列化栈中；不阻塞调试 |
| **生成对象验证** | `.heapsnapshot` 的 `nodes[]` 中不应包含调试器帧（`callFrame` 不含 Inspector/Debugger 函数名） |
| **验证方法** | 遍历 `nodes[]` 检查 `name` 不含 `Inspector`/`Debugger`/`Dispatcher` |

#### TC-X-04: OOM + SIGPROF fork 信号互斥

| 项 | 内容 |
|----|------|
| **前置条件** | CPU Profiler 正在运行（`StartCpuProfilerForInfo`） |
| **操作步骤** | 1. 持续分配大对象到 OOM；2. OOM 触发 `DumpHeapSnapshotForOOM` |
| **预期结果** | OOM dump fork 前 `pthread_sigmask` 屏蔽 SIGPROF；不死锁；不二次崩溃；fork 与 SIGPROF 信号互斥 |
| **生成对象验证** | FaultLogger 目录有 dump 文件；文件非空 |
| **验证方法** | 进程不因 SIGPROF + fork 信号冲突而死锁；dump 文件存在 |

---

## 8. 稳定性测试

### 8.1 测试点清单

| 编号 | 测试点 | 关注指标 | 优先级 |
|------|--------|----------|--------|
| S-01 | 24h 周期 dump 长跑 | `/data/local/tmp` 不满；文件数受控；RSS 不增 | P0 |
| S-02 | 72h 持续分配 + Worker 抖动 + OOM 逼近 | 堆 RSS/GC 频率/SharedHeap 增长稳定 | P0 |
| S-03 | fork OOM dump 反复触发 | fork 不失败；子进程不自身 OOM；不双重 fork | P0 |
| S-04 | 大堆 dump（100万+对象 rawheap） | <300s 超时；不 WaitProcess SIGKILL | P1 |
| S-05 | Handle 检测并发（多 Worker + Handle 检测） | deque 不崩；TSan 无竞争 | P1 |
| S-06 | `lastException_` 累积（长时反复 throw+catch） | Error 对象不无限堆积 | P1 |
| S-07 | global-ref 长跑（进程级跟踪 + 持续 dump） | ref 表不无界增长 | P1 |
| S-08 | 混合两堆暂停（长时 hybrid dump） | 两堆 SuspendAll 不死锁 | P1 |
| S-09 | Sticky CMS 误回收（长跑并发标记） | 无误回收→无 UAF；snapshot 地址有效 | P1 |
| S-10 | 磁盘满 dump | 不报虚假成功；明确报失败 | P1 |
| S-11 | CDP tracking 循环（start→stop→start） | uv_timer 不二次 init；不泄漏 handle | P0 |
| S-12 | HeapTracker 采样线程竞争（TSan） | 采样线程 vs GC 线程 data race | P0 |
| S-13 | HeapSampling 多线程分配（TSan） | ImplementSampling data race | P0 |
| S-14 | CPU Profiler 100μs 信号风暴长跑 | 不丢栈；不与 GC 信号冲突 | P1 |
| S-15 | CPU Profiler AnyTime 反复启停 0→20 | 旧 Profiler 不泄漏；句柄/RSS 不增 | P1 |
| S-16 | Worker 抖动 100+（SharedHeap 不膨胀） | SharedGC 触发；共享堆回落 | P1 |
| S-17 | SuspendAll 卡死（长时 native 循环） | 重试上限后 FATAL abort，不致系统挂起 | P1 |
| S-18 | 内存压力 fork（OOM 边缘 dump） | fork 不失败；子进程不 OOM | P1 |
| S-19 | 写屏障并发（SATB/CMC 长时并发） | 屏障顺序正确→不丢引用/不误回收 | P1 |

### 8.2 测试用例

#### TC-S-01: 24h 周期 dump 长跑

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动；磁盘空间充足 |
| **操作步骤** | 1. 每 60s 执行一次 dump（轮换使用 `hidebug.dumpJsHeapData` / `dumpJsRawHeapData` / CDP `takeHeapSnapshot`）；2. 持续 24h |
| **预期结果** | `/data/local/tmp` 不满；`.heapsnapshot`/`.rawheap` 文件数受控（MAX_HPROF=5 LRU）；进程 RSS 不持续增长；无 jscrash/cppcrash |
| **生成对象验证** | 每次产出的 `.heapsnapshot`/`.rawheap` 均可解析；文件数 <= 5（LRU 逐出） |
| **验证方法** | 定期检查文件数 <= 5；`cat /proc/{pid}/status` 监控 RSS 稳定 |

#### TC-S-03: fork OOM dump 反复触发

| 项 | 内容 |
|----|------|
| **前置条件** | 应用已启动 |
| **操作步骤** | 1. 分配大对象到 OOM 边缘（~95% 内存上限）；2. 触发 OOM dump；3. 如果进程未终止，恢复分配；4. 重复 5 次 |
| **预期结果** | `TryStartOOMDump` 防重（首次 dump 后不重复）；fork 不失败（或安全降级）；子进程不自身 OOM；不双重 fork |
| **生成对象验证** | FaultLogger 目录最多 1 个 dump 文件（防重） |
| **验证方法** | 检查 FaultLogger 目录文件数；`TryStartOOMDump` 日志确认防重 |

#### TC-S-12: HeapTracker 采样线程竞争（TSan）

| 项 | 内容 |
|----|------|
| **前置条件** | TSan 构建 |
| **操作步骤** | 1. CDP `startTrackingHeapObjects`；2. 高频分配对象触发 `AllocationEvent`/`MoveEvent`；3. 持续 10s；4. `stopTrackingHeapObjects` |
| **预期结果** | TSan 检测采样线程（`HeapTrackerSample::Run` 无锁读 `snapshot_`）与 GC 线程（`AllocationEvent`/`MoveEvent` 持 `mutex_` 写 `snapshot_`）的 data race |
| **生成对象验证** | 最终快照 chunk 可 `JSON.parse`（即使有 race） |
| **验证方法** | TSan 日志含 `data race` 报告；涉及 `HeapTrackerSample::Run` 和 `HeapProfiler::AllocationEvent` |

---

## 9. 安全/健壮性测试

### 9.1 测试点清单

| 编号 | 测试点 | 测试类型 | 优先级 |
|------|--------|----------|--------|
| SEC-01 | CDP `setSamplingInterval(-1)` 负间隔 | 边界 | P1 |
| SEC-02 | CDP `stopSampling` without `startSampling` | 边界 | P2 |
| SEC-03 | 空 `.cpuprofile` 文件路径 | 边界 | P1 |
| SEC-04 | 超长文件路径（> PATH_MAX） | 边界 | P1 |
| SEC-05 | 不存在目录的文件路径 | 边界 | P1 |
| SEC-06 | Stream 负 size（`WriteChunk(data, -1)`） | 边界 | P1 |
| SEC-07 | `AddHeapSnapshotChunk` 负 size | 边界 | P1 |
| SEC-08 | BinaryWriter 对齐（ARM32 SIGBUS） | 边界 | P1 |
| SEC-09 | `pthread_create` 失败（`ulimit -u` 限制） | 资源 | P2 |
| SEC-10 | 文件句柄泄漏（`pthread_create` 失败路径） | 资源 | P2 |
| SEC-11 | SIGPROF handler 非安全函数调用 | 安全 | P1 |
| SEC-12 | `CheckFileName` 无目录白名单 | 安全 | P2 |

---

## 10. 静态模式（ArkTS-Sta）专项测试

### 10.1 测试点清单

| 编号 | 测试点 | 测试类型 | 优先级 |
|------|--------|----------|--------|
| STA-01 | 静态 Inspector WebSocket 连接 | 功能 | P1 |
| STA-02 | 静态 CPU 采样（`Sampler` 类） | 功能 | P1 |
| STA-03 | 静态 Heap Dump（`HeapDump` 类） | 功能 | P1 |
| STA-04 | 静态 `ProfilerStart` / `ProfilerStop` | 功能 | P1 |
| STA-05 | 静态 `HeapProfilerTakeSnapshot` | 功能 | P1 |
| STA-06 | 静态 `ProfilerSetSamplingInterval` | 功能 | P2 |
| STA-07 | 静态 VM 死亡守卫（采样中 VM 销毁） | 稳定性 | P1 |
| STA-08 | 静态采样间隔验证 | 功能 | P2 |
| STA-09 | 静态 `profileInfoBuffer_` 序列化 | 功能 | P2 |

---

## 11. 生成对象完整性验证矩阵

> **核心验证表**：所有 profiler 功能生成的对象必须通过以下完整性检查。

### 11.1 `.cpuprofile` 完整性检查项

| 检查项 | 检查内容 | 通过标准 |
|--------|----------|----------|
| JSON 可解析 | `JSON.parse` 不抛异常 | 成功 |
| 顶层字段完整 | `nodes`/`samples`/`startTime`/`endTime`/`timeDeltas` | 全部存在 |
| nodes 非空 | `len(nodes) > 0` | true |
| samples 非空 | `len(samples) > 0` | true |
| timeDeltas 长度 | `len(timeDeltas) == len(samples)` | true |
| node id 唯一 | 所有 `node.id` 无重复 | true |
| children 引用完整 | 所有 `children[]` 中的 id 在 nodes 中存在 | true |
| callFrame 完整 | 每个 node 的 `callFrame` 含 `functionName`/`scriptId`/`url`/`lineNumber`/`columnNumber` | true |
| hitCount 非负 | 所有 `node.hitCount >= 0` | true |
| startTime < endTime | 时间戳逻辑正确 | true |
| 热点函数存在 | 至少 1 个 `node.hitCount > 0` | true |
| SourceMap 映射 | 热点函数 `lineNumber`/`columnNumber` 非 -1（映射成功） | true（映射缺失时 -1 不崩） |

### 11.2 `.heapsnapshot` 完整性检查项

| 检查项 | 检查内容 | 通过标准 |
|--------|----------|----------|
| JSON 可解析 | `JSON.parse` 不抛异常 | 成功 |
| 顶层字段完整 | `snapshot`/`nodes`/`edges`/`strings` | 全部存在 |
| snapshot.meta 完整 | `node_fields`/`node_types`/`edge_fields`/`edge_types` | 全部存在 |
| node_count 正确 | `snapshot.node_count == len(nodes) / len(node_fields)` | true |
| edge_count 正确 | `snapshot.edge_count == len(edges) / len(edge_fields)` | true |
| node_count > 0 | 有节点 | true |
| edge_count > 0 | 有边 | true |
| strings 非空 | `len(strings) > 0` | true |
| name 索引有效 | 所有 nodes 中 `name` 字段值 < `len(strings)` | true |
| edge to_node 有效 | 所有 edges 中 `to_node` 值指向有效 node 偏移 | true |
| node 类型合法 | nodes 中 `type` 字段在 `node_types` 枚举中 | true |
| 含 object 类型 | `nodes` 中至少 1 个 `type=object` 节点 | true |
| 含 synthetic root | `nodes` 中含 `type=synthetic` 且 `name=(root)` 的根节点 | true |
| GC 根可达 | 从根节点 BFS 可达所有节点（或大部分） | true |
| NodeId 正整数 | 所有 `id` 字段为正整数且唯一 | true |

### 11.3 `.rawheap` 完整性检查项

| 检查项 | 检查内容 | 通过标准 |
|--------|----------|----------|
| 文件非空 | `size > 0` | true |
| magic header | 首字节含 magic number | true |
| version 有效 | 版本号合法（V1 或 V2） | true |
| NodeCount > 0 | 节点数 > 0 | true |
| 翻译可执行 | `rawheap_translator` 不报错 | 成功 |
| 翻译后 JSON 可解析 | 翻译产出 `.heapsnapshot` 可 `JSON.parse` | 成功 |
| 翻译后 node_count 一致 | 翻译后 `snapshot.node_count` 与 rawheap header 中 NodeCount 一致 | true |
| V2 ≤ V1 | 同条件 V2 文件大小 <= V1 | true |

### 11.4 CDP `SamplingHeapProfile` 完整性检查项

| 检查项 | 检查内容 | 通过标准 |
|--------|----------|----------|
| profile 存在 | CDP 响应含 `profile` 对象 | true |
| head 存在 | `profile.head` 含 `callFrame` | true |
| callFrame 完整 | `functionName`/`scriptId`/`url`/`lineNumber`/`columnNumber` | 全部存在 |
| children 非空 | `profile.head.children` 至少 1 个子节点 | true |
| samples 非空 | `profile.samples` 数组非空 | true |
| nodeId 引用有效 | 所有 `samples[].nodeId` 在树中存在 | true |
| selfSize 非负 | 所有节点 `selfSize >= 0` | true |
| 树无环 | BFS 遍历无环 | true |

### 11.5 CDP `HeapStatsUpdate` 通知检查项

| 检查项 | 检查内容 | 通过标准 |
|--------|----------|----------|
| stats 数组格式 | `[index, count, size]` 三元组 | true |
| 非空 | `stats` 数组长度 > 0 | true |
| index 非负 | 所有 `index >= 0` | true |
| count 非负 | 所有 `count >= 0` | true |
| size 非负 | 所有 `size >= 0` | true |

---

## 12. 测试环境与工具

### 12.1 构建开关矩阵

| 测试类别 | 构建开关 | 用途 |
|----------|----------|------|
| 功能测试 | release build | 常规验证 |
| 稳定性测试 | release build | 长跑验证 |
| UAF 检测 | ASan (`-fsanitize=address`) | 析构竞态、Sticky CMS 误回收 |
| Data Race 检测 | TSan (`-fsanitize=thread`) | HeapTracker/HeapSampling 并发、CPU Profiler TOCTOU |
| UB 检测 | UBSan (`-fsanitize=undefined`) | uv_timer 二次 init、unsigned underflow |
| 对齐检测 | UBSan (`-fsanitize=alignment`) | BinaryWriter reinterpret_cast 对齐 |
| 混合堆测试 | `ark_js_hybrid=true` | HybridHeapSnapshotTest、RawHeapFormatContractTest |

### 12.2 工具依赖

| 工具 | 用途 |
|------|------|
| `rawheap_translator` | 离线翻译 `.rawheap` → `.heapsnapshot` |
| `llvm-symbolizer` / `addr2line` | native 栈符号化 |
| `hilog` / `hiview` | faultlog 解析与读取 |
| `cat /proc/{pid}/status` | RSS 监控（长跑测试） |
| `ulimit -n` / `ulimit -u` | 文件句柄/线程数限制（故障注入） |
| `dd if=/dev/zero` | 磁盘满注入 |
| `hidumper` | heap dump 命令行工具 |
| CDP 客户端（DevTools / 自定义脚本） | CDP 协议交互 |
| JSON Schema 校验器 | `.cpuprofile`/`.heapsnapshot` 格式验证 |

### 12.3 路径与权限

| 路径 | 用途 | 权限 |
|------|------|------|
| `/data/log/faultlog/` | OOM dump 落盘 | 系统权限 |
| `/data/local/tmp/` | `.cpuprofile` / OOM dump | 临时输出 |
| 沙箱 `/files/` | `.heapsnapshot` / `.rawheap`（hidebug） | 应用沙箱 |
| 沙箱 `/files/escape_*` | 逃生文件 | 应用沙箱 |

---

## 13. 测试通过标准

| 维度 | 通过标准 |
|------|---------|
| 进程状态 | 不崩溃 / 不挂死 / 不二次崩溃 |
| 数据完整性 | dump 文件可解析；栈完整；NodeId 稳定 |
| 生成对象完整性 | 通过 §11 完整性检查矩阵全部检查项 |
| 性能指标 | RSS 不增长；大堆 dump <300s；不超 MAX_NODE_COUNT |
| 静态检测 | ASan 无 UAF；TSan 无 data race；UBSan 无 UB |
| 日志特征 | faultlog 分类正确；无非预期 FATAL；escape 文件正确 |
| hidumper 对象 | `--leakobj` 产出含泄漏对象引用链；`--gc` 前后 node_count 对比合理 |

---

## 附录 A: 已知缺陷与回归验证映射

| 缺陷编号 | 严重性 | 描述 | 关联测试用例 |
|----------|--------|------|-------------|
| CP-01 | Critical | SIGPROF handler 释放锁后使用 profiler/generator，析构竞态致 UAF | TC-C-17 |
| HP-01 | Critical | HeapTrackerSample::Run 无锁访问 snapshot，与 GC 线程数据竞争 | TC-S-12 |
| HP-02 | Critical | HeapSampling::ImplementSampling 多线程分配无锁数据竞争 | TC-S-13, TC-HS-05 |
| CP-02 | High | 信号处理函数调用非 async-signal-safe 函数 | TC-C-16 |
| HP-03 | High | DumpHeapSnapshotForOOM 在 OOM 路径分配内存/fork | TC-H-12, TC-S-03 |
| HP-04 | High | fork-during-GC 子进程堆状态不一致 | TC-H-12 |
| HP-07 | High | uv_timer_t handle_ 生命周期：析构竞态 + 二次初始化 UB | TC-HT-07 |
| CP-04 | Medium | StartCpuProfilerForFile 在 pthread_create 失败路径泄漏文件句柄 | TC-SEC-10 |
| CP-05 | Medium | CheckFileName 无目录白名单；SetCpuSamplingInterval 无范围校验 | TC-C-11, TC-SEC-03~05 |
| HP-05 | Medium | BinaryWriter reinterpret_cast 写入未对齐地址 | TC-SEC-08 |
| HP-06 | Medium | Stream::WriteChunk 无 size/data 校验 | TC-SEC-06 |
| HP-08 | Medium | AddHeapSnapshotChunk 负 size 致 resize 巨分配 | TC-SEC-07 |
| TC-01 | Low | ProfilerImpl 无 Start/Stop 状态机 | TC-C-12, TC-SEC-02 |

## 附录 B: hidumper `--leakobj` 生成对象深度验证模板

```javascript
// 解析 .heapsnapshot 验证 --leakobj 生成的泄漏对象
const fs = require('fs');
const snapshot = JSON.parse(fs.readFileSync('leakobj.heapsnapshot', 'utf8'));

// 1. 提取节点
const nodeFields = snapshot.snapshot.meta.node_fields;
const nodeSize = nodeFields.length;
const nodes = snapshot.nodes;
const strings = snapshot.strings;

// 2. 构建 node 索引 → 节点信息映射
function getNode(index) {
    const offset = index * nodeSize;
    const node = {};
    nodeFields.forEach((field, i) => {
        if (field === 'type') {
            node.type = snapshot.snapshot.meta.node_types[0][nodes[offset + i]];
        } else if (field === 'name') {
            node.name = strings[nodes[offset + i]];
        } else {
            node[field] = nodes[offset + i];
        }
    });
    return node;
}

// 3. 找到根节点 (type=synthetic, name=(root))
const rootIndex = nodes.findIndex((v, i) => 
    i % nodeSize === 0 && 
    strings[v] === '(root)'
);

// 4. BFS 遍历引用链
function bfs(startIndex) {
    const visited = new Set();
    const queue = [{index: startIndex, path: []}];
    const leakPaths = [];
    while (queue.length > 0) {
        const {index, path} = queue.shift();
        if (visited.has(index)) continue;
        visited.add(index);
        const node = getNode(index);
        const newPath = [...path, node];
        
        // 检查是否为泄漏对象（self_size > 阈值 且 type=object/array）
        if (node.self_size > 10000 && (node.type === 'object' || node.type === 'array')) {
            leakPaths.push(newPath);
        }
        
        // 遍历边
        const edgeStart = node.edge_index;
        const edgeEnd = (index + 1 < nodes.length / nodeSize) 
            ? getNode(index + 1).edge_index 
            : snapshot.edges.length;
        // ... 遍历 edges 找到子节点 ...
    }
    return leakPaths;
}

// 5. 验证泄漏对象引用链
const leakPaths = bfs(rootIndex / nodeSize);
console.log(`Found ${leakPaths.length} leak paths`);
leakPaths.forEach((path, i) => {
    console.log(`Leak ${i}: ${path.map(n => `${n.type}:${n.name}(${n.self_size})`).join(' → ')}`);
});
```

## 附录 C: 测试用例编号索引

| 编号前缀 | 功能域 | 用例数 |
|----------|--------|--------|
| TC-L-* | Launch | 12 |
| TC-C-* | CPU Profiler | 20 |
| TC-H-* | Heap Profiler Dump | 20 |
| TC-HT-* | Heap Profiler Tracking | 8 |
| TC-HS-* | Heap Profiler Sampling | 6 |
| TC-HB-* | hidebug API | 14 |
| TC-HD-* | hidumper 命令 | 15 |
| TC-X-* | 跨模块交互 | 10 |
| TC-S-* | 稳定性 | 19 |
| TC-SEC-* | 安全/健壮性 | 12 |
| TC-STA-* | 静态模式 | 9 |
| **合计** | | **145** |
