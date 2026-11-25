import { UIAbility, AbilityConstant, Want } from '@kit.AbilityKit';
import { hilog } from '@kit.PerformanceAnalysisKit';
import { window } from '@kit.ArkUI';

export default class EntryAbility extends UIAbility {
    onCreate(want: Want, launchParam: AbilityConstant.LaunchParam): void {
        hilog.info(0x0000, 'testTag', '%{public}s', 'EntryAbility onCreate');
    }

    onDestroy(): void {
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
    }

    onBackground(): void {
        hilog.info(0x0000, 'testTag', '%{public}s', 'EntryAbility onBackground');
    }
}
