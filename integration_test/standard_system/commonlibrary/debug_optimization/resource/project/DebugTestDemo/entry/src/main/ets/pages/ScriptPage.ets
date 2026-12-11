import { DebugScenarios } from '../debug/DebugScenarios';

@Entry
@Component
struct ScriptPage {
  @State statusText: string = 'K 源码与脚本';
  private scenarios: DebugScenarios = new DebugScenarios();

  build() {
    Column() {
      Text(this.statusText)
        .fontSize(16)
        .margin({ top: 16, bottom: 8 })
        .padding(8)

      Scroll() {
        Column({ space: 4 }) {
            Button('脚本源码目标')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 脚本源码目标';
                try {
                  let ret = this.scenarios.scenarioScriptSourceTarget();
                  this.statusText = `脚本源码目标: ${ret}`;
                } catch (e) {
                  this.statusText = `脚本源码目标 error: ${e}`;
                }
              })
        }
        .width('100%')
      }
      .layoutWeight(1)
    }
    .width('100%')
    .height('100%')
  }
}
