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
/** 异常回栈验证专用场景（JSCrash / AppFreeze / CPPCrash / Native→JSCrash） */
import nativeCrash from 'libentry.so';
import { resourceManager } from '@kit.LocalizationKit';
import { aotWarmupTick, aotCrashDispatch } from './AotHotPath';
import { jitHotOuter, jitCrashDispatch } from './JitHotPath';
import { LifecycleFreezeFlag } from './LifecycleFreezeFlag';

export interface NjResourceReader {
    getStringByNameSync(name: string): string;
}

export class NjHostResourceReader implements NjResourceReader {
    private readonly rm: resourceManager.ResourceManager;

    constructor(rm: resourceManager.ResourceManager) {
        this.rm = rm;
    }

    getStringByNameSync(name: string): string {
        return this.rm.getStringByNameSync(name);
    }
}

class ProxyRejectHandler implements ProxyHandler<Object> {
    set(_target: Object, _propertyKey: string, _value: ESObject): boolean {
        throw new TypeError('proxy reject');
    }
}

class CircularJsonHolder {
    name: string = 'nj';
    self: CircularJsonHolder | null = null;
}

export class ExceptionScenarios {
    /** TC-JS baseline: 未捕获 Error → jscrash faultlog */
    scenarioUncaughtException(): void {
        throw new Error('uncaught test exception');
    }

    scenarioUncaughtTypeError(): void {
        throw new TypeError('uncaught type error');
    }

    scenarioUncaughtRangeError(): void {
        throw new RangeError('uncaught range error');
    }

    scenarioUncaughtCustomError(): void {
        throw new Error('custom error message');
    }

    scenarioSourceMapThrow(): void {
        throw new Error('source_map_test');
    }

    scenarioCrashChainDeep(): void {
        this.chainLevelA();
    }

    private chainLevelA(): void {
        this.chainLevelB();
    }

    private chainLevelB(): void {
        this.chainLevelC();
    }

    private chainLevelC(): void {
        throw new Error('crash chain deep');
    }

    scenarioAsyncChainUncaught(): void {
        Promise.resolve(1)
            .then(() => this.asyncChainStep())
            .then(() => {
                throw new Error('async_chain');
            });
        // 部分版本 Promise 拒绝不落 jscrash，补一条宏任务未捕获异常
        setTimeout(() => {
            throw new Error('async_chain');
        }, 0);
    }

    private asyncChainStep(): Promise<number> {
        return Promise.resolve(2);
    }

    scenarioCaughtNoCrash(): string {
        try {
            throw new Error('caught inner');
        } catch (e) {
            return `caught:${(e as Error).message}`;
        }
    }

    scenarioAsyncAwaitUncaught(): void {
        this.launchAsyncThrowWorker();
    }

    private launchAsyncThrowWorker(): void {
        (async () => {
            await this.asyncThrowWorker();
        })();
        // 与异步链场景一致：部分版本 Promise 拒绝不落 jscrash，补宏任务未捕获
        setTimeout(() => {
            throw new Error('async_throw');
        }, 50);
    }

    private async asyncThrowWorker(): Promise<void> {
        await Promise.resolve();
        throw new Error('async_throw');
    }

    blockMainThreadMs(ms: number): void {
        const deadline = Date.now() + ms;
        while (Date.now() < deadline) {
        }
    }

    scenarioFreezeBlock3s(): void {
        // 与 6s 场景同量级阻塞；Reason 是否含 3S 由系统判定（本机可能统一报 6S）
        this.blockMainThreadMs(12000);
    }

    scenarioFreezeBlock6s(): void {
        this.blockMainThreadMs(12000);
    }

    scenarioFreezeChainEntry(): void {
        this.freezeProcessData();
    }

    freezeProcessData(): void {
        this.freezeHeavyLoop();
    }

    freezeHeavyLoop(): void {
        this.blockMainThreadMs(12000);
    }

    scenarioFreezeAcquireStackEntry(): void {
        this.freezeHeavyLoop();
    }

    scenarioLifecycleFreezeArm(): void {
        LifecycleFreezeFlag.blockOnForeground = true;
    }

    scenarioCppHybridCrashEntry(): void {
        this.callNativeHybridCrash();
    }

    callNativeHybridCrash(): void {
        nativeCrash.triggerSegv();
    }

    scenarioNativeSegv(): void {
        nativeCrash.triggerSegv();
    }

    scenarioNativeAbort(): void {
        nativeCrash.triggerAbort();
    }

    scenarioNativeSegvReentrant(): void {
        nativeCrash.triggerSegvReentrant();
    }

    scenarioAotWarmup(): void {
        let acc = 0;
        for (let i = 0; i < 12; i++) {
            acc = aotWarmupTick(acc + i);
        }
    }

    scenarioAotPathSegv(): void {
        aotCrashDispatch();
    }

    scenarioJitWarmup(): void {
        jitHotOuter(32);
    }

    scenarioJitPathSegv(): void {
        jitCrashDispatch();
    }

    scenarioNjProxyPushTypeError(): void {
        const handler = new ProxyRejectHandler();
        const target: Object = new Object();
        const p = new Proxy(target, handler);
        Reflect.set(p, 'x', 1);
    }

    parseInvalidJson(): void {
        JSON.parse('{"invalid":}');
    }

    scenarioNjJsonCircularTypeError(): void {
        const obj = new CircularJsonHolder();
        obj.self = obj;
        JSON.stringify(obj);
    }

    callNapiTypeError(): void {
        nativeCrash.throwTypeError();
    }

    scenarioNjMultiLayerEntry(): void {
        this.funcANjChain();
    }

    funcANjChain(): void {
        this.funcBNjChain();
    }

    funcBNjChain(): void {
        this.funcCNjChain();
    }

    funcCNjChain(): void {
        this.callNapiTypeError();
    }

    asyncCallNativeJson(): void {
        (async () => {
            await Promise.resolve();
            JSON.parse('{"bad":}');
        })();
        setTimeout(() => {
            JSON.parse('{"bad":}');
        }, 0);
    }

    scenarioNjArkUIFrameworkError(rm: NjResourceReader): void {
        rm.getStringByNameSync('nj07_missing_resource_name');
    }
}
