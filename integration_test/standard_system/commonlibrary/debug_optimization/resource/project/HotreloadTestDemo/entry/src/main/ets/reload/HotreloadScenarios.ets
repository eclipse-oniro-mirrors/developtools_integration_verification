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

export class HotreloadScenarios {
  // ============ A 热重载-基本功能 ============
  static fA01(): number { return 1; } // A01
  static fA02(x: number): number { return x; } // A02
  static fA03(x: number): number { return x; } // A03
  static fA04(a: number, b: number): number { return a + b; } // A04
  static fA05(x: number): number { if (x > 0) { return x; } return 0; } // A05
  static fA06(): number { return 1; } // A06
  private static readonly A07_STATE: string = 'fNew07(): 未定义'; // A07
  private static readonly A08_STATE: string = 'fOld08()=7'; // A08
  private static readonly A09_STATE: string = 'fNew09(): 未定义'; // A09
  private static readonly A10_STATE: string = 'fOld10()=13'; // A10
  private static readonly A11_COUNT: number = 0; // A11
  private static readonly A12_STATE: string = 'count=50（运行中改过）'; // A12
  private static readonly A13_STATE: string = 'newVar: 未定义'; // A13
  private static readonly A14_STATE: string = '顶层输出 "v1"'; // A14

  // ============ C 热重载-类修改 ============
  private static readonly C05_STATE: string = 'buildContent: "v1"'; // C05
  private static readonly C06_STATE: string = 'foo6()=1（IMM8 槽位）'; // C06
  private static readonly C07_STATE: string = '实例字段只有 x'; // C07
  private static readonly C08_STATE: string = '实例字段有 x, y'; // C08
  private static readonly C09_STATE: string = 'A extends B 正常'; // C09
  private static readonly C10_STATE: string = 'A implements IB 正常'; // C10
  private static readonly C11_STATE: string = 'NewClass: 未定义'; // C11
  private static readonly C12_STATE: string = 'OldClass 可实例化'; // C12

  // ============ D 页面 UI 与状态 ============
  private static readonly D01_STATE: string = '状态 count=0'; // D01
  private static readonly D02_STATE: string = 'Text("v1")'; // D02
  private static readonly D03_STATE: string = 'fontSize=16'; // D03
  private static readonly D04_STATE: string = 'Prop value="a"'; // D04
  private static readonly D05_STATE: string = 'Link 值=1'; // D05
  private static readonly D06_STATE: string = 'Watch 回调: 记录旧值'; // D06
  private static readonly D07_STATE: string = 'Consume 收到=0'; // D07
  private static readonly D08_STATE: string = 'decoration 默认'; // D08
  private static readonly D09_BG: string = '#FFFF0000'; // D09
  private static readonly D10_STATE: string = 'Text 内容 "Click Me"'; // D10
  private static readonly D11_STATE: string = 'Page2 标题 "v1"'; // D11
  private static readonly D13_STATE: string = 'Page3 内容 "v1"（未访问）'; // D13
  private static readonly D14_STATE: string = '页面结构: 单 @Component'; // D14

