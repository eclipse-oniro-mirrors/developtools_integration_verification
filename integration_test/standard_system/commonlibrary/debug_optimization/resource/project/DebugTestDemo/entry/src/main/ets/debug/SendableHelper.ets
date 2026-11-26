/**
 * SendableHelper.ets — I Sendable 对象调试场景（docs/11 §I）
 */

@Sendable
export class SendableCounter {
  public id: string = 'sendable-1';
  public count: number = 0;

  increment(): number {
    this.count = this.count + 1;
    let cur: number = this.count; // @breakpoint I01/I02/I03/I05/I06
    return cur;
  }

  getCount(): number {
    return this.count;
  }
}

/** 非 Sendable 包装：制造 I08 混合帧（caller 非 Sendable + increment Sendable） */
export function runSendableIncrement(): number {
  let obj: SendableCounter = new SendableCounter();
  let before: number = obj.getCount(); // @breakpoint I08 non-sendable frame
  let after: number = obj.increment();
  return before + after;
}

/** Promise 链 + Sendable：I09 边界 */
export async function runSendablePromise(): Promise<number> {
  let obj: SendableCounter = new SendableCounter();
  let v: number = await Promise.resolve(obj.increment());
  let done: number = v; // @breakpoint I09 after await
  return done;
}
