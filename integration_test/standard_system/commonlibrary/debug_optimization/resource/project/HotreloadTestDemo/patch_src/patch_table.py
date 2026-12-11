#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026 Huawei Device Co., Ltd.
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
所以“补丁改了什么”与“用例断言什么”永远是同一份语义。
"""

# 编号 → 补丁后整行代码（不含缩进与 `// 编号` 锚点）
V2_TABLE = {
    'A01': 'static fA01(): number { return 2; }',
    'A02': 'static fA02(x: number): number { return x * 2; }',
    'A03': 'static fA03(x: number): number { const temp: number = x + 1; return temp; }',
    'A04': 'static fA04(a: number, b: number): number { return a * b; }',
    'A05': 'static fA05(x: number): number { switch (x > 0 ? 1 : 0) { case 1: return x; default: return x * 2; } }',
    'A06': 'static fA06(): number { return 2; }',
    'A07': 'static fNew07(): number { return 42; }',
    'A08': '// A08 v2：fOld08 已被补丁删除，运行时不存在该符号',
    'A09': 'static fNew09(): number { return 99; }',
    'A10': '// A10 v2：fOld10 已被补丁删除，运行时不存在该符号',
    'A11': 'static countValue: number = 100;',
    'A12': 'static countLive: number = 100;',
    'A13': 'static newVar13: number = 42;',
    'A14': "static a14TopLog: string = HotreloadScenarios.a14Log('v2');",
    'C01': 'foo(): number { return 2; }',
    'C02': 'static bar(): number { return 2; }',
    'C03': 'constructor(n: number) { this.v = n * 2; }',
    'C04': 'get val(): number { return this.v * 2; }',
    'C05': "@State builderContent: string = 'v2';",
    'C06': 'static foo6(): number { return 2; }',
    'C07': 'y: number = 2;',
    'C08': '// C08 v2：字段 y 已被补丁删除，实例上不再存在该字段',
    'C11': "export class NewClass { static make(): string { return 'new'; } }",
    'C12': '// C12 v2：OldClass 已被补丁删除，运行时查不到该类',
    'D01': '@State count: number = 100;',
    'D02': "@State builderText: string = 'v2';",
    'D03': '@State fontSize: number = 22;',
    'D04': "@State propSource: string = 'b';",
    'D05': '@State linkValue: number = 2;',
    'D06': 'this.watched = 2;',
    'D07': "@Provide('provideKey') provided: number = 100;",
    'D08': '@State radius: number = 8;',
    'D09': "@State bgColor: string = '#FF008000';",
    'D10': "@State textContent: string = 'Click Me v2';",
    'D11': "export const PAGE2_TITLE: string = 'v2';",
    'D13': "export const PAGE3_CONTENT: string = 'v2';",
    'D14': "export const PAGE2_STRUCT: string = '双 @Component';",
    'N01': 'static fN01(x: number): number { return x * x; }',
    'N02': 'static fN02(x: number): number { const a: number = 2; return x + a; }',
    'N03': 'static fN03(a: number, b: number): number { return a * b; }',
    'N04': 'static fN04(): number { return 88; }',
    'N05': '// N05 v2：fN05 已被补丁删除，运行时不存在该符号',
    'N06': "static fN06(): string { class Point { x: number = 1; } const p: Point = new Point(); return '局部类型 Point 可创建（x=' + p.x + '）'; }",
    'N07': 'private static readonly N07_G: number = 10;',
    'N08': "@State specContent: string = '修改后';",
}

# id, 测试点名称, 修改内容, v1 语义值, v2 语义值, 模式
ROWS = [
    ('A01', '基本函数体修改', 'return 1 → return 2', 'A01: f01()=1', 'A01: f01()=2', 'replace'),
    ('A02', '函数逻辑修改', 'return x → return x * 2', 'A02: f02(3)=3', 'A02: f02(3)=6', 'replace'),
    ('A03', '局部变量修改', '新增 let temp = x + 1 并 return temp', 'A03: f03(3)=3', 'A03: f03(3)=4', 'replace'),
    ('A04', '表达式修改', 'a + b → a * b', 'A04: f04(2,5)=7', 'A04: f04(2,5)=10', 'replace'),
    ('A05', '控制流修改', 'if (x > 0) 返回 x → switch 分支（x ≤ 0 返回 x * 2）', 'A05: f05(-3)=0', 'A05: f05(-3)=-6', 'replace'),
    ('A06', '连续两次热重载同一函数', '第一次 return 1 → 2；第二次重复加载同一补丁', 'A06: f06()=1', 'A06: f06()=2', 'replace'),
    ('A07', '新增独立函数', '新增 fNew07()，返回 42', 'A07: fNew07: 符号缺失（typeof=undefined…', 'A07: fNew07()=42', 'replace'),
    ('A08', '删除已有函数', '删除 fOld08()（原返回 7）', 'A08: fOld08()=7', 'A08: fOld08: 符号缺失（typeof=undefined…', 'replace'),
    ('A09', '新增函数后调用', '新增 fNew09() 后调用，返回 99', 'A09: fNew09: 符号缺失（typeof=undefined…', 'A09: fNew09()=99', 'replace'),
    ('A10', '删除函数后调用', '删除 fOld10()（原返回 13）后调用', 'A10: fOld10()=13', 'A10: fOld10: 符号缺失（typeof=undefined…', 'replace'),
    ('A11', '全局变量初始值修改', 'countValue 0 → 100', 'A11: count=0', 'A11: count=100', 'replace'),
    ('A12', '全局变量当前值保留', '运行中 countLive=50，热重载后按真实值判定（重置为 100 或保留 50）', 'A12: count=50', 'A12: count=100', 'replace'),
    ('A13', '新增全局变量', '新增 newVar13 = 42', 'A13: newVar13: 符号缺失（typeof=undefined…', 'A13: newVar13=42', 'replace'),
    ('A14', '模块顶层语句修改', '顶层 a14Log("v1") → a14Log("v2")（真实打印并由 a14TopLog 回读）', 'A14: 顶层输出 "v1"', 'A14: 顶层输出 "v2"', 'replace'),
    ('C01', '实例方法修改', '实例方法 foo() return 1 → 2', 'C01: foo()=1', 'C01: foo()=2', 'replace'),
    ('C02', '静态方法修改', '静态方法 bar() return 1 → 2', 'C02: bar()=1', 'C02: bar()=2', 'replace'),
    ('C03', '构造器修改', 'constructor this.v = n → this.v = n * 2', 'C03: new C(3).val=3', 'C03: new C(3).val=6', 'replace'),
    ('C04', 'getter/setter 修改', 'get val() return this.v → this.v * 2', 'C04: new C(5).val=5', 'C04: new C(5).val=10', 'replace'),
    ('C05', '@Builder 方法修改', '@Builder buildContent() 渲染文本源 v1 → v2', 'C05: buildContent: "v1"', 'C05: buildContent: "v2"', 'replace'),
    ('C06', 'IMM8 vs IMM16 字节码', '类方法常量池槽位 IMM8 → IMM16', 'C06: foo6()=1', 'C06: foo6()=2', 'replace'),
    ('C07', '新增字段', '字段只有 x → 新增 y', 'C07: Cls07.y: 未定义（字段不存在）', 'C07: Cls07.y=2', 'replace'),
    ('C08', '删除字段', '删除字段 y', 'C08: Cls08.y=2', 'C08: Cls08.y: 未定义（字段不存在）', 'replace'),
    ('C09', '修改类继承关系', 'class A extends B → extends C（编译侧 ClassStructureChanged 拒绝）', 'C09: A extends B 正常（who=A<B）', 'C09: A extends B 正常（who=A<B）', 'keep'),
    ('C10', '修改接口实现', 'implements IB → implements IC（编译侧拒绝）', 'C10: A implements IB 正常（who=A:IB）', 'C10: A implements IB 正常（who=A:IB）', 'keep'),
    ('C11', '新增类', '新增 class NewClass', 'C11: NewClass: 类缺失（typeof=undefined）', 'C11: NewClass: 类已定义（make=new）', 'replace'),
    ('C12', '删除类', '删除 class OldClass', 'C12: OldClass: 类已定义（make=old）', 'C12: OldClass: 类缺失（typeof=undefined）', 'replace'),
    ('D01', '@State 修改', '@State count 初值 0 → 100（组件渲染态回读）', 'D01: 状态 count=0', 'D01: 状态 count=100', 'replace'),
    ('D02', '@Builder 修改', "@Builder 内容源 'v1' → 'v2'（渲染 Text 随之改变）", 'D02: Text("v1")', 'D02: Text("v2")', 'replace'),
    ('D03', '@Extend 修改', '@Extend(Text) fontSize 16 → 22', 'D03: fontSize=16', 'D03: fontSize=22', 'replace'),
    ('D04', '@Prop 修改', '@Prop 传入值 "a" → "b"（子组件收到新值）', 'D04: Prop value="a"', 'D04: Prop value="b"', 'replace'),
    ('D05', '@Link 修改', '@Link 绑定值 1 → 2（子组件同步看到）', 'D05: Link 值=1', 'D05: Link 值=2', 'replace'),
    ('D06', '@Watch 修改', '被观察状态赋值 1 → 2（@Watch 回调取新值）', 'D06: Watch 回调: 0→1', 'D06: Watch 回调: 0→2', 'replace'),
    ('D07', '@Provide/@Consume 修改', '@Provide 值 0 → 100（@Consume 收到）', 'D07: Consume 收到=0', 'D07: Consume 收到=100', 'replace'),
    ('D08', '@Component 参数修改', '@Component 参数 decoration 圆角 0 → 8', 'D08: decoration 圆角=0', 'D08: decoration 圆角=8', 'replace'),
    ('D09', 'backgroundColor 修改', "backgroundColor '#FFFF0000' → '#FF008000'", 'D09: #FFFF0000', 'D09: #FF008000', 'replace'),
    ('D10', 'Text 内容修改', "Text 内容 'Click Me' → 'Click Me v2'", 'D10: Text 内容 "Click Me"', 'D10: Text 内容 "Click Me v2"', 'replace'),
    ('D11', '已访问页面热重载', '打开 Page2 → 返回 → 热重载 Page2 标题 v1 → v2', 'D11: Page2 标题 "v1"', 'D11: Page2 标题 "v2"', 'replace'),
    ('D13', '未访问页面热重载', '不打开 Page3 → 热重载其内容 v1 → v2', 'D13: Page3 内容 "v1"', 'D13: Page3 内容 "v2"', 'replace'),
    ('D14', '页面结构修改', "页面结构标记 '单 @Component' → '双 @Component'（条件结构真实切换）", 'D14: 页面结构: 单 @Component', 'D14: 页面结构: 双 @Component', 'replace'),
    ('N01', '函数体修改', '函数体 return x → return x * x', 'N01: f(3)=3', 'N01: f(3)=9', 'replace'),
    ('N02', '局部变量修改', '局部变量 let a = 1 → a = 2', 'N02: f(3)=4', 'N02: f(3)=5', 'replace'),
    ('N03', '表达式修改', 'a + b → a * b', 'N03: f(2,5)=7', 'N03: f(2,5)=10', 'replace'),
    ('N04', '新增函数', '新增 fN04()，返回 88', 'N04: fN04: 符号缺失（typeof=undefined…', 'N04: fN04()=88', 'replace'),
    ('N05', '删除函数', '删除 fN05()（原返回 21）', 'N05: fN05()=21', 'N05: fN05: 符号缺失（typeof=undefined…', 'replace'),
    ('N06', '新增局部类型', '函数内新增局部 class Point', 'N06: fN06()=无局部类型', 'N06: fN06()=局部类型 Point 可创建（x=1）', 'replace'),
    ('N07', '全局变量修改', '模块级变量 g = 0 → g = 10', 'N07: g=0', 'N07: g=10', 'replace'),
    ('N08', '@Builder/@State 修改', "@Builder / @State 渲染文本源 '默认' → '修改后'", 'N08: @Builder/@State 内容="默认"', 'N08: @Builder/@State 内容="修改后"', 'replace'),
]

# 面板按钮标题：<编号> <测试点名称>
TITLE_BY_ID = {row[0]: f'{row[0]} {row[1]}' for row in ROWS}


def row_by_id(row_id):
    for row in ROWS:
        if row[0] == row_id:
            return row
    raise KeyError(row_id)
