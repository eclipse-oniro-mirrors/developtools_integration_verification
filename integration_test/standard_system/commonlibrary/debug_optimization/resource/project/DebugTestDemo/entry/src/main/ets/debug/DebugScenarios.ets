/**
 * DebugScenarios.ets — ArkTS Debug 全维度场景（对应 docs/11 A–O）
 *
 * CDP setBreakpointByUrl 的 line_number 为编译后 .ts 的 0-based 行号。
 * 以 entry/.../debug/DebugScenarios.ts 为准；改本文件后需重建并核对。
 * 标记 // @breakpoint 的行为推荐断点位置。
 */

import { CrossModuleHelper, HarDataModel, harUtilEntry, HAR_MODULE_CONSTANT } from './CrossModuleHelper';
import {
  hspSimProcess,
  HspSimModel,
  hspSimAsync,
  hspSimRecurse,
  HSP_MODULE_TAG
} from './HspSimHelper';
import { runSendableIncrement, runSendablePromise, SendableCounter } from './SendableHelper';
import { worker } from '@kit.ArkTS';

enum SpecColor {
  Red = 1,
  Green = 2,
  Blue = 3
}

class SpecBase {
  name(): string {
    return 'base';
  }
}

class SpecDerived extends SpecBase {
  name(): string {
    return 'derived'; // @breakpoint O13
  }
}

class EvalPet {
  public kind: string = 'pet';
}

class EvalCat extends EvalPet {
  public kind: string = 'cat';
}

export class DebugScenarios {
  private counter: number = 0;
  private evalCounter: number = 7;

  // ========== A/B 会话与断点 ==========

  /** B01 断点命中 */
  scenarioBreakpointTest(): number {
    let a: number = 10;
    let b: number = 20;
    let result: number = a + b; // @breakpoint B01
    this.counter++;
    return result;
  }

  /** A 状态机 / 符号断点目标 */
  scenarioThreeStateMachine(): string {
    let state: number = 0;
    for (let i = 0; i < 3; i++) {
      state = (state + 1) % 3; // @breakpoint A/B17
    }
    return `state-${state}`;
  }

  // ========== C 单步 ==========

  scenarioStepping(): number {
    let x: number = 1;
    let y: number = this.funcA(x); // @breakpoint C01
    return x + y;
  }

  funcA(val: number): number {
    let a: number = val + 1;
    let b: number = this.funcB(a); // @breakpoint C02
    return a + b;
  }

  funcB(val: number): number {
    let c: number = val * 2;
    return c;
  }

  /** C05 continueToLocation / C09 smartStepInto 多调用同行 */
  scenarioSmartStep(): number {
    let a: number = this.funcB(1);
    let b: number = this.funcB(2);
    let c: number = a + b; // @breakpoint C05
    return c;
  }

  // ========== E 表达式求值 ==========

  testLocalScope(): number {
    let localVar: number = 10;
    const localConst: string = 'hello';
    let a: number = 3;
    let b: number = 7;
    let result: number = a + b + localVar;
    return result; // @breakpoint E
  }

  // ========== F 异常 ==========

  scenarioPauseOnExceptions(): void {
    let caught: boolean = false;
    try {
      throw new Error('test exception for pause on exceptions'); // @breakpoint F05
    } catch (e) {
      caught = true;
    }
    if (!caught) {
      throw new Error('exception was not caught');
    }
  }

  scenarioUncaughtException(): void {
    throw new Error('uncaught test exception'); // @breakpoint F16
  }

  scenarioDeepCallStack(depth: number = 5): number {
    if (depth <= 0) {
      throw new Error('deep call stack exception');
    }
    return this.scenarioDeepCallStack(depth - 1) + 1;
  }

  scenarioNestedTryCatch(): string {
    try {
      try {
        throw new Error('inner throw'); // @breakpoint F12
      } catch (inner) {
        throw new Error('rethrow outer');
      }
    } catch (outer) {
      return 'caught';
    }
  }

  // ========== D DropFrame ==========

  scenarioDropFrame(depth: number = 5): number {
    if (depth <= 0) {
      let base: number = 1; // @breakpoint D01/D02/D04
      return base;
    }
    let child: number = this.scenarioDropFrame(depth - 1);
    return child + depth; // @breakpoint D07 调用者回退点
  }

  // ========== G 异步调用栈 ==========

