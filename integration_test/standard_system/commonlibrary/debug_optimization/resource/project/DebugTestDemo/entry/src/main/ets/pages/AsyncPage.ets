import { DebugScenarios } from '../debug/DebugScenarios';

@Entry
@Component
struct AsyncPage {
  @State statusText: string = 'G 异步调用栈';
  private scenarios: DebugScenarios = new DebugScenarios();

  build() {
    Column() {
      Text(this.statusText)
        .fontSize(16)
        .margin({ top: 16, bottom: 8 })
        .padding(8)

      Scroll() {
        Column({ space: 4 }) {
            Button('setTimeout异步')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running setTimeout异步';
                try {
                  let ret = this.scenarios.scenarioSetTimeoutAsync();
                  this.statusText = `setTimeout异步: ${ret}`;
                } catch (e) {
                  this.statusText = `setTimeout异步 error: ${e}`;
                }
              })
            Button('PromiseThen')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running PromiseThen';
                try {
                  let ret = this.scenarios.scenarioPromiseThen();
                  this.statusText = `PromiseThen: ${ret}`;
                } catch (e) {
                  this.statusText = `PromiseThen error: ${e}`;
                }
              })
            Button('asyncAwait')
              .width('92%')
              .margin({ top: 8 })
              .onClick(async () => {
                this.statusText = 'running asyncAwait';
                try {
                  let ret = await this.scenarios.scenarioAsyncAwait();
                  this.statusText = `asyncAwait: ${ret}`;
                } catch (e) {
                  this.statusText = `asyncAwait error: ${e}`;
                }
              })
            Button('嵌套Timeout')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 嵌套Timeout';
                try {
                  let ret = this.scenarios.scenarioNestedTimeout();
                  this.statusText = `嵌套Timeout: ${ret}`;
                } catch (e) {
                  this.statusText = `嵌套Timeout error: ${e}`;
                }
              })
            Button('Timeout同步链')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running Timeout同步链';
                try {
                  let ret = this.scenarios.scenarioTimeoutWithSync();
                  this.statusText = `Timeout同步链: ${ret}`;
                } catch (e) {
                  this.statusText = `Timeout同步链 error: ${e}`;
                }
              })
            Button('深Promise链')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running 深Promise链';
                try {
                  let ret = this.scenarios.scenarioDeepPromiseChain();
                  this.statusText = `深Promise链: ${ret}`;
                } catch (e) {
                  this.statusText = `深Promise链 error: ${e}`;
                }
              })
            Button('PromiseReject')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running PromiseReject';
                try {
                  let ret = this.scenarios.scenarioPromiseReject();
                  this.statusText = `PromiseReject: ${ret}`;
                } catch (e) {
                  this.statusText = `PromiseReject error: ${e}`;
                }
              })
            Button('PromiseAll')
              .width('92%')
              .margin({ top: 8 })
              .onClick(() => {
                this.statusText = 'running PromiseAll';
                try {
                  let ret = this.scenarios.scenarioPromiseAll();
                  this.statusText = `PromiseAll: ${ret}`;
                } catch (e) {
                  this.statusText = `PromiseAll error: ${e}`;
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
