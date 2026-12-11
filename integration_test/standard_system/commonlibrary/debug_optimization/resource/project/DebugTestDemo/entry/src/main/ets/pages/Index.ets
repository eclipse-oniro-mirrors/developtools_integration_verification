import { DebugScenarios } from '../debug/DebugScenarios';

@Entry
@Component
struct Index {
  @State message: string = 'DebugTestDemo';
  @State statusText: string = '';
  private scenarios: DebugScenarios = new DebugScenarios();

  build() {
    Column({ space: 4 }) {
      Text(this.message)
        .fontSize(24)
        .fontWeight(FontWeight.Bold)
        .margin({ top: 36, bottom: 4 })

      Text('docs/11 A–O 调试场景；分类页可进入，下方按钮可直接触发')
        .fontSize(13)
        .fontColor(Color.Gray)
        .margin({ bottom: 4 })

      Text(this.statusText)
        .fontSize(14)
        .fontColor(Color.Gray)
        .margin({ bottom: 4 })

      Scroll() {
        Column({ space: 2 }) {
            Text('A 会话管理')
              .fontSize(18)
              .fontWeight(FontWeight.Medium)
              .margin({ top: 16, bottom: 4 })
            Button('进入A 会话管理')
              .width('85%')
              .margin({ top: 6 })
              .fontSize(12)
              .onClick(() => {
                this.getUIContext().getRouter().pushUrl({ url: 'pages/SessionPage' });
              })
            Button('状态机测试')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 状态机测试';
                try {
                  let ret = this.scenarios.scenarioThreeStateMachine();
                  this.statusText = `状态机测试: ${ret}`;
                } catch (e) {
                  this.statusText = `状态机测试 error: ${e}`;
                }
              })
            Button('断点测试')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 断点测试';
                try {
                  let ret = this.scenarios.scenarioBreakpointTest();
                  this.statusText = `断点测试: ${ret}`;
                } catch (e) {
                  this.statusText = `断点测试 error: ${e}`;
                }
              })
            Button('条件断点循环')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 条件断点循环';
                try {
                  let ret = this.scenarios.scenarioLoopWithCounter();
                  this.statusText = `条件断点循环: ${ret}`;
                } catch (e) {
                  this.statusText = `条件断点循环 error: ${e}`;
                }
              })
            Button('条件断点短循环')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 条件断点短循环';
                try {
                  let ret = this.scenarios.scenarioLoopWithCounterShort();
                  this.statusText = `条件断点短循环: ${ret}`;
                } catch (e) {
                  this.statusText = `条件断点短循环 error: ${e}`;
                }
              })
            Button('条件断点算术循环')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 条件断点算术循环';
                try {
                  let ret = this.scenarios.scenarioLoopWithArithmetic();
                  this.statusText = `条件断点算术循环: ${ret}`;
                } catch (e) {
                  this.statusText = `条件断点算术循环 error: ${e}`;
                }
              })
            Button('条件断点字符串循环')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 条件断点字符串循环';
                try {
                  let ret = this.scenarios.scenarioLoopWithStringCondition();
                  this.statusText = `条件断点字符串循环: ${ret}`;
                } catch (e) {
                  this.statusText = `条件断点字符串循环 error: ${e}`;
                }
              })

            Text('B 断点管理')
              .fontSize(18)
              .fontWeight(FontWeight.Medium)
              .margin({ top: 16, bottom: 4 })
            Button('进入B 断点管理')
              .width('85%')
              .margin({ top: 6 })
              .fontSize(12)
              .onClick(() => {
                this.getUIContext().getRouter().pushUrl({ url: 'pages/BreakpointPage' });
              })
            Button('单步调试测试')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 单步调试测试';
                try {
                  let ret = this.scenarios.scenarioStepping();
                  this.statusText = `单步调试测试: ${ret}`;
                } catch (e) {
                  this.statusText = `单步调试测试 error: ${e}`;
                }
              })

            Text('C 单步执行')
              .fontSize(18)
              .fontWeight(FontWeight.Medium)
              .margin({ top: 16, bottom: 4 })
            Button('进入C 单步执行')
              .width('85%')
              .margin({ top: 6 })
              .fontSize(12)
              .onClick(() => {
                this.getUIContext().getRouter().pushUrl({ url: 'pages/StepPage' });
              })
            Button('智能步入测试')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 智能步入测试';
                try {
                  let ret = this.scenarios.scenarioSmartStep();
                  this.statusText = `智能步入测试: ${ret}`;
                } catch (e) {
                  this.statusText = `智能步入测试 error: ${e}`;
                }
              })

            Text('D DropFrame')
              .fontSize(18)
              .fontWeight(FontWeight.Medium)
              .margin({ top: 16, bottom: 4 })
            Button('进入D DropFrame')
              .width('85%')
              .margin({ top: 6 })
              .fontSize(12)
              .onClick(() => {
                this.getUIContext().getRouter().pushUrl({ url: 'pages/DropFramePage' });
              })
            Button('DropFrame递归')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running DropFrame递归';
                try {
                  let ret = this.scenarios.scenarioDropFrame(5);
                  this.statusText = `DropFrame递归: ${ret}`;
                } catch (e) {
                  this.statusText = `DropFrame递归 error: ${e}`;
                }
              })
            Button('DropFrame词法')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running DropFrame词法';
                try {
                  let ret = this.scenarios.scenarioDropFrameLex(3);
                  this.statusText = `DropFrame词法: ${ret}`;
                } catch (e) {
                  this.statusText = `DropFrame词法 error: ${e}`;
                }
              })

            Text('E 表达式求值')
              .fontSize(18)
              .fontWeight(FontWeight.Medium)
              .margin({ top: 16, bottom: 4 })
            Button('进入E 表达式求值')
              .width('85%')
              .margin({ top: 6 })
              .fontSize(12)
              .onClick(() => {
                this.getUIContext().getRouter().pushUrl({ url: 'pages/EvaluatePage' });
              })
            Button('表达式求值测试')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 表达式求值测试';
                try {
                  let ret = this.scenarios.testLocalScope();
                  this.statusText = `表达式求值测试: ${ret}`;
                } catch (e) {
                  this.statusText = `表达式求值测试 error: ${e}`;
                }
              })
            Button('表达式丰富类型')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 表达式丰富类型';
                try {
                  let ret = this.scenarios.scenarioEvaluateRich();
                  this.statusText = `表达式丰富类型: ${ret}`;
                } catch (e) {
                  this.statusText = `表达式丰富类型 error: ${e}`;
                }
              })
            Button('表达式闭包')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 表达式闭包';
                try {
                  let ret = this.scenarios.scenarioEvaluateClosure();
                  this.statusText = `表达式闭包: ${ret}`;
                } catch (e) {
                  this.statusText = `表达式闭包 error: ${e}`;
                }
              })
            Button('表达式解构')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 表达式解构';
                try {
                  let ret = this.scenarios.scenarioEvaluateDestruct();
                  this.statusText = `表达式解构: ${ret}`;
                } catch (e) {
                  this.statusText = `表达式解构 error: ${e}`;
                }
              })
            Button('表达式this')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 表达式this';
                try {
                  let ret = this.scenarios.scenarioEvaluateThis();
                  this.statusText = `表达式this: ${ret}`;
                } catch (e) {
                  this.statusText = `表达式this error: ${e}`;
                }
              })
            Button('表达式类型联合')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 表达式类型联合';
                try {
                  let ret = this.scenarios.scenarioEvaluateTypes();
                  this.statusText = `表达式类型联合: ${ret}`;
                } catch (e) {
                  this.statusText = `表达式类型联合 error: ${e}`;
                }
              })
            Button('表达式类Spec')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 表达式类Spec';
                try {
                  let ret = this.scenarios.scenarioEvaluateClass();
                  this.statusText = `表达式类Spec: ${ret}`;
                } catch (e) {
                  this.statusText = `表达式类Spec error: ${e}`;
                }
              })

            Text('F 异常与暂停')
              .fontSize(18)
              .fontWeight(FontWeight.Medium)
              .margin({ top: 16, bottom: 4 })
            Button('进入F 异常与暂停')
              .width('85%')
              .margin({ top: 6 })
              .fontSize(12)
              .onClick(() => {
                this.getUIContext().getRouter().pushUrl({ url: 'pages/ExceptionPage' });
              })
            Button('异常暂停测试')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 异常暂停测试';
                try {
                  let ret = this.scenarios.scenarioPauseOnExceptions();
                  this.statusText = `异常暂停测试: ${ret}`;
                } catch (e) {
                  this.statusText = `异常暂停测试 error: ${e}`;
                }
              })
            Button('未捕获异常')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 未捕获异常';
                this.scenarios.scenarioUncaughtException();
              })
            Button('深调用栈异常')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 深调用栈异常';
                try {
                  let ret = this.scenarios.scenarioDeepCallStack(5);
                  this.statusText = `深调用栈异常: ${ret}`;
                } catch (e) {
                  this.statusText = `深调用栈异常 error: ${e}`;
                }
              })
            Button('嵌套try-catch')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 嵌套try-catch';
                try {
                  let ret = this.scenarios.scenarioNestedTryCatch();
                  this.statusText = `嵌套try-catch: ${ret}`;
                } catch (e) {
                  this.statusText = `嵌套try-catch error: ${e}`;
                }
              })

            Text('G 异步调用栈')
              .fontSize(18)
              .fontWeight(FontWeight.Medium)
              .margin({ top: 16, bottom: 4 })
            Button('进入G 异步调用栈')
              .width('85%')
              .margin({ top: 6 })
              .fontSize(12)
              .onClick(() => {
                this.getUIContext().getRouter().pushUrl({ url: 'pages/AsyncPage' });
              })
            Button('setTimeout异步')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running setTimeout异步';
                try {
                  let ret = this.scenarios.scenarioSetTimeoutAsync();
                  this.statusText = `setTimeout异步: ${ret}`;
                } catch (e) {
                  this.statusText = `setTimeout异步 error: ${e}`;
                }
              })
            Button('PromiseThen')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running PromiseThen';
                try {
                  let ret = this.scenarios.scenarioPromiseThen();
                  this.statusText = `PromiseThen: ${ret}`;
                } catch (e) {
                  this.statusText = `PromiseThen error: ${e}`;
                }
              })
            Button('asyncAwait')
              .width('85%')
              .margin({ top: 8 })
              .onClick(async () => {
                this.statusText = 'running asyncAwait';
                try {
                  let ret = await this.scenarios.scenarioAsyncAwait();
                  this.statusText = `asyncAwait: ${ret}`;
                } catch (e) {
                  this.statusText = `asyncAwait error: ${e}`;
                }
              })
            Button('嵌套Timeout')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 嵌套Timeout';
                try {
                  let ret = this.scenarios.scenarioNestedTimeout();
                  this.statusText = `嵌套Timeout: ${ret}`;
                } catch (e) {
                  this.statusText = `嵌套Timeout error: ${e}`;
                }
              })
            Button('Timeout同步链')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running Timeout同步链';
                try {
                  let ret = this.scenarios.scenarioTimeoutWithSync();
                  this.statusText = `Timeout同步链: ${ret}`;
                } catch (e) {
                  this.statusText = `Timeout同步链 error: ${e}`;
                }
              })
            Button('深Promise链')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 深Promise链';
                try {
                  let ret = this.scenarios.scenarioDeepPromiseChain();
                  this.statusText = `深Promise链: ${ret}`;
                } catch (e) {
                  this.statusText = `深Promise链 error: ${e}`;
                }
              })
            Button('PromiseReject')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running PromiseReject';
                try {
                  let ret = this.scenarios.scenarioPromiseReject();
                  this.statusText = `PromiseReject: ${ret}`;
                } catch (e) {
                  this.statusText = `PromiseReject error: ${e}`;
                }
              })
            Button('PromiseAll')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running PromiseAll';
                try {
                  let ret = this.scenarios.scenarioPromiseAll();
                  this.statusText = `PromiseAll: ${ret}`;
                } catch (e) {
                  this.statusText = `PromiseAll error: ${e}`;
                }
              })

            Text('H Worker调试')
              .fontSize(18)
              .fontWeight(FontWeight.Medium)
              .margin({ top: 16, bottom: 4 })
            Button('进入H Worker调试')
              .width('85%')
              .margin({ top: 6 })
              .fontSize(12)
              .onClick(() => {
                this.getUIContext().getRouter().pushUrl({ url: 'pages/WorkerPage' });
              })
            Button('Worker启动')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running Worker启动';
                try {
                  let ret = this.scenarios.scenarioWorkerStart();
                  this.statusText = `Worker启动: ${ret}`;
                } catch (e) {
                  this.statusText = `Worker启动 error: ${e}`;
                }
              })
            Button('TaskPool模拟')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running TaskPool模拟';
                try {
                  let ret = this.scenarios.scenarioTaskPoolLike();
                  this.statusText = `TaskPool模拟: ${ret}`;
                } catch (e) {
                  this.statusText = `TaskPool模拟 error: ${e}`;
                }
              })
            Button('Worker双启')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running Worker双启';
                try {
                  let ret = this.scenarios.scenarioWorkerDual();
                  this.statusText = `Worker双启: ${ret}`;
                } catch (e) {
                  this.statusText = `Worker双启 error: ${e}`;
                }
              })
            Button('TaskPool抛异常')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running TaskPool抛异常';
                try {
                  this.scenarios.scenarioTaskPoolThrow();
                  this.statusText = 'TaskPool抛异常: done';
                } catch (e) {
                  this.statusText = `TaskPool抛异常 error: ${e}`;
                }
              })
            Button('TaskPool回调')
              .width('85%')
              .margin({ top: 8 })
              .onClick(async () => {
                this.statusText = 'running TaskPool回调';
                try {
                  let ret = await this.scenarios.scenarioTaskPoolAwait();
                  this.statusText = `TaskPool回调: ${ret}`;
                } catch (e) {
                  this.statusText = `TaskPool回调 error: ${e}`;
                }
              })

            Text('I Sendable')
              .fontSize(18)
              .fontWeight(FontWeight.Medium)
              .margin({ top: 16, bottom: 4 })
            Button('进入I Sendable')
              .width('85%')
              .margin({ top: 6 })
              .fontSize(12)
              .onClick(() => {
                this.getUIContext().getRouter().pushUrl({ url: 'pages/SendablePage' });
              })
            Button('Sendable递增')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running Sendable递增';
                try {
                  let ret = this.scenarios.scenarioSendable();
                  this.statusText = `Sendable递增: ${ret}`;
                } catch (e) {
                  this.statusText = `Sendable递增 error: ${e}`;
                }
              })
            Button('Sendable本地')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running Sendable本地';
                try {
                  let ret = this.scenarios.scenarioSendableLocal();
                  this.statusText = `Sendable本地: ${ret}`;
                } catch (e) {
                  this.statusText = `Sendable本地 error: ${e}`;
                }
              })
            Button('Sendable混合')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running Sendable混合';
                try {
                  let ret = this.scenarios.scenarioSendableMixed();
                  this.statusText = `Sendable混合: ${ret}`;
                } catch (e) {
                  this.statusText = `Sendable混合 error: ${e}`;
                }
              })
            Button('SendablePromise')
              .width('85%')
              .margin({ top: 8 })
              .onClick(async () => {
                this.statusText = 'running SendablePromise';
                try {
                  let ret = await this.scenarios.scenarioSendablePromise();
                  this.statusText = `SendablePromise: ${ret}`;
                } catch (e) {
                  this.statusText = `SendablePromise error: ${e}`;
                }
              })

            Text('J 跨模块调试')
              .fontSize(18)
              .fontWeight(FontWeight.Medium)
              .margin({ top: 16, bottom: 4 })
            Button('进入J 跨模块调试')
              .width('85%')
              .margin({ top: 6 })
              .fontSize(12)
              .onClick(() => {
                this.getUIContext().getRouter().pushUrl({ url: 'pages/CrossModulePage' });
              })
            Button('跨HAR工具')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 跨HAR工具';
                try {
                  let ret = this.scenarios.scenarioCrossModuleHar();
                  this.statusText = `跨HAR工具: ${ret}`;
                } catch (e) {
                  this.statusText = `跨HAR工具 error: ${e}`;
                }
              })
            Button('跨模块递归')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 跨模块递归';
                try {
                  let ret = this.scenarios.scenarioCrossModuleRecurse();
                  this.statusText = `跨模块递归: ${ret}`;
                } catch (e) {
                  this.statusText = `跨模块递归 error: ${e}`;
                }
              })
            Button('跨模块异步')
              .width('85%')
              .margin({ top: 8 })
              .onClick(async () => {
                this.statusText = 'running 跨模块异步';
                try {
                  let ret = await this.scenarios.scenarioCrossModuleAsync();
                  this.statusText = `跨模块异步: ${ret}`;
                } catch (e) {
                  this.statusText = `跨模块异步 error: ${e}`;
                }
              })
            Button('跨模块步入')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 跨模块步入';
                try {
                  let ret = this.scenarios.scenarioCrossModuleStep();
                  this.statusText = `跨模块步入: ${ret}`;
                } catch (e) {
                  this.statusText = `跨模块步入 error: ${e}`;
                }
              })
            Button('跨模块对象')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 跨模块对象';
                try {
                  let ret = this.scenarios.scenarioCrossModuleModel();
                  this.statusText = `跨模块对象: ${ret}`;
                } catch (e) {
                  this.statusText = `跨模块对象 error: ${e}`;
                }
              })
            Button('HSP模拟')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running HSP模拟';
                try {
                  let ret = this.scenarios.scenarioCrossHspSim();
                  this.statusText = `HSP模拟: ${ret}`;
                } catch (e) {
                  this.statusText = `HSP模拟 error: ${e}`;
                }
              })
            Button('HSP异步')
              .width('85%')
              .margin({ top: 8 })
              .onClick(async () => {
                this.statusText = 'running HSP异步';
                try {
                  let ret = await this.scenarios.scenarioCrossHspAsync();
                  this.statusText = `HSP异步: ${ret}`;
                } catch (e) {
                  this.statusText = `HSP异步 error: ${e}`;
                }
              })
            Button('HSP链式')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running HSP链式';
                try {
                  let ret = this.scenarios.scenarioCrossHarHspChain();
                  this.statusText = `HSP链式: ${ret}`;
                } catch (e) {
                  this.statusText = `HSP链式 error: ${e}`;
                }
              })
            Button('HSP递归')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running HSP递归';
                try {
                  let ret = this.scenarios.scenarioCrossHspRecurse();
                  this.statusText = `HSP递归: ${ret}`;
                } catch (e) {
                  this.statusText = `HSP递归 error: ${e}`;
                }
              })

            Text('K 源码脚本')
              .fontSize(18)
              .fontWeight(FontWeight.Medium)
              .margin({ top: 16, bottom: 4 })
            Button('进入K 源码脚本')
              .width('85%')
              .margin({ top: 6 })
              .fontSize(12)
              .onClick(() => {
                this.getUIContext().getRouter().pushUrl({ url: 'pages/ScriptPage' });
              })
            Button('脚本源码目标')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 脚本源码目标';
                try {
                  let ret = this.scenarios.scenarioScriptSourceTarget();
                  this.statusText = `脚本源码目标: ${ret}`;
                } catch (e) {
                  this.statusText = `脚本源码目标 error: ${e}`;
                }
              })

            Text('L WebSocket')
              .fontSize(18)
              .fontWeight(FontWeight.Medium)
              .margin({ top: 16, bottom: 4 })
            Button('进入L WebSocket')
              .width('85%')
              .margin({ top: 6 })
              .fontSize(12)
              .onClick(() => {
                this.getUIContext().getRouter().pushUrl({ url: 'pages/WebSocketPage' });
              })

            Text('M 跨模块交互')
              .fontSize(18)
              .fontWeight(FontWeight.Medium)
              .margin({ top: 16, bottom: 4 })
            Button('进入M 跨模块交互')
              .width('85%')
              .margin({ top: 6 })
              .fontSize(12)
              .onClick(() => {
                this.getUIContext().getRouter().pushUrl({ url: 'pages/CrossInteractPage' });
              })
            Button('CPU Profiler')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running CPU Profiler';
                try {
                  let ret = this.scenarios.scenarioProfilerTest();
                  this.statusText = `CPU Profiler: ${ret}`;
                } catch (e) {
                  this.statusText = `CPU Profiler error: ${e}`;
                }
              })
            Button('Heap Alloc')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running Heap Alloc';
                try {
                  let ret = this.scenarios.scenarioHeapAllocTest();
                  this.statusText = `Heap Alloc: ${ret}`;
                } catch (e) {
                  this.statusText = `Heap Alloc error: ${e}`;
                }
              })

            Text('N 稳定性')
              .fontSize(18)
              .fontWeight(FontWeight.Medium)
              .margin({ top: 16, bottom: 4 })
            Button('进入N 稳定性')
              .width('85%')
              .margin({ top: 6 })
              .fontSize(12)
              .onClick(() => {
                this.getUIContext().getRouter().pushUrl({ url: 'pages/StabilityPage' });
              })
            Button('稳定性压力')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 稳定性压力';
                try {
                  let ret = this.scenarios.scenarioStabilityChurn();
                  this.statusText = `稳定性压力: ${ret}`;
                } catch (e) {
                  this.statusText = `稳定性压力 error: ${e}`;
                }
              })

            Text('O Spec覆盖')
              .fontSize(18)
              .fontWeight(FontWeight.Medium)
              .margin({ top: 16, bottom: 4 })
            Button('进入O Spec覆盖')
              .width('85%')
              .margin({ top: 6 })
              .fontSize(12)
              .onClick(() => {
                this.getUIContext().getRouter().pushUrl({ url: 'pages/SpecPage' });
              })
            Button('块级遮蔽')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 块级遮蔽';
                try {
                  let ret = this.scenarios.scenarioBlockShadow();
                  this.statusText = `块级遮蔽: ${ret}`;
                } catch (e) {
                  this.statusText = `块级遮蔽 error: ${e}`;
                }
              })
            Button('if-else分支')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running if-else分支';
                try {
                  let ret = this.scenarios.scenarioIfElse(true);
                  this.statusText = `if-else分支: ${ret}`;
                } catch (e) {
                  this.statusText = `if-else分支 error: ${e}`;
                }
              })
            Button('if-else假分支')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running if-else假分支';
                try {
                  let ret = this.scenarios.scenarioIfElse(false);
                  this.statusText = `if-else假分支: ${ret}`;
                } catch (e) {
                  this.statusText = `if-else假分支 error: ${e}`;
                }
              })
            Button('for-of迭代')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running for-of迭代';
                try {
                  let ret = this.scenarios.scenarioForOf();
                  this.statusText = `for-of迭代: ${ret}`;
                } catch (e) {
                  this.statusText = `for-of迭代 error: ${e}`;
                }
              })
            Button('try-finally')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running try-finally';
                try {
                  let ret = this.scenarios.scenarioTryFinally();
                  this.statusText = `try-finally: ${ret}`;
                } catch (e) {
                  this.statusText = `try-finally error: ${e}`;
                }
              })
            Button('枚举值')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 枚举值';
                try {
                  let ret = this.scenarios.scenarioEnumUse();
                  this.statusText = `枚举值: ${ret}`;
                } catch (e) {
                  this.statusText = `枚举值 error: ${e}`;
                }
              })
            Button('虚分派')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 虚分派';
                try {
                  let ret = this.scenarios.scenarioOverrideDispatch();
                  this.statusText = `虚分派: ${ret}`;
                } catch (e) {
                  this.statusText = `虚分派 error: ${e}`;
                }
              })
            Button('重载值测试')
              .width('85%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 重载值测试';
                try {
                  let ret = this.scenarios.scenarioReloadTest();
                  this.statusText = `重载值测试: ${ret}`;
                } catch (e) {
                  this.statusText = `重载值测试 error: ${e}`;
                }
              })
        }
        .width('100%')
      }
      .layoutWeight(1)
    }
    .width('100%')
    .height('100%')
  }
}
