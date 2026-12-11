/**
 * 新增/删除“类”测试点的真实目标模块。
 *
 * 面板用 `import * as SymbolTargets` 拿到本模块的命名空间对象，
 * 再按名字运行时查找类：补丁前只有占位类、补丁后才真的有 NewClass，
 * 删除类则补丁后查不到 OldClass —— 判定依据是运行时的 typeof，不是预置文案。
 */

export class NewClassSlot { static make(): string { return 'slot'; } } // C11

export class OldClass { static make(): string { return 'old'; } } // C12

export function symbolModuleTag(): string {
  return 'SymbolTargets';
}
