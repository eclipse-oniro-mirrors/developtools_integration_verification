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
import { UIAbility, AbilityConstant, Want } from '@kit.AbilityKit';
import { hilog } from '@kit.PerformanceAnalysisKit';
import { window } from '@kit.ArkUI';
import { LifecycleFreezeFlag } from '../debug/LifecycleFreezeFlag';

export default class EntryAbility extends UIAbility {
    private blockMainThreadMs(ms: number): void {
        const deadline = Date.now() + ms;
        while (Date.now() < deadline) {
        }
    }

    onCreate(want: Want, launchParam: AbilityConstant.LaunchParam): void {
        hilog.info(0x0000, 'testTag', '%{public}s', 'EntryAbility onCreate');
    }

    onDestroy(): void {
        if (LifecycleFreezeFlag.blockOnDestroy) {
            LifecycleFreezeFlag.blockOnDestroy = false;
            this.blockMainThreadMs(6500);
        }
        hilog.info(0x0000, 'testTag', '%{public}s', 'EntryAbility onDestroy');
    }

    onWindowStageCreate(windowStage: window.WindowStage): void {
        hilog.info(0x0000, 'testTag', '%{public}s', 'EntryAbility onWindowStageCreate');
        windowStage.loadContent('pages/Index', (err) => {
            if (err.code) {
                hilog.error(0x0000, 'testTag', 'Failed to load content. Cause: %{public}s', JSON.stringify(err));
                return;
            }
            hilog.info(0x0000, 'testTag', 'Loaded content succeed.');
        });
    }

    onWindowStageDestroy(): void {
        hilog.info(0x0000, 'testTag', '%{public}s', 'EntryAbility onWindowStageDestroy');
    }

    onForeground(): void {
        hilog.info(0x0000, 'testTag', '%{public}s', 'EntryAbility onForeground');
        if (LifecycleFreezeFlag.blockOnForeground) {
            LifecycleFreezeFlag.blockOnForeground = false;
            this.blockMainThreadMs(8000);
        }
    }

    onBackground(): void {
        hilog.info(0x0000, 'testTag', '%{public}s', 'EntryAbility onBackground');
        if (LifecycleFreezeFlag.blockOnBackground) {
            LifecycleFreezeFlag.blockOnBackground = false;
            this.blockMainThreadMs(8000);
        }
    }
}
