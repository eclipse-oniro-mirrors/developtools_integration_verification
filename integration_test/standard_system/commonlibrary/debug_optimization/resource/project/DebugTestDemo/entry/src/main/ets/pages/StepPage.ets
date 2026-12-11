import { DebugScenarios } from '../debug/DebugScenarios';

@Entry
@Component
struct StepPage {
  @State statusText: string = 'C 单步执行';
  private scenarios: DebugScenarios = new DebugScenarios();

  build() {
    Column() {
      Text(this.statusText)
        .fontSize(16)
        .margin({ top: 16, bottom: 8 })
        .padding(8)

      Scroll() {
        Column({ space: 4 }) {
            Button('单步调试测试')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 单步调试测试';
                try {
                  let ret = this.scenarios.scenarioStepping();
                  this.statusText = `单步调试测试: ${ret}`;
                } catch (e) {
                  this.statusText = `单步调试测试 error: ${e}`;
                }
              })
            Button('智能步入测试')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 智能步入测试';
                try {
                  let ret = this.scenarios.scenarioSmartStep();
                  this.statusText = `智能步入测试: ${ret}`;
                } catch (e) {
                  this.statusText = `智能步入测试 error: ${e}`;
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
