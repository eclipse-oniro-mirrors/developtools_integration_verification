/**
 * 热重载测试面板：一行一个测试点，目标源码行行尾带 `// <编号>` 补丁锚点。
 *
 * 界面三行：
 *   1) 按钮：<编号> <测试点名称>          例：A02 函数逻辑修改
 *   2) 灰字：修改内容 <v1> → <v2>          例：return x → return x * 2
 *   3) 结果：<编号>: <语义值>              例：A02: f02(3)=3（补丁后 f02(3)=6）
 *
 * 每个“被改动处”写成一行，patch_src/apply_patch.py 按编号整行替换 v1 → v2，
 * 只改这一处、不动面板结构，热重载最容易命中。
 */

import * as SymbolTargets from './SymbolTargets';
import * as PageInfo from './PageInfo';
import { ProbeStore } from './ProbeStore';
import { symbolText as dynamicSymbolText, classText as dynamicClassText, fieldText as dynamicFieldText } from './DynamicProbe';

export class ClsC01 {
  foo(): number { return 1; } // C01
}

export class ClsC02 {
  static bar(): number { return 1; } // C02
}

export class ClsC03 {
  private v: number = 0;

  constructor(n: number) { this.v = n; } // C03

  get val(): number { return this.v; }
}

export class ClsC04 {
  private v: number = 0;

  constructor(n: number) { this.v = n; }

  get val(): number { return this.v; } // C04
}

/** C07：v1 只有 x 与占位字段 ySlot，补丁后增加真实字段 y */
export class ClsField07 {
  public x: number = 1;

  public ySlot: number = 0; // C07
}

/** C08：v1 有 x、y，补丁后删除 y */
export class ClsField08 {
  public x: number = 1;

  public y: number = 2; // C08
}

class BaseB09 {
  who(): string { return 'B'; }
}

export class ClsA09 extends BaseB09 {
  who(): string { return 'A<B'; } // C09
}

interface IB10 {
  who(): string;
}

export class ClsA10 implements IB10 {
  who(): string { return 'A:IB'; } // C10
}

export class HotreloadScenarios {
  // ============ 基本功能 ============
  static fA01(): number { return 1; } // A01
  static fA02(x: number): number { return x; } // A02
  static fA03(x: number): number { return x; } // A03
  static fA04(a: number, b: number): number { return a + b; } // A04
  static fA05(x: number): number { if (x > 0) { return x; } return 0; } // A05
  static fA06(): number { return 1; } // A06
  static foo6(): number { return 1; } // C06
  static fA07Slot(): number { return 0; } // A07
  static fOld08(): number { return 7; } // A08
  static fA09Slot(): number { return 0; } // A09
  static fOld10(): number { return 13; } // A10
  public static countValue: number = 0; // A11
  public static countLive: number = 50; // A12
  public static a13Slot: number = 0; // A13
  public static a14TopLog: string = HotreloadScenarios.a14Log('v1'); // A14

  /** A14 的顶层输出载体：被模块初始化时真实调用，控制台真实打印并返回文本 */
  static a14Log(msg: string): string {
    console.info('A14 顶层输出: ' + msg);
    return msg;
  }

  // ============ 类修改 ============

  // ============ 页面UI与状态（真实渲染的声明都在 reload/UiProbe.ets / reload/PageInfo.ets） ============

  // ============ 官网规格 ============
  static fN01(x: number): number { return x; } // N01
  static fN02(x: number): number { const a: number = 1; return x + a; } // N02
  static fN03(a: number, b: number): number { return a + b; } // N03
  static fN04Slot(): number { return 0; } // N04
  static fN05(): number { return 21; } // N05
  static fN06(): string { return '无局部类型'; } // N06
  private static readonly N07_G: number = 0; // N07