  // ============ N 官网规格（热重载侧） ============
  static fN01(x: number): number { return x; } // N01
  static fN02(x: number): number { const a: number = 1; return x + a; } // N02
  static fN03(a: number, b: number): number { return a + b; } // N03
  private static readonly N04_STATE: string = 'fN04(): 未定义'; // N04
  private static readonly N05_STATE: string = 'fN05()=21'; // N05
  private static readonly N06_STATE: string = '局部类型: 未定义'; // N06
  private static readonly N07_G: number = 0; // N07
  private static readonly N08_STATE: string = '@Builder/@State 默认'; // N08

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
      case 'A11': return 'let count = 0 → let count = 100';
      case 'A12': return '运行中 count=50，热重载后重置为初始值 100';
      case 'A13': return '新增 let newVar = 42';
      case 'A14': return '顶层 console.log("v1") → console.log("v2")';
      case 'C01': return '实例方法 foo() return 1 → 2';
      case 'C02': return '静态方法 bar() return 1 → 2';
      case 'C03': return 'constructor this.v = n → this.v = n * 2';
      case 'C04': return 'get val() return this.v → this.v * 2';
      case 'C05': return '@Builder buildContent() Text("v1") → Text("v2")';
      case 'C06': return '类方法常量池槽位 IMM8 → IMM16';
      case 'C07': return '字段只有 x → 新增 y';
      case 'C08': return '删除字段 y';
      case 'C09': return 'class A extends B → extends C（编译侧 ClassStructureChanged 拒绝）';
      case 'C10': return 'implements IB → implements IC（编译侧拒绝）';
      case 'C11': return '新增 class NewClass';
      case 'C12': return '删除 class OldClass';
      case 'D01': return '@State count = 0 → 100';
      case 'D02': return '@Builder content() Text("v1") → Text("v2")';
      case 'D03': return '@Extend(Text) fontSize 16 → 22';
      case 'D04': return '@Prop value = "a" → "b"';
      case 'D05': return '@Link 绑定值 1 → 2';
      case 'D06': return '@Watch 回调：记录旧值 → 记录新值';
      case 'D07': return '@Provide 值 0 → 100';
      case 'D08': return '@Component 参数 decoration 默认 → 圆角 8';
      case 'D09': return "backgroundColor '#FFFF0000' → '#FF008000'";
      case 'D10': return "Text 内容 'Click Me' → 'Click Me v2'";
      case 'D11': return '访问 Page2 → 回 Page1 → 热重载 Page2 标题 v1 → v2';
      case 'D13': return '未访问 Page3 → 热重载其内容 v1 → v2';
      case 'D14': return '新增/删除 @Entry 或 @Component';
      case 'N01': return '函数体 return x → return x * x';
      case 'N02': return '局部变量 let a = 1 → a = 2';
      case 'N03': return 'a + b → a * b';
      case 'N04': return '新增 fN04()，返回 88';
      case 'N05': return '删除 fN05()（原返回 21）';
      case 'N06': return '函数内新增局部 class Point';
      case 'N07': return '模块级变量 g = 0 → g = 10';
      case 'N08': return '@Builder / @State 内容修改';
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
      case 'A07': return HotreloadScenarios.A07_STATE;
      case 'A08': return HotreloadScenarios.A08_STATE;
      case 'A09': return HotreloadScenarios.A09_STATE;
      case 'A10': return HotreloadScenarios.A10_STATE;
      case 'A11': return 'count=' + HotreloadScenarios.A11_COUNT;
      case 'A12': return HotreloadScenarios.A12_STATE;
      case 'A13': return HotreloadScenarios.A13_STATE;
      case 'A14': return HotreloadScenarios.A14_STATE;
      case 'C01': return 'foo()=' + new ClsC01().foo();
      case 'C02': return 'bar()=' + ClsC02.bar();
      case 'C03': return 'new C(3).val=' + new ClsC03(3).val;
      case 'C04': return 'new C(5).val=' + new ClsC04(5).val;
      case 'C05': return HotreloadScenarios.C05_STATE;
      case 'C06': return HotreloadScenarios.C06_STATE;
      case 'C07': return HotreloadScenarios.C07_STATE;
      case 'C08': return HotreloadScenarios.C08_STATE;
      case 'C09': return HotreloadScenarios.C09_STATE;
      case 'C10': return HotreloadScenarios.C10_STATE;
      case 'C11': return HotreloadScenarios.C11_STATE;
      case 'C12': return HotreloadScenarios.C12_STATE;
      case 'D01': return HotreloadScenarios.D01_STATE;
      case 'D02': return HotreloadScenarios.D02_STATE;
      case 'D03': return HotreloadScenarios.D03_STATE;
      case 'D04': return HotreloadScenarios.D04_STATE;
      case 'D05': return HotreloadScenarios.D05_STATE;
      case 'D06': return HotreloadScenarios.D06_STATE;
      case 'D07': return HotreloadScenarios.D07_STATE;
      case 'D08': return HotreloadScenarios.D08_STATE;
      case 'D09': return HotreloadScenarios.D09_BG;
      case 'D10': return HotreloadScenarios.D10_STATE;
      case 'D11': return HotreloadScenarios.D11_STATE;
      case 'D13': return HotreloadScenarios.D13_STATE;
      case 'D14': return HotreloadScenarios.D14_STATE;
      case 'N01': return 'f(3)=' + HotreloadScenarios.fN01(3);
      case 'N02': return 'f(3)=' + HotreloadScenarios.fN02(3);
      case 'N03': return 'f(2,5)=' + HotreloadScenarios.fN03(2, 5);
      case 'N04': return HotreloadScenarios.N04_STATE;
      case 'N05': return HotreloadScenarios.N05_STATE;
      case 'N06': return HotreloadScenarios.N06_STATE;
      case 'N07': return 'g=' + HotreloadScenarios.N07_G;
      case 'N08': return HotreloadScenarios.N08_STATE;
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
   * 统一降级成“调用异常”，这本身也是删除类测试点的预期语义。
   */
  static safeRowText(id: string): string {
    try {
      return HotreloadScenarios.rowText(id);
    } catch (e) {
      return id + ': 调用异常（符号已删除或结构已变更）';
    }
  }

  static isColorRow(id: string): boolean {
    return id === 'D09';
  }

  static colorOf(): string {
    return HotreloadScenarios.D09_BG;
  }
}