  scenarioSetTimeoutAsync(): void {
    setTimeout((): void => {
      let v: number = 42; // @breakpoint G04
      this.counter = v;
    }, 50);
  }

  scenarioPromiseThen(): void {
    Promise.resolve(7).then((v: number): void => {
      let x: number = v + 1; // @breakpoint G07
      this.counter = x;
    });
  }

  async scenarioAsyncAwait(): Promise<number> {
    let a: number = 1;
    await Promise.resolve(a);
    let b: number = a + 10; // @breakpoint G08
    return b;
  }

  scenarioNestedTimeout(): void {
    setTimeout((): void => {
      setTimeout((): void => {
        setTimeout((): void => {
          let deep: number = 3; // @breakpoint G05
          this.counter = deep;
        }, 20);
      }, 20);
    }, 20);
  }

  /** G06：同步栈衔接 setTimeout */
  scenarioTimeoutWithSync(): void {
    let prep: number = this._g06SyncPrep();
    setTimeout((): void => {
      let v: number = prep; // @breakpoint G06
      this.counter = v;
    }, 50);
  }

  private _g06SyncPrep(): number {
    return 6;
  }

  /** G09：Promise 链深度 >8 */
  scenarioDeepPromiseChain(): void {
    let p: Promise<number> = Promise.resolve(0);
    p = p.then((v: number): number => v + 1);
    p = p.then((v: number): number => v + 1);
    p = p.then((v: number): number => v + 1);
    p = p.then((v: number): number => v + 1);
    p = p.then((v: number): number => v + 1);
    p = p.then((v: number): number => v + 1);
    p = p.then((v: number): number => v + 1);
    p = p.then((v: number): number => v + 1);
    p = p.then((v: number): number => v + 1);
    p = p.then((v: number): number => v + 1);
    p = p.then((v: number): number => v + 1);
    p = p.then((v: number): number => v + 1);
    p.then((v: number): void => {
      let deep: number = v; // @breakpoint G09
      this.counter = deep;
    });
  }

  /** G10：Promise reject → catch */
  scenarioPromiseReject(): void {
    Promise.reject(new Error('g10-reject')).catch((e: Error): void => {
      let msg: string = e.message; // @breakpoint G10
      this.counter = msg.length;
    });
  }

  /** G11：Promise.all */
  scenarioPromiseAll(): void {
    Promise.all([Promise.resolve(1), Promise.resolve(2)]).then((arr: number[]): void => {
      let s: number = arr[0] + arr[1]; // @breakpoint G11
      this.counter = s;
    });
  }

  // ========== H Worker / TaskPool ==========

  scenarioWorkerStart(): string {
    try {
      let tw = new worker.ThreadWorker('entry/ets/workers/DebugWorker.ets'); // @breakpoint H06
      tw.postMessage(20);
      tw.onmessage = (): void => {
        tw.terminate();
      };
      return 'worker-started';
    } catch (e) {
      return `worker-error:${e}`;
    }
  }

  /** H02：连续启两个 Worker（独立 VM） */
  scenarioWorkerDual(): string {
    try {
      let w1 = new worker.ThreadWorker('entry/ets/workers/DebugWorker.ets');
      w1.postMessage(10);
      w1.onmessage = (): void => {
        w1.terminate();
      };
      let w2 = new worker.ThreadWorker('entry/ets/workers/DebugWorker.ets');
      w2.postMessage(15);
      w2.onmessage = (): void => {
        w2.terminate();
      };
      return 'worker-dual-started';
    } catch (e) {
      return `worker-dual-error:${e}`;
    }
  }

  scenarioTaskPoolLike(): number {
    return this._taskPoolWork(100);
  }

  private _taskPoolWork(n: number): number {
    let total: number = 0;
    for (let i = 0; i < n; i++) {
      total += i; // @breakpoint H07
    }
    return total; // @breakpoint H08 调用者回退/步出点
  }

  /** H09：模拟 TaskPool 任务抛错 */
  scenarioTaskPoolThrow(): void {
    throw new Error('h09-taskpool-throw'); // @breakpoint H09
  }

  /** H10：await 恢复点（主线程回调） */
  async scenarioTaskPoolAwait(): Promise<number> {
    let v: number = await Promise.resolve(42);
    let done: number = v; // @breakpoint H10
    return done;
  }

  // ========== I Sendable ==========

  scenarioSendable(): number {
    return runSendableIncrement();
  }