  // ============ 面板元信息 ============
  static ids(): string[] {
    return [
      'A01', 'A02', 'A03', 'A04', 'A05', 'A06', 'A07',
      'A08', 'A09', 'A10', 'A11', 'A12', 'A13', 'A14',
      'C01', 'C02', 'C03', 'C04', 'C05', 'C06', 'C07',
      'C08', 'C09', 'C10', 'C11', 'C12',
      'D01', 'D02', 'D03', 'D04', 'D05', 'D06', 'D07',
      'D08', 'D09', 'D10', 'D11', 'D13', 'D14',
      'N01', 'N02', 'N03', 'N04', 'N05', 'N06', 'N07', 'N08'
    ];
  }

  // ============ 维度（module）划分：首页按维度分类，维度页放该维度的测试例 ============
  /** 维度顺序与首页入口顺序一致：基本功能 → 类修改 → 页面UI与状态 → 官网规格 */
  static moduleKeys(): string[] {
    return ['A', 'C', 'D', 'N'];
  }

  /** 维度中文名（维度页页头、首页入口按钮；界面上不出现 A/C/D/N 这类编号） */
  static moduleTitleOf(key: string): string {
    switch (key) {
      case 'A': return '基本功能';
      case 'C': return '类修改';
      case 'D': return '页面UI与状态';
      case 'N': return '官网规格';
      default: return key;
    }
  }

  /** 维度一句话说明（首页灰字） */
  static moduleDescOf(key: string): string {
    switch (key) {
      case 'A': return '函数、全局变量、模块顶层语句的增删改';
      case 'C': return '类、方法、构造器、字段、继承与接口';
      case 'D': return '@State / @Builder 等装饰器与页面 UI 状态';
      case 'N': return '官网规格覆盖：函数体、局部类型、全局变量';
      default: return '';
    }
  }

  /** 维度页文件名（pages/<page>.ets，与 _gen_hotreload_pages.py 一致） */
  static modulePageOf(key: string): string {
    switch (key) {
      case 'A': return 'BasicPage';
      case 'C': return 'ClassPage';
      case 'D': return 'UiStatePage';
      case 'N': return 'SpecPage';
      default: return 'Index';
    }
  }

  /** 维度 id 后缀：首页入口 nav_<slug>、维度页页头 page_<slug> */
  static moduleSlugOf(key: string): string {
    switch (key) {
      case 'A': return 'basic';
      case 'C': return 'class';
      case 'D': return 'ui';
      case 'N': return 'spec';
      default: return 'index';
    }
  }

  /** 该维度下的测试点编号，顺序与 ids() 一致 */
  static idsOf(key: string): string[] {
    return HotreloadScenarios.ids().filter((id: string) => id.charAt(0) === key);
  }

