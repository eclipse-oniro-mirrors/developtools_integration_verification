# 热重载面板与用例（HotreloadTestDemo）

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
| `A01` | 基本函数体修改 | return 1 → return 2 | `A01: f01()=1` | `A01: f01()=2` | replace |
| `A02` | 函数逻辑修改 | return x → return x * 2 | `A02: f02(3)=3` | `A02: f02(3)=6` | replace |
| `A03` | 局部变量修改 | 新增 let temp = x + 1 并 return temp | `A03: f03(3)=3` | `A03: f03(3)=4` | replace |
| `A04` | 表达式修改 | a + b → a * b | `A04: f04(2,5)=7` | `A04: f04(2,5)=10` | replace |
| `A05` | 控制流修改 | if (x > 0) 返回 x → switch 分支（x ≤ 0 返回 x * 2） | `A05: f05(-3)=0` | `A05: f05(-3)=-6` | replace |
| `A06` | 连续两次热重载同一函数 | 第一次 return 1 → 2；第二次重复加载同一补丁 | `A06: f06()=1` | `A06: f06()=2` | replace |
| `A07` | 新增独立函数 | 新增 fNew07()，返回 42 | `A07: fNew07(): 未定义` | `A07: fNew07()=42` | replace |
| `A08` | 删除已有函数 | 删除 fOld08()（原返回 7） | `A08: fOld08()=7` | `A08: fOld08 已删除（调用安全降级）` | replace |
| `A09` | 新增函数后调用 | 新增 fNew09() 后调用，返回 99 | `A09: fNew09(): 未定义` | `A09: fNew09()=99` | replace |
| `A10` | 删除函数后调用 | 删除 fOld10()（原返回 13）后调用 | `A10: fOld10()=13` | `A10: fOld10 已删除（ReferenceError 降级）` | replace |
| `A11` | 全局变量初始值修改 | let count = 0 → let count = 100 | `A11: count=0` | `A11: count=100` | replace |
| `A12` | 全局变量当前值保留 | 运行中 count=50，热重载后重置为初始值 100 | `A12: count=50（运行中改过）` | `A12: count=100（热重载后重置）` | replace |
| `A13` | 新增全局变量 | 新增 let newVar = 42 | `A13: newVar: 未定义` | `A13: newVar=42` | replace |
| `A14` | 模块顶层语句修改 | 顶层 console.log("v1") → console.log("v2") | `A14: 顶层输出 "v1"` | `A14: 顶层输出 "v2"` | replace |
| `C01` | 实例方法修改 | 实例方法 foo() return 1 → 2 | `C01: foo()=1` | `C01: foo()=2` | replace |
| `C02` | 静态方法修改 | 静态方法 bar() return 1 → 2 | `C02: bar()=1` | `C02: bar()=2` | replace |
| `C03` | 构造器修改 | constructor this.v = n → this.v = n * 2 | `C03: new C(3).val=3` | `C03: new C(3).val=6` | replace |
| `C04` | getter/setter 修改 | get val() return this.v → this.v * 2 | `C04: new C(5).val=5` | `C04: new C(5).val=10` | replace |
| `C05` | @Builder 方法修改 | @Builder buildContent() Text("v1") → Text("v2") | `C05: buildContent: "v1"` | `C05: buildContent: "v2"` | replace |
| `C06` | IMM8 vs IMM16 字节码 | 类方法常量池槽位 IMM8 → IMM16 | `C06: foo6()=1（IMM8 槽位）` | `C06: foo6()=2（IMM16 槽位）` | replace |
| `C07` | 新增字段 | 字段只有 x → 新增 y | `C07: 实例字段只有 x` | `C07: 实例字段有 x, y` | replace |
| `C08` | 删除字段 | 删除字段 y | `C08: 实例字段有 x, y` | `C08: y 已删除（旧实例仍保留 y）` | replace |
| `C09` | 修改类继承关系 | class A extends B → extends C（编译侧 ClassStructureChanged 拒绝） | `C09: A extends B 正常` | `C09: A extends B 正常` | keep |
| `C10` | 修改接口实现 | implements IB → implements IC（编译侧拒绝） | `C10: A implements IB 正常` | `C10: A implements IB 正常` | keep |
| `C11` | 新增类 | 新增 class NewClass | `C11: NewClass: 未定义` | `C11: NewClass 可实例化` | replace |
| `C12` | 删除类 | 删除 class OldClass | `C12: OldClass 可实例化` | `C12: OldClass 已删除` | replace |
| `D01` | @State 修改 | @State count = 0 → 100 | `D01: 状态 count=0` | `D01: 状态 count=100（UI 刷新）` | replace |
| `D02` | @Builder 修改 | @Builder content() Text("v1") → Text("v2") | `D02: Text("v1")` | `D02: Text("v2")` | replace |
| `D03` | @Extend 修改 | @Extend(Text) fontSize 16 → 22 | `D03: fontSize=16` | `D03: fontSize=22` | replace |
| `D04` | @Prop 修改 | @Prop value = "a" → "b" | `D04: Prop value="a"` | `D04: Prop value="b"` | replace |
| `D05` | @Link 修改 | @Link 绑定值 1 → 2 | `D05: Link 值=1` | `D05: Link 值=2` | replace |
| `D06` | @Watch 修改 | @Watch 回调：记录旧值 → 记录新值 | `D06: Watch 回调: 记录旧值` | `D06: Watch 回调: 记录新值` | replace |
| `D07` | @Provide/@Consume 修改 | @Provide 值 0 → 100 | `D07: Consume 收到=0` | `D07: Consume 收到=100` | replace |
| `D08` | @Component 参数修改 | @Component 参数 decoration 默认 → 圆角 8 | `D08: decoration 默认` | `D08: decoration 圆角 8（有限支持）` | replace |
| `D09` | backgroundColor 修改 | backgroundColor '#FFFF0000' → '#FF008000' | `D09: #FFFF0000` | `D09: #FF008000` | replace |
| `D10` | Text 内容修改 | Text 内容 'Click Me' → 'Click Me v2' | `D10: Text 内容 "Click Me"` | `D10: Text 内容 "Click Me v2"` | replace |
| `D11` | 已访问页面热重载 | 访问 Page2 → 回 Page1 → 热重载 Page2 标题 v1 → v2 | `D11: Page2 标题 "v1"` | `D11: Page2 标题 "v2"` | replace |
| `D13` | 未访问页面热重载 | 未访问 Page3 → 热重载其内容 v1 → v2 | `D13: Page3 内容 "v1"（未访问）` | `D13: Page3 内容 "v2"` | replace |
| `D14` | 页面结构修改 | 新增/删除 @Entry 或 @Component | `D14: 页面结构: 单 @Component` | `D14: 结构已变更（匹配可能失败）` | replace |
| `N01` | 函数体修改 | 函数体 return x → return x * x | `N01: f(3)=3` | `N01: f(3)=9` | replace |
| `N02` | 局部变量修改 | 局部变量 let a = 1 → a = 2 | `N02: f(3)=4` | `N02: f(3)=5` | replace |
| `N03` | 表达式修改 | a + b → a * b | `N03: f(2,5)=7` | `N03: f(2,5)=10` | replace |
| `N04` | 新增函数 | 新增 fN04()，返回 88 | `N04: fN04(): 未定义` | `N04: fN04()=88` | replace |
| `N05` | 删除函数 | 删除 fN05()（原返回 21） | `N05: fN05()=21` | `N05: fN05 已删除（调用报 ReferenceError）` | replace |
| `N06` | 新增局部类型 | 函数内新增局部 class Point | `N06: 局部类型: 未定义` | `N06: 局部类型 Point 可创建（有限支持）` | replace |
| `N07` | 全局变量修改 | 模块级变量 g = 0 → g = 10 | `N07: g=0` | `N07: g=10` | replace |
| `N08` | @Builder/@State 修改 | @Builder / @State 内容修改 | `N08: @Builder/@State 默认` | `N08: @Builder/@State 修改后 UI 更新` | replace |

