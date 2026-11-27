# 热重载面板与用例（HotreloadTestDemo）

本 README 与工程同目录（`resource/project/HotreloadTestDemo/README.md`）；用例按维度一个 module 一个测试文件，
平铺在 `testcases/toolchain/hotreload/`；面板真源在 `entry/src/main/ets/reload/HotreloadScenarios.ets`，
生成/校验/README 生成脚本在工程根（`_gen_hotreload_pages.py` / `_gen_hotreload_cases.py` / `_validate_cases.py` / `_gen_readme.py`），
全部由 `patch_src/patch_table.py` 这一份表驱动。

本工程已落用例 **64 点**（另有 4 点跨模块/import 因前置条件不具备标为 N/A），覆盖范围与未覆盖点见第一节；下文所有命令都在仓库根 `debug_optimization` 执行（python 路径按仓库根写全）。

## 一、未覆盖的测试点与未覆盖原因

设计文档 `docs/12-ArkTS冷热重载完整测试设计.md` 共 **182 点**，本工程已落用例 **64 点**，未覆盖 **118 点**（其中 E03/E04/E09/E10 在当前工程里明确标为 N/A，不做“同一断言重复 4 次”的假覆盖）。
未覆盖不是漏写，而是下面 5 类前置条件不具备（每一条都在本机命令或设备上验证过）：

| 缺的前置条件 | 因此无法覆盖的点 |
|---|---|
| 编译器热重载与补丁生成能力（热重载参数、补丁生成参数、符号表比对） | G01–G16、E11/E12、N09–N13 |
| ColdReload 入口（`bm quickfix` 只有 hotreload，冷重载要 IDE 会话触发） | B01–B10、F01–F08、J06 |
| 多模块依赖（只有一个入口模块，没有共享包与原生模块；也没有 dynamic import 与增删 import 的源码变体） | E01–E10、L-01–L-14 |
| 判据在 VM 内部（CallField/CodeEntry/ConstantPool/采样器、`methodInfos_` 等），UI 与 hilog 读不到 | I01–I14、H15/H16、K01–K16 |
| 需抛异常补丁、非 ESM bundle、发布构建或 IDE 手工操作 | J05、J08、J09–J12、H04、M01–M08 |

逐维度明细：

| 维度 | 设计点数 | 已覆盖 | 未覆盖点 | 未覆盖原因 |
|---|---|---|---|---|
| A 基本功能 | 14 | 14 | — | — |
| B 冷重载基本功能 | 10 | 0 | B01–B10 | 本机没有 ColdReload 入口：`bm quickfix -q` 只报 `type: hotreload`，冷重载要由 IDE 的 Cold Reload 会话生成冷补丁并重启应用，面板也没有冷重载观测点 |
| C 类修改 | 12 | 12 | — | — |
| D 页面UI与状态 | 14 | 13 | D12 | 要在“停留在 Page2 时”下发补丁、再断言当前路由未变；面板只有 `probe_open_page2` 跳转按钮和 `page2_title` 文本，没有可回读的“当前路由”标记，hypium 也无法跨补丁下发保持同一页面栈断言（需先加路由标记） |
| E 跨模块 | 12 | 0 | E01–E12 | 工程只有 entry 一个模块，没有 HAR/HSP/NAPI 子模块，做不出跨模块 hqf（E03）；全树没有一处 `dynamic import()`，也没有“新增/删除 import”的源码变体与对应补丁（E04/E09/E10），这三点的判据都在运行时方法匹配层，面板 A01 行与 hilog 都读不到；E05/E06 还需 `import *`、lazy import 写法，E11/E12 属 export 变更（只有编译侧校验能观测）；都要 IDE 另建模块工程并出包 |
| F 冷重载状态保留 | 8 | 0 | F01–F08 | 同 B：无 ColdReload 入口，且状态保留/重置都在“重启后”才可断言 |
| G 编译侧校验 | 16 | 0 | G01–G16 | 判断依据都在编译一侧：需要真正生成补丁字节码并与符号表比对、观察是否报错；仓库内没有对应的编译工具，命令行也调不出该构建任务（只提示任务不存在） |
| H 运行时补丁加载 | 16 | 12 | H03/H04/H15/H16 | H03 与 J03 同语义（base 文件未执行），由 J03 覆盖，不单列用例；H04 需 bundle（非 ESM）打包变体；H15/H16 要读 `CheckAndGetPatch` 返回 Hole 与模块懒执行，属 VM 内部结构，UI 与 hilog 都观测不到 |
| I 方法替换 | 14 | 0 | I01–I14 | 判据是 `CallField` / `CodeEntry` / `ConstantPool` / `AotCodeBit` / `FpDelta` / `ProfileTypeInfo` 这些 VM 内部字段，只能在运行时探针或调试器里读，面板与日志拿不到 |
| J 错误处理 | 12 | 5 | J05/J06/J08/J09/J10/J11/J12 | J05 同 H04（需非 ESM bundle）；J06 需 ColdReload 编译入口；J08 需 `CROSS_PLATFORM && !DEBUGGER` 的发布构建；J09–J12 需“抛异常补丁 + 真正的卸载”（详见第十二节），暂时不落用例 |
| K 稳定性 | 16 | 0 | K01–K16 | 需长跑（100/1000 次循环）+ RSS 采样 + VM 内部状态（`methodInfos_`、GlobalHandle、Worker 并发、CMC GC 模式）；`--repeat 30` 只是重复加载的近似，没有正式用例 |
| L 跨模块交互 | 14 | 0 | L-01–L-14 | 需要调试器、堆内存采样、中央处理器采样、模块加载器、提前编译与内联缓存等内部状态配合，属工具链与虚拟机内部观测场景，仓库内只有界面层的观测手段 |
| M DevEco Studio IDE | 8 | 0 | M01–M08 | 属 IDE 手工操作（点热重载按钮、看状态栏与 Output 面板、调试中热重载），自动化跑不了 |
| N 官网规格 | 16 | 8 | N09–N16 | 面板只覆盖 N-1“支持的修改类型”8 类；N-2“不支持的类型”要构造应被拒绝或静默不生效的补丁，靠编译侧报错或运行时静默失败体现，仍需 IDE 出对应变体包 |
| 合计 | 182 | 64 | 118 | — |

## 面板结构：首页按维度分类，二级页才是测试例

与 `DebugTestDemo` 对齐，面板分两级；维度名在界面上只用中文，不出现 A/C/D/N 这类编号字母：

| 页面 | 内容 | 元素 id |
|---|---|---|
| `pages/Index.ets`（首页） | 只列 4 个维度入口：基本功能 / 类修改 / 页面UI与状态 / 官网规格，每维一行标题 + 灰字说明 + “进入…（N 项）”按钮 | 入口按钮 `nav_<slug>` |
| `pages/BasicPage.ets` | 基本功能（A01–A14） | 页头 `page_basic`、行 `row_<编号>_btn` / `row_<编号>_val` |
| `pages/ClassPage.ets` | 类修改（C01–C12） | 页头 `page_class` |
| `pages/UiStatePage.ets` | 页面UI与状态（D01–D14，缺 D12） | 页头 `page_ui` |
| `pages/SpecPage.ets` | 官网规格（N01–N08） | 页头 `page_spec` |

