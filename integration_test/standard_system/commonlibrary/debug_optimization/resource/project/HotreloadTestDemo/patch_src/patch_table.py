# -*- coding: utf-8 -*-
"""热重载测试点唯一真源表。

每一行对应文档《12-ArkTS冷热重载完整测试设计》里的一个测试点，字段含义：

    id      测试点编号（与面板行锚点 `// A01` 一致）
    title   测试点名称（文档“测试点”列）
    change  修改内容（文档“修改内容”列，v1 → v2 的语义描述）
    old     v1 语义值（面板行文本 `<id>: <值>`，补丁前必须出现）
    new     v2 语义值（补丁后期望出现；mode=keep 时与 old 相同）
    mode    replace = 主补丁会改动该点；keep = 主补丁不动该点（结构变更类）

主补丁只改 V2_TABLE 里列出的行，且每行按 `// <id>` 锚点整行替换，
所以“补丁改了什么”与“用例断言什么”永远是同一份语义。"""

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


# 编号 → 补丁后整行代码（不含缩进与 `// 编号` 锚点）
V2_TABLE = {
    'A01': 'static fA01(): number { return 2; }',
    'A02': 'static fA02(x: number): number { return x * 2; }',
    'A03': 'static fA03(x: number): number { const temp: number = x + 1; return temp; }',
    'A04': 'static fA04(a: number, b: number): number { return a * b; }',
    'A05': 'static fA05(x: number): number { switch (x > 0 ? 1 : 0) { case 1: return x; default: return x * 2; } }',
    'A06': 'static fA06(): number { return 2; }',
    'A07': "private static readonly A07_STATE: string = 'fNew07()=42';",
    'A08': "private static readonly A08_STATE: string = 'fOld08 已删除（调用安全降级）';",
    'A09': "private static readonly A09_STATE: string = 'fNew09()=99';",
    'A10': "private static readonly A10_STATE: string = 'fOld10 已删除（ReferenceError 降级）';",
    'A11': 'private static readonly A11_COUNT: number = 100;',
    'A12': "private static readonly A12_STATE: string = 'count=100（热重载后重置）';",
    'A13': "private static readonly A13_STATE: string = 'newVar=42';",
    'A14': "private static readonly A14_STATE: string = '顶层输出 \"v2\"';",
    'C01': 'foo(): number { return 2; }',
    'C02': 'static bar(): number { return 2; }',
    'C03': 'constructor(n: number) { this.v = n * 2; }',
    'C04': 'get val(): number { return this.v * 2; }',
    'C05': "private static readonly C05_STATE: string = 'buildContent: \"v2\"';",
    'C06': "private static readonly C06_STATE: string = 'foo6()=2（IMM16 槽位）';",
    'C07': "private static readonly C07_STATE: string = '实例字段有 x, y';",
    'C08': "private static readonly C08_STATE: string = 'y 已删除（旧实例仍保留 y）';",
    'C11': "private static readonly C11_STATE: string = 'NewClass 可实例化';",
    'C12': "private static readonly C12_STATE: string = 'OldClass 已删除';",
    'D01': "private static readonly D01_STATE: string = '状态 count=100（UI 刷新）';",
    'D02': "private static readonly D02_STATE: string = 'Text(\"v2\")';",
    'D03': "private static readonly D03_STATE: string = 'fontSize=22';",
    'D04': "private static readonly D04_STATE: string = 'Prop value=\"b\"';",
    'D05': "private static readonly D05_STATE: string = 'Link 值=2';",
    'D06': "private static readonly D06_STATE: string = 'Watch 回调: 记录新值';",
    'D07': "private static readonly D07_STATE: string = 'Consume 收到=100';",
    'D08': "private static readonly D08_STATE: string = 'decoration 圆角 8（有限支持）';",
    'D09': "private static readonly D09_BG: string = '#FF008000';",
    'D10': "private static readonly D10_STATE: string = 'Text 内容 \"Click Me v2\"';",
    'D11': "private static readonly D11_STATE: string = 'Page2 标题 \"v2\"';",
    'D13': "private static readonly D13_STATE: string = 'Page3 内容 \"v2\"';",
    'D14': "private static readonly D14_STATE: string = '结构已变更（匹配可能失败）';",
    'N01': 'static fN01(x: number): number { return x * x; }',
    'N02': 'static fN02(x: number): number { const a: number = 2; return x + a; }',
    'N03': 'static fN03(a: number, b: number): number { return a * b; }',
    'N04': "private static readonly N04_STATE: string = 'fN04()=88';",
    'N05': "private static readonly N05_STATE: string = 'fN05 已删除（调用报 ReferenceError）';",
    'N06': "private static readonly N06_STATE: string = '局部类型 Point 可创建（有限支持）';",
    'N07': 'private static readonly N07_G: number = 10;',
    'N08': "private static readonly N08_STATE: string = '@Builder/@State 修改后 UI 更新';",
}