## 五、流程与错误处理用例（16 条）

| 编号 | 测试点 | 修改内容 | 断言 |
|---|---|---|---|
| 编号 | 测试点 | 修改内容 | 断言 |
|---|---|---|---|
| `E03` | HAR+HSP 同时热重载 | 两个模块 .hqf 同时推送加载 | 进程存活 + 面板仍显示 `A01: f01()=1` |
| `E04` | 动态 import 热重载 | dynamic import() 模块修改 | 同上 |
| `E09` | 新增 import | 新增 import 后方法匹配可能失败 | 同上 |
| `E10` | 删除 import | 删除 import 后引用可能未定义 | 同上 |
| `H01` | LoadPatch 基本流程 | `bm quickfix -a -f patch.hqf -d` 加载成功 | A01 变为 `A01: f01()=2` |
| `H05` | LoadPatch 内存缓冲加载 | IDE 内存缓冲直传 | 进程存活 + 面板仍可读 |
| `H06` | LoadPatch cold patch 路径 | base 常量池未缓存 | A01 变为 `A01: f01()=2` |
| `H09` | UnloadPatch 后方法恢复 | 加载 -> UnloadPatch -> 恢复 base | 进程存活 + 面板语义保持 v1 |
| `H10` | UnloadPatch 后全局变量恢复 | 加载 -> UnloadPatch -> 变量恢复 | 同上 |
| `H11` | LoadPatchIfNeeded 基本流程 | 文件第一次访问且有补丁 | A01 变为 `A01: f01()=2` |
| `H12` | LoadPatchIfNeeded 无补丁 | 有补丁目录但当前文件无补丁 | A01 保持 `A01: f01()=1` |
| `H14` | CheckAndGetPatch 冷重载入口 | 冷重载模式返回 patch 方法 | 进程存活 + 面板仍可读 |
| `J09` | 补丁方法抛异常 | 补丁方法 throw -> 异常归因 true | 进程不崩，面板仍可交互 |
| `J01` | 补丁已加载（重复加载被拒） | 已加载补丁 -> 再次 LoadPatch | 第一次成功；第二次被 `PATCH_HAS_LOADED` 拒绝，值保持 `A01: f01()=2` |
| `J03` | base 文件未执行 | 未启动应用 -> LoadPatch | 被 `FILE_NOT_EXECUTED` 拒绝；随后启动，值仍是 `A01: f01()=1` |
| `J04` | 文件未找到 | 补丁路径不存在 | 被 `FILE_NOT_FOUND` 拒绝；应用存活，值不变 |

