import { DebugScenarios } from '../debug/DebugScenarios';

@Entry
@Component
struct StabilityPage {
  @State statusText: string = 'N 稳定性';
  private scenarios: DebugScenarios = new DebugScenarios();

  build() {
    Column() {
      Text(this.statusText)
        .fontSize(16)
        .margin({ top: 16, bottom: 8 })
        .padding(8)

      Scroll() {
        Column({ space: 4 }) {
            Button('稳定性压力')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 稳定性压力';
                try {
                  let ret = this.scenarios.scenarioStabilityChurn();
                  this.statusText = `稳定性压力: ${ret}`;
                } catch (e) {
                  this.statusText = `稳定性压力 error: ${e}`;
                }
              })
            Button('状态机测试')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 状态机测试';
                try {
                  let ret = this.scenarios.scenarioThreeStateMachine();
                  this.statusText = `状态机测试: ${ret}`;
                } catch (e) {
                  this.statusText = `状态机测试 error: ${e}`;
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