  scenarioSendableLocal(): number {
    let obj: SendableCounter = new SendableCounter();
    return obj.increment();
  }

  /** I08：显式非 Sendable 调用帧 */
  scenarioSendableMixed(): number {
    let bridge: number = 1; // @breakpoint I08 bridge
    return bridge + runSendableIncrement();
  }

  /** I09：Sendable + Promise */
  async scenarioSendablePromise(): Promise<number> {
    return await runSendablePromise();
  }

  // ========== J 跨模块 ==========

  scenarioCrossModuleHar(): number {
    return harUtilEntry(5); // calls CrossModuleHelper.process — J01/J06
  }

  /** J02：entry 行断点 → stepInto 进 HAR 层 */
  scenarioCrossModuleStep(): number {
    let tag: number = HAR_MODULE_CONSTANT; // @breakpoint J02
    return harUtilEntry(tag % 10);
  }

  scenarioCrossModuleRecurse(): number {
    return CrossModuleHelper.recursiveSum(5);
  }

  async scenarioCrossModuleAsync(): Promise<number> {
    return await CrossModuleHelper.asyncProcess(3);
  }

  scenarioCrossModuleModel(): number {
    let m: HarDataModel = new HarDataModel(7);
    return m.value;
  }

  /** J09：模拟 HSP 模块函数 */
  scenarioCrossHspSim(): number {
    return hspSimProcess(2);
  }

  async scenarioCrossHspAsync(): Promise<number> {
    return await hspSimAsync(4);
  }

  scenarioCrossHspRecurse(): number {
    return hspSimRecurse(3);
  }

  /** J15：entry → HAR → HSP 链 */
  scenarioCrossHarHspChain(): number {
    let har: number = harUtilEntry(2);
    let hsp: number = hspSimProcess(har);
    return hsp + HSP_MODULE_TAG.length;
  }

  /** J16：HSP 路径冒烟（无真卸载） */
  scenarioCrossHspSmoke(): string {
    let m: HspSimModel = new HspSimModel(1);
    return HSP_MODULE_TAG + ':' + m.id;
  }

  // ========== K 脚本源码 ==========

  scenarioScriptSourceTarget(): string {
    let msg: string = 'script-source-ok'; // @breakpoint K07
    return msg;
  }

  // ========== M Profiler 共存触发 ==========

  scenarioProfilerTest(): number {
    let total: number = 0;
    for (let i = 0; i < 100000; i++) {
      total += i * 2; // @breakpoint M
    }
    return total;
  }

  scenarioHeapAllocTest(): number[] {
    let arr: number[] = [];
    for (let i = 0; i < 10000; i++) {
      arr.push(i); // @breakpoint M
    }
    return arr;
  }

  // ========== N 稳定性压力 ==========

  scenarioStabilityChurn(): number {
    let sum: number = 0;
    for (let i = 0; i < 50; i++) {
      sum += i; // @breakpoint N09
    }
    return sum;
  }

  // ========== O Spec 覆盖 ==========

  scenarioBlockShadow(): number {
    let x: number = 1;
    {
      let x: number = 2; // @breakpoint O01
      return x;
    }
  }

  scenarioIfElse(flag: boolean): number {
    if (flag) {
      let t: number = 1; // @breakpoint O25 then
      return t;
    } else {
      let f: number = 0; // @breakpoint O25 else
      return f;
    }
  }

  scenarioForOf(): number {
    let arr: number[] = [1, 2, 3];
    let sum: number = 0;
    for (let n of arr) {
      sum += n; // @breakpoint O26
    }
    return sum;
  }

  scenarioTryFinally(): string {
    let s: string = 'start';
    try {
      s = 'try'; // @breakpoint O28 try
    } finally {
      s = 'finally'; // @breakpoint O28 finally
    }
    return s;
  }

  scenarioEnumUse(): number {
    let c: SpecColor = SpecColor.Green;
    let v: number = c as number; // @breakpoint O37
    return v;
  }

  scenarioOverrideDispatch(): string {
    let b: SpecBase = new SpecDerived();
    return b.name();
  }

  // ========== 热重载 ==========

  public static reloadValue: string = 'before-reload';

  scenarioReloadTest(): string {
    return DebugScenarios.reloadValue; // @breakpoint reload
  }