slug 与维度页的对应关系写在 `HotreloadScenarios.moduleSlugOf / modulePageOf` 里（`A→basic`、`C→class`、
`D→ui`、`N→spec`）；首页入口 id 是 `nav_<slug>`，维度页页头 id 是 `page_<slug>`。页面上只展示中文维度名
（`moduleTitleOf`），编号字母仅用于元素 id 与用例归属，不出现在界面上。

H（LoadPatch 流程）、J（错误处理）两类不占面板行，观测点都是 `A01` 行，用例里统一 `UI_SLUG = 'basic'`，
在「基本功能」维度页上验证。E（跨模块与 import）在当前工程不具备前置条件，标为**未覆盖（N/A）**：
`test_hotreload_cross_module_verify` 只做一次真实热重载证明主补丁链路可用，并在日志里逐条声明
E03/E04/E09/E10 未覆盖，不对这四个编号产出任何断言。

### 为什么用例有 7 个 module、首页却只有 4 个入口

两者不是同一层概念：

| | 数量 | 说明 |
|---|---|---|
| 首页入口（UI 维度） | 4 | 面板上真正存在可点击行的维度：基本功能 A（14）/ 类修改 C（12）/ 页面UI与状态 D（13）/ 官网规格 N（8），合计 **47** |
| 测试 module | 7 | 用例组织单位 = 上面 4 个 + 跨模块 import E（4，N/A 未覆盖）/ LoadPatch 流程 H（12）/ 错误处理 J（5） |
| 测试点总数 | 64 | 面板 47 + 流程与异常 17（H12 + J5），另 4 点（E03/E04/E09/E10）标为 N/A 不计入 |

H/J 这 17 个点考察的是「补丁之外的流程动作」（`bm quickfix` 各加载路径、拒绝语义），
面板渲染不出这样的返回值——硬做成行只会退化成预置常量式假用例。因此它们**不设维度页、不占行**，
统一落在 `pages/BasicPage`，用 `A01`（`f01()` 返回值 `1 → 2`）作为“补丁是否生效”的观测窗口，
每个用例文件的 docstring 都写明了这一点。E 的 4 个点（HAR/HSP 同时热重载、动态 import、增删 import）
同样不设维度页，但因为工程里造不出真实场景，只在自己的用例里声明未覆盖，不再计入面板或流程统计。

流程类用例的断言不止于 UI 回读，还直接用设备侧的三条真实通道：
`bm quickfix` 的返回串、`hilog`（清缓冲后过滤 BMS/Quickfix 关键字，取真实 errcode 与 patchVersion）、
`faultlog`（本应用 jscrash/cppcrash 文件增量，证明拒绝/失败路径没有把进程搞崩）。

## 二、面板约定：一个测试点三行

`HotreloadScenarios.ets` 里每个测试点仍保持原来的三行 UI：

| 元素 | 内容 | 例子 |
|---|---|---|
| 按钮标题 | `<编号> <测试点名称>` | `A01 基本函数体修改` |
| 灰字说明 | `修改内容：<v1 → v2>` | `修改内容：return 1 → return 2` |
| 结果文本 | `<编号>: <语义值>`，**初始只显示「未执行（点击按钮求值）」** | 点击后 `A01: f01()=1` |

语义值**必须来自真实求值**：`A01: f01()=1`、`A02: f02(3)=3`、`C03: new C(3).val=3`。
面板初始化不对任何函数求值，点击按钮的瞬间才调用 `HotreloadScenarios.safeRowText(id)`，异常时把系统抛出的
原文（`TypeError: …` / `ReferenceError: …`）原样带回，不再用预置文案顶替。

新增/删除/改签名这类“符号存在性”测试点，一律走运行时查找：

| 入口 | 判定方式 | 用在 |
|---|---|---|
| `symbolText(name)` | 取类上的真实成员：是函数就**真的调用**；不存在就**真的发起调用**并把抛出的异常原文带出来；普通字段直接读值 | A07–A10、A13、C06、N04–N06 |
| `classText(name)` | 通过 `import * as SymbolTargets` 的命名空间对象查找类，`typeof` 判别真实存在性，存在就调用其静态方法 | C11/C12 |
| `instanceText07/08(field)` | `new` 一个真实实例后读实例字段，字段不存在时返回“未定义（字段不存在）” | C07/C08 |
| 直接读字段 | `countValue` / `countLive` / `a14TopLog` / `N07_G` | A11、A12、A14、N07 |

`patch_table.V2_TABLE` 对这些点的补丁行也是**真实代码**：`A07` 真的新增 `fNew07()`、`A08` 的 v2 行是一条注释
（`fOld08` 在源码里真的不存在）、`C07` 真的多出字段 `y`、`C11` 真的多出 `class NewClass`、`C12` 真的删掉
`class OldClass`。用例断言因此按“真实的缺失/存在状态”判定，而不是按预置字符串。

**UI 装饰器维度也是真实渲染 + 回读渲染态**（`D01`–`D10`、`C05`、`N08`）：

| 入口 | 真实被测声明 | 回读方式 |
|---|---|---|
| `D01` `@State` | `UiProbe.ets` 里 `@State count: number = 0;`，页面真的把它渲染成 `Text('被测 @State count=' + count)` | 组件 `aboutToAppear` 写 `ProbeStore.set('D01','状态 count=' + this.count)`，面板读 `storeText('D01')` |
| `D02` `@Builder` | `@State builderText` 作为 `@Builder` 渲染的文本源 | 同上，快照为 `Text("v1")` |
| `D03` `@Extend(Text)` | 真正声明 `@Extend(Text) function d03Size(size)` 并挂在 Text 上 | 快照记录传入的 `fontSize` |
| `D04` `@Prop` | `UiProbeChild` 声明 `@Prop propValue`，父组件用 `propSource` 传值 | 子组件 `aboutToAppear` 快照；改父值 → 子组件真收到新值 |
| `D05` `@Link` | 父 `@State linkValue` 绑定到子 `@Link linkValue`（双向） | 子组件快照 `Link 值=` |
| `D06` `@Watch` | `@State @Watch('onWatched') watched`，`aboutToAppear` 改值触发回调 | 回调里写快照 `Watch 回调: 0→新值` |
| `D07` `@Provide/@Consume` | 父 `@Provide('provideKey')`、子 `@Consume('provideKey')` | 子组件快照 `Consume 收到=` |
| `D08` `@Component` 参数 | `@State radius` 真的挂在 `Row().borderRadius(this.radius)` | 快照 `decoration 圆角=` |
| `D09` `backgroundColor` | `@State bgColor` 真的挂在 `Row().backgroundColor(this.bgColor)` | 快照颜色值，面板色块也用它 |
| `D10` `Text` 内容 | `@State textContent` 真的渲染成 `Text(...)` | 快照 `Text 内容 "..."` |
| `C05` `@Builder` 方法 | `ClassProbe.ets` 里的 `@Builder buildContent()` 渲染 `builderContent` | 只在「类修改」页渲染，快照 `buildContent: "..."` |
| `N08` `@Builder/@State` | `SpecProbe.ets` 里的 `@Builder specBuilder()` 渲染 `specContent` | 只在「官网规格」页渲染，快照 `@Builder/@State 内容="..."` |

