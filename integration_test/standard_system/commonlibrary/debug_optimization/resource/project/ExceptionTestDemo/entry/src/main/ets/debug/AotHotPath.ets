/*
 * Copyright (c) 2026 Shenzhen Kaihong Digital Industry Development Co., Ltd.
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
/** CP-07/CP-09: 热点路径供 AOT/PGO 采集；崩溃前走 AOT 可编译的纯 ArkTS 循环。 */
import nativeCrash from 'libentry.so';

export function aotWarmupTick(seed: number): number {
    let x = seed >>> 0;
    for (let i = 0; i < 4000; i++) {
        x = ((x * 1664525) + 1013904223) >>> 0;
    }
    return x;
}

/** 经热点函数再进入 native SIGSEGV，便于 AOT 帧 + native 帧混栈 */
export function aotCrashDispatch(): void {
    let acc = 0;
    for (let r = 0; r < 8; r++) {
        acc = aotWarmupTick(acc + r);
    }
    if (acc === -1) {
        return;
    }
    nativeCrash.triggerSegv();
}
