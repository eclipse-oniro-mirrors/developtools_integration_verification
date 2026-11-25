/*
 * Copyright (c) 2026 Huawei Device Co., Ltd.
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

/**
 * 按名字读取运行时对象上的成员（热重载观测用）。
 *
 * 为什么单独放在 .ts：ArkTS 侧不允许动态键访问，若在 .ets 里用 ArkTS 的动态类型标注，
 * 会命中 ArkTS 编码规范的禁止项（G.EXT.02）。这里只用纯 TS 的键访问，
 * 面板侧传进来的是当前已加载代码里的真实对象，所以读到的仍是真实运行时状态。
 */

type MemberTable = { [key: string]: Object | undefined };

/** 类对象的成员表：按名字取未知成员用变量下标，取已知的 make 用点号 */
interface ClassMemberTable {
  make: Object;
}

/** 函数成员真实调用一次，返回 `名称()=结果`；缺失成员返回真实失败原因 */
export function symbolText(target: Object, name: string): string {
  const table = target as MemberTable;
  const member = table[name];
  if (typeof member === 'function') {
    const value = (member as Function)();
    return name + '()=' + String(value);
  }
  if (member === undefined) {
    try {
      (member as Function)();
    } catch (err) {
      return name + ': 符号缺失（typeof=undefined，调用抛出 ' + String(err) + '）';
    }
    return name + ': 符号缺失（typeof=undefined）';
  }
  return name + '=' + String(member);
}

/** 类符号是否存在（新增/删除类的真实判定），存在则真的调一次它的 make() */
export function classText(target: Object, name: string): string {
  const table = target as MemberTable;
  const cls = table[name];
  if (typeof cls !== 'function') {
    return name + ': 类缺失（typeof=' + typeof cls + '）';
  }
  const makeMember = (cls as unknown as ClassMemberTable).make;
  const value = (makeMember as Function)();
  return name + ': 类已定义（make=' + String(value) + '）';
}

/** 真实实例上读指定字段，字段不存在时如实说明 */
export function fieldText(target: Object, label: string, field: string): string {
  const table = target as MemberTable;
  const value = table[field];
  if (value === undefined) {
    return label + '.' + field + ': 未定义（字段不存在）';
  }
  return label + '.' + field + '=' + String(value);
}