面板 probe 只读 `ProbeStore`（`storeText(id)`）：**组件没渲染过就是空**，面板显示「未渲染（面板未渲染被测组件）」，这也是真实状态，
没有预置文案。被测组件不是页面顶部一大块，而是**一点一个小卡、贴在对应测试点的结果文本下面**：

| 行 | 行下面的被测组件 | 说明 |
|---|---|---|
| D01 / D02 / D03 | `D01Card` / `D02Card` / `D03Card` | `@State`、`@Builder`、`@Extend(Text)` 各一个小卡 |
| D04 / D05 | `D04Card`+`PropChild` / `D05Card`+`LinkChild` | 父 `@State` 传值、子 `@Prop`/`@Link` 收值，父子同卡 |
| D06 | `D06Card` | `@State @Watch`，`aboutToAppear` 改值触发回调 |
| D07 | `D07Card`+`ProvideChild` | 父 `@Provide`、子 `@Consume`，父子同卡 |
| D08 / D09 / D10 | `D08Card` / `D09Card` / `D10Card` | `decoration` 圆角、`backgroundColor`、`Text` 内容 |
| C05 | `ClassProbe`（在 ClassPage） | `@Builder` 方法 + 文本源 |
| N08 | `SpecProbe`（在 SpecPage） | `@Builder` + `@State` |

基本功能页（A 维度）没有任何装饰器测试点，**不渲染探测组件**；其余维度页只在“属于自己”的那一行里插一个小卡，
页面顶部不再有整块调试区。

页面级三个点（`D11`/`D13`/`D14`）走真实页面：`reload/PageInfo.ets` 里的 `PAGE2_TITLE` / `PAGE3_CONTENT` / `PAGE2_STRUCT`
被 `pages/Page2.ets`、`pages/Page3.ets` 直接渲染（`page2_title` / `page3_content` / `page2_struct`），面板读同一份常量；
维度页有两个按钮 `probe_open_page2` / `probe_open_page3`，可以真的“先访问再热重载”。`D14` 的结构变更不是改文案：
`PAGE2_STRUCT` 切到 `双 @Component` 后，Page2 会真的多渲染一个 `page2_struct_extra`。

## 三、用例组织：一个 module（维度）一个测试文件

对齐 `testcases/toolchain/debug` 的组织方式：不按目录拆，一个维度一个 py + 同名 json 平铺在
`testcases/toolchain/hotreload/`；一个 py 内只有一个 `TestCase` 子类，`process()` 按编号顺序串联该维度的
全部测试点。整份文件只安装/启动一次、只推一次 hqf 热重载，补丁前后各把该维度的行逐一点一遍：

| 维度 | 用例文件 | 覆盖测试点 | 面板维度页 |
|---|---|---|---|
| 基本功能 | `test_hotreload_basic_verify.py/.json` | A01–A14（14） | `page_basic` |
| 类修改 | `test_hotreload_class_verify.py/.json` | C01–C12（12） | `page_class` |
| 页面UI与状态 | `test_hotreload_ui_state_verify.py/.json` | D01–D14 缺 D12（13） | `page_ui` |
| 官网规格 | `test_hotreload_spec_verify.py/.json` | N01–N08（8） | `page_spec` |
| 跨模块与 import | `test_hotreload_cross_module_verify.py/.json` | E03/E04/E09/E10（4，N/A 未覆盖） | `page_basic`（无独立行，只验证主补丁 A01 生效） |
| LoadPatch 流程 | `test_hotreload_load_patch_verify.py/.json` | H01/H02/H05/H06/H07/H08/H09/H10/H11/H12/H13/H14（12） | `page_basic`（无独立行，观测 A01） |
| 错误处理 | `test_hotreload_error_verify.py/.json` | J01/J02/J03/J04/J07（5） | `page_basic`（无独立行，观测 A01） |

单个测试点在文件里是一条 `Step('<编号> <测试点名>｜<阶段>：期望「…」')`，失败时日志直接给到编号与阶段；
`row` 类维度（基本功能/类修改/页面UI与状态/官网规格）的期望值集中在类常量 `CASES` 里，与 `patch_table.ROWS` 一一对应。

7 个 module 文件本身只放维度常量、用例表与 `process()`：安装/启动/常亮、面板定位（首页入口 → 维度页 →
`row_<编号>_btn/val`）、补丁推送与 `bm quickfix` 各动作、hilog/faultlog 断言全部继承自同目录的公共基类
`hotreload_case_base.py`（`HotReloadCaseBase`）。基类文件不带 `test_` 前缀、没有同名 json，不会被 xdevice
当用例收集；`_validate_cases.py` 会校验「每个用例类都继承基类、且不得在模块里重复定义这 24 个公共方法」，
违反即报错，避免 7 份复制后改一处漏六处。

## 四、唯一真源：`patch_src/patch_table.py`

| 结构 | 用途 |
|---|---|
| `ROWS` | 47 个测试点的 `(编号, 测试点, 修改内容, v1 语义值, v2 语义值, mode)` |
| `V2_TABLE` | 45 条 `编号 -> 补丁后整行 ETS 代码`（真实的新函数/新字段/新类；删除类测试点是一行注释，符号在 v2 真的不存在） |
| `TITLE_BY_ID` | `编号 -> 按钮标题` |

`patch_src/apply_patch.py`（改源码）与工程根的 `_gen_hotreload_cases.py`（生成用例）共用这份表，避免
“补丁改的和用例断言的不是一回事”。被测源码分布在六份文件：`reload/HotreloadScenarios.ets`（A/C/N 的成员、
C07/C08 的类）、`reload/SymbolTargets.ets`（C11/C12 的类）、`reload/UiProbe.ets`（D01–D10 真实渲染的装饰器声明）、
`reload/ClassProbe.ets`（C05 的 `@Builder` 小卡）、`reload/SpecProbe.ets`（N08 的小卡）、`reload/PageInfo.ets`
（D11/D13/D14 的页面标题/内容/结构标记）；`apply_patch.py` / `verify_table.py` 同时扫描这六份，备份目录
`patch_src/.bak/` 里逐文件留 v1 副本，`--restore` 一次还原六份。

**补丁是否真的覆盖这六份，靠 `patch_src/check_hqf.py` 判定**（见第九节）：DevEco 只把“和上次构建产物有差异”的
文件打进补丁，某个文件如果生成 hqf 时仍是 v1，就会静默缺失——用例只会看到“补丁后语义值没变”，看不出补丁少了个文件。

## 五、用例常量

