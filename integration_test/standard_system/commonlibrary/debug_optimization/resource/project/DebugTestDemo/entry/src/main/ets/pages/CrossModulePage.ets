import { DebugScenarios } from '../debug/DebugScenarios';

@Entry
@Component
struct CrossModulePage {
  @State statusText: string = 'J 跨模块';
  private scenarios: DebugScenarios = new DebugScenarios();

  build() {
    Column() {
      Text(this.statusText)
        .fontSize(16)
        .margin({ top: 16, bottom: 8 })
        .padding(8)

      Scroll() {
        Column({ space: 4 }) {
            Button('跨HAR工具')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 跨HAR工具';
                try {
                  let ret = this.scenarios.scenarioCrossModuleHar();
                  this.statusText = `跨HAR工具: ${ret}`;
                } catch (e) {
                  this.statusText = `跨HAR工具 error: ${e}`;
                }
              })
            Button('跨模块递归')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 跨模块递归';
                try {
                  let ret = this.scenarios.scenarioCrossModuleRecurse();
                  this.statusText = `跨模块递归: ${ret}`;
                } catch (e) {
                  this.statusText = `跨模块递归 error: ${e}`;
                }
              })
            Button('跨模块异步')
              .width('92%')
              .margin({ top: 8 })
              .onClick(async () => {
                this.statusText = 'running 跨模块异步';
                try {
                  let ret = await this.scenarios.scenarioCrossModuleAsync();
                  this.statusText = `跨模块异步: ${ret}`;
                } catch (e) {
                  this.statusText = `跨模块异步 error: ${e}`;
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
