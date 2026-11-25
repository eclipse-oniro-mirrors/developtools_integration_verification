/**
 * 渲染态回读表：由真实渲染的被测组件在 aboutToAppear / @Watch 回调里写入，
 * 面板行只读这里 —— 值来自“组件真的渲染过之后的状态”，不是面板里预置的文案。
 *
 * 未渲染时返回空串，面板显示「未渲染（面板未渲染被测组件）」，这本身也是真实状态。
 */
export class ProbeStore {
  private static values: Map<string, string> = new Map<string, string>();

  static set(id: string, value: string): void {
    ProbeStore.values.set(id, value);
  }

  static get(id: string): string {
    const value: string | undefined = ProbeStore.values.get(id);
    if (value === undefined) {
      return '';
    }
    return value;
  }

  static has(id: string): boolean {
    return ProbeStore.values.has(id);
  }
}