| 常量 | 含义 |
|---|---|
| `MODULE_KEY` / `MODULE_TITLE` | 用例归属维度（= 编号首字母） / 维度中文名（如「基本功能」，不带字母） |
| `UI_SLUG` / `PAGE_NAME` | 面板维度页 slug / 页面文件名（`basic` / `BasicPage` …） |
| `FIRST_ROW` | 该维度页首行编号，用于回顶判据；H/J 为 `A01`（E 为 N/A，同样以 `A01` 为基线观测） |
| `CASE_IDS` | 本文件覆盖的测试点编号，顺序与 docs/12 一致 |
| `CASES` | `(编号, 测试点名, 补丁前语义值, 补丁后语义值)`；`keep` 类（C09/C10）两列相同 |
| `FLOW_CASES` | E/H 维度：`(编号, 测试点名, 修改内容, 补丁后是否生效, 断言类型)` |

断言方式：先点 `row_<编号>_btn`，再读 `row_<编号>_val` 比对整行 `编号: 语义值`；期望值以 `…` 结尾表示**前缀匹配**
（符号缺失时抛出的异常原文随设备/版本略有差异，只锁定前缀 `…符号缺失（typeof=undefined…`），与面板
“点了才出结果”的约定一致。
定位顺序是 `_ensure_module()`（不在维度页就点首页 `nav_<slug>`）→ 维度页内回顶 → 逐屏下扫到 `row_<编号>_btn`，
因此热重载把页面重建回首页时，用例会自己重新进维度页。

## 六、覆盖矩阵（47 个面板测试点）

| 编号 | 测试点 | 修改内容 | 补丁前 | 补丁后 | 模式 |
|---|---|---|---|---|---|
| `A01` | 基本函数体修改 | return 1 → return 2 | `A01: f01()=1` | `A01: f01()=2` | replace |
| `A02` | 函数逻辑修改 | return x → return x * 2 | `A02: f02(3)=3` | `A02: f02(3)=6` | replace |
| `A03` | 局部变量修改 | 新增 let temp = x + 1 并 return temp | `A03: f03(3)=3` | `A03: f03(3)=4` | replace |
| `A04` | 表达式修改 | a + b → a * b | `A04: f04(2,5)=7` | `A04: f04(2,5)=10` | replace |
| `A05` | 控制流修改 | if (x > 0) 返回 x → switch 分支（x ≤ 0 返回 x * 2） | `A05: f05(-3)=0` | `A05: f05(-3)=-6` | replace |
| `A06` | 连续两次热重载同一函数 | 第一次 return 1 → 2；第二次重复加载同一补丁 | `A06: f06()=1` | `A06: f06()=2` | replace |
| `A07` | 新增独立函数 | 新增 fNew07()，返回 42 | `A07: fNew07: 符号缺失（typeof=undefined…` | `A07: fNew07()=42` | replace |
| `A08` | 删除已有函数 | 删除 fOld08()（原返回 7） | `A08: fOld08()=7` | `A08: fOld08: 符号缺失（typeof=undefined…` | replace |
| `A09` | 新增函数后调用 | 新增 fNew09() 后调用，返回 99 | `A09: fNew09: 符号缺失（typeof=undefined…` | `A09: fNew09()=99` | replace |
| `A10` | 删除函数后调用 | 删除 fOld10()（原返回 13）后调用 | `A10: fOld10()=13` | `A10: fOld10: 符号缺失（typeof=undefined…` | replace |
| `A11` | 全局变量初始值修改 | countValue 0 → 100 | `A11: count=0` | `A11: count=100` | replace |
| `A12` | 全局变量当前值保留 | 运行中 countLive=50，热重载后按真实值判定（重置为 100 或保留 50） | `A12: count=50` | `A12: count=100` | replace |
| `A13` | 新增全局变量 | 新增 newVar13 = 42 | `A13: newVar13: 符号缺失（typeof=undefined…` | `A13: newVar13=42` | replace |
| `A14` | 模块顶层语句修改 | 顶层 a14Log("v1") → a14Log("v2")（真实打印并由 a14TopLog 回读） | `A14: 顶层输出 "v1"` | `A14: 顶层输出 "v2"` | replace |
| `C01` | 实例方法修改 | 实例方法 foo() return 1 → 2 | `C01: foo()=1` | `C01: foo()=2` | replace |
| `C02` | 静态方法修改 | 静态方法 bar() return 1 → 2 | `C02: bar()=1` | `C02: bar()=2` | replace |
| `C03` | 构造器修改 | constructor this.v = n → this.v = n * 2 | `C03: new C(3).val=3` | `C03: new C(3).val=6` | replace |
| `C04` | getter/setter 修改 | get val() return this.v → this.v * 2 | `C04: new C(5).val=5` | `C04: new C(5).val=10` | replace |
| `C05` | @Builder 方法修改 | @Builder buildContent() 渲染文本源 v1 → v2 | `C05: buildContent: "v1"` | `C05: buildContent: "v2"` | replace |
| `C06` | IMM8 vs IMM16 字节码 | 类方法常量池槽位 IMM8 → IMM16 | `C06: foo6()=1` | `C06: foo6()=2` | replace |
| `C07` | 新增字段 | 字段只有 x → 新增 y | `C07: Cls07.y: 未定义（字段不存在）` | `C07: Cls07.y=2` | replace |
| `C08` | 删除字段 | 删除字段 y | `C08: Cls08.y=2` | `C08: Cls08.y: 未定义（字段不存在）` | replace |
| `C09` | 修改类继承关系 | class A extends B → extends C（编译侧 ClassStructureChanged 拒绝） | `C09: A extends B 正常（who=A<B）` | `C09: A extends B 正常（who=A<B）` | keep |
| `C10` | 修改接口实现 | implements IB → implements IC（编译侧拒绝） | `C10: A implements IB 正常（who=A:IB）` | `C10: A implements IB 正常（who=A:IB）` | keep |
| `C11` | 新增类 | 新增 class NewClass | `C11: NewClass: 类缺失（typeof=undefined）` | `C11: NewClass: 类已定义（make=new）` | replace |
| `C12` | 删除类 | 删除 class OldClass | `C12: OldClass: 类已定义（make=old）` | `C12: OldClass: 类缺失（typeof=undefined）` | replace |
| `D01` | @State 修改 | @State count 初值 0 → 100（组件渲染态回读） | `D01: 状态 count=0` | `D01: 状态 count=100` | replace |
| `D02` | @Builder 修改 | @Builder 内容源 'v1' → 'v2'（渲染 Text 随之改变） | `D02: Text("v1")` | `D02: Text("v2")` | replace |
| `D03` | @Extend 修改 | @Extend(Text) fontSize 16 → 22 | `D03: fontSize=16` | `D03: fontSize=22` | replace |
| `D04` | @Prop 修改 | @Prop 传入值 "a" → "b"（子组件收到新值） | `D04: Prop value="a"` | `D04: Prop value="b"` | replace |
| `D05` | @Link 修改 | @Link 绑定值 1 → 2（子组件同步看到） | `D05: Link 值=1` | `D05: Link 值=2` | replace |
| `D06` | @Watch 修改 | 被观察状态赋值 1 → 2（@Watch 回调取新值） | `D06: Watch 回调: 0→1` | `D06: Watch 回调: 0→2` | replace |
| `D07` | @Provide/@Consume 修改 | @Provide 值 0 → 100（@Consume 收到） | `D07: Consume 收到=0` | `D07: Consume 收到=100` | replace |
| `D08` | @Component 参数修改 | @Component 参数 decoration 圆角 0 → 8 | `D08: decoration 圆角=0` | `D08: decoration 圆角=8` | replace |
| `D09` | backgroundColor 修改 | backgroundColor '#FFFF0000' → '#FF008000' | `D09: #FFFF0000` | `D09: #FF008000` | replace |
| `D10` | Text 内容修改 | Text 内容 'Click Me' → 'Click Me v2' | `D10: Text 内容 "Click Me"` | `D10: Text 内容 "Click Me v2"` | replace |
| `D11` | 已访问页面热重载 | 打开 Page2 → 返回 → 热重载 Page2 标题 v1 → v2 | `D11: Page2 标题 "v1"` | `D11: Page2 标题 "v2"` | replace |
| `D13` | 未访问页面热重载 | 不打开 Page3 → 热重载其内容 v1 → v2 | `D13: Page3 内容 "v1"` | `D13: Page3 内容 "v2"` | replace |
| `D14` | 页面结构修改 | 页面结构标记 '单 @Component' → '双 @Component'（条件结构真实切换） | `D14: 页面结构: 单 @Component` | `D14: 页面结构: 双 @Component` | replace |
| `N01` | 函数体修改 | 函数体 return x → return x * x | `N01: f(3)=3` | `N01: f(3)=9` | replace |
| `N02` | 局部变量修改 | 局部变量 let a = 1 → a = 2 | `N02: f(3)=4` | `N02: f(3)=5` | replace |
| `N03` | 表达式修改 | a + b → a * b | `N03: f(2,5)=7` | `N03: f(2,5)=10` | replace |
| `N04` | 新增函数 | 新增 fN04()，返回 88 | `N04: fN04: 符号缺失（typeof=undefined…` | `N04: fN04()=88` | replace |
| `N05` | 删除函数 | 删除 fN05()（原返回 21） | `N05: fN05()=21` | `N05: fN05: 符号缺失（typeof=undefined…` | replace |
| `N06` | 新增局部类型 | 函数内新增局部 class Point | `N06: fN06()=无局部类型` | `N06: fN06()=局部类型 Point 可创建（x=1）` | replace |
| `N07` | 全局变量修改 | 模块级变量 g = 0 → g = 10 | `N07: g=0` | `N07: g=10` | replace |
| `N08` | @Builder/@State 修改 | @Builder / @State 渲染文本源 '默认' → '修改后' | `N08: @Builder/@State 内容="默认"` | `N08: @Builder/@State 内容="修改后"` | replace |