  /** D03/D11/D12: let 赋值(stlexvar) + 内层 let(newlexenv) + 递归 DropFrame（追加在文件尾，避免打乱既有行号） */
  scenarioDropFrameLex(depth: number = 3): number {
    let lex: number = 10;
    lex = lex + depth; // stlexvar
    if (depth <= 0) {
      let boxed: number = lex; // @breakpoint D03/D11/D12 newlexenv
      return boxed;
    }
    return this.scenarioDropFrameLex(depth - 1) + lex;
  }

  /** E 表达式求值丰富场景（02-B/C/D/G/J）；追加在文件尾避免打乱既有行号 */
  scenarioEvaluateRich(): number {
    let n: number = 42;
    let s: string = 'ark';
    let flag: boolean = true;
    let nothing: null = null;
    let arr: number[] = [1, 2, 3];
    let obj: Record<string, number> = { 'x': 1, 'y': 2 };
    let sum: number = n + arr[0];
    let msg: string = `${s}-${n}`;
    let coalesced: number = (nothing as number | null) ?? 7;
    let opt: number | undefined = undefined;
    let chain: number = obj['x'] ?? 0;
    let optMiss: number = (obj['z'] as number | undefined) ?? 5;
    let mixed: number = flag ? sum : 0;
    let withOpt: number = mixed + optMiss + (opt ?? 0);
    return withOpt; // @breakpoint E-rich
  }

  /** E 闭包/内层帧求值（02-A 闭包） */
  scenarioEvaluateClosure(): number {
    return this.evalClosureInner(5, 100);
  }

  evalClosureInner(x: number, outer: number): number {
    let y: number = x + outer; // @breakpoint E-closure
    return y;
  }

  /** 02-E09~E11 解构可读性 */
  scenarioEvaluateDestruct(): number {
    let src: number[] = [10, 20, 30];
    let first: number = src[0];
    let second: number = src[1];
    let bag: Record<string, number> = { 'u': 1, 'v': 2 };
    let u: number = bag['u'];
    let v: number = bag['v'];
    let merged: number = first + second + u + v;
    return merged; // @breakpoint E-destruct
  }

  /** 02-F this 绑定 */
  scenarioEvaluateThis(): number {
    let step: number = this.evalCounter + this.counter; // @breakpoint E-this
    return step;
  }

  /** 02-B10~B14 枚举 / 联合 / 泛型擦除 */
  scenarioEvaluateTypes(): number {
    let c: SpecColor = SpecColor.Red;
    let u: number | string = 42;
    let erased: number[] = [1, 2, 3];
    let unionPick: number = (typeof u === 'number') ? (u as number) : 0;
    let tag: number = c;
    let out: number = unionPick + tag + erased[0]; // @breakpoint E-types
    return out;
  }

  /** 02-J01~J21 类 / instanceof / cast（Evaluate 子集） */
  scenarioEvaluateClass(): number {
    let c: EvalCat = new EvalCat();
    let k: string = c.kind;
    let len: number = k.length; // @breakpoint E-class
    return len;
  }

  /** docs/03 条件断点：0..99 循环（A01/A02/A07/A08 等） */
  scenarioLoopWithCounter(): number {
    let sum: number = 0;
    for (let i: number = 0; i < 100; i++) {
      sum += i; // @breakpoint 03-A loop body
    }
    return sum;
  }

  /** docs/03 条件断点：0..9 短循环（A03–A06 自动化，避免 100 次 pause） */
  scenarioLoopWithCounterShort(): number {
    let sum: number = 0;
    for (let i: number = 0; i < 10; i++) {
      sum += i; // @breakpoint 03-A-short loop body
    }
    return sum;
  }

  /** docs/03-B02：平方循环（0..24，squared>200 自 i=15 起命中） */
  scenarioLoopWithArithmetic(): number {
    let sum: number = 0;
    for (let i: number = 0; i < 25; i++) {
      let squared: number = i * i;
      sum += squared; // @breakpoint 03-B-arith loop body
    }
    return sum;
  }

  /** docs/03-B04/B05：字符串数组条件 */
  scenarioLoopWithStringCondition(): number {
    let items: string[] = ['apple', 'banana', 'cherry', 'orange', 'kiwi'];
    let total: number = 0;
    for (let idx: number = 0; idx < items.length; idx++) {
      let item: string = items[idx];
      total += item.length; // @breakpoint 03-B-string loop body
    }
    return total;
  }
}