## 六、生成与校验

以下命令统一在工作目录 `debug_optimization`（仓库根，不是工程子目录）执行，路径都写全：

```powershell
cd <仓库根>\debug_optimization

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
cd <仓库根>\debug_optimization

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
cd <仓库根>\debug_optimization
python main.py run -l "test_hot_reloadA01Verify;test_hot_reloadA02Verify" -sn <sn>
# 报告：reports/<timestamp>/summary_report.html
```

全量（63 条，按编号顺序拼 `;`）需要先重出 hqf，否则 `replace` 类用例会在“补丁后语义值”一步失败。

## 九、已知边界

- `C09`（类继承）、`C10`（接口实现）：修改类结构会被编译侧 `ClassStructureChanged` 拒绝，主补丁不改这两行，用例只校验“值不变 + 进程存活”。
- `J02`（补丁未加载）：CLI 没有可靠的卸载入口，未纳自动化；`J01` 用“连续加载两次”真实触发 `PATCH_HAS_LOADED`，`J03` 用“未启动应用加载”触发 `FILE_NOT_EXECUTED`，`J04` 用不存在的路径触发 `FILE_NOT_FOUND`。
- `A07/A09/A13/N04`（新增符号）、`A08/A10/N05`（删除符号）、`C11/C12`（新增/删除类）：语义值写成“未定义 / 已删除 / 可实例化”等，具体错误表现以 docs/12 的预期结果为准。