## 七、流程与错误处理测试点（17 个）

| 编号 | 测试点 | 修改内容 | 断言 |
|---|---|---|---|
| `H01` | LoadPatch 基本流程 | `bm quickfix -a -f patch.hqf -d` 加载成功 | 补丁生效：`A01: f01()=2`，进程未重启；hilog 有 `patchVersion: <当前补丁版本> ... type: 2` |
| `H02` | LoadPatch 重复加载 | 已加载补丁 -> 再次 LoadPatch | 被拒（`Deploy hqf failed`），hilog 真实错误码 `errcode 8520722` |
| `H05` | LoadPatch 内存缓冲加载 | IDE 内存缓冲直传 | 记录性：进程存活 + 面板仍可读 |
| `H06` | LoadPatch cold patch 路径 | base 常量池未缓存 | 补丁生效：`A01: f01()=2` |
| `H07` | UnloadPatch 基本流程 | 加载 -> `bm quickfix -r -b` 卸载 | 卸载请求成功 + hilog `DeleteQuickFix` 证据；`A01` 回读，方法恢复与否由 DEVICE-NOTE 记录 |
| `H08` | UnloadPatch 未加载 | 未加载补丁 -> `bm quickfix -r -b` | hilog `no patch in the db` + 进程不变 + 值仍为 `A01: f01()=1` |
| `H09` | UnloadPatch 后方法恢复 | 加载 -> UnloadPatch -> 恢复 base | 记录性：进程存活 + 面板仍可读 |
| `H10` | UnloadPatch 后全局变量恢复 | 加载 -> UnloadPatch -> 变量恢复 | 记录性：进程存活 + 面板仍可读 |
| `H11` | LoadPatchIfNeeded 基本流程 | 文件第一次访问且有补丁 | 补丁生效：`A01: f01()=2` |
| `H12` | LoadPatchIfNeeded 无补丁 | 有补丁目录但当前文件无补丁 | 记录性：进程存活 + 面板仍可读 |
| `H13` | checkedFiles_ 缓存 | 先访问（无补丁）-> 加载补丁 -> 再访问 | 本机补丁对已执行文件仍生效（`A01: f01()=2`）；若读回 `f01()=1` 按 H13 潜在 bug 复核 |
| `H14` | CheckAndGetPatch 冷重载入口 | 冷重载模式返回 patch 方法 | 记录性：进程存活 + 面板仍可读 |
| `J01` | 补丁已加载（重复加载被拒） | 已加载补丁 -> 再次 LoadPatch | 第一次成功；第二次被 `PATCH_HAS_LOADED` 拒绝（errcode 8520722），值保持 `A01: f01()=2` |
| `J02` | 补丁未加载（未加载就卸载） | 未加载补丁 -> UnloadPatch | hilog `no patch in the db`；进程不重启，值保持 `A01: f01()=1` |
| `J03` | base 文件未执行 | 重装后未启动应用 -> LoadPatch | 被 `FILE_NOT_EXECUTED` 拒绝（部分设备容忍）；随后启动，值仍是 `A01: f01()=1` |
| `J04` | 文件未找到 | 补丁路径不存在 | 被 `FILE_NOT_FOUND` 拒绝；应用存活，值不变 |
| `J07` | 内部错误（结构损坏补丁） | 缺 `ets/modules.abc` 的 hqf -> LoadPatch | 被拒（`Deploy hqf failed`，hilog `18500003`）；应用存活，值仍为 `A01: f01()=1`，无新增 jscrash |

### 跨模块与 import（E03/E04/E09/E10）：当前未覆盖（N/A）

`test_hotreload_cross_module_verify` 只验证「主补丁 A01 生效 + 进程未重启」，对下面 4 个编号**不产出断言**，
避免拿同一断言重复 4 次冒充覆盖；对应关系写在类的 `NOT_COVERED` 表里，跑测时逐条打进日志。

| 编号 | 测试点 | 修改内容 | 未覆盖原因 |
|---|---|---|---|
| E03 | HAR+HSP 同时热重载 | 两个模块的 .hqf 同时推送并加载 | 工程只有 entry 一个模块，没有 HAR/HSP 子模块，做不出跨模块 hqf |
| E04 | 动态 import 热重载 | dynamic import() 模块修改 → 热重载 | 源码与面板都没有 dynamic import() 入口，构造不出该场景 |
| E09 | 新增 import | 新增 import 后运行时方法匹配可能失败 | 需要“新增 import”的源码变体与补丁，判据在运行时匹配层，面板观测不到 |
| E10 | 删除 import | 删除 import 后运行时可能引用未定义变量 | 同上；现象是运行时未定义引用，没有稳定判据 |

