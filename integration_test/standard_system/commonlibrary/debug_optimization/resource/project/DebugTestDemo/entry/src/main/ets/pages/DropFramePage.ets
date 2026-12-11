import { DebugScenarios } from '../debug/DebugScenarios';

@Entry
@Component
struct DropFramePage {
  @State statusText: string = 'D DropFrame';
  private scenarios: DebugScenarios = new DebugScenarios();

  build() {
    Column() {
      Text(this.statusText)
        .fontSize(16)
        .margin({ top: 16, bottom: 8 })
        .padding(8)

      Scroll() {
        Column({ space: 4 }) {
            Button('DropFrame递归')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running DropFrame递归';
                try {
                  let ret = this.scenarios.scenarioDropFrame(5);
                  this.statusText = `DropFrame递归: ${ret}`;
                } catch (e) {
                  this.statusText = `DropFrame递归 error: ${e}`;
                }
              })
            Button('DropFrame词法')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running DropFrame词法';
                try {
                  let ret = this.scenarios.scenarioDropFrameLex(3);
                  this.statusText = `DropFrame词法: ${ret}`;
                } catch (e) {
                  this.statusText = `DropFrame词法 error: ${e}`;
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
