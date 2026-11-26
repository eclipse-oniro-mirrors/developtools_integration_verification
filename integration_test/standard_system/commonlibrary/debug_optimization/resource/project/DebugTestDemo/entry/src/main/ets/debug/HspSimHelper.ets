/**
 * HspSimHelper.ets — 同 HAP 内第二脚本，模拟 HSP 跨模块路径（docs/11 J09–J16）
 */

export const HSP_MODULE_TAG: string = 'hsp-sim-v1';

export function hspSimProcess(value: number): number {
  let scaled: number = value * 10;
  let out: number = scaled + 1; // @breakpoint J09
  return out;
}

export class HspSimModel {
  public id: number = 0;

  constructor(seed: number) {
    this.id = seed + 1000; // @breakpoint J14 aboutToAppear 等效构造
  }

  merge(other: number): number {
    return this.id + other;
  }
}

export async function hspSimAsync(value: number): Promise<number> {
  let local: number = value;
  await Promise.resolve(local);
  let done: number = local + 5; // @breakpoint J13
  return done;
}

export function hspSimRecurse(n: number): number {
  if (n <= 0) {
    return 0;
  }
  return n + hspSimRecurse(n - 1); // @breakpoint J12 inner
}