要真正覆盖，需要 IDE 侧另建 HAR/HSP 模块工程并各自出 hqf（E03），在 entry 里加 dynamic import() 入口、
准备“增删 import”的源码变体与对应补丁（E04/E09/E10），再按真实运行时行为做断言。

## 附：目录结构

```text
resource/project/HotreloadTestDemo/
├── entry/src/main/ets/pages/Index.ets              首页：只按维度分类（nav_basic/nav_class/nav_ui/nav_spec）
├── entry/src/main/ets/pages/BasicPage.ets          维度页「基本功能」（A01–A14，page_basic）
├── entry/src/main/ets/pages/ClassPage.ets          维度页「类修改」（C01–C12，page_class）
├── entry/src/main/ets/pages/UiStatePage.ets        维度页「页面UI与状态」（D01–D13/D14，page_ui）
├── entry/src/main/ets/pages/SpecPage.ets           维度页「官网规格」（N01–N08，page_spec）
├── entry/src/main/ets/pages/Page2.ets              D11/D14 的页面真源（page2_title / page2_struct / page2_struct_extra）
├── entry/src/main/ets/pages/Page3.ets              D13 的页面真源（page3_content）
├── entry/src/main/ets/reload/HotreloadScenarios.ets 行数据真源（moduleKeys/moduleTitleOf/moduleSlugOf/idsOf）
│                                                   + 真实求值入口 symbolText / classText / instanceText07-08 / storeText
├── entry/src/main/ets/reload/SymbolTargets.ets      C11/C12 的类符号真源（运行时按名字查找）
├── entry/src/main/ets/reload/UiProbe.ets            D01–D10 一点一个小卡：D01Card…D10Card + 子组件
│                                                   PropChild / LinkChild / ProvideChild（渲染态写入 ProbeStore）
├── entry/src/main/ets/reload/ClassProbe.ets         C05 的 @Builder 小卡（贴在 ClassPage 的 C05 行下）
├── entry/src/main/ets/reload/SpecProbe.ets          N08 的 @Builder/@State 小卡（贴在 SpecPage 的 N08 行下）
├── entry/src/main/ets/reload/ProbeStore.ets         渲染态快照表（ProbeStore.set/get）
├── entry/src/main/ets/reload/PageInfo.ets           D11/D13/D14 的页面标题/内容/结构标记
├── _gen_hotreload_pages.py                          生成首页 + 4 个维度页 + main_pages.json
├── _gen_hotreload_cases.py                          生成 7 个 module 用例文件（一个维度和一个文件）
├── _validate_cases.py                               校验类名/常量/语义值/面板 id 与 patch_table 一致
├── _gen_readme.py                                   生成 / 更新本 README
├── make_assets.py                                   hap/hqf 归档（`--no-build` 只归档现有产物）
├── patch_src/patch_table.py                         唯一真源：测试点、修改内容、v1/v2 语义值
├── patch_src/apply_patch.py                         六份被测源码 v1 ⇄ v2 切换（按行尾锚点整行替换）
├── patch_src/verify_table.py                         静态校验：锚点、真实求值入口、语义值、标题
└── patch_src/check_hqf.py                           校验补丁是否覆盖全部 6 份被测源码

testcases/toolchain/hotreload/          （平铺，无子目录）
├── test_hotreload_basic_verify.py/.json      基本功能 14 个测试点
├── test_hotreload_class_verify.py/.json      类修改 12 个
├── test_hotreload_ui_state_verify.py/.json    页面UI与状态 13 个
├── test_hotreload_spec_verify.py/.json       官网规格 8 个
├── test_hotreload_cross_module_verify.py/.json 跨模块与 import（4 个，N/A 未覆盖）
├── test_hotreload_load_patch_verify.py/.json  LoadPatch 流程 12 个
├── test_hotreload_error_verify.py/.json      错误处理 5 个
├── hotreload_case_base.py                     7 个 module 公共基类（setup/teardown、面板定位、
│                                             补丁动作、hilog/faultlog 断言只在这一份里维护）
└── （合计 64 个测试点，7 个文件 + 1 个公共基类，无子目录；另有 4 点 E03/E04/E09/E10 标为 N/A）
```

## 八、生成与校验

以下命令统一在工作目录 `debug_optimization`（仓库根，不是工程子目录）执行，路径都写全：

```powershell
cd <仓库根>\debug_optimization

# 0) 生成面板页面：Index 首页（按维度分类）+ 4 个维度页 + main_pages.json 路由
python resource/project/HotreloadTestDemo/_gen_hotreload_pages.py

# 1) 静态校验（在 v1 源码上跑）：面板锚点、真实求值入口、语义值、标题、修改内容必须与 patch_table 一致
python resource/project/HotreloadTestDemo/patch_src/verify_table.py

# 2) 切补丁源码（v1 -> v2），并在控制台打印完整“测试点/修改内容/语义值”对照表
python resource/project/HotreloadTestDemo/patch_src/apply_patch.py

# 3) 生成 7 个 module 用例文件（平铺到 testcases/toolchain/hotreload/，并刷新根目录跑测清单）
python resource/project/HotreloadTestDemo/_gen_hotreload_cases.py

# 4) 校验用例：类名 / 常量 / CASES 语义值 / json py_file / 面板 id
python resource/project/HotreloadTestDemo/_validate_cases.py

# 5) 重新生成本 README
python resource/project/HotreloadTestDemo/_gen_readme.py

# 6) 回到基线
python resource/project/HotreloadTestDemo/patch_src/apply_patch.py --restore
```

## 九、hqf 只能由 DevEco Studio 热重载会话产出

下面 6 步都在同一个工作目录 `debug_optimization` 里执行；只有第 2 步必须在 DevEco Studio 里手工触发。

```powershell
cd <仓库根>\debug_optimization

# 第 1 步（可选，但推荐）：源码回到 v1，确认基线
python resource/project/HotreloadTestDemo/patch_src/apply_patch.py --restore

# 第 2 步（手工）：DevEco Studio 打开 resource/project/HotreloadTestDemo
#   v1 源码下 debug 构建 Run 起来（这一步产出 v1 基线包，也是 IDE 的“上次构建产物”）
#   然后切 v2：python resource/project/HotreloadTestDemo/patch_src/apply_patch.py
#   IDE 里 File → Synchronize（关键：让 IDE 重新读盘，避免漏文件）
#   工具栏 Hot Reload / Ctrl+S
#   产物：resource/project/HotreloadTestDemo/entry/build/default/outputs/default/entry_signed_hotReload.hqf

# 第 3 步：把新 hqf 归档为 resource/hqf/HotreloadTestDemo.hqf（不重新 build，保证 hap 仍是 v1 基线）
python resource/project/HotreloadTestDemo/make_assets.py --no-build

# 第 4 步：校验补丁真的覆盖了 6 份被测源码（必须看到 [ok] 才能跑用例）
python resource/project/HotreloadTestDemo/patch_src/check_hqf.py

# 第 5 步：源码回 v1
python resource/project/HotreloadTestDemo/patch_src/apply_patch.py --restore

# 第 6 步：确认归档产物已刷新（stale 应为 False）
python -c "import json,pathlib;m=json.loads(pathlib.Path('resource/hqf/HotreloadTestDemo.hqf.meta.json').read_text(encoding='utf-8'));print('patchVersionCode=%s stale=%s'%(m['patch']['app']['patchVersionCode'],m.get('stale')))"
```

