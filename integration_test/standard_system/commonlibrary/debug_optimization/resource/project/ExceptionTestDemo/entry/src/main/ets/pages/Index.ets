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
import { ExceptionScenarios, NjHostResourceReader } from '../debug/ExceptionScenarios';

type PanelId = 'main' | 'jscrash' | 'appfreeze' | 'cppcrash' | 'nj';

@Entry
@Component
struct Index {
    @State message: string = 'ExceptionTestDemo';
    @State resultText: string = '';
    @State panel: PanelId = 'main';
    private exception: ExceptionScenarios = new ExceptionScenarios();

    @Builder
    backHomeButton() {
        Button('返回主页')
            .width('80%')
            .onClick(() => {
                this.panel = 'main';
            })
    }

    @Builder
    mainPanel() {
        Button('未捕获异常')
            .width('80%')
            .onClick(() => {
                this.exception.scenarioUncaughtException();
            })
        Button('TypeError异常')
            .width('80%')
            .onClick(() => {
                this.exception.scenarioUncaughtTypeError();
            })
        Button('JSCrash专项')
            .width('80%')
            .onClick(() => {
                this.panel = 'jscrash';
            })
        Button('AppFreeze专项')
            .width('80%')
            .onClick(() => {
                this.panel = 'appfreeze';
            })
        Button('CPPCrash专项')
            .width('80%')
            .onClick(() => {
                this.panel = 'cppcrash';
            })
        Button('Native→JSCrash专项')
            .width('80%')
            .onClick(() => {
                this.panel = 'nj';
            })
    }

    @Builder
    jscrashPanel() {
        this.backHomeButton()
        Button('RangeError异常')
            .width('80%')
            .onClick(() => this.exception.scenarioUncaughtRangeError())
        Button('自定义异常')
            .width('80%')
            .onClick(() => this.exception.scenarioUncaughtCustomError())
        Button('调用链异常')
            .width('80%')
            .onClick(() => this.exception.scenarioCrashChainDeep())
        Button('SourceMap异常')
            .width('80%')
            .onClick(() => this.exception.scenarioSourceMapThrow())
        Button('异步链异常')
            .width('80%')
            .onClick(() => this.exception.scenarioAsyncChainUncaught())
        Button('catch不crash')
            .width('80%')
            .onClick(() => {
                this.resultText = this.exception.scenarioCaughtNoCrash();
            })
        Button('async未捕获')
            .width('80%')
            .onClick(() => this.exception.scenarioAsyncAwaitUncaught())
    }

    @Builder
    appfreezePanel() {
        this.backHomeButton()
        Button('阻塞3s')
            .width('80%')
            .onClick(() => this.exception.scenarioFreezeBlock3s())
        Button('阻塞6s')
            .width('80%')
            .onClick(() => this.exception.scenarioFreezeBlock6s())
        Button('卡死调用链')
            .width('80%')
            .onClick(() => this.exception.scenarioFreezeChainEntry())
        Button('生命周期阻塞')
            .width('80%')
            .onClick(() => this.exception.scenarioLifecycleFreezeArm())
        Button('AcquireStack栈')
            .width('80%')
            .onClick(() => this.exception.scenarioFreezeAcquireStackEntry())
    }

    @Builder
    cppcrashPanel() {
        this.backHomeButton()
        Button('SIGSEGV空指针')
            .width('80%')
            .onClick(() => this.exception.scenarioNativeSegv())
        Button('SIGABRT退出')
            .width('80%')
            .onClick(() => this.exception.scenarioNativeAbort())
        Button('混合栈crash')
            .width('80%')
            .onClick(() => this.exception.scenarioCppHybridCrashEntry())
        Button('AOT预热')
            .width('80%')
            .onClick(() => this.exception.scenarioAotWarmup())
        Button('AOT路径SIGSEGV')
            .width('80%')
            .onClick(() => this.exception.scenarioAotPathSegv())
        Button('JIT预热')
            .width('80%')
            .onClick(() => this.exception.scenarioJitWarmup())
        Button('JIT路径SIGSEGV')
            .width('80%')
            .onClick(() => this.exception.scenarioJitPathSegv())
        Button('信号重入SIGSEGV')
            .width('80%')
            .onClick(() => this.exception.scenarioNativeSegvReentrant())
    }

    @Builder
    njPanel() {
        this.backHomeButton()
        Button('Proxy-push异常')
            .width('80%')
            .onClick(() => this.exception.scenarioNjProxyPushTypeError())
        Button('JSON.parse错误')
            .width('80%')
            .onClick(() => this.exception.parseInvalidJson())
        Button('JSON循环引用')
            .width('80%')
            .onClick(() => this.exception.scenarioNjJsonCircularTypeError())
        Button('NAPI-TypeError')
            .width('80%')
            .onClick(() => this.exception.callNapiTypeError())
        Button('多层JS-NAPI链')
            .width('80%')
            .onClick(() => this.exception.scenarioNjMultiLayerEntry())
        Button('async-JSON错误')
            .width('80%')
            .onClick(() => this.exception.asyncCallNativeJson())
        Button('ArkUI框架异常')
            .width('80%')
            .onClick(() => {
                const reader = new NjHostResourceReader(getContext(this).resourceManager);
                this.exception.scenarioNjArkUIFrameworkError(reader);
            })
    }

    build() {
        Scroll() {
            Column({ space: 20 }) {
                Text(this.message)
                    .fontSize(24)
                    .fontWeight(FontWeight.Bold)
                    .margin({ top: 30 })

                Text(this.resultText)
                    .fontSize(16)
                    .fontColor(Color.Gray)
                    .minFontScale(1)
                    .maxFontScale(2)

                if (this.panel === 'main') {
                    this.mainPanel();
                } else if (this.panel === 'jscrash') {
                    this.jscrashPanel();
                } else if (this.panel === 'appfreeze') {
                    this.appfreezePanel();
                } else if (this.panel === 'cppcrash') {
                    this.cppcrashPanel();
                } else {
                    this.njPanel();
                }
            }
            .width('100%')
            .padding({ bottom: 40 })
        }
        .width('100%')
        .height('100%')
    }
}