  /** 行标题：编号 + 测试点名称（文档“测试点”列） */
  static titleOf(id: string): string {
    switch (id) {
      case 'A01': return 'A01 基本函数体修改';
      case 'A02': return 'A02 函数逻辑修改';
      case 'A03': return 'A03 局部变量修改';
      case 'A04': return 'A04 表达式修改';
      case 'A05': return 'A05 控制流修改';
      case 'A06': return 'A06 连续两次热重载同一函数';
      case 'A07': return 'A07 新增独立函数';
      case 'A08': return 'A08 删除已有函数';
      case 'A09': return 'A09 新增函数后调用';
      case 'A10': return 'A10 删除函数后调用';
      case 'A11': return 'A11 全局变量初始值修改';
      case 'A12': return 'A12 全局变量当前值保留';
      case 'A13': return 'A13 新增全局变量';
      case 'A14': return 'A14 模块顶层语句修改';
      case 'C01': return 'C01 实例方法修改';
      case 'C02': return 'C02 静态方法修改';
      case 'C03': return 'C03 构造器修改';
      case 'C04': return 'C04 getter/setter 修改';
      case 'C05': return 'C05 @Builder 方法修改';
      case 'C06': return 'C06 IMM8 vs IMM16 字节码';
      case 'C07': return 'C07 新增字段';
      case 'C08': return 'C08 删除字段';
      case 'C09': return 'C09 修改类继承关系';
      case 'C10': return 'C10 修改接口实现';
      case 'C11': return 'C11 新增类';
      case 'C12': return 'C12 删除类';
      case 'D01': return 'D01 @State 修改';
      case 'D02': return 'D02 @Builder 修改';
      case 'D03': return 'D03 @Extend 修改';
      case 'D04': return 'D04 @Prop 修改';
      case 'D05': return 'D05 @Link 修改';
      case 'D06': return 'D06 @Watch 修改';
      case 'D07': return 'D07 @Provide/@Consume 修改';
      case 'D08': return 'D08 @Component 参数修改';
      case 'D09': return 'D09 backgroundColor 修改';
      case 'D10': return 'D10 Text 内容修改';
      case 'D11': return 'D11 已访问页面热重载';
      case 'D13': return 'D13 未访问页面热重载';
      case 'D14': return 'D14 页面结构修改';
      case 'N01': return 'N01 函数体修改';
      case 'N02': return 'N02 局部变量修改';
      case 'N03': return 'N03 表达式修改';
      case 'N04': return 'N04 新增函数';
      case 'N05': return 'N05 删除函数';
      case 'N06': return 'N06 新增局部类型';
      case 'N07': return 'N07 全局变量修改';
      case 'N08': return 'N08 @Builder/@State 修改';
      default: return id;
    }
  }

  /** 修改内容：v1 语义 → v2 语义（文档“修改内容”列） */
  static changeOf(id: string): string {
    switch (id) {
      case 'A01': return 'return 1 → return 2';
      case 'A02': return 'return x → return x * 2';
      case 'A03': return '新增 let temp = x + 1 并 return temp';
      case 'A04': return 'a + b → a * b';
      case 'A05': return 'if (x > 0) 返回 x → switch 分支（x ≤ 0 返回 x * 2）';
      case 'A06': return '第一次 return 1 → 2；第二次重复加载同一补丁';
      case 'A07': return '新增 fNew07()，返回 42';
      case 'A08': return '删除 fOld08()（原返回 7）';
      case 'A09': return '新增 fNew09() 后调用，返回 99';
      case 'A10': return '删除 fOld10()（原返回 13）后调用';
      case 'A11': return 'countValue 0 → 100';
      case 'A12': return '运行中 countLive=50，热重载后按真实值判定（重置为 100 或保留 50）';
      case 'A13': return '新增 newVar13 = 42';
      case 'A14': return '顶层 a14Log("v1") → a14Log("v2")（真实打印并由 a14TopLog 回读）';
      case 'C01': return '实例方法 foo() return 1 → 2';
      case 'C02': return '静态方法 bar() return 1 → 2';
      case 'C03': return 'constructor this.v = n → this.v = n * 2';
      case 'C04': return 'get val() return this.v → this.v * 2';
      case 'C05': return '@Builder buildContent() 渲染文本源 v1 → v2';
      case 'C06': return '类方法常量池槽位 IMM8 → IMM16';
      case 'C07': return '字段只有 x → 新增 y';
      case 'C08': return '删除字段 y';
      case 'C09': return 'class A extends B → extends C（编译侧 ClassStructureChanged 拒绝）';
      case 'C10': return 'implements IB → implements IC（编译侧拒绝）';
      case 'C11': return '新增 class NewClass';
      case 'C12': return '删除 class OldClass';
      case 'D01': return '@State count 初值 0 → 100（组件渲染态回读）';
      case 'D02': return "@Builder 内容源 'v1' → 'v2'（渲染 Text 随之改变）";
      case 'D03': return '@Extend(Text) fontSize 16 → 22';
      case 'D04': return '@Prop 传入值 "a" → "b"（子组件收到新值）';
      case 'D05': return '@Link 绑定值 1 → 2（子组件同步看到）';
      case 'D06': return '被观察状态赋值 1 → 2（@Watch 回调取新值）';
      case 'D07': return '@Provide 值 0 → 100（@Consume 收到）';
      case 'D08': return '@Component 参数 decoration 圆角 0 → 8';
      case 'D09': return "backgroundColor '#FFFF0000' → '#FF008000'";
      case 'D10': return "Text 内容 'Click Me' → 'Click Me v2'";
      case 'D11': return '打开 Page2 → 返回 → 热重载 Page2 标题 v1 → v2';
      case 'D13': return '不打开 Page3 → 热重载其内容 v1 → v2';
      case 'D14': return "页面结构标记 '单 @Component' → '双 @Component'（条件结构真实切换）";
      case 'N01': return '函数体 return x → return x * x';
      case 'N02': return '局部变量 let a = 1 → a = 2';
      case 'N03': return 'a + b → a * b';
      case 'N04': return '新增 fN04()，返回 88';
      case 'N05': return '删除 fN05()（原返回 21）';
      case 'N06': return '函数内新增局部 class Point';
      case 'N07': return '模块级变量 g = 0 → g = 10';
      case 'N08': return "@Builder / @State 渲染文本源 '默认' → '修改后'";
      default: return '';
    }
  }

