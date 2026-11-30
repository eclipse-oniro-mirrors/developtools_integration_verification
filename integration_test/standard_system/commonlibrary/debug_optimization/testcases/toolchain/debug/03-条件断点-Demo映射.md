# 03 条件断点 ↔ DebugTestDemo / Hypium 映射

> 设计文档：`docs/03-条件断点-测试设计.md`（73 点）  
> 自动化脚本：`test_conditional_breakpoint_verify.py`（**A01–A08、B01–B05**）  
> 工程：本仓库 `DebugTestDemo`（对齐设计中的 `loopWithCounter` 语义，未单独 `debug-evaluate-test` 仓）

---

## 1. Demo 场景与 UI

| UI 按钮 | `DebugScenarios` 方法 | 循环 | `@breakpoint` | 用途 |
|---------|----------------------|------|---------------|------|
| **条件断点循环** | `scenarioLoopWithCounter()` | `i` 0..99 | `03-A loop body` | 长循环：A01/A02/A08、后续 B/C… |
| **条件断点短循环** | `scenarioLoopWithCounterShort()` | `i` 0..9 | `03-A-short loop body` | 短循环：A03–A07（避免 100 次 pause） |
| **条件断点算术循环** | `scenarioLoopWithArithmetic()` | `i` 0..24，`squared` | `03-B-arith loop body` | B02 |
| **条件断点字符串循环** | `scenarioLoopWithStringCondition()` | 5 个水果名 | `03-B-string loop body` | B04、B05 |

入口：`Index.ets`、`BreakpointPage.ets`（与 `test_breakpoint_hit_verify` 相同，Hypium 用 `click_scenario_button` 文本匹配）。

行号：`aw/debug_startup.py` → `resolve_scenario_lines()` 键 **`cond_loop`** / **`cond_loop_short`** / **`cond_arith`** / **`cond_string`**（0-based CDP，优先编译产物 `DebugScenarios.ts`）。

条件字符串：设备端 `condition` 须为 **base64 ABC**（与 IDE 一致）。自动化在 `aw/cond_breakpoint.py` 用 SDK `es2abc --debugger-evaluate-expression --base64Output` 编译；源码表达式仍写 `i==50` 等紧凑形式（勿用 `i == 50` 带空格）。

---

## 2. A 维度 — 设计点 vs 脚本 Step

| 设计 # | 条件（CDP `condition`） | 按钮 | 预期 pause 次数 | 脚本 Step |
|--------|-------------------------|------|-----------------|-----------|
| A01 | `i == 50` | 条件断点循环 | **1** | `03-A01` |
| A02 | `i == 999` | 条件断点循环 | **0** | `03-A02` |
| A03 | `true` | 条件断点短循环 | **10** | `03-A03` |
| A04 | `false` | 条件断点短循环 | **0** | `03-A04` |
| A05 | `i` | 条件断点短循环 | **9**（跳过 i=0） | `03-A05` |
| A06 | `0` | 条件断点短循环 | **0** | `03-A06` |
| A07 | 无 vs `i == 5` | 条件断点短循环 | **10** vs **1** | `03-A07` |
| A08 | `i == 50` + resume | 条件断点循环 | 1 次后不再停 | `03-A08` |

## 2b. B 维度 — 设计点 vs 脚本 Step（B01–B05）

| 设计 # | 条件 | 按钮 | 预期 pause | Step |
|--------|------|------|------------|------|
| B01 | `i == 25` | 条件断点循环 | 1 | `03-B01` |
| B02 | `squared > 200` | 条件断点算术循环 | 10（i=15..24） | `03-B02` |
| B03 | `i > 40 && i < 45` | 条件断点循环 | 4 | `03-B03` |
| B04 | `item == 'cherry'` | 条件断点字符串循环 | 1 | `03-B04` |
| B05 | `item.length > 5` | 条件断点字符串循环 | 3 | `03-B05` |

**已实现自动化：13 / 73（A8 + B5）**；**仍缺 60**（B06–B12、C–H、Poly）。

---

## 3. 后续扩展路线图（建议）

| 维度 | 设计点数 | 建议 Demo 方法（待加） | 脚本阶段 |
|------|---------|------------------------|----------|
| B 类型条件 | 12 | `loopWithStringCondition`、`loopWithEnum`… | `test_conditional_breakpoint_verify` B01+ |
| C 运算符 | 11 | 复用长循环 + 不同 condition | 同脚本 `_b_phase_*` |
| D 作用域 | 9 | 在 `testLocalScope` 等行设条件 | 与 02 场景共用行号 |
| E 循环 | 10 | `nestedLoop`、`recursiveFunction` | 新 scenario |
| F 错误 | 10 | `throw` 条件、非法 condition | F03 期望 set 失败 |
| G 多断点 | 6 | 同行双 condition | 扩展 A07 模式 |
| H 稳定性 | 8 | Worker：`EvalWorkerEntry` 或 `DebugWorker` | `test_worker_verify` 或本脚本 |
| Poly | 1 | `evalPolymorphism` 循环 | 与 02 工程对齐后加 |

---

## 4. 运行与合入注意

1. **重建 HAP**：改 `DebugScenarios.ets` 后须编译并更新 `resource/hap/debugtestdemo.hap`（及 baseline zip，若进 MR）。
2. **单测**：
   ```powershell
   cd debug_optimization
   python main.py run -l test_conditional_breakpoint_verify -sn <device_sn>
   ```
3. **debug-full 列表**：已追加到 `hypium_stability.py` 的 `DEBUG_FULL_15`（实为 **16** 个脚本）；跑前须重建 HAP。

---

## 5. 与旧对照表关系

`用例与设计文档对照.md` 中「条件断点 0/73」将在 B–H 落地后分批更新；当前以本文 **8/73**（仅 A）为准。