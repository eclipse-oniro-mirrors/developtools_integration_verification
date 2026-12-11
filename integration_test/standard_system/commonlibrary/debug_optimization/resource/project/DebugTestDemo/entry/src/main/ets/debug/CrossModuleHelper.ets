/**
 * CrossModuleHelper.ets — J 跨模块调试（同包内模拟 HAR 工具层）
 * 断点设在本文件，从 entry DebugScenarios 调用，验证跨文件 CallFrame。
 */

export const HAR_MODULE_CONSTANT: number = 42;

export class HarDataModel {
  public value: number = 0;

  constructor(seed: number) {
    this.value = seed; // @breakpoint J07
  }
}

export class CrossModuleHelper {
  static process(value: number): number {
    let doubled: number = value * 2;
    let result: number = doubled + 1; // @breakpoint J06
    return result;
  }

  static recursiveSum(n: number): number {
    if (n <= 0) {
      return 0; // @breakpoint J04 leaf
    }
    return n + CrossModuleHelper.recursiveSum(n - 1);
  }

  static async asyncProcess(value: number): Promise<number> {
    let local: number = value;
    await Promise.resolve(local);
    let out: number = local + 10; // @breakpoint J05
    return out;
  }
}

export function harUtilEntry(x: number): number {
  return CrossModuleHelper.process(x);
}