  /** 当前语义值（补丁前），用例断言的就是这段文字 */
  static probe(id: string): string {
    switch (id) {
      case 'A01': return 'f01()=' + HotreloadScenarios.fA01();
      case 'A02': return 'f02(3)=' + HotreloadScenarios.fA02(3);
      case 'A03': return 'f03(3)=' + HotreloadScenarios.fA03(3);
      case 'A04': return 'f04(2,5)=' + HotreloadScenarios.fA04(2, 5);
      case 'A05': return 'f05(-3)=' + HotreloadScenarios.fA05(-3);
      case 'A06': return 'f06()=' + HotreloadScenarios.fA06();
      case 'A07': return HotreloadScenarios.symbolText('fNew07');
      case 'A08': return HotreloadScenarios.symbolText('fOld08');
      case 'A09': return HotreloadScenarios.symbolText('fNew09');
      case 'A10': return HotreloadScenarios.symbolText('fOld10');
      case 'A11': return 'count=' + HotreloadScenarios.countValue;
      case 'A12': return 'count=' + HotreloadScenarios.countLive;
      case 'A13': return HotreloadScenarios.symbolText('newVar13');
      case 'A14': return '顶层输出 "' + HotreloadScenarios.a14TopLog + '"';
      case 'C01': return 'foo()=' + new ClsC01().foo();
      case 'C02': return 'bar()=' + ClsC02.bar();
      case 'C03': return 'new C(3).val=' + new ClsC03(3).val;
      case 'C04': return 'new C(5).val=' + new ClsC04(5).val;
      case 'C05': return HotreloadScenarios.storeText('C05');
      case 'C06': return HotreloadScenarios.symbolText('foo6');
      case 'C07': return HotreloadScenarios.instanceText07('y');
      case 'C08': return HotreloadScenarios.instanceText08('y');
      case 'C09': return 'A extends B 正常（who=' + new ClsA09().who() + '）';
      case 'C10': return 'A implements IB 正常（who=' + new ClsA10().who() + '）';
      case 'C11': return HotreloadScenarios.classText('NewClass');
      case 'C12': return HotreloadScenarios.classText('OldClass');
      case 'D01': return HotreloadScenarios.storeText('D01');
      case 'D02': return HotreloadScenarios.storeText('D02');
      case 'D03': return HotreloadScenarios.storeText('D03');
      case 'D04': return HotreloadScenarios.storeText('D04');
      case 'D05': return HotreloadScenarios.storeText('D05');
      case 'D06': return HotreloadScenarios.storeText('D06');
      case 'D07': return HotreloadScenarios.storeText('D07');
      case 'D08': return HotreloadScenarios.storeText('D08');
      case 'D09': return HotreloadScenarios.storeText('D09');
      case 'D10': return HotreloadScenarios.storeText('D10');
      case 'D11': return 'Page2 标题 "' + PageInfo.PAGE2_TITLE + '"';
      case 'D13': return 'Page3 内容 "' + PageInfo.PAGE3_CONTENT + '"';
      case 'D14': return '页面结构: ' + PageInfo.PAGE2_STRUCT;
      case 'N01': return 'f(3)=' + HotreloadScenarios.fN01(3);
      case 'N02': return 'f(3)=' + HotreloadScenarios.fN02(3);
      case 'N03': return 'f(2,5)=' + HotreloadScenarios.fN03(2, 5);
      case 'N04': return HotreloadScenarios.symbolText('fN04');
      case 'N05': return HotreloadScenarios.symbolText('fN05');
      case 'N06': return HotreloadScenarios.symbolText('fN06');
      case 'N07': return 'g=' + HotreloadScenarios.N07_G;
      case 'N08': return HotreloadScenarios.storeText('N08');
      default: return '';
    }
  }

