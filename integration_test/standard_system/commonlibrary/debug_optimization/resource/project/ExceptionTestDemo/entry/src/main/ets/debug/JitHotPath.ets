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
/** CP-08: debug 包 JIT 热点路径；崩溃前经多次 JIT 可编译循环。 */
import nativeCrash from 'libentry.so';

export function jitHotInner(seed: number): number {
    let x = seed >>> 0;
    for (let i = 0; i < 8000; i++) {
        x = ((x * 1103515245) + 12345) >>> 0;
        x ^= (x << 13) >>> 0;
        x ^= (x >>> 17);
        x ^= (x << 5) >>> 0;
    }
    return x;
}

export function jitHotOuter(rounds: number): number {
    let acc = 1;
    for (let r = 0; r < rounds; r++) {
        acc = jitHotInner(acc + r);
    }
    return acc;
}

/** 经 JIT 热点再进入 native SIGSEGV */
export function jitCrashDispatch(): void {
    const acc = jitHotOuter(24);
    if (acc === -1) {
        return;
    }
    nativeCrash.triggerSegv();
}