### 第 4 步检查什么：补丁有没有漏文件

DevEco 的热重载补丁 = `diff(当前源码, IDE 上次构建产物)`，**只有“有差异”的文件才会被打进 `ets/modules.abc`**。
如果某个被测源码在生成 hqf 的那一刻还是 v1，它就没有差异 → 不进补丁 → 该维度语义完全不变；`bm quickfix` 照样
回 `apply quickfix succeed.`，用例只会看到“补丁后的语义值没变”，看不出是补丁少了个文件。

`check_hqf.py` 拿每份文件的**专有特征串**（`probe_d01`…、`probe_c05`、`probe_n08`、`storeText`、`NewClass`、`Page2`）
去 hap 基线 abc 与 hqf abc 里查，缺了就点名：

```text
[hap] 覆盖 6/6
[hqf] 缺失 reload/UiProbe.ets  命中 0/1
[FAIL] 补丁漏了这些文件：reload/UiProbe.ets
       常见原因：生成 hqf 时该文件还是 v1（IDE 未同步 apply_patch 的改动）。
```

**这是真实踩过的坑**（2026-11-23）：一次生成的 hqf 只有 91 KB、patch abc 36 KB，`UiProbe.ets` 没进补丁，
`test_hotreload_ui_state_verify` 在 `D01` 上报 `期望「D01: 状态 count=100」，实际 None`；设备上手工复现是
“补丁后点 D01 仍回 `count=0`”。换成 v1 跑一次 → 切 v2 → Synchronize → 重出补丁后，hqf 152 KB、patch abc 89 KB，
`check_hqf.py` 报 6/6，全量 **7/7 通过**。

### 当前归档资产

本仓不含 `resource/hap`、`resource/hqf`（跑测只在源工程 `debug_optimization` 里进行），归档数据见源工程的同名 README。


命令行 `hvigorw assembleHqf` / `HotReloadArkTS` 均报 `00306054 Task not found`；`PrepareQuickfix` 依赖 IDE 会话
写入的 `loader.json.patchConfig`，没有会话就没有补丁产物。面板改过 UI 后旧补丁必然失配（`.meta.json` 的
`stale=True`），必须重新触发一次 Hot Reload。

## 十、运行

同样在 `debug_optimization` 根目录执行：

```powershell
cd <仓库根>\debug_optimization
# 单个维度（一个文件跑完该维度全部测试点）
python main.py run -l "toolchain/hotreload/test_hotreload_basic_verify" -sn <sn>
# 多个维度
python main.py run -l "toolchain/hotreload/test_hotreload_class_verify;toolchain/hotreload/test_hotreload_ui_state_verify" -sn <sn>
# 报告：reports/<timestamp>/summary_report.html
```

全量 7 个 module 一条命令跑完（顺序即上表顺序）：

```powershell
python main.py run -l "toolchain/hotreload/test_hotreload_basic_verify;toolchain/hotreload/test_hotreload_class_verify;toolchain/hotreload/test_hotreload_ui_state_verify;toolchain/hotreload/test_hotreload_spec_verify;toolchain/hotreload/test_hotreload_cross_module_verify;toolchain/hotreload/test_hotreload_load_patch_verify;toolchain/hotreload/test_hotreload_error_verify" -sn <sn>
```

同一份命令与用例清单也由 `_gen_hotreload_cases.py` 刷到仓库根的 `hotreload_run_l_cmd.txt` / `hotreload_cases.txt`。
全量跑需要先重出 hqf，否则 `replace` 类测试点会在“补丁后语义值”一步失败。单机全量约 6 分钟。

## 十一、已知边界

- `A06`（连续两次热重载同一函数）：一个维度文件内只推一次 hqf（不然同一次会话里第二次加载会被 `PATCH_HAS_LOADED` 拒绝），
  该测试点校验“补丁后 A06 变为 v2”；重复加载的拒绝语义由 `J01` 覆盖。
- `C09`（类继承）、`C10`（接口实现）：修改类结构会被编译侧 `ClassStructureChanged` 拒绝，主补丁不改这两行，
  用例只校验“补丁前后都为 v1 + 进程存活”。
- `H05/H09/H10/H12/H14`：仓库只有 `bm quickfix` 一条加载 CLI 入口，没有独立的 UnloadPatch/内存缓冲/按需加载入口，
  这 5 个测试点在 `test_hotreload_load_patch_verify` 里按“进程存活 + 面板仍可读”的记录性断言校验（日志带 DEVICE-NOTE 语义）。
- `H02`（重复加载）：连续加载两次是真实可触发的——CLI 返回 `apply quickfix failed with error: Deploy hqf failed.`，
  hilog 里能拿到 BMS 真实错误码 `errcode 8520722`（`qhf version code <当前补丁版本> should be greater than the original <同一版本>`），
  用例同时断言返回串与 hilog 错误码。
- `H07/H08`（UnloadPatch）：`bm quickfix -r -b <bundle>` 是唯一卸载入口，实测在 7.1 上它只删 BMS 的 DB 记录
  （hilog：`quick_fix_deleter.cpp:DeleteQuickFix:60 no patch in the db`），不向运行中的应用下发 UnloadPatch。
  `H08`（未加载就卸载）因此可以硬断言“`no patch in the db` + 进程不变 + A01 仍为 1”；
  `H07`（加载后卸载）只能断言“卸载请求成功 + hilog 有 DeleteQuickFix 证据 + A01 回读”，
  方法是否真的回到 base 由 `DEVICE-NOTE` 记录（本机仍为 `f01()=2`，属设备差异，不判失败）。
- `H13`（checkedFiles_ 缓存）：面板先点 `A01`（base 已执行）→ 再加载补丁 → 再读 `A01`。
  本机实测补丁对已执行文件仍然生效（仍为 `A01: f01()=2`），与文档里“第二次访问被 checkedFiles_ 跳过”的潜在 bug
  描述相反；用例按设备实际行为断言，若哪天读回 `f01()=1` 会直接报错提示按 H13 潜在 bug 复核。
- `J02`（补丁未加载）：与 `H08` 同一条 `bm quickfix -r` 路径，断言 `no patch in the db` + A01 不变 + 进程不重启。
- `J03`（base 未执行）：`bm quickfix -a` 在 7.1 上不校验 base 是否执行，用例带设备差异容忍分支（记录性）。
- `J04`（文件未找到）：不存在的路径触发 `apply quickfix failed with errno: 4.`，hilog 有
  `bundle_file_util.cpp CheckFilePath failed`，用例断言被拒 + A01 不变。