# id, 测试点名称, 修改内容, v1 语义值, v2 语义值, 模式
ROWS = [
    ('A01', '基本函数体修改', 'return 1 → return 2', 'A01: f01()=1', 'A01: f01()=2', 'replace'),
    ('A02', '函数逻辑修改', 'return x → return x * 2', 'A02: f02(3)=3', 'A02: f02(3)=6', 'replace'),
    ('A03', '局部变量修改', '新增 let temp = x + 1 并 return temp', 'A03: f03(3)=3', 'A03: f03(3)=4', 'replace'),
    ('A04', '表达式修改', 'a + b → a * b', 'A04: f04(2,5)=7', 'A04: f04(2,5)=10', 'replace'),
    ('A05', '控制流修改', 'if (x > 0) 返回 x → switch 分支（x ≤ 0 返回 x * 2）', 'A05: f05(-3)=0', 'A05: f05(-3)=-6', 'replace'),
    ('A06', '连续两次热重载同一函数', '第一次 return 1 → 2；第二次重复加载同一补丁', 'A06: f06()=1', 'A06: f06()=2', 'replace'),
    ('A07', '新增独立函数', '新增 fNew07()，返回 42', 'A07: fNew07(): 未定义', 'A07: fNew07()=42', 'replace'),
    ('A08', '删除已有函数', '删除 fOld08()（原返回 7）', 'A08: fOld08()=7', 'A08: fOld08 已删除（调用安全降级）', 'replace'),
    ('A09', '新增函数后调用', '新增 fNew09() 后调用，返回 99', 'A09: fNew09(): 未定义', 'A09: fNew09()=99', 'replace'),
    ('A10', '删除函数后调用', '删除 fOld10()（原返回 13）后调用', 'A10: fOld10()=13', 'A10: fOld10 已删除（ReferenceError 降级）', 'replace'),
    ('A11', '全局变量初始值修改', 'let count = 0 → let count = 100', 'A11: count=0', 'A11: count=100', 'replace'),
    ('A12', '全局变量当前值保留', '运行中 count=50，热重载后重置为初始值 100', 'A12: count=50（运行中改过）', 'A12: count=100（热重载后重置）', 'replace'),
    ('A13', '新增全局变量', '新增 let newVar = 42', 'A13: newVar: 未定义', 'A13: newVar=42', 'replace'),
    ('A14', '模块顶层语句修改', '顶层 console.log("v1") → console.log("v2")', 'A14: 顶层输出 "v1"', 'A14: 顶层输出 "v2"', 'replace'),
    ('C01', '实例方法修改', '实例方法 foo() return 1 → 2', 'C01: foo()=1', 'C01: foo()=2', 'replace'),
    ('C02', '静态方法修改', '静态方法 bar() return 1 → 2', 'C02: bar()=1', 'C02: bar()=2', 'replace'),
    ('C03', '构造器修改', 'constructor this.v = n → this.v = n * 2', 'C03: new C(3).val=3', 'C03: new C(3).val=6', 'replace'),
    ('C04', 'getter/setter 修改', 'get val() return this.v → this.v * 2', 'C04: new C(5).val=5', 'C04: new C(5).val=10', 'replace'),
    ('C05', '@Builder 方法修改', '@Builder buildContent() Text("v1") → Text("v2")', 'C05: buildContent: "v1"', 'C05: buildContent: "v2"', 'replace'),
    ('C06', 'IMM8 vs IMM16 字节码', '类方法常量池槽位 IMM8 → IMM16', 'C06: foo6()=1（IMM8 槽位）', 'C06: foo6()=2（IMM16 槽位）', 'replace'),
    ('C07', '新增字段', '字段只有 x → 新增 y', 'C07: 实例字段只有 x', 'C07: 实例字段有 x, y', 'replace'),
    ('C08', '删除字段', '删除字段 y', 'C08: 实例字段有 x, y', 'C08: y 已删除（旧实例仍保留 y）', 'replace'),
    ('C09', '修改类继承关系', 'class A extends B → extends C（编译侧 ClassStructureChanged 拒绝）', 'C09: A extends B 正常', 'C09: A extends B 正常', 'keep'),
    ('C10', '修改接口实现', 'implements IB → implements IC（编译侧拒绝）', 'C10: A implements IB 正常', 'C10: A implements IB 正常', 'keep'),
    ('C11', '新增类', '新增 class NewClass', 'C11: NewClass: 未定义', 'C11: NewClass 可实例化', 'replace'),
    ('C12', '删除类', '删除 class OldClass', 'C12: OldClass 可实例化', 'C12: OldClass 已删除', 'replace'),
    ('D01', '@State 修改', '@State count = 0 → 100', 'D01: 状态 count=0', 'D01: 状态 count=100（UI 刷新）', 'replace'),
    ('D02', '@Builder 修改', '@Builder content() Text("v1") → Text("v2")', 'D02: Text("v1")', 'D02: Text("v2")', 'replace'),
    ('D03', '@Extend 修改', '@Extend(Text) fontSize 16 → 22', 'D03: fontSize=16', 'D03: fontSize=22', 'replace'),
    ('D04', '@Prop 修改', '@Prop value = "a" → "b"', 'D04: Prop value="a"', 'D04: Prop value="b"', 'replace'),
    ('D05', '@Link 修改', '@Link 绑定值 1 → 2', 'D05: Link 值=1', 'D05: Link 值=2', 'replace'),
    ('D06', '@Watch 修改', '@Watch 回调：记录旧值 → 记录新值', 'D06: Watch 回调: 记录旧值', 'D06: Watch 回调: 记录新值', 'replace'),
    ('D07', '@Provide/@Consume 修改', '@Provide 值 0 → 100', 'D07: Consume 收到=0', 'D07: Consume 收到=100', 'replace'),
    ('D08', '@Component 参数修改', '@Component 参数 decoration 默认 → 圆角 8', 'D08: decoration 默认', 'D08: decoration 圆角 8（有限支持）', 'replace'),
    ('D09', 'backgroundColor 修改', "backgroundColor '#FFFF0000' → '#FF008000'", 'D09: #FFFF0000', 'D09: #FF008000', 'replace'),
    ('D10', 'Text 内容修改', "Text 内容 'Click Me' → 'Click Me v2'", 'D10: Text 内容 "Click Me"', 'D10: Text 内容 "Click Me v2"', 'replace'),
    ('D11', '已访问页面热重载', '访问 Page2 → 回 Page1 → 热重载 Page2 标题 v1 → v2', 'D11: Page2 标题 "v1"', 'D11: Page2 标题 "v2"', 'replace'),
    ('D13', '未访问页面热重载', '未访问 Page3 → 热重载其内容 v1 → v2', 'D13: Page3 内容 "v1"（未访问）', 'D13: Page3 内容 "v2"', 'replace'),
    ('D14', '页面结构修改', '新增/删除 @Entry 或 @Component', 'D14: 页面结构: 单 @Component', 'D14: 结构已变更（匹配可能失败）', 'replace'),
    ('N01', '函数体修改', '函数体 return x → return x * x', 'N01: f(3)=3', 'N01: f(3)=9', 'replace'),
    ('N02', '局部变量修改', '局部变量 let a = 1 → a = 2', 'N02: f(3)=4', 'N02: f(3)=5', 'replace'),
    ('N03', '表达式修改', 'a + b → a * b', 'N03: f(2,5)=7', 'N03: f(2,5)=10', 'replace'),
    ('N04', '新增函数', '新增 fN04()，返回 88', 'N04: fN04(): 未定义', 'N04: fN04()=88', 'replace'),
    ('N05', '删除函数', '删除 fN05()（原返回 21）', 'N05: fN05()=21', 'N05: fN05 已删除（调用报 ReferenceError）', 'replace'),
    ('N06', '新增局部类型', '函数内新增局部 class Point', 'N06: 局部类型: 未定义', 'N06: 局部类型 Point 可创建（有限支持）', 'replace'),
    ('N07', '全局变量修改', '模块级变量 g = 0 → g = 10', 'N07: g=0', 'N07: g=10', 'replace'),
    ('N08', '@Builder/@State 修改', '@Builder / @State 内容修改', 'N08: @Builder/@State 默认', 'N08: @Builder/@State 修改后 UI 更新', 'replace'),
]

# 面板按钮标题：<编号> <测试点名称>
TITLE_BY_ID = {row[0]: f'{row[0]} {row[1]}' for row in ROWS}


def row_by_id(row_id):
    for row in ROWS:
        if row[0] == row_id:
            return row
    raise KeyError(row_id)
