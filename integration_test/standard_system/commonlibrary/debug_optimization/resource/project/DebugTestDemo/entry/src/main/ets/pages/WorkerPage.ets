import { DebugScenarios } from '../debug/DebugScenarios';

@Entry
@Component
struct WorkerPage {
  @State statusText: string = 'H Worker/TaskPool';
  private scenarios: DebugScenarios = new DebugScenarios();

  build() {
    Column() {
      Text(this.statusText)
        .fontSize(16)
        .margin({ top: 16, bottom: 8 })
        .padding(8)

      Scroll() {
        Column({ space: 4 }) {
            Button('Worker启动')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running Worker启动';
                try {
                  let ret = this.scenarios.scenarioWorkerStart();
                  this.statusText = `Worker启动: ${ret}`;
                } catch (e) {
                  this.statusText = `Worker启动 error: ${e}`;
                }
              })
            Button('TaskPool模拟')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running TaskPool模拟';
                try {
                  let ret = this.scenarios.scenarioTaskPoolLike();
                  this.statusText = `TaskPool模拟: ${ret}`;
                } catch (e) {
                  this.statusText = `TaskPool模拟 error: ${e}`;
                }
              })
            Button('Worker双启')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running Worker双启';
                try {
                  let ret = this.scenarios.scenarioWorkerDual();
                  this.statusText = `Worker双启: ${ret}`;
                } catch (e) {
                  this.statusText = `Worker双启 error: ${e}`;
                }
              })
            Button('TaskPool抛异常')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running TaskPool抛异常';
                try {
                  this.scenarios.scenarioTaskPoolThrow();
                  this.statusText = 'TaskPool抛异常: done';
                } catch (e) {
                  this.statusText = `TaskPool抛异常 error: ${e}`;
                }
              })
            Button('TaskPool回调')
              .width('92%')
              .margin({ top: 8 })
              .onClick(async () => {
                this.statusText = 'running TaskPool回调';
                try {
                  let ret = await this.scenarios.scenarioTaskPoolAwait();
                  this.statusText = `TaskPool回调: ${ret}`;
                } catch (e) {
                  this.statusText = `TaskPool回调 error: ${e}`;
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