- `J07`（内部错误）：用 `resource/hqf/patches/j07_internal_error.hqf`（由 `make_bad_patches.py` 从历史 hqf
  派生，丢掉 `ets/modules.abc`）触发拒绝，CLI 返回 `apply quickfix failed with error: Deploy hqf failed.`，
  hilog 的 `status_receiver_impl OnFinished` 给出 `18500003`；用例断言被拒 + 进程存活 + A01 不变 + 无新增 jscrash。
- `J09`–`J12`（异常归因）：暂时不落用例，本仓补丁不含抛异常函数，也没有真正的卸载入口；
  未覆盖原因与所需前置条件见第一节与第十二节。
- `A07/A09/A13/N04`（新增符号）、`A08/A10/N05`（删除符号）、`C11/C12`（新增/删除类）：面板按运行时真实查找判定
  （`symbolText` / `classText`），补丁后不行就是源码里真的没有这个符号；符号缺失时的值形如
  `A08: fOld08: 符号缺失（typeof=undefined，调用抛出 TypeError: …）`，用例按前缀匹配（期望值以 `…` 结尾），
  具体异常文本由设备给出，不再写死在 patch_table 里。
- `D01`–`D14`、`C05`、`N08`：已改成真实渲染 + 回读，但回读的是**组件自己写下的渲染态快照**（`ProbeStore`），
  不是布局后从控件属性读文本：`@State`/`@Prop`/`@Link`/`@Provide`/`@Watch` 的值是组件初始化时真实算出来的，
  `@Builder`/`@Extend`/`Text`/`backgroundColor` 快照的是真正传给渲染的入参。若该行显示「未渲染（面板未渲染被测组件）」，
  说明维度页还没把对应的小卡（`D01Card` / `ClassProbe` / `SpecProbe`）建起来（此时读到的是真实“未渲染”状态，不是预置文案）。
- `D01`–`D10`、`C05`、`N08` 能不能过，前提是 `UiProbe.ets` / `ClassProbe.ets` / `SpecProbe.ets` **真的在补丁里**：
  生成 hqf 后先跑 `patch_src/check_hqf.py`，看到 `[ok] 6 份被测源码都在补丁里` 再跑用例；否则补丁少文件时
  只会表现为“补丁后语义值没变”，容易被误判成用例的问题（踩坑记录见第九节）。
- `D11`/`D13`/`D14`：页面级验证依赖 `pages/Page2.ets`、`pages/Page3.ets` 渲染 `reload/PageInfo.ets` 的常量；
  面板行的值读同一份常量，真实页面文本可点维度页的 `probe_open_page2` / `probe_open_page3` 按钮核对。
  `D14` 的结构变更是“条件多渲染一个 `page2_struct_extra`”，不是 @Entry 增删——@Entry 增删会让 `main_pages.json`
  指向不存在的入口页，v2 源码无法编译。
- 新增符号（`A07/A09/A13/N04`、`C11`）补丁后能不能被 `symbolText` / `classText` 查到，取决于运行时热重载是否
  更新类对象/模块命名空间对象的成员表：能查到就是 `fNew07()=42`，查不到就是“符号缺失”。面板显示的是运行时
  真实结果，第一次在设备上跑这条用例时若看到“符号缺失”，说明该设备的热重载没有把新符号挂到类对象上，属真实
  行为差异，应先按设备结果记录，再决定是否调整预期。

## 十二、J09–J12 为什么必须由 IDE 重新出包

这 4 个点断的不是 `bm quickfix` 的返回码，而是运行时的异常归因函数
`quick_fix_manager.cpp:257-310 IsQuickFixCausedException`：应用发生 jscrash 时，框架遍历崩溃栈的每一帧，
判断“这一帧是不是补丁方法”，据此决定崩溃是否算补丁引入。四个点的差别只在**栈里哪一帧抛的异常**：

| 点 | 需要的栈形态 | 期望 |
|---|---|---|
| J09 | 栈里有一帧是补丁方法（非入口） | `true` |
| J10 | 栈顶是补丁的 `func_main_0`，归因时被排除 | `false` |
| J11 | 栈里全是 base 帧，没有补丁帧 | `false` |
| J12 | 补丁已卸载，帧无法归因到补丁 | `false` |

所以每个点都要同时具备两件事：**一个真正逃逸成 jscrash 的异常**，以及**栈帧构成符合上表**。
而“哪一帧抛”由**补丁字节码 `ets/modules.abc` 里哪个函数体含 `throw`** 决定，这三件事本仓都做不出来：

1. **改不出带 `throw` 的补丁字节码**。`make_bad_patches.py` 只能在 zip/元数据层动手（改 `patch.json` 的
   `bundleName`/`versionCode`/`patchVersionCode`、丢整份 `ets/modules.abc`），这些改法只走“被拒”路径
   （J01–J04、J07）。`modules.abc` 是 es2abc 编译出的 ArkTS 字节码，没有工具能往某个函数体里注入一条 `throw`，
   手改二进制也不可行。
2. **本地编译不出 hqf**。补丁包要由 hvigor 的 `PrepareQuickfix` / `HotReloadArkTS` 走 IDE 会话
   （`loader.json.patchConfig`）生成，实测 `hvigorw assembleHqf` / `HotReloadArkTS` 报 `00306054 Task not found`，
   裸 `hvigorw` 报 `00303312` 缺 SDK；`make_assets.py` 只是把 IDE 产物搬到 `resource/hqf/`，不产出字节码。
3. **版本号只能由 IDE 递增**。设备拒绝同版本重复加载（`errcode 8520722`，`should be greater than`），
   J09/J10 是两个不同的栈形态，必须是两份 `patchVersionCode` 递增的独立包，当前归档补丁的版本见第九节资产表。

逐点的额外阻塞：

- `J09`：补丁**非入口**函数体要 `throw`（例如把某个被 `A01` 调用的方法改成直接抛），异常逃逸后读
  `faultlog` 是 `jscrash-com.example.debugtest-*` 且栈里有该补丁方法名。
- `J10`：补丁模块**顶层**（`func_main_0`）要抛——即补丁模块被加载执行时就崩，这是另一份源码变体。
- `J11`：需要**base 代码**里有一个未捕获的抛出点，也就是要重出 hap（同样只能 IDE 出），补丁侧帮不上；
  用补丁方法去调“会抛的 base 方法”没有用，栈里仍有补丁帧，归因依然是 `true`。
- `J12`：除了要有抛异常补丁，还要求补丁**真的被卸载**；而 7.1 上 `bm quickfix -r` 只删 BMS 的 DB 记录
  （`no patch in the db`），不下发 UnloadPatch，本机到不了“补丁已卸载”状态，这条点在本机双重不可达。

要真正覆盖这 4 点，需要 IDE 侧再出两类包：① 补丁非入口函数抛异常的 hqf（J09，J12 也复用）；
② 补丁模块顶层抛异常的 hqf（J10）；J11 需要一份“base 方法抛异常”的 hap。每份包都要 IDE 触发一次
Hot Reload 以拿到递增的 `patchVersionCode`，之后用例改用 `faultlog` 的 jscrash 栈 + 归因结果做断言，
并按“应用会崩、需重启”改造步骤（当前这几点只做 hilog patchVersion + 无新增崩溃的记录式校验）。