  /** 面板与用例共用的行文本：<编号>: <语义值> */
  static rowText(id: string): string {
    return id + ': ' + HotreloadScenarios.probe(id);
  }

  /**
   * 面板初始占位：不对任何函数求值，避免“渲染时就出结果”掩盖热重载是否生效。
   * 只有用户点击按钮后才调用 safeRowText 真正执行函数。
   */
  static pendingText(id: string): string {
    return id + ': 未执行（点击按钮求值）';
  }

  /**
   * 点击时求值：函数被补丁删除 / 引用已失效时不能让面板崩溃，
   * 但必须把系统抛出的异常原文带出来，不能换成预先写好的固定文案。
   */
  static safeRowText(id: string): string {
    try {
      return HotreloadScenarios.rowText(id);
    } catch (e) {
      return id + ': 求值异常 ' + HotreloadScenarios.errorText(e);
    }
  }

  static isColorRow(id: string): boolean {
    return id === 'D09';
  }

  /**
   * 运行时读取类上的静态成员真实状态：
   *   - 成员是函数 → 真的调用一次，返回 `名称()=结果`；
   *   - 成员不存在 → 真的发起一次调用，把系统抛出的异常原文带出来（TypeError 等）；
   *   - 普通字段 → 读取真实值。
   * 所以补丁前后的值来自当前已加载代码的真实求值，不是预置文案。
   */
  static symbolText(name: string): string {
    return dynamicSymbolText(HotreloadScenarios, name);
  }

  /** 运行时读取类符号是否存在（新增/删除类的真实判定） */
  static classText(name: string): string {
    return dynamicClassText(SymbolTargets, name);
  }

  /** C07：真实 new 一个实例，再读指定的实例字段是否存在 */
  static instanceText07(field: string): string {
    return dynamicFieldText(new ClsField07(), 'Cls07', field);
  }

  /** C08：真实 new 一个实例，再读指定的实例字段是否存在 */
  static instanceText08(field: string): string {
    return dynamicFieldText(new ClsField08(), 'Cls08', field);
  }

  /** 系统异常原文（TypeError / ReferenceError 等） */
  static errorText(err: Error): string {
    return String(err);
  }

  /**
   * 读“被测组件渲染后自己写下的状态”。
   * 组件还没被渲染过就是空串 —— 面板显示「未渲染」，这本身是真实状态，不是预置文案。
   */
  static storeText(id: string): string {
    const value: string = ProbeStore.get(id);
    if (value === '') {
      return '未渲染（面板未渲染被测组件）';
    }
    return value;
  }

  static colorOf(): string {
    const value: string = ProbeStore.get('D09');
    if (value === '') {
      return '#FFFF0000';
    }
    return value;
  }
}
